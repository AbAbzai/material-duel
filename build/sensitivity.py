# -*- coding: utf-8 -*-
"""敏感性检验：权重 ±20%、档位 ±1，各跑 200 次，看三个场景的排序稳不稳。

回答一个问题：粗档位（1–5）到底会不会让结论翻车，要不要把关键维度数值化。
"""
import os
import random

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

import scenario
from catalog import VERSION, OUT_SENS
from scenario import SCENARIOS, rank, SCORE
from build_attrs import (MATERIALS, SHORT_NAMES, set_font, cell_text,
                         fixed_table, setup_styles, shade_cell,
                         NAVY, GRAY, MIDGRAY, GREEN, RED)

OUT = OUT_SENS
ALT_OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "文档", ".sens_tmp.docx")

SEED = 20261119
TRIALS = 200
W_JITTER = 0.2
G_JITTER = 0.15
STABLE, EDGE = 0.80, 0.50

GRADE_OF = {v: k for k, v in SCORE.items()}


def jitter_weights(weights, rng):
    w = {k: max(0.01, v * (1 + rng.uniform(-W_JITTER, W_JITTER))) for k, v in weights.items()}
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}


def jitter_materials(rng):
    out = []
    for mat in MATERIALS:
        m = dict(mat)
        m["dims"] = dict(mat["dims"])
        for dim in m["dims"]:
            if rng.random() < G_JITTER:
                s = max(1, min(5, SCORE[m["dims"][dim]] + rng.choice((-1, 1))))
                m["dims"][dim] = GRADE_OF[s]
        out.append(m)
    return out


def baseline(sc):
    alive, _ = rank(sc)
    return [r["name"] for r in alive[:3]]


def run(sc, seed=SEED, trials=TRIALS):
    rng = random.Random(seed)
    base = baseline(sc)
    n = min(3, len(base))
    base_rank = {name: i + 1 for i, name in enumerate(base)}
    top1 = top3 = 0
    shifts = []
    alive_counts = []
    intruders = {}
    pos_hits = [0] * n
    pos_names = [dict() for _ in range(n)]
    for _ in range(trials):
        mats = jitter_materials(rng)
        weights = jitter_weights(sc["weights"], rng)
        alive, _ = rank(sc, materials=mats, weights=weights)
        alive_counts.append(len(alive))
        names = [r["name"] for r in alive]
        if names[:1] == base[:1]:
            top1 += 1
        if set(names[:n]) == set(base[:n]):
            top3 += 1
        for name, old in base_rank.items():
            if name in names:
                shifts.append(abs(names.index(name) + 1 - old))
        for k in range(n):
            if len(names) > k:
                if names[k] == base[k]:
                    pos_hits[k] += 1
                pos_names[k][names[k]] = pos_names[k].get(names[k], 0) + 1
        for name in names[:3]:
            if name not in base:
                intruders[name] = intruders.get(name, 0) + 1
    return dict(
        base=base,
        top1=top1 / trials,
        top3=top3 / trials,
        shift=sum(shifts) / len(shifts) if shifts else 0.0,
        alive_min=min(alive_counts),
        alive_max=max(alive_counts),
        intruders=sorted(intruders.items(), key=lambda kv: -kv[1])[:3],
        pos=[h / trials for h in pos_hits] + [None] * (3 - n),
        pos3_top=sorted(pos_names[n - 1].items(), key=lambda kv: -kv[1])[:2],
    )


def verdict(rate):
    if rate >= STABLE:
        return "稳"
    if rate >= EDGE:
        return "边缘"
    return "不稳"


