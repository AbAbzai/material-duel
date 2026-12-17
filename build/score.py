# -*- coding: utf-8 -*-
"""判定规则唯一实现（Python 侧）。

规则只在这里写一次：
- scenario.py（生成文档、bench 对照）与 web/preview.py（服务端自审）都调用本模块；
- 浏览器侧仍是 web/engine.js（因为要在浏览器里跑），由 validate_web.py 用
  「同一批随机卡 → Python 与 JS 逐名逐分比对」把它钉住。

数据形状（与 web/data/materials.json 一致）：
    {"short": 短名, "name": 卡面名, "cat": 0..4, "dims": {九维: "很高".."很低"},
     "price": 1..10（10＝最便宜）, "make": 1..5, "hardness": 1..5,
     "fails": [[模式, 有无对策, 工艺], ...]}

卡片形状：{"weights": {...}, "primary": 维度, "dir": {维度: -1},
           "veto": [[维度, 档位, 理由] 或 [维度, "min"|"max", 档位, 理由]],
           "forbid": [标签或小类], "bias": {短名: [±1, 理由]},
           "cost_split": {"材料单价": a, "制造性": b}}

权重只有 9 个键：7 个展示维 + 成本 + 硬度。成本只占一栏，
栏内按 cost_split 把分给「材料单价 / 制造性」，避免两栏各占一个权重槽位。
旧卡的 材料单价/制造性/成本与可制造 会在 normalize_card 里合并进来。
"""
SCORE = {"很高": 5, "高": 4, "中": 3, "低": 2, "很低": 1}
GRADE_OF = {5: "很高", 4: "高", 3: "中", 2: "低", 1: "很低"}
SHOW7 = ("密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性", "导热", "韧性", "疲劳寿命")
COST = "成本"
HARD = "硬度"
WEIGHT_DIMS = SHOW7 + (COST, HARD)
COST_KEYS = ("材料单价", "制造性")
MERGED = "成本与可制造"
# 属性禁项的前缀（目录层定义在 catalog.PROP_PREFIX；本模块不 import catalog，validate_props 会断言两边一致）
PROP_PREFIX = "属性:"
DEFAULT_SPLIT = {"材料单价": 0.5, "制造性": 0.5}
# 材料单价是 10 档（10＝最便宜），其余维 5 档；折算成同一 5 分制后再加权。
PRICE_MAX = 10


def clean_split(split):
    """把 cost_split 规整成两项和为 1；不合法就回退 5:5。"""
    if not isinstance(split, dict):
        return dict(DEFAULT_SPLIT)
    try:
        a = float(split.get("材料单价", 0) or 0)
        b = float(split.get("制造性", 0) or 0)
    except (TypeError, ValueError):
        return dict(DEFAULT_SPLIT)
    if a < 0 or b < 0 or (a + b) <= 0:
        return dict(DEFAULT_SPLIT)
    return {"材料单价": a / (a + b), "制造性": b / (a + b)}


def normalize_card(card):
    """把旧写成两栏的卡合并成「成本」一栏，并补齐 cost_split（幂等）。"""
    out = dict(card or {})
    w = dict(out.get("weights") or {})
    migrated = bool(out.get("migrated"))
    dropped = list(out.get("migrated_veto") or [])

    p = w.pop("材料单价", None)
    m = w.pop("制造性", None)
    g = w.pop(MERGED, None)
    added = 0.0
    derived = None
    if p is not None or m is not None:
        pp = float(p or 0)
        mm = float(m or 0)
        added += pp + mm
        if pp + mm > 0:
            derived = {"材料单价": pp / (pp + mm), "制造性": mm / (pp + mm)}
        migrated = True
    if g is not None:
        added += float(g)
        migrated = True
    if added:
        w[COST] = round(float(w.get(COST) or 0) + added, 6)

    split = clean_split(derived or out.get("cost_split") or DEFAULT_SPLIT)

    veto = []
    for item in out.get("veto") or []:
        if item and item[0] in COST_KEYS + (MERGED,):
            dropped.append(item[0])
            continue
        veto.append(item)

    # 同一维既要求「≥ A 档」又要求「≤ B 档」且 A > B：两条矛盾，谁都过不去。
    # 保留工程底线那条（min），丢掉更松的那条（max）——模型经常把成本写成这种自打架的形态。
    def _gate(item):
        four = len(item) >= 4
        return (item[0],
                item[1] if four else "min",
                float(item[2] if four else item[1]))

    floors = {}
    for item in veto:
        if item:
            dim, mode, line = _gate(item)
            if mode == "min":
                floors[dim] = max(floors.get(dim, -1e9), line)
    kept = []
    conflicts = []
    for item in veto:
        if item:
            dim, mode, line = _gate(item)
            if mode == "max" and dim in floors and floors[dim] >= line:
                conflicts.append(item)
                continue
        kept.append(item)
    veto = kept

    primary = out.get("primary")
    if primary in COST_KEYS + (MERGED,):
        primary = COST
    dirs = {k: v for k, v in (out.get("dir") or {}).items()
            if k not in COST_KEYS + (MERGED,)}

    out.update(weights=w, veto=veto, primary=primary, dir=dirs, cost_split=split)
    if migrated:
        out["migrated"] = True
    if dropped:
        out["migrated_veto"] = sorted(set(dropped))
    if conflicts:
        out["veto_conflicts"] = conflicts

    # 「必须有」：同一属性既禁又必须，等于把材料全灭。必须有是更强的意图，
    # 所以删掉冲突的禁项并记一笔（卡还能用，页面能解释为什么删）。
    req = []
    for item in out.get("require") or []:
        if isinstance(item, str) and item.startswith(PROP_PREFIX):
            v = item[len(PROP_PREFIX):]
            if v and item not in req:
                req.append(item)
    if req:
        out["require"] = req
        clash = [t for t in (out.get("forbid") or []) if t in req]
        if clash:
            out["forbid"] = [t for t in (out.get("forbid") or []) if t not in req]
            out["require_conflicts"] = clash
    else:
        out.pop("require", None)
    return out


