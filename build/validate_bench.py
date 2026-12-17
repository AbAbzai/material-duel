# -*- coding: utf-8 -*-
"""基准台的校验：schema、确定性、指标阈值。

运行：python validate_bench.py
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "web"))
sys.path.insert(0, HERE)
import preview as PV  # noqa: E402
from bench_cases import CASES  # noqa: E402
import bench  # noqa: E402
import catalog  # noqa: E402

ALL_DIMS = set(PV.materials()[0]["dims"].keys()) | {"成本", "硬度"}  # 成本是单栏，旧两栏已合并
LEGACY_COST = {"材料单价", "制造性"}
TAGS = {f[0] for m in PV.materials() for f in m["fails"]}
# 属性禁项是中性事实，写法固定为「属性:值」，值必须在属性清单里
PROPS = {catalog.PROP_PREFIX + t for t in catalog.PROP_TAGS}
SHORTS = {m["short"] for m in PV.materials()}


def check_schema():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)) == 21, ids
    for c in CASES:
        assert c["expected"], c["id"]
        for s in c["expected"]:
            assert s in SHORTS, "%s: 未知材料 %s" % (c["id"], s)
        assert c["why"], c["id"]
        card = c.get("card")
        if not card:
            assert c.get("scene") in ("hinge", "hot", "shell"), c["id"]
            continue
        total = sum(card["weights"].values())
        assert abs(total - 1) < 1e-6, (c["id"], total)
        for dim in card["weights"]:
            assert dim not in LEGACY_COST, ("别再用两栏成本，请写 成本：" , c["id"], dim)
            assert dim in ALL_DIMS, (c["id"], dim)
        assert card.get("primary") in ALL_DIMS, c["id"]
        for item in card.get("veto") or []:
            assert len(item) in (3, 4), (c["id"], item)
            dim = item[0]
            assert dim not in LEGACY_COST, ("别再用两栏成本，请写 成本：" , c["id"], dim)
            assert dim in ALL_DIMS, (c["id"], dim)
            if len(item) == 4:
                assert item[1] in ("min", "max"), (c["id"], item)
                assert item[2] in (1, 2, 3, 4, 5), (c["id"], item)
            else:
                assert item[1] in (1, 2, 3, 4, 5), (c["id"], item)
        for t in card.get("forbid") or []:
            assert t in TAGS or t in PROPS, (c["id"], t)
        for dim in card.get("dir") or {}:
            assert dim in card["weights"], (c["id"], dim)
    print("schema OK：21 个场景、卡结构与标签均合法")


def snapshot():
    scenes = bench.load_scenes()
    return [bench.run_case(c, scenes) for c in CASES]


def check_determinism():
    a = [json.dumps(r, ensure_ascii=False, sort_keys=True) for r in snapshot()]
    b = [json.dumps(r, ensure_ascii=False, sort_keys=True) for r in snapshot()]
    assert a == b, "两次运行结果不一致"
    print("determinism OK：两次运行逐字段一致")


def check_metrics():
    res = snapshot()
    rankable = [r for r in res if r["class"] != "known_gap"]
    gaps = [r for r in res if r["class"] == "known_gap"]
    for g in gaps:
        assert g["gap"], g["id"]
        print("known gap：%s —— %s" % (g["id"], g["gap"]))
    n = len(rankable)
    top1 = sum(1 for r in rankable if r["hit1"])
    top3 = sum(1 for r in rankable if r["hit3"])
    cat1 = sum(1 for r in rankable if r["hit1_cat"])
    cat3 = sum(1 for r in rankable if r["hit3_cat"])
    need1 = int(0.5 * n + 0.999)
    need3 = int(0.8 * n + 0.999)
    needc1 = int(0.55 * n + 0.999)
    needc3 = int(0.85 * n + 0.999)
    assert top1 >= need1, "精确 top1 %d/%d 低于阈值 %d" % (top1, n, need1)
    assert top3 >= need3, "精确 top3 %d/%d 低于阈值 %d" % (top3, n, need3)
    assert cat1 >= needc1, "品类 top1 %d/%d 低于阈值 %d" % (cat1, n, needc1)
    assert cat3 >= needc3, "品类 top3 %d/%d 低于阈值 %d" % (cat3, n, needc3)
    print("metrics OK：top1 %d/%d、top3 %d/%d、cat-top1 %d/%d、cat-top3 %d/%d、缺口 %d 个"
          % (top1, n, top3, n, cat1, n, cat3, n, len(gaps)))


def main():
    check_schema()
    check_determinism()
    check_metrics()
    print("ALL BENCH CHECKS PASSED")


if __name__ == "__main__":
    main()
