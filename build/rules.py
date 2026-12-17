# -*- coding: utf-8 -*-
"""生成《斗蛐蛐 判定规则》：把现行判法写成两页说明。数字全部从 scenario/materials_extra 现算。"""
import os
import sys

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

import build_attrs as ba
import scenario
import materials_extra as me
from catalog import VERSION

DIR = r"C:\Users\czz20\Desktop\材料\斗蛐蛐"
OUT = os.path.join(DIR, "文档", "斗蛐蛐 判定规则.docx")
ALT_OUT = os.path.join(DIR, "文档", ".rules_tmp.docx")

DIM_DIRECTION = {
    "密度优势": "越高越好（密度越低）",
    "高温性能": "越高越好（长期温度上限）",
    "比强度/比刚度": "越高越好（单位重量）",
    "尺寸稳定性": "越高越好（热膨胀小）",
    "导热": "越高越好（λ 大）",
    "韧性": "越高越好（断裂韧性）",
    "疲劳寿命": "越高越好（循环寿命）",
    "成本与可制造": "越高越好（便宜好造）",
}

DIM_WHAT = {
    "密度优势": "密度 ρ",
    "高温性能": "长期服役温度上限 T，不是熔点",
    "比强度/比刚度": "σ/ρ 与 E/ρ",
    "尺寸稳定性": "线膨胀系数 α 与模量 E",
    "导热": "导热系数 λ",
    "韧性": "断裂韧性 K_IC 与伸长率",
    "疲劳寿命": "疲劳极限与 S-N 曲线",
    "成本与可制造": "展示维度；判定层拆成单价（10 档，10＝最便宜）/ 制造性（5＝最好造）两栏，本身不可选权重",
    "硬度": "1 橡胶/石墨/PTFE，2 软塑料，3 硬塑料与软金属，4 钢/钛/玻璃，5 陶瓷/金刚石；1 软、5 硬",
}


def weights_text(sc):
    items = sorted(sc["weights"].items(), key=lambda kv: -kv[1])
    return " · ".join(f"{scenario.DIM_SHORT.get(d, d)} .{int(round(w * 100)):02d}" for d, w in items)


def veto_text(sc):
    parts = []
    for dim, line, _ in sc.get("veto", []):
        parts.append(f"{scenario.DIM_SHORT.get(dim, dim)} < {scenario.GRADE_OF[line]}")
    return "；".join(parts) if parts else "无"


def forbid_text(sc):
    return "\n".join(sorted(sc.get("forbid", set()))) or "无"


def bias_text(sc):
    if not sc["bias"]:
        return "无"
    return "\n".join(f"{name.split(' ')[0]} {'+' if v > 0 else '−'}{abs(v)}" for name, (v, _) in sc["bias"].items())