def price_score(mat):
    """材料单价 10 档折回 5 分制（1–5），保证与其余维同量纲。"""
    return mat["price"] * (5.0 / PRICE_MAX)


def raw_score(mat, dim, split=None):
    """某材料在某维的原始档位分（1–5）。成本栏按 split 合成。"""
    if dim == COST:
        s = split or DEFAULT_SPLIT
        return s.get("材料单价", 0.5) * price_score(mat) + s.get("制造性", 0.5) * mat["make"]
    if dim == "材料单价":
        return price_score(mat)
    if dim == "制造性":
        return mat["make"]
    if dim == HARD:
        return mat["hardness"]
    if dim == MERGED:
        return (price_score(mat) + mat["make"]) / 2
    return SCORE.get(mat["dims"].get(dim), 0)


def is_legacy(card):
    return MERGED in (card.get("weights") or {}) or bool(card.get("migrated"))


def dim_score(mat, dim, dirs, split=None):
    """方向修正后的分数：dir[dim] == -1 表示越小越好。"""
    base = raw_score(mat, dim, split)
    if dirs and dirs.get(dim) == -1:
        return 6 - base
    return base


def _round3(x):
    """与 engine.js 的 round3 对齐：四舍五入（Math.round 语义），避免两端差 0.001。"""
    import math
    return math.floor(x * 1000 + 0.5) / 1000


def require_props(card):
    """「必须有」的属性值（卡里同样带「属性:」前缀，AND 语义）。

    无效条目（没前缀、空值、重复）直接忽略，不报错——调用方（AI 卡）已经过校验。
    """
    out = []
    for item in card.get("require") or []:
        if isinstance(item, str) and item.startswith(PROP_PREFIX):
            v = item[len(PROP_PREFIX):]
            if v and v not in out:
                out.append(v)
    return out


def expand_forbid(card, sub_tags):
    """禁项拆成两组：失效标签集合 fails、属性值集合 props（大类在入口处已拒绝）。

    卡里属性禁项带前缀（"属性:导电"），材料数据里是裸值（mat["props"]），
    所以这里去掉前缀分开放；两类命中都直接出局，但属性没有 mitigated 放行。
    """
    fails = set()
    props = set()
    subs = sub_tags or {}
    for item in card.get("forbid") or []:
        if item.startswith(PROP_PREFIX):
            props.add(item[len(PROP_PREFIX):])
        elif item in subs:
            fails.update(subs[item])
        else:
            fails.add(item)
    return {"fails": fails, "props": props}


