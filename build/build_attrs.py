# -*- coding: utf-8 -*-
"""生成《斗蛐蛐 材料基础属性.docx》：56 种基础材料，5 大类，八维五档 + 硬度 + 判定数据。"""
import os

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

import radar
import materials_extra as me
from catalog import DIMS, CATS, MATERIALS, SHORT_NAMES, VERSION, OUT_DOCX, DOC_DIR  # noqa: F401

OUT = OUT_DOCX
ALT_OUT = os.path.join(DOC_DIR, ".build_tmp.docx")
RADAR_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "radar")

_judge_keys = set(me.PRICE) | set(me.MAKE) | set(me.FAIL)
assert set(me.PRICE) == set(me.MAKE) == set(me.FAIL) == _judge_keys, "判定表键不一致"


NAVY = RGBColor(0x1F, 0x38, 0x64)
GRAY = RGBColor(0x7F, 0x7F, 0x7F)
MIDGRAY = RGBColor(0x59, 0x59, 0x59)
GREEN = RGBColor(0x37, 0x56, 0x23)
RED = RGBColor(0xC0, 0x00, 0x00)
LIGHT = RGBColor(0xA6, 0xA6, 0xA6)

# 档位锚点：真实数据口径 → 低/中/高（来源见 文档/材料数据核对.md 的逐条核对）
ANCHORS = [
    ("密度优势", "ρ（g/cm³）", "< 2", "2–3", "3–5", "5–8", "> 8"),
    ("高温性能", "长期服役上限 T（°C）", "> 1200", "800–1200", "400–800", "200–400", "< 200"),
    ("比强度/比刚度", "σ_y/ρ（MPa·cm³/g）", "> 150", "90–150", "50–90", "30–50", "< 30"),
    ("导热", "λ（W/(m·K)）", "> 150", "60–150", "20–60", "5–20", "< 5"),
    ("硬度", "1 软 – 5 硬", "陶瓷/金刚石", "钢/钛/玻璃", "硬塑料/软金属", "软塑料", "橡胶/石墨"),
]


CAT_DIM_NOTES = [
    ("密度优势", "密度 ρ，g/cm³（20 °C）：钢 7.8、钛 4.4、铝 2.7、PE 0.95；ρ 越小档位越高"),
    ("高温性能", "长期服役温度上限 T，°C（受蠕变、氧化限制，不是熔点）：铝 150、钢 400、镍基 900、SiC 1400"),
    ("比强度/比刚度", "比强度 σ/ρ，MPa·cm³/g；比刚度 E/ρ，GPa·cm³/g——单位重量能扛多少力、多不易变形"),
    ("尺寸稳定性", "线膨胀系数 α，10⁻⁶/K；另看吸湿膨胀与残余应力。受载后的挠度不归这一维，看「比强度/比刚度」"),
    ("导热", "导热系数 λ，W/(m·K)（25 °C）：铜 400、铝 200、钢 45、玻璃 1；λ 越大档位越高"),
    ("韧性", "断裂韧性 K_IC，MPa·√m；断后伸长率 A，%：玻璃 0.7、铝合金 30、钢 50–150"),
    ("疲劳寿命", "疲劳极限（10⁷ 循环不破坏的最大应力），MPa；σ-1/σ_b 与 S-N 曲线斜率"),
    ("成本与可制造", "材料单价，元/kg（按坯料计）；制造性：可铸、可焊、可机加、可烧结；废品率与工时"),
    ("硬度", "1 = 橡胶/石墨/PTFE，2 = 软塑料（PE、PP、ABS、PMMA），3 = 硬塑料与软金属（PC、POM、铝、碳钢），4 = 钢/钛/玻璃，5 = 陶瓷/金刚石；1 软、5 硬"),
]


