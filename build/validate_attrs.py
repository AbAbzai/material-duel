# -*- coding: utf-8 -*-
"""校验生成的《斗蛐蛐 材料基础属性.docx》（v0.9：56 种、九维统一口径）。"""
import glob
import os
import sys

from docx import Document
from docx.oxml.ns import qn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_attrs import MATERIALS, CATS, DIMS, OUT, ALT_OUT, SHORT_NAMES, RADAR_DIR
import materials_extra as me

def _default_path():
    if os.path.exists(ALT_OUT):
        return ALT_OUT
    if os.path.exists(OUT):
        return OUT
    docs = os.path.dirname(OUT)
    hits = sorted(glob.glob(os.path.join(docs, "斗蛐蛐 材料基础属性*.docx")))
    return hits[-1] if hits else OUT


PATH = sys.argv[1] if len(sys.argv) > 1 else _default_path()
print("checking:", PATH)
doc = Document(PATH)

h1 = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
h2 = [p.text for p in doc.paragraphs if p.style.name == "Heading 2"]
cards = [t for t in h2 if t[0].isdigit()]
print("H1:", h1)
print("H2 count:", len(h2), "| cards:", len(cards))
assert len(cards) == len(MATERIALS), len(cards)
assert cards[0].startswith("1. ") and cards[-1].startswith(f"{len(MATERIALS)}. ")
assert "附录：九维速查表" in h1 and "附录二：判定数据" in h1

tables = doc.tables
assert len(tables) == len(MATERIALS) + 6, len(tables)
dim_tbl = [t for t in tables if len(t.columns) == 2 and len(t.rows) == 10][0]
mat_tbl = [t for t in tables if len(t.columns) == 10][0]
judge_tbl = [t for t in tables if len(t.columns) == 6][0]
tag_tbl = [t for t in tables if len(t.columns) == 5 and t.rows[0].cells[0].text.startswith("类别")][0]
card_tbls = [t for t in tables if len(t.columns) == 2 and len(t.rows) == 1]
assert len(card_tbls) == len(MATERIALS), len(card_tbls)
assert len(mat_tbl.rows) == len(MATERIALS) + 1 and len(judge_tbl.rows) == len(MATERIALS) + 1

# 矩阵与源数据逐格比对
short = ["密度", "高温", "比强度", "尺寸", "导热", "韧性", "疲劳", "成本", "硬度"]
hdr = [c.text for c in mat_tbl.rows[0].cells]
print("matrix header:", hdr)
assert hdr == ["材料"] + short, hdr
for r, mat, sn in zip(mat_tbl.rows[1:], MATERIALS, SHORT_NAMES):
    cells = [c.text for c in r.cells]
    assert cells[0] == sn, (cells[0], sn)
    for cell, dim in zip(cells[1:1 + len(DIMS)], DIMS):
        assert cell == mat["dims"][dim], (mat["name"], dim, cell)
    assert cells[-1] == str(me.HARD[sn]), (sn, cells[-1])
for r, sn in zip(mat_tbl.rows[1:], SHORT_NAMES):
    if sn == "CFRP T300/环氧":
        assert r.cells[DIMS.index("比强度/比刚度") + 1].text == "很高", "CFRP 比强度应为很高"
print("matrix data OK")

# 判定数据表
print("judge header:", [c.text for c in judge_tbl.rows[0].cells])
assert [c.text.replace("\n", "") for c in judge_tbl.rows[0].cells] == ["材料", "硬度1 软–5 硬", "单价1 贵–10 便宜", "制造性（高＝易造）", "属性（中性事实）", "失效标签"]
for r, sn in zip(judge_tbl.rows[1:], SHORT_NAMES):
    cells = [c.text for c in r.cells]
    assert cells[0] == sn, (cells[0], sn)
    assert cells[1] == str(me.HARD[sn]), (sn, cells[1])
    assert cells[2] == str(me.PRICE[sn]), (sn, cells[2])
    assert cells[3] == str(me.MAKE[sn]), (sn, cells[3])
    assert cells[4] == "、".join(me.PROPS[sn]), (sn, cells[4])
    expect = "、".join(m + (("（" + proc + "）") if proc else ("（有对策）" if ok else "")) for m, ok, proc in me.FAIL[sn])
    assert cells[5] == expect, (sn, cells[5], expect)
print("judge table OK")

