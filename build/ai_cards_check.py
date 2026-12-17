# -*- coding: utf-8 -*-
"""用 AI 现写 20 张规则卡，统计 1/3/5 命中与前五合理个数（剔除 4 个缺维工况）。

用法：
    python build/ai_cards_check.py        # 需要 config.json 里有 api_key，逐条调模型
产物：文档/ai_cards20.md（报告）、文档/ai_cards20.json（原始结果，含完整卡）

缺维工况（magnetic_core 磁性能 / insulator 电性能 / optic_lens 透明性 / propeller 耐蚀等级）
不参与统计：材料池没有对应维度，排名不可当真。
"""
import sys, os, json, time
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "web"))
sys.path.insert(0, os.path.join(ROOT, "build"))
import server  # noqa: E402
import preview as PV  # noqa: E402

MD = os.path.join(ROOT, "文档", "ai_cards20.md")
RAW = os.path.join(ROOT, "文档", "ai_cards20.json")

CASES = [
    ("hinge", "消费电子与玩具", "折叠屏手机铰链，要薄、抗弯疲劳、跌落不断裂",
     ["钛合金 TC4", "不锈钢 304", "不锈钢 316L", "CFRP T300/环氧"]),
    ("shell", "消费电子与玩具", "大批量百元级电子设备外壳，跌落不裂、外观要好注塑",
     ["聚碳酸酯 PC", "铝合金 6061", "ABS"]),
    ("toy_shell", "消费电子与玩具", "儿童玩具外壳，便宜、抗摔、能做鲜艳颜色",
     ["ABS", "聚丙烯 PP", "聚乙烯 HDPE", "聚碳酸酯 PC"]),
    ("thermos", "家电厨具", "保温杯内胆，长期装热水和茶，不能有异味和锈",
     ["不锈钢 304", "不锈钢 316L", "硼硅玻璃 3.3", "钠钙玻璃"]),
    ("food_hose", "家电厨具", "食品级输送软管，要柔软可弯、无毒、耐反复清洗",
     ["硅橡胶 VMQ", "聚四氟乙烯 PTFE", "丁腈橡胶 NBR"]),
    ("cookware", "家电厨具", "炒锅内胆，明火加热、要耐高温、食品安全、导热均匀",
     ["不锈钢 304", "不锈钢 316L", "铝合金 6061"]),
    ("brake", "机械传动与结构", "赛车制动踏板，安全件，韧性和疲劳寿命是第一约束",
     ["中碳钢 45", "钛合金 TC4", "铝合金 7075", "不锈钢 304"]),
    ("gear_mid", "机械传动与结构", "小模数齿轮，大批量生产，要耐磨、低摩擦、尺寸稳定",
     ["聚甲醛 POM", "尼龙 PA6", "中碳钢 45", "聚酰亚胺 PI"]),
    ("spring_rt", "机械传动与结构", "常温工作的弹簧，要弹性好、抗疲劳、耐一般大气腐蚀",
     ["不锈钢 304", "不锈钢 316L", "钛合金 TC4", "镍基 Inconel 718", "CFRP T300/环氧"]),
    ("tool_die", "工业模具与耐磨", "量产冲压模具，要高硬度、耐磨、抗崩刃",
     ["冷作模具钢 Cr12MoV", "金刚石 CVD", "氧化铝陶瓷 99%", "碳化硼陶瓷 B₄C"]),
    ("wear_liner", "工业模具与耐磨", "矿浆冲刷工况的耐磨衬板，要抗磨粒磨损、抗冲击",
     ["SiC 陶瓷（烧结）", "氧化铝陶瓷 99%", "碳化硼陶瓷 B₄C", "冷作模具钢 Cr12MoV"]),
    ("chem_pipe", "工业模具与耐磨", "常温弱酸输送管路，要耐化学腐蚀、可加工成管",
     ["不锈钢 316L", "聚四氟乙烯 PTFE", "PVC-U 硬质", "聚丙烯 PP"]),
    ("hot", "高温热工", "长期 1000°C 以上的热端构件，要导热、抗热震、不能氧化烧蚀",
     ["SiC/SiC 陶瓷基", "SiC 陶瓷（烧结）", "石墨"]),
    ("hot_spring", "高温热工", "650°C 高温环境下工作的弹簧，要有弹性、抗蠕变",
     ["镍基 Inconel 718", "NiTi 形状记忆", "钛合金 TC4"]),
    ("furnace_liner", "高温热工", "工业炉膛内衬，长期 1200°C，要抗热震、耐炉渣侵蚀",
     ["氧化铝陶瓷 99%", "SiC 陶瓷（烧结）", "氮化硅陶瓷 Si₃N₄", "石墨"]),
    ("subsea_hull", "交通能源与海洋", "深海耐压壳体，要轻、耐外压、抗海水腐蚀",
     ["钛合金 TC4", "CFRP T300/环氧", "双相钢 2205", "工业纯钛 TA2"]),
    ("ln2_support", "交通能源与海洋", "液氮温区（-196°C）的支撑结构件，不能低温脆断",
     ["不锈钢 304", "不锈钢 316L", "铝合金 6061", "钛合金 TC4", "CFRP T300/环氧"]),
    ("gas_cylinder", "交通能源与海洋", "35MPa 高压气瓶，要轻、抗内压疲劳、耐外壁腐蚀",
     ["CFRP T300/环氧", "铝合金 6061", "钛合金 TC4", "双相钢 2205"]),
    ("battery_case", "交通能源与海洋", "动力电池壳体，要轻、刚度够、抗冲击、绝缘",
     ["铝合金 6061", "不锈钢 304", "聚碳酸酯 PC", "ABS"]),
    ("bike_frame", "交通能源与海洋", "公路自行车车架，要轻、高比刚度、抗疲劳",
     ["CFRP T300/环氧", "铝合金 6061", "铝合金 7075", "钛合金 TC4"]),
]


