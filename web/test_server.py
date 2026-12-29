# -*- coding: utf-8 -*-
"""后端自测：mock 模式下起服务，跑正常/异常路径（不联网、不花 token）。"""
import base64
import json
import os
import sys
import threading
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["MATERIAL_LLM_MOCK"] = "1"

import prompt as P  # noqa: E402
import server  # noqa: E402

SHORTS, TAGS, META = P.load_meta()


def post(port, payload, path="/api/scene"):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path),
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def main():
    cfg = dict(server.DEFAULTS, api_key="")
    srv = server.serve("127.0.0.1", 0, cfg)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    # 1. 正常
    status, body = post(port, {"text": "海边盐雾环境里的承力支架，要能焊接"})
    assert status == 200 and body["ok"], body
    card, rationale = P.parse_reply(json.dumps({"card": body["card"], "rationale": body["rationale"]},
                                               ensure_ascii=False), SHORTS, TAGS)
    assert card["name"] == P.MOCK_CARD["name"]
    assert len(rationale) >= 1
    assert abs(sum(card["weights"].values()) - 1) < 1e-9, card["weights"]
    assert "腐蚀" in card["forbid"]

    # 2. 缓存
    status2, body2 = post(port, {"text": "海边盐雾环境里的承力支架，要能焊接"})
    assert status2 == 200 and body2.get("cached") is True, body2

    # 2b. 自审：mock 自审给「硬度 max 2」→ 卡里应出现该否决并记录 audit
    os.environ["MATERIAL_LLM_MOCK"] = "audit"
    server._cache.clear()
    status, body = post(port, {"text": "内胆要柔软亲肤，反复揉洗"})
    assert status == 200 and body["ok"], body
    assert any(len(v) >= 4 and v[0] == "硬度" and v[1] == "max" and v[2] in (2, 3)
               for v in body["card"]["veto"]), body["card"]["veto"]
    assert body["card"]["audit"]["applied"], body["card"]["audit"]
    assert abs(sum(body["card"]["weights"].values()) - 1) < 1e-6, body["card"]["weights"]

    # 2b2. 自审返回非法 JSON → 主流程仍然成功，只是附注「未生效」
    old_mock = P.mock_audit
    P.mock_audit = lambda: "这不是 JSON"
    server._cache.clear()
    status, body = post(port, {"text": "内胆要柔软亲肤，另一种说法"})
    assert status == 200 and body["ok"], body
    assert "未生效" in (body["card"].get("note") or ""), body["card"].get("note")
    P.mock_audit = old_mock
    os.environ["MATERIAL_LLM_MOCK"] = "1"

    # 2c. 服装场景：必须补「硬度 max 2」否决
    os.environ["MATERIAL_LLM_MOCK"] = "audit"
    server._cache.clear()
    status, body = post(port, {"text": "做一件贴身穿的 T 恤，要软要透气，还要便宜"})
    assert status == 200 and body["ok"], body
    card = body["card"]
    assert any(v[0] == "硬度" and len(v) >= 4 and v[1] == "max" for v in card["veto"]), card["veto"]

    # 3. 空描述
    status, body = post(port, {"text": "   "})
    assert status == 400 and body["error"]["code"] == "BAD_INPUT", body

    # 4. 太长
    status, body = post(port, {"text": "长" * 301})
    assert status == 400 and body["error"]["code"] == "BAD_INPUT", body

    # 5. 非 JSON 请求体
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/scene" % port, data=b"not json",
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10)
        raise AssertionError("应当 400")
    except urllib.error.HTTPError as err:
        assert err.code == 400

    # 6. 模型返回坏 JSON → BAD_JSON
    os.environ["MATERIAL_LLM_MOCK"] = "bad"
    status, body = post(port, {"text": "任意场景"})
    assert status == 200 and body["ok"] is False and body["error"]["code"] == "BAD_JSON", body

    # 7. 模型漏字段 → BAD_JSON
    os.environ["MATERIAL_LLM_MOCK"] = "missing"
    status, body = post(port, {"text": "另一个场景"})
    assert body["error"]["code"] == "BAD_JSON", body
    os.environ["MATERIAL_LLM_MOCK"] = "1"

    # 8. 无 key（mock 关掉）
    os.environ.pop("MATERIAL_LLM_MOCK", None)
    server._last.clear()
    srv.cfg = dict(server.DEFAULTS, api_key="")
    status, body = post(port, {"text": "没有 key 的场景"})
    assert status == 200 and body["error"]["code"] == "NO_KEY", body
    os.environ["MATERIAL_LLM_MOCK"] = "1"

    # 8b. /api/research：mock 命中、空/超长 400、无 key 且不 mock 时 502（不联网）
    os.environ["MATERIAL_RESEARCH_MOCK"] = "1"
    server._rlast.clear()
    status, body = post(port, {"text": "户外光伏边框"}, path="/api/research")
    assert status == 200 and body["ok"] and body["names"], body
    assert body["source"] == "mock" and body["text"] == "户外光伏边框", body
    status, body = post(port, {"text": "  "}, path="/api/research")
    assert status == 400 and body["error"]["code"] == "BAD_INPUT", body
    status, body = post(port, {"text": "长" * 301}, path="/api/research")
    assert status == 400 and body["error"]["code"] == "BAD_INPUT", body
    os.environ.pop("MATERIAL_RESEARCH_MOCK", None)
    status, body = post(port, {"text": "随便一个工况"}, path="/api/research")
    assert status == 502 and body["error"]["code"] == "RESEARCH", body

    # 9. prompt 自检
    msgs = P.build_messages("测试", SHORTS, TAGS)
    assert len(msgs) == 2 and "失效标签" in msgs[0]["content"]
    assert all(t in msgs[0]["content"] for t in TAGS[:5])
    assert "rationale" in msgs[0]["content"]

    # 10. 校验器拒绝未知标签
    bad = dict(P.MOCK_CARD, forbid=["不存在的失效模式"])
    try:
        P.validate_card(bad, SHORTS, TAGS)
        raise AssertionError("应当拒绝未知标签")
    except ValueError:
        pass

    # 11. 方向（dir）通过校验并保留；非法方向被拒
    good = dict(P.MOCK_CARD, dir={"制造性": -1})
    assert P.validate_card(good, SHORTS, TAGS)["dir"] == {"成本": -1}
    for bad_dir in ({"制造性": 2}, {"不存在的维度": -1}, {"导热": -1}):
        try:
            P.validate_card(dict(P.MOCK_CARD, dir=bad_dir), SHORTS, TAGS)
            raise AssertionError("应当拒绝非法方向：" + str(bad_dir))
        except ValueError:
            pass

    # 11b. 模型把 JSON 二次转义 → 仍应解析成功
    os.environ["MATERIAL_LLM_MOCK"] = "double"
    server._cache.clear()
    status, body = post(port, {"text": "二次转义测试：要软"})
    assert status == 200 and body["ok"], body
    assert body["card"]["name"], body["card"]

    # 11d. 优点修正闸门：标签不在材料上、加分与档位不符都要丢弃；合法的保留
    import preview
    base = dict(P.MOCK_CARD)
    mats = preview.materials()
    alive, _dead = preview.rank(mats, dict(base, bias={}))
    m = next(r["mat"] for r in alive if "可焊" in (r["mat"].get("merits") or []))
    all_tags = set(P.load_meta()[2].get("merit_tags") or {})
    missing = next(t for t in sorted(all_tags) if t not in (m.get("merits") or []))
    wrong_tag = dict(base, bias={m["short"]: [0.20, "优点：%s —— 不在该材料上" % missing]})
    out = server.bias_gate(wrong_tag)
    assert not out["bias"], out["bias"]
    assert out["audit"]["dropped_bias"], out.get("audit")

    wrong_bonus = dict(base, bias={m["short"]: [0.30, "优点：可焊 —— 档位对不上"]})
    out = server.bias_gate(wrong_bonus)
    assert out["bias"][m["short"]][0] == 0.20, out["bias"]

    kept = server.bias_gate(dict(base, bias={m["short"]: [0.20, "优点：可焊 —— 事实"]}))
    assert m["short"] in kept["bias"], kept["bias"]

    # 2026-12 起不限制优点修正的材料个数：第 4 个合法材料也要留下
    four = {}
    for row in alive:
        mt = row["mat"].get("merits") or []
        if mt and len(four) < 4 and row["mat"]["short"] not in four:
            four[row["mat"]["short"]] = [0.10, "优点：%s —— 事实" % mt[0]]
    assert len(four) == 4, four
    many = server.bias_gate(dict(base, bias=four))
    assert len(many["bias"]) == 4, many.get("audit")

    srv.shutdown()
    # 11c. JSON 修复器：call_llm 被替换为返回合法 JSON
    orig = server.call_llm
    server.call_llm = lambda *a, **k: (
        json.dumps({"card": P.MOCK_CARD, "rationale": []}, ensure_ascii=False), {})
    try:
        fixed = server.repair_json(server.load_config(), "{bad json", "x")
        assert P.extract_json(fixed)["card"]["name"], fixed[:120]
    finally:
        server.call_llm = orig

    # 11e. 价格定位：手动档位优先，权重被夹进区间并记录 audit.tier
    cfg = server.load_config()
    out_hi = server.generate("随便一个场景，价位测试", cfg, "高端")
    assert out_hi["card"].get("tier") == "高端", out_hi["card"].get("tier")
    w_hi = out_hi["card"]["weights"]
    cost_hi = w_hi.get("成本", 0.0) + w_hi.get("材料单价", 0.0) + w_hi.get("制造性", 0.0)
    assert abs(cost_hi - 0.12) < 1e-9, w_hi  # 高端区间 0.06–0.12
    ta = (out_hi["card"].get("audit") or {}).get("tier") or {}
    assert ta.get("source") == "manual" and abs(ta.get("to") - 0.12) < 1e-9, ta
    out_auto = server.generate("另一句不同的话，价位自动", cfg, None)
    assert out_auto["card"].get("tier") in (None, "入门", "大众", "中端", "高端", "奢侈"), out_auto["card"].get("tier")

    # 11e2. 用户选的档位在回灌轮里也不能被模型自己写的档位顶掉
    hardest = max(preview.materials(), key=lambda m: m["dims"].get("硬度") or 0)["short"]
    _orig_llm = server.call_llm

    def _fake_llm(_cfg, _text, messages=None, **_kw):
        c = dict(P.MOCK_CARD, tier="高端", primary="硬度", weights={"硬度": 0.65, "成本": 0.35})
        # 让这轮 expect 与它自己的前五对得上，测试才能走到「采用新卡」这一步
        c["expect"] = [r["mat"]["short"] for r in preview.rank(preview.materials(), c)[0][:2]]
        return json.dumps({"card": c}, ensure_ascii=False), {}

    server.call_llm = _fake_llm
    try:
        seed = dict(P.MOCK_CARD, tier="高端", primary="硬度", weights={"硬度": 0.65, "成本": 0.35},
                    expect=["不存在的材料X"])
        fixed = server.consistency_fix(seed, "价档回灌测试", {"self_check": False}, None, [], "中端")
        tot = sum(fixed["weights"].get(k, 0.0) for k in ("成本", "材料单价", "制造性"))
        assert 0.12 - 1e-9 <= tot <= 0.18 + 1e-9, (fixed.get("tier"), fixed["weights"])
        assert fixed.get("tier") == "中端", fixed.get("tier")
    finally:
        server.call_llm = _orig_llm

    # 11e3. 工程门槛阶梯：模型写的松门槛必须被提到 0.30 档的 4 档
    _orig_llm2 = server.call_llm

    def _gate_llm(_cfg, _text, messages=None, **_kw):
        c = dict(P.MOCK_CARD, tier="大众", primary="疲劳寿命",
                 weights={"疲劳寿命": 0.30, "韧性": 0.20, "比强度/比刚度": 0.17,
                          "尺寸稳定性": 0.12, "成本": 0.21},
                 veto=[["疲劳寿命", "min", 2, "模型写的松门槛"]], expect=[])
        return json.dumps({"card": c}, ensure_ascii=False), {}

    server.call_llm = _gate_llm
    os.environ.pop("MATERIAL_LLM_MOCK", None)  # 前面几段设过 mock，会绕过 call_llm
    try:
        # 固定 deep 档：智能/干净档的 nets 会在存活 <10 时放宽门槛，这里要验的是阶梯本身
        outg = server.generate("阶梯门槛测试工况", dict(cfg, self_check=False, research=False), None, mode="deep")
        vg = [v for v in outg["card"].get("veto") or [] if v and v[0] == "疲劳寿命"]
        assert vg, outg["card"].get("veto")
        # 阶梯先把它提到 4 档（记在 audit.gates 里，是阶梯本身的产物）；
        # 末尾的 nets 兜底可能再放宽（存活 <6 时），所以终版档位只要求比模型的 2 档严
        ga = (outg["card"].get("audit") or {}).get("gates") or []
        assert any(g.get("dim") == "疲劳寿命" and g.get("line") == 4 for g in ga), ga
        assert vg[0][2] >= 3, vg
        # 回灌前的第一版要能拿到，页面用它对比「模型忽略了什么、回灌补了什么」
        rawg = outg.get("raw_card") or {}
        assert rawg.get("weights", {}).get("疲劳寿命") == 0.30, rawg.get("weights")
        rv = [v for v in rawg.get("veto") or [] if v and v[0] == "疲劳寿命"]
        # 模型写的是 3 元组 [维, 档, 理由]；归一后是 4 元组 [维, mode, 档, 理由]
        rline = rv[0][2] if len(rv[0]) >= 4 else rv[0][1]
        assert rv and rline == 2, rv
    finally:
        server.call_llm = _orig_llm2

    # 11e4. 属性禁项（中性事实）：命中即出局；兜底只放宽失效，绝不删属性
    prop = dict(P.MOCK_CARD, weights={"比强度/比刚度": 0.6, "韧性": 0.4}, primary="比强度/比刚度",
                veto=[], forbid=["属性:导电"], bias={})
    palive, pdead = preview.rank(preview.materials(), prop)
    assert palive and all("导电" not in (r["mat"].get("props") or []) for r in palive)
    assert any(r["mat"]["short"] == "硼硅玻璃 3.3" for r in palive)
    vdead = [r["veto"] for r in pdead if r["mat"]["short"] == "不锈钢 304"]
    assert vdead and "属性不符" in vdead[0], vdead[:1]
    tight = dict(P.MOCK_CARD, weights={"硬度": 0.6, "比强度/比刚度": 0.4}, primary="硬度",
                 veto=[["硬度", "min", 5, "刃口"], ["韧性", "min", 4, "抗崩"]],
                 forbid=["属性:导电", "脆断无预警"], bias={})
    t_alive, _td = preview.rank(preview.materials(), tight)
    assert len(t_alive) < 6, len(t_alive)  # 前提：存活过少，才会触发禁项兜底
    rt = server.relax_forbid(dict(tight))
    assert rt.get("forbid") == ["属性:导电"], rt.get("forbid")
    only = dict(tight, forbid=["属性:导电"])
    ro = server.relax_forbid(dict(only))
    assert ro.get("forbid") == ["属性:导电"], ro.get("forbid")

    # 11f. 过度否决的兜底：放宽一档；已经是 3 档时不再放宽
    harsh = {
        "name": "过度否决测试", "brief": "仅测试",
        "weights": {"硬度": 0.3, "韧性": 0.25, "疲劳寿命": 0.25, "成本": 0.2},
        "primary": "硬度", "veto": [["硬度", "min", 5, "刃口"], ["韧性", "min", 5, "抗崩"]],
        "forbid": ["脆断无预警"], "bias": {},
        "cost_split": {"材料单价": 0.5, "制造性": 0.5},
    }
    before, _bd = preview.rank(preview.materials(), harsh)
    relaxed = server.relax_over_veto(dict(harsh))
    after, _ad = preview.rank(preview.materials(), relaxed)
    assert len(after) > len(before), (len(before), len(after))
    assert "自动放宽否决" in (relaxed.get("note") or ""), relaxed.get("note")
    floor = dict(harsh, veto=[["硬度", "min", 3, "已到最低"], ["韧性", "min", 3, "已到最低"]])
    same = server.relax_over_veto(dict(floor))
    assert "自动放宽否决" not in (same.get("note") or ""), same.get("note")

    # 11g. 联网检索进流程：检索短名进提示；expect 与检索不相交时回灌一轮
    orig_lookup, orig_llm = server.research_lookup, server.call_llm
    os.environ.pop("MATERIAL_LLM_MOCK", None)  # 前面几段留下的 mock 会让 generate 直接走假卡
    cfg2 = dict(server.load_config(), research=True, self_check=False)
    top0, _ = preview.rank(preview.materials(), dict(P.MOCK_CARD))
    first = top0[0] if isinstance(top0[0], str) else top0[0]["mat"]["short"]
    base = dict(P.MOCK_CARD, expect=[first])
    seen = []

    def fake_llm(c, t, messages=None, **kw):
        seen.append(kw.get("hint"))
        got = [m["content"] for m in (messages or [])]
        if any("两者没有交集" in m for m in got):
            return json.dumps({"card": dict(base, expect=[first, "不锈钢 304"]), "rationale": []},
                              ensure_ascii=False), {}
        return json.dumps({"card": base, "rationale": []}, ensure_ascii=False), {}

    server.research_lookup = lambda text, cfg: {"names": ["不锈钢 304", "铝合金 6061"], "source": "web"}
    server.call_llm = fake_llm
    try:
        # 核对轮只属于 deep 档；auto/clean 只记检索信息，不跑回灌
        got = server.generate("联网核对测试：厨房台面", cfg2, None, mode="deep")
        rc = got["card"].get("research") or {}
        assert rc.get("names") == ["不锈钢 304", "铝合金 6061"], rc
        assert rc.get("ok") is True and "不锈钢 304" in rc["expect_hit"], rc
        assert seen and seen[0] == ["不锈钢 304", "铝合金 6061"], seen[:1]
    finally:
        server.research_lookup, server.call_llm = orig_lookup, orig_llm

    # 关掉检索（config research=false）时既不调用检索，也不阻塞出卡
    def boom(*a, **k):
        raise AssertionError("research=false 时不该调用检索")

    server.research_lookup = boom
    server.call_llm = lambda *a, **k: (json.dumps({"card": P.MOCK_CARD, "rationale": []},
                                                  ensure_ascii=False), {})
    try:
        off = server.generate("检索关闭测试", dict(cfg2, research=False), None)
        assert (off["card"].get("research") or {}).get("skipped"), off["card"].get("research")
    finally:
        server.research_lookup, server.call_llm = orig_lookup, orig_llm

    # 检索失败必须降级为空，不影响出卡
    def bad(*a, **k):
        raise RuntimeError("断网")

    server.research_lookup = bad
    server.call_llm = lambda *a, **k: (json.dumps({"card": P.MOCK_CARD, "rationale": []},
                                                  ensure_ascii=False), {})
    try:
        sys.path.insert(0, "web")
        h, info = server.research_hint("断网测试", cfg2, None)
        assert h == [] and info.get("error"), (h, info)
    finally:
        server.research_lookup, server.call_llm = orig_lookup, orig_llm

    # 新卡不得出现合并成本维；权重键必须都在 10 个键里
    assert "成本与可制造" not in P.MOCK_CARD["weights"], P.MOCK_CARD["weights"]
    assert set(P.MOCK_CARD["weights"]).issubset(set(P.ALL_DIMS)), P.MOCK_CARD["weights"]

    # 11h. 出卡强度三档：显式档位回传、非法档位 400
    # 上面的 srv 在 11c 之前已经 shutdown()，这里另起一个只给 HTTP 断言用
    os.environ["MATERIAL_LLM_MOCK"] = "1"
    server._cache.clear()
    srv2 = server.serve("127.0.0.1", 0, dict(server.DEFAULTS, api_key=""))
    port2 = srv2.server_address[1]
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        st_c, bd_c = post(port2, {"text": "出卡强度测试：干净档", "mode": "clean"})
        assert st_c == 200 and bd_c["ok"] and bd_c["mode"] == "clean", (st_c, bd_c.get("mode"))
        # 干净档不跑核对轮，但检索信息仍要记下来（页面「联网核对」那行要能显示）
        # mock 档不走 research_hint，所以没有 skipped，只有空 names
        rc = bd_c["card"].get("research") or {}
        assert rc and rc.get("names") == [] and rc.get("ok") is False, rc
        st_d, bd_d = post(port2, {"text": "出卡强度测试：深度档", "mode": "deep"})
        assert st_d == 200 and bd_d["mode"] == "deep", (st_d, bd_d.get("mode"))
        st_x, bd_x = post(port2, {"text": "出卡强度测试：乱写档", "mode": "turbo"})
        assert st_x == 400 and bd_x["error"]["code"] == "BAD_INPUT", (st_x, bd_x)
        # 11i. 公网准备：静态白名单 / 缓存头 / health / 口令 / 额度
        def get(path, headers=None):
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (port2, path), headers=headers or {})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, dict(r.headers), r.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()

        for bad in ("/server.py", "/prompt.py", "/dev/swatch.html",
                    "/tests/test_engine.js", "/data/", "/.git/config", "/config.json"):
            st, _, _ = get(bad)
            assert st == 404, (bad, st)
        st, hd, body = get("/")
        assert st == 200 and "材料斗蛐蛐".encode("utf-8") in body, st
        assert hd.get("X-Content-Type-Options") == "nosniff", hd
        assert "default-src 'self'" in hd.get("Content-Security-Policy", ""), hd
        st, hd, _ = get("/theme.js?v=1")
        assert st == 200 and "immutable" in hd.get("Cache-Control", ""), hd.get("Cache-Control")
        st, hd, _ = get("/data/materials.json")
        assert st == 200 and hd.get("Cache-Control") == "no-cache", hd.get("Cache-Control")
        st, _, _ = get("/robots.txt")
        assert st == 200, st
        st, hd, body = get("/docs/index.html")
        assert st == 200 and "材料斗蛐蛐" in body.decode("utf-8"), (st, body[:80])
        assert (hd.get("Content-Type") or hd.get("Content-type") or "").startswith("text/html"), hd
        st, hd, _ = get("/docs/img/attrs-001.webp")
        ctype = hd.get("Content-Type") or hd.get("Content-type")
        assert st == 200 and ctype == "image/webp", (st, ctype)
        st, _, body = get("/api/health")
        assert st == 200 and json.loads(body)["ok"] is True, body
        assert b"api_key" not in body, body
        # 口令：除 health 外都要 401；带正确 Basic 才 200
        srv2.auth = "u:p"
        try:
            st, hd, _ = get("/")
            assert st == 401 and "Basic" in hd.get("WWW-Authenticate", ""), (st, hd)
            good = "Basic " + base64.b64encode(b"u:p").decode()
            st, _, _ = get("/", {"Authorization": good})
            assert st == 200, st
            assert get("/api/health")[0] == 200
        finally:
            srv2.auth = ""
        # 额度：只包真实模型调用；超了给 QUOTA
        server._reset_quota()
        cfg_q = dict(server.DEFAULTS, daily_cards=1, per_ip_cards=1)
        sem = server._budget(cfg_q, "1.2.3.4")
        sem.release()
        try:
            server._budget(cfg_q, "1.2.3.4")
            raise AssertionError("额度没拦住")
        except server.ApiError as err:
            assert err.code == "QUOTA" and err.status == 429, (err.code, err.status)
        server._reset_quota()
        # 11j. 云端部署适配（Render / Railway）：环境变量配置 / 端口 / 可信代理 IP / research key
        old_cfg_path = server.CONFIG_PATH
        old_env = {k: os.environ.get(k) for k in (
            "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL",
            "MATERIAL_DAILY_CARDS", "MATERIAL_PER_IP_CARDS", "MATERIAL_CONCURRENCY",
            "DD_TRUST_PROXY", "PORT")}
        try:
            # 指向一个不存在的配置：有环境变量 key 时不应写模板
            server.CONFIG_PATH = os.path.join(server.ROOT, "build", ".tmp_dd_env_missing_%d.json" % os.getpid())
            os.environ["DEEPSEEK_API_KEY"] = "env-key"
            os.environ["DEEPSEEK_BASE_URL"] = "https://example.test/v1"
            os.environ["DEEPSEEK_MODEL"] = "env-model"
            os.environ["MATERIAL_DAILY_CARDS"] = "7"
            os.environ["MATERIAL_PER_IP_CARDS"] = "2"
            os.environ["MATERIAL_CONCURRENCY"] = "3"
            cfg_env = server.load_config()
            assert cfg_env["api_key"] == "env-key", cfg_env.get("api_key")
            assert cfg_env["base_url"] == "https://example.test/v1", cfg_env.get("base_url")
            assert cfg_env["model"] == "env-model", cfg_env.get("model")
            assert cfg_env["daily_cards"] == 7 and cfg_env["per_ip_cards"] == 2, cfg_env
            assert cfg_env["concurrency"] == 3, cfg_env.get("concurrency")
            assert cfg_env["feedback"] == "auto" and cfg_env["research"] is True, cfg_env
            assert not os.path.exists(server.CONFIG_PATH), "有环境变量 key 时不应生成 config.json 模板"
            # 环境变量也要覆盖真实 config.json 里的值
            server.CONFIG_PATH = old_cfg_path
            cfg_env2 = server.load_config()
            assert cfg_env2["api_key"] == "env-key" and cfg_env2["model"] == "env-model", cfg_env2
            hdrs = {"CF-Connecting-IP": "1.1.1.1", "X-Forwarded-For": "2.2.2.2, 10.0.0.1", "X-Real-IP": "3.3.3.3"}
            os.environ.pop("DD_TRUST_PROXY", None)
            assert server._client_ip(hdrs, "9.9.9.9") == "9.9.9.9"
            os.environ["DD_TRUST_PROXY"] = "cloudflare"
            assert server._client_ip(hdrs, "9.9.9.9") == "1.1.1.1"
            os.environ["DD_TRUST_PROXY"] = "render"
            assert server._client_ip(hdrs, "9.9.9.9") == "2.2.2.2"
            os.environ["DD_TRUST_PROXY"] = "railway"
            assert server._client_ip(hdrs, "9.9.9.9") == "3.3.3.3"
            assert server._client_ip({"X-Forwarded-For": "2.2.2.2"}, "9.9.9.9") == "9.9.9.9"
            os.environ.pop("DD_TRUST_PROXY", None)
            orig_post = server.research._post
            seen = {}
            def fake_post(url, body, timeout=60, api_key=None):
                seen["key"] = api_key
                content = json.dumps({"names": [SHORTS[0]]}, ensure_ascii=False)
                return ({"choices": [{"message": {"content": content}}]}, 200, None)
            server.research._post = fake_post
            try:
                server.research._cache.clear()
                rr = server.research.run("环境变量 key 测试", dict(server.DEFAULTS, api_key="env-key"))
                assert seen.get("key") == "env-key", seen
                assert rr.get("names"), rr
            finally:
                server.research._post = orig_post
                server.research._cache.clear()
            os.environ["PORT"] = "8124"
            assert server._default_port() == 8124
            os.environ["PORT"] = "not-a-port"
            assert server._default_port() == 8123
        finally:
            server.CONFIG_PATH = old_cfg_path
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    finally:
        srv2.shutdown()

    # 11k. 联网检索也走成本护栏：真实检索扣额度、缓存不扣、并发槽会释放
    old_run = server.research.run
    old_sem = server._BUDGET["sem"]
    old_ip = getattr(server._TLS, "ip", None)
    old_research_mock = os.environ.pop("MATERIAL_RESEARCH_MOCK", None)
    server.research._cache.clear()
    server._reset_quota()
    server._BUDGET["sem"] = threading.BoundedSemaphore(1)
    server._TLS.ip = "7.7.7.7"
    cfg_r = dict(server.DEFAULTS, api_key="test-key", research=True,
                 daily_cards=2, per_ip_cards=2, concurrency=1)
    called = []

    def fake_run(text, cfg):
        called.append(text)
        return {"names": [SHORTS[0]], "unknown": [], "raw": ""}

    server.research.run = fake_run
    try:
        first = server.research_lookup("额度测试一", cfg_r)
        second = server.research_lookup("额度测试二", cfg_r)
        assert called == ["额度测试一", "额度测试二"], called
        assert first["names"] == [SHORTS[0]] and second["names"] == [SHORTS[0]]
        try:
            server.research_lookup("额度测试三", cfg_r)
            raise AssertionError("检索额度没拦住")
        except server.ApiError as err:
            assert err.code == "QUOTA", (err.code, err.status)
        # 缓存命中不调用模型，也不扣额度
        server._reset_quota()
        server.research._cache["缓存测试"] = {"names": [SHORTS[1]], "unknown": [], "raw": ""}
        got = server.research_lookup("缓存测试", cfg_r)
        assert got["names"] == [SHORTS[1]], got
        assert server._BUDGET["total"] == 0, server._BUDGET
    finally:
        server.research.run = old_run
        server._BUDGET["sem"] = old_sem
        server._TLS.ip = old_ip
        server.research._cache.clear()
        server._reset_quota()
        if old_research_mock is not None:
            os.environ["MATERIAL_RESEARCH_MOCK"] = old_research_mock

    print("ALL SERVER CHECKS PASSED")

if __name__ == "__main__":
    main()
