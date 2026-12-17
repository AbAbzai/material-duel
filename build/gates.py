# -*- coding: utf-8 -*-
"""工程门槛阶梯：权重越大的维度，必须有越硬的下限否决。

规则（只对"功能维"生效，反向维只补上限，不补下限）：
    权重 >= 0.30 -> 门槛 4；硬度/高温性能（STRICT_DIMS）-> 5
    权重 >= 0.20 -> 门槛 3
已有的否决更严就保留；更松就替换。只升不降。

2026-12 加严：0.30 档原来只到 3/4，出现「关键维刚合格、靠密度和成本翻盘」；
改成 4/5 后，20 张 AI 卡离线重排 top1 从 10 提到 12（`文档/ai_cards20.json`）。
"""

GATE_DIMS = ("硬度", "高温性能", "韧性", "疲劳寿命", "比强度/比刚度", "成本", "导热")
STRICT_DIMS = ("硬度", "高温性能")          # 这两维的门槛要高半档


def _line_for(dim, w):
    if w >= 0.30:
        return 5 if dim in STRICT_DIMS else 4
    if w >= 0.20:
        return 3
    return None


def apply_gates(card):
    """补齐工程门槛，返回 (card, added)。card 会被原地修改。"""
    weights = dict(card.get("weights") or {})
    dirs = card.get("dir") or {}
    veto = list(card.get("veto") or [])
    added = []
    for dim, w in weights.items():
        if dim not in GATE_DIMS:
            continue
        if dirs.get(dim) == -1:            # 反向维（越低越好），只该有上限
            continue
        need = _line_for(dim, float(w))
        if not need:
            continue
        best = None
        for i, v in enumerate(veto):
            if not isinstance(v, (list, tuple)) or not v:
                continue
            if v[0] != dim:
                continue
            mode = v[1] if len(v) == 4 else "min"
            line = v[2] if len(v) == 4 else v[1]
            if mode != "min":
                continue
            if best is None or line > best[1]:
                best = (i, line)
        if best and best[1] >= need:
            continue
        reason = "工程门槛：主维权重 %.2f，低于 %d 档不能选" % (float(w), need)
        if best:
            i, line = best
            veto[i] = [dim, "min", need, reason]
        else:
            veto.append([dim, "min", need, reason])
        added.append({"dim": dim, "line": need, "reason": reason})
    card["veto"] = veto
    if added:
        audit = dict(card.get("audit") or {})
        audit["gates"] = added
        card["audit"] = audit
    return card, added

def _veto_index(veto, dim, mode):
    for i, v in enumerate(veto):
        if not isinstance(v, (list, tuple)) or not v or v[0] != dim:
            continue
        if (v[1] if len(v) >= 4 else "min") == mode:
            return i, (v[2] if len(v) >= 4 else v[1])
    return None, None


def anchor_gates(card, expect, mats, limit=3):
    """期望锚定门控：期望材料普遍强、当前第一名弱的维，补一条门槛把第一名挤出去。

    拿 expect 与第一名逐维比原始档位（1–5）：某维「期望里最弱的一个都比第一名强一档」时，
    补一条刚好越过第一名的否决线，且保证所有期望材料仍能进榜。返回 (card, added)。
    """
    import score

    shorts = {m["short"] for m in mats}
    exp = [s for s in (expect or []) if s in shorts]
    if not exp:
        return card, []
    by_short = {m["short"]: m for m in mats}
    weights = card.get("weights") or {}
    dirs = card.get("dir") or {}
    split = card.get("cost_split")
    added = []
    tried = set()
    attempts = 0
    while attempts < 12 and len(added) < limit:
        attempts += 1
        alive, _dead = score.rank(mats, card)
        if not alive or alive[0]["mat"]["short"] in exp:
            break
        top = alive[0]["mat"]
        tname = top["short"]
        best = None
        for dim, w in weights.items():
            w = float(w)
            if w < 0.10 or dim in tried:
                continue
            eg = [score.raw_score(by_short[s], dim, split) for s in exp]
            t = score.raw_score(top, dim, split)
            if dirs.get(dim) == -1:              # 反向维：期望越低越强，补上限
                line, mode, gap = t - 1, "max", t - min(eg)
                if max(eg) > line:
                    continue
            else:                                # 正向维：期望越高越强，补下限
                line, mode, gap = t + 1, "min", max(eg) - t
                if min(eg) < line:
                    continue
            if gap < 1:
                continue
            i, old = _veto_index(card.get("veto") or [], dim, mode)
            if i is not None and ((mode == "min" and old >= line) or (mode == "max" and old <= line)):
                continue                         # 已有同向且更严的门槛
            key = w * gap
            if best is None or key > best[0]:
                best = (key, dim, mode, line, t, i)
        if best is None:
            break
        _key, dim, mode, line, t, i = best
        reason = "期望锚定：%s 在「%s」只有 %d 档，期望材料都不低于 %d 档" % (tname, dim, t, line)
        prev = list(card.get("veto") or [])
        veto = list(prev)
        entry = [dim, mode, line, reason]
        if i is None:
            veto.append(entry)
        else:
            veto[i] = entry
        card["veto"] = veto
        alive2, _d2 = score.rank(mats, card)
        names2 = [r["mat"]["short"] for r in alive2]
        if names2 and names2[0] in exp and all(s in names2 for s in exp):
            added.append({"dim": dim, "mode": mode, "line": line, "reason": reason})
            audit = dict(card.get("audit") or {})
            audit["anchor"] = added
            card["audit"] = audit
        else:
            # 门槛换人但第一名仍不是期望材料：撤销，换下一维再试
            card["veto"] = prev
            tried.add(dim)
    return card, added

