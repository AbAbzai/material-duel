# -*- coding: utf-8 -*-
"""把 Python 里的材料与场景导出成网页可读的 JSON（web/data/）。只读源数据，不改任何现有文件。"""
import json
import os

import build_attrs as ba
import materials_extra as me
import scenario
from catalog import (VERSION, CLASS_ORDER, SUB_ORDER, SUB_CLASS, SUB_TAGS, TAG_SUB, MERITS, MERIT_TAGS,
                     PROPS, PROP_TAGS, PROP_FAMILIES, PROP_PREFIX)

DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DATA = os.path.join(DIR, "web", "data")


def kebab(short):
    return short


def export_materials():
    assert len(ba.MATERIALS) == len(ba.SHORT_NAMES)
    assert len(ba.SHORT_NAMES) == len(me.PRICE) == len(me.MAKE) == len(me.FAIL) == len(me.HARD)
    rows = []
    for mat, short in zip(ba.MATERIALS, ba.SHORT_NAMES):
        assert set(mat["dims"]) == set(ba.DIMS), (short, mat["dims"].keys())
        assert short in me.PRICE and short in me.MAKE and short in me.FAIL, short
        rows.append({
            "id": short,
            "name": mat["name"],
            "short": short,
            "cat": mat["cat"],
            "dims": mat["dims"],
            "price": me.PRICE[short],
            "make": me.MAKE[short],
            "hardness": me.HARD[short],
            "fails": [[mode, bool(mitigated), proc] for mode, mitigated, proc in me.FAIL[short]],
            "strong": mat["strong"],
            "weak": mat["weak"],
            "merits": list(MERITS.get(short, [])),
            "props": list(PROPS[short]),
        })
    merged = "成本与可制造"
    show_dims = [d for d in ba.DIMS if d != merged]
    return {
        "version": VERSION,
        "processes": list(me.PROCESSES),
        "source": "斗蛐蛐 材料基础属性 v%s" % VERSION,
        "dims": ba.DIMS,
        "cost_dims": ["材料单价", "制造性"],
        "merged_dim": merged,
        "split_dims": ["材料单价", "制造性"],
        "hardness_dim": "硬度",
        "radar_dims": [d for d in ba.DIMS] + ["硬度"],
        "radar_labels": ["密度", "高温", "比强度", "尺寸", "导热", "韧性", "疲劳", "成本", "硬度"],
        "weight_dims": show_dims + ["成本", "硬度"],
        "veto_dims": show_dims + ["成本", "硬度"],
        "cost_split_default": {"材料单价": 0.5, "制造性": 0.5},
        "merit_tags": dict(MERIT_TAGS),
        "merit_bonus": {"3": 0.30, "2": 0.20, "1": 0.10},
        "prop_prefix": PROP_PREFIX,
        "prop_families": {fam: list(tags) for fam, tags in PROP_FAMILIES.items()},
        "prop_tags": list(PROP_TAGS),
        "categories": [name for name, _ in ba.CATS],
        "classes": CLASS_ORDER,
        "subs": SUB_ORDER,
        "sub_class": SUB_CLASS,
        "sub_tags": SUB_TAGS,
        "tag_sub": TAG_SUB,
        "materials": rows,
    }


def export_scenes():
    known_dims = set(ba.DIMS) | {"材料单价", "制造性", "硬度"}
    out = []
    for sc in scenario.SCENARIOS:
        assert abs(sum(sc["weights"].values()) - 1.0) < 1e-9
        for dim in sc["weights"]:
            assert dim in known_dims, (sc["key"], dim)
        for dim, line, _ in sc.get("veto", []):
            assert dim in ba.DIMS and 1 <= line <= 5
        out.append({
            "key": sc["key"],
            "name": sc["name"],
            "brief": sc["brief"],
            "weights": sc["weights"],
            "primary": sc["primary"],
            "veto": [[dim, line, reason] for dim, line, reason in sc.get("veto", [])],
            "forbid": sorted(sc.get("forbid", [])),
            "bias": {k: [v, reason] for k, (v, reason) in sc["bias"].items()},
            "expect": sc["expect"],
            "issues": sc.get("issues", []),
        })
    return {"version": "0.2", "scenes": out}


def rules_block():
    """规则常量：单一来源在 web/prompt.py，前端从 materials.json 的 rules 块读。"""
    import sys as _sys
    _sys.path.insert(0, os.path.join(DIR, "web"))
    import prompt as P
    import score as S

    return {
        "grades": ["很低", "低", "中", "高", "很高"],
        "score": {g: i + 1 for i, g in enumerate(["很低", "低", "中", "高", "很高"])},
        "score_map": dict(S.SCORE),
        "tiers": {k: dict(v) for k, v in P.TIERS.items()},
        "tier_aliases": dict(P.TIER_ALIASES),
        "merit_bonus": dict(P.MERIT_BONUS),
        "bias_cats": list(P.BIAS_CATS),
        "default_split": dict(P.DEFAULT_SPLIT),
        "weight_dims": list(P.ALL_DIMS),
        "veto_dims": list(P.VETO_DIMS),
    }


def main():
    os.makedirs(WEB_DATA, exist_ok=True)
    materials = export_materials()
    materials["rules"] = rules_block()
    scenes = export_scenes()
    with open(os.path.join(WEB_DATA, "materials.json"), "w", encoding="utf-8") as f:
        json.dump(materials, f, ensure_ascii=False, indent=1)
    with open(os.path.join(WEB_DATA, "scenes.json"), "w", encoding="utf-8") as f:
        json.dump(scenes, f, ensure_ascii=False, indent=1)
    print(f"materials: {len(materials['materials'])} | scenes: {len(scenes['scenes'])} -> {WEB_DATA}")


if __name__ == "__main__":
    main()
