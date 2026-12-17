# -*- coding: utf-8 -*-
"""对拍：规则引擎给的常用材料 vs DeepSeek 官方 web search 检索到的常用材料。

数据源：根目录 _new_scenes.json（new_scene_auto 的输出，{"ok": [...], "bad": [...]}）。
每条含 text / expect（模型声明的期望，可能为空）/ top（引擎前五）。
两个指标：
- 覆盖：expect 里有多少条出现在搜索结果里（expect 为空时记 —）
- 重叠：引擎前五与搜索结果有几个相同（衡量"规则引擎和现实是否一致"）
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "web"))

import research  # noqa: E402
import preview   # noqa: E402

N = 10


def norm(x):
    return preview.to_short(x) or x


def load_items(path=None, n=N):
    p = path or os.path.join(ROOT, "_new_scenes.json")
    with io.open(p, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, list):
        items = d
    else:
        items = list(d.get("ok") or []) + list(d.get("bad") or [])
    out = []
    for it in items:
        if not isinstance(it, dict) or not (it.get("text") or "").strip():
            continue
        exp = it.get("expect") or (it.get("card") or {}).get("expect") or []
        if isinstance(exp, str):
            exp = [x for x in exp.replace("，", "、").replace(",", "、").split("、") if x.strip()]
        out.append({
            "text": it["text"].strip(),
            "expect": [norm(x) for x in exp if str(x).strip()],
            "top": [norm(x) for x in (it.get("top") or [])][:5],
        })
        if len(out) >= n:
            break
    return out


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    items = load_items()
    rows = []
    for i, it in enumerate(items, 1):
        try:
            r = research.run(it["text"])
            names = r.get("names") or []
            unknown = r.get("unknown") or []
        except Exception as e:  # 网络/额度问题不中断整轮
            rows.append(dict(i=i, text=it["text"], expect=it["expect"], names=[],
                             unknown=[], top=it["top"], cover=None, overlap=0, state="ERR " + str(e)))
            print("%2d ERR %s" % (i, e))
            continue
        exp = it["expect"]
        cover = len([e for e in exp if e in names]) if exp else None
        overlap = len(set(names) & set(it["top"]))
        rows.append(dict(i=i, text=it["text"], expect=exp, names=names, unknown=unknown,
                         top=it["top"], cover=cover, overlap=overlap, state="ok"))
        print("%2d %s" % (i, it["text"][:30]))
        print("   expect = %s" % ("、".join(exp) or "（空）"))
        print("   web    = %s" % ("、".join(names) or "（空）"))
        print("   丢词   = %s" % ("、".join(unknown) or "—"))
        print("   覆盖 %s  与引擎前五重叠 %d" % (
            ("%d/%d" % (cover, len(exp))) if cover is not None else "—", overlap))

    scored = [r for r in rows if r["cover"] is not None]
    ok = sum(1 for r in scored if r["cover"] > 0)
    full = sum(1 for r in scored if r["cover"] and r["cover"] == len(r["expect"]))
    hit = sum(1 for r in rows if r["overlap"] > 0)
    sum_line = ("有 expect 的 %d 条里，覆盖>0：%d；全覆盖：%d。与引擎前五有交集：%d/%d。"
                % (len(scored), ok, full, hit, len(rows)))
    print("\n" + sum_line)

    out = ["# 官方 web search 对拍", "",
           "工况来自根目录 _new_scenes.json（new_scene_auto 的 10 条 AI 出题）；"
           "「模型 expect」是 AI 卡里自己声明的期望。", "",
           "注意两点：",
           "",
           "1. new_scene_auto 只给通过的条目写 expect，被丢弃的 10 条没有持久化 expect，"
           "所以「覆盖」列本次全是 —；衡量口径主要看「与引擎前五重叠」（规则引擎和现实检索的交集）。",
           "2. web search 结果带随机性，同一工况两次跑出来的牌号会不同，这里是一次采样。",
           "",
           "「丢词」列是搜索结果里词表（62 种）表示不了的写法，是数据侧的缺口，不是匹配失败。", "",
           "| # | 工况 | 模型 expect | 搜索结果 | 丢词（词表里没有） | 覆盖 | 与引擎前五重叠 |",
           "|---|---|---|---|---|---|---|"]
    for r in rows:
        cover = ("%d/%d" % (r["cover"], len(r["expect"]))) if r["cover"] is not None else "—"
        out.append("| %d | %s | %s | %s | %s | %s | %d |" % (
            r["i"], r["text"], "、".join(r["expect"]) or "—",
            "、".join(r["names"]) or ("（空）" if r["state"] == "ok" else r["state"]),
            "、".join(r["unknown"]) or "—",
            cover, r["overlap"]))
    out += ["", sum_line, ""]
    io.open(os.path.join(ROOT, "文档", "research_check.md"), "w", encoding="utf-8").write("\n".join(out))
    print("write 文档/research_check.md")


if __name__ == "__main__":
    main()
