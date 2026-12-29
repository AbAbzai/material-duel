# -*- coding: utf-8 -*-
"""材料斗蛐蛐 · 场景判定 v0.2：材料池 × 3 个场景的加权判定。

判定层：分档换算 + 权重 + 一票否决 + 场景修正，输出《斗蛐蛐 场景试跑.docx》。
数据直接复用 build_attrs.MATERIALS，不改属性卡。
"""
import os

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from materials_extra import PRICE, MAKE, FAIL, HARD
from catalog import VERSION, OUT_SCENE, canon, expand_forbid, SUB_TAGS, PRICE, MAKE, HARD, FAIL
from build_attrs import (MATERIALS, SHORT_NAMES, CATS, set_font, cell_text,
                         fixed_table, setup_styles, shade_cell,
                         NAVY, GRAY, MIDGRAY, GREEN, RED)

OUT = OUT_SCENE
ALT_OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "文档", ".scene_tmp.docx")

SCORE = {"很高": 5, "高": 4, "中": 3, "低": 2, "很低": 1}
GRADE_OF = {v: k for k, v in SCORE.items()}

DIM_SHORT = {"比强度/比刚度": "比强度", "疲劳寿命": "疲劳", "高温性能": "高温", "成本": "成本",
             "成本与可制造": "成本", "尺寸稳定性": "尺寸", "密度优势": "密度",
             "导热": "导热", "韧性": "韧性",
             "材料单价": "单价", "制造性": "可制造", "硬度": "硬度"}