def conclusion(results):
    verdicts = [verdict(r["top3"]) for r in results]
    first = min(r["pos"][0] for r in results if r["pos"][0] is not None)
    second = min(r["pos"][1] for r in results if r["pos"][1] is not None)
    third_lo = min(r["pos"][2] for r in results if r["pos"][2] is not None)
    third_hi = max(r["pos"][2] for r in results if r["pos"][2] is not None)
    head = (f"波动集中在第三名：第 1 名稳定率 {first:.0%}、第 2 名 {second:.0%}，"
            f"第三名只有 {third_lo:.0%}–{third_hi:.0%}。")
    if any(v == "不稳" for v in verdicts):
        bad = "、".join(sc["name"] for sc, r, v in zip(SCENARIOS, results, verdicts) if v == "不稳")
        return (f"{bad} 不稳：不只第三名，前两名也在换人，说明档位分辨率不够。"
                "建议只对权重最大的四维（密度 ρ、导热 λ、长期温度 T、比强度 σ/ρ）做数值化。")
    low = min(r["alive_min"] for r in results)
    if low < 3:
        return (head + f"热端候选池只有 {low} 个，第二名的晃动来自否决阈值被档位抖动翻开，"
                "不是分数分辨率不够；补材料池或把阈值写死，都比数值化更有效。"
                "第三名空位说明这场本来就不该凑前三。")
    if first >= 0.9 and second >= 0.9:
        return (head + "前两名是硬的，选材结论不受影响；第三名在并列带，换人不改变决策，因此不必数值化。")
    return (head + "前两名也在晃，这才值得对权重最大的 1–2 个维度做数值化。")


def add_method(doc):
    doc.add_heading("方法与口径", level=1)
    lines = [
        ("扰动对象", f"每个场景的维度权重、{len(MATERIALS)} 种材料的八维档位（硬度不扰动）；否决阈值与人工修正不动。"),
        ("权重扰动", f"每维乘 (1 + U(−{W_JITTER:.1f}, +{W_JITTER:.1f}))，下限 0.01，再归一化到和为 1。"),
        ("档位扰动", f"每个材料每个维度以 {G_JITTER:.0%} 概率 ±1 档，截断在 1–5。"),
        ("次数与种子", f"每场景 {TRIALS} 次，随机种子 {SEED}（固定，可复现）。"),
        ("指标", "top1 稳定率、逐名次稳定率、top3 集合命中率、基准前三的平均排名位移、有效候选数范围。"),
        ("判定", f"top3 命中率 ≥ {STABLE:.0%} 稳；{EDGE:.0%}–{STABLE:.0%} 边缘；< {EDGE:.0%} 不稳。"),
    ]
    for k, v in lines:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(k + "：")
        set_font(r, "宋体", 10.5, True, NAVY)
        r = p.add_run(v)
        set_font(r, "宋体", 10.5)


