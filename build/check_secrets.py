# -*- coding: utf-8 -*-
"""密钥扫地：仓库里除项目根 config.json 外，任何文件都不许出现 API key。

背景：2026-12 的会话里一次调试打印把 key 打到了日志；明文 key 一旦落进
文档/截图/网页数据就会跟着发布出去。这条检查在 build_all --check 里跑。

规则：
  1. 除项目根 config.json 外，出现 sk-… 形态的串即失败（打印时只露前 6 位）。
  2. web/ 与 文档/ 下不许有名为 config*.json 的文件。
  3. config.json 自身必须是合法 JSON 且 api_key 是字符串（存在性检查）。
  4. 仓库里不许有 .key / .pem 私钥证书文件。
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
TEXT_EXT = {".py", ".js", ".json", ".md", ".html", ".css", ".bat", ".txt", ".csv", ".yml", ".yaml"}
PATTERNS = [
    ("sk 密钥", re.compile(r"sk-[A-Za-z0-9]{16,}")),
    ("api_key 明文", re.compile(r"api_key\s*[:=]\s*['\"][^'\"]{16,}['\"]")),
]
ROOT_CONFIG = os.path.join(HERE, "config.json")


def mask(s):
    return s[:6] + "…" + ("(%d 字符)" % len(s))


def walk():
    for base, dirs, names in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            yield os.path.join(base, n)


def main():
    bad = []
    for path in walk():
        rel = os.path.relpath(path, HERE)
        if os.path.abspath(path) == os.path.abspath(ROOT_CONFIG):
            continue
        lower = rel.replace("\\", "/").lower()
        if lower.startswith(("web/", "文档/")) and re.match(r"config.*\.json$", os.path.basename(lower)):
            bad.append((rel, "网页/文档目录里出现了 config.json"))
            continue
        if os.path.splitext(path)[1].lower() in (".key", ".pem"):
            bad.append((rel, "私钥/证书文件不该进仓库"))
            continue
        if os.path.splitext(path)[1].lower() not in TEXT_EXT:
            continue
        try:
            text = io.open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for label, pat in PATTERNS:
            for m in pat.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                bad.append((rel + ":%d" % line, "%s → %s" % (label, mask(m.group(0)))))
    if not os.path.exists(ROOT_CONFIG):
        print("  ! 项目根没有 config.json（网页后端会没有 key）")
    else:
        try:
            cfg = json.load(io.open(ROOT_CONFIG, encoding="utf-8"))
            assert isinstance(cfg.get("api_key"), str), "api_key 不是字符串"
        except Exception as err:
            bad.append(("config.json", "读不出来：%s" % err))
    if bad:
        print("发现密钥泄漏风险 %d 处：" % len(bad))
        for where, what in bad:
            print("  ✗ %s  %s" % (where, what))
        print("修法：把明文 key 换成从 config.json 读取，文档/日志里只写掩码。")
        return 1
    print("密钥扫地 OK：除项目根 config.json 外无明文 key")
    return 0


if __name__ == "__main__":
    sys.exit(main())