SCENARIOS = [
    dict(
        key="hinge",
        name="折叠屏铰链结构件",
        brief="折叠屏每天开合几十次，铰链是几毫米厚的受力件：比强度撑住体积、疲劳决定寿命、韧性兜底。",
        weights={"比强度/比刚度": 0.30, "疲劳寿命": 0.30, "韧性": 0.20,
                 "尺寸稳定性": 0.10, "制造性": 0.05, "材料单价": 0.05},
        notes={"比强度/比刚度": "件小、壁薄，要在有限体积里扛住弯矩",
               "疲劳寿命": "开合 20 万次以上，疲劳是第一判据",
               "韧性": "跌落和误操作下不能脆断",
               "尺寸稳定性": "铰链配合间隙在几十微米级",
               "制造性": "MIM/CNC 的工时和良率，小件也吃工艺",
               "材料单价": "单件用料很少，单价只作次要项"},
        primary="疲劳寿命",
        veto=[],
        forbid={"脆断无预警", "热震开裂"},
        bias={"钛合金 TC4": (1, "铰链 MIM 常用料，工程偏好"),
              "CFRP T300/环氧": (-1, "层间剪切与低速冲击，小件铰链不合适")},
        expect="钛合金、不锈钢、碳钢",
        issues=[
            "脆断类材料被「脆断无预警」整类挡掉，不再靠单一看韧性档位；代价是 CMC 这类「脆断有预警」的料要单独标。",
            "CFRP 比强度最高却因层间分层和 −1 修正掉出前三；层间剪切仍没有独立维度。",
            "成本拆成两栏后，钛合金只被「单价」压，不再被工艺一起压；小件场景里这个差别才显出来。",
        ],
    ),
    dict(
        key="hot",
        name="聚变堆 / 航发热端",
        brief="第一壁和热端部件要长期在 1000 °C 以上工作，还要扛高热流和热震。",
        weights={"高温性能": 0.40, "导热": 0.20, "韧性": 0.20,
                 "尺寸稳定性": 0.10, "材料单价": 0.05, "制造性": 0.05},
        notes={"高温性能": "服役温度上限是硬门槛，熔点高不代表能用",
               "导热": "热流要导走，否则局部过热就烧穿",
               "韧性": "热震下不能脆断",
               "尺寸稳定性": "热循环下配合面不能漂",
               "材料单价": "料本身占比不高，但要算",
               "制造性": "大件、复杂形状，工艺决定可不可得"},
        primary="高温性能",
        veto=[("高温性能", 4, "长期上限不到 800 °C，进不了 >1000 °C 的热端")],
        forbid={"热震开裂", "高温氧化", "蠕变"},
        bias={"SiC/SiC 陶瓷基": (1, "热端主选，工程上已经在上机"),
              "石墨": (-1, "需要惰性气氛，氧化环境寿命不可控")},
        expect="CMC、石墨",
        issues=[
            "热震否决让 SiC 陶瓷、Al₂O₃ 出局：它们的弱点从「韧性低」变成了「热震会裂」，这才是真实失效路径。",
            "石墨的氧化标了「有对策」（惰性气氛），因此没被氧化否决，但 −1 修正仍在；场景卡必须写明气氛。",
            "热端本来就是窄赛道，候选数明显少于其他场景；想继续补强，优先补难熔金属和更高温的数据，而不是只靠修正。",
            "CMC 的氧化对策是涂层，寿命依赖涂层完整性——这条应该在场景卡里写死，而不是靠打分。",
        ],
    ),
    dict(
        key="shell",
        name="消费电子外壳（大批量、百元级）",
        brief="百万件量级、成本敏感，还要轻、耐摔、尺寸稳，外观工艺也得跟得上。",
        weights={"材料单价": 0.20, "制造性": 0.15, "密度优势": 0.20,
                 "韧性": 0.20, "尺寸稳定性": 0.15, "导热": 0.10},
        notes={"材料单价": "百万件的料钱是硬约束，单独一栏",
               "制造性": "注塑/CNC/阳极氧化的节拍与良率",
               "密度优势": "整机重量直接影响手感",
               "韧性": "1.5 m 跌落到水泥地不裂",
               "尺寸稳定性": "装配公差和外观缝隙",
               "导热": "SoC 散热路径之一"},
        primary="材料单价",
        veto=[],
        forbid={"腐蚀", "紫外老化", "应力开裂", "外观受限"},
        bias={"铝合金 6061/7075": (1, "CNC / 阳极氧化工艺成熟"),
              "聚碳酸酯 PC": (1, "注塑外壳主流料")},
        expect="聚碳酸酯、铝合金、不锈钢",
        issues=[
            "碳钢被「腐蚀」否决、PE 被「紫外老化」否决：上一版是成本档压人，这版是失效路径说话。",
            "PC 的应力开裂标了「有对策」（退火/选胶），否则它会被自己的主流答案否决——这提示标签要区分「会不会发生」和「能不能防」。",
            "外观/手感没有维度，只能用「外观受限」标签兜底（石墨、橡胶）；下一步要么加「外观工艺」维，要么承认它不进模型。",
        ],
    ),
]

for _sc in SCENARIOS:
    assert abs(sum(_sc["weights"].values()) - 1.0) < 1e-9, _sc["key"]


import score as _score

_ROWS = []
for _i, _m in enumerate(MATERIALS):
    _sn = SHORT_NAMES[_i]
    _ROWS.append({
        "short": _sn, "name": _m["name"], "cat": _m["cat"], "dims": _m["dims"],
        "price": PRICE[_sn], "make": MAKE[_sn], "hardness": HARD[_sn],
        "fails": FAIL[_sn],
    })


def _card(sc, weights=None):
    return {
        "weights": weights or sc["weights"],
        "primary": sc["primary"],
        "dir": dict(sc.get("dir") or {}),
        "veto": list(sc.get("veto") or []),
        "forbid": list(sc.get("forbid") or []),
        "bias": dict(sc.get("bias") or {}),
    }


def evaluate(short, mat, sc, weights=None):
    row = _ROWS[SHORT_NAMES.index(short)] if short in SHORT_NAMES else None
    if row is None:
        raise KeyError(short)
    r = _score.evaluate(row, _card(sc, weights), sub_tags=SUB_TAGS)
    return {"base": r["base"], "bias": r["bias"], "score": r["score"], "veto": r["veto"]}


