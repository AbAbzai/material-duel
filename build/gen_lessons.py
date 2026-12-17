# -*- coding: utf-8 -*-
"""生成课堂题：选项与判定都来自引擎；--with-ai 时向本机 8123 请求模型判定。

输出：
  web/data/lessons.json          题面（场景 + 4 个选项 + 本地判定摘要）
  web/data/lesson_verdicts.json  每个选项的 合理/可行/不合理 + 理由（ai 或 local）
"""
import argparse
import io
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "web"))

import bench
import bench_cases
import preview as PV  # noqa: E402
import prompt as P  # noqa: E402

SKIP = {"magnetic_core", "insulator", "optic_lens", "propeller"}  # 缺维，会教错


def facts(m):
    bits = ["九维：" + "、".join("%s %s" % (k, v) for k, v in (m.get("dims") or {}).items())]
    bits.append("硬度 %s" % m.get("hardness"))
    if m.get("merits"):
        bits.append("优点：" + "、".join(m["merits"]))
    if m.get("fails"):
        bits.append("失效：" + "、".join(f[0] for f in m["fails"]))
    return "；".join(bits)


def local_verdict(short, row, rank, top_score):
    if row.get("veto"):
        return {"verdict": "不合理", "why": ("被本场否决：%s" % row["veto"])[:60]}
    if rank <= 3:
        return {"verdict": "合理", "why": ("本场第 %d，%.2f 分，权重最大的维度占优" % (rank, row["score"]))[:60]}
    gap = max(0.0, top_score - row["score"])
    return {"verdict": "可行", "why": ("能过门槛，但比第一名低 %.2f 分" % gap)[:60]}



TITLES = {"hinge": "折叠屏铰链", "hot": "聚变堆发热端", "shell": "消费电子外壳",
          "hot_spring": "高温弹簧与紧固件"}

