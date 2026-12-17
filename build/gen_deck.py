# -*- coding: utf-8 -*-
"""出牌：每场景 3 题（2 道强题 + 1 道出局题），赢家必须是手写合格清单里的材料。

规则（2026-12-03 与用户定稿）：
- 强题：赢家 ∈ expected∩alive；对手存活；分差 0.45–0.90。
- 出局题：赢家同上；对手在基准卡下被否决；分差 ≥0.30（不足时取出局者里分最高的）。
- 凑不满 3 题的场景直接跳过（当前为热端 / 模具刃口 / 耐磨衬板）。
- 同一赢家最多当 2 次答案。
输出 web/data/deck.json
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(ROOT, "web")):
    if p not in sys.path:
        sys.path.insert(0, p)

import bench  # noqa: E402
import bench_cases  # noqa: E402
import deck_cases  # noqa: E402
import catalog  # noqa: E402
import deck_spec as DS  # noqa: E402
import preview as PV  # noqa: E402

SKIP_GAP = {"magnetic_core", "insulator", "optic_lens", "propeller"}
# 凑不满 2 强 + 1 出局；food_hose 2026-12 成本压到 0.30 后只剩 4 种存活，凑不出强题
# brake 也跳过：汽车踏板工程答案是钢/锻铝，但引擎里钛合金靠比强度 0.30 就能第一，
# 而成本只有 3 档差（钢 5 档 vs 钛 2 档）—— 只要把成本抬到能让钢赢，塑料（POM/PP）
# 就会靠密度+成本窜到第一。这个场景在现有维度下做不出工程正确的题，只留在 bench 压测。
DECK_SKIP = {"hot", "tool_die", "wear_liner", "food_hose"}
OUT = os.path.join(ROOT, "web", "data", "deck.json")
# 题目标准只在 deck_spec.py 里定义，这里只引用，别再写第二套阈值
STRONG_LO, STRONG_HI = DS.STRONG_LO, DS.STRONG_HI
DEAD_LO = DS.DEAD_LO
MAX_AS_WINNER = DS.MAX_AS_WINNER
PER_SCENE = DS.PER_SCENE


def scene_of(card, case):
    return {
        "key": card.get("key") or case["id"],
        "name": card.get("name") or case["id"],
        "weights": card.get("weights") or {},
        "primary": card.get("primary"),
        "veto": card.get("veto") or [],
        "forbid": card.get("forbid") or [],
        "dir": card.get("dir") or {},
        "cost_split": card.get("cost_split") or {"材料单价": 0.5, "制造性": 0.5},
    }


def build_round(case, card, source, kind, w, o, gap, rank, top5, expect, seq):
    return {
        "id": "%s-%s-%d" % (case["id"], kind, seq),
        "source": source,
        "kind": kind,
        "verified": True,
        "text": (case.get("text") or card.get("name") or case["id"]).strip(),
        "scene": scene_of(card, case),
        "a": w["mat"]["short"],
        "b": o["mat"]["short"],
        "scores": {"a": round(float(w["score"]), 3), "b": round(float(o["score"]), 3)},
        "winner": w["mat"]["short"],
        "winner_rank": rank,
        "expect_names": sorted(expect),
        "top5": top5,
        "gap": round(gap, 3),
        "gap_floor": STRONG_LO if kind == "strong" else DEAD_LO,
        "dead": {"a": bool(w.get("veto")), "b": bool(o.get("veto"))},
    }


def rounds_for(case, card, mats, source, counts):
    alive, dead = PV.rank(mats, card)
    if not alive:
        return []
    expect = {catalog.canon(x) for x in (case.get("expected") or [])}
    top5 = [{"short": r["mat"]["short"], "score": round(float(r["score"]), 3)} for r in alive[:5]]
    rank = {r["mat"]["short"]: i + 1 for i, r in enumerate(alive)}
    eligible = [r for r in alive[:10] if catalog.canon(r["mat"]["short"]) in expect]  # 合格且在前 10

    # 强题候选：(赢家, 对手, 分差)，对手存活
    strong = []
    for w in eligible:
        ws = float(w["score"])
        for o in alive:
            if o["mat"]["short"] == w["mat"]["short"]:
                continue
            if catalog.canon(o["mat"]["short"]) in expect:
                continue          # 两个选项都合格＝歧义题，不许进擂台
            gap = ws - float(o["score"])
            if STRONG_LO <= gap <= STRONG_HI:
                strong.append((w, o, gap))
    # 偏好：分差靠近 0.6 的题更有教学价值；其次对手更强（分高）
    strong.sort(key=lambda t: (counts.get(t[0]["mat"]["short"], 0),
                               abs(t[2] - 0.6), -float(t[1]["score"])))

    dead_pairs = []
    for w in eligible:
        ws = float(w["score"])
        cand = [o for o in dead
                if ws - float(o["score"]) >= DEAD_LO
                and catalog.canon(o["mat"]["short"]) not in expect]
        if not cand:
            continue
        o = max(cand, key=lambda r: float(r["score"]))
        dead_pairs.append((w, o, ws - float(o["score"])))

    made = []
    used_winners = {}
    for w, o, gap in strong:
        if len([r for r in made if r["kind"] == "strong"]) >= 2:
            break
        ww = w["mat"]["short"]
        if used_winners.get(ww, 0) >= 2:      # 同场景同一赢家最多 2 次
            continue
        if counts.get(ww, 0) >= MAX_AS_WINNER:
            continue
        if any(r["a"] == ww and r["b"] == o["mat"]["short"] for r in made):
            continue
        seq = sum(1 for r in made if r["kind"] == "strong") + 1
        made.append(build_round(case, card, source, "strong", w, o, gap,
                                rank[ww], top5, expect, seq))
        counts[ww] = counts.get(ww, 0) + 1
        used_winners[ww] = used_winners.get(ww, 0) + 1
    if sum(1 for r in made if r["kind"] == "strong") < 2:
        return []
    # 出局题优先用还没当过答案的赢家；若不够，允许复用（同题不同对手）
    dead_pairs.sort(key=lambda t: (counts.get(t[0]["mat"]["short"], 0),
                                   0 if t[0]["mat"]["short"] not in used_winners else 1,
                                   -float(t[0]["score"])))
    if dead_pairs:
        w, o, gap = dead_pairs[0]
        made.append(build_round(case, card, source, "dead", w, o, gap,
                                rank[w["mat"]["short"]], top5, expect, 1))
        counts[w["mat"]["short"]] = counts.get(w["mat"]["short"], 0) + 1
    if sum(1 for r in made if r["kind"] == "dead") < 1:
        return []
    return made


def main():
    scenes = bench.load_scenes()
    mats = PV.materials()
    rounds = []
    counts = {}
    scenes_used = []
    for case in list(bench_cases.CASES) + list(deck_cases.CASES):
        cid = case["id"]
        if cid in SKIP_GAP or cid in DECK_SKIP:
            continue
        if cid in {c.get("id") for c in bench_cases.CASES}:
            card = dict(bench.card_of(case, scenes))
        else:
            card = dict(case["card"])
        card.setdefault("key", cid)
        card.setdefault("name", case.get("text") or cid)
        card.pop("bias", None)
        made = rounds_for(case, card, mats, "bank", counts)
        if len(made) < 3:
            continue
        rounds.extend(made)
        scenes_used.append(cid)

    if len(rounds) != 102 or len(scenes_used) != 34:
        raise SystemExit("牌堆规模变了：%d 轮 / %d 场景（界面按 102 轮 / 34 场景做的）"
                         % (len(rounds), len(scenes_used)))

    out = {
        "version": 2,
        "count": len(rounds),
        "sources": {"bank": len(rounds)},
        "rules": {
            "per_scene": PER_SCENE,
            "strong": [STRONG_LO, STRONG_HI],
            "dead_min_gap": DEAD_LO,
            "winner": "expected ∩ alive",
            "max_as_winner": MAX_AS_WINNER,
            "skipped": sorted(DECK_SKIP),
            "contract": "build/deck_spec.py",
        },
        "rounds": rounds,
    }
    problems = DS.verify(out, mats, PV.rank, catalog.canon)
    if problems:
        raise SystemExit("牌堆不合格（%d 处，前 5 条）：%s"
                         % (len(problems), "；".join(problems[:5])))
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, indent=1))
    print("deck.json: %d 轮 / %d 场景" % (len(rounds), len(scenes_used)))


if __name__ == "__main__":
    main()
