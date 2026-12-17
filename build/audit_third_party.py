# -*- coding: utf-8 -*-
"""第三方准度审计：让「另一个模型」盲评我们的选材结果。

两条 suite：
  bench  20 个手写工程场景（有 expected）——第三方盲选 top3，比一致率
  open   16 条一句话需求——现场生成规则卡，第三方评前五合理性

用法：
  python build/audit_third_party.py --mode dry-run          # 只打印请求，不花钱
  python build/audit_third_party.py --mode run --suite all   # 真跑（需要 third_party key）
  python build/audit_third_party.py --mode blind             # 导出人工盲审 CSV
  python build/audit_third_party.py --mode sources           # 导出待核对的检索清单

第三方配置写在根目录 config.json：
  "third_party": {"base_url": "...", "model": "...", "api_key": "...", "enabled": true}
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "web"))

import catalog as C          # noqa: E402
import bench_cases as B      # noqa: E402
import preview as PV         # noqa: E402
import prompt as P           # noqa: E402

DOCS = os.path.join(ROOT, "文档")
CONFIG = os.path.join(ROOT, "config.json")

OPEN_PROMPTS = [
    "高端保温杯内胆，装沸水，要保温、耐摔、不串味",
    "雨伞伞架，细长杆件反复开合，要轻、有弹性回弹、耐雨水",
    "婴儿奶瓶内胆，要安全、耐煮、透明",
    "汽车刹车踏板，任何情况不能踩断，还要轻",
    "深潜耐压壳，几百米水压，不能进水",
    "烘焙模具，反复进烤箱，要导热、不粘、耐刮",
    "行李箱外壳，托运摔打，要轻、有韧性、耐刮",
    "瑜伽垫，要软、防滑、好清洗",
    "电饭锅内胆，要导热、不粘、食品接触",
    "滑雪板，低温、反复弯曲、要轻",
    "无人机机臂，要轻、刚性高、抗振",
    "电缆护套，要绝缘、耐候、阻燃、能弯",
    "消防头盔，耐高温、抗冲击、要轻",
    "假肢接受腔，要轻、有刚性、生物相容",
    "户外水壶，要轻、耐摔、食品接触",
    "低成本玩具外壳，要便宜、耐摔、颜色稳定",
]

def materials():
    return PV.materials()


SHORTS_SET = {m["short"] for m in materials()}


CATEGORY_NAMES = {0: "金属", 1: "无机", 2: "有机", 3: "复合", 4: "功能"}


def row_short(a):
    """preview.rank 的行是 {mat:{short,...}, score,...}，取短名。"""
    return ((a.get("mat") or {}).get("short")) or a.get("short") or a.get("name")


def load_cfg():
    if not os.path.exists(CONFIG):
        return {}
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def short_groups():
    """按类别分组的材料短名，给第三方看（不带档位、不带排名）。"""
    groups = {}
    by_short = {m["short"]: m for m in PV.materials()}
    for s in C.SHORT_NAMES:
        m = by_short.get(s)
        cat = m["cat"] if m else 0
        groups.setdefault(CATEGORY_NAMES.get(cat, "其他"), []).append(s)
    return groups


def cleanup_names(items):
    out = []
    for x in items or []:
        if not isinstance(x, str):
            continue
        s = C.canon(x.strip())
        if s in SHORTS_SET and s not in out:
            out.append(s)
    return out


def call_llm(tp, messages, max_tokens=700, timeout=40, temperature=0.2):
    url = tp["base_url"].rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": tp["model"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + tp["api_key"],
    })
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"]
    return text, round(time.time() - t0, 1)


# ---------------------------------------------------------------- bench suite

BENCH_SYSTEM = """你是材料工程师评审。只依据用户给出的场景与材料清单判断，不要臆造材料。
只能从清单里挑，返回严格 JSON：{"top3":["短名","短名","短名"],"why":{"短名":"不超过40字"}}。
按「现实工程里最可能被选用」排序，不要按新奇程度。"""


def bench_messages(case):
    groups = short_groups()
    listing = "\n".join("%s：%s" % (k, "、".join(v)) for k, v in groups.items())
    user = "场景：%s\n\n可选材料（按类别）：\n%s\n\n给出你会选的前 3 名，并各写一句理由。" % (
        case.get("text") or case["id"], listing)
    return [{"role": "system", "content": BENCH_SYSTEM}, {"role": "user", "content": user}]


def bench_ask(tp, case, dry=False):
    msgs = bench_messages(case)
    if dry:
        return None
    text, sec = call_llm(tp, msgs)
    obj = P.extract_json(text)
    picks = cleanup_names(obj.get("top3"))
    why = obj.get("why") or {}
    return {"picks": picks[:3], "why": why, "sec": sec}


def bench_metrics(case, picks):
    exp = cleanup_names(case.get("expected") or [])
    exp3 = exp[:3]
    alive, _dead = PV.rank(PV.materials(), case["card"])
    engine_top = [row_short(a) for a in alive[:3]]
    engine_top = [C.canon(x) for x in engine_top]
    inter = len(set(picks) & set(exp3))
    union = len(set(picks) | set(exp3)) or 1
    return {
        "expected": exp,
        "engine_top3": engine_top,
        "third_top3": picks,
        "top1_in_expected": bool(picks and picks[0] in exp),
        "top1_agree_engine": bool(picks and engine_top and picks[0] == engine_top[0]),
        "top3_jaccard": round(inter / union, 3),
        "expected_recall": round(len(set(picks) & set(exp)) / max(1, len(exp)), 3),
    }


# ---------------------------------------------------------------- open suite

JUDGE_SYSTEM = """你是材料工程师评审。用户会给出一个工况，以及某个选材系统排出的前五名。
请逐个判断这些材料是否适合该工况，返回严格 JSON：
{"picks":[{"short":"短名","verdict":"合理|可疑|不合理","why":"不超过40字"}],"summary":"不超过40字"}
必须覆盖全部五项，名字照抄，不要新增材料。"""


def judge_messages(text, top5):
    user = "工况：%s\n\n系统给出的前五名：%s\n\n逐个判断。" % (text, "、".join(top5))
    return [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}]


def post_scene(text, port=8123):
    body = json.dumps({"text": text, "nocache": True}).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:%d/api/scene" % port, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def open_one(tp, text, port=8123, dry=False):
    if dry:
        return None
    gen = post_scene(text, port)
    card = gen.get("card") or {}
    alive, _ = PV.rank(PV.materials(), card)
    top5 = []
    for a in alive[:5]:
        top5.append(C.canon(row_short(a)))
    txt, sec = call_llm(tp, judge_messages(text, top5))
    obj = P.extract_json(txt)
    picks = []
    for it in obj.get("picks") or []:
        if isinstance(it, dict) and it.get("short"):
            s = C.canon(str(it["short"]).strip())
            if s in SHORTS_SET:
                picks.append({"short": s, "verdict": it.get("verdict") or "可疑",
                              "why": (it.get("why") or "")[:60]})
    return {"card": card, "top5": top5, "judge": picks, "summary": obj.get("summary", ""), "sec": sec}


def open_metrics(row):
    picks = row.get("judge") or []
    good = {"合理"}
    return {
        "top1_ok": bool(picks and picks[0]["short"] == row["top5"][0] and picks[0]["verdict"] in good),
        "any_ok": any(p["verdict"] in good for p in picks),
        "bad_count": sum(1 for p in picks if p["verdict"] == "不合理"),
    }


# ---------------------------------------------------------------- modes

def run_suite(tp, suite, dry=False, port=8123):
    rows = []
    if suite in ("bench", "all"):
        for case in B.CASES:
            if case.get("gap") or not case.get("card"):
                continue
            try:
                r = bench_ask(tp, case, dry=dry)
            except Exception as e:  # noqa: BLE001
                rows.append({"suite": "bench", "id": case["id"], "error": str(e)[:200]})
                continue
            if dry:
                rows.append({"suite": "bench", "id": case["id"], "dry": True})
                continue
            m = bench_metrics(case, r["picks"])
            rows.append({"suite": "bench", "id": case["id"], "text": case.get("text"),
                         "picks": r["picks"], "why": r.get("why"), "sec": r.get("sec"), **m})
    if suite in ("open", "all"):
        for text in OPEN_PROMPTS:
            try:
                r = open_one(tp, text, port=port, dry=dry)
            except Exception as e:  # noqa: BLE001
                rows.append({"suite": "open", "id": text[:12], "error": str(e)[:200]})
                continue
            if dry:
                rows.append({"suite": "open", "id": text[:12], "dry": True})
                continue
            rows.append({"suite": "open", "id": text[:12], "text": text, "top5": r["top5"],
                         "judge": r["judge"], "summary": r.get("summary"), "sec": r.get("sec"),
                         **open_metrics(r)})
    return rows


def summarize(rows):
    bench = [r for r in rows if r["suite"] == "bench" and "picks" in r]
    openr = [r for r in rows if r["suite"] == "open" and "judge" in r]
    out = {"bench_n": len(bench), "open_n": len(openr)}
    if bench:
        out["bench_top1_expected"] = round(sum(r["top1_in_expected"] for r in bench) / len(bench), 3)
        out["bench_top1_agree_engine"] = round(sum(r["top1_agree_engine"] for r in bench) / len(bench), 3)
        out["bench_top3_jaccard"] = round(sum(r["top3_jaccard"] for r in bench) / len(bench), 3)
        out["bench_expected_recall"] = round(sum(r["expected_recall"] for r in bench) / len(bench), 3)
    if openr:
        out["open_top1_ok"] = round(sum(r["top1_ok"] for r in openr) / len(openr), 3)
        out["open_any_ok"] = round(sum(r["any_ok"] for r in openr) / len(openr), 3)
        out["open_bad_total"] = sum(r["bad_count"] for r in openr)
    return out


def write_report(rows, summary, out_base):
    json_path = out_base + ".json"
    md_path = out_base + ".md"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "rows": rows}, f, ensure_ascii=False, indent=1)
    lines = ["# 第三方准度审计", "", "## 汇总", ""]
    for k, v in summary.items():
        lines.append("- %s：%s" % (k, v))
    lines += ["", "## bench（手写场景，第三方盲选 top3）", "",
              "| 场景 | 第三方 top3 | 引擎 top3 | 期望 | top1∈期望 | top1=引擎 | Jaccard |",
              "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["suite"] != "bench" or "picks" not in r:
            continue
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], "、".join(r["picks"]), "、".join(r["engine_top3"]),
            "、".join(r["expected"]),
            "✓" if r["top1_in_expected"] else "✗",
            "✓" if r["top1_agree_engine"] else "✗",
            r["top3_jaccard"]))
    lines += ["", "## open（一句话生成，第三方评前五）", "",
              "| 需求 | 引擎第一 | 判定 | 不合理数 |", "|---|---|---|---|"]
    for r in rows:
        if r["suite"] != "open" or "judge" not in r:
            continue
        first = r["top5"][0] if r.get("top5") else ""
        verd = (r["judge"][0]["verdict"] if r["judge"] else "—")
        lines.append("| %s | %s | %s | %s |" % (r["text"][:24], first, verd, r["bad_count"]))
    lines += ["", "## 说明", "",
              "- 第三方模型不是真值；一致率只代表「另一个模型也这么想」。",
              "- 同厂商模型属自我复核，可信度打折（配置里可换别家 base_url）。",
              "- 4 个缺维场景（磁芯/绝缘子/镜片/螺旋桨）不参评。"]
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("report ->", md_path)


def write_blind(rows=None):
    os.makedirs(DOCS, exist_ok=True)
    blind = os.path.join(DOCS, "blind_review.csv")
    key = os.path.join(DOCS, "blind_review_key.csv")
    with open(blind, "w", encoding="utf-8-sig", newline="") as fb, \
         open(key, "w", encoding="utf-8-sig", newline="") as fk:
        wb = csv.writer(fb)
        wk = csv.writer(fk)
        wb.writerow(["suite", "id", "描述", "候选/引擎前五", "评审意见", "评分(0-2)"])
        wk.writerow(["id", "expected"])
        for case in B.CASES:
            if case.get("gap") or not case.get("card"):
                continue
            alive, _ = PV.rank(PV.materials(), case["card"])
            top = [row_short(a) for a in alive[:5]]
            wb.writerow(["bench", case["id"], case.get("text", ""), " / ".join(top), "", ""])
            wk.writerow([case["id"], " / ".join(case.get("expected") or [])])
        for text in OPEN_PROMPTS:
            wb.writerow(["open", text[:12], text, "（生成后填）", "", ""])
    print("blind csv ->", blind)
    print("answer key ->", key)


def write_sources():
    os.makedirs(DOCS, exist_ok=True)
    path = os.path.join(DOCS, "audit_sources.md")
    lines = ["# 公开资料核对清单", "",
             "对每个场景检索「场景关键词 + 材料 选型」，把现实主流材料与来源 URL 填在后面。", "",
             "| 场景 | 建议检索词 | 现实主流材料 | 来源 URL | 与引擎一致? |", "|---|---|---|---|---|"]
    for case in B.CASES:
        if case.get("gap") or not case.get("card"):
            continue
        t = (case.get("text") or case["id"])[:30]
        lines.append("| %s | %s 材料 选型 |  |  |  |" % (case["id"], t))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("sources checklist ->", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="run", choices=["run", "dry-run", "blind", "sources"])
    ap.add_argument("--suite", default="all", choices=["bench", "open", "all"])
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--out", default=os.path.join(DOCS, "audit_third_party"))
    ap.add_argument("--k", type=int, default=0, help="只跑前 k 个场景（0=全部）")
    args = ap.parse_args()

    if args.mode == "blind":
        write_blind()
        return 0
    if args.mode == "sources":
        write_sources()
        return 0

    cfg = load_cfg()
    tp = cfg.get("third_party") or {}
    dry = args.mode == "dry-run"
    if not dry and not (tp.get("enabled") and tp.get("api_key") and tp.get("base_url") and tp.get("model")):
        print("没有配置 third_party（独立模型端点）。")
        print('在 config.json 里加：')
        print('  "third_party": {"base_url": "https://api.xxx.com/v1", "model": "xxx",')
        print('                  "api_key": "sk-...", "enabled": true}')
        print("没有第二家 key 时，可先跑：")
        print("  python build/audit_third_party.py --mode blind     # 导出人工盲审")
        print("  python build/audit_third_party.py --mode sources   # 导出资料核对清单")
        return 2

    if dry:
        n_bench = sum(1 for c in B.CASES if not c.get("gap") and c.get("card"))
        print("dry-run：将发 %d 次 bench 请求 + %d 条 open（每条 1 次生成 + 1 次评审）"
              % (n_bench, len(OPEN_PROMPTS)))
        print("third_party:", tp.get("base_url"), tp.get("model"))
        print("示例请求（bench#1）：")
        print(json.dumps(bench_messages(B.CASES[3])[0]["content"][:200], ensure_ascii=False))
        return 0

    rows = run_suite(tp, args.suite, port=args.port)
    if args.k:
        rows = rows[: args.k]
    s = summarize(rows)
    s["same_vendor"] = bool(tp.get("base_url", "").find("deepseek") >= 0)
    write_report(rows, s, args.out)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