MYTHS = {
    "低碳钢 Q235": "便宜不等于随便用：不涂装几年就锈穿，低温还会脆断。",
    "中碳钢 45": "不是淬火就一定硬：截面一大淬不透，芯部性能差很多。",
    "不锈钢 304": "304 不等于不锈：氯离子环境照样点蚀，海边别裸用。",
    "不锈钢 316L": "加了钼也不是万能：浓氯和缝隙里仍会腐蚀。",
    "双相钢 2205": "强度高不代表好焊：热影响区易析出脆性相，窗口窄。",
    "铝合金 6061": "轻不等于随便用：150 °C 以上软化，焊后热影响区掉强度。",
    "铝合金 7075": "强度接近钢，但不可焊、缺口敏感，别照钢结构经验用。",
    "钛合金 TC4": "比强度高不等于便宜好加工：导热差、粘刀，成本在加工。",
    "工业纯钛 TA2": "纯钛不是钛合金低配：不能热处理强化，强度只有一半。",
    "镁合金 AZ91D": "轻不等于省心：不涂装很快腐蚀，粉末和屑还会烧。",
    "黄铜 H62": "黄铜不是永远耐蚀：氨环境应力开裂，脱锌也常见。",
    "铍铜 QBe2": "弹性好不等于安全：铍粉尘有毒，加工必须防护。",
    "镍基 Inconel 718": "耐高温不等于好加工：加工硬化严重，刀具成本高。",
    "冷作模具钢 Cr12MoV": "硬度高不等于抗冲击：崩刃往往比磨损更早发生。",
    "钠钙玻璃": "透明便宜不等于能承力：边缘一磕就整块炸裂。",
    "硼硅玻璃 3.3": "耐热玻璃也会炸：急冷急热和机械冲击仍是主因。",
    "石英玻璃": "耐高温不等于耐用：长期高温会析晶变脆。",
    "氧化铝陶瓷 99%": "硬不等于韧：抗冲击差，装配夹持就能崩边。",
    "SiC 陶瓷（烧结）": "导热好不等于抗热震：局部热应力照样开裂。",
    "氮化硅陶瓷 Si₃N₄": "陶瓷里算韧，不等于能当金属用：缺陷敏感、良率低。",
    "氧化锆陶瓷 ZrO₂": "相变增韧会老化：低温长期服役，韧性会掉。",
    "石墨": "耐高温不等于不氧化：空气中 500 °C 就开始掉。",
    "金刚石 CVD": "最硬不等于最耐用：极脆，冲击下会崩。",
    "氮化铝陶瓷 AlN": "导热好但怕水：吸潮水解，封装要防潮。",
    "碳化硼陶瓷 B₄C": "很轻很硬，但极脆且难烧结，别指望做大件。",
    "水泥砂浆": "抗压不等于抗拉：开裂是常态，配筋才谈承力。",
    "聚乙烯 HDPE": "耐化学不等于耐温：80 °C 就软，且表面难粘接。",
    "聚丙烯 PP": "便宜耐蚀，但低温发脆、紫外老化快，户外要配方。",
    "PVC-U 硬质": "硬不等于耐热：加工易热分解，回收还有氯问题。",
    "ABS": "好加工不等于耐候：户外很快老化，要 ASA 共挤。",
    "亚克力 PMMA": "透明不等于抗冲击：脆、易刮花，应力下开裂。",
    "聚碳酸酯 PC": "抗冲击强不等于耐溶剂：酒精就能引发应力开裂。",
    "尼龙 PA6": "耐磨不等于尺寸稳：吸湿后尺寸和强度都变。",
    "聚甲醛 POM": "自润滑不等于耐腐蚀：强酸和氧化剂直接分解。",
    "聚酯 PET": "饮料瓶级不等于工程级：水解会降解，热变形温度低。",
    "聚酰亚胺 PI": "耐高温不等于好加工：不熔不溶，只能前驱体成型。",
    "聚四氟乙烯 PTFE": "最耐化学但最软：蠕变大，不能注塑，密封要补偿。",
    "环氧树脂 EP": "粘得牢不等于耐候：紫外黄变，固化放热大。",
    "酚醛树脂 PF": "耐热便宜，但极脆，游离酚还有健康风险。",
    "天然橡胶 NR": "弹性好不等于耐久：怕油怕臭氧，100 °C 就老化。",
    "硅橡胶 VMQ": "耐温不等于耐油：油和溶剂里会胀，撕裂强度也低。",
    "丁腈橡胶 NBR": "耐油不等于耐候：臭氧和紫外下很快龟裂。",
    "CFRP T300/环氧": "比强度高不等于各向同性：层间弱，低速冲击就分层。",
    "GFRP 玻纤/环氧": "便宜不等于刚：模量只有碳纤维三分之一，蠕变明显。",
    "芳纶/环氧": "抗弹不等于抗压：压缩强度低，还怕紫外和吸湿。",
    "GF-PA6": "加玻纤不等于不吸水：吸湿后尺寸仍变，模具磨损快。",
    "CF/PEEK": "耐高温不等于好加工：刀具磨损快，铺层设计门槛高。",
    "玻纤/乙烯基酯": "耐蚀不等于耐温：100 °C 以上强度掉得快，还会蠕变。",
    "碳/玻混杂": "混编不等于性能叠加：界面易分层，工艺更复杂。",
    "SiC/Al 金属基": "加颗粒不等于更强韧：界面反应难控，韧性反低于基体。",
    "钢/铝复合板": "复合不等于免维护：切边不封边，就从边缘电偶腐蚀。",
    "SiC/SiC 陶瓷基": "陶瓷基复合不是不脆：应变大些而已，涂层贵、寿命难估。",
    "C/C 复合材料": "耐高温不等于不氧化：400 °C 空气中就氧化，必须涂层。",
    "铝蜂窝夹层": "轻不等于抗点压：面板薄，一压就凹，进水会脱胶。",
    "泡沫铝": "吸能不等于承力：强度低，切口暴露就腐蚀。",
    "单晶硅": "半导体级不等于结构材料：脆，大薄片一碰就碎。",
    "PZT 压电陶瓷": "压电强不等于耐温：过居里点就退极化，大应变会裂。",
    "NdFeB 钕铁硼": "磁最强不等于稳定：高温不可逆退磁，必须镀层防锈。",
    "NiTi 形状记忆": "记忆合金不是永不疲劳：循环后相变温度会漂。",
    "砷化镓 GaAs": "速度快不等于好制造：脆、含砷有毒、晶圆良率低。",
    "锰锌铁氧体 MnZn": "高频损耗低不等于耐温：会热失磁，也怕机械冲击。",
    "碲化铋 Bi₂Te₃": "室温高效不等于高转换效率：只有约 5%，还含碲毒。",
}