def evaluate(mat, card, sub_tags=None, forbid=None):
    """单材料的分数与否决。forbid 可预展开（{"fails": set, "props": set}）以避免重复计算。"""
    card = normalize_card(card)
    dirs = card.get("dir")
    split = card.get("cost_split")
    total = 0.0
    for dim, w in card.get("weights", {}).items():
        total += w * dim_score(mat, dim, dirs, split)
    b = (card.get("bias") or {}).get(mat["short"])
    bias = b[0] if b else 0
    bias_reason = b[1] if b else ""

    veto = None
    for item in card.get("veto") or []:
        four = len(item) >= 4
        dim = item[0]
        mode = item[1] if four else "min"
        line = item[2] if four else item[1]
        reason = item[3] if four else item[2]
        value = raw_score(mat, dim, split)
        hit = value > line if mode == "max" else value < line
        if hit:
            # 四舍五入（half-up）：成本原值常有 .5，Python 内置 round 是银行家舍入，会和 JS 的 Math.round 对不上
            grade = GRADE_OF.get(int(value + 0.5), str(value))
            veto = ("%s过高（%s），%s" % (dim, grade, reason)) if mode == "max" \
                else ("%s=%s，%s" % (dim, grade, reason))
            break
    if not veto:
        if forbid is None:
            forbid = expand_forbid(card, sub_tags)
        for mode, mitigated in [(f[0], f[1]) for f in mat["fails"]]:
            if mode in forbid["fails"] and not mitigated:
                veto = "失效：" + mode
                break
    if not veto:
        # 属性是客观事实，没有「有对策可放行」这回事，所以不看 mitigated
        for prop in mat.get("props") or []:
            if prop in forbid["props"]:
                veto = "属性不符：" + prop
                break
    if not veto:
        # 「必须有」：缺任一必需属性即出局，同样不看 mitigated
        for need in require_props(card):
            if need not in (mat.get("props") or []):
                veto = "缺少属性：" + need
                break
    return {"mat": mat, "base": _round3(total), "bias": bias,
            "bias_reason": bias_reason, "score": _round3(total + bias), "veto": veto,
            "legacy": is_legacy(card), "cost_split": split}


def explain(mat, card, sub_tags=None):
    """分数构成：每维 权重×档位分 的贡献，降序；供弹层解释用。"""
    card = normalize_card(card)
    dirs = card.get("dir") or {}
    split = card.get("cost_split")
    items = []
    for dim, w in (card.get("weights") or {}).items():
        g = dim_score(mat, dim, dirs, split)
        items.append({"dim": dim, "w": w, "grade": g,
                      "contrib": _round3(w * g)})
    items.sort(key=lambda x: -x["contrib"])
    ev = evaluate(mat, card, sub_tags)
    raw_total = sum(it["w"] * it["grade"] for it in items)
    return {"score": ev["score"], "base": _round3(raw_total), "bias": ev["bias"],
            "bias_reason": ev["bias_reason"], "veto": ev["veto"],
            "contributions": items,
            "total_contrib": _round3(raw_total)}


