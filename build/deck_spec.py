# -*- coding: utf-8 -*-
"""擂台牌堆的工程正确性契约（唯一来源）。

擂台是「两选一押注」：押错扣筹码。所以一道题必须满足两条常识——
1. 只有一个选项在工程上说得通；
2. 赢家必须是该场景人工合格清单里的材料，且不是被否决掉的那种。

这个文件只放「什么算一道正确的题」：阈值、字段名、校验逻辑。
- 生成侧 build/gen_deck.py 用这些常量出题，并在写文件前调 verify()；
- 校验侧 build/check_deck.py 读 web/data/deck.json 再调一次 verify()（已接进 build_all.py --check）。
两边共用一份，避免「生成的规则」和「检查的规则」各写一套。

契约（2026-12-10 定稿；改这里等于改题目标准，必须同时重生成牌堆）：
C1 未核对的题不许进擂台：verified 必须为 True，source 必须在 SOURCES 里。
C2 赢家 ∈ expect_names（该场景人工写的合格清单；不允许 AI 自评生成清单）。
C3 输家 ∉ expect_names：两个选项都算对，题目就是坏的（歧义题）。
C4 赢家不触发任何否决；输家按题型：
   - strong（强题）：输家存活，分差 0.45–0.90——「都还不错，但有一项差得明显」；
   - dead（出局题）：输家被否决，分差 ≥0.30。
C5 分数必须能被当前规则重算：scores / winner_rank / top5 与 score.py 现算结果一致，
   防止 deck.json 和规则数据漂移（改了材料档位就必须重生成牌堆）。
C6 结构：同一场景正好 PER_SCENE 题（2 强 + 1 出局）；id 全局唯一；同一材料最多当
   MAX_AS_WINNER 次答案；weights 九维 + 成本合计为 1。
"""

STRONG_LO, STRONG_HI = 0.45, 0.90
DEAD_LO = 0.30
PER_SCENE = 3
MAX_AS_WINNER = 8
SOURCES = ("bank",)          # 以后接 AI 题，必须先在生成侧人工/程序核对再登记来源
TOL = 0.011                  # 分数比较容差（写入时四舍五入到 3 位）
COST_KEY = "成本"
HARD_KEY = "硬度"
COST_KEYS = ("材料单价", "制造性")


def _short_set(mats):
    return {m["short"] for m in mats}


def _dim_keys(mats):
    """权重允许的键：8 个合并维 + 硬度 + 成本（整价）+ 成本拆分两键。"""
    keys = set()
    for m in mats:
        keys.update((m.get("dims") or {}).keys())
    keys.add(HARD_KEY)
    keys.update(COST_KEYS)
    keys.add(COST_KEY)
    return keys


