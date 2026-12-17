# -*- coding: utf-8 -*-
"""生成「下注擂台」的 15 轮：场景描述词 + 左右两个材料 + 胜率/赔率。

每轮有一个「判据」权重（基准权重随机偏 ±35%），结算按判据算。
赔率 = 0.92 / 胜率，允许小于 1（押大热门赢了也会净亏）。
输出：web/data/bets.json
"""
import io
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(ROOT, "web")):
    if p not in sys.path:
        sys.path.insert(0, p)

import bench  # noqa: E402
import catalog  # noqa: E402
import bench_cases  # noqa: E402
import preview as PV  # noqa: E402

SKIP = {"magnetic_core", "insulator", "optic_lens", "propeller"}
OUT = os.path.join(ROOT, "web", "data", "bets.json")
SEED = 20261202
JITTER = 0.35
SAMPLES = 200
P_MIN, P_MAX = 0.05, 0.95
ODDS_MIN, ODDS_MAX = 0.9, 5.0
N_TIGHT, N_LOPSIDED = 10, 5


def jitter_weights(weights, rng, amp=JITTER):
    keys = list(weights)
    for _ in range(20):
        vals = {}
        for k in keys:
            vals[k] = max(0.01, float(weights[k]) * (1.0 + rng.uniform(-amp, amp)))
        s = sum(vals.values())
        if s > 0:
            return {k: round(vals[k] / s, 6) for k in keys}
    return dict(weights)


def shift_of(base, new):
    best = 0.0
    for k, v in base.items():
        b = float(v)
        if b > 0:
            best = max(best, abs(new.get(k, b) - b) / b)
    return best


def odds_of(p):
    return max(ODDS_MIN, min(ODDS_MAX, round(0.92 / p, 2)))


def p_of(a, b, card, rng, samples=SAMPLES):
    win = 0.0
    for _ in range(samples):
        sc = dict(card)
        sc["weights"] = jitter_weights(card["weights"], rng)
        ra, rb = PV.evaluate(a, sc), PV.evaluate(b, sc)
        if ra.get("veto") and rb.get("veto"):
            win += 0.5
        elif ra.get("veto"):
            continue
        elif rb.get("veto"):
            win += 1.0
        else:
            d = ra["score"] - rb["score"]
            win += 1.0 if d > 1e-9 else (0.5 if abs(d) <= 1e-9 else 0.0)
    return win / float(samples)


def make(c, a, b, gap, idx):
    card = c["card"]
    ma, mb = a["mat"], b["mat"]
    raw = p_of(ma, mb, card, random.Random(SEED + idx * 13))
    p = min(max(raw, P_MIN), P_MAX)
    judge_w = jitter_weights(card["weights"], random.Random(SEED + 7 + idx * 13))
    judge = dict(card)
    judge["weights"] = judge_w
    ra, rb = PV.evaluate(ma, judge), PV.evaluate(mb, judge)
    top5 = [{"short": r["mat"]["short"], "score": round(float(r["score"]), 3)}
            for r in PV.rank(c["mats"], judge)[0][:5]]
    expect = [catalog.canon(x) for x in c["case"].get("expected") or []]
    winner = a["short"] if ra["score"] > rb["score"] else b["short"]
    return {
        "text": (c["case"].get("text") or judge.get("name") or c["case"]["id"]).strip(),
        "scene": {
            "key": judge.get("key"),
            "name": judge.get("name") or c["case"]["id"],
            "weights": card.get("weights") or {},
            "veto": judge.get("veto") or [],
            "forbid": judge.get("forbid") or [],
            "dir": judge.get("dir") or {},
            "cost_split": judge.get("cost_split") or {"材料单价": 0.5, "制造性": 0.5},
        },
        "a": a["short"], "b": b["short"],
        "p": round(p, 3),
        "p_raw": round(raw, 3),
        "odds": {"a": odds_of(p), "b": odds_of(1.0 - p)},
        "judge": {"weights": judge_w, "shift": round(shift_of(card["weights"], judge_w), 3),
                  "scores": {"a": round(float(ra["score"]), 3), "b": round(float(rb["score"]), 3)}},
        "scores": {"a": round(float(ra["score"]), 3), "b": round(float(rb["score"]), 3)},
        "top5": top5,
        "close": gap < 0.15,
        "source": "bank",
        "winner": winner,
        "expect_names": expect,
        "verified": catalog.canon(winner) in expect,
    }


def main():
    scenes = bench.load_scenes()
    mats = PV.materials()
    rng = random.Random(SEED)
    cands = []
    for case in bench_cases.CASES:
        if case["id"] in SKIP:
            continue
        card = dict(bench.card_of(case, scenes))
        card.setdefault("key", case["id"])
        card.setdefault("name", case.get("text") or case["id"])
        card.pop("bias", None)
        alive, _dead = PV.rank(mats, card)
        if len(alive) < 5:
            continue
        items = [{"short": r["mat"]["short"], "score": round(float(r["score"]), 3), "mat": r["mat"]}
                 for r in alive]
        cands.append({"case": case, "card": card, "mats": mats, "items": items})

    tight, lopsided = [], []
    for c in cands:
        items = c["items"]
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                gap = items[i]["score"] - items[j]["score"]
                if 0.02 <= gap <= 0.25:
                    tight.append((c, items[i], items[j], gap))
                elif 0.30 <= gap <= 0.65:
                    lopsided.append((c, items[i], items[j], gap))
    rng.shuffle(tight)
    rng.shuffle(lopsided)

    rounds, used = [], set()
    for bucket, need in ((tight, N_TIGHT), (lopsided, N_LOPSIDED)):
        taken = 0
        for c, a, b, gap in bucket:
            if taken >= need:
                break
            key = (c["case"]["id"], a["short"], b["short"])
            if key in used:
                continue
            rounds.append(make(c, a, b, gap, len(rounds)))
            used.add(key)
            taken += 1
    if len(rounds) < 15:
        raise SystemExit("可下注轮次不足 15（拿到 %d）" % len(rounds))

    for i, r in enumerate(rounds, 1):
        r["id"] = "bet-%02d" % i
    out = {"version": 2, "count": len(rounds), "seed": SEED, "samples": SAMPLES,
           "jitter": JITTER, "rounds": rounds}
    with io.open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    ps = sorted(r["p_raw"] for r in rounds)
    low = sum(1 for r in rounds if min(r["odds"].values()) < 1)
    print("bets: %d, p_raw %s, odds<1 %d" % (len(rounds), ps, low))


if __name__ == "__main__":
    main()
