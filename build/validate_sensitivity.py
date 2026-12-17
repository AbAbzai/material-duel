# -*- coding: utf-8 -*-
"""校验《斗蛐蛐 敏感性检验.docx》：结构、数值范围、可复现、与基准一致。"""
import re
import sys

from docx import Document

import scenario
import sensitivity as sens


def pct(text):
    return float(text.strip().replace("%", "")) / 100.0


def main(path):
    doc = Document(path)
    tables = doc.tables
    assert len(tables) == 3, f"tables = {len(tables)}"
    t1 = [t for t in tables if len(t.columns) == 7][0]
    t2 = [t for t in tables if len(t.columns) == 3][0]
    t3 = [t for t in tables if len(t.columns) == 5][0]
    assert len(t1.rows) == 4 and len(t3.rows) == 4, (len(t1.rows), len(t3.rows))

    results = [sens.run(sc) for sc in scenario.SCENARIOS]
    for sc, r in zip(scenario.SCENARIOS, results):
        assert r["top1"] >= 0.85, (sc["key"], r["top1"])
        for v in r["pos"]:
            assert v is None or 0.0 <= v <= 1.0, (sc["key"], r["pos"])
    # 复现性
    again = [sens.run(sc) for sc in scenario.SCENARIOS]
    for a, b in zip(results, again):
        assert a["top3"] == b["top3"] and a["top1"] == b["top1"], "不可复现"

    for row, sc, r in zip(t1.rows[1:], scenario.SCENARIOS, results):
        cells = [c.text.strip() for c in row.cells]
        assert cells[0] == sc["name"], cells[0]
        assert cells[1] == "、".join(r["base"]), cells[1]
        assert cells[2] == f"{r['top1']:.0%}", (cells[2], r["top1"])
        assert cells[3] == f"{r['top3']:.0%}", (cells[3], r["top3"])
        assert cells[6] in ("稳", "边缘", "不稳"), cells[6]
        for value in (r["top1"], r["top3"]):
            assert 0.0 <= value <= 1.0
        print(f"{sc['key']}: top1 {r['top1']:.0%} / top3 {r['top3']:.0%} / {cells[6]} OK")

    # 基准前三与场景判定一致
    for sc, r in zip(scenario.SCENARIOS, results):
        alive, _ = scenario.rank(sc)
        assert r["base"] == [x["name"] for x in alive[:3]]

    for row, sc, r in zip(t3.rows[1:], scenario.SCENARIOS, results):
        cells = [c.text.strip() for c in row.cells]
        assert cells[0] == sc["name"], cells[0]
        for k in range(3):
            want = "—" if r["pos"][k] is None else f"{r['pos'][k]:.0%}"
            assert cells[1 + k] == want, (cells[1 + k], want)
        print(f"{sc['key']}: 逐名次 " + " / ".join("—" if r['pos'][k] is None else f"{r['pos'][k]:.0%}" for k in range(3)))

    text = "\n".join(p.text for p in doc.paragraphs)
    assert "扰动" in text and "结论" in text
    assert re.search(r"种子|seed", text, re.I)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else sens.OUT)