def add_results(doc, results):
    doc.add_heading("结果", level=1)
    t = fixed_table(doc, 7, [2.4, 5.0, 1.9, 1.9, 1.5, 2.3, 1.9])
    headers = ("场景", "基准前三", "top1 稳定率", "top3 命中率", "前三位移", "候选数范围", "判定")
    for cell, text in zip(t.rows[0].cells, headers):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 8, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    for sc, r in zip(SCENARIOS, results):
        v = verdict(r["top3"])
        color = GREEN if v == "稳" else (RED if v == "不稳" else MIDGRAY)
        row = t.add_row().cells
        cell_text(row[0], sc["name"], 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], "、".join(r["base"]), 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[2], f"{r['top1']:.0%}", 8)
        cell_text(row[3], f"{r['top3']:.0%}", 8, True)
        cell_text(row[4], f"{r['shift']:.1f} 位", 8)
        cell_text(row[5], f"{r['alive_min']}–{r['alive_max']}", 8)
        cell_text(row[6], v, 8, True, color=color)

    doc.add_heading("逐名次稳定率", level=2)
    t3 = fixed_table(doc, 5, [3.4, 2.6, 2.6, 2.6, 5.8])
    for cell, text in zip(t3.rows[0].cells, ("场景", "第 1 名", "第 2 名", "第 3 名", "第 3 名最常出现")):
        shade_cell(cell, "D9E2F3")
        cell_text(cell, text, 9, True, color=NAVY)
    for sc, r in zip(SCENARIOS, results):
        row = t3.add_row().cells
        cell_text(row[0], sc["name"], 9, align=WD_ALIGN_PARAGRAPH.LEFT)
        for k in range(3):
            v = r["pos"][k]
            cell_text(row[1 + k], "—" if v is None else f"{v:.0%}", 9, True)
        cell_text(row[4], "、".join(f"{nm} {cnt} 次" for nm, cnt in r["pos3_top"]) or "—", 9,
                  align=WD_ALIGN_PARAGRAPH.LEFT)

    doc.add_heading("谁在挤前三", level=2)
    t2 = fixed_table(doc, 3, [3.2, 6.6, 7.2])
    for cell, text in zip(t2.rows[0].cells, ("场景", "挤进前三最多的材料（次数）", "说明")):
        shade_cell(cell, "D9E2F3")
        cell_text(cell, text, 9, True, color=NAVY)
    for sc, r in zip(SCENARIOS, results):
        row = t2.add_row().cells
        cell_text(row[0], sc["name"], 9, align=WD_ALIGN_PARAGRAPH.LEFT)
        if r["intruders"]:
            cell_text(row[1], "、".join(f"{n} {c} 次" for n, c in r["intruders"]), 9,
                      align=WD_ALIGN_PARAGRAPH.LEFT)
            top_name, top_hits = r["intruders"][0]
            cell_text(row[2], f"最大挤榜者 {top_name}：{top_hits / TRIALS:.0%} 的扰动里进前三。", 9,
                      align=WD_ALIGN_PARAGRAPH.LEFT)
        else:
            cell_text(row[1], "无", 9, align=WD_ALIGN_PARAGRAPH.LEFT)
            cell_text(row[2], "前三集合完全稳定。", 9, align=WD_ALIGN_PARAGRAPH.LEFT)


def add_conclusion(doc, results):
    doc.add_heading("结论", level=1)
    p = doc.add_paragraph()
    r = p.add_run(conclusion(results))
    set_font(r, "宋体", 11)

    r = p.add_run(f"　复现：python sensitivity.py（种子 {SEED}，每场景 {TRIALS} 次）。")
    set_font(r, "宋体", 8.5, color=GRAY)


def add_footer(doc):
    p = doc.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"材料斗蛐蛐 · 敏感性检验 v{VERSION} ｜ 3 个场景 × 200 次扰动 ｜ 第 ")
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
    results = [run(sc) for sc in SCENARIOS]
    for sc, r in zip(SCENARIOS, results):
        print(f"[{sc['name']}] top1 {r['top1']:.0%} / top3 {r['top3']:.0%} / "
              f"位移 {r['shift']:.1f} / 候选 {r['alive_min']}–{r['alive_max']} → {verdict(r['top3'])}")
        print("   基准前三:", "、".join(r["base"]))
        print("   挤榜:", "、".join(f"{n}×{c}" for n, c in r["intruders"]) or "无")

    doc = Document()
    setup_styles(doc)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    sec.left_margin, sec.right_margin = Cm(2.0), Cm(2.0)

    props = doc.core_properties
    props.title = "材料斗蛐蛐 · 敏感性检验"
    props.subject = "权重 ±20% / 档位 ±1 / 每场景 200 次"
    props.author = "材料笔记"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("材料斗蛐蛐 · 敏感性检验")
    set_font(r, "微软雅黑", 22, True, NAVY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run("粗档位会不会翻车？权重 ±20% · 档位 ±1 · 每场景 200 次 · 种子 20261119")
    set_font(r, "宋体", 10.5, color=MIDGRAY)

    add_method(doc)
    add_results(doc, results)
    add_conclusion(doc, results)
    add_footer(doc)

    target = save_path or ALT_OUT
    doc.save(target)
    print("\nsaved:", target)
    if save_path is None:
        try:
            os.replace(ALT_OUT, OUT)
            print("replaced:", OUT)
        except PermissionError:
            print("locked, kept:", ALT_OUT)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