def _grade(v):
    return GRADE_OF.get(int(round(v)), f"{v:.1f}")


def dim_score(short, mat, dim, split=None):
    row = _ROWS[SHORT_NAMES.index(short)]
    return _score.raw_score(row, dim, split)


def merged_weights(sc, weights=None):
    """把场景的两栏成本合并成「成本」一栏，返回 (weights, split)。"""
    card = _score.normalize_card({"weights": weights or sc["weights"],
                                  "cost_split": sc.get("cost_split")})
    return card["weights"], card["cost_split"]


def rank(sc, materials=None, weights=None):
    mats = _ROWS
    if materials is not None:
        order = {SHORT_NAMES[i]: i for i in range(len(SHORT_NAMES))}
        mats = [m for m in _ROWS if m in materials] or _ROWS
    alive, dead = _score.rank(mats, _card(sc, weights), sub_tags=SUB_TAGS)
    idx = {r["short"]: i + 1 for i, r in enumerate(_ROWS)}
    out = []
    for r in alive + dead:
        mat = r["mat"]
        out.append(dict(r, name=mat["short"], cat=CATS[mat["cat"]][0],
                        dims=mat["dims"], idx=idx[mat["short"]]))
    alive_out = [r for r in out if not r["veto"]]
    dead_out = [r for r in out if r["veto"]]
    return alive_out, dead_out


def key_dims(sc):
    w, _ = merged_weights(sc)
    ordered = sorted(w.items(), key=lambda kv: -kv[1])
    return ordered[0][0], ordered[1][0]


def add_rules(doc):
    doc.add_heading("判定规则", level=1)
    lines = [
        ("分档换算", "很高 = 5、高 = 4、中 = 3、低 = 2、很低 = 1；成本维越高＝越便宜好造，直接加分。"),
        ("总分", "各维分数 × 权重求和，再加场景修正（−1 / 0 / +1）；权重按场景单独定，和为 1。"),
        ("一票否决", "命中否决条件的材料直接出局，不参与排名，表末保留并写明原因。"),
        ("排序", "总分降序；并列时比该场景的主维度分数，再并列按材料序号。"),
        ("成本一栏", "成本只占一个权重槽位，栏内按场景的 split 分给「材料单价」与「制造性」；属性卡仍展示单价与制造性两个数。"),
        ("失效否决", "每种材料带失效模式标签；场景声明禁止的失效模式，命中且无成熟对策即出局。"),
        ("怎么读", "看名次和状态两列；「修正」是人工给的工程偏好，可以回退。"),
    ]
    for k, v in lines:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(k + "：")
        set_font(r, "宋体", 10.5, True, NAVY)
        r = p.add_run(v)
        set_font(r, "宋体", 10.5)


def add_conclusions(doc, results):
    doc.add_heading("一眼结论", level=1)
    for sc, (alive, _) in zip(SCENARIOS, results):
        top = alive[0]
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(f"{sc['name']}：")
        set_font(r, "宋体", 10.5, True, NAVY)
        r = p.add_run(f"{top['name']} 第一（{top['score']:.2f}），"
                      f"前三是 " + "、".join(x["name"] for x in alive[:3]) + "。")
        set_font(r, "宋体", 10.5)


def veto_text(veto):
    if veto.startswith("失效："):
        return "出局：" + veto[len("失效："):].split("，")[0]
    return "出局：" + veto.split("，")[0].replace("=", " ")


def add_data_note(doc):
    doc.add_heading("判定数据说明", level=1)
    for text in (
        "属性卡上的九维五档是「展示」，本文件用的是「判定口径」，两者分开：展示保持可读，判定可以更细。",
        "成本只占一个权重：栏内按 split 分给材料单价（元/kg 档）与制造性（可铸/可焊/可机加/良率），各 1–5 分；避免两栏各占一个槽位重复加权。",
        "失效标签：每种材料 1–4 个失效模式，场景声明禁止项；标「有对策」的模式不否决（如石墨的惰性气氛、CMC 的涂层）。",
    ):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text)
        set_font(r, "宋体", 10)