def cost(w):
    return (w or {}).get("成本", 0.0) + (w or {}).get("材料单价", 0.0) + (w or {}).get("制造性", 0.0)


def collect(mats):
    cat = {m["short"]: m.get("cat") for m in mats}
    cfg = server.load_config()
    rows = []
    for cid, group, text, expected in CASES:
        t0 = time.time()
        row = {"id": cid, "group": group, "text": text, "expected": expected}
        try:
            out = server.generate(text, cfg, None)
            card = PV.soften(out["card"])
            alive, _dead = PV.rank(mats, card)
            top = [r["mat"]["short"] for r in alive][:5]
            exp_cats = {cat.get(s) for s in expected if cat.get(s)}
            row.update({
                "ok": True, "card": card, "top": top,
                "hit1": bool(top) and top[0] in expected,
                "hit3": any(s in expected for s in top[:3]),
                "hit5": any(s in expected for s in top[:5]),
                "ok5": len([s for s in top if s in expected or cat.get(s) in exp_cats]),
                "secs": round(time.time() - t0, 1),
            })
        except Exception as e:  # noqa: BLE001
            row.update({"ok": False, "err": "%s: %s" % (type(e).__name__, e),
                        "secs": round(time.time() - t0, 1)})
        rows.append(row)
        print("%-14s %s top=%s" % (
            cid,
            "ERR " + row.get("err", "") if not row["ok"] else
            "1:%d 3:%d 5:%d 合理%d" % (row["hit1"], row["hit3"], row["hit5"], row["ok5"]),
            ",".join(row.get("top") or [])), flush=True)
        time.sleep(1.0)
    return rows, cat


