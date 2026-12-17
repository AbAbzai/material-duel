# -*- coding: utf-8 -*-
"""校验「一句话出卡」与其衍生程序保持一致（见 build/pipeline_spec.py）。

三件事：
1. web/server.py 的 generate 里，后处理步骤的顺序必须等于 pipeline_spec.CANON；
2. 衍生程序必须走 /api/scene 或 import server，不许自己实现链上任何一步；
3. 门槛阈值文案（工程门槛…）与 COST_CAP 只能各住一个地方，别处出现即视为抄写。

用法：python build/check_pipeline.py   （build_all.py --check 会跑）
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import pipeline_spec as spec  # noqa: E402


def _calls(node, out):
    """按源码顺序收集 node 里的调用，不进嵌套 def/lambda。"""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(child, ast.Call):
            f = child.func
            name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
            if name:
                out.append((child.lineno, name))
        _calls(child, out)
    return out


def _is_mode_test(test, mode):
    return (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
            and test.left.id == "mode" and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == mode)


def _steps(stmts):
    """一组语句里的后处理步骤（按行号），aliases 与白名单同 _check_order。"""
    calls = []
    for st in stmts:
        _calls(st, calls)
    alias = {"apply_gates": "gates", "_nets": "nets"}
    out = []
    for _line, name in sorted(calls):
        name = alias.get(name, name)
        if name in spec.KNOWN_STEPS:
            out.append(name)
    return out


def _mode_steps():
    """从 generate 的 if mode == "deep": / else: 里逐档读出后处理链。"""
    path = os.path.join(ROOT, "web", "server.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "generate")
    deep = next((st for st in fn.body if isinstance(st, ast.If) and _is_mode_test(st.test, "deep")), None)
    if deep is None:
        return None
    auto = next((st for st in deep.orelse if isinstance(st, ast.If) and _is_mode_test(st.test, "auto")), None)
    if auto is None:
        return None
    base = [st for st in deep.orelse if st is not auto]
    pre = _steps(fn.body[:fn.body.index(deep)])  # 分支之前的公共步骤（档位夹区间 → 门槛阶梯）
    return {
        "deep": pre + _steps(deep.body),
        "clean": pre + _steps(base),
        "auto": pre + _steps(base + auto.body),
    }


def _unregistered_steps():
    """generate 里出现了「像后处理步骤」的调用却没登记进 CANON —— 只改一边的典型症状。"""
    path = os.path.join(ROOT, "web", "server.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "generate")
    known = set(spec.KNOWN_STEPS) | {"finish"}
    out = []
    for _line, name in _calls(fn, []):
        if name in known or name == "apply_gates":
            continue
        if name.endswith(("_fix", "_gate", "_check", "_guard")) or name in ("self_check", "bias_gate"):
            out.append(name)
    return out


def _check_order():
    got = _mode_steps()
    unknown = _unregistered_steps()
    if unknown:
        print("✗ generate 里有没登记的后处理步骤：%s（先写进 pipeline_spec.MODES，再同步衍生程序）" % "、".join(unknown))
        return False
    if got is None:
        print("✗ generate 里找不到 if mode == \"deep\": / else: if mode == \"auto\": 的分支结构")
        print("  三档模式必须按 pipeline_spec.MODES 的形状落成显式分支，否则校验器读不到链")
        return False
    ok = True
    for mode in ("deep", "auto", "clean"):
        want = list(spec.COMMON) + list(spec.MODES[mode])
        if got.get(mode) != want:
            print("✗ %s 档的后处理链与 pipeline_spec.MODES[%r] 不一致" % (mode, mode))
            print("  期望：%s" % " → ".join(want))
            print("  实际：%s" % " → ".join(got.get(mode) or []))
            ok = False
    if ok:
        print("  ✓ 三档出卡链与 pipeline_spec 一致（deep %d 步 / auto %d / clean %d）" % (
            len(spec.MODES["deep"]), len(spec.MODES["auto"]), len(spec.MODES["clean"])))
    return ok


def _defined_names(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _check_derived():
    ok = True
    for rel, kind in spec.DERIVED:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(path):
            print("✗ 衍生程序不见了：%s（请同步 pipeline_spec.DERIVED）" % rel)
            ok = False
            continue
        src = open(path, encoding="utf-8").read()
        bad = sorted(_defined_names(path) & set(spec.FORBIDDEN_DEFS))
        if bad:
            print("✗ %s 自己实现了链上步骤：%s（应调用 score/gates/preview/server）" % (rel, "、".join(bad)))
            ok = False
        if kind == "http" and "/api/scene" not in src:
            print("✗ %s 必须通过 POST /api/scene 取卡，不再直连模型" % rel)
            ok = False
        if kind == "server" and "import server" not in src:
            print("✗ %s 必须 import server 走同一份 generate" % rel)
            ok = False
        if spec.GATE_REASON in src:
            print("✗ %s 抄了门槛理由文案（阈值文案只许住 build/gates.py）" % rel)
            ok = False
    if ok:
        print("  ✓ 衍生程序都走同一条链（%d 个）" % len(spec.DERIVED))
    return ok


def _check_single_source():
    ok = True
    hits = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", "文档")]
        for f in files:
            if not f.endswith((".py", ".js")):
                continue
            p = os.path.join(base, f)
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            if rel in ("build/gates.py", "build/pipeline_spec.py", "build/check_pipeline.py"):
                continue  # 规范与校验器自己持有这句文案，不算抄写
            try:
                txt = open(p, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            if spec.GATE_REASON in txt:
                hits.append(rel)
    if hits:
        print("✗ 门槛理由文案出现在 gates.py 以外：%s" % "、".join(hits))
        ok = False
    if ok:
        print("  ✓ 门槛阈值与文案只住 build/gates.py")
    return ok


def main():
    ok = _check_order()
    ok = _check_derived() and ok
    ok = _check_single_source() and ok
    if not ok:
        print("PIPELINE CHECKS FAILED")
        return 1
    print("ALL PIPELINE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
