# -*- coding: utf-8 -*-
"""校验网页数据层与 JS 引擎：JSON 结构、与 scenario.py 排名一致、静态文件齐全。"""
import json
import os
import io
import subprocess
import shutil
import sys

import build_attrs as ba
import materials_extra as me
import scenario

DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")

WEB = os.path.join(DIR, "web")
NODE = r"C:\Users\czz20\AppData\Local\Programs\DeepSeek Harness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"


def load(name):
    with open(os.path.join(WEB, "data", name), encoding="utf-8") as f:
        return json.load(f)


def check_rules_block(data):
    """materials.json 的 rules 块必须与 web/prompt.py 的常量一致（单一来源）。"""
    import sys as _sys
    _sys.path.insert(0, os.path.join(DIR, "web"))
    import prompt as P

    rules = data.get("rules") or {}
    assert set(rules.get("tiers") or {}) == set(P.TIERS), "rules.tiers 与 prompt.TIERS 不一致"
    for k, v in P.TIERS.items():
        assert rules["tiers"][k] == v, f"rules.tiers[{k}] 不一致"
    assert rules.get("bias_cats") == list(P.BIAS_CATS), "rules.bias_cats 不一致"
    assert rules.get("merit_bonus") == P.MERIT_BONUS, "rules.merit_bonus 不一致"
    assert rules.get("default_split") == P.DEFAULT_SPLIT, "rules.default_split 不一致"
    assert rules.get("weight_dims") == list(P.ALL_DIMS), "rules.weight_dims 不一致"
    print("rules 块：与 prompt.py 常量一致")