def set_font(run, name="宋体", size=None, bold=None, color=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic:
        run.italic = True
    if color is not None:
        run.font.color.rgb = color


def setup_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
    for name, size in (("Heading 1", 15), ("Heading 2", 12)):
        st = doc.styles[name]
        st.font.name = "微软雅黑"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = NAVY
        st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "微软雅黑")
        st.paragraph_format.keep_with_next = True
        if name == "Heading 1":
            st.paragraph_format.space_before = Pt(14)
            st.paragraph_format.space_after = Pt(4)
        else:
            st.paragraph_format.space_before = Pt(8)
            st.paragraph_format.space_after = Pt(1)


def shade_cell(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def cell_text(cell, text, size=8, bold=False, color=None,
              align=WD_ALIGN_PARAGRAPH.CENTER):
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(1)
    pf.space_after = Pt(1)
    pf.line_spacing = 1.0
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if i:
            p.add_run().add_break()
        r = p.add_run(line)
        set_font(r, "宋体", size, bold, color)


def fixed_table(doc, cols, widths_cm):
    table = doc.add_table(rows=1, cols=cols)
    table.style = "Table Grid"
    table.autofit = False
    tblPr = table._tbl.tblPr
    w = tblPr.find(qn("w:tblW"))
    if w is None:
        w = OxmlElement("w:tblW")
        tblPr.append(w)
    w.set(qn("w:type"), "dxa")
    w.set(qn("w:w"), str(int(sum(widths_cm) * 567)))
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")
    grid = table._tbl.tblGrid
    for gc, cm in zip(grid.gridCol_lst, widths_cm):
        gc.set(qn("w:w"), str(int(cm * 567)))
    for i, cm in enumerate(widths_cm):
        for cell in table.columns[i].cells:
            cell.width = Cm(cm)
    return table


def add_usage(doc):
    doc.add_heading("使用说明", level=1)
    p = doc.add_paragraph()
    r = p.add_run(
        "这份表是「材料斗蛐蛐」的属性卡底座：每种材料给出九维档位、一句强项、一句短板和优点标签，"
        "后续的场景擂台、相克规则和平衡都从这里取数。")
    set_font(r, "宋体", 10.5)

    p = doc.add_paragraph()
    r = p.add_run(
        f"范围：金属 14、无机 12、有机 16、复合 13、功能 7，共 {len(MATERIALS)} 种；复合按聚合物基/金属基/陶瓷基/碳-碳/夹层分五组。"
        "GRCop-42、TaIrTe₄ 这类特种材料留到扩展包。")
    set_font(r, "宋体", 10.5)

    p = doc.add_paragraph()
    r = p.add_run("五档含义：")
    set_font(r, "宋体", 10.5, bold=True)
    r = p.add_run(
        f"很高 / 高 / 中 / 低 / 很低，表示在这 {len(MATERIALS)} 种材料中的相对位置。示例锚点："
        "密度 < 2 g/cm³ 记「很高」、> 8 记「很低」；导热 > 100 W/(m·K) 记「高」以上、< 5 记「低」以下。")
    set_font(r, "宋体", 10.5)

    for text in (
        "九个维度都进判定，也都在雷达图上；卡片正面的「九维」行就是这九个，没有额外附加项。",
        "每场擂台先定 2–3 个关键维度（折叠屏看疲劳，聚变看高温 + 导热），维度太多等于没比。",
        "档位持平，看强项/短板是否命中场景的坑；允许按场景给 ±1 档修正。",
        "档位是初稿，补完锚点再冻结——否则换个时间重打分，标准会漂。表内档位可换算成 1–5 分，方便后面写判定程序。",
        "卡片右侧雷达图：九轴从正上方顺时针为密度、高温、比强度、尺寸、导热、韧性、疲劳、成本、硬度；外圈 5 分（很高），圆心 1 分。",
        "卡片底部「判定」行放成本口径与失效标签；「优点」行是修正加分用的标签（3 档 0.30 / 2 档 0.20 / 1 档 0.10），不进九维；失效标签标「（有对策）」的模式在场景里可放行。",
        "硬度锚点：1 橡胶/石墨/PTFE，2 软塑料（PE、PP、ABS、PMMA），3 硬塑料与软金属（PC、POM、铝、碳钢），4 钢/钛/玻璃/硬质合金基体，5 陶瓷/金刚石。",
    ):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text)
        set_font(r, "宋体", 10.5)

    doc.add_heading("九维口径", level=2)
    table = fixed_table(doc, 2, [3.2, 13.8])
    head = table.rows[0].cells
    for cell, text in zip(head, ("维度", "看什么（物理量 · 典型值）")):
        shade_cell(cell, "D9E2F3")
        cell_text(cell, text, 9, True, color=NAVY)
    for dim, note in CAT_DIM_NOTES:
        row = table.add_row().cells
        cell_text(row[0], dim, 9, True, color=MIDGRAY, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], note, 9, align=WD_ALIGN_PARAGRAPH.LEFT)

    doc.add_heading("档位锚点（真实数据口径）", level=2)
    p = doc.add_paragraph()
    r = p.add_run("下面这张表把「低 / 中 / 高」换成可以查的物理量区间：拿到一个材料的实测值，代进去就知道该给几档。")
    set_font(r, "宋体", 10.5)
    p = doc.add_paragraph()
    r = p.add_run("注意：档位是这池子里的相对位置，锚点用来核对「有没有打反」；换池子（增删材料）时要重算，锚点本身也要跟着复核。")
    set_font(r, "宋体", 10.5, color=MIDGRAY)
    at = fixed_table(doc, 7, [2.6, 3.6, 2.2, 2.2, 2.2, 2.1, 2.1])
    for cell, text in zip(at.rows[0].cells, ("维度", "档位依据", "5 很高", "4 高", "3 中", "2 低", "1 很低")):
        shade_cell(cell, "D9E2F3")
        cell_text(cell, text, 8.5, True, color=NAVY)
    for dim, basis, g5, g4, g3, g2, g1 in ANCHORS:
        row = at.add_row().cells
        cell_text(row[0], dim, 8.5, True, color=MIDGRAY, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], basis, 8.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        for cell, text in zip(row[2:], (g5, g4, g3, g2, g1)):
            cell_text(cell, text, 8.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    p = doc.add_paragraph()
    r = p.add_run("尺寸稳定性、韧性、疲劳寿命、成本这四维暂未给数值锚点（受试样、工艺、批量影响太大），核对时按典型值排序即可；硬度已在上面锚点里按材料类别给出。")
    set_font(r, "宋体", 9, color=LIGHT)


def add_judge_line(cell, price, make, fails):
    p = cell.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(3)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.15
    r = p.add_run("判定：")
    set_font(r, "宋体", 9, True, NAVY)
    r = p.add_run(f"单价 {price} · 制造性 {make}")
    set_font(r, "宋体", 9, True, RGBColor(0x20, 0x20, 0x20))
    r = p.add_run(" ｜ 失效：")
    set_font(r, "宋体", 9, color=LIGHT)
    for i, (mode, mitigated, proc) in enumerate(fails):
        if i:
            r = p.add_run("、")
            set_font(r, "宋体", 9, color=MIDGRAY)
        r = p.add_run(mode)
        set_font(r, "宋体", 9, color=MIDGRAY)
        if mitigated:
            r = p.add_run("（" + (proc or "有对策") + "）")
            set_font(r, "宋体", 9, color=GREEN)


def no_border_table(doc, widths_cm):
    table = doc.add_table(rows=1, cols=len(widths_cm))
    table.autofit = False
    tblPr = table._tbl.tblPr

    w = tblPr.find(qn("w:tblW"))
    if w is None:
        w = OxmlElement("w:tblW")
        tblPr.insert_element_before(w, "w:jc", "w:tblCellSpacing", "w:tblInd",
                                    "w:tblBorders", "w:shd", "w:tblLayout",
                                    "w:tblCellMar", "w:tblLook")
    w.set(qn("w:type"), "dxa")
    w.set(qn("w:w"), str(int(sum(widths_cm) * 567)))

    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "FFFFFF")
        borders.append(el)
    tblPr.insert_element_before(borders, "w:shd", "w:tblLayout", "w:tblCellMar",
                                "w:tblLook", "w:tblCaption", "w:tblDescription")

    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right", "top", "bottom"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), "0")
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.insert_element_before(mar, "w:tblLook", "w:tblCaption", "w:tblDescription")

    grid = table._tbl.tblGrid
    for gc, cm in zip(grid.gridCol_lst, widths_cm):
        gc.set(qn("w:w"), str(int(cm * 567)))
    for i, cm in enumerate(widths_cm):
        for cell in table.columns[i].cells:
            cell.width = Cm(cm)
    return table


