# -*- coding: utf-8 -*-
"""自审补丁与结构规则的单元测试（不联网）。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompt as P  # noqa: E402

TAGS = ["腐蚀", "高温氧化", "裂纹", "吸湿"]


def base():
    return {
        "weights": {"硬度": 0.4, "材料单价": 0.3, "制造性": 0.3},
        "primary": "硬度",
        "dir": {"硬度": -1},
        "veto": [],
        "forbid": [],
        "bias": {},
    }


    # expect 必须是材料名数组，且都属于材料清单
    assert isinstance(P.MOCK_CARD.get("expect"), list), P.MOCK_CARD.get("expect")
    meta = P.load_meta()
    shorts = meta[0] if isinstance(meta, tuple) else meta["shorts"]
    assert all(x in shorts for x in P.MOCK_CARD["expect"]), P.MOCK_CARD["expect"]

def main():
    # 1. 结构规则：反向权重 ≥0.2 且无上限否决 → 补一条
    c = P.structural_guard(base())
    assert c["veto"] == [["硬度", "max", 2, "反向权重高，设上限"]], c["veto"]
    assert c["audit"]["applied"], c["audit"]
    # 1b. 已有 max 4（过松）→ 收紧到 2；w=0.25 用 3 档
    loose = base()
    loose["veto"] = [["硬度", "max", 4, "模型写的"]]
    got_loose = P.structural_guard(loose)["veto"]
    assert got_loose == [["硬度", "max", 2, "模型写的"]], got_loose
    mid = base()
    mid["weights"] = {"硬度": 0.25, "材料单价": 0.75}
    assert P.structural_guard(mid)["veto"] == [["硬度", "max", 3, "反向权重高，设上限"]]

    # 2. 权重不足 0.2 → 不补
    low = base()
    low["weights"] = {"硬度": 0.1, "材料单价": 0.9}
    assert P.structural_guard(low)["veto"] == []

    # 3. 已有上限否决 → 不重复
    has = base()
    has["veto"] = [["硬度", "max", 2, "已设"]]
    assert P.structural_guard(has)["veto"] == [["硬度", "max", 2, "已设"]]

    # 3b. 自审补丁可加近差修正；无类别前缀或超 2 条被丢弃
    patched = P.apply_patch(base(), {"bias_add": {
        "低碳钢 Q235": [0.10, "优点：牌号齐全 —— Q235 牌号到处都有"],
        "不锈钢 304": [0.10, "因为更好"],
    }}, ["腐蚀"])
    assert "低碳钢 Q235" in patched["bias"], patched["bias"]
    assert "不锈钢 304" not in patched["bias"], patched["bias"]

    # 4. 两个反向维都补，但总数不超 4
    two = base()
    two["weights"] = {"硬度": 0.3, "导热": 0.3, "材料单价": 0.4}
    two["dir"] = {"硬度": -1, "导热": -1}
    got = P.structural_guard(two)["veto"]
    assert [v[0] for v in got] == ["硬度", "导热"], got
    assert all(v[1] == "max" and v[2] == 2 for v in got), got

    # 5. 补丁：未知权重键、越界档位、未知标签都被丢弃
    patch = {
        "weights": {"硬度": 0.5, "不存在的维度": 0.5},
        "veto_add": [["硬度", "max", 9, "越界"], ["导热", "max", 2, "合理"]],
        "forbid_add": ["不存在的标签", "腐蚀"],
        "dir": {"硬度": 1, "不存在的维度": 1},
        "reason": "测试",
    }
    merged = P.apply_patch(base(), patch, TAGS)
    assert abs(sum(merged["weights"].values()) - 1) < 1e-6, merged["weights"]
    assert "不存在的维度" not in merged["weights"]
    assert [v[0] for v in merged["veto"]] == ["导热"], merged["veto"]
    assert merged["forbid"] == ["腐蚀"], merged["forbid"]
    assert merged["dir"]["硬度"] == 1 and "不存在的维度" not in merged["dir"], merged["dir"]
    assert merged["audit"]["reason"] == "测试", merged["audit"]
    assert merged["audit"]["applied"], merged["audit"]

    # 6. 3 元组补丁按 min 处理
    m2 = P.apply_patch(base(), {"veto_add": [["韧性", 3, "太脆"]]}, TAGS)
    assert m2["veto"] == [["韧性", 3, "太脆"]], m2["veto"]

    # 7. 权重补丁不改主维度以外的东西，且 primary 跟着最大权重走
    m3 = P.apply_patch(base(), {"weights": {"制造性": 0.9}}, TAGS)
    assert m3["primary"] == "制造性", m3["primary"]

    # 8. veto 总数上限 4
    many = base()
    many["veto"] = [["尺寸稳定性", 2, "a"], ["韧性", 2, "b"], ["导热", 2, "c"]]
    m4 = P.apply_patch(many, {"veto_add": [["硬度", "max", 2, "d"], ["导热", "max", 2, "e"]]}, TAGS)
    assert len(m4["veto"]) <= 4, m4["veto"]

    # extract_json 的容错
    dbl = json.dumps(P.mock_reply("ok"), ensure_ascii=False)
    assert P.extract_json(dbl)["card"]["name"], "二次转义解析失败"
    assert P.extract_json('{"a": 1,}') == {"a": 1}
    assert P.extract_json('{“a”: 2}') == {"a": 2}
    # 真实踩过：JSON 后面又贴一段解释（解释里带花括号）→ json.loads 报 Extra data
    assert P.extract_json('{"a": 3}\n以上是卡，参考 {成本: 0.35} 的写法。') == {"a": 3}
    # 连着两个对象：只取第一个
    assert P.extract_json('{"a": 4}{"b": 5}') == {"a": 4}
    # 代码块 + 尾随解释
    assert P.extract_json('```json\n{"a": 6}\n```\n说明：{备注}') == {"a": 6}

    # 权重固定 9 个键（成本一栏）：不含合并维，system 里不能把它当可选键
    assert P.MERGED not in P.ALL_DIMS, P.ALL_DIMS
    assert len(P.ALL_DIMS) == 9, len(P.ALL_DIMS)
    sysmsg = P.build_messages("测试", ["低碳钢 Q235"], ["腐蚀"])[0]["content"]
    for token in ("材料个数不限", "优点：", "0.80", "牌号齐全"):
        assert token in sysmsg, token
    assert len(P.VETO_DIMS) == 9, len(P.VETO_DIMS)
    assert P.MERGED not in P.MOCK_CARD["weights"], P.MOCK_CARD["weights"]
    sysmsg = P.build_messages("测试场景", ["a"], ["腐蚀"])[0]["content"]
    assert "共 9 个" in sysmsg
    assert "成本与可制造" in sysmsg

    # 9. 结果体检：伞架卡触发轻量重复计分 + 头名短板
    import preview as PV
    umbrella = {
        "weights": {"密度优势": 0.20, "比强度/比刚度": 0.20, "韧性": 0.15,
                    "疲劳寿命": 0.15, "尺寸稳定性": 0.10, "制造性": 0.10, "材料单价": 0.10},
        "primary": "密度优势",
        "veto": [["韧性", "min", 2, "不脆断"]],
        "forbid": ["腐蚀", "脆断无预警", "铍毒"],
        "bias": {},
        "expect": "铝合金、不锈钢、碳钢、GFRP 进榜",
    }
    alive, dead = PV.rank(PV.materials(), umbrella)
    codes = {f["code"] for f in PV.diagnose(umbrella, (alive, dead))}
    assert "light_double" in codes, codes

    # 9b. 头名短板：只压硬度且要软，第一名硬度档位必 ≤2
    fake = dict(PV.materials()[0])
    fake["dims"] = dict(fake["dims"])
    fake["dims"]["韧性"] = "很低"
    fake_rank = ([{"mat": fake, "score": 5.0, "bias": 0}], [])
    codes2 = {f["code"] for f in PV.diagnose(
        {"weights": {"韧性": 0.5}, "dir": {}, "veto": [], "forbid": [], "expect": ""}, fake_rank)}
    assert "top_weak" in codes2, codes2

    # 10. 体检不是靠词表：装饰场景不触发任何 flag
    plain = {
        "weights": {"材料单价": 0.4, "制造性": 0.3, "硬度": 0.3},
        "primary": "材料单价", "veto": [], "forbid": [], "bias": {},
        "expect": "",
    }
    a2, d2 = PV.rank(PV.materials(), plain)
    codes2 = {f["code"] for f in PV.diagnose(plain, (a2, d2))}
    assert not (codes2 & {"light_double", "expect_miss", "top_weak"}), codes2

    # 13. 过度否决 / 整类灭绝 / 主导维 三种体检信号
    harsh = {
        "weights": {"硬度": 0.30, "韧性": 0.25, "疲劳寿命": 0.25, "成本": 0.20},
        "primary": "硬度",
        "veto": [["硬度", "min", 5, "刃口"], ["韧性", "min", 4, "抗崩"], ["疲劳寿命", "min", 5, "寿命"]],
        "forbid": ["脆断无预警"], "bias": {}, "expect": "", "cost_split": {"材料单价": .5, "制造性": .5},
    }
    ah, dh = PV.rank(PV.materials(), harsh)
    ch = {f["code"] for f in PV.diagnose(harsh, (ah, dh))}
    assert "over_veto" in ch, (len(ah), ch)
    assert "category_wipe" in ch, ch
    dom = dict(harsh, veto=[], forbid=[],
               weights={"导热": 0.50, "成本": 0.20, "硬度": 0.15, "韧性": 0.15})
    ad, dd = PV.rank(PV.materials(), dom)
    cd = {f["code"] for f in PV.diagnose(dom, (ad, dd))}
    assert "dominant" in cd, cd

    # 14. 结构兜底：任一维 >0.45 被压到 0.40，权重和仍为 1
    guarded = P.structural_guard(dict(dom, weights={"导热": 0.60, "成本": 0.20, "硬度": 0.10, "韧性": 0.10}))
    assert max(guarded["weights"].values()) <= 0.401, guarded["weights"]
    assert abs(sum(guarded["weights"].values()) - 1.0) < 0.01, guarded["weights"]

    # 11. 按体检建议改权重后，PP 不再第一
    fixed = dict(umbrella)
    fixed["weights"] = {"密度优势": 0.10, "比强度/比刚度": 0.30, "韧性": 0.15,
                        "疲劳寿命": 0.15, "尺寸稳定性": 0.10, "制造性": 0.10, "材料单价": 0.10}
    a3, _ = PV.rank(PV.materials(), fixed)
    assert a3[0]["mat"]["short"] != "聚丙烯 PP", a3[0]["mat"]["short"]
    assert sum(1 for r in a3[:5] if r["mat"]["cat"] in (0, 3)) >= 2, [r["mat"]["short"] for r in a3[:5]]


    # 12. 两级标签：小类可作为禁项，大类必须报错
    SHORTS2, TAGS2, _META = P.load_meta()
    soft = {"name": "分类测试", "brief": "仅测试禁项校验",
            "weights": {"硬度": 0.5, "制造性": 0.5}, "primary": "硬度",
            "veto": [], "forbid": ["水介质腐蚀"], "bias": {}}
    got = P.validate_card(dict(soft), SHORTS2, TAGS2)
    assert got["forbid"] == ["水介质腐蚀"], got["forbid"]
    bad = dict(soft, forbid=["化学腐蚀"])
    try:
        P.validate_card(bad, SHORTS2, TAGS2)
    except ValueError as err:
        assert "大类" in str(err), err
    else:
        raise AssertionError("大类作为禁项必须报错")
    # 13. 价格定位档位：按「成本合计」（单价＋制造性）夹取、别名、未知丢弃
    def cost(w):
        return w.get("成本", 0.0) + w.get("材料单价", 0.0) + w.get("制造性", 0.0)

    tbase = {"weights": {"硬度": 0.3, "材料单价": 0.4, "制造性": 0.3}, "primary": "材料单价"}
    bands = (("入门", 0.24, 0.30), ("大众", 0.18, 0.24), ("中端", 0.12, 0.18),
             ("高端", 0.06, 0.12), ("奢侈", 0.00, 0.06))
    # 五档上限都不许超过 COST_CAP，否则「分档」又会变回「三档挤在一起」
    assert all(hi <= P.COST_CAP + 1e-9 for _t, _lo, hi in bands), (bands, P.COST_CAP)
    for tier, lo, hi in bands:
        out, audit = P.apply_tier(tbase, tier)
        c = cost(out["weights"])
        assert lo - 1e-9 <= c <= hi + 1e-9, (tier, out["weights"], c)
        assert abs(sum(out["weights"].values()) - 1) < 1e-9, (tier, out["weights"])
        assert out["weights"].get("成本", 0) > 0, (tier, out["weights"])
        # 手写卡走同一套区间（不再有「手写卡豁免」，否则同一档两种含义）
        mout, _ma = P.apply_tier(tbase, tier, source="manual")
        assert lo - 1e-9 <= cost(mout["weights"]) <= hi + 1e-9, (tier, mout["weights"])
    out_lo, audit_lo = P.apply_tier(tbase, "入门", source="manual")
    assert audit_lo["changed"] and abs(cost(out_lo["weights"]) - 0.30) < 1e-9, out_lo["weights"]
    capped, _ = P.apply_tier(tbase, "入门")
    assert abs(cost(capped["weights"]) - P.COST_CAP) < 1e-9, capped["weights"]
    alias, _ = P.apply_tier(tbase, "豪华")
    assert alias["tier"] == "奢侈", alias.get("tier")
    unknown, unk_audit = P.apply_tier(dict(tbase, tier="糊弄"), None)
    assert unknown.get("tier") is None, unknown.get("tier")
    assert unk_audit and unk_audit["capped"], unk_audit
    assert abs(cost(unknown["weights"]) - P.COST_CAP) < 1e-9, unknown["weights"]
    # 模型漏写价格定位（或写了认不出的档位）也必须封顶，否则 COST_CAP 形同虚设
    no_tier, nt_audit = P.apply_tier({"weights": {"成本": 0.5, "硬度": 0.3, "韧性": 0.2}}, None)
    assert nt_audit and nt_audit["tier"] is None and nt_audit["capped"], nt_audit
    assert abs(no_tier["weights"]["成本"] - P.COST_CAP) < 1e-9, no_tier["weights"]
    assert abs(sum(no_tier["weights"].values()) - 1) < 1e-9, no_tier["weights"]
    # 手写卡没档位时不封顶
    man, man_audit = P.apply_tier({"weights": {"成本": 0.5, "硬度": 0.5}}, None, source="manual")
    assert man_audit and man_audit["capped"], man_audit
    assert abs(man["weights"]["成本"] - P.COST_CAP) < 1e-9, man["weights"]
    both_missing, _ = P.apply_tier({"weights": {"硬度": 0.5, "韧性": 0.5}}, "大众", source="manual")
    c = cost(both_missing["weights"])
    assert 0.18 - 1e-9 <= c <= 0.24 + 1e-9, both_missing["weights"]
    assert abs(sum(both_missing["weights"].values()) - 1) < 1e-9, both_missing["weights"]

    SHORTS3, TAGS3, _META3 = P.load_meta()
    card_tier = P.validate_card({"name": "价位", "weights": {"硬度": 1}, "tier": "高档"}, SHORTS3, TAGS3)
    assert card_tier["tier"] == "高端", card_tier.get("tier")
    card_bad = P.validate_card({"name": "价位2", "weights": {"硬度": 1}, "tier": "糊弄"}, SHORTS3, TAGS3)
    assert card_bad["tier"] is None, card_bad.get("tier")

    print("ALL PROMPT CHECKS PASSED")



def test_parse_analysis():
    shorts = ["304", "316L", "低碳钢 Q235", "石墨", "POM"]
    obj = {"summary": "前两名合理",
           "items": [
               {"short": "304", "verdict": "合理", "why": "耐蚀优先"},
               {"short": "未知材料", "verdict": "合理", "why": "x"},
               {"short": "石墨", "verdict": "瞎写", "why": "轻但脆"},
           ]}
    out = P.parse_analysis(obj, shorts, [])
    assert out and out["summary"] == "前两名合理"
    assert [i["short"] for i in out["items"]] == ["304", "石墨"]
    assert out["items"][1]["verdict"] == "可疑"
    assert P.parse_analysis({"items": []}, shorts, []) is None


def test_drop_unknown_forbid():
    # 模型把维度名当禁项（真实案例：「疲劳」）时只丢这个词，不许整卡作废
    SHORTS2, TAGS2, _META = P.load_meta()
    card = dict(P.MOCK_CARD, forbid=["疲劳", "腐蚀"])
    reply = json.dumps({"card": card, "rationale": ["测试"]}, ensure_ascii=False)
    out, _why = P.parse_reply(reply, SHORTS2, TAGS2)
    assert out["forbid"] == ["腐蚀"], out["forbid"]
    assert out["audit"]["dropped_forbid"] == ["疲劳"], out["audit"]
    # 大类仍然报错（明确的意图错误，不放宽）
    reply2 = json.dumps({"card": dict(P.MOCK_CARD, forbid=["化学腐蚀"])}, ensure_ascii=False)
    try:
        P.parse_reply(reply2, SHORTS2, TAGS2)
    except ValueError as err:
        assert "大类" in str(err), err
    else:
        raise AssertionError("大类作为禁项仍应报错")
    print("drop_unknown_forbid OK")


def test_prop_forbid():
    # 属性标签是中性事实：合法的「属性:值」原样保留，未登记的属性只丢这一条
    SHORTS2, TAGS2, META2 = P.load_meta()
    got = P.validate_card(dict(P.MOCK_CARD, forbid=["属性:导电", "腐蚀"]), SHORTS2, TAGS2)
    assert got["forbid"] == ["属性:导电", "腐蚀"], got["forbid"]
    try:
        P.validate_card(dict(P.MOCK_CARD, forbid=["属性:易燃"]), SHORTS2, TAGS2)
    except ValueError as err:
        assert "未知属性标签" in str(err), err
    else:
        raise AssertionError("未登记的属性值必须报错")
    reply = json.dumps({"card": dict(P.MOCK_CARD, forbid=["属性:易燃", "属性:绝缘", "腐蚀"])},
                       ensure_ascii=False)
    out, _why = P.parse_reply(reply, SHORTS2, TAGS2)
    assert out["forbid"] == ["属性:绝缘", "腐蚀"], out["forbid"]
    assert out["audit"]["dropped_forbid"] == ["属性:易燃"], out["audit"]
    system = P.build_messages("户外高压绝缘子", SHORTS2, TAGS2, META2)[0]["content"]
    assert "属性:导电" in system and "属性:不透明" in system, "系统提示里要有属性词表"
    print("prop forbid OK")


def test_require_prop():
    # 「必须有」：只能写属性、最多 2 条、不许和禁项同一个值
    SHORTS2, TAGS2, META2 = P.load_meta()
    got = P.validate_card(dict(P.MOCK_CARD, require=["属性:压电"]), SHORTS2, TAGS2)
    assert got["require"] == ["属性:压电"], got.get("require")
    for bad, want in ((["压电"], "必须有只能写属性标签"), (["属性:易燃"], "未知属性标签")):
        try:
            P.validate_card(dict(P.MOCK_CARD, require=bad), SHORTS2, TAGS2)
        except ValueError as err:
            assert want in str(err), err
        else:
            raise AssertionError("非法 require 必须报错：%s" % bad)
    try:
        P.validate_card(dict(P.MOCK_CARD, forbid=["属性:绝缘"], require=["属性:绝缘"]), SHORTS2, TAGS2)
    except ValueError as err:
        assert "既禁项又必须有" in str(err), err
    else:
        raise AssertionError("同一属性既禁又必须必须报错")
    try:
        P.validate_card(dict(P.MOCK_CARD, require=["属性:压电", "属性:软磁", "属性:永磁"]), SHORTS2, TAGS2)
    except ValueError as err:
        assert "最多 2 条" in str(err), err
    else:
        raise AssertionError("require 超过 2 条必须报错")
    # 模型回复路径：冲突时删掉禁项那条（必须有更强），并记进 audit
    reply = json.dumps({"card": dict(P.MOCK_CARD, forbid=["属性:绝缘", "腐蚀"], require=["属性:绝缘"])},
                       ensure_ascii=False)
    out, _why = P.parse_reply(reply, SHORTS2, TAGS2)
    assert out["require"] == ["属性:绝缘"], out.get("require")
    assert out["forbid"] == ["腐蚀"], out["forbid"]
    assert out["audit"]["require_conflicts"] == ["属性:绝缘"], out["audit"]
    system = P.build_messages("超声波换能器，PZT 压电陶瓷是核心功能相", SHORTS2, TAGS2, META2)[0]["content"]
    assert '"require"' in system and "属性:压电" in system, "系统提示要教模型用 require"
    print("require prop OK")


def test_merit_tags_slash():
    # 「可粘/复合」是一个整体标签，不能按 / 拆；一条理由带多个标签时要都认出来
    assert P.merit_tags_in("优点：可粘/复合 —— 事实") == ["可粘/复合"], P.merit_tags_in("优点：可粘/复合 —— 事实")
    assert abs(P.merit_want("优点：可粘/复合 —— 事实") - 0.20) < 1e-9
    assert P.merit_tags_in("优点：可粘/复合、透明 —— 事实") == ["可粘/复合", "透明"]
    print("merit tags slash OK")


if __name__ == "__main__":
    test_parse_analysis()
    test_drop_unknown_forbid()
    test_prop_forbid()
    test_require_prop()
    test_merit_tags_slash()

    main()