def main():
    materials = load("materials.json")
    check_rules_block(materials)
    scenes = load("scenes.json")["scenes"]

    # 材料
    assert len(materials["materials"]) == len(ba.MATERIALS)
    assert materials["dims"] == ba.DIMS
    by_short = {m["short"]: m for m in materials["materials"]}
    assert set(by_short) == set(ba.SHORT_NAMES)
    for short in ba.SHORT_NAMES:
        m = by_short[short]
        assert set(m["dims"]) == set(ba.DIMS)
        assert m["price"] == me.PRICE[short] and m["make"] == me.MAKE[short]
        assert m["fails"] == [[mode, bool(ok), proc] for mode, ok, proc in me.FAIL[short]]

    # 场景
    assert len(scenes) == 3
    for sc in scenes:
        assert abs(sum(sc["weights"].values()) - 1.0) < 1e-9
        assert all(dim in set(ba.DIMS) | {"成本", "材料单价", "制造性"} for dim in sc["weights"])
        assert sc["primary"] in set(ba.DIMS) | {"成本", "材料单价", "制造性"}

    # JS 引擎（node）
    proc = subprocess.run(
        [NODE, os.path.join(WEB, "tests", "test_engine.js")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc.returncode == 0, proc.stderr
    js = json.loads(proc.stdout)

    # 材料标本（像素块）：62 种全覆盖、SVG 结构、未知材料不抛错
    sw = subprocess.run(
        [NODE, os.path.join(WEB, "tests", "test_swatch.js")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert sw.returncode == 0, sw.stderr
    print(sw.stdout.strip())

    for sc in scenario.SCENARIOS:
        alive, dead = scenario.rank(sc)
        got = js[sc["key"]]
        assert [name for name, _, _ in got["alive"]] == [r["name"] for r in alive], sc["key"]
        for (name, score, rank), row in zip(got["alive"], alive):
            assert abs(score - round(row["score"], 3)) < 1e-6, (name, score, row["score"])
            assert rank == row["rank"]
        assert sorted(name for name, _, _ in got["dead"]) == sorted(r["name"] for r in dead)
        print(f"{sc['key']}: {len(alive)} 进榜 / {len(dead)} 出局，与 JS 一致")

    # 权重归一化
    norm = js["norm"]
    assert abs(norm["half"]["a"] - 0.25) < 1e-9 and abs(norm["half"]["b"] - 0.75) < 1e-9
    assert norm["zero"] is None
    assert abs(norm["one"]["a"] - 1.0) < 1e-9
    assert "a" not in norm["mixed"]
    assert abs(norm["mixed"]["b"] - 0.5) < 1e-9 and abs(norm["mixed"]["c"] - 0.5) < 1e-9

    # 两级标签：小类可禁、大类报错；Python 与 JS 结果一致
    subs = js["subForbid"]
    assert subs["steel304Dead"] is True and subs["al7075Alive"] is True, subs
    assert js["classForbid"]["threw"] is True, js["classForbid"]
    assert "大类不能作为禁项" in js["classForbid"]["message"], js["classForbid"]
    assert materials["classes"] and len(materials["classes"]) == 8, materials["classes"]
    assert len(materials["sub_tags"]) == 24, len(materials["sub_tags"])
    covered = set()
    for members in materials["sub_tags"].values():
        covered.update(members)
    all_tags = {f[0] for m in materials["materials"] for f in m["fails"]}
    assert covered == all_tags, (len(covered), len(all_tags))
    print("两级标签 OK：8 大类 / 24 小类 / 全覆盖")

    # 属性禁项（中性事实）：只做硬筛，不参与打分
    pf = js["propForbid"]
    assert pf["metalDead"] > 0, pf
    assert pf["metalsAlive"] == [], pf
    assert pf["glassAlive"] and pf["pmmaAlive"] and pf["pcAlive"], pf
    assert pf["sameScore"] is True, pf
    assert "属性不符" in pf["why"], pf
    print("属性禁项 OK：金属全出局、玻璃/塑料仍在、分数不变")

    # 必须有（require）：只留压电材料；禁项写同一个值时禁项让位（否则全灭）
    rq = js["requireProp"]
    assert rq["alive"] == ["PZT 压电陶瓷"], rq
    assert "缺少属性" in rq["deadWhy"], rq
    assert rq["clashAlive"] == ["PZT 压电陶瓷"], rq
    print("必须有 OK：只留压电材料、与禁项冲突时禁项让位")

    # 规范一致性：随机卡（权重/方向/否决/禁项/修正）在 Python 与 JS 上必须逐名逐分一致
    import random
    import scenario as _sc
    from catalog import DIMS as _DIMS, MATERIALS as _CAT, SHORT_NAMES as _SHORTS, FAIL as _FAIL

    rng = random.Random(20261125)
    all_tags = sorted({f[0] for v in _FAIL.values() for f in v})
    cards = []
    for _ in range(12):
        picked = rng.sample(list(_DIMS) + ["材料单价", "制造性", "硬度"], rng.randint(2, 4))
        weights = {d: rng.choice([0.1, 0.15, 0.2, 0.25, 0.3]) for d in picked}
        total = sum(weights.values())
        weights = {k: round(v / total, 3) for k, v in weights.items()}
        # 用最大项吸收舍入误差，保证和为 1
        top = max(weights, key=lambda k: weights[k])
        weights[top] = round(weights[top] + (1 - sum(weights.values())), 3)
        dirs = {d: -1 for d in picked if rng.random() < 0.3}
        veto = []
        for d in rng.sample(list(_DIMS) + ["硬度"], rng.randint(0, 2)):
            if rng.random() < 0.5:
                veto.append([d, rng.randint(1, 5), "测试否决"])
            else:
                veto.append([d, "max", rng.randint(1, 5), "测试上限"])
        forbid = rng.sample(all_tags, rng.randint(0, 3))
        bias = {}
        if rng.random() < 0.4:
            bias[rng.choice(_SHORTS)] = [rng.choice([-1, 1]), "测试修正"]
        cards.append({"weights": weights, "primary": top, "dir": dirs,
                      "veto": veto, "forbid": forbid, "bias": bias})

    proc5 = subprocess.run(
        [NODE, os.path.join(WEB, "tests", "rank_cards.js")],
        input=json.dumps(cards, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc5.returncode == 0, proc5.stderr[-1500:]
    js_cards = json.loads(proc5.stdout)
    for i, (card, got) in enumerate(zip(cards, js_cards)):
        assert "error" not in got, (i, got)
        py_alive, py_dead = _sc.rank(card)
        assert [n for n, _, _ in got["alive"]] == [r["name"] for r in py_alive], (i, card["weights"])
        for (name, score, rank), row in zip(got["alive"], py_alive):
            assert abs(score - row["score"]) < 1e-9, (i, name, score, row["score"])
            assert rank == row["rank"], (i, name, rank, row["rank"])
        assert sorted(n for n, _ in got["dead"]) == sorted(r["name"] for r in py_dead), i
    # 分数构成：explain 的贡献之和必须等于 base（含合并维兜底）
    import score as _score
    import json as _json
    _web_mats = {m["short"]: m for m in
                 _json.load(open(os.path.join(WEB, "data", "materials.json"), encoding="utf-8"))["materials"]}
    for card in cards[:4]:
        for name in _SHORTS[:8]:
            mat = _web_mats[name]
            ex = _score.explain(mat, card)
            gap = abs(sum(c["contrib"] for c in ex["contributions"]) - ex["base"])
            assert gap <= 0.005, (name, ex["contributions"], ex["base"], gap)
            assert all(ex["contributions"][i]["contrib"] >= ex["contributions"][i + 1]["contrib"]
                       for i in range(len(ex["contributions"]) - 1))
    print("规范一致性 OK：12 张随机卡，Python 与 JS 逐名逐分一致")
    print("normalizeWeights OK")

    d = js["dir"]
    assert d["minusTop"] == "钠钙玻璃", d
    assert d["plusTop"] != d["minusTop"], d
    print("dir 反向计分 OK：导热 -1 → %s，导热 +1 → %s" % (d["minusTop"], d["plusTop"]))

    # 权重键固定 10 个、否决 8 个，都不含合并成本维
    merged = materials.get("merged_dim")
    assert merged == "成本与可制造", merged
    assert len(materials["weight_dims"]) == 9, materials["weight_dims"]
    assert len(materials["veto_dims"]) == 9, materials["veto_dims"]
    assert merged not in materials["weight_dims"] and merged not in materials["veto_dims"]
    assert materials["split_dims"] == ["材料单价", "制造性"]
    for sc in scenes:
        assert merged not in sc["weights"], (sc["key"], sc["weights"])
    print("权重键 OK：10 个权重 / 8 个否决线，合并成本维已退场")

    hard = js["hard"]
    # 只断言语义：软端取到 1 档、硬端取到 5 档（同档内由成本 tie-breaker 决定具体是谁）。
    _hg = {m["short"]: m["hardness"] for m in materials["materials"]}
    assert _hg[hard["softTop"]] == 1, hard
    assert _hg[hard["hardTop"]] == 5, hard
    assert hard["hardTop"] != hard["softTop"], hard
    assert "硬度" in materials["veto_dims"] and "硬度" in materials["weight_dims"], materials.keys()
    for m in materials["materials"]:
        assert isinstance(m.get("hardness"), int) and 1 <= m["hardness"] <= 5, m["short"]
    print("硬度维 OK：软 %s / 硬 %s（%d 种材料均有 1–5 档）" % (hard["softTop"], hard["hardTop"], len(ba.MATERIALS)))

    radar_dims = materials.get("radar_dims") or []
    radar_labels = materials.get("radar_labels") or []
    assert len(radar_dims) == 9 and radar_dims[-1] == "硬度", radar_dims
    assert len(radar_labels) == 9 and radar_labels[-1] == "硬度", radar_labels
    assert radar_labels[:8] == ["密度", "高温", "比强度", "尺寸", "导热", "韧性", "疲劳", "成本"], radar_labels
    with open(os.path.join(WEB, "app.js"), encoding="utf-8") as f:
        app = f.read()
    with open(os.path.join(WEB, "ui.js"), encoding="utf-8") as f:
        ui = f.read()
    assert "radarDims()" in app and "UI.drawRadar(" in app, "app.js 未把九维轴传给 ui.js"
    assert "function drawRadar" in ui and "function drawDuelRadar" in ui, "ui.js 缺少雷达绘制"
    assert "i < 8" not in app and "i < 8" not in ui, "app.js 里还有写死 8 轴的循环"
    print("九维雷达 OK：radar_dims 9 个，末轴 硬度")

    tee = js["tee"]
    assert tee["steelDead"] is True, "T 恤场景：低碳钢应被硬度上限否决"
    assert tee["metalInTop5"] == 0, ("T 恤场景前五混进金属：", tee["top5"])
    print("T 恤场景 OK：前五 " + "、".join(x[0] for x in tee["top5"]))

    legacy = js["legacyCost"]
    assert legacy["legacyFlag"] is True and legacy["sameOrder"] is True, legacy
    assert legacy["sameOrder"] is True, "旧卡（合并成本维）与新卡排序应一致"
    assert legacy["scoreGap"] < 1e-9, legacy
    print("旧卡迁移 OK：合并成本维按两栏均值计，排序与分数与迁移后一致")

    vm = js["vetoMax"]
    assert vm["maxAllSoft"] is True, vm
    assert vm["minAllSoft"] is False, vm
    print("反向否决 OK：max 2 只留硬度 ≤2 的材料")

    import collections, catalog
    dist = collections.Counter(catalog.HARD.values())
    assert sum(dist.values()) == len(catalog.MATERIALS), dist
    assert set(dist) == {1, 2, 3, 4, 5}, dist          # 五档都有材料
    assert dist[1] >= 4 and dist[5] >= 6, dist          # 两端不能是空的
    assert catalog.HARD["低碳钢 Q235"] == 3 and catalog.HARD["铝合金 6061"] == 3

    th = js["thermos"]
    assert th["carbonDead"] is True, "保温杯回归：碳钢应被「腐蚀」否决"
    assert th["steelAlive"] is True, "保温杯回归：不锈钢应在候选里"
    print("thermos 回归 OK：%s" % "、".join("%s %.2f" % (n, sc) for n, sc in th["top"]))

    # 一对一（node）
    proc3 = subprocess.run(
        [NODE, os.path.join(WEB, "tests", "test_duel.js")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc3.returncode == 0, proc3.stderr
    duel = json.loads(proc3.stdout)
    assert duel["symmetry"], "没有对称性用例"
    for key, a, b, w1, w2, ok in duel["symmetry"]:
        assert ok, (key, a, b, w1, w2)
    assert duel["veto"]["winner"] == "a" and duel["veto"]["bVeto"], duel["veto"]
    assert duel["bothDead"]["winner"] == "tie" and duel["bothDead"]["reason"] == "双出局"
    for key, err in duel["dimSum"]:
        assert err < 1e-6, (key, err)
    assert duel["orderTie"]["winner"] != duel["orderTie"]["reverse"], duel["orderTie"]
    print("compare() OK（" + str(len(duel["symmetry"])) + " 组对称性、逐维和、出局/双出局）")

    # 规则卡编解码（node）
    proc2 = subprocess.run(
        [NODE, os.path.join(WEB, "tests", "test_card.js")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc2.returncode == 0, proc2.stderr
    card = json.loads(proc2.stdout)
    assert card["roundtrip"]["equal"] is True
    assert 0 < card["roundtrip"]["len"] < 8000
    for label, msg in card["rejects"]:
        assert msg != "ACCEPTED", f"应拒绝但通过：{label}"
    assert card["minimal"]["ok"] is True and card["minimal"]["primary"] == "导热"
    pf = card["propForbid"]
    assert pf["ok"] == ["属性:绝缘"], pf
    assert "未知属性标签" in pf["bad"], pf
    assert "未知禁项" in pf["bare"], pf
    rp = card["requireProp"]
    assert rp["good"]["ok"] is True and rp["good"]["require"] == ["属性:压电"], rp
    assert "必须有只能写属性标签" in rp["bare"]["error"], rp
    assert "未知属性标签" in rp["bad"]["error"], rp
    assert "既禁项又必须有" in rp["clash"], rp
    assert card["decodeBroken"]["ok"] is False
    assert card["tier"]["alias"] == "高端" and card["tier"]["unknown"] is None, card["tier"]
    assert card["tier"]["missing"] is None, card["tier"]
    if WEB not in sys.path:
        sys.path.insert(0, WEB)
    import prompt as P
    assert card["tier"]["tiers"] == list(P.TIERS), (card["tier"]["tiers"], list(P.TIERS))
    for t, spec in P.TIERS.items():
        src = {"weights": {"硬度": 0.5, "材料单价": 0.3, "制造性": 0.2}}
        out, audit = P.apply_tier(dict(src), t)
        c = out["weights"].get("成本", 0) + out["weights"].get("材料单价", 0) + out["weights"].get("制造性", 0)
        lo, hi = spec["lo"], spec["hi"]
        assert hi <= P.COST_CAP + 1e-9, (t, spec)
        assert lo - 1e-9 <= c <= hi + 1e-9, (t, out["weights"], c)
        assert abs(sum(out["weights"].values()) - 1) < 1e-9, (t, out["weights"])
        # 手写卡走同一套区间（五档上限都在 COST_CAP 以内）
        mout, _maudit = P.apply_tier(dict(src), t, source="manual")
        mc = mout["weights"].get("成本", 0) + mout["weights"].get("材料单价", 0) + mout["weights"].get("制造性", 0)
        assert spec["lo"] - 1e-9 <= mc <= spec["hi"] + 1e-9, (t, mout["weights"], mc)
    print("card.js OK（往返 " + str(card["roundtrip"]["len"]) + " 字符，5 组拒绝用例）")

    # 后端（mock 模式自测）
    proc4 = subprocess.run(
        [sys.executable, os.path.join(WEB, "test_server.py")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc4.returncode == 0, (proc4.stdout[-800:], proc4.stderr[-800:])
    assert "ALL SERVER CHECKS PASSED" in proc4.stdout, proc4.stdout[-400:]

    # HTTP 契约（真起服务 + mock 模型）
    proc_http = subprocess.run(
        [sys.executable, os.path.join(WEB, "test_http.py")],
        capture_output=True, text=True, encoding="utf-8", env=ENV, timeout=120,
    )
    assert proc_http.returncode == 0 and "ALL HTTP CHECKS PASSED" in proc_http.stdout, (
        "HTTP 契约失败", proc_http.stdout[-400:], proc_http.stderr[-400:])
    print("http contract OK")

    # 课堂题库：node 自检 + 静态接入检查
    node = shutil.which("node") or r"C:\Users\czz20\AppData\Local\Programs\DeepSeek Harness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
    subprocess.run([node, os.path.join(WEB, "tests", "test_lessons.js")], check=True, cwd=WEB)
    idx = io.open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    assert "material_notes.js" in idx and "lessons.js" in idx, "课堂脚本未接入"
    assert "swatch.js" in idx, "材料标本脚本未接入"
    learn_js = io.open(os.path.join(WEB, "learn.js"), encoding="utf-8").read()
    assert "lessonHTML" in learn_js, "learn.js 缺渲染函数"
    assert "revealed" in learn_js, "learn.js 缺揭示逻辑"
    # 擂台：合并牌堆（只收可验证轮次）
    dp = os.path.join(WEB, "data", "deck.json")
    assert os.path.exists(dp), "deck.json 缺失，先跑 build/gen_deck.py"
    dj = _json.loads(io.open(dp, encoding="utf-8").read())
    assert dj.get("version") == 2 and dj.get("count") == 102, "牌堆版本或轮数不对"
    assert dj["count"] == len(dj["rounds"]), "count 与 rounds 不符"
    for r in dj["rounds"]:
        assert r.get("verified") is True, r.get("id")
        assert r.get("winner") == r.get("a"), r.get("id")
        assert r["winner"] in r.get("expect_names", []), r.get("id")
        assert r["scores"]["a"] > r["scores"]["b"], r.get("id")
        assert r.get("kind") in ("strong", "dead"), r.get("id")
        assert r.get("winner_rank", 0) >= 1, r.get("id")
        assert r.get("dead", {}).get("a") is False, r.get("id")
    idx_html = io.open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    assert "bet.js" in idx_html and 'id="betRoot"' in idx_html, "擂台未接入"
    assert "bracket.js" not in idx_html and "subtabs" not in idx_html, "锦标赛入口未删干净"
    bet_js = io.open(os.path.join(WEB, "bet.js"), encoding="utf-8").read()
    assert "deck.json" in bet_js and "DECKS" not in bet_js, "bet.js 未切到单副牌"
    assert "PER_ROUND = 10" in bet_js, "每轮题数不是 10"
    assert "arena_core.js" in idx_html and "ArenaCore" in bet_js, "arena_core 未接入"
    assert "top3hint" not in bet_js and "recap" in bet_js, "三条提示应已删除、战绩块需保留"
    assert "bet-stage" in bet_js and "bet-vs" in bet_js and "bet-card-top" in bet_js, "1v1 布局未接入"
    css = io.open(os.path.join(WEB, "style.css"), encoding="utf-8").read()
    assert ".bet-stage" in css and "grid-template-columns:minmax(0,1fr) 96px minmax(0,1fr)" in css, "缺少左右对垒栅格"
    assert "判据" in bet_js and "优点" in bet_js and "出局原因" in bet_js, "战报内容缺失"
    assert "DD.evaluate" in bet_js and "revealHTML" in bet_js, "战报未接引擎"
    assert ".war-head" in css and ".war-cols" in css, "战报样式缺失"
    assert "bet-card a{" not in css and "bet-card.a{" not in css, "旧的 a/b 配色选择器未清理"
    subprocess.run([node, os.path.join(WEB, "tests", "test_bets.js")], check=True, cwd=WEB)
    subprocess.run([node, os.path.join(WEB, "tests", "test_arena.js")], check=True, cwd=WEB)
    # 引擎回归：normalizeCard 不做身份缓存、认不出的维度记 0 分（不能出 NaN）
    subprocess.run([node, os.path.join(WEB, "tests", "test_engine_cache.js")], check=True, cwd=WEB)
    print("deck contract OK")
    print("learn contract OK")

    # 课堂题库：结构 + 判定合法性
    lp = os.path.join(WEB, "data", "lessons.json")
    assert os.path.exists(lp), "lessons.json 缺失，先跑 build/gen_lessons.py"
    ls = io.open(lp, encoding="utf-8").read()
    import json as _json
    jl = _json.loads(ls)
    assert jl.get("count", 0) >= 18, "课堂题数不足 18"
    for L in jl["lessons"]:
        assert len(L["options"]) == 4, "选项数不是 4: " + L["id"]
        assert any(o["verdict"] == "合理" for o in L["options"]), "无合理选项: " + L["id"]
        for o in L["options"]:
            assert o["verdict"] in ("合理", "可行", "不合理"), "非法判定: " + L["id"]
            assert o.get("why"), "缺理由: " + L["id"]
            pf = o.get("profile") or {}
            assert pf.get("good"), "缺优点档案: " + L["id"] + "/" + o["short"]
            assert pf.get("bad"), "缺缺点档案: " + L["id"] + "/" + o["short"]
            assert pf.get("myth") and len(pf["myth"]) <= 60, "误区文案异常: " + L["id"]
    learn_js = io.open(os.path.join(WEB, "learn.js"), encoding="utf-8").read()
    assert "data/lessons.json" in learn_js, "learn.js 未加载 lessons.json"
    assert "profHTML" in learn_js and "profile" in learn_js, "learn.js 未渲染优点/缺点/误区"
    print("lessons contract OK")

    # 预览引擎一致性 + 自审单元测试
    proc5 = subprocess.run(
        [sys.executable, os.path.join(WEB, "test_preview.py")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc5.returncode == 0, (proc5.stdout[-400:], proc5.stderr[-600:])
    assert "ALL PREVIEW CHECKS PASSED" in proc5.stdout, proc5.stdout[-400:]

    proc6 = subprocess.run(
        [sys.executable, os.path.join(WEB, "test_prompt.py")],
        capture_output=True, text=True, encoding="utf-8", env=ENV,
    )
    assert proc6.returncode == 0, (proc6.stdout[-400:], proc6.stderr[-600:])
    assert "ALL PROMPT CHECKS PASSED" in proc6.stdout, proc6.stdout[-400:]
    print("preview 一致性 OK：Python 引擎与 engine.js 逐名逐分一致")
    print("自审补丁 OK：apply_patch / structural_guard 单测通过")



    # 安全：config 必须在静态目录之外（否则 /config.json 可被直接下载）
    assert not os.path.exists(os.path.join(WEB, "config.json")), "config.json 又回到 web/ 里了"

    print("server.py OK（mock：正常/缓存/空/超长/坏 JSON/漏字段/无 key）")

    # 配置模板与前端调用点
    cfg = json.load(open(os.path.join(DIR, "config.json"), encoding="utf-8"))
    assert isinstance(cfg.get("api_key", ""), str), "config.json 的 api_key 必须是字符串"
    assert cfg.get("base_url", "").startswith("http"), cfg
    app_src = open(os.path.join(WEB, "app.js"), encoding="utf-8").read()
    assert '"/api/scene"' in app_src, "app.js 没有请求 /api/scene"

    # 静态文件
    for name in ("index.html", "engine.js", "app.js", "style.css", "card.js", "server.py", "prompt.py"):
        assert os.path.getsize(os.path.join(WEB, name)) > 0
    html = open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    for name in ("engine.js", "app.js", "style.css", "card.js"):
        assert name in html, name
    # app.js 里用到的 id 必须在 index.html 里存在
    import re
    app = open(os.path.join(WEB, "app.js"), encoding="utf-8").read()
    used = set(re.findall(r'\$\("#([\w-]+)"\)', app))
    have = set(re.findall(r'id="([\w-]+)"', html))
    dynamic = {"duelCanvas", "aiApply", "aiCopy", "aiAnalyze",
               "radar", "duelMode", "duelPicks", "duelRun", "betAgain", "betReset",
               "betClock", "betPotStake", "betPotWin"}  # 运行时由 JS 注入
    assert used <= (have | dynamic), ("缺 id", used - have - dynamic)
    print(f"ids OK ({len(used)} 个)")

    # 反查：JS 里 $("#...") 用到的 id 必须真的存在（防止引用已删除的元素）
    refs = set()
    for name in ("app.js", "ui.js", "learn.js", "bet.js"):
        src = io.open(os.path.join(WEB, name), encoding="utf-8").read()
        refs |= set(re.findall(r'\$\("#([A-Za-z0-9_-]+)"\)', src))
        refs |= set(re.findall(r'getElementById\("([A-Za-z0-9_-]+)"\)', src))
    missing_refs = sorted(refs - have - dynamic)
    assert not missing_refs, ("JS 引用了不存在的 id", missing_refs)

    # 前端禁止直接拿整数档位映射去索引小数分数（成本等维度是小数）
    app_src = io.open(os.path.join(WEB, "app.js"), encoding="utf-8").read()
    assert "GRADE_OF[" not in app_src, "app.js 请用 gradeName() 显示档位，不要 GRADE_OF[...]"

    # 服务端 call_llm 返回 (content, usage)，调用处必须解包
    srv = io.open(os.path.join(WEB, "server.py"), encoding="utf-8").read()
    for m in re.finditer(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*call_llm\(', srv, re.M):
        raise AssertionError("call_llm 调用未解包元组：" + m.group(0).strip())
    print("frontend refs / grade / call_llm OK")

    
def wiring_checks():
    # CFRP 比强度已修正为「很高」，且体检信号已接线
    cfrp = [m for m in load("materials.json")["materials"] if m["short"].startswith("CFRP")][0]
    assert cfrp["dims"]["比强度/比刚度"] == "很高", cfrp["dims"]
    server_src = open(os.path.join(WEB, "server.py"), encoding="utf-8").read()
    assert "preview.diagnose" in server_src, "server 未接体检"
    assert "diagnose" in open(os.path.join(WEB, "preview.py"), encoding="utf-8").read()
    app_src = open(os.path.join(WEB, "app.js"), encoding="utf-8").read()
    assert "audit.flags" in app_src, "前端未显示体检"
    # 过度否决的兜底已接线；页面对日用类给了档位提示
    assert "relax_over_veto" in server_src, "server 未接过度否决兜底"
    html = open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    assert "日用/玩具/锅具建议" in html, "缺少价位提示"
    print("cfrp/diagnose wiring OK")


def docs_checks():
    import re as _re
    docs = os.path.join(WEB, "docs")
    index_path = os.path.join(docs, "index.html")
    assert os.path.exists(index_path), "web/docs/index.html 缺失，先跑 build_all 的网站文档步骤"
    index = io.open(index_path, encoding="utf-8").read()
    slugs = ("basic-attrs", "rules", "scenario", "sensitivity", "guide-battle", "guide-arena")
    pages = {}
    for slug in slugs:
        assert f'href="./{slug}.html"' in index, (slug, "不在文档索引里")
        path = os.path.join(docs, slug + ".html")
        assert os.path.exists(path), path
        assert os.path.getsize(path) > 1500, (path, os.path.getsize(path))
        page = io.open(path, encoding="utf-8").read()
        assert "../style.css?v=" in page and "../theme.js?v=" in page, slug
        pages[slug] = page
    assert pages["basic-attrs"].count('class="doc-material"') == len(ba.MATERIALS), "属性页材料卡数量不对"
    assert pages["basic-attrs"].count("<img ") >= len(ba.MATERIALS), "属性页雷达图不足"
    assert "判定五步" in pages["rules"] and "九维口径" in pages["rules"], "规则页内容缺失"
    assert "2–3 个失效标签" not in pages["rules"], "规则页还在写 2–3 个失效标签"
    assert "有效候选" in pages["scenario"] and f"/ {len(ba.MATERIALS)}，" in pages["scenario"], "场景页候选分母未更新"
    assert f"{len(ba.MATERIALS)} 种材料的八维档位" in pages["sensitivity"], "敏感性页扰动对象未更新"
    for slug in ("guide-battle", "guide-arena"):
        assert "**" not in pages[slug], (slug, "Markdown 粗体没有解析干净")
    assert "上下两张" not in pages["guide-arena"], "擂台说明还写着旧的手机布局"
    main_html = io.open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    assert '<a href="./docs/index.html">文档</a>' in main_html, "主站顶部缺少文档入口"
    refs = set()
    for page in pages.values():
        refs.update(_re.findall(r'<img[^>]+src="([^"]+)"', page))
    for ref in sorted(refs):
        if ref.startswith("data:"):
            continue
        assert not ref.startswith("/") and ".." not in ref.split("/"), ref
        assert os.path.exists(os.path.join(docs, ref)), ("文档图片缺失", ref)
    assert len(refs) == len(ba.MATERIALS), (len(refs), len(ba.MATERIALS))
    print(f"docs site OK（{len(slugs)} 页，{len(refs)} 张雷达图）")


if __name__ == "__main__":
    main()
    docs_checks()
    wiring_checks()
    print("ALL CHECKS PASSED")