def add_dim_line(p, dims, hard):
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.12
    pf.keep_with_next = True
    r = p.add_run("九维：")
    set_font(r, "宋体", 8.4, True, MIDGRAY)
    items = list(dims.items()) + [("硬度", str(hard))]
    for i, (label, value) in enumerate(items):
        if i == 4:
            p.add_run().add_break()
        elif i > 0:
            r = p.add_run(" ｜ ")
            set_font(r, "宋体", 8.4, color=LIGHT)
        r = p.add_run(label)
        set_font(r, "宋体", 8.4, color=MIDGRAY)
        r = p.add_run(" ")
        set_font(r, "宋体", 8.4)
        r = p.add_run(value)
        set_font(r, "宋体", 8.4, True, color=RGBColor(0x20, 0x20, 0x20))


def add_card(doc, idx, mat, img_path, hard, price, make, fails):
    h = doc.add_heading(f"{idx}. {mat['name']}", level=2)
    h.paragraph_format.keep_with_next = True

    table = no_border_table(doc, [11.7, 5.3])
    row = table.rows[0]
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))

    left, right = row.cells
    left.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    right.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    add_dim_line(left.paragraphs[0], mat["dims"], hard)

    p = left.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(3)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.15
    pf.keep_with_next = True
    r = p.add_run("强项：")
    set_font(r, "宋体", 10, True, GREEN)
    r = p.add_run(mat["strong"])
    set_font(r, "宋体", 10, color=RGBColor(0x33, 0x33, 0x33))

    p = left.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.15
    r = p.add_run("优点：")
    set_font(r, "宋体", 9, True, NAVY)
    r = p.add_run(" · ".join(me.MERITS.get(SHORT_NAMES[idx - 1], [])) or "—")
    set_font(r, "宋体", 9, color=RGBColor(0x33, 0x33, 0x33))

    p = left.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(1)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.15
    r = p.add_run("短板：")
    set_font(r, "宋体", 10, True, RED)
    r = p.add_run(mat["weak"])
    set_font(r, "宋体", 10, color=RGBColor(0x33, 0x33, 0x33))

    add_judge_line(left, price, make, fails)

    p = right.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(img_path, width=Cm(4.9))


