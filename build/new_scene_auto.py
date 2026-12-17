# -*- coding: utf-8 -*-
"""全自动出题：一句话 -> AI 出卡 -> 名称归一 -> 工程门槛 -> 自洽校验 -> 失败回灌。

人不定权重与期望：权重、veto、禁项、expect 全部来自模型；
程序只做归一化、补门槛、算排名、判定是否自洽，不一致就带实际前五回灌重写（最多 2 轮）。
"""

import argparse
import json
import sys
import time
import os
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_HERE, os.path.join(os.path.dirname(_HERE), "web")]

import gates
import preview
import score

API = "http://127.0.0.1:8123/api/scene"


def _shorts():
    return {m["short"] for m in preview.materials()}


def gen(text, extra=""):
    body = json.dumps({"text": (text + extra)[:300], "nocache": True}).encode()
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r).get("card") or {}


def evaluate(card):
    """补门槛、算前五，返回 (card, top, alive_n)"""
    card, added = gates.apply_gates(card)
    alive, _ = score.rank(preview.materials(), card)
    if not alive:
        card = score.soften_to_alive(card, preview.materials(), preview.dataset().get("sub_tags"))
        alive, _ = score.rank(preview.materials(), card)
    top = [x["mat"]["short"] for x in alive[:5]]
    return card, top, len(alive), added


def auto_scene(text, rounds=2):
    card = {}
    top = []
    hist = []
    last_good = None
    for i in range(rounds + 1):
        extra = ""
        if hist:
            extra = "\n\n【上一版实测】引擎排名前五：%s；期望清单：%s。请调整 veto（提高门槛）或权重，使期望材料进入前三。" % (
                "、".join(hist[-1]["top"][:5]), "、".join(hist[-1]["expect"][:5]) or "（空）")
        try:
            card = gen(text, extra)
        except Exception as e:  # noqa: BLE001
            return None, {"error": str(e), "rounds": i}
        exp = [preview.to_short(x) for x in (card.get("expect") or []) if preview.to_short(x) in _shorts()]
        card["expect"] = exp
        card, top, alive, added = evaluate(card)
        anchored = []
        if exp and top and top[0] not in exp:
            # 期望锚定门控：第一名不是期望材料，就按「期望强、第一名弱」的维补门槛
            card, anchored = gates.anchor_gates(card, exp, preview.materials())
            if anchored:
                card, top, alive, added2 = evaluate(card)
                added = list(added) + list(added2)
        if top:
            last_good = (card, top, alive, added)
        elif last_good:                      # 这一轮把门槛加死了：退回上一版可用卡
            card, top, alive, added = last_good
            hist[-1]["card"] = card
        hit = [e for e in exp if e in top]
        hist.append({"top": top, "expect": exp, "added": added, "alive": alive,
                     "hit": hit, "card": card, "anchored": anchored})
        if hit:
            return hist[-1], {"rounds": i + 1, "alive": alive, "added": added}
        time.sleep(1.7)
    return hist[-1], {"rounds": len(hist), "alive": hist[-1]["alive"], "added": hist[-1]["added"], "failed": True}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--texts", help="每行一条工况的文本文件")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out", default="_new_scenes.json")
    ap.add_argument("--md", default="文档/new_scenes.md")
    ap.add_argument("--api", default=None, help="AI 服务地址（默认本机 8123）")
    ap.add_argument("--write-bench", action="store_true", help="把通过的题追加进 bench_cases.py")
    args = ap.parse_args()
    global API
    if args.api:
        API = args.api

    texts = [t.strip() for t in open(args.texts, encoding="utf-8") if t.strip()][: args.limit] if args.texts else []
    if not texts:
        print("需要 --texts 文件，每行一条工况")
        return 1

    ok, bad = [], []
    for t in texts:
        info, meta = auto_scene(t)
        if meta.get("failed") or info is None:
            bad.append({"text": t, "meta": meta, "top": (info or {}).get("top"),
                        "expect": (info or {}).get("expect")})
            print("✗", t[:24], "| rounds", meta.get("rounds"), "| top", (info or {}).get("top", [])[:3],
                  "| expect", (info or {}).get("expect", [])[:3])
        else:
            ok.append({"text": t, "card": info["card"], "top": info["top"], "expect": info["expect"], "meta": meta})
            print("✓", t[:24], "| rounds", meta["rounds"], "| top", info["top"][:3], "| expect", info["expect"][:3])
        time.sleep(1.7)

    json.dump({"ok": ok, "bad": bad}, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    lines = ["# 自动出题记录（AI 定权重与期望）", "", "| 结果 | 工况 | 轮数 | 前五 | 期望 |", "|---|---|---|---|---|"]
    for r in ok:
        lines.append("| 通过 | %s | %d | %s | %s |" % (r["text"], r["meta"]["rounds"], "、".join(r["top"][:5]), "、".join(r["expect"][:4])))
    for r in bad:
        lines.append("| 丢弃 | %s | %s | %s | %s |" % (r["text"], r["meta"].get("rounds"),
                                                         "、".join((r.get("top") or [])[:5]),
                                                         "、".join((r.get("expect") or [])[:4]) or "-"))
    open(args.md, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("通过 %d / %d" % (len(ok), len(texts)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
