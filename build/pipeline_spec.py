# -*- coding: utf-8 -*-
"""一句话出卡（web/server.py）与衍生程序的「后处理链」唯一规范。

为什么要有这个文件：一句话出卡不是一步，而是一条链——
    定价档位夹 → 工程门槛阶梯 → 回灌自审 → 再夹档位 → 偏置门 → 自洽回灌 → 联网核对 → 兜底
批量出题（build/new_scene_auto.py）、AI 实测评测（build/ai_cards_check.py）都是它的衍生程序。
一旦有人只改了一边（比如给 server 加了新的一步、或把门槛抄进脚本），两边的结论就会不一致，
而这类不一致在报告里看不出来。所以：

1. 后处理顺序只认这里的 CANON；build/check_pipeline.py 用 AST 比对 web/server.py 的 generate，
   顺序或步骤对不上就红（--check 会拦）。
2. 衍生程序不许自己实现 CANON 里的任何一步（apply_tier/gates/self_check/bias_gate/
   relax_forbid/soften_to_alive/normalize_card/rank…），只能：
   - 走 HTTP /api/scene 拿已经过完链的卡（new_scene_auto.py），或
   - 直接 import server 调 generate（ai_cards_check.py）。
3. 门槛阈值只住 build/gates.py 的 _line_for；「工程门槛：主维权重 …」这句理由文案也只住那里。
4. 成本上限只住 web/prompt.py 的 COST_CAP。
"""

# 三档出卡模式（generate(mode=...)）：同一句在每档下的后处理链，顺序即执行顺序。
# 模式是产品口径，但链必须在这里登记，否则「出卡链一份」的约束会被模式绕开。
COMMON = (
    "apply_tier",      # 用户选的价位档 → 成本合计夹进区间
    "gates",           # 工程门槛阶梯：权重大的维度补硬下限
)

MODES = {
    # clean 干净档：只走确定性安全网，不看任何排名结果
    "clean": (
        "structural_guard",  # 结构护栏：反向维配限制、主维过重压回
        "bias_gate",         # 优点分只给真拥有该优点且存活的材料
        "apply_tier",        # 上面两步会按比例挪权重，最后再夹一次档位区间
        "nets",              # 过度否决放宽 1 条 + 空榜 soften 到 ≥6 种 + 清落空禁项
    ),
    # auto 智能档：clean + 只在「第一名不在 expect」时补 1 轮自审
    "auto": (
        "structural_guard",
        "self_check",        # 回灌自审（1 轮，条件触发）
        "bias_gate",
        "apply_tier",        # 自审/优点分改过权重，最后夹一次档位区间
        "nets",
    ),
    # deep 全开：现状（每卡 1–2 轮自审 + 自洽回灌 + 联网核对）
    "deep": (
        "self_check",
        "apply_tier",
        "bias_gate",
        "consistency_fix",
        "research_fix",
        "nets",              # 回灌轮会整卡替换，兜底放最后（否则重写一轮又能交空榜）
    ),
}

# 旧名字：deep 档的完整链，保留给文档与外部引用
CANON = COMMON + MODES["deep"]

# generate 里允许出现的后处理步骤（三档并集），其余像步骤的调用会被判为「没登记」
KNOWN_STEPS = COMMON + tuple(dict.fromkeys(sum(MODES.values(), ())))

# 衍生程序：路径 + 取卡方式（http=走 /api/scene，server=直接 import server，research=只查词表）
DERIVED = (
    ("build/new_scene_auto.py", "http"),
    ("build/ai_cards_check.py", "server"),
    ("build/research_check.py", "research"),
)

# 衍生程序里不许出现的「自己的实现」（只能调 score/gates/preview/server 的）
FORBIDDEN_DEFS = (
    "apply_tier", "apply_gates", "anchor_gates", "bias_gate", "relax_forbid",
    "relax_over_veto", "soften_to_alive", "normalize_card", "rank", "self_check",
    "consistency_fix", "research_fix", "_line_for",
)

GATE_REASON = "工程门槛：主维权重"   # 只许出现在 build/gates.py