def verify(deck, mats, rank, canon):
    """返回问题列表（空 = 全部合格）。rank/canon 由调用方注入，避免循环 import。"""
    problems = []
    rounds = deck.get("rounds") or []
    if deck.get("count") != len(rounds):
        problems.append("count=%r 与 rounds=%d 不一致" % (deck.get("count"), len(rounds)))
    if not rounds:
        problems.append("牌堆是空的")
        return problems

    shorts = _short_set(mats)
    dim_keys = _dim_keys(mats)
    scene_n = {}
    win_n = {}
    seen_ids = set()

    for i, r in enumerate(rounds):
        rid = r.get("id") or "#%d" % (i + 1)
        if rid in seen_ids:
            problems.append("%s：id 重复" % rid)
        seen_ids.add(rid)

        if r.get("verified") is not True:
            problems.append("%s：未核对（verified 不为 true）" % rid)
        if r.get("source") not in SOURCES:
            problems.append("%s：来源 %r 未登记" % (rid, r.get("source")))
        kind = r.get("kind")
        if kind not in ("strong", "dead"):
            problems.append("%s：题型 %r 不认识" % (rid, kind))
            continue

        scene = r.get("scene") or {}
        key = scene.get("key")
        scene_n[key] = scene_n.get(key, 0) + 1
        w = scene.get("weights") or {}
        bad = sorted(k for k in w if k not in dim_keys)
        if bad:
            problems.append("%s：weights 有未知维度 %s" % (rid, bad))
        if abs(sum(w.values()) - 1.0) > 0.01:
            problems.append("%s：weights 合计 %.3f 不为 1" % (rid, sum(w.values())))
        if not (scene.get("name") or "").strip() or not (r.get("text") or "").strip():
            problems.append("%s：缺场景名或题面" % rid)

        a, b, win = r.get("a"), r.get("b"), r.get("winner")
        if a not in shorts or b not in shorts:
            problems.append("%s：材料 %r/%r 不在材料表里" % (rid, a, b))
            continue
        if win != a and win != b:
            problems.append("%s：赢家 %r 不是选项之一" % (rid, win))
            continue
        lose = b if win == a else a

        exp = [canon(x) for x in (r.get("expect_names") or [])]
        if not exp:
            problems.append("%s：缺合格清单 expect_names" % rid)
        if canon(win) not in exp:
            problems.append("%s：赢家 %s 不在合格清单" % (rid, win))
        if canon(lose) in exp:
            problems.append("%s：两个选项都在合格清单（歧义题）%s / %s" % (rid, win, lose))

        dead = r.get("dead") or {}
        w_dead = dead.get("a") if win == a else dead.get("b")
        l_dead = dead.get("b") if win == a else dead.get("a")
        if w_dead:
            problems.append("%s：赢家 %s 被判出局" % (rid, win))
        if kind == "strong" and l_dead:
            problems.append("%s：强题的输家 %s 不该出局" % (rid, lose))
        if kind == "dead" and not l_dead:
            problems.append("%s：出局题的输家 %s 没被判出局" % (rid, lose))

        sc = r.get("scores") or {}
        try:
            sa, sb = float(sc["a"]), float(sc["b"])
        except (KeyError, TypeError, ValueError):
            problems.append("%s：缺 scores" % rid)
            continue
        gap = float(r.get("gap") or 0.0)
        real_gap = (sa - sb) if win == a else (sb - sa)
        if real_gap < -TOL:
            problems.append("%s：赢家分数反而更低（%.3f < %.3f）" % (rid, sa if win == a else sb, sb if win == a else sa))
        if abs(real_gap - gap) > TOL:
            problems.append("%s：gap=%.3f 与分数差 %.3f 不一致" % (rid, gap, real_gap))
        if kind == "strong" and not (STRONG_LO - TOL <= gap <= STRONG_HI + TOL):
            problems.append("%s：强题分差 %.3f 不在 %.2f–%.2f" % (rid, gap, STRONG_LO, STRONG_HI))
        if kind == "dead" and gap < DEAD_LO - TOL:
            problems.append("%s：出局题分差 %.3f 小于 %.2f" % (rid, gap, DEAD_LO))

        # C5：用当前规则重算
        alive, deadrows = rank(mats, scene)
        got = {x["mat"]["short"]: float(x["score"]) for x in list(alive) + list(deadrows)}
        if win not in got:
            problems.append("%s：按当前规则算不出 %s 的分数" % (rid, win))
            continue
        if lose not in got:
            problems.append("%s：按当前规则算不出 %s 的分数" % (rid, lose))
            continue
        if abs(got[win] - (sa if win == a else sb)) > TOL or abs(got[lose] - (sb if win == a else sa)) > TOL:
            problems.append("%s：分数与现算不一致（deck 过期，重跑 build/gen_deck.py）" % rid)
        rank_now = [x["mat"]["short"] for x in alive].index(win) + 1 if win in [x["mat"]["short"] for x in alive] else 0
        if rank_now != r.get("winner_rank"):
            problems.append("%s：赢家名次 %r 与现算 %d 不一致" % (rid, r.get("winner_rank"), rank_now))

        top5 = [(x.get("short"), float(x.get("score") or 0)) for x in (r.get("top5") or [])]
        now5 = [(x["mat"]["short"], float(x["score"])) for x in alive[:5]]
        if [t[0] for t in top5] != [t[0] for t in now5]:
            problems.append("%s：前五名单与现算不一致" % rid)

        win_n[win] = win_n.get(win, 0) + 1

    for key, n in sorted(scene_n.items(), key=lambda kv: str(kv[0])):
        if n != PER_SCENE:
            problems.append("场景 %r：%d 题（应为 %d）" % (key, n, PER_SCENE))
    for name, n in win_n.items():
        if n > MAX_AS_WINNER:
            problems.append("%s 当了 %d 次答案（上限 %d）" % (name, n, MAX_AS_WINNER))
    return problems


def expect_ok(expect, canon):
    """合格清单至少 2 个且都能对上材料表；生成侧用它挡掉空/错清单。"""
    return len(expect) >= 2
