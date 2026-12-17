# -*- coding: utf-8 -*-
"""生成「AI 出题」擂台：用本机后端把 bench 描述编译成规则卡，再出 15 轮。

- 赔率暂固定 1.90 / 1.90（p_raw 只作展示）。
- 允许「一方在基准卡下已出局」的局（kind=dead_mix），用来展示否决线。
输出：web/data/bets_ai.json
"""
import hashlib
import io
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(ROOT, "web")):
    if p not in sys.path:
        sys.path.insert(0, p)

import bench_cases  # noqa: E402
import preview as PV  # noqa: E402
import catalog  # noqa: E402
import score  # noqa: E402

API = os.environ.get("MATERIAL_AI_URL", "http://127.0.0.1:8123/api/scene")
OUT = os.path.join(ROOT, "web", "data", "bets_ai.json")
CACHE = os.path.join(HERE, ".cache_bets_ai.json")
REPORT = os.path.join(ROOT, "文档", "bets_ai_report.json")
SEED = 20261203
SAMPLES = 200
JITTER = 0.35
ODDS = 1.90
WANT = 15
MIN_DEAD_MIX = 4
MAX_CALLS = 40


def load_cache():
    try:
        with io.open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(c):
    with io.open(CACHE, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=1)


def fetch_card(text, cache):
    key = hashlib.sha1(text.encode("utf-8")).hexdigest()
    if key in cache:
        return cache[key]
    last = None
    for _ in range(3):
        body = json.dumps({"text": text, "nocache": True}).encode("utf-8")
        req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.load(r)
        except Exception as e:  # 网络/JSON 解不开
            last = str(e)[:80]
            time.sleep(2.0)
            continue
        time.sleep(1.7)
        if d.get("ok") and isinstance(d.get("card"), dict):
            cache[key] = d["card"]
            return d["card"]
        last = (d.get("error") or {}).get("code", "?")
        time.sleep(2.0)
    raise RuntimeError(last or "failed")


def jitter(weights, rng, amp=JITTER):
    out = {}
    for k, v in weights.items():
        out[k] = max(0.01, float(v) * (1.0 + rng.uniform(-amp, amp)))
    s = sum(out.values())
    return {k: v / s for k, v in out.items()}


def p_of(a, b, card, rng, samples=SAMPLES):
    win = 0.0
    for _ in range(samples):
        sc = dict(card)
        sc["weights"] = jitter(card["weights"], rng)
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


def shift_of(base, new):
    best = 0.0
    for k, v in base.items():
        b = float(v)
        if b > 0:
            best = max(best, abs(new.get(k, b) - b) / b)
    return best


def make(case, card, ra, rb, kind, idx, mats):
    rng = random.Random(SEED + idx * 131)
    p = p_of(ra["mat"], rb["mat"], card, rng)
    judge = dict(card)
    judge["weights"] = jitter(card["weights"], random.Random(SEED + 7 + idx * 131))
    alive, _ = PV.rank(mats, judge)
    top5 = [{"short": r["mat"]["short"], "score": round(float(r["score"]), 3)} for r in alive[:5]]
    ja = PV.evaluate(ra["mat"], judge)
    jb = PV.evaluate(rb["mat"], judge)
    expect = [catalog.canon(x) for x in (case.get("expected") or [])]
    winner = ra["mat"]["short"] if ja["score"] > jb["score"] else rb["mat"]["short"]
    return {
        "id": "aibet-%02d" % (idx + 1),
        "text": (case.get("text") or "").strip(),
        "scene": {
            "key": card.get("key"),
            "name": card.get("name") or case["id"],
            "weights": card.get("weights") or {},
            "veto": card.get("veto") or [],
            "forbid": card.get("forbid") or [],
            "dir": card.get("dir") or {},
            "cost_split": card.get("cost_split") or {"材料单价": 0.5, "制造性": 0.5},
        },
        "a": ra["mat"]["short"], "b": rb["mat"]["short"],
        "p": round(min(max(p, 0.05), 0.95), 3),
        "p_raw": round(p, 3),
        "odds": {"a": ODDS, "b": ODDS},
        "judge": {
            "weights": judge["weights"],
            "shift": round(shift_of(card["weights"], judge["weights"]), 3),
            "scores": {"a": round(float(ja["score"]), 3), "b": round(float(jb["score"]), 3)},
        },
        "scores": {"a": round(float(ja["score"]), 3), "b": round(float(jb["score"]), 3)},
        "top5": top5,
        "close": abs(ra["score"] - rb["score"]) < 0.15,
        "source": "ai",
        "kind": kind,
        "winner": winner,
        "expect_names": expect,
        "verified": catalog.canon(winner) in expect,
        "gate": {
            "aliveA": not ra["veto"], "aliveB": not rb["veto"],
            "expected": ra["mat"]["short"] in case["expected"] or rb["mat"]["short"] in case["expected"],
            "p": round(p, 3),
        },
    }


def main():
    cache = load_cache()
    mats = PV.materials()
    rounds, tried, skipped = [], 0, {}
    calls = 0
    for case in bench_cases.CASES:
        if len(rounds) >= WANT or calls >= MAX_CALLS:
            break
        if case.get("gap") or not case.get("text"):
            continue
        tried += 1
        try:
            card = dict(fetch_card(case["text"], cache))
            card.pop("bias", None)  # 赌局只看纯性能，和题库一致
            calls += 1
        except Exception as e:
            skipped["api:%s" % case["id"]] = str(e)[:60]
            continue
        alive, dead = PV.rank(mats, card)
        if len(alive) < 3:
            skipped[case["id"]] = "alive<3"
            continue
        exp = list(case["expected"])
        if not any(r["mat"]["short"] in exp for r in alive):
            skipped[case["id"]] = "no_expected_alive"
            continue
        # alive_alive：第 1 名 vs 第 3 名
        if len(rounds) < WANT:
            rounds.append(make(case, card, alive[0], alive[min(2, len(alive) - 1)], "alive_alive", len(rounds), mats))
        # dead_mix：第 1 名 vs 分数最高的出局材料
        if dead and len(rounds) < WANT:
            rounds.append(make(case, card, alive[0], dead[0], "dead_mix", len(rounds), mats))
    save_cache(cache)

    dead_mix = sum(1 for r in rounds if r["kind"] == "dead_mix")
    out = {"version": 3, "count": len(rounds), "seed": SEED, "samples": SAMPLES,
           "jitter": JITTER, "odds_fixed": ODDS, "source": "ai", "rounds": rounds}
    with io.open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    rep = {"tried": tried, "calls": calls, "rounds": len(rounds), "dead_mix": dead_mix,
           "skipped": skipped}
    with io.open(REPORT, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("bets_ai: %d 轮（dead_mix %d），尝试 %d 题，调用 %d 次，赔率固定 %.2f"
          % (len(rounds), dead_mix, tried, calls, ODDS))
    if len(rounds) < WANT:
        print("不足 %d 轮，跳过原因 %s" % (WANT, json.dumps(skipped, ensure_ascii=False)))
    if dead_mix < MIN_DEAD_MIX:
        print("提醒：dead_mix 只有 %d 轮（目标 ≥%d）" % (dead_mix, MIN_DEAD_MIX))


if __name__ == "__main__":
    main()