def first_seg(s, n=16):
    s = (s or "").strip()
    for ch in "、，；;。":
        if ch in s:
            s = s.split(ch)[0]
    return s.strip()[:n]


def title_of(case):
    if case["id"] in TITLES:
        return TITLES[case["id"]]
    name = (case.get("text") or "").strip()
    if name:
        return first_seg(name)
    return case["id"]


def _dedupe(items):
    seen, out = set(), []
    for x in items:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def profile_of(short, card, mats_by_short):
    m = mats_by_short[short]
    good = list((m.get("merits") or [])[:3])
    ws = card.get("weights") or {}
    for dim, _w in sorted(ws.items(), key=lambda kv: -kv[1])[:3]:
        if dim == "成本":
            continue
        g = (m.get("dims") or {}).get(dim)
        if g in ("很高", "高"):
            good.append("%s：%s" % (dim, g))
    good = _dedupe(good)[:4]
    fails = [f[0] for f in (m.get("fails") or [])]
    bad = _dedupe([m.get("weak") or ""] + fails[:2])[:3]
    myth = MYTHS.get(short)
    if not myth and fails:
        myth = "注意：%s，是这类材料最常见的翻车点。" % fails[0]
    if not myth:
        myth = "没有明显误区，但要确认具体牌号与工况。"
    return {"good": [g[:24] for g in good], "bad": [b[:24] for b in bad], "myth": myth[:60]}


def build_case(case, scenes, mats):
    card = dict(bench.card_of(case, scenes))
    card.setdefault("key", case["id"])
    card.setdefault("name", case.get("text") or case["id"])
    mats_by_short = {m["short"]: m for m in mats}
    alive, dead = PV.rank(mats, card)
    order = [r["mat"]["short"] for r in alive]
    dead_sorted = sorted(dead, key=lambda r: -r["score"])
    from catalog import canon
    exp = [canon(x) for x in (case.get("expected") or [])]
    opts = []
    for s0 in exp[:2]:
        if s0 not in opts:
            opts.append(s0)
    for s0 in order[:2]:
        if s0 not in opts:
            opts.append(s0)
    for r0 in dead_sorted[:1]:
        s0 = r0["mat"]["short"]
        if s0 not in opts:
            opts.append(s0)
    for s in order[3:]:
        if len(opts) >= 4:
            break
        if s not in opts:
            opts.append(s)
    if len(opts) < 4:
        for s in order + [r["mat"]["short"] for r in dead_sorted]:
            if len(opts) >= 4:
                break
            if s not in opts:
                opts.append(s)
    seen, options = set(), []
    for s in opts:
        if s not in seen:
            seen.add(s)
            options.append(s)
    if len(options) < 4:
        return None
    by = {r["mat"]["short"]: r for r in alive + dead}
    top_score = alive[0]["score"] if alive else 0.0
    rank_of = {s: i + 1 for i, s in enumerate(order)}
    picks = []
    for s in options[:4]:
        row = by[s]
        rank = rank_of.get(s, 99)
        v = local_verdict(s, row, rank, top_score)
        picks.append({"short": s, "verdict": v["verdict"], "why": v["why"], "source": "local",
                      "profile": profile_of(s, card, mats_by_short)})
    good = [p["short"] for p in picks if p["verdict"] == "合理"]
    title = title_of(case)
    lesson = {
        "id": case["id"],
        "title": title[:18],
        "scene": {
            "name": card.get("name") or case["id"],
            "brief": case.get("why", ""),
            "weights": card.get("weights") or {},
            "veto": card.get("veto") or [],
            "forbid": card.get("forbid") or [],
            "dir": card.get("dir") or {},
        },
        "options": picks,
        "realOptions": options[:4],
        "summary": ("本题 %d 个合理方案：%s" % (len(good), "、".join(good))) if good else "本题没有明显合理方案（题面可能过严）",
        "facts": {s: facts(mats_by_short[s]) for s in options[:4]},
    }
    return lesson


