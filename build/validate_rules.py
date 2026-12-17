# -*- coding: utf-8 -*-
"""校验《斗蛐蛐 判定规则》：章节、两张表、数字与脚本同源、页脚。"""
import os
import sys

from docx import Document

import rules
import scenario
import materials_extra as me


def main(path):
    doc = Document(path)
    h1 = [p.text.strip() for p in doc.paragraphs if p.style.name == "Heading 1"]
    expect_h1 = ["一、判定五步", "二、九维口径", "三、标签怎么用",
                 "四、现行场景参数", "五、这套规则的边界", "六、复算与出处"]
    assert h1 == expect_h1, h1

    tables = doc.tables
    assert len(tables) == 2, len(tables)
    dims, scen = tables
    assert len(dims.columns) == 2 and len(dims.rows) == 10, (len(dims.rows), len(dims.columns))
    assert len(scen.columns) == 5 and len(scen.rows) == 4, (len(scen.rows), len(scen.columns))
    assert [c.text for c in dims.rows[0].cells] == ["维度", "看什么"]
    assert [c.text for c in scen.rows[0].cells] == ["场景", "权重", "阈值否决", "禁项（标签）", "修正 ±1"]

    for row, sc in zip(scen.rows[1:], scenario.SCENARIOS):
        cells = [c.text for c in row.cells]
        assert cells[0] == sc["name"], cells[0]
        assert cells[1] == rules.weights_text(sc), (cells[1], rules.weights_text(sc))
        assert cells[2] == rules.veto_text(sc), (cells[2], rules.veto_text(sc))
        assert cells[3] == rules.forbid_text(sc), (cells[3], rules.forbid_text(sc))
        assert cells[4] == rules.bias_text(sc), (cells[4], rules.bias_text(sc))
        alive, _ = scenario.rank(sc)
        assert alive[0]["name"] in " ".join(p.text for p in doc.paragraphs), alive[0]["name"]

    modes = {}
    for items in me.FAIL.values():
        for mode, mitigated, _proc in items:
            modes.setdefault(mode, []).append(mitigated)
    total = sum(len(v) for v in modes.values())
    text = "\n".join(p.text for p in doc.paragraphs)
    assert f"{total} 个" in text, total
    assert f"{len(modes)} 种模式" in text, len(modes)
    assert "附录三" in text

    footer = doc.sections[0].footer.paragraphs[0].text
    assert "判定规则 v0.1" in footer, footer
    print(f"tables OK | {total} tags / {len(modes)} modes | ALL CHECKS PASSED")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else rules.OUT)
