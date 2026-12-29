# -*- coding: utf-8 -*-
"""本地小后端：静态文件 + /api/scene（把一句话编译成规则卡）。

用法：python web/server.py [--port 8123] [--host 127.0.0.1]（端口默认读 PORT）
配置：本地 <项目根>/config.json；线上可用环境变量 DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL / DEEPSEEK_MODEL
测试：MATERIAL_LLM_MOCK=1 python web/test_server.py
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import prompt as P  # noqa: E402
import preview  # noqa: E402
import research  # noqa: E402
import gates  # noqa: E402  （必须放在 preview 之后：preview 才把 build/ 加进 sys.path）

CONFIG_PATH = os.path.join(ROOT, "config.json")
DEFAULTS = {
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "self_check": True,
    "audit_rounds": 2,
    "audit_timeout": 20,
    "api_key": "",
    "timeout": 30,
    "temperature": 0.3,
    "max_text": 300,
    "research": True,
    "feedback": "auto",
    "daily_cards": 300,
    "per_ip_cards": 30,
    "concurrency": 4,
}
ENV_CONFIG = (
    ("api_key", "DEEPSEEK_API_KEY"),
    ("base_url", "DEEPSEEK_BASE_URL"),
    ("model", "DEEPSEEK_MODEL"),
)
ENV_INT_CONFIG = (
    ("daily_cards", "MATERIAL_DAILY_CARDS"),
    ("per_ip_cards", "MATERIAL_PER_IP_CARDS"),
    ("concurrency", "MATERIAL_CONCURRENCY"),
)
SHORTS, TAGS, META = P.load_meta()

# ---- 公网准备：静态白名单 / 成本额度 / 口令 -------------------------------
STATIC_EXT = {
    ".html", ".js", ".css", ".json", ".svg", ".png", ".jpg", ".jpeg",
    ".webp", ".ico", ".woff2", ".woff", ".txt",
}
STATIC_DENY = {"dev", "tests", "__pycache__"}
CSP = (
    "default-src 'self'; img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
    "connect-src 'self'; frame-ancestors 'self'"
)
_BUDGET = {
    "day": "",
    "total": 0,
    "ip": {},
    "lock": threading.Lock(),
    "sem": threading.BoundedSemaphore(4),
}
_TLS = threading.local()
_START = time.time()


def _reset_quota():
    """测试用：清空额度计数。"""
    with _BUDGET["lock"]:
        _BUDGET["day"] = ""
        _BUDGET["total"] = 0
        _BUDGET["ip"] = {}


def _budget(cfg=None, ip=None):
    """真实模型调用前的成本护栏：每日总额度 / 单 IP 额度 / 并发上限。

    只有真发出去的请求会走到这里；缓存命中与 mock 模式都不扣额度。
    """
    cfg = cfg or {}
    day = time.strftime("%Y-%m-%d")
    with _BUDGET["lock"]:
        if _BUDGET["day"] != day:
            _BUDGET["day"] = day
            _BUDGET["total"] = 0
            _BUDGET["ip"] = {}
        total_cap = int(cfg.get("daily_cards", 300) or 300)
        ip_cap = int(cfg.get("per_ip_cards", 30) or 30)
        if _BUDGET["total"] >= total_cap:
            raise ApiError("QUOTA", "今天的额度用完了", "明天再来；这是成本护栏，不是故障。", 429)
        key = ip or "unknown"
        if _BUDGET["ip"].get(key, 0) >= ip_cap:
            raise ApiError("QUOTA_IP", "你今天的次数用完了", "明天再来，或者让站长调高单 IP 额度。", 429)
        _BUDGET["total"] += 1
        _BUDGET["ip"][key] = _BUDGET["ip"].get(key, 0) + 1
    sem = _BUDGET["sem"]
    if not sem.acquire(blocking=False):
        raise ApiError("BUSY", "现在人多", "过 10 秒再试。", 503)
    return sem


def _env_int(name):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        v = int(raw)
    except ValueError:
        print("[config] 环境变量 %s 不是整数，忽略" % name)
        return None
    if v <= 0:
        print("[config] 环境变量 %s 必须大于 0，忽略" % name)
        return None
    return v


def load_config():
    cfg = dict(DEFAULTS)
    env_any = any(os.environ.get(env, "").strip() for _key, env in ENV_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as err:  # 配置坏了就退回默认，不让服务起不来
            print("[config] 读取失败，使用默认值：%s" % err)
    elif not env_any:
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, ensure_ascii=False, indent=2)
                f.write("\n")
            print("[config] 已生成模板：%s（把 api_key 填进去，或设 DEEPSEEK_API_KEY）" % CONFIG_PATH)
        except OSError as err:
            print("[config] 无法写模板，使用默认值：%s" % err)
    for key, env in ENV_CONFIG:
        v = os.environ.get(env, "").strip()
        if v:
            cfg[key] = v
    for key, env in ENV_INT_CONFIG:
        v = _env_int(env)
        if v is not None:
            cfg[key] = v
    return cfg


def mock_kind():
    v = os.environ.get("MATERIAL_LLM_MOCK", "").strip().lower()
    if not v or v == "0" or v == "off":
        return ""
    if v in ("1", "ok", "true"):
        return "ok"
    return v


def endpoint(base_url):
    b = base_url.rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    return b + "/chat/completions"


def repair_json(cfg, broken, err):
    """让模型把畸形输出修成合法 JSON（比重新生成稳定）。"""
    msgs = [
        {"role": "system", "content": "你是 JSON 修复器。只输出一个合法 JSON 对象，不要解释，不要 markdown 代码块。"},
        {"role": "user", "content": "下面这段本应是 JSON 但解析失败（%s）。\n请修正为合法 JSON，字段与内容保持不变，只输出 JSON：\n\n%s" % (err, (broken or "")[:4000])},
    ]
    txt, _usage = call_llm(cfg, "", messages=msgs, max_tokens=1600, temperature=0)
    return txt


def call_llm(cfg, text, messages=None, timeout=None, max_tokens=1200, temperature=None, hint=None):
    sem = _budget(cfg, getattr(_TLS, "ip", None))
    try:
        body = {
            "model": cfg["model"],
            "messages": messages or P.build_messages(text, SHORTS, TAGS, META, hint),
            "temperature": float(cfg.get("temperature", 0.3) if temperature is None else temperature),
            "response_format": {"type": "json_object"},
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            endpoint(cfg["base_url"]),
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + cfg["api_key"],
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=float(timeout or cfg.get("timeout", 30))) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        usage = data.get("usage") or {}
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        return content, usage
    finally:
        sem.release()


class ApiError(Exception):
    def __init__(self, code, message, hint="", status=200):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.status = status


_cache = {}
_last = {}
_lock = threading.Lock()


def _wants_elastic(text):
    """结构提示：只判断「弹性应变 ≥1%」这种数据缺口，不做场景分类。"""
    import re
    if not re.search(r"(回弹|弹性|不塑性变形|不能弯坏)", text or ""):
        return False
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", text or "")
    return bool(m and float(m.group(1)) >= 1.0)


def bias_gate(card):
    """优点修正闸门：标签必须在该材料上、加分要对得上档位、条数与总和有上限。"""
    import preview

    bias = card.get("bias") or {}
    if not bias:
        return card

    base = dict(card)
    base["bias"] = {}
    try:
        alive, _dead = preview.rank(preview.materials(), base)
    except Exception as err:
        card["audit"] = dict(card.get("audit") or {}, dropped_bias=[],
                              bias_note="修正闸门跳过：%s" % err)
        return card

    meta = {}
    try:
        meta = P.load_meta()[2]
    except Exception:
        pass
    merits = {m["short"]: (m.get("merits") or []) for m in preview.materials()}
    score = {r["mat"]["short"]: r["score"] for r in alive}
    kept, dropped = {}, []
    for short, pair in bias.items():
        v = float(pair[0])
        why = pair[1] or ""
        reason = ""
        tags = P.merit_tags_in(why)
        want = P.merit_want(why)
        if short not in score:
            reason = "不在有效候选里"
        elif not tags:
            reason = "理由里没有可识别的优点标签"
        elif any(t not in merits.get(short, []) for t in tags):
            reason = "优点标签不在该材料上"
        elif want > 0.8001:
            reason = "单个材料加分超过 0.80"
        elif abs(v - want) > 1e-6:
            # 档位是硬规则，写错就按标签和纠正，不再丢弃
            v = want
        if reason:
            dropped.append({"short": short, "v": v, "why": why, "reason": reason})
            continue
        kept[short] = [v, why]

    card["bias"] = kept
    audit = dict(card.get("audit") or {})
    audit["dropped_bias"] = dropped
    card["audit"] = audit
    if dropped:
        note = "丢弃 %d 条无据修正" % len(dropped)
        prev = card.get("note")
        card["note"] = "；".join([x for x in (prev,) if x] + [note])
    return card


def relax_forbid(card):
    """存活仍过少时，移除「杀伤面最大」的那一条禁项，只做一次。"""
    import preview
    alive, _dead = preview.rank(preview.materials(), card)
    if len(alive) >= 6:
        return card
    fb = list(card.get("forbid") or [])
    if not fb:
        return card
    mats = preview.materials()
    prefix = (P._tag_meta().get("prop_prefix") or "属性:")
    kills = []
    for tag in fb:
        if tag.startswith(prefix):
            continue  # 属性是物理硬要求（材料客观没有这个性质），兜底不许自动放宽
        n = sum(1 for m in mats if any((f if isinstance(f, str) else f[0]) == tag for f in m.get("fails") or []))
        n += sum(1 for m in mats if tag in (m.get("props") or []))
        kills.append((n, tag))
    if not kills:
        return card
    kills.sort(reverse=True)
    n, tag = kills[0]
    if n < 6:
        return card
    out = dict(card)
    out["forbid"] = [t for t in fb if t != tag]
    after, _d = preview.rank(mats, out)
    out["note"] = ((out.get("note") or "") + "；" if out.get("note") else "") + \
        "自动移除禁项：%s（会否掉 %d 种，存活 %d→%d）" % (tag, n, len(alive), len(after))
    audit = dict(out.get("audit") or {})
    audit["dropped_forbid"] = [{"tag": tag, "kills": n, "from": len(alive), "to": len(after)}]
    out["audit"] = audit
    return out


def _nets(card):
    """clean / auto 档的确定性安全网：先放宽最致命的 1 条否决，仍空榜再逐步放宽到 ≥6 种。"""
    return relax_forbid(preview.soften(relax_over_veto(card)))


def relax_over_veto(card):
    """过度否决的有界兜底：存活 <10 时，把杀得最多的那条否决放宽一档，只做一次。

    与 preview.soften 的分工：这里放宽「最致命的 1 条」（空榜也管，保证至少有人可选）；
    soften 只在仍然空榜时接手，按「放宽后存活最多」继续放宽到 ≥6 种。两者串联，
    先粗后细；别把这里改成跳过空榜，否则空榜要等 soften 从头试一遍。
    """
    import preview

    try:
        alive, _dead = preview.rank(preview.materials(), card)
    except Exception:
        return card
    if len(alive) >= 10:
        return card
    kills = preview.veto_kills(card)
    if not kills:
        return card
    _n, v = kills[0]
    veto = [list(x) for x in (card.get("veto") or [])]
    target = next((i for i, x in enumerate(veto) if x == list(v)), None)
    if target is None:
        return card
    x = veto[target]
    is_max = len(x) >= 4 and x[1] == "max"
    li = 2 if len(x) >= 4 else 1
    line = x[li]
    if is_max:
        new = line + 1
        if new > 5:
            return card
    else:
        new = line - 1
        if new < 3:
            return card
    x[li] = new
    card["veto"] = veto
    try:
        after, _dead2 = preview.rank(preview.materials(), card)
    except Exception:
        return card
    note = "自动放宽否决：%s %s→%s（存活 %d→%d）" % (
        x[0], line, new, len(alive), len(after))
    prev = card.get("note")
    card["note"] = "；".join([y for y in (prev,) if y] + [note])
    audit = dict(card.get("audit") or {})
    audit["applied"] = list(audit.get("applied") or []) + [note]
    audit["relaxed"] = True
    card["audit"] = audit
    return card


def self_check(card, text, cfg, kind, rationale, rounds=None):
    """结果回灌自审 + 结构兜底。任何异常都不影响主流程。"""
    import preview

    notes = []

    def finish(c):
        if notes:
            rationale.extend(notes)
            prev = c.get("note")
            c["note"] = "；".join([x for x in (prev,) if x] + notes)
        return c

    if not cfg.get("self_check", True):
        return finish(_nets(P.structural_guard(card)))

    if kind and kind != "audit":
        # mock 生成不应触发真实模型调用
        return finish(_nets(P.structural_guard(card)))

    try:
        rows, meta = preview.top(card, 5)
        flags = preview.diagnose(card)
    except Exception as err:
        notes.append("自审未生效：预览失败 %s" % err)
        return finish(card)

    if kind != "audit" and not (2 <= meta["alive"] <= 45):
        # 存活太少（常见于 require 把候选压到一两种、又撞上否决）也要走兜底，不能交空榜
        notes.append("自审跳过：存活 %d 个" % meta["alive"])
        return finish(_nets(P.structural_guard(card)))

    rounds = max(1, int(rounds or cfg.get("audit_rounds", 2) or 1))
    merged = card
    used = 0
    left = flags
    while used < rounds:
        try:
            if kind == "audit":
                content = P.mock_audit()
            else:
                msgs = P.build_audit_messages(text, merged, rows, meta, TAGS, left)
                content, _ = call_llm(cfg, text, messages=msgs,
                                      timeout=cfg.get("audit_timeout", 20),
                                      max_tokens=600, temperature=0)
            patch = P.parse_patch(content)
            prev_applied = list((merged.get("audit") or {}).get("applied") or []) if isinstance(merged.get("audit"), dict) else []
            merged = P.apply_patch(merged, patch, TAGS)
            if isinstance(merged.get("audit"), dict):
                # 多轮时保留前几轮已应用的改动，别让第二轮把它覆盖成空
                merged["audit"]["applied"] = prev_applied + list(merged["audit"].get("applied") or [])
            used += 1
            notes.append(("自审：" if used == 1 else "自审（第 %d 轮）：" % used)
                         + (patch.get("reason") or "已修正"))
            merged = P.structural_guard(merged)
            try:
                rows, meta = preview.top(merged, 5)
                left = preview.diagnose(merged)
            except Exception:
                left = []
            if used >= rounds or not left:
                break
            # 只有「预期落空 / 第一名太弱」值得再要一轮；light_double 第一轮已给过处理要求
            if not any(f.get("code") in ("expect_miss", "top_weak") for f in left):
                break
        except ApiError:
            raise
        except Exception as err:
            notes.append("自审未生效：%s" % err)
            break
    if left:
        notes.append("体检未消除：" + "；".join(f["text"] for f in left))
    if isinstance(merged.get("audit"), dict):
        merged["audit"]["flags"] = [f["text"] for f in left]
        merged["audit"]["rounds"] = used
    return finish(relax_forbid(preview.soften(relax_over_veto(merged))))


def _top5(card):
    alive, _dead = preview.rank(preview.materials(), card)
    return [r["mat"]["short"] for r in alive[:5]]


def consistency_fix(card, text, cfg, kind, rationale, tier=None):
    """自洽：expect 至少两个进前五；不行就带实际前五回灌重写，最多 3 轮，取最好的一版。

    tier 是用户在下拉框里选的档位；回灌轮的卡必须按它夹成本，不能用模型自己写的档位。
    """
    exp = list(card.get("expect") or [])
    top = _top5(card)
    hit = len(set(exp) & set(top))
    best = (hit, card, top)
    tries = 0
    while hit < 2 and tries < 3 and not kind:
        tries += 1
        fb = ("上一版你的 expect 是 %s，但按这组 weights/veto 算出来前五是 %s。"
              "请只调整 weights / veto / forbid（dir、cost_split 可微调），"
              "让 expect 里至少两个材料进入前五；不要修改 expect 本身。"
              % ("、".join(exp) or "（空）", "、".join(top)))
        try:
            msgs = P.build_messages(text, SHORTS, TAGS, META) + [{"role": "user", "content": fb}]
            content, _usage = call_llm(cfg, text, messages=msgs, max_tokens=1600)
            card2, _r = P.parse_reply(content, SHORTS, TAGS)
            card2, _t = P.apply_tier(card2, tier, source="manual" if tier else "model")
        except Exception:
            break
        exp2 = list(card2.get("expect") or []) or exp
        top2 = _top5(card2)
        hit2 = len(set(exp2) & set(top2))
        if hit2 > best[0]:
            best = (hit2, card2, top2)
        card, top, hit = card2, top2, hit2
        if hit >= 2:
            break
    hit, card, top = best
    card["consistency"] = {"ok": hit >= 2, "hit": hit, "top5": top, "rounds": tries}
    if hit < 2:
        audit = card.setdefault("audit", {})
        audit["applied"] = list(audit.get("applied") or []) + [
            "自洽性不足：expect 与前五只重合 %d 个" % hit]
    return card


def research_hint(text, cfg, kind):
    """出卡前联网查一句常用材料，只返回词表短名。检索失败一律降级为空，不让它拖垮出卡。"""
    if kind or not cfg.get("research", True):
        return [], {"skipped": "mock" if kind else "config.json 里 research=false"}
    try:
        got = research_lookup(text, cfg)
    except Exception as err:
        return [], {"error": str(err)[:160]}
    return [s for s in (got.get("names") or [])][:8], {"source": got.get("source")}


def _research_note(card, hint, rinfo):
    """clean / auto 档只记录检索信息，不跑核对轮（核对轮会改 expect，属于 deep 档）。"""
    info = {"names": list(hint or [])}
    if rinfo and rinfo.get("skipped"):
        info["skipped"] = rinfo["skipped"]
    if rinfo and rinfo.get("error"):
        info["error"] = rinfo["error"]
    exp = [s for s in (card.get("expect") or []) if isinstance(s, str)]
    info["expect_hit"] = [s for s in exp if s in info["names"]]
    info["ok"] = bool(info["expect_hit"])
    card["research"] = info
    return card


def research_fix(card, text, cfg, kind, hint, rinfo, tier=None):
    """用检索结果核对 expect：完全不相交才回灌一轮，且必须不降低自洽性才采用。"""
    if kind:
        return card
    info = {"names": hint}
    if rinfo and rinfo.get("skipped"):
        info["skipped"] = rinfo["skipped"]
    if rinfo and rinfo.get("error"):
        info["error"] = rinfo["error"]
    if not hint:
        card["research"] = info
        return card
    exp = list(card.get("expect") or [])
    hit = [s for s in exp if s in hint]
    info.update({"expect_hit": hit, "ok": bool(hit)})
    card["research"] = info
    if hit:
        return card
    fb = ("联网检索显示这类工况常用：%s。你写的 expect 是 %s，两者没有交集。"
          "请核对是否漏掉行业常用材料；只改 expect，以及为配合它确实有错的 weights/veto，"
          "不要为了迎合检索而放弃物理硬约束。" % ("、".join(hint), "、".join(exp) or "（空）"))
    keep1 = len(set(exp) & set(_top5(card)))
    try:
        msgs = P.build_messages(text, SHORTS, TAGS, META, hint) + [{"role": "user", "content": fb}]
        content, _ = call_llm(cfg, text, messages=msgs, max_tokens=1600)
        card2, _r = P.parse_reply(content, SHORTS, TAGS)
        card2, _t = P.apply_tier(card2, tier, source="manual" if tier else "model")
    except Exception as err:
        info["error"] = ("核对轮失败：" + str(err))[:160]
        return card
    exp2 = list(card2.get("expect") or [])
    hit2 = [s for s in exp2 if s in hint]
    keep2 = len(set(exp2) & set(_top5(card2)))
    if hit2 and keep2 >= keep1:
        card2["research"] = {"names": hint, "expect_hit": hit2, "ok": True, "rounds": 1,
                             "from": exp, "to": exp2}
        card2.setdefault("audit", {}).setdefault("applied", []).append(
            "联网核对：expect 由 %s 改为 %s（与检索重合 %d 个）"
            % ("、".join(exp) or "空", "、".join(exp2), len(hit2)))
        return card2
    info["rejected"] = {"expect": exp2, "hit": hit2, "consistency": keep2}
    return card


def generate(text, cfg, tier=None, nocache=False, mode=None):
    # 出卡三档（见 HANDOFF 待办 1）：clean 不看排名；auto 只在第一名不在 expect 时补 1 轮；deep 现状
    mode = str(mode or cfg.get("feedback") or "deep").lower()
    if mode not in ("clean", "auto", "deep"):
        mode = "auto"
    kind = mock_kind()
    key = hashlib.sha1(("%s|%s|%s|%s|%s|%s" % (
        text, tier or "", cfg.get("model"), cfg.get("temperature"),
        cfg.get("research", True), mode)).encode("utf-8")).hexdigest()
    if not nocache:
        with _lock:
            hit = _cache.get(key)
        if hit:
            return dict(hit, cached=True)

    hint, rinfo = [], {}
    if kind:
        content = P.mock_reply(kind)
        usage = {"mock": True}
    else:
        if not cfg.get("api_key"):
            raise ApiError("NO_KEY", "后端还没配 key", "本地填 config.json 的 api_key；线上设环境变量 DEEPSEEK_API_KEY。")
        hint, rinfo = research_hint(text, cfg, kind)
        try:
            content, usage = call_llm(cfg, text, hint=hint)
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", "replace")[:200]
            if err.code in (401, 403):
                raise ApiError("AUTH", "key 被拒绝（HTTP %d）" % err.code, "检查 api_key（config.json 或 DEEPSEEK_API_KEY）。")
            if err.code == 429:
                raise ApiError("RATE", "模型服务限流（429）", "等 30 秒再试，或换模型。")
            raise ApiError("HTTP", "模型服务返回 HTTP %d" % err.code, detail)
        except urllib.error.URLError as err:
            raise ApiError("NET", "连不上模型服务", "%s；检查出站网络或 base_url。" % err.reason)
        except TimeoutError:
            raise ApiError("TIMEOUT", "模型服务超时", "把 timeout 调大，或稍后再试。")

    try:
        card, rationale = P.parse_reply(content, SHORTS, TAGS)
    except Exception as err:
        if kind:
            raise ApiError("BAD_JSON", "模型返回的卡不合法：%s" % err, (content or "")[:200])
        last = err
        ok = False
        for _ in range(2):
            try:
                content = repair_json(cfg, content, last)
            except ApiError:
                raise
            except Exception as err3:
                last = err3
                break
            try:
                card, rationale = P.parse_reply(content, SHORTS, TAGS)
                ok = True
                break
            except Exception as err2:
                last = err2
        if not ok:
            raise ApiError("BAD_JSON", "模型返回的卡不合法（已修复重试 2 次）：%s" % last,
                           (content or "")[:200])

    # 回灌前的第一版卡：页面用它对比「模型忽略了什么、回灌补了什么」
    try:
        raw_card = json.loads(json.dumps(card))
    except Exception:
        raw_card = None

    card, tier_audit = P.apply_tier(card, tier, source="manual" if tier else "model")
    card, _ = gates.apply_gates(card)  # 工程门槛阶梯：权重大的维度必须有硬下限，防止刚合格的材料靠密度/成本翻盘
    if mode == "deep":
        card = self_check(card, text, cfg, kind, rationale) or card
        card, _ = P.apply_tier(card)  # 自审改过权重后再夹一次，保持区间
        card = bias_gate(card)
        card = consistency_fix(card, text, cfg, kind, rationale, tier)
        card = research_fix(card, text, cfg, kind, hint, rinfo, tier)
        # 回灌轮会整卡替换，兜底要放在最后，否则一轮重写又能把榜单清空
        card = _nets(card)
    else:
        # clean / auto：只走确定性安全网，不看排名结果
        card = P.structural_guard(card)
        if mode == "auto":
            exp = [s for s in (card.get("expect") or []) if isinstance(s, str)]
            top1 = _top5(card)[:1]
            if exp and (not top1 or top1[0] not in exp):
                rationale.append("智能档：第一名 %s 不在预期里，补 1 轮自审" % (top1[0] if top1 else "空"))
                card = self_check(card, text, cfg, kind, rationale, rounds=1) or card
        card = bias_gate(card)
        # 最后再夹一次档位：bias_gate / structural_guard 会按比例挪权重，夹在前面会被它们挤出区间
        card, _ = P.apply_tier(card, tier, source="manual" if tier else "model")
        card = _nets(card)
        card = _research_note(card, hint, rinfo)
    if tier_audit:
        card.setdefault("audit", {}).setdefault("tier", tier_audit)
        if tier_audit["changed"]:
            note = "按「%s」把成本合计（单价＋制造性）%.2f → %.2f" % (tier_audit["tier"], tier_audit["from"], tier_audit["to"])
            card["audit"]["applied"] = list(card["audit"].get("applied") or []) + [note]
    # 数据缺口提示：要求弹性应变 ≥1% 时，材料池没有弹性极限维，写进 brief 免得被当成硬结论
    if _wants_elastic(text) and "缺弹性极限维" not in (card.get("brief") or ""):
        tail = "（材料池缺弹性极限维，此需求按近似维度评估）"
        card["brief"] = ((card.get("brief") or "") + tail)[:200]

    payload = {
        "ok": True,
        "card": card,
        "rationale": rationale,
        "raw_card": raw_card,
        "mode": mode,
        "model": "mock" if kind else cfg.get("model"),
        "usage": usage,
    }
    if not nocache:
        with _lock:
            if len(_cache) < 128:
                _cache[key] = payload
    return payload


ANALYZE_MOCK = {
    "summary": "前两名合理，后三名有一处偏轻。",
    "items": [
        {"short": "304", "verdict": "合理", "why": "耐蚀与成本都在前列"},
        {"short": "316L", "verdict": "可疑", "why": "比 304 贵，只有在盐雾下才该胜出"},
    ],
}

def _rank_rows(card):
    mats = preview.materials()
    rows = []
    for m in mats:
        r = preview.evaluate(m, card)
        rows.append({"short": m["short"], "name": m.get("name"), "score": r.get("score", 0), "veto": bool(r.get("veto"))})
    alive = sorted([x for x in rows if not x["veto"]], key=lambda x: -x["score"])
    return rows, alive

def analyze(card, cfg):
    rows, alive = _rank_rows(card)
    top = alive[:5]
    dims = list(card.get("weights") or {})
    mats = {m["short"]: m for m in preview.materials()}
    for t in top:
        m = mats.get(t["short"]) or {}
        w = m.get("weights") or {}
        bits = ["九维：" + "、".join("%s %s" % (k, v) for k, v in (m.get("dims") or {}).items())]
        if m.get("merits"):
            bits.append("优点：" + "、".join(m["merits"]))
        if m.get("fails"):
            bits.append("失效：" + "、".join(f[0] for f in m["fails"]))
        t["facts"] = "；".join(bits)
    shorts = [t["short"] for t in top]
    flags = []
    try:
        flags = preview.diagnose(card)
    except Exception:
        flags = []
    breakdown = []
    try:
        top1 = next((m for m in preview.materials() if m["short"] == top[0]["short"]), None)
        if top1:
            breakdown = preview.explain(top1, card)
    except Exception:
        breakdown = []
    kills = []
    try:
        kills = preview.veto_kills(card)
    except Exception:
        kills = []
    if os.environ.get("MATERIAL_LLM_ANALYZE_MOCK") == "1":
        rep = dict(ANALYZE_MOCK)
        rep["source"] = "ai"
        return {"ok": True, "report": rep}
    msgs = P.build_analysis_messages(card, top, flags, breakdown, kills)
    err = None
    try:
        text, _usage = call_llm(cfg, "", messages=msgs, timeout=int(cfg.get("analyze_timeout", 25)), max_tokens=700, temperature=0.2)
        obj = P.extract_json(text)
        rep = P.parse_analysis(obj, shorts, dims or [])
    except Exception as e:
        rep = None
        err = str(e)[:160]
    if not rep:
        rep = P.local_analysis(flags, top)
        rep["source"] = "local"
        if err:
            rep["note"] = "模型调用失败：" + err
    else:
        rep["source"] = "ai"
    return {"ok": True, "report": rep}


_rlock = threading.Lock()
_rlast = {}


def research_lookup(text, cfg):
    """工况 -> 常见材料短名（官方 deepseek_web_search）。只返回词表里的短名；真实检索计入额度与并发。"""
    if os.environ.get("MATERIAL_RESEARCH_MOCK") == "1":
        return {"ok": True, "text": text, "names": ["不锈钢 304", "铝合金 6061"],
                "unknown": [], "source": "mock"}
    hit = research.cached(text)
    if hit is None:
        sem = _budget(cfg, getattr(_TLS, "ip", None))
        try:
            r = research.run(text, cfg)
        except ValueError as err:
            raise ApiError("BAD_INPUT", str(err), "写一句工况再查。", 400)
        except RuntimeError as err:
            raise ApiError("RESEARCH", str(err), "检查 api_key（config.json 或 DEEPSEEK_API_KEY）、网络和额度。", 502)
        finally:
            sem.release()
    else:
        r = hit
    return {"ok": True, "text": text,
            "names": [str(n) for n in (r.get("names") or [])][:10],
            "unknown": [str(n) for n in (r.get("unknown") or [])][:10],
            "raw": str(r.get("raw") or "")[:1500], "source": "web"}


def _client_ip(headers, fallback, trust_proxy=None):
    """真实访客 IP：默认只认 socket；DD_TRUST_PROXY=cloudflare 认 CF-Connecting-IP，=render/1 认 X-Forwarded-For，=railway 认 X-Real-IP。"""
    mode = (trust_proxy if trust_proxy is not None else os.environ.get("DD_TRUST_PROXY", "")).strip().lower()
    if mode in ("cf", "cloudflare"):
        ip = (headers.get("CF-Connecting-IP") or "").strip()
        if ip:
            return ip
    elif mode in ("1", "true", "yes", "on", "render", "xff"):
        xff = (headers.get("X-Forwarded-For") or "").strip()
        if xff:
            ip = xff.split(",")[0].strip()
            if ip:
                return ip
    elif mode in ("railway", "x-real-ip", "xrealip"):
        ip = (headers.get("X-Real-IP") or "").strip()
        if ip:
            return ip
    return fallback


class Handler(SimpleHTTPRequestHandler):
    server_version = "MaterialDuel"
    sys_version = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def guess_type(self, path):
        # 本机 Python 的 mimetypes 未必认识 .webp；站内文档雷达图用的就是它
        if str(path).lower().endswith(".webp"):
            return "image/webp"
        return super().guess_type(path)

    # ---- 安全：静态白名单 / 口令 / 响应头 ---------------------------------
    def _static_ok(self, path):
        """只放行公开资产；源码、配置、测试、开发页一律 404。"""
        if path == "/web" or path.startswith("/web/"):
            path = path[4:] or "/"
        if path in ("/", "/index.html"):
            return True
        segs = [s for s in path.split("/") if s]
        if not segs:
            return True
        for s in segs:
            if s.startswith(".") or s in STATIC_DENY:
                return False
        ext = os.path.splitext(segs[-1])[1].lower()
        return ext in STATIC_EXT

    def _authorized(self):
        want = (getattr(self.server, "auth", "") or "").strip()
        if not want:
            return True
        hdr = self.headers.get("Authorization") or ""
        if hdr.startswith("Basic "):
            try:
                got = base64.b64decode(hdr[6:].strip()).decode("utf-8")
            except Exception:
                got = ""
            if hmac.compare_digest(got, want):
                return True
        body = "需要口令：请向站长索取。".encode("utf-8")
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="material-duel", charset="UTF-8"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        return False

    def translate_path(self, path):
        # 静态根只到 web/；保留旧的 /web/... 链接可用
        if path == "/web" or path.startswith("/web/"):
            path = path[4:] or "/"
        return super().translate_path(path)

    def send_head(self):
        if not self._static_ok(urllib.parse.urlparse(self.path).path):
            self.send_error(404)
            return None
        return super().send_head()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        self.send_header("Content-Security-Policy", CSP)
        if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https":
            self.send_header("Strict-Transport-Security", "max-age=15552000")
        if getattr(self, "_error_status", 0) >= 400:
            self.send_header("Cache-Control", "no-cache")
        elif self.command in ("GET", "HEAD"):
            parsed = urllib.parse.urlparse(self.path)
            if not parsed.path.startswith("/api/"):
                ext = os.path.splitext(parsed.path)[1].lower()
                if parsed.path in ("", "/") or ext in (".html", ".json"):
                    cache = "no-cache"
                elif ext in (".js", ".css") and "v=" in parsed.query:
                    cache = "public, max-age=31536000, immutable"
                else:
                    cache = "public, max-age=300"
                self.send_header("Cache-Control", cache)
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        self._error_status = code
        # 404 给一个自己的页面；/api 仍返回纯文本，方便 curl 判断
        parsed = urllib.parse.urlparse(self.path)
        if code == 404 and not parsed.path.startswith("/api/"):
            try:
                with open(os.path.join(HERE, "404.html"), "rb") as f:
                    body = f.read()
            except OSError:
                body = None
            if body is not None:
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
                return
        super().send_error(code, message, explain)

    def _send_json(self, code, obj):
        out = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(out)

    def do_GET(self):
        if urllib.parse.urlparse(self.path).path == "/api/health":
            cfg = self.server.cfg
            self._send_json(200, {
                "ok": True,
                "app": "material-duel",
                "mock": bool(mock_kind()),
                "key_set": bool(cfg.get("api_key")),
                "model": cfg.get("model"),
                "uptime_s": int(time.time() - _START),
                "limits": {
                    "daily_cards": int(cfg.get("daily_cards", 300)),
                    "per_ip_cards": int(cfg.get("per_ip_cards", 30)),
                    "concurrency": int(cfg.get("concurrency", 4)),
                },
                "mode": cfg.get("feedback"),
            })
            return
        if not self._authorized():
            return
        super().do_GET()

    def do_HEAD(self):
        if not self._authorized():
            return
        super().do_HEAD()

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def do_POST(self):
        if not self._authorized():
            return
        _TLS.ip = _client_ip(self.headers, self.client_address[0])
        path = urllib.parse.urlparse(self.path).path
        if path not in ("/api/scene", "/api/analyze", "/api/verdicts", "/api/research"):
            self.send_error(404, "not found")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 262144:
                raise ApiError("BAD_INPUT", "请求体为空或过大", "一次只发一条 ≤300 字的描述。", 400)
            raw = self.rfile.read(length).decode("utf-8")
            try:
                body = json.loads(raw)
            except ValueError:
                raise ApiError("BAD_INPUT", "请求体不是 JSON", "", 400)
            text = (body.get("text") or "").strip()
            cfg = self.server.cfg
            try:
                mtime = os.path.getmtime(CONFIG_PATH)
            except OSError:
                mtime = None
            if mtime and mtime != getattr(self.server, "cfg_mtime", None):
                cfg = load_config()
                self.server.cfg = cfg
                self.server.cfg_mtime = mtime
                print("[config] 已热加载 %s" % CONFIG_PATH)
            if path == "/api/research":
                if not text:
                    raise ApiError("BAD_INPUT", "场景描述是空的", "写一句工况，例如「户外光伏边框」。", 400)
                if len(text) > int(cfg.get("max_text", 300)):
                    raise ApiError("BAD_INPUT", "描述太长", "控制在 %d 字以内。" % int(cfg.get("max_text", 300)), 400)
                if os.environ.get("MATERIAL_RESEARCH_MOCK") != "1":
                    ip = _TLS.ip
                    now = time.time()
                    with _rlock:
                        if now - _rlast.get(ip, 0) < 2.0:
                            raise ApiError("TOO_FAST", "查得太快了", "2 秒后再试；检索比较贵。", 429)
                        _rlast[ip] = now
                payload = research_lookup(text, cfg)
                out = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(out)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(out)
                return
            if path == "/api/verdicts":
                card = body.get("card")
                if not isinstance(card, dict):
                    raise ApiError("BAD_INPUT", "缺少 card", "", 400)
                shorts = [str(x) for x in (body.get("shorts") or [])][:6]
                if not shorts:
                    raise ApiError("BAD_INPUT", "缺少 shorts", "", 400)
                payload = verdicts(card, shorts, cfg)
                out = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(out)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(out)
                return
            if path == "/api/analyze":
                card = body.get("card")
                if not isinstance(card, dict):
                    raise ApiError("BAD_INPUT", "缺少 card", "先生成规则卡再分析。", 400)
                payload = analyze(card, cfg)
                out = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(out)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(out)
                return
            if not text:
                raise ApiError("BAD_INPUT", "场景描述是空的", "写一句工况，例如「海边盐雾环境里的承力支架」。", 400)
            if len(text) > int(cfg.get("max_text", 300)):
                raise ApiError("BAD_INPUT", "描述太长", "控制在 %d 字以内，先写最关键的两三个约束。" % int(cfg.get("max_text", 300)), 400)

            ip = _TLS.ip
            now = time.time()
            with _lock:
                last = _last.get(ip, 0)
                if now - last < 1.5 and not mock_kind():
                    raise ApiError("TOO_FAST", "点得太快了", "1.5 秒后再试一次。", 429)
                _last[ip] = now

            tier = (body.get("tier") or "").strip() or None
            mode = (body.get("mode") or "").strip() or None
            if tier and not P.norm_tier(tier):
                tier = None
            if mode and mode not in ("clean", "auto", "deep"):
                raise ApiError("BAD_INPUT", "出卡强度不认识：%s" % mode,
                               "只能选 智能 / 深度 / 干净，或留空走 config.json 的默认。", 400)
            payload = generate(text, cfg, tier, nocache=bool(body.get("nocache")), mode=mode)
            payload["text"] = text
            out = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(out)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(out)
        except ApiError as err:
            out = json.dumps(
                {"ok": False, "error": {"code": err.code, "message": err.message, "hint": err.hint}},
                ensure_ascii=False,
            ).encode("utf-8")
            self.send_response(err.status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        except Exception as err:  # 兜底，避免 500 空白
            import traceback; print(traceback.format_exc(), flush=True)
            out = json.dumps({"ok": False, "error": {"code": "INTERNAL", "message": str(err), "hint": ""}},
                             ensure_ascii=False).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)


def serve(host="127.0.0.1", port=8123, cfg=None):
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.cfg = cfg or load_config()
    srv.auth = os.environ.get("DD_AUTH", "").strip()
    _BUDGET["sem"] = threading.BoundedSemaphore(
        max(1, int(srv.cfg.get("concurrency", 4) or 4)))
    try:
        srv.cfg_mtime = os.path.getmtime(CONFIG_PATH)
    except OSError:
        srv.cfg_mtime = None
    return srv


def _default_port():
    try:
        return int(os.environ.get("PORT", "8123"))
    except ValueError:
        print("[server] 环境变量 PORT 不是整数，改用 8123")
        return 8123


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("DD_HOST", "127.0.0.1"),
                    help="监听地址；本地默认 127.0.0.1，Render 用 0.0.0.0")
    ap.add_argument("--port", type=int, default=_default_port(),
                    help="监听端口；默认读 PORT 环境变量，否则 8123")
    ap.add_argument("--auth", default=os.environ.get("DD_AUTH", ""),
                    help="共享口令 user:pass（默认关；放在 Cloudflare HTTPS 后面再用）")
    args = ap.parse_args()
    cfg = load_config()
    srv = serve(args.host, args.port, cfg)
    srv.auth = (args.auth or "").strip()
    kind = mock_kind()
    print("serving http://%s:%d/web/  (mock=%s, key=%s, auth=%s)" % (
        args.host, args.port, kind or "off", "set" if cfg.get("api_key") else "empty",
        "on" if srv.auth else "off"))
    print("limits: daily_cards=%s per_ip_cards=%s concurrency=%s" % (
        cfg.get("daily_cards", 300), cfg.get("per_ip_cards", 30), cfg.get("concurrency", 4)))
    print("trust_proxy: %s" % (os.environ.get("DD_TRUST_PROXY", "").strip() or "off"))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


def _facts(m):
    bits = ["九维：" + "、".join("%s %s" % (k, v) for k, v in (m.get("dims") or {}).items()), "硬度 %s" % m.get("hardness")]
    if m.get("merits"):
        bits.append("优点：" + "、".join(m["merits"]))
    if m.get("fails"):
        bits.append("失效：" + "、".join(f[0] for f in m["fails"]))
    return "；".join(bits)

def verdicts(card, shorts, cfg):
    """对任意候选给 合理/可行/不合理 判定；有 key 走模型，否则本地兜底"""
    rows, alive = _rank_rows(card)
    by = {r["short"]: r for r in rows}
    mats = {m["short"]: m for m in preview.materials()}
    items = []
    for s in shorts:
        r = by.get(s)
        if not r:
            continue
        rank = (alive.index(next((x for x in alive if x["short"] == s), None)) + 1) if s in [x["short"] for x in alive] else 99
        items.append({"short": s, "score": r["score"], "veto": r["veto"], "rank": rank, "facts": _facts(mats.get(s) or {})})
    if not items:
        return {"ok": True, "items": [], "source": "local"}
    if os.environ.get("MATERIAL_LLM_VERDICT_MOCK") == "1":
        return {"ok": True, "source": "ai", "items": [dict(i, verdict="可行", why="mock", source="ai") for i in items]}
    rep = None
    err = None
    try:
        msgs = P.build_verdict_messages(card, items)
        text, _u = call_llm(cfg, "", messages=msgs, timeout=int(cfg.get("analyze_timeout", 25)), max_tokens=700, temperature=0.2)
        rep = P.parse_verdicts(P.extract_json(text), [i["short"] for i in items])
    except Exception as e:
        err = str(e)[:160]
    if not rep:
        rep = P.local_verdicts(items)
        return {"ok": True, "items": rep, "source": "local", "note": ("模型调用失败：" + err) if err else ""}
    for r in rep:
        r["source"] = "ai"
    return {"ok": True, "items": rep, "source": "ai"}


if __name__ == "__main__":
    main()