def soften_to_alive(card, mats, sub_tags=None, target=6, limit=8, only_empty=True):
    """门槛把材料全毙光时的有界兜底：把最卡的那条门槛放宽一档，直到上榜单。

    与 server.relax_over_veto 的分工：那个只在 3 档以上试一次；模型几条门槛一叠加
    （如「硬度≥3 且 高温≥3 且 导热≥3 且 成本≥3」），62 种材料会被全毙，只能一路降到 1 档。
    每次挑「放宽后存活最多」的那条，最多 limit 次；改动写进 audit.softened 与 note。
    """
    card = dict(card)
    veto = [list(x) for x in (card.get("veto") or [])]
    need = require_props(card)
    need_pool = [m for m in mats if all(n in (m.get("props") or []) for n in need)] if need else []
    if need:
        # 「必须有」本身就把候选压到一两种功能材料，不能按 6 种去放宽，
        # 否则会把所有门槛摊平、最后变成「什么都能选」
        target = max(1, min(target, len(need_pool)))
    alive, _dead = rank(mats, card, sub_tags)
    if only_empty and alive:
        return card
    if veto and len(alive) >= target:
        return card

    def _viol(items):
        # 必需材料还违反了几条门槛：只放宽一条可能不够（PZT 同时被疲劳、尺寸卡住），
        # 用这个当第二判据，允许「存活仍是 0 但违反条数变少」的一步
        if not need_pool:
            return 0
        n = 0
        for m in need_pool:
            for it in items:
                four = len(it) >= 4
                dim, mode = it[0], (it[1] if four else "min")
                line = it[2] if four else it[1]
                v = raw_score(m, dim, card.get("cost_split"))
                if (v > line) if mode == "max" else (v < line):
                    n += 1
        return n

    steps = []
    cur = (len(alive), -_viol(veto))
    for _ in range(limit):
        if len(alive) >= target:
            break
        best = None
        for i, item in enumerate(veto):
            four = len(item) >= 4
            mode = item[1] if four else "min"
            li = 2 if four else 1
            line = int(round(float(item[li])))
            if need:
                # 「必须有」只剩一两种材料时，一档一档挪常常一直是 0 存活
                # （如 PZT 疲劳 2 档、门槛 4 档），所以直接扫到能放行的档位
                # 从「最接近原门槛」的档位开始试，避免一路放宽到 1 档
                cands = list(range(line - 1, 0, -1)) if mode == "min" else list(range(line + 1, 6))
            else:
                cands = [line - 1 if mode == "min" else line + 1]
            for cand in cands:
                if not 1 <= cand <= 5:
                    continue
                trial = [list(x) for x in veto]
                trial[i][li] = cand
                a2, d2 = rank(mats, dict(card, veto=trial), sub_tags)
                key = (len(a2), -_viol(trial))
                if best is None or key > best[0]:
                    best = (key, i, cand, trial)
        if best is None or best[0] <= cur:
            break
        cur, i, new, trial = best
        n = cur[0]
        old = veto[i]
        four = len(old) >= 4
        steps.append({"dim": old[0],
                      "mode": old[1] if four and old[1] == "max" else "min",
                      "from": int(round(float(old[2] if four else old[1]))),
                      "to": new, "alive": n})
        veto = trial
        card["veto"] = veto
        alive, _dead = rank(mats, card, sub_tags)
    if steps:
        card["audit"] = dict(card.get("audit") or {}, softened=steps)
        txt = "、".join("%s %s→%s" % (s["dim"], s["from"], s["to"]) for s in steps)
        prev = card.get("note")
        card["note"] = "；".join([x for x in (prev,) if x] + ["自动放宽门槛：" + txt])

    # 「必须有」的材料被禁项全毙光（如 PZT 被「退极化」否掉）：禁项让位，否则交空榜
    dropped = []
    if need and need_pool and not alive:
        fb = [t for t in (card.get("forbid") or []) if not str(t).startswith(PROP_PREFIX)]
        for _ in range(3):
            if alive:
                break
            pick = None
            for tag in fb:
                if tag in dropped:
                    continue
                trial = [t for t in (card.get("forbid") or []) if t != tag]
                a2, d2 = rank(mats, dict(card, forbid=trial), sub_tags)
                if len(a2) > len(alive):
                    pick = (tag, a2, d2)
                    break
            if pick is None:
                break
            tag, a2, d2 = pick
            dropped.append(tag)
            card["forbid"] = [t for t in (card.get("forbid") or []) if t != tag]
            alive, _dead = a2, d2
        if dropped:
            card["audit"] = dict(card.get("audit") or {})
            card["audit"]["softened_forbid"] = dropped
            prev = card.get("note")
            card["note"] = "；".join([x for x in (prev,) if x] +
                                    ["自动放宽禁项：" + "、".join(dropped) + "（必须有材料全被它毙掉）"])
    return card


def _sorted_alive(alive, card, idx):
    """进榜排序：总分 → 主维度 → 成本（末位 tie-breaker）→ 材料序号。"""
    split = card.get("cost_split")
    alive.sort(key=lambda r: (-r["score"],
                              -dim_score(r["mat"], card.get("primary"), card.get("dir"), split),
                              -raw_score(r["mat"], COST, split),
                              idx[r["mat"]["short"]]))
    for i, r in enumerate(alive):
        r["rank"] = i + 1
    return alive


def rank(mats, card, sub_tags=None):
    """返回 (进榜, 出局)；进榜按 总分 → 主维度 → 成本（末位 tie-breaker）→ 材料序号 排序。

    成本只在你追我赶的最后一步破同分：把成本提到主维度之前（哪怕只在 0.25 的近分窗口内）
    实测会把 bench top1 从 17/20 打到 13/20，便宜材料会顶掉工程上更对的材料。
    门槛全毙光的兜底不在这里（rank 保持严格），见 soften_to_alive。
    """
    card = normalize_card(card)
    forbid = expand_forbid(card, sub_tags)
    idx = {m["short"]: i for i, m in enumerate(mats)}
    rows = [evaluate(m, card, forbid=forbid) for m in mats]
    alive = [r for r in rows if not r["veto"]]
    _sorted_alive(alive, card, idx)
    dead = sorted([r for r in rows if r["veto"]], key=lambda r: -r["score"])
    return alive, dead


def veto_text(veto):
    """把否决详情压成表格里的一格短文案。"""
    if not veto:
        return ""
    if veto.startswith("失效："):
        return "出局：" + veto[3:].split("，")[0]
    return "出局：" + veto.split("，")[0].replace("=", " ")
