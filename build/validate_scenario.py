# -*- coding: utf-8 -*-
"""校验《斗蛐蛐 场景试跑.docx》：结构、行数、复算分数、排序与出局标记。"""
import os
import sys

from docx import Document

import scenario


def main(path):
    assert os.path.exists(path), path
    doc = Document(path)
    tables = doc.tables
    assert len(tables) == 7, f"tables = {len(tables)}"

    results = [scenario.rank(sc) for sc in scenario.SCENARIOS]
    res_tables = [t for t in tables if len(t.columns) == 6]
    assert len(res_tables) == 3, len(res_tables)

    for sc, (alive, dead), table in zip(scenario.SCENARIOS, results, res_tables):
        rows = table.rows
        assert len(rows) == len(scenario.MATERIALS) + 1, f"{sc['key']} rows = {len(rows)}"
        body = rows[1:]
        for i, r in enumerate(alive):
            cells = [c.text.strip() for c in body[i].cells]
            assert cells[0] == str(r["rank"]), (cells[0], r["rank"])
            assert cells[1] == r["name"], (cells[1], r["name"])
            assert cells[2] == f"{r['score']:.2f}", (cells[2], r["score"])
            assert cells[5] == "进榜", cells[5]
        for j, r in enumerate(dead):
            cells = [c.text.strip() for c in body[len(alive) + j].cells]
            assert cells[0] == "—", cells[0]
            assert cells[1] == r["name"], cells[1]
            assert cells[5] == scenario.veto_text(r["veto"]), (cells[2], r["veto"])
        scores = [float(c[2].text) for c in [row.cells for row in body[:len(alive)]]]
        assert scores == sorted(scores, reverse=True), f"{sc['key']} 未单调: {scores}"
        print(f"{sc['key']}: {len(alive)} 进榜 / {len(dead)} 出局 OK")

    summary = [t for t in tables if len(t.columns) == 4][0]
    assert len(summary.rows) == 4, len(summary.rows)

    tops = {sc["key"]: alive[0]["name"] for sc, (alive, _d) in zip(scenario.SCENARIOS, results)}
    assert len(tops) == 3 and all(tops.values()), tops
    print("当前第一:", tops)
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "判定规则" in text and "数据问题清单" in text and "判定数据说明" in text
    assert "材料单价" in text and "失效" in text
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else scenario.OUT)