def add_scenario(doc, zh, sc, alive, dead):
    h = doc.add_heading(f"场景{zh}：{sc['name']}", level=1)
    h.paragraph_format.page_break_before = True
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run(sc["brief"])
    set_font(r, "宋体", 10.5, color=MIDGRAY)

    doc.add_heading("权重", level=2)
    t = fixed_table(doc, 3, [4.4, 1.8, 10.8])
    for cell, text in zip(t.rows[0].cells, ("维度", "权重", "为什么是它")):
        shade_cell(cell, "D9E2F3")
        cell_text(cell, text, 9, True, color=NAVY)
    wmerged, split = merged_weights(sc)
    for dim, w in sorted(wmerged.items(), key=lambda kv: -kv[1]):
        row = t.add_row().cells
        if dim == "成本":
            label = "成本（单价 %.1f · 制造 %.1f）" % (split["材料单价"],
                                                       split["制造性"])
            note = sc["notes"].get("成本") or "；".join(
                x for x in (sc["notes"].get("材料单价"), sc["notes"].get("制造性")) if x) or "—"
        else:
            label, note = dim, sc["notes"].get(dim, "—")
        cell_text(row[0], label, 9, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], f"{w:.2f}", 9)
        cell_text(row[2], note, 9, align=WD_ALIGN_PARAGRAPH.LEFT)

    doc.add_heading("结果", level=2)
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run(f"有效候选 {len(alive)} / {len(MATERIALS)}，出局 {len(dead)}。")
    set_font(r, "宋体", 9, color=GRAY)

    d1, d2 = key_dims(sc)
    t = fixed_table(doc, 6, [1.3, 3.9, 1.5, 5.0, 1.3, 4.0])
    for cell, text in zip(t.rows[0].cells, ("名次", "材料", "总分", "关键维度", "修正", "状态")):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 8, True, color=RGBColor(0xFF, 0xFF, 0xFF))

    def put(r, rank_txt, status, status_color=None):
        cells = t.add_row().cells
        cell_text(cells[0], rank_txt, 8)
        cell_text(cells[1], r["name"], 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(cells[2], f"{r['score']:.2f}", 8, True)
        _sp = merged_weights(sc)[1]

        def _g(dim):
            v = dim_score(r["name"], r, dim, _sp)
            return GRADE_OF.get(int(round(v)), f"{v:.1f}")

        cell_text(cells[3], f"{DIM_SHORT[d1]} {_g(d1)} ｜ {DIM_SHORT[d2]} {_g(d2)}", 8,
                  align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(cells[4], ("+%.2f" % r["bias"]) if r["bias"] > 0 else ("−%.2f" % abs(r["bias"])) if r["bias"] < 0 else "—", 8)
        cell_text(cells[5], status, 8, color=status_color)

    for r in alive:
        put(r, str(r["rank"]), "进榜")
    for r in dead:
        put(r, "—", veto_text(r["veto"]), status_color=RED)

    for row in t.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)

    doc.add_heading("前三点评", level=2)
    _sp = merged_weights(sc)[1]
    top = "；".join(
        f"{r['rank']}）{r['name']} {r['score']:.2f}（{d1} {_grade(dim_score(r['name'], r, d1, _sp))}、"
        f"{d2} {_grade(dim_score(r['name'], r, d2, _sp))}）"
        for r in alive[:3]
    )
    p = doc.add_paragraph()
    r = p.add_run("排名前三：" + top + "。")
    set_font(r, "宋体", 10)

    doc.add_heading("这一轮暴露的问题", level=2)
    for text in sc["issues"]:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text)
        set_font(r, "宋体", 10)


