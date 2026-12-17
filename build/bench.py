# -*- coding: utf-8 -*-
"""场景基准台：跑 12 个现实场景，量化「前几名」是否可靠。

用法：
    python bench.py            # 打印表
    python bench.py --verbose  # 附每个场景前五与关键维
    python bench.py --json     # 只输出 JSON
不联网、不写文档；报告写到 文档/bench_report.json。
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "web"))
import preview as PV  # noqa: E402

from bench_cases import CASES  # noqa: E402

CAT_OF = {m["short"]: m["cat"] for m in PV.materials()}

REPORT = os.path.join(HERE, "文档", "bench_report.json")
AI_REPORT = os.path.join(HERE, "文档", "bench_ai.json")

# 已应用的修复（每次按 bench 结论改完就追加一条）
BENCH_FIXES = [
    ("hot_spring", "CFRP 在 600 °C 弹簧场景排第一", "数据",
     "CFRP 高温性能 很高→中、GFRP 高→低（环氧基体扛不住 600 °C）"),
    ("thermos", "PP 靠单价与制造性压过不锈钢", "规则卡",
     "高温否决线从 min 2 提到 min 3（沸水场景要能长期扛 100 °C）"),
    ("thermos", "玻璃内胆没算合格", "地面真值",
     "expected 补入钠钙玻璃（玻璃内胆是成熟方案）"),
    ("tool_die", "低碳钢/304 靠成本混进刃口", "规则卡",
     "硬度否决线 min 4→min 5（刃口要在最硬档）"),
    ("chem_pipe", "PP 第一但不在预期里", "地面真值",
     "expected 补入聚丙烯 PP（弱酸常温管路常用）"),
    ("food_hose", "石墨排第一", "规则卡",
     "禁项补「外观受限」，并给「高温性能」加 min 3 否决（蒸汽消毒）"),
    ("ln2_support", "低碳钢在 -196 °C 场景排第一", "数据",
     "低碳钢/中碳钢补「低温脆性」标签（BCC 钢在液氮温度会脆断）"),
    ("ln2_support", "低碳钢硬度 4 与 304 同档", "数据",
     "低碳钢硬度 4→3（Q235 约 120 HV，明显软于 304 的 200 HV 级）"),
    ("wear_liner", "304 靠韧性与成本压过陶瓷", "规则卡",
     "硬度否决线 min 4→5（矿石冲刷下 4 档材料很快被犁穿）"),
    ("toy_shell", "低碳钢第一（金属壳体）", "规则卡",
     "补「密度优势 ≥4」否决（儿童玩具要轻，金属壳体不合适）"),
    ("cookware", "石墨/黄铜进前排", "规则卡",
     "高温否决降为 min 2（短时受热），补「脱锌腐蚀」禁项（铜合金不适合接触食物）"),
    ("spring_rt", "CFRP 第一但不在预期", "地面真值",
     "expected 补入 CFRP（复合材料板簧是重卡轻量化的真实方案）"),
]


def load_scenes():
    with io.open(os.path.join(HERE, "web", "data", "scenes.json"), encoding="utf-8") as f:
        return {s["key"]: s for s in json.load(f)["scenes"]}


def card_of(case, scenes):
    if case.get("scene"):
        return scenes[case["scene"]]
    return case["card"]


def grade(mat, dim, dirs):
    return PV.dim_score(mat, dim, dirs or {})


def run_case(case, scenes):
    card = card_of(case, scenes)
    mats = PV.materials()
    alive, dead = PV.rank(mats, card)
    order = [r["mat"]["short"] for r in alive]
    dead_map = {r["mat"]["short"]: r["veto"] for r in dead}
    from catalog import canon
    exp = [canon(s) for s in case["expected"]]

    rank_of = {s: i + 1 for i, s in enumerate(order)}
    found = [(s, rank_of[s]) for s in exp if s in rank_of]
    dead_exp = [(s, dead_map[s]) for s in exp if s in dead_map]
    found.sort(key=lambda kv: kv[1])

    top1 = order[0] if order else None
    exp_cats = {CAT_OF[s] for s in exp}
    hit1_cat = bool(top1 and CAT_OF.get(top1) in exp_cats)
    hit3_cat = any(CAT_OF.get(s) in exp_cats for s in order[:3])
    hit1 = bool(top1 and top1 in exp)
    hit3 = any(r in exp for r in order[:3])
    mrr = round(1.0 / found[0][1], 3) if found else 0.0
    score_of = {r["mat"]["short"]: r["score"] for r in alive}
    best_exp = found[0][0] if found else None
    biasable = bool(
        top1 and top1 not in exp and best_exp and top1 in score_of and best_exp in score_of
        and 0 < score_of[top1] - score_of[best_exp] <= 0.25
    )

    if not found:
        cls = "veto_miss"
    elif not hit3:
        cls = "rank_gap"
    elif not hit1:
        primary = card.get("primary")
        weak = grade(alive[0]["mat"], primary, card.get("dir")) <= 2 if primary else False
        best_exp = found[0][0]
        exp_grade = grade(next(m for m in mats if m["short"] == best_exp), primary,
                          card.get("dir")) if primary else 0
        cls = "top1_wrong" if weak and exp_grade >= 3 else "pass"
    else:
        cls = "pass"

    if case.get("gap"):
        cls = "known_gap"

    return {
        "id": case["id"],
        "why": case["why"],
        "top1": top1,
        "hit1": hit1,
        "hit3": hit3,
        "hit1_cat": hit1_cat,
        "hit3_cat": hit3_cat,
        "mrr": mrr,
        "biasable": biasable,
        "class": cls,
        "gap": case.get("gap"),
        "found": found,
        "dead_expected": dead_exp,
        "top5": [{"short": r["mat"]["short"], "score": r["score"]} for r in alive[:5]],
        "alive": len(alive),
        "dead": len(dead),
    }


def ai_probe(k=3):
    """用本机服务真实生成 k 张卡，看 AI 写卡能否命中 expected（需 key 与 8123 服务）。"""
    import urllib.request
    import urllib.error

    rows = []
    import time as _time
    for idx, case in enumerate([c for c in CASES if c.get("text")][:k]):
        if idx:
            _time.sleep(1.7)  # 服务端有 1.5s 同 IP 限流，别把它当成模型失败
        body = json.dumps({"text": case["text"], "nocache": True}).encode("utf-8")
        url = os.environ.get("MATERIAL_AI_URL", "http://127.0.0.1:8123/api/scene")
        req = urllib.request.Request(url, data=body,
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as err:  # noqa: BLE001
            rows.append((case["id"], "调用失败", str(err)[:60]))
            continue
        card = data.get("card") or {}
        if not card:
            rows.append((case["id"], "无卡", (data.get("message") or "")[:60]))
            continue
        alive, _dead = PV.rank(PV.materials(), card)
        top = [x["mat"]["short"] for x in alive[:5]]
        hit1 = bool(top and top[0] in case["expected"])
        hit3 = any(t in case["expected"] for t in top[:3])
        rows.append((case["id"], "top1 " + (top[0] if top else "-"),
                     "1st=%s 3rd=%s | %s" % ("Y" if hit1 else "n", "Y" if hit3 else "n",
                                             "、".join(top[:3])), hit1, hit3, card.get("bias") or {},
                     len(((card.get("audit") or {}).get("dropped_bias") or []))))
    for r in rows:
        print("AI %-12s %-24s %s" % (r[0], r[1], r[2]))
    with_bias = sum(1 for r in rows if len(r) > 5 and r[5])
    hits1 = sum(1 for r in rows if len(r) > 3 and r[3])
    hits3 = sum(1 for r in rows if len(r) > 4 and r[4])
    print("AI top1 %d/%d | top3 %d/%d | bias %d/%d" % (hits1, len(rows), hits3, len(rows), with_bias, len(rows)))
    payload = {"k": k, "cases": len(rows), "top1": hits1, "top3": hits3,
               "bias_cards": with_bias,
               "rows": [{"id": r[0], "top1": r[1], "detail": r[2],
                         "hit1": bool(len(r) > 3 and r[3]), "hit3": bool(len(r) > 4 and r[4]),
                         "bias": (r[5] if len(r) > 5 else {}), "dropped": (r[6] if len(r) > 6 else 0)}
                        for r in rows]}
    with io.open(AI_REPORT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print("ai report -> %s" % AI_REPORT)
    return rows


def main():
    args = sys.argv[1:]
    verbose = "--verbose" in args
    as_json = "--json" in args
    rounds = 1
    if "--ai" in args or any(a.startswith("--ai-k") for a in args):
        k = 3
        for i, a in enumerate(args):
            if a.startswith("--ai-k="):
                k = int(a.split("=", 1)[1])
            elif a == "--ai-k" and i + 1 < len(args):
                k = int(args[i + 1])
            elif a.startswith("--ai-rounds="):
                rounds = int(a.split("=", 1)[1])
            elif a == "--ai-rounds" and i + 1 < len(args):
                rounds = int(args[i + 1])
        agg = {"top1": 0, "top3": 0, "bias": 0}
        for _r in range(rounds):
            got = ai_probe(k)
            if isinstance(got, dict):
                for key in agg:
                    agg[key] += got.get(key, 0)
        if rounds > 1:
            print("AI 均值 %d 轮：top1 %.1f/%d | top3 %.1f/%d | bias %.1f/%d"
                % (rounds, agg["top1"] / rounds, k, agg["top3"] / rounds, k, agg["bias"] / rounds, k))
        return
    scenes = load_scenes()
    results = [run_case(c, scenes) for c in CASES]

    n = len(results)
    rankable = [r for r in results if r["class"] != "known_gap"]
    gaps = [r for r in results if r["class"] == "known_gap"]
    n_ok = len(rankable)
    top1 = sum(1 for r in rankable if r["hit1"])
    top3 = sum(1 for r in rankable if r["hit3"])
    cat1 = sum(1 for r in rankable if r["hit1_cat"])
    cat3 = sum(1 for r in rankable if r["hit3_cat"])
    mrr = round(sum(r["mrr"] for r in rankable) / n_ok, 3) if n_ok else 0.0
    biasable = sum(1 for r in rankable if r.get("biasable"))
    summary = {"cases": n, "rankable": n_ok, "gaps": len(gaps), "biasable": biasable,
               "top1": top1, "top3": top3, "cat1": cat1, "cat3": cat3, "mrr": mrr,
               "classes": {c: sum(1 for r in results if r["class"] == c)
                           for c in ("pass", "rank_gap", "top1_wrong", "veto_miss", "known_gap")}}

    if not as_json:
        print("%-14s %-22s %-3s %-3s %-3s %-3s %-5s %s" % (
            "case", "top1", "1st", "3rd", "c1", "c3", "mrr", "class"))
        print("-" * 82)
        for r in results:
            print("%-14s %-22s %-3s %-3s %-3s %-3s %-5.2f %s" % (
                r["id"], r["top1"] or "-", "Y" if r["hit1"] else "n",
                "Y" if r["hit3"] else "n", "Y" if r["hit1_cat"] else "n",
                "Y" if r["hit3_cat"] else "n", r["mrr"], r["class"]))
        print("-" * 82)
        print("top1 %d/%d | top3 %d/%d | cat-top1 %d/%d | cat-top3 %d/%d | mrr %.3f | biasable %d/%d | %s" % (
            top1, n_ok, top3, n_ok, cat1, n_ok, cat3, n_ok, mrr, biasable, n_ok, summary["classes"]))
        for g in gaps:
            print("  维度缺口 [%s]：%s" % (g["id"], g["gap"]))
        if verbose:
            for r in results:
                print("\n[%s] %s" % (r["id"], r["why"]))
                print("  top5: " + "、".join("%s %.2f" % (t["short"], t["score"])
                                             for t in r["top5"]))
                if r["dead_expected"]:
                    print("  预期但出局: " + "；".join("%s（%s）" % (s, v.split("，")[0])
                                                     for s, v in r["dead_expected"]))

    payload = {"summary": summary, "results": results,
               "fixes": [{"case": f[0], "symptom": f[1], "layer": f[2], "change": f[3]}
                         for f in BENCH_FIXES]}
    with io.open(REPORT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    if as_json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print("report -> %s" % REPORT)


if __name__ == "__main__":
    main()