def add_merit_index(doc):
    h = doc.add_heading("附录四：优点标签索引", level=1)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.page_break_before = True
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run("优点用于修正加分，不进九维、不进雷达；加分按档位：3 档 0.30、2 档 0.20、1 档 0.10；材料个数不限，单个材料 ≤0.80。")
    set_font(r, "宋体", 9, color=GRAY)

    groups = {}
    for short in SHORT_NAMES:
        for tag in me.MERITS.get(short, []):
            groups.setdefault(tag, []).append(short)
    rows = sorted(groups.items(), key=lambda kv: (-me.MERIT_TAGS[kv[0]], kv[0]))

    table = fixed_table(doc, 3, [4.6, 1.6, 10.8])
    for cell, text in zip(table.rows[0].cells, ("优点（档位）", "材料数", "涉及材料")):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 9, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    for tag, shorts in rows:
        row = table.add_row().cells
        cell_text(row[0], "%d 档 · %s" % (me.MERIT_TAGS[tag], tag), 9, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], str(len(shorts)), 9)
        cell_text(row[2], "、".join(shorts), 8, align=WD_ALIGN_PARAGRAPH.LEFT)


def add_matrix(doc):
    h = doc.add_heading("附录：九维速查表", level=1)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.page_break_before = True
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run("与正文卡片同源；改卡片时同步改这里，避免两处打架。")
    set_font(r, "宋体", 9, color=GRAY)

    table = fixed_table(doc, 10, [4.0] + [1.44] * 9)
    headers = ("材料", "密度", "高温", "比强度", "尺寸", "导热", "韧性", "疲劳", "成本", "硬度")
    for cell, text in zip(table.rows[0].cells, headers):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 8, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)

    for i, mat in enumerate(MATERIALS):
        row = table.add_row().cells
        cell_text(row[0], SHORT_NAMES[i], 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        for cell, dim in zip(row[1:1 + len(DIMS)], DIMS):
            cell_text(cell, mat["dims"][dim], 8)
        cell_text(row[-1], str(me.HARD[SHORT_NAMES[i]]), 8, True)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    r = p.add_run("读法：很高 = 5 分，很低 = 1 分；成本维越高＝越便宜好造；最后一列硬度 1 软、5 硬，也进雷达图。")
    set_font(r, "宋体", 9, color=GRAY)


def add_judge_matrix(doc):
    h = doc.add_heading("附录二：判定数据", level=1)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.page_break_before = True
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run("成本拆成「单价 / 制造性」两栏；「（有对策）」的失效模式在场景里可放行，未标的按一票否决处理。")
    set_font(r, "宋体", 9, color=GRAY)

    table = fixed_table(doc, 6, [2.9, 1.8, 2.2, 2.2, 3.4, 4.5])
    for cell, text in zip(table.rows[0].cells, ("材料", "硬度\n1 软–5 硬", "单价\n1 贵–10 便宜", "制造性\n（高＝易造）", "属性\n（中性事实）", "失效标签")):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 8 if "\n" in text else 9, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)

    for i, mat in enumerate(MATERIALS):
        short = SHORT_NAMES[i]
        price, make = me.PRICE[short], me.MAKE[short]
        label = "、".join(m + (("（" + proc + "）") if proc else ("（有对策）" if ok else "")) for m, ok, proc in me.FAIL[short])
        row = table.add_row().cells
        cell_text(row[0], short, 9, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], str(me.HARD[short]), 9, True)
        cell_text(row[2], str(price), 9, True)
        cell_text(row[3], str(make), 9, True)
        cell_text(row[4], "、".join(me.PROPS[short]), 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[5], label, 8.5, align=WD_ALIGN_PARAGRAPH.LEFT)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    r = p.add_run(
        "读法：三栏都是分越高越有利——硬度 5＝最硬、单价 10＝最便宜、制造性 5＝最好造；本表只服务判定，正面的九维是展示口径。"
        "属性是中性的客观事实（导电/透明/铁磁/压电……），只用来做硬筛：卡里写「属性:导电」表示这类材料不能用，"
        "它不参与打分、也不改任何材料的分数。")
    set_font(r, "宋体", 9, color=GRAY)


