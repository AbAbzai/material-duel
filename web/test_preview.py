# -*- coding: utf-8 -*-
"""Python 预览引擎与 node 引擎的一致性测试。

把 web/data/scenes.json 的三张卡（外加一张 T 恤卡）分别交给两个引擎，
比较前 10 名的名字与分数（4 位小数以内）。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import preview  # noqa: E402

NODE = r"C:\Users\czz20\AppData\Local\Programs\DeepSeek Harness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"

TEE = {
    "weights": {"硬度": 0.3, "材料单价": 0.25, "制造性": 0.2, "密度优势": 0.15, "导热": 0.1},
    "primary": "硬度",
    "dir": {"硬度": -1},
    "veto": [["硬度", "max", 2, "太硬不贴身"]],
    "forbid": [],
    "bias": {},
}

CONFLICT = {
    "name": "矛盾否决（成本 max 2 与 min 4 并存）",
    "weights": {"导热": 0.3, "成本": 0.2},
    "primary": "导热",
    "veto": [["成本", "max", 2, "要便宜"], ["成本", "min", 4, "工程门槛：低于 4 档不能选"]],
    "forbid": [],
    "bias": {},
}

STACKED = {
    "name": "门槛叠加到全毙",
    "weights": {"硬度": 0.3, "高温性能": 0.3, "导热": 0.2, "成本": 0.2},
    "primary": "硬度",
    "veto": [["硬度", "min", 5, "刃口"], ["高温性能", "min", 5, "耐温"], ["导热", "min", 5, "散热"]],
    "forbid": [],
    "bias": {},
}

ALIAS = {
    "name": "认不出的维度名",
    "weights": {"耐温": 0.6, "硬度": 0.4},
    "primary": "硬度",
    "veto": [],
    "forbid": [],
    "bias": {},
}

PROP = {
    "name": "属性禁项（中性事实）",
    "weights": {"比强度/比刚度": 0.6, "韧性": 0.4},
    "primary": "比强度/比刚度",
    "veto": [],
    "forbid": ["属性:导电", "属性:半导体"],
    "bias": {},
}

REQ = {
    "name": "必须有（属性门槛）",
    "weights": {"比强度/比刚度": 0.6, "韧性": 0.4},
    "primary": "比强度/比刚度",
    "veto": [],
    "forbid": ["属性:压电"],
    "require": ["属性:压电"],
    "bias": {},
}

REQ2 = {
    "name": "必须有 + 门槛打架（只剩一种还被否决）",
    "weights": {"疲劳寿命": 0.6, "尺寸稳定性": 0.4},
    "primary": "疲劳寿命",
    "veto": [["疲劳寿命", "min", 4, "百万次循环"]],
    "forbid": [],
    "require": ["属性:压电"],
    "bias": {},
}

REQ3 = {
    "name": "必须有 + 禁项把必需材料全毙",
    "weights": {"疲劳寿命": 0.6, "尺寸稳定性": 0.4},
    "primary": "疲劳寿命",
    "veto": [],
    "forbid": ["退极化"],
    "require": ["属性:压电"],
    "bias": {},
}

JS = r"""
const fs = require("fs");
const DD = require("./engine.js");
const D = JSON.parse(fs.readFileSync("data/materials.json", "utf8"));
const S = JSON.parse(fs.readFileSync("data/scenes.json", "utf8"));
const extra = JSON.parse(process.argv[2]);
const cards = S.scenes.concat(extra);
const out = cards.map((c) => {
  const { alive, dead } = DD.rank(D.materials, c);
  return {
    alive: alive.map((r) => [r.mat.short, r.score]),
    dead: dead.map((r) => [r.mat.short, r.score, r.veto]),
  };
});
process.stdout.write(JSON.stringify(out));
"""


def main():
    scenes = json.load(open(os.path.join(HERE, "data", "scenes.json"), encoding="utf-8"))["scenes"]
    cards = scenes + [TEE, CONFLICT, STACKED, ALIAS, PROP, REQ, REQ2, REQ3]

    script = os.path.join(HERE, "_parity.js")
    with open(script, "w", encoding="utf-8") as f:
        f.write(JS)
    try:
        proc = subprocess.run([NODE, script, json.dumps([TEE, CONFLICT, STACKED, ALIAS, PROP, REQ, REQ2, REQ3], ensure_ascii=False)],
                              cwd=HERE, capture_output=True, text=True, encoding="utf-8")
        assert proc.returncode == 0, proc.stderr
        js = json.loads(proc.stdout)
    finally:
        os.remove(script)

    for i, card in enumerate(cards):
        alive, dead = preview.rank(preview.materials(), card)
        py_alive = [[r["mat"]["short"], r["score"]] for r in alive]
        py_dead = [[r["mat"]["short"], r["score"], r["veto"]] for r in dead]
        j = js[i]
        name = card.get("name") or card.get("key") or ("card-%d" % i)
        assert [x[0] for x in py_alive] == [x[0] for x in j["alive"]], (name, "alive 顺序不一致")
        for (a, b) in zip(py_alive, j["alive"]):
            assert abs(a[1] - b[1]) < 1e-6, (name, a, b)
        assert [x[0] for x in py_dead] == [x[0] for x in j["dead"]], (name, "dead 顺序不一致")
        for (a, b) in zip(py_dead, j["dead"]):
            assert abs(a[1] - b[1]) < 1e-6, (name, a, b)
            assert a[2] == b[2], (name, a, b)
        print("parity OK：%s（存活 %d / 出局 %d）" % (name, len(py_alive), len(py_dead)))

    # 属性禁项：中性事实只做硬筛，不改分数
    p_alive, p_dead = preview.rank(preview.materials(), PROP)
    assert p_alive, "属性禁项把榜单清空"
    assert all("导电" not in (r["mat"].get("props") or []) for r in p_alive)
    assert all("半导体" not in (r["mat"].get("props") or []) for r in p_alive)
    glass = [r["score"] for r in p_alive if r["mat"]["short"] == "硼硅玻璃 3.3"]
    assert glass, "硼硅玻璃应还在榜上"
    v304 = [r["veto"] for r in p_dead if r["mat"]["short"] == "不锈钢 304"]
    assert v304 and "属性不符：导电" in v304[0], v304[:1]
    open_alive, _ = preview.rank(preview.materials(), dict(PROP, forbid=[]))
    g_open = [r["score"] for r in open_alive if r["mat"]["short"] == "硼硅玻璃 3.3"][0]
    assert abs(g_open - glass[0]) < 1e-9, (g_open, glass[0])

    # 必须有：只留压电材料；与禁项写同一个值时禁项让位（否则全灭）
    r_alive, r_dead = preview.rank(preview.materials(), REQ)
    assert [r["mat"]["short"] for r in r_alive] == ["PZT 压电陶瓷"], [r["mat"]["short"] for r in r_alive]
    assert "缺少属性：压电" in r_dead[0]["veto"], r_dead[0]["veto"]
    # require 只剩一种材料、却撞上否决时：兜底只放宽到「压电材料能上榜」为止
    assert not preview.rank(preview.materials(), REQ2)[0], "前提：require + 门槛应先全毙"
    soft_req = preview.soften(REQ2)
    s_alive, _ = preview.rank(preview.materials(), soft_req)
    assert [r["mat"]["short"] for r in s_alive] == ["PZT 压电陶瓷"], [r["mat"]["short"] for r in s_alive]
    assert (soft_req.get("audit") or {}).get("softened"), soft_req.get("audit")
    # 只放宽到「刚好放行」为止（PZT 疲劳 2 档），不一路降到 1 档
    v0 = soft_req["veto"][0]
    assert (v0[2] if len(v0) >= 4 else v0[1]) == 2, soft_req["veto"]

    # 禁项把「必须有」的唯一候选毙光时，禁项让位（不能交空榜）
    assert not preview.rank(preview.materials(), REQ3)[0], "前提：REQ3 应先全毙"
    soft3 = preview.soften(REQ3)
    a3, _ = preview.rank(preview.materials(), soft3)
    assert [r["mat"]["short"] for r in a3] == ["PZT 压电陶瓷"], [r["mat"]["short"] for r in a3]
    assert (soft3.get("audit") or {}).get("softened_forbid") == ["退极化"], soft3.get("audit")
    assert "退极化" not in (soft3.get("forbid") or []), soft3.get("forbid")

    nc_req = preview.S.normalize_card(REQ)
    assert nc_req.get("require_conflicts") == ["属性:压电"], nc_req.get("require_conflicts")
    assert nc_req.get("forbid") == [], nc_req.get("forbid")

    # 同一维 max/min 矛盾：max 被丢掉，只留工程底线，榜单不为空
    nc = preview.S.normalize_card(CONFLICT)
    assert len(nc.get("veto_conflicts") or []) == 1, nc.get("veto_conflicts")
    assert preview.rank(preview.materials(), CONFLICT)[0], "矛盾否决处理完仍空榜"

    # 门槛叠加把材料全毙：soften 只在空榜时兜底，并留下可读记录
    assert not preview.rank(preview.materials(), STACKED)[0], "前提：STACKED 应该全毙"
    soft = preview.soften(STACKED)
    assert preview.rank(preview.materials(), soft)[0], "soften 后仍空榜"
    assert "自动放宽门槛" in (soft.get("note") or ""), soft.get("note")
    assert (soft.get("audit") or {}).get("softened"), soft.get("audit")
    assert not (preview.soften(scenes[0]).get("audit") or {}).get("softened"), "非空榜不该被动"

    # 工程门槛阶梯：0.30 档要 4 档（硬度/高温 5 档），已有更严的保留
    import gates
    assert gates._line_for("硬度", 0.32) == 5
    assert gates._line_for("疲劳寿命", 0.32) == 4
    assert gates._line_for("硬度", 0.22) == 3
    assert gates._line_for("疲劳寿命", 0.15) is None
    gcard, gadd = gates.apply_gates({"weights": {"疲劳寿命": 0.32},
                                     "veto": [["疲劳寿命", "min", 2, "旧门槛"]]})
    assert gcard["veto"][0][2] == 4 and gadd[0]["line"] == 4, gcard["veto"]
    gcard2, gadd2 = gates.apply_gates({"weights": {"硬度": 0.35}, "veto": [["硬度", "min", 5, "已有"]]})
    assert gadd2 == [] and gcard2["veto"][0][2] == 5


if __name__ == "__main__":
    main()
    print("ALL PREVIEW CHECKS PASSED")
