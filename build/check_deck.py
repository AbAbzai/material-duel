# -*- coding: utf-8 -*-
"""擂台牌堆的工程正确性校验：读 web/data/deck.json + 当前规则，逐题重算。

判定标准在 build/deck_spec.py（唯一来源），这里只负责：
1. 读牌堆、调 deck_spec.verify()；
2. 先用几张「故意写错」的假卡自检，确认校验器真的会拦（防止规则被改松而不自知）；
3. 不合格就非零退出，接进 build_all.py --check。

用法：python build/check_deck.py
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(ROOT, "web")):
    if p not in sys.path:
        sys.path.insert(0, p)

import catalog  # noqa: E402
import deck_spec as DS  # noqa: E402
import preview as PV  # noqa: E402

DECK = os.path.join(ROOT, "web", "data", "deck.json")


def load():
    with open(DECK, encoding="utf-8") as f:
        return json.load(f)


def _probe(rounds):
    deck = {"count": len(rounds), "rounds": rounds}
    return DS.verify(deck, PV.materials(), PV.rank, catalog.canon)


def selftest(deck):
    """四种典型坏题必须被拦，否则说明规则松了。"""
    rows = deck["rounds"]
    if not rows:
        return ["牌堆为空，没法自检"]
    base = rows[0]
    out = []
    cases = []

    r = copy.deepcopy(base)
    r["expect_names"] = [x for x in (r.get("expect_names") or []) if catalog.canon(x) != catalog.canon(r["winner"])]
    cases.append(("赢家不在合格清单", [r]))

    r = copy.deepcopy(base)
    r["expect_names"] = list(r.get("expect_names") or []) + [r["b"] if r["winner"] == r["a"] else r["a"]]
    cases.append(("两个选项都合格（歧义题）", [r]))

    r1 = copy.deepcopy(base)
    r2 = copy.deepcopy(base)
    cases.append(("id 重复", [r1, r2]))

    r = copy.deepcopy(base)
    r["scores"] = dict(r["scores"])
    r["scores"]["a"] = round(float(r["scores"]["a"]) + 0.2, 3)
    cases.append(("分数与现算不一致", [r]))

    for name, rounds in cases:
        probs = _probe(rounds)
        if not probs:
            out.append("自检失败：%s 没被拦下来" % name)
    return out


def main():
    deck = load()
    rounds = deck.get("rounds") or []
    print("▸ 牌堆 %d 题 / %d 个场景 / 来源 %s"
          % (len(rounds), len({(r.get("scene") or {}).get("key") for r in rounds}),
             sorted({r.get("source") for r in rounds})))

    bad = selftest(deck)
    if bad:
        for b in bad:
            print("✗ " + b)
        raise SystemExit("牌堆校验器自检没过")

    problems = DS.verify(deck, PV.materials(), PV.rank, catalog.canon)
    if problems:
        print("✗ 有 %d 处工程正确性问题：" % len(problems))
        for p in problems[:20]:
            print("  - " + p)
        if len(problems) > 20:
            print("  …还有 %d 条" % (len(problems) - 20))
        raise SystemExit("牌堆不合格")

    strong = sum(1 for r in rounds if r.get("kind") == "strong")
    dead = sum(1 for r in rounds if r.get("kind") == "dead")
    print("  ✓ 每题都过契约：赢家在人工合格清单、输家不在清单、分数可现算（强题 %d / 出局题 %d）"
          % (strong, dead))
    print("ALL DECK CHECKS PASSED")


if __name__ == "__main__":
    main()