def add_tag_index(doc):
    groups = {}
    for short in SHORT_NAMES:
        for mode, mitigated, proc in me.FAIL[short]:
            groups.setdefault(mode, []).append((short, mitigated, proc))

    total = sum(len(v) for v in groups.values())
    h = doc.add_heading("附录三：失效标签索引", level=1)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.page_break_before = True
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run(
        f"共 {total} 个标签、{len(groups)} 种模式，按「大类 / 小类」排序；"
        "禁项可写具体标签或小类，大类只作导航。带「对策」的工艺可放行。")
    set_font(r, "宋体", 9, color=GRAY)

    table = fixed_table(doc, 5, [3.3, 3.3, 0.9, 3.4, 6.1])
    for cell, text in zip(table.rows[0].cells, ("类别（大类 / 小类）", "失效模式", "数量", "对策", "涉及材料")):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 9, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)

    import catalog as _cat

    def _order(mode):
        sub = _cat.TAG_SUB.get(mode, "")
        cls = _cat.SUB_CLASS.get(sub, "")
        ci = _cat.CLASS_ORDER.index(cls) if cls in _cat.CLASS_ORDER else 99
        si = _cat.SUB_ORDER.index(sub) if sub in _cat.SUB_ORDER else 99
        return (ci, si, mode)

    for mode, items in sorted(groups.items(), key=lambda kv: _order(kv[0])):
        sub = _cat.TAG_SUB.get(mode, "")
        cls = _cat.SUB_CLASS.get(sub, "")
        procs = sorted({proc for _, _, proc in items if proc})
        label = "、".join(s + (("（" + proc + "）") if proc else "") for s, ok, proc in items)
        row = table.add_row().cells
        cell_text(row[0], f"{cls} / {sub}" if cls else "—", 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], mode, 9, True, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[2], str(len(items)), 9)
        cell_text(row[3], "、".join(procs) if procs else "—", 8, color=GREEN if procs else MIDGRAY,
                  align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[4], label, 8, align=WD_ALIGN_PARAGRAPH.LEFT)


