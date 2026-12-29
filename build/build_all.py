# -*- coding: utf-8 -*-
"""一键重建：数据 → 雷达 → 四份 docx → 网页数据/站内文档 → 缓存版本 → bench → 校验。

用法：
    python build_all.py                 # 全量
    python build_all.py --skip bench    # 跳过 bench（逗号分隔）
    python build_all.py --only docs     # 只跑文档三步
    python build_all.py --radar=all     # 强制重渲染雷达（默认 auto）
    python build_all.py --prune         # 删掉旧版属性卡，只留当前与上一版
    python build_all.py --check         # 只跑校验，不重建（改完代码先跑这个）
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(HERE, "build")
PY = sys.executable


def say(msg):
    print(msg, flush=True)


def run(name, cmd, cwd=HERE):
    t0 = time.time()
    say(f"  ▸ {name} …")
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    spent = time.time() - t0
    if proc.returncode != 0:
        say(f"  ✗ {name} 失败（{spent:.1f}s）")
        say(proc.stdout[-2000:] or "")
        say(proc.stderr[-3000:] or "")
        say(f"  复现：{' '.join(cmd)}")
        sys.exit(1)
    say(f"  ✓ {name}（{spent:.1f}s）")
    return proc.stdout


def radar_stale():
    src = os.path.join(BUILD, "catalog.py")
    pngs = glob.glob(os.path.join(HERE, "radar", "*.png"))
    if not pngs:
        return True
    newest = max(os.path.getmtime(p) for p in pngs)
    return os.path.getmtime(src) > newest


def bump_web_version(version):
    path = os.path.join(HERE, "web", "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    major, minor = (version.split(".") + ["0"])[:2]
    num = int(major) * 1000 + int(minor)
    # 版本号没变但前端文件改了时，也要前进一步，保证浏览器拿到新资源
    seen = [int(x) for x in re.findall(r"\?v=(\d+)", html)]
    if seen and num <= max(seen):
        num = max(seen) + 1
    new, n = re.subn(r"\?v=\d+", f"?v={num}", html)
    if n == 0:
        say("  ! index.html 里没有找到 ?v=，未改")
        return
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    say(f"  ✓ index.html 缓存版本 → v{num}（{n} 处）")


def prune_docs():
    docs = sorted(glob.glob(os.path.join(HERE, "文档", "斗蛐蛐 材料基础属性 v*.docx")))
    for old in docs[:-2]:
        os.remove(old)
        say(f"  - 删除旧版 {os.path.basename(old)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--radar", default="auto", choices=["auto", "all"])
    ap.add_argument("--prune", action="store_true")
    ap.add_argument("--check", action="store_true", help="只跑校验，不重建")
    ap.add_argument("--ai-bets", action="store_true",
                    help="顺带用本机模型生成 AI 出题擂台（联网，约 3–5 分钟）")
    args = ap.parse_args()
    skip = {x.strip() for x in args.skip.split(",") if x.strip()}
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    sys.path.insert(0, BUILD)
    import catalog

    say(f"材料斗蛐蛐 构建 v{catalog.VERSION}：{len(catalog.MATERIALS)} 种 / {len(catalog.CATS)} 类")

    def want(step):
        if args.check:
            return False
        return (not only or step in only) and step not in skip and "all" not in skip

    if want("radar") and (args.radar == "all" or radar_stale()):
        run("雷达图", [PY, os.path.join(BUILD, "radar.py")])
    else:
        say("  · 雷达图已是最新，跳过")

    if want("attrs"):
        run("属性卡", [PY, os.path.join(BUILD, "build_attrs.py")])
    if want("rules"):
        run("判定规则", [PY, os.path.join(BUILD, "rules.py")])
    if want("scenario"):
        run("场景试跑", [PY, os.path.join(BUILD, "scenario.py")])
    if want("sensitivity"):
        run("敏感性检验", [PY, os.path.join(BUILD, "sensitivity.py")])
    if want("web"):
        run("网页数据", [PY, os.path.join(BUILD, "export_data.py")])
        run("课堂题库", [PY, os.path.join(BUILD, "gen_lessons.py")])
        run("下注擂台", [PY, os.path.join(BUILD, "gen_bets.py")])
        if args.ai_bets:
            run("AI 出题擂台", [PY, os.path.join(BUILD, "gen_bets_ai.py")])
        run("合并牌堆", [PY, os.path.join(BUILD, "gen_deck.py")])
        bump_web_version(catalog.VERSION)
        run("网站文档", [PY, os.path.join(BUILD, "web_docs.py")])
    if want("bench"):
        run("场景基准", [PY, os.path.join(BUILD, "bench.py")])

    checks = ["check_secrets.py", "check_pipeline.py", "validate_attrs.py", "validate_rules.py",
              "validate_scenario.py", "validate_sensitivity.py", "validate_props.py", "validate_web.py",
              "check_deck.py"]
    if want("bench"):
        checks.append("validate_bench.py")
    if not only or args.check:
        for c in checks:
            run(c, [PY, os.path.join(BUILD, c)])

    if args.prune:
        prune_docs()

    say(f"\n完成：v{catalog.VERSION}，产物在 文档/、web/data/ 与 web/docs/")


if __name__ == "__main__":
    main()