def ai_verdicts(card, shorts, base_url, timeout=30):
    body = json.dumps({"card": card, "shorts": shorts}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base_url.rstrip("/") + "/api/verdicts", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rep = json.loads(r.read().decode("utf-8"))
    if not rep.get("ok") or not rep.get("items"):
        raise RuntimeError("verdicts api empty")
    return rep["items"], rep.get("source", "ai")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-ai", action="store_true")
    ap.add_argument("--base", default="http://127.0.0.1:8123")
    args = ap.parse_args()

    cache = {}
    if not args.with_ai:
        cp = os.path.join(ROOT, "web", "data", "lesson_verdicts.json")
        try:
            cj = json.load(io.open(cp, encoding="utf-8"))
            cache = {k: v.get("options") for k, v in (cj.get("byId") or {}).items() if v.get("source") == "ai"}
        except Exception:
            cache = {}

    scenes = bench.load_scenes()
    mats = PV.materials()
    lessons, verdicts = [], {}
    for case in bench_cases.CASES:
        if case["id"] in SKIP:
            continue
        lesson = build_case(case, scenes, mats)
        if not lesson:
            print("skip (options<4):", case["id"])
            continue
        card = dict(bench.card_of(case, scenes))
        card.setdefault("key", case["id"])
        card.setdefault("name", lesson["scene"]["name"])
        prof = {o["short"]: o.get("profile") for o in lesson["options"]}
        mby = {m["short"]: m for m in mats}

        def _attach(items):
            for o in items:
                o["profile"] = prof.get(o["short"]) or profile_of(o["short"], card, mby)

        if not args.with_ai and case["id"] in cache and cache[case["id"]]:
            lesson["options"] = cache[case["id"]]
            _attach(lesson["options"])
            good = [o["short"] for o in lesson["options"] if o.get("verdict") == "合理"]
            lesson["summary"] = ("本题 %d 个合理方案：%s" % (len(good), "、".join(good))) if good else lesson["summary"]
        if args.with_ai:
            try:
                items, src = ai_verdicts(card, lesson["realOptions"], args.base)
                from catalog import canon as _canon
                exp0 = [_canon(x) for x in (case.get("expected") or [])]
                if items and not any(x.get("verdict") == "合理" for x in items):
                    tgt = next((x for x in items if x["short"] in exp0), items[0])
                    tgt["verdict"] = "合理"
                    tgt["why"] = ("工程主流选法：" + (tgt.get("why") or "满足场景硬约束"))[:60]
                lesson["options"] = items[:4]
                _attach(lesson["options"])
                lesson["summary"] = ("本题 %d 个合理方案：%s" % (
                    sum(1 for x in items if x.get("verdict") == "合理"),
                    "、".join(x["short"] for x in items if x.get("verdict") == "合理"))) or lesson["summary"]
            except Exception as e:
                print("ai fail %s: %s" % (case["id"], e))
        verdicts[case["id"]] = {"options": lesson["options"], "source": lesson["options"][0].get("source", "local")}
        lessons.append(lesson)

    out = {"version": 1, "count": len(lessons), "lessons": lessons}
    with io.open(os.path.join(ROOT, "web", "data", "lessons.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    with io.open(os.path.join(ROOT, "web", "data", "lesson_verdicts.json"), "w", encoding="utf-8") as f:
        json.dump({"version": 1, "byId": verdicts}, f, ensure_ascii=False, indent=1)
    print("lessons:", len(lessons), "-> web/data/lessons.json")


if __name__ == "__main__":
    main()