def add_footer(doc):
    section = doc.sections[0]
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"材料斗蛐蛐 · 基础属性卡 v{VERSION} ｜ {len(MATERIALS)} 种材料 / 5 大类 ｜ 第 ")
    set_font(r, "宋体", 8, color=GRAY)
    run = p.add_run()
    set_font(run, "宋体", 8, color=GRAY)
    fld1 = OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "end")
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    r = p.add_run(" 页")
    set_font(r, "宋体", 8, color=GRAY)


def main(save_path=None):
    paths = radar.render_all(MATERIALS, SHORT_NAMES, RADAR_DIR, me.HARD)
    doc = Document()
    setup_styles(doc)

    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(2.0)

    props = doc.core_properties
    props.title = "材料斗蛐蛐 · 基础属性卡"
    props.subject = f"{len(MATERIALS)} 种基础材料 / 5 大类 / 九维五档 + 强项与短板"
    props.author = "材料笔记"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("材料斗蛐蛐 · 基础属性卡")
    set_font(r, "微软雅黑", 22, True, NAVY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run(f"{len(MATERIALS)} 种基础材料 / 5 大类 · 九维五档 + 九轴雷达图 + 判定数据 + 标签索引")
    set_font(r, "宋体", 10.5, color=MIDGRAY)

    add_usage(doc)

    idx = 0
    for cat_idx, (cat_name, intro) in enumerate(CATS):
        num = "一二三四五"[cat_idx]
        h = doc.add_heading(f"{num}、{cat_name}", level=1)
        h.paragraph_format.keep_with_next = True
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(intro)
        set_font(r, "宋体", 9.5, italic=True, color=GRAY)
        last_group = None
        for pos, mat in enumerate(MATERIALS):
            if mat["cat"] != cat_idx:
                continue
            if cat_idx == 3:
                group = me.SUBGROUPS[SHORT_NAMES[pos]]
                if group != last_group:
                    gh = doc.add_heading(group, level=3)
                    gh.paragraph_format.keep_with_next = True
                    gh.paragraph_format.page_break_before = False
                    gh.paragraph_format.keep_together = True
                    gh.paragraph_format.space_before = Pt(6)
                    last_group = group
            idx += 1
            short = SHORT_NAMES[pos]
            add_card(doc, idx, mat, paths[pos], me.HARD[short], me.PRICE[short], me.MAKE[short], me.FAIL[short])

    add_matrix(doc)
    add_judge_matrix(doc)
    add_tag_index(doc)
    add_merit_index(doc)
    add_footer(doc)
    target = save_path or ALT_OUT
    doc.save(target)
    print("saved:", target)
    if save_path is None:
        try:
            os.replace(ALT_OUT, OUT)
            print("replaced:", OUT)
        except PermissionError:
            print("locked, kept:", ALT_OUT)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