def report(rows, cat):
    ok = [r for r in rows if r.get("ok")]
    n = len(ok)
    h1 = sum(1 for r in ok if r["hit1"])
    h3 = sum(1 for r in ok if r["hit3"])
    h5 = sum(1 for r in ok if r["hit5"])
    avg = sum(r["ok5"] for r in ok) / float(n) if n else 0.0
    pct = lambda a, b: "%.0f%%" % (100.0 * a / b) if b else "-"
    lines = ["# AI 现写 20 张规则卡 · 1/3/5 命中统计", "",
             "做法：给模型 20 句真实工况（不带任何期望材料），让它自己写规则卡（权重/否决/禁项），"
             "然后由引擎纯函数排名，再与人工写的「现实中合理的材料清单」比对。", "",
             "- **命中**＝该位置的前 1/3/5 名里出现了清单中的材料；",
             "- **前五合理数**＝前五名里有几个是「清单内材料」或「与清单材料同大类」的合理替代（5 个都合理＝5）。", "",
             "**已剔除 4 个缺维工况**（材料池没有对应维度，排名不可当真）："
             "magnetic_core（磁性能）、insulator（电性能）、optic_lens（透明性）、propeller（耐蚀等级）。", "",
             "## 总览（%d 条有效）" % n, "", "| 指标 | 结果 |", "|---|---|",
             "| 第 1 名命中 | %d / %d（%s） |" % (h1, n, pct(h1, n)),
             "| 前 3 名命中 | %d / %d（%s） |" % (h3, n, pct(h3, n)),
             "| 前 5 名命中 | %d / %d（%s） |" % (h5, n, pct(h5, n)),
             "| 前五合理数（平均） | %.1f / 5 |" % avg, ""]
    groups = defaultdict(list)
    for r in ok:
        groups[r["group"]].append(r)
    lines += ["## 按场景分类", "",
              "| 分类 | 条数 | 第1名 | 前3 | 前5 | 前五合理数均值 |", "|---|---|---|---|---|---|"]
    for g, rs in groups.items():
        lines.append("| %s | %d | %d/%d | %d/%d | %d/%d | %.1f |" % (
            g, len(rs), sum(1 for r in rs if r["hit1"]), len(rs),
            sum(1 for r in rs if r["hit3"]), len(rs),
            sum(1 for r in rs if r["hit5"]), len(rs),
            sum(r["ok5"] for r in rs) / float(len(rs))))
    lines += ["", "## 逐条明细", "", "图例：✓＝清单内材料，○＝同大类的合理替代，×＝清单外。", "",
              "| # | 分类 | 工况 | 人工期望 | AI 卡前五 | 1/3/5 | 合理数 |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(ok, 1):
        exp_cats = {cat.get(s) for s in r["expected"] if cat.get(s)}
        marks = []
        for s in r["top"]:
            if s in r["expected"]:
                marks.append("**%s**✓" % s)
            elif cat.get(s) in exp_cats:
                marks.append("%s○" % s)
            else:
                marks.append("%s×" % s)
        lines.append("| %d | %s | %s | %s | %s | %d/%d/%d | %d |" % (
            i, r["group"], r["text"], "、".join(r["expected"]), "、".join(marks),
            int(r["hit1"]), int(r["hit3"]), int(r["hit5"]), r["ok5"]))
    errs = [r for r in rows if not r.get("ok")]
    if errs:
        lines += ["", "## 生成失败的工况（%d 条）" % len(errs), ""]
        lines += ["- %s：%s" % (r["id"], r["err"]) for r in errs]
    lines += ["", "注：模型有随机性，同一句工况重跑可能得到不同卡；这张表是一次采样的结果。"]
    open(MD, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return dict(cases=n, hit1=h1, hit3=h3, hit5=h5, ok5=avg)


def main():
    mats = PV.materials()
    rows, cat = collect(mats)
    json.dump(rows, open(RAW, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    st = report(rows, cat)
    print("总览: 1:%d/%d 3:%d/%d 5:%d/%d 合理均值 %.2f" % (
        st["hit1"], st["cases"], st["hit3"], st["cases"], st["hit5"], st["cases"], st["ok5"]))
    print("报告：", MD)


if __name__ == "__main__":
    main()