# 标签索引表（5 列：类别/失效模式/数量/对策/涉及材料）
import catalog as _cat
groups = {}
for sn in SHORT_NAMES:
    for mode, mitigated, proc in me.FAIL[sn]:
        groups.setdefault(mode, []).append((sn, mitigated, proc))
assert len(tag_tbl.rows) == len(groups) + 1, (len(tag_tbl.rows), len(groups))
assert [c.text.replace("\n", "") for c in tag_tbl.rows[0].cells] == ["类别（大类 / 小类）", "失效模式", "数量", "对策", "涉及材料"]
assert len(tag_tbl.columns) == 5
def _order(mode):
    sub = _cat.TAG_SUB.get(mode, "")
    cls = _cat.SUB_CLASS.get(sub, "")
    ci = _cat.CLASS_ORDER.index(cls) if cls in _cat.CLASS_ORDER else 99
    si = _cat.SUB_ORDER.index(sub) if sub in _cat.SUB_ORDER else 99
    return (ci, si, mode)
expect_rows = []
for mode, items in sorted(groups.items(), key=lambda kv: _order(kv[0])):
    sub = _cat.TAG_SUB.get(mode, "")
    cls = _cat.SUB_CLASS.get(sub, "")
    procs = sorted({proc for _, _, proc in items if proc})
    label = "、".join(s + (("（" + proc + "）") if proc else "") for s, ok, proc in items)
    expect_rows.append([f"{cls} / {sub}" if cls else "—", mode, str(len(items)), "、".join(procs) if procs else "—", label])
for row, exp in zip(tag_tbl.rows[1:], expect_rows):
    assert [c.text for c in row.cells] == exp, ([c.text for c in row.cells], exp)
print("tag index OK")

# 附录顺序
assert h1.index("附录二：判定数据") < h1.index("附录三：失效标签索引")

# 每张卡：左格 八维/强项/短板/判定，右格一张图
for rows_tbl, mat, sn in zip(card_tbls, MATERIALS, SHORT_NAMES):
    left, right = rows_tbl.rows[0].cells
    text = left.text
    for token in ("九维：", "强项：", "短板：", "判定：", "密度优势", "成本与可制造",
                  f"硬度 {me.HARD[sn]}"):
        assert token in text, (mat["name"], token)
    assert "强项：" + mat["strong"] in text, mat["name"]
    assert "短板：" + mat["weak"] in text, mat["name"]
    assert f"单价 {me.PRICE[sn]} · 制造性 {me.MAKE[sn]}" in text, mat["name"]
    for mode, mitigated, proc in me.FAIL[sn]:
        assert mode in text, (mat["name"], mode)
    assert right._tc.findall(".//" + qn("w:drawing")), mat["name"]
print("cards OK")

# 图片
shapes = doc.inline_shapes
assert len(shapes) == len(MATERIALS), len(shapes)
widths = {round(s.width.cm, 2) for s in shapes}
print("inline shapes:", len(shapes), "| widths(cm):", widths)
assert widths == {4.9}, widths
pngs = sorted(f for f in os.listdir(RADAR_DIR) if f.lower().endswith(".png"))
assert len(pngs) == len(MATERIALS), len(pngs)
from PIL import Image

for f in pngs:
    with Image.open(os.path.join(RADAR_DIR, f)) as im:
        assert im.size == (600, 600), (f, im.size)
print("radar pngs OK")

# 字体检查：正文 eastAsia 宋体，标题 eastAsia 微软雅黑
st = doc.styles["Normal"]
print("Normal eastAsia:", st.element.rPr.rFonts.get(qn("w:eastAsia")))
st1 = doc.styles["Heading 1"]
print("Heading1 eastAsia:", st1.element.rPr.rFonts.get(qn("w:eastAsia")))

sec = doc.sections[0]
print("page cm:", round(sec.page_width.cm, 1), "x", round(sec.page_height.cm, 1),
      "margins:", round(sec.left_margin.cm, 1), round(sec.right_margin.cm, 1))
print("footer:", sec.footer.paragraphs[0].text)
all_text = "\n".join(p.text for p in doc.paragraphs)
for t in doc.tables:
    for row in t.rows:
        for c in row.cells:
            all_text += "\n" + c.text
assert "八维" not in all_text, "文档里还残留「八维」"
h3 = [p.text for p in doc.paragraphs if p.style.name == "Heading 3"]
assert h3 == ["聚合物基", "金属基", "陶瓷基", "碳-碳", "夹层与结构"], h3
print("nine-dim wording OK")
print("ALL CHECKS PASSED")