def add_summary(doc, results, issues):
    h = doc.add_heading("汇总：三场试跑", level=1)
    h.paragraph_format.page_break_before = True

    t = fixed_table(doc, 4, [3.4, 5.6, 5.2, 2.8])
    for cell, text in zip(t.rows[0].cells, ("场景", "预期头条", "实际头条", "对得上吗")):
        shade_cell(cell, "1F3864")
        cell_text(cell, text, 8, True, color=RGBColor(0xFF, 0xFF, 0xFF))
    for sc, (alive, _) in zip(SCENARIOS, results):
        head = alive[0]["name"]
        hit = any(k in head for k in sc["expect"].split("、"))
        row = t.add_row().cells
        cell_text(row[0], sc["name"], 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[1], sc["expect"], 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[2], head, 8, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(row[3], "一致" if hit else "不一致", 8, color=GREEN if hit else RED)

    doc.add_heading("数据问题清单（下一轮改分用）", level=2)
    for i, text in enumerate(issues, 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(f"{i}. {text}")
        set_font(r, "宋体", 10)

    doc.add_heading("下一步", level=2)
    p = doc.add_paragraph()
    r = p.add_run(
        "先补热端材料池、再把失效标签拆成「对策成本 + 残余失效率」两栏；这两件做完重跑，"
        "看前三是否不再靠修正撑住。稳定后写规则书：场景卡 + 判定步骤 + 相克条款；网页/卡牌原型等规则固定再做。")
    set_font(r, "宋体", 10.5)


def add_footer(doc):
    p = doc.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"材料斗蛐蛐 · 场景试跑 v{VERSION} ｜ 3 个场景 / {len(MATERIALS)} 种材料 ｜ 第 ")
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
    results = [rank(sc) for sc in SCENARIOS]

    for sc, (alive, dead) in zip(SCENARIOS, results):
        print(f"\n[{sc['name']}] 有效 {len(alive)} / 出局 {len(dead)}")
        for r in alive[:8]:
            print(f"  {r['rank']:>2}. {r['name']:<20} {r['score']:.2f}  修正 {r['bias']:+d}")
        print("  出局：", "、".join(d["name"] for d in dead))

    doc = Document()
    setup_styles(doc)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    sec.left_margin, sec.right_margin = Cm(2.0), Cm(2.0)

    props = doc.core_properties
    props.title = "材料斗蛐蛐 · 场景试跑"
    props.subject = f"3 个场景 / {len(MATERIALS)} 种材料 / 加权判定"
    props.author = "材料笔记"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("材料斗蛐蛐 · 场景试跑")
    set_font(r, "微软雅黑", 22, True, NAVY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run(f"3 个场景 × {len(MATERIALS)} 种材料 · 成本拆分 + 失效标签 + 一票否决 · v{VERSION}")
    set_font(r, "宋体", 10.5, color=MIDGRAY)

    add_rules(doc)
    add_data_note(doc)
    add_conclusions(doc, results)
    for zh, sc, (alive, dead) in zip("一二三", SCENARIOS, results):
        add_scenario(doc, zh, sc, alive, dead)
    add_summary(doc, results, OFFICIAL_ISSUES)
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


OFFICIAL_ISSUES = [
    "五档仍是相对位置：中与高之间的稠密区分不开，第三名常靠 ±1 修正或标签而不是实打实的性能拉开。",
    "外观/手感只能用「外观受限」标签兜底（石墨、橡胶）；手机外壳真正的约束是外观工艺，不在九维里。",
    "热端候选池明显窄于其他场景：想补强得补难熔金属和更高温数据，而不是靠 ±1 修正凑前三。",
    "失效标签是二元「有/无对策」：实际应是「对策成本 + 残余失效率」，下一步拆成两栏。",
    "强项/短板仍未进分，只做人工 ±1；要么转成负分项，要么在场景卡里写死为条款。",
]

if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)

for _sc in SCENARIOS:
    _sc["bias"] = {canon(k): v for k, v in _sc.get("bias", {}).items()}
