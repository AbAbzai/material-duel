"""属性标签校验。

属性标签是「中性的客观事实」（导电/透明/铁磁/压电……），只能作硬筛（否决），
不参与打分。口径见 build/catalog.py 的 PROP_FAMILIES / PROP_TAGS / PROPS。

三条检查：
  1) 62 种材料在 电性 / 光学 / 磁性 三族里各恰好取一个值，且属于该族；
     功能族的值必须在 PROP_FAMILIES["功能"] 里。PROP_TAGS 与各族并集一致。
  2) 所有卡（bench / 场景 / 网页场景 / 牌堆）的 forbid 与 require 里，属性必须写成
     「属性:值」且值在 PROP_TAGS 里；禁止裸写属性值（会和优点标签「绝缘」「透明」混淆）。
  3) web/data/materials.json 每行的 props 与 catalog.PROPS 逐名一致，顶层
     prop_prefix / prop_tags / prop_families 与 catalog 一致。

改了 catalog 的属性表、或往卡里加属性禁项后，跑
    python build/validate_props.py
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB = os.path.join(ROOT, "web")
for p in (HERE, WEB):
    if p not in sys.path:
        sys.path.insert(0, p)

import catalog as C  # noqa: E402
import score as S  # noqa: E402

MUST_ONE = ("电性", "光学", "磁性")


def check_tables():
    bad = []
    tags = set(C.PROP_TAGS)
    union = set()
    for fam, vals in C.PROP_FAMILIES.items():
        union |= set(vals)
    if union != tags:
        bad.append("PROP_TAGS 与各族并集不一致：多 %s / 少 %s"
                   % (sorted(tags - union), sorted(union - tags)))
    seen = {}
    for fam, vals in C.PROP_FAMILIES.items():
        for v in vals:
            if v in seen:
                bad.append("属性值 %s 同时出现在 %s 与 %s 两族" % (v, seen[v], fam))
            seen[v] = fam
    for short in C.SHORT_NAMES:
        props = C.PROPS.get(short)
        if props is None:
            bad.append("%s：没有属性" % short)
            continue
        if len(set(props)) != len(props):
            bad.append("%s：属性有重复：%s" % (short, list(props)))
        vals = set(props)
        unknown = vals - tags
        if unknown:
            bad.append("%s：属性不在清单里：%s" % (short, sorted(unknown)))
        for fam in MUST_ONE:
            got = vals & set(C.PROP_FAMILIES[fam])
            if len(got) != 1:
                bad.append("%s：%s 族应恰好一个，实得 %s" % (short, fam, sorted(got)))
    return bad


def _cards():
    """所有带 forbid / require 的卡：来源、禁项列表、必须有列表。"""
    out = []
    import bench_cases as BC
    for case in BC.CASES:
        c = case.get("card") or {}
        out.append(("build/bench_cases.py:%s" % case.get("id"),
                    c.get("forbid") or [], c.get("require") or []))
    import scenario as SC
    for sc in SC.SCENARIOS:
        out.append(("build/scenario.py:%s" % sc.get("key"),
                    sc.get("forbid") or [], sc.get("require") or []))
    p = os.path.join(WEB, "data", "scenes.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        for sc in data.get("scenes") or []:
            out.append(("web/data/scenes.json:%s" % sc.get("key"),
                        sc.get("forbid") or [], sc.get("require") or []))
    p = os.path.join(WEB, "data", "deck.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            deck = json.load(f)
        for rd in deck.get("rounds") or []:
            sc = rd.get("scene") or {}
            out.append(("web/data/deck.json:%s" % rd.get("id"),
                        sc.get("forbid") or [], sc.get("require") or []))
    return out


def check_cards():
    bad = []
    tags = set(C.PROP_TAGS)

    def scan(src, field, seq):
        for t in seq:
            if not isinstance(t, str):
                bad.append("%s：%s 不是字符串：%r" % (src, field, t))
                continue
            if t.startswith(C.PROP_PREFIX):
                val = t[len(C.PROP_PREFIX):]
                if val not in tags:
                    bad.append("%s：属性标签「%s」不在清单里" % (src, t))
            elif t in tags:
                bad.append("%s：属性值「%s」必须带前缀，写成「%s%s」" % (src, t, C.PROP_PREFIX, t))

    for src, forbid, require in _cards():
        scan(src, "forbid", forbid)
        scan(src, "require", require)
    return bad


def check_export():
    p = os.path.join(WEB, "data", "materials.json")
    if not os.path.exists(p):
        return ["web/data/materials.json 不存在，先跑 build/export_data.py"]
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    bad = []
    rows = data.get("materials") or []
    if len(rows) != len(C.MATERIALS):
        bad.append("materials.json 材料数 %d，catalog 是 %d（重跑 build/export_data.py）"
                   % (len(rows), len(C.MATERIALS)))
    for row in rows:
        short = row.get("short")
        if short not in C.PROPS:
            bad.append("materials.json：catalog 里没有材料 %r" % short)
            continue
        if tuple(row.get("props") or ()) != C.PROPS[short]:
            bad.append("%s：materials.json 的 props %s 与 catalog %s 不一致"
                       % (short, list(row.get("props") or ()), list(C.PROPS[short])))
    if data.get("prop_prefix") != C.PROP_PREFIX:
        bad.append("materials.json 的 prop_prefix 是 %r，应为 %r"
                   % (data.get("prop_prefix"), C.PROP_PREFIX))
    if list(data.get("prop_tags") or []) != list(C.PROP_TAGS):
        bad.append("materials.json 的 prop_tags 与 catalog 不一致")
    fam = data.get("prop_families") or {}
    for name, vals in C.PROP_FAMILIES.items():
        if list(fam.get(name) or []) != list(vals):
            bad.append("materials.json 的 prop_families[%s] 与 catalog 不一致" % name)
    if S.PROP_PREFIX != C.PROP_PREFIX:
        bad.append("score.PROP_PREFIX 是 %r，应为 %r" % (S.PROP_PREFIX, C.PROP_PREFIX))
    return bad


def main():
    fails = 0
    for name, fn in (("属性表", check_tables), ("卡里的属性禁项", check_cards),
                     ("导出数据", check_export)):
        bad = fn()
        if bad:
            fails += len(bad)
            print("[X] %s：%d 个问题" % (name, len(bad)))
            for b in bad[:20]:
                print("    - " + b)
        else:
            print("[v] %s" % name)
    if fails:
        raise SystemExit("属性校验失败：%d 个问题" % fails)
    print("ALL PROPS CHECKS PASSED")


if __name__ == "__main__":
    main()