def add_title(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("材料斗蛐蛐 · 判定规则")
    ba.set_font(r, "微软雅黑", 20, True, ba.NAVY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run("试行 v0.1 · 一个场景一张卡：先过门槛，再比加权，同分看主维度")
    ba.set_font(r, "宋体", 9.5, color=ba.GRAY)


def add_one_liner(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run("一句话：")
    ba.set_font(r, "宋体", 10.5, True, ba.NAVY)
    r = p.add_run("某个场景里，材料先要过「硬门槛」——温度不够、会裂、会腐蚀，直接出局；"
                  "过门槛的再按场景权重加权打分；同分的才比该场景的主维度。")
    ba.set_font(r, "宋体", 10.5)


def add_steps(doc):
    h = doc.add_heading("一、判定五步", level=1)
    h.paragraph_format.keep_with_next = True
    steps = [
        ("取分", "九维档位：很高 5 / 高 4 / 中 3 / 低 2 / 很低 1。成本只占一栏：料费（10 档，10＝最便宜，按 /2 折回 5 分制）"
                 "与工艺（5＝最好造）按 cost_split 合成一个成本分，分越高越有利。"),
        ("加权", "总分 = Σ（维度分 × 权重）。每个场景权重单独给、和为 1，写在场景卡上。"),
        ("否决", "两条，命中任一即出局，且先查阈值：①阈值否决——某维低于场景线（如热端 高温 < 高）或高于上限（如贴身衣物 硬度 > 软，写法 ['硬度', 'max', 2, 理由]）；"
                 "②失效否决——材料标签命中场景禁项，且没有「（有对策）」；带具名工艺的（如 腐蚀（化学转化膜））同样放行。"),
        ("修正", "优点加分（按标签档位累加，单材料 ≤0.80），是软偏好，不改门槛与否决。AI 生成的修正必须带类别"
                 "（工艺成熟度 / 供应与价格 / 规范强制 / 装配与维护 / 服役经验）和具体事实依据，服务端会丢弃无据或超差的修正。"),
        ("排序", "总分降序 → 同分比该场景主维度分 → 再同分按材料序号。第三名起只算备选，不凑前三。"),
    ]
    for i, (name, text) in enumerate(steps, 1):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.6)
        pf.first_line_indent = Cm(-0.6)
        pf.space_after = Pt(4)
        pf.line_spacing = 1.25
        r = p.add_run(f"{i}. {name}：")
        ba.set_font(r, "宋体", 10.5, True, ba.NAVY)
        r = p.add_run(text)
        ba.set_font(r, "宋体", 10.5)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.line_spacing = 1.25
    r = p.add_run("价位：")
    ba.set_font(r, "宋体", 9.5, True, ba.MIDGRAY)
    r = p.add_run("AI 生成场景卡时会判一个价格定位（入门 / 大众 / 中端 / 高端 / 奢侈），把「成本」这一栏的权重"
                  "夹进区间（0.24–0.30 / 0.18–0.24 / 0.12–0.18 / 0.06–0.12 / ≤0.06；上限 0.30 是 bench 量出来的，"
                  "超过 0.30 的成本权重压回 0.30，其余维按比例放大）；栏内单价与制造性的比例"
                  "由模型按场景给（cost_split），迁移旧卡时按旧两栏比例还原。只约束生成起点，不改算分。")
    ba.set_font(r, "宋体", 9.5, color=ba.MIDGRAY)


def add_dims(doc):
    h = doc.add_heading("二、九维口径", level=1)
    h.paragraph_format.keep_with_next = True
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run("所有维度都按「分越高越有利」记账：密度维已经翻成「密度优势」，成本是一栏、栏内分料费与工艺。")
    ba.set_font(r, "宋体", 9, color=ba.GRAY)

    table = ba.fixed_table(doc, 2, [3.4, 13.6])
    for cell, text in zip(table.rows[0].cells, ("维度", "看什么")):
        ba.shade_cell(cell, "1F3864")
        ba.cell_text(cell, text, 9, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    for dim in [
        "密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性", "导热", "韧性", "疲劳寿命",
        "成本与可制造", "硬度",
    ]:
        row = table.add_row().cells
        ba.cell_text(row[0], dim, 9, True, align=WD_ALIGN_PARAGRAPH.LEFT)
        ba.cell_text(row[1], DIM_WHAT[dim], 9, align=WD_ALIGN_PARAGRAPH.LEFT)


def add_scenarios(doc):
    h = doc.add_heading("四、现行场景参数", level=1)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.page_break_before = True

    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run("权重和为 1，按分数从高到低写；否决越靠前越早生效，命中即出局，不参与排名。")
    ba.set_font(r, "宋体", 9, color=ba.GRAY)

    table = ba.fixed_table(doc, 5, [3.0, 5.8, 2.4, 3.6, 2.2])
    for cell, text in zip(table.rows[0].cells, ("场景", "权重", "阈值否决", "禁项（标签）", "修正 ±1")):
        ba.shade_cell(cell, "1F3864")
        ba.cell_text(cell, text, 9, True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for sc in scenario.SCENARIOS:
        row = table.add_row().cells
        ba.cell_text(row[0], sc["name"], 9, True, align=WD_ALIGN_PARAGRAPH.LEFT)
        ba.cell_text(row[1], weights_text(sc), 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        ba.cell_text(row[2], veto_text(sc), 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        ba.cell_text(row[3], forbid_text(sc), 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        ba.cell_text(row[4], bias_text(sc), 8, align=WD_ALIGN_PARAGRAPH.LEFT)

    tops = []
    for sc in scenario.SCENARIOS:
        alive, _ = scenario.rank(sc)
        tops.append(f"{sc['name'].split('（')[0]} {alive[0]['name']} {alive[0]['score']:.2f}")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    r = p.add_run("当前第一：" + "；".join(tops) + "。")
    ba.set_font(r, "宋体", 9.5, color=ba.MIDGRAY)


def add_tags(doc):
    modes = {}
    for items in me.FAIL.values():
        for mode, mitigated, _proc in items:
            modes.setdefault(mode, []).append(mitigated)
    total = sum(len(v) for v in modes.values())
    h = doc.add_heading("三、标签怎么用", level=1)
    h.paragraph_format.keep_with_next = True
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.3
    r = p.add_run(
        f"每种材料带 2–3 个失效标签，现共 {total} 个、{len(modes)} 种模式。"
        "标签落在场景「禁项」里且没有对策 → 否决；带对策（旧写「+」，现在写「@工艺」如 腐蚀@化学转化膜）→ 放行。"
        "标签分两级：8 大类只导航，禁项写 24 个小类之一或具体标签，写大类视为非法。"
        f"清单见《材料基础属性 v{VERSION}》附录三。")
    ba.set_font(r, "宋体", 10)

    p = doc.add_paragraph()
    r = p.add_run(
        "优点（用于加分修正）：每个材料另有 2–3 个优点标签，三档——3 档 0.30（食品接触/生物相容/阻燃/可修磨）、"
        "2 档 0.20（可焊/可粘复合/绝缘/导热界面/透明/自润滑/低磁）、1 档 0.10（可回收/低挥发/供应稳定/牌号齐全/轻量化集成/免维护）。"
        "优点不进九维与雷达、不当否决；修正只认该材料真实拥有的优点、加分须等于档位之和（≤0.80），材料个数不限。")
    ba.set_font(r, "宋体", 10)
    ba.set_font(r, "宋体", 10)


def add_limits(doc):
    h = doc.add_heading("五、这套规则的边界", level=1)
    h.paragraph_format.keep_with_next = True
    limits = [
        f"五档是 {len(ba.MATERIALS)} 种材料内的相对位置，「中」和「高」之间分不开，稠密区只能靠标签和修正区分。",
        "候选池薄：热端只有十来个候选，第三名常落在并列带；想再往上凑得补 C/C、难熔金属。",
        "外观、手感、工艺窗口不在九维里，只能用「外观受限」这类标签兜底。",
        "标签目前是二元的「有/无对策」，没有对策成本和残余失效率；工艺名已入库，尚未参与扣分。",
        "±1 修正应只占少数；一旦多数名次要靠它，说明权重或标签该改，而不是继续加修正。",
        "否决过严（存活过少或整类被灭）与单维权重独占会被体检要求修正；服务端只会把杀得最多的那条否决自动放宽一档，不会替你改判据。",
    ]
    for text in limits:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text)
        ba.set_font(r, "宋体", 10)


def add_repro(doc):
    h = doc.add_heading("六、复算与出处", level=1)
    h.paragraph_format.keep_with_next = True
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.3
    r = p.add_run(
        "python scenario.py 重生成《场景试跑》；python sensitivity.py 重跑权重 ±20%、档位 ±1 的扰动检验；"
        f"数据源＝《材料基础属性 v{VERSION}》+ materials_extra.py，本页数字（权重、否决线、禁项、标签数）都从脚本现算，不手抄。")
    ba.set_font(r, "宋体", 9.5)

    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run(
        "算分只有一份规范（score.py），文档、基准、自审都调它；engine.js 是它的 JS 版，"
        "由 12 张随机卡逐名逐分比对锁住。")
    ba.set_font(r, "宋体", 9.5)

    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(4)
    r = p.add_run(
        "排序细则：总分降序 → 该场景主维度分数降序 → 材料序号；出局按总分降序另列，不参与名次。"
        "修正只认材料真实拥有的优点与档位加分，服务端会把无据或超额的删掉并写明原因。"
        "反向权重（dir = −1）≥0.2 必须有上限否决：没有就补上限 3，≥0.3 补上限 2，模型给的更松上限会被收紧，避免「越软越好」的场景被硬材料钻空子。")
    ba.set_font(r, "宋体", 9.5)


def add_footer(doc):
    section = doc.sections[0]
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"材料斗蛐蛐 · 判定规则 v{VERSION} ｜ 第 ")
    ba.set_font(r, "宋体", 8, color=ba.GRAY)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "16")
    rPr.append(sz)
    run.append(rPr)
    t = OxmlElement("w:t")
    t.text = "1"
    run.append(t)
    fld.append(run)
    p._p.append(fld)
    r = p.add_run(" 页")
    ba.set_font(r, "宋体", 8, color=ba.GRAY)


def main(save_path=None):
    doc = Document()
    ba.setup_styles(doc)
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)

    add_title(doc)
    add_one_liner(doc)
    add_steps(doc)
    add_dims(doc)
    add_tags(doc)
    add_scenarios(doc)
    add_limits(doc)
    add_repro(doc)
    add_footer(doc)

    target = save_path or OUT
    doc.save(ALT_OUT)
    os.replace(ALT_OUT, target)
    print("saved:", target)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
