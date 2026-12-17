# -*- coding: utf-8 -*-
"""Python 侧的数据加载 + 结果体检（算分本身在 score.py）。

- 数据源固定 web/data/materials.json，只读；
- `rank/evaluate/dim_score/veto_text` 直接复用 score.py，保持旧签名不变；
- `diagnose/top` 是服务端「结果回灌自审」用的附加分析。
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "materials.json")

import sys
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "build"))
import score as S  # noqa: E402

SCORE = S.SCORE
GRADE_OF = S.GRADE_OF
COST_KEYS = S.COST_KEYS

_DATA = None


def dataset(path=DATA):
    """整份材料数据（含 dims/classes/sub_tags 等元信息）。"""
    global _DATA
    if _DATA is None or _DATA[0] != path:
        with open(path, encoding="utf-8") as f:
            _DATA = (path, json.load(f))
    return _DATA[1]


def materials(path=DATA):
    return dataset(path)["materials"]


def raw_score(mat, dim):
    return S.raw_score(mat, dim)


def is_legacy(card):
    return S.is_legacy(card)


def dim_score(mat, dim, dirs):
    return S.dim_score(mat, dim, dirs)


def evaluate(mat, card):
    return S.evaluate(mat, card, sub_tags=dataset().get("sub_tags"))


def rank(mats, card):
    return S.rank(mats, card, sub_tags=dataset().get("sub_tags"))


def soften(card, target=6):
    """门槛全毙光时的有界兜底（见 score.soften_to_alive）。"""
    return S.soften_to_alive(card, materials(), dataset().get("sub_tags"), target=target)


def veto_text(veto):
    return S.veto_text(veto)


CAT_NAMES = ("金属", "无机", "有机", "复合", "功能")


def veto_label(v):
    """把 3/4 元组否决转成一句可读文案（也接受已成句的 str）。"""
    if isinstance(v, str):
        return v
    if len(v) >= 4:
        line = GRADE_OF.get(v[2], v[2])
        return "%s %s %s（%s）" % (v[0], "高于" if v[1] == "max" else "低于", line, v[3])
    if len(v) == 3:
        return "%s 低于 %s（%s）" % (v[0], GRADE_OF.get(v[1], v[1]), v[2])
    return str(v)


def explain(mat, card):
    return S.explain(mat, card, sub_tags=dataset().get("sub_tags"))


def top2_diff(card):
    """前两名在各维贡献上的差距（取差最大的三维），供自审核对主维是否选错。"""
    alive, _dead = rank(materials(), card)
    if len(alive) < 2:
        return None
    a, b = alive[0]["mat"], alive[1]["mat"]
    ea = {x["dim"]: x["contrib"] for x in explain(a, card)["contributions"]}
    eb = {x["dim"]: x["contrib"] for x in explain(b, card)["contributions"]}
    dims = sorted(set(ea) | set(eb), key=lambda d: -abs(ea.get(d, 0) - eb.get(d, 0)))[:3]
    return {"a": a["short"], "b": b["short"],
            "pairs": [(d, ea.get(d, 0), eb.get(d, 0)) for d in dims]}


def veto_kills(card):
    """每条否决单独试跑，返回 [(否掉的数量, veto)]，降序。"""
    mats = materials()
    rows = []
    for v in card.get("veto") or []:
        one = dict(card)
        one["veto"] = [v]
        _alive, dead = rank(mats, one)
        rows.append((len(dead), v))
    rows.sort(key=lambda x: -x[0])
    return rows


def fragile_top(card):
    """把权重最高的两维各 ±10% 跑 4 组，若第一名出现 ≥3 种，说明排序对权重敏感。"""
    w = card.get("weights") or {}
    if len(w) < 4:
        return None
    top = sorted(w.items(), key=lambda kv: -kv[1])[:2]
    mats = materials()
    names = []
    for fa in (0.9, 1.1):
        for fb in (0.9, 1.1):
            ww = dict(w)
            ww[top[0][0]] = top[0][1] * fa
            ww[top[1][0]] = top[1][1] * fb
            tot = sum(ww.values()) or 1.0
            c = dict(card)
            c["weights"] = {k: v / tot for k, v in ww.items()}
            alive, _dead = rank(mats, c)
            if alive:
                names.append(alive[0]["mat"]["short"])
    uniq = list(dict.fromkeys(names))
    return uniq if len(uniq) >= 3 else None



def diagnose(card, ranked=None):
    """结果体检：只看卡里的数值与排名，不做任何词表匹配。返回 [{code, text}]。"""
    mats = materials()
    if ranked is None:
        ranked = rank(mats, card)
    alive, _dead = ranked
    w = card.get("weights") or {}
    dirs = card.get("dir") or {}
    flags = []

    light = w.get("密度优势", 0) + w.get("比强度/比刚度", 0)
    if w.get("密度优势", 0) >= 0.15 and w.get("比强度/比刚度", 0) >= 0.15 and light >= 0.35:
        flags.append({"code": "light_double",
                      "text": "轻量维合计 %.2f：密度与比强度都在奖励「轻」，等于算了两遍" % light})

    top5 = [r["mat"]["short"] for r in alive[:5]]
    expect = card.get("expect") or ""
    if isinstance(expect, list):
        expect = "、".join(expect)
    tokens = [t for t in re.split(r"[、,，;；/ ]+", expect) if len(t) >= 2]
    hits = [m["short"] for m in mats
            if any(t in m["short"] or t in m["name"] or m["short"] in t for t in tokens)]
    missed = [h for h in hits if h not in top5]
    if hits and len(missed) == len(hits):
        flags.append({"code": "expect_miss",
                      "text": "预期提到的 %s 一个都没进前五（实际前五：%s）"
                              % ("、".join(missed[:4]), "、".join(top5))})

    cands = [c for c in (card.get("candidates") or [])]
    if len(cands) >= 2 and alive:
        top3 = [r["mat"]["short"] for r in alive[:3]]
        if not (set(cands) & set(top3)):
            flags.append({"code": "cand_miss",
                          "text": "候选（%s）一个都没进前三（实际前三：%s）：改门槛/权重让候先进，或换候选"
                                  % ("、".join(cands), "、".join(top3))})

    if alive:
        first = alive[0]
        for dim, weight in w.items():
            if weight >= 0.15 and dim_score(first["mat"], dim, dirs) <= 2:
                flags.append({"code": "top_weak",
                              "text": "第一名 %s 在「%s」只有%s档（权重 %.2f），却拿了第一"
                                      % (first["mat"]["short"], dim,
                                         GRADE_OF.get(dim_score(first["mat"], dim, dirs), "低"),
                                         weight)})
                break

    # —— 过度否决：存活太少、整类灭绝、某条否决杀太多 ——
    dead_rows = ranked[1]
    if len(alive) < 10:
        flags.append({"code": "over_veto",
                      "text": "只有 %d 个材料过了门槛（池子 62 个），否决明显过严" % len(alive)})
        total_by_cat, dead_by_cat = {}, {}
        for m in mats:
            c = m.get("cat")
            total_by_cat[c] = total_by_cat.get(c, 0) + 1
        for r in dead_rows:
            c = r["mat"].get("cat")
            dead_by_cat[c] = dead_by_cat.get(c, 0) + 1
        wipes = [c for c, n in total_by_cat.items()
                 if n >= 3 and dead_by_cat.get(c, 0) == n]
        if wipes:
            names = [CAT_NAMES[c] for c in wipes if isinstance(c, int) and c < len(CAT_NAMES)]
            if names:
                flags.append({"code": "category_wipe",
                              "text": "整类灭绝：%s 一个都没活下来" % "、".join(names)})
        kills = veto_kills(card)
        if kills and kills[0][0] >= 10:
            n, v = kills[0]
            flags.append({"code": "veto_cost",
                          "text": "单条否决「%s」就否掉了 %d 个材料" % (veto_label(v), n)})

    # —— 主维写错：某一维独占 / 排序对权重敏感 ——
    hi = [(d, x) for d, x in w.items() if x > 0.40]
    if hi:
        d, x = max(hi, key=lambda kv: kv[1])
        flags.append({"code": "dominant",
                      "text": "「%s」权重 %.2f 超过 0.40，结果几乎由单一维决定" % (d, x)})
    frag = fragile_top(card)
    if frag:
        flags.append({"code": "rank_fragile",
                      "text": "权重 ±10% 后第一名会在 %s 之间换人" % "、".join(frag[:4])})
    return flags


def top(card, n=5):
    """前 n 名 + 权重最高的两个维度档位，供自审 prompt 使用。"""
    mats = materials()
    alive, dead = rank(mats, card)
    dirs = card.get("dir") or {}
    key_dims = sorted(card.get("weights", {}).items(), key=lambda kv: -kv[1])[:2]
    out = []
    for r in alive[:n]:
        mat = r["mat"]
        dims = []
        for dim, w in key_dims:
            dims.append((dim, dim_score(mat, dim, dirs), round(w, 3)))
        out.append({"short": mat["short"], "score": r["score"], "mat": mat,
                    "key_dims": dims, "veto": None})
    return out, {"alive": len(alive), "dead": len(dead)}


if __name__ == "__main__":
    import io
    card = json.load(io.open(os.path.join(HERE, "data", "scenes.json"), encoding="utf-8"))["scenes"][0]
    rows, meta = top(card)
    print(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False))


def to_short(name):
    """全名/别名 -> 短名（复用 catalog 的归一表）。"""
    try:
        import sys as _s, os as _o
        _s.path.insert(0, _o.path.join(HERE, "..", "build"))
        import catalog
        return catalog.to_short(name)
    except Exception:
        return name
