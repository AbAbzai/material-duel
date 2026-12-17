# -*- coding: utf-8 -*-
"""场景卡生成：prompt 构造与返回校验（纯函数，server.py 与测试共用）。"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "materials.json")

DIM8 = ["密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性", "导热", "韧性", "疲劳寿命", "成本与可制造"]
COST_DIM = "成本"
COST_KEYS = ["材料单价", "制造性"]
MERGED = "成本与可制造"
SHOW7 = [d for d in DIM8 if d != MERGED]
# 权重固定 9 个键：成本只占一栏，栏内比例由 cost_split 决定；旧卡由 validate_card 迁移
ALL_DIMS = SHOW7 + [COST_DIM, "硬度"]
VETO_DIMS = SHOW7 + ["硬度", COST_DIM]
DEFAULT_SPLIT = {"材料单价": 0.5, "制造性": 0.5}

BIAS_CATS = ("工艺成熟度", "供应与价格", "规范强制", "装配与维护", "服役经验")
BIAS_RE = re.compile(r"^(工艺成熟度|供应与价格|规范强制|装配与维护|服役经验)[：:]")
MERIT_BONUS = {"3": 0.30, "2": 0.20, "1": 0.10}  # 优点三档加分
_env_bonus = os.environ.get("MATERIAL_MERIT_BONUS", "").strip()
if _env_bonus:
    try:
        _a, _b, _c = [float(x) for x in _env_bonus.split(",")[:3]]
        MERIT_BONUS = {"3": _a, "2": _b, "1": _c}
    except ValueError:
        pass


def _merit_tiers():
    try:
        return load_meta()[2].get("merit_tags") or {}
    except Exception:
        return {}


def merit_tags_in(why):
    """从「优点：A、B —— 依据」里解析出标签列表（只保留已知优点标签）。"""
    s = (why or "").strip()
    if s.startswith("优点："):
        s = s[len("优点："):]
    for sep in ("——", "--"):
        if sep in s:
            s = s.split(sep)[0]
            break
    tiers = _merit_tiers() or {}
    # 「可粘/复合」本身就是一个标签，不能一律按 / 拆——先认整词，认不出再拆。
    out = []
    for part in [x.strip() for x in re.split(r"[、,，]", s) if x.strip()]:
        if part in tiers:
            out.append(part)
            continue
        for q in part.split("/"):
            q = q.strip()
            if q in tiers:
                out.append(q)
    return out


def merit_want(why):
    """按标签档位累加应得加分；没有已知标签时返回 0。"""
    tiers = _merit_tiers() or {}
    total = 0.0
    for t in merit_tags_in(why):
        total += MERIT_BONUS.get(str(tiers.get(t)), 0.0)
    return round(total, 2)


def merit_tag(why):
    """从「优点：食品接触 —— 依据」里取出标签名。"""
    t = (why or "").strip()
    if not t.startswith("优点："):
        return None
    body = t[len("优点："):]
    for sep in ("——", "--", "—", "-"):
        if sep in body:
            body = body.split(sep, 1)[0]
            break
    return body.strip() or None

# 价格定位档位：约束「成本合计」权重（材料单价 + 制造性），不只是单价。
# 五档都落在 [0, 0.30] 里，每档 0.06 宽：成本可以是最重的一维，但其余八维合计至少 0.70。
# 上限 0.30 是量出来的（bench 24 例，把超过上限的成本权重压到该值、其余维按比例放大）：
# 压到 0.30 时 top1/top3/mrr 与完全不压一样（14/21、17/21、0.747），压到 0.25 掉到
# 0.715、0.20 掉到 0.709，所以 0.30 是不伤准确度的合理上限。
TIERS = {
    "入门": {"lo": 0.24, "hi": 0.30, "mid": 0.27},
    "大众": {"lo": 0.18, "hi": 0.24, "mid": 0.21},
    "中端": {"lo": 0.12, "hi": 0.18, "mid": 0.15},
    "高端": {"lo": 0.06, "hi": 0.12, "mid": 0.09},
    "奢侈": {"lo": 0.00, "hi": 0.06, "mid": 0.03},
}
TIER_ORDER = ["入门", "大众", "中端", "高端", "奢侈"]
# 兜底封顶：等于最高档的上限。五个档位区间本身已经都在 0.30 以内，这里再留一道，
# 免得以后有人把档位表改宽、成本又悄悄压过工程约束。
COST_CAP = 0.30
TIER_ALIASES = {
    "经济": "入门", "低价": "入门", "便宜": "入门", "入门级": "入门",
    "大众化": "大众", "平价": "大众", "主流": "大众",
    "中档": "中端", "中等": "中端",
    "高档": "高端", "高级": "高端", "专业": "高端",
    "豪华": "奢侈", "旗舰": "奢侈", "收藏": "奢侈", "奢侈品": "奢侈",
}


def norm_tier(value):
    """把模型给的档位归一成五档之一；认不出就返回 None（丢弃，不报错）。"""
    if not value:
        return None
    s = str(value).strip()
    if s in TIERS:
        return s
    return TIER_ALIASES.get(s)


def _cap_cost(card, source):
    """没有可识别的价格定位时，仍守住成本封顶（AI 卡），其余维按比例放大。

    以前这里直接原样返回，结果模型不写价格定位（或写了认不出的档位）就绕过了
    COST_CAP，成本权重可以停在 0.4 以上把别的维全压死。
    """
    weights = dict(card.get("weights") or {})
    if not weights:
        return card, None
    legacy = sum(float(weights.pop(k, 0) or 0) for k in ("材料单价", "制造性", MERGED))
    if legacy > 0:
        weights[COST_DIM] = float(weights.get(COST_DIM, 0) or 0) + legacy
        out0 = dict(card)
        out0["weights"] = fix_sum(weights)
        card, weights = out0, dict(out0["weights"])
    before = float(weights.get(COST_DIM, 0.0) or 0.0)
    if before <= COST_CAP:
        return card, None
    target = COST_CAP
    weights[COST_DIM] = round(target, 4)
    rest = sum(v for k, v in weights.items() if k != COST_DIM)
    if rest > 0:
        scale = max(0.0, 1.0 - target) / rest
        for k in list(weights):
            if k != COST_DIM:
                weights[k] = round(weights[k] * scale, 4)
    weights = fix_sum(weights)
    out = dict(card)
    out["weights"] = weights
    out["primary"] = max(weights, key=lambda k: weights[k])
    return out, {
        "tier": None,
        "source": source,
        "from": round(before, 4),
        "to": round(float(weights.get(COST_DIM, 0)), 4),
        "capped": True,
        "cap": COST_CAP,
        "changed": True,
    }


def apply_tier(card, tier=None, source="model"):
    """把「成本」这一栏夹进档位区间，其余维度按比例重归一。

    五档共用一套区间（手写卡与 AI 卡一致），封顶靠档位上限本身实现。
    """
    t = norm_tier(tier) or norm_tier(card.get("tier"))
    if not t:
        out = dict(card)
        if card.get("tier"):
            out["tier"] = None
        return _cap_cost(out, source)
    weights = dict(card.get("weights") or {})
    if not weights:
        return card, None
    # 防御：万一调用方跳过 validate_card，这里也把旧两栏/合并维并进「成本」
    legacy = sum(float(weights.pop(k, 0) or 0) for k in ("材料单价", "制造性", MERGED))
    if legacy > 0:
        weights[COST_DIM] = float(weights.get(COST_DIM, 0) or 0) + legacy
    if not weights:
        return card, None
    spec = TIERS[t]
    before = float(weights.get(COST_DIM, 0.0))
    missing = COST_DIM not in weights
    target = spec["mid"] if (missing or before <= 0) else min(max(before, spec["lo"]), spec["hi"])
    if target <= 0:
        target = spec["mid"]
    capped = False
    if target > COST_CAP:
        target = COST_CAP
        capped = True
    weights[COST_DIM] = round(target, 4)
    rest = sum(v for k, v in weights.items() if k != COST_DIM)
    if rest > 0:
        scale = max(0.0, 1.0 - target) / rest
        for k in list(weights):
            if k != COST_DIM:
                weights[k] = round(weights[k] * scale, 4)
    weights = fix_sum(weights)
    after = float(weights.get(COST_DIM, 0.0))
    out = dict(card)
    out["weights"] = weights
    out["tier"] = t
    out["primary"] = max(weights, key=lambda k: weights[k])
    return out, {
        "tier": t,
        "source": source,
        "from": round(before, 4),
        "to": round(after, 4),
        "capped": capped,
        "cap": COST_CAP,
        "changed": abs(after - before) > 1e-9 or missing or capped,
    }


DIM_MEANING = {
    "密度优势": "越轻越好（ρ 小）",
    "高温性能": "长期服役温度上限，不是熔点",
    "比强度/比刚度": "单位重量的强度与刚度",
    "尺寸稳定性": "热膨胀小、受载后变形小；回弹后的残余变形也归这里",
    "导热": "导热系数 λ 高，利于散热",
    "韧性": "断裂前吸收能量、抗冲击",
    "疲劳寿命": "循环载荷下的寿命",
    "成本": "只占一个权重；5 = 又便宜又好造。栏内按 cost_split 分给「材料单价」（料费）与「制造性」（工艺/良率）",
    "硬度": "1 = 很软（橡胶、石墨）；5 = 很硬（陶瓷、硬质合金）；要软/贴合时用 dir 设 -1",
}

MOCK_CARD = {
    "key": "ai-mock",
    "name": "AI 样例：盐雾环境承力件",
    "brief": "海边盐雾 + 承力，先过腐蚀与韧性门槛，再看比强度和成本。",
    "weights": {"比强度/比刚度": 0.35, "韧性": 0.2, "成本": 0.35, "疲劳寿命": 0.1},
    "cost_split": {"材料单价": 0.6, "制造性": 0.4},
    "primary": "比强度/比刚度",
    "veto": [["韧性", 2, "盐雾件拆装时不能脆断"]],
    "forbid": ["腐蚀", "氯离子腐蚀"],
    "bias": {},
    "expect": ["钛合金 TC4", "不锈钢 304", "GFRP 玻纤/环氧"],
}

MOCK_RATIONALE = [
    "先看腐蚀：海边盐雾会先把碳钢筛掉，所以把「腐蚀」「氯离子腐蚀」列进禁项。",
    "承力件要抗弯，比强度权重给到 0.35；拆装冲击要求韧性不低于「低」。",
    "量不大，成本只占一栏 0.35；料费占 6 成、工艺占 4 成，避免贵材料被一票压死。",
]


def load_meta(path=DATA):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    shorts = [m["short"] for m in data["materials"]]
    tags = []
    for m in data["materials"]:
        for f in m["fails"]:
            mode = f[0]
            if mode not in tags:
                tags.append(mode)
    return shorts, tags, data


def group_text(meta):
    """把标签按「大类 → 小类（成员）」排成文本，让模型能找到生僻标签。"""
    subs = meta.get("sub_tags") or {}
    sub_class = meta.get("sub_class") or {}
    classes = meta.get("classes") or []
    lines = []
    for cls in classes:
        parts = []
        for sub, members in subs.items():
            if sub_class.get(sub) != cls:
                continue
            parts.append("%s（%s）" % (sub, "、".join(members)))
        lines.append("%s：%s" % (cls, "；".join(parts)))
    return "\n".join(lines)


_TAG_META = None


def _tag_meta():
    global _TAG_META
    if _TAG_META is None:
        _TAG_META = load_meta()[2]
    return _TAG_META


def build_messages(text, shorts, tags, meta=None, hint=None):
    """hint = 联网检索到的该工况常用材料（短名），作为参考线索塞进用户消息，不是结论。"""
    dims_text = "\n".join("- %s：%s" % (d, DIM_MEANING[d]) for d in ALL_DIMS)
    count = len(ALL_DIMS)
    tags_text = group_text(meta) if meta else "、".join(tags)
    if meta and meta.get("materials"):
        mat_text = "、".join(
            "%s（优点：%s；属性：%s）" % (m["short"], "/".join(m.get("merits") or []) or "—",
                                       "/".join(m.get("props") or []) or "—")
            for m in meta["materials"])
    else:
        mat_text = "、".join(shorts)
    prop_prefix = (meta or {}).get("prop_prefix") or "属性:"
    prop_tags = (meta or {}).get("prop_tags") or []
    prop_text = "、".join(prop_prefix + t for t in prop_tags)
    system = (
        "你是「材料斗蛐蛐」的场景规则编译器。用户会用一句人话描述工况，"
        "你要把它编译成一张可执行的规则卡，供确定性引擎算分。\n\n"
        "权重只能用下面这 %d 个键（共 %d 个）：\n%s\n\n"
        "成本只占一个权重键「成本」；栏内怎么分由你判断，写进 cost_split："
        "材料单价（料费：原料贵、用量大就高）与制造性（工艺：形状复杂、良率低、要 CNC/焊接/涂层就高），两项和为 1。"
        "不要写「材料单价」「制造性」作为权重键，也不要用「成本与可制造」这种合并键。\n\n"
        "允许的失效标签（forbid 只能取这些）：%s\n"
        "易混标签的含义：高温氧化＝干热空气里的氧化（>400 °C）；长期氧化＝常温长期氧化/老化；"
        "腐蚀＝水或化学介质造成的腐蚀；氯离子腐蚀＝含氯离子水（如海水、盐水）的点蚀——"
        "只有明确出现海水/盐水/泳池/除冰盐时才用，普通自来水、饮用水、沸水一律只用「腐蚀」。\n\n"
        "属性标签（中性的客观事实，不是失效，卡里必须带前缀）：%s。"
        "要用「排除法」要求某种属性时，禁掉材料「不具有」该属性的那些值（例如要求绝缘 → 属性:导电、属性:半导体；"
        "要求透光 → 属性:不透明、属性:半透明；要求无磁 → 属性:铁磁、属性:弱磁）。"
        "如果场景的**核心功能相必须**是某种功能材料（压电、软磁、永磁、热电、形状记忆、光电），"
        "直接写 require（例如 \"require\": [\"属性:压电\"]，最多 2 条）：没有该属性的材料直接出局，"
        "这比在权重里堆力学指标可靠得多。普通结构场景不要写 require；同一个属性不能既写 forbid 又写 require。"
        "属性禁项与失效标签合计最多 4 条。\n\n"
        "可选材料（括号里是该材料真实拥有的优点标签；bias 的键只能取这些）：%s\n\n"
        "输出要求：只输出一个 JSON 对象，不要解释文字、不要代码围栏。结构：\n"
        '{"card": {"name": "≤30字", "brief": "≤200字，这个场景的约束", "tier": "入门|大众|中端|高端|奢侈", '
        '"weights": {"维度": 数值}, "cost_split": {"材料单价": 0.6, "制造性": 0.4}, '
        '"primary": "权重最大的维度", "dir": {"反向维度": -1}, '
        '"veto": [["维度", "min"或"max", 1-5整数, "≤120字理由"]], "forbid": ["标签"], '
        '"require": ["属性:压电"], "bias": {}, '
        '"expect": ["材料名", "2–4 个，必须取自上面的材料清单"], "rationale": ["3-5 句，每句≤160字，说明为什么这样定"]}\n\n'
        "硬约束：\n"
        "1. weights 的键只能取上面九个维度（%s）；不要新增维度（例如不要把「腐蚀」当维度）；"
        "数值非负，至少一维 > 0，和为 1。\n"
        "2. primary 必须是 weights 里的键，且是最大项。\n"
        "3. veto 针对九维（含成本）；档位 1=很低 … 5=很高。方向二选一：\"min\"＝低于该档出局，\"max\"＝高于该档出局。"
        "软/贴身的场景用 max（例如硬度过高就不贴身），承力/耐热的场景用 min。描述不足以定线时宁可不设。\n"
        "4. forbid 只能取上面列出的失效标签、小类或属性标签（属性必须带「属性:」前缀，值取自属性清单），最多 4 个。"
        "require 是可选的（最多 2 条），只能写属性标签，含义是「必须同时具备」，与 forbid 不许重复。\n"
        "5. bias 是优点加分：凡是该材料真实拥有、且与本场景相关的优点都列上（2–3 条），材料个数不限。"
        "格式 {\"材料短名\": [加分, \"优点：A、B —— 事实依据\"]}，加分等于各标签档位之和（0.30/0.20/0.10），单个材料 ≤0.80；"
        "优点标签只能从「食品接触、生物相容、阻燃、可修磨、可焊、可粘/复合、绝缘、导热界面、透明、自润滑、低磁、可回收、低挥发、供应稳定、牌号齐全、轻量化集成、免维护」里选，且该材料确实有。"
        "加分是软偏好，不需要考虑与相邻名次的分差；依据 ≤90 字、必须是具体事实，没有就留空对象。\n"
        "6. 不要输出材料排名或分数——那是引擎的事。\n"
        "7. dir 只给需要「越低越好」的维度（键必须在 weights 里，值只能是 -1；不写就是越高越好）。"
        "保温、隔热、绝缘这类场景必须把「导热」设为 -1。\n"
        "8. forbid 只写与场景环境直接相关的失效，用标签库原词：水/潮湿/户外 → 「腐蚀」（必要时再加更窄的）；"
        "干热 >400 °C → 「高温氧化」；常温贮存老化 → 「长期氧化」；不要把高温干热的标签用在常温或水环境里。"
        "不确定就少写（最多 3 个），别因为材料的通用短板误伤它。\n"
        "8.1 禁项可以写具体标签，也可以写小类（括号前那个词），但**不要写大类**（如「化学腐蚀」这种范围太大，会被拒绝）。\n"
        "8.2 食品接触、餐具、婴儿用品、医疗器械、饮用水 → 必须禁「析出与毒性」小类"
        "（游离酚、砷毒、铍毒这类析出/毒性不是九维能扣掉的）；不要顺手禁整个「健康与安全」。\n"
        "9. 隐含约束要主动补：热水/沸水/蒸汽/食品接触 → 高温性能至少 0.15（聚烯烃、PC 长期 100 °C 会软化或析出，"
        "不要因为它们便宜、导热低就让它们拿第一）；反复承力/拆装 → 韧性与疲劳各给权重；"
        "保温/隔热 → 导热设 -1 且可在 brief 里写明判据是「低导热」。\n"
        "10. 软/手感/密封贴合（内胆、耳塞、密封圈）→ 权重里必须含「硬度」且 ≥0.15，并设 dir -1，越软分越高；"
        "耐磨、抗刮、抗压痕 → 硬度正向，但同时看韧性，硬而脆要加否决。漏了硬度会被服务端强制补 0.2，视为不合格输出。\n"
        "11. 服装/纺织/贴身穿着（T 恤、内衣、袜子、床品、口罩）→ 必须给 [\"硬度\", \"max\", 2, 理由]，"
        "把金属、陶瓷、玻璃整类排除；硬度权重 ≥0.2 且 dir -1；不要给金属类材料任何 +1 修正。\n"
        "12. 出现「回弹 / 弹性 / 不塑性变形 / 不能弯坏」→ 必须评估「尺寸稳定性」或「比刚度」（给权重，或在 brief 写明为何不用）；"
        "若用户要求弹性应变 ≥1%%（如 3%% 应变完全回弹），在 brief 末尾加一句「材料池缺弹性极限维，此需求按近似维度评估」。\n"
        "13. 必须判一个价格定位 tier（入门/大众/中端/高端/奢侈），并让「成本」这一个权重落在区间："
        "入门 0.24–0.30、大众 0.18–0.24、中端 0.12–0.18、高端 0.06–0.12、奢侈 ≤0.06"
        "（成本最重也只能到 0.30，其余八维合计至少 0.70）。"
        "9.9 包邮、一次性耗材、快递包装 → 入门；家电、普通工业件 → 大众；专业设备 → 中端/高端；"
        "万元级、奢侈品、航天/医疗 → 高端/奢侈。服务端会按 tier 夹取单价权重，写错区间会被改并记录。\n"
        "14. 权重集中：权重里 ≥0.15 的维度最多 3 个，其余 ≤0.10。摊平的权重说明场景没想清楚，"
        "请在 brief 里收窄工况，而不是把 9 个维度都摊一点。\n"
        "15. 先门槛后权重：先写 1–2 条 veto，再分配权重。veto 要挡在「真实工程门槛」上，不是及格线——"
        "承力、耐磨、耐热、耐压的场景通常用 4/5 档做下限；用 2/3 档会把明显不合格的替代品放进来。"
        "纯偏好型场景（便宜、好看）可以不设 veto，但要在 rationale 里说明为什么没有硬门槛。\n"
        "16. 承力/受载/传动/刃口：比强度、硬度、韧性里至少一维权重 ≥0.3，并对该维设 min 4 的否决；"
        "只写「韧性 min 2」不算设了门槛。同时给出你预期第一名是谁、它的该维档位是多少，写进 rationale。\n"
    ) % (count, count, dims_text, tags_text, prop_text, mat_text, "、".join(ALL_DIMS))
    example = (
        "示例（折叠屏铰链）：{\"card\": {\"name\": \"折叠屏铰链\", \"brief\": \"几毫米厚的受力件，开合次数高。\", "
        "\"tier\": \"高端\", "
        "\"weights\": {\"比强度/比刚度\": 0.3, \"疲劳寿命\": 0.3, \"韧性\": 0.2, \"尺寸稳定性\": 0.1, "
        "\"成本\": 0.10}, \"cost_split\": {\"材料单价\": 0.5, \"制造性\": 0.5}, "
        "\"primary\": \"比强度/比刚度\", "
        "\"veto\": [[\"韧性\", \"min\", 2, \"跌落与误操作下不能脆断\"]], "
        "\"forbid\": [\"热震开裂\", \"脆断无预警\"], \"bias\": {}, "
        "\"expect\": [\"钛合金 TC4\", \"不锈钢 304\", \"中碳钢 45\"]}, \"rationale\": [\"件小壁薄，比强度和疲劳各 0.3。\", "
        "\"开合次数高，疲劳是寿命判据。\", \"尺寸稳定性给 0.1，兼顾间隙。\"]}"
    )
    example += (
        "\n\n优点修正示例（只有材料真有的优点才写；没有就留 {}）："
        "\"bias\": {\"中碳钢 45\": [0.20, \"优点：牌号齐全 —— 各规格现货，交期稳\"]}"
    )
    example += (
        "\n\n示例（汽车刹车踏板）：{\"card\": {\"name\": \"刹车踏板\", \"brief\": \"安全件，任何工况不得踩断，兼顾轻量化。\", "
        "\"tier\": \"中端\", \"weights\": {\"韧性\": 0.28, \"疲劳寿命\": 0.22, \"比强度/比刚度\": 0.18, "
        "\"尺寸稳定性\": 0.10, \"成本\": 0.17, \"硬度\": 0.05}, "
        "\"cost_split\": {\"材料单价\": 0.7, \"制造性\": 0.3}, "
        "\"primary\": \"韧性\", \"veto\": [[\"韧性\", \"min\", 3, \"踩断即事故\"], [\"疲劳寿命\", \"min\", 3, \"往复踩踏\"]], "
        "\"forbid\": [\"脆断无预警\"], \"bias\": {}, \"expect\": [\"中碳钢 45\", \"钛合金 TC4\", \"铝合金 6061\"]}, "
        "\"rationale\": [\"安全件先卡韧性与疲劳，权重合计 0.5。\", \"预期第一是中碳钢 45（韧性高、疲劳高），"
        "若第一名韧性档位 < 4 说明门槛太松。\"]}"
    )
    example += (
        "\n\n示例（冷冲压模具刃口）：{\"card\": {\"name\": \"模具刃口\", \"brief\": \"反复冲裁，磨粒磨损与崩刃是主失效。\", "
        "\"tier\": \"中端\", \"weights\": {\"硬度\": 0.40, \"韧性\": 0.20, \"疲劳寿命\": 0.15, "
        "\"尺寸稳定性\": 0.10, \"成本\": 0.15}, "
        "\"cost_split\": {\"材料单价\": 0.4, \"制造性\": 0.6}, "
        "\"primary\": \"硬度\", \"veto\": [[\"硬度\", \"min\", 5, \"刃口硬度不足会快速磨损\"], "
        "[\"韧性\", \"min\", 3, \"冲击下崩刃\"]], \"forbid\": [\"脆断无预警\", \"难加工\"], \"bias\": {}, "
        "\"expect\": [\"冷作模具钢 Cr12MoV\", \"氮化硅陶瓷 Si₃N₄\"]}, "
        "\"rationale\": [\"硬度给 0.40 并设 min 5：4 档的钢和塑料都能过，等于没设门槛。\", "
        "\"韧性 min 3 兜住崩刃，避免纯硬度导向选到陶瓷。\"]}"
    )
    user = "场景描述：%s\n\n%s" % (text.strip(), example)
    if hint:
        user = ("场景描述：%s\n\n联网检索到的这类工况常用材料（参考，不是结论）：%s\n"
                "expect 优先从中挑；物理约束优先于检索结果，明确不用其中某个时在 rationale 里说明理由。\n\n%s"
                % (text.strip(), "、".join(list(hint)[:8]), example))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _num(v):
    if isinstance(v, bool):
        raise ValueError("数值不能是布尔")
    v = float(v)
    if v != v or v < 0:
        raise ValueError("权重必须是非负数")
    return v


def _expect_list(value, shorts):
    """把 expect 归一成材料名数组：列表优先；散文按长名优先扫描兜底。"""
    names = []
    if isinstance(value, list):
        for x in value:
            t = _text(x, 30, "预期材料")
            if t in shorts and t not in names:
                names.append(t)
    else:
        rest = _text(value, 400, "预期")
        for s in sorted(shorts, key=len, reverse=True):
            if s in rest:
                names.append(s)
                rest = rest.replace(s, "")
    return names[:4]


def _text(v, limit, label):
    if v is None:
        return ""
    if not isinstance(v, str):
        raise ValueError("%s必须是文本" % label)
    s = v.strip()
    if len(s) > limit:
        raise ValueError("%s太长（最多 %d 字）" % (label, limit))
    return s


def fix_sum(weights):
    total = round(sum(weights.values()), 4)
    diff = round(1 - total, 4)
    if diff:
        top = max(weights, key=lambda k: weights[k])
        weights[top] = round(weights[top] + diff, 4)
    return weights


def validate_card(obj, shorts, tags):
    if not isinstance(obj, dict):
        raise ValueError("规则卡必须是对象")
    name = _text(obj.get("name"), 30, "名字")
    if not name:
        raise ValueError("名字不能为空")

    raw = obj.get("weights")
    if not isinstance(raw, dict) or not raw:
        raise ValueError("权重必须是对象且非空")
    weights = {}
    extra = 0.0
    for k, v in raw.items():
        if k == MERGED:
            extra += _num(v)
            continue
        if k in COST_KEYS:
            continue
        if k not in ALL_DIMS:
            continue  # 模型偶尔多编维度（如「腐蚀」），丢弃而不是整卡作废
        weights[k] = weights.get(k, 0.0) + _num(v)
    pp = _num(raw["材料单价"]) if "材料单价" in raw else 0.0
    mm = _num(raw["制造性"]) if "制造性" in raw else 0.0
    derived = None
    if pp + mm > 0:
        derived = {"材料单价": pp / (pp + mm), "制造性": mm / (pp + mm)}
    if extra + pp + mm > 0:
        weights[COST_DIM] = weights.get(COST_DIM, 0.0) + extra + pp + mm
    if not weights:
        raise ValueError("权重里没有合法维度")
    if not sum(weights.values()) > 0:
        raise ValueError("权重全为 0")
    total = sum(weights.values())
    weights = {k: round(v / total, 3) for k, v in weights.items()}
    weights = fix_sum(weights)

    split = dict(derived or DEFAULT_SPLIT)
    raw_split = obj.get("cost_split")
    if isinstance(raw_split, dict):
        try:
            a = float(raw_split.get("材料单价", 0))
            b = float(raw_split.get("制造性", 0))
        except (TypeError, ValueError):
            a = b = -1
        if a >= 0 and b >= 0 and a + b > 0:
            split = {"材料单价": a / (a + b), "制造性": b / (a + b)}

    primary = obj.get("primary") or max(weights, key=lambda k: weights[k])
    if primary in COST_KEYS or primary == MERGED:
        primary = COST_DIM
    if primary not in weights:
        raise ValueError("主维度必须在权重里：%s" % primary)

    veto = []
    for item in obj.get("veto") or []:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            raise ValueError("否决项格式应为 [维度, 档位, 理由] 或 [维度, min/max, 档位, 理由]")
        if len(item) >= 4:
            dim, mode, line, reason = item[0], item[1], item[2], item[3]
            if mode not in ("min", "max"):
                raise ValueError("否决方向只能是 min 或 max：%s" % dim)
        else:
            dim, mode, line, reason = item[0], "min", item[1], item[2]
        if dim in COST_KEYS or dim == MERGED:
            continue  # 旧卡的成本否决：合并后语义对不上，丢弃
        if dim not in VETO_DIMS:
            continue  # 否决维度只能取九维，多出来的直接忽略
        if isinstance(line, bool) or not isinstance(line, int) or not 1 <= line <= 5:
            raise ValueError("否决档位必须是 1–5：%s" % dim)
        entry = [dim, line, _text(reason, 120, "否决理由") or "（手动设定）"]
        if mode == "max":
            entry = [dim, "max", line, _text(reason, 120, "否决理由") or "（手动设定）"]
        veto.append(entry)

    meta = _tag_meta()
    subs = meta.get("sub_tags") or {}
    classes = meta.get("classes") or []
    prop_prefix = meta.get("prop_prefix") or "属性:"
    prop_tags = set(meta.get("prop_tags") or [])
    forbid = []
    for t in obj.get("forbid") or []:
        if t in classes:
            raise ValueError("大类不能作为禁项：%s（请改小类或具体标签）" % t)
        if t.startswith(prop_prefix):
            if t[len(prop_prefix):] not in prop_tags:
                raise ValueError("未知属性标签：%s（值只能取属性清单）" % t)
        elif t not in tags and t not in subs:
            raise ValueError("未知禁项标签或小类：%s" % t)
        if t not in forbid:
            forbid.append(t)

    # 「必须有」：只认属性标签（带前缀），且不许和禁项写同一个值（否则没有材料可选）
    require = []
    for t in obj.get("require") or []:
        if not isinstance(t, str) or not t.startswith(prop_prefix):
            raise ValueError("必须有只能写属性标签，且要带「%s」前缀：%s" % (prop_prefix, t))
        if t[len(prop_prefix):] not in prop_tags:
            raise ValueError("未知属性标签：%s（值只能取属性清单）" % t)
        if t in forbid:
            raise ValueError("同一属性不能既禁项又必须有：%s" % t)
        if t not in require:
            require.append(t)
    if len(require) > 2:
        raise ValueError("必须有最多 2 条：%s" % "、".join(require))

    dir_map = {}
    for raw_dim, v in (obj.get("dir") or {}).items():
        dim = COST_DIM if raw_dim in COST_KEYS or raw_dim == MERGED else raw_dim
        if dim not in ALL_DIMS:
            raise ValueError("方向里的维度不对：%s" % raw_dim)
        if dim not in weights:
            raise ValueError("方向里的维度不在权重里：%s" % raw_dim)
        if isinstance(v, bool) or v not in (-1, 1):
            raise ValueError("方向只能是 +1 或 -1：%s" % raw_dim)
        if v == -1:
            dir_map[dim] = -1

    bias = {}
    for short, pair in (obj.get("bias") or {}).items():
        if short not in shorts:
            raise ValueError("修正里的材料不存在：%s" % short)
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            raise ValueError("修正格式应为 [加分, \"优点：标签 —— 依据\"]")
        v = pair[0]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("修正加分必须是数值")
        v = round(float(v), 2)
        if not (0.05 < v < 0.85):
            raise ValueError("单个材料的优点加分应在 0.10–0.80（按标签档位之和）")
        why = _text(pair[1], 120, "修正理由")
        if not why.startswith("优点："):
            raise ValueError("修正理由必须以「优点：」开头")
        bias[short] = [v, why]

    return {
        "v": 1,
        "key": _text(obj.get("key"), 60, "key") or "ai-custom",
        "name": name,
        "brief": _text(obj.get("brief"), 200, "场景说明"),
        "tier": norm_tier(obj.get("tier")),
        "weights": weights,
        "primary": primary,
        "veto": veto,
        "forbid": forbid,
        "require": require,
        "bias": bias,
        "dir": dir_map,
        "cost_split": split,
        "expect": _expect_list(obj.get("expect"), shorts),
    }


def _loads_loose(s):
    """常见畸形 JSON 的救法：二次转义、智能引号、尾随逗号。"""
    fixed = s.replace('\\"', '"').replace("“", '"').replace("”", '"')
    fixed = re.sub(r",\s*([}\]])", r"\1", fixed)
    variants = [s, s.replace('\\"', '"'), fixed]
    last = None
    for v in variants:
        try:
            return json.loads(v)
        except ValueError as err:
            last = err
    raise last


def extract_json(text):
    if not isinstance(text, str):
        raise ValueError("模型返回为空")
    s = text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        if s.lower().startswith("json"):
            s = s[4:]
        s = s.strip()
    try:
        out = json.loads(s)
        return extract_json(out) if isinstance(out, str) else out
    except ValueError:
        pass
    start, end = s.find("{"), s.rfind("}")
    if start < 0:
        raise ValueError("模型返回里没有 JSON")
    # 模型常见毛病：JSON 后面又贴一段解释（里面可能还带花括号），或者连着两个对象。
    # 先按「一个完整对象」截取（raw_decode 只吃第一个对象），再退回「截到最后一个括号」。
    try:
        out, _pos = json.JSONDecoder().raw_decode(s[start:])
        return extract_json(out) if isinstance(out, str) else out
    except ValueError:
        pass
    if end > start:
        out = _loads_loose(s[start:end + 1])
        return extract_json(out) if isinstance(out, str) else out
    raise ValueError("模型返回里没有 JSON")


def _drop_unknown_forbid(obj, tags):
    """模型偶尔把维度名当禁项（例如把「疲劳」写进 forbid），会把整张卡判非法。

    模型输出路径上把「既不是标签也不是小类」的词丢掉，并记进 audit；
    大类不丢——那属于明确的意图错误，交给 validate_card 报原文案。
    手写卡 / bench 卡不走这里，仍然严格。
    """
    out = dict(obj)
    meta = _tag_meta()
    subs = meta.get("sub_tags") or {}
    classes = set(meta.get("classes") or [])
    prop_prefix = meta.get("prop_prefix") or "属性:"
    prop_tags = set(meta.get("prop_tags") or [])
    kept, dropped = [], []
    for t in out.get("forbid") or []:
        if not isinstance(t, str):
            dropped.append(str(t))
            continue
        if t.startswith(prop_prefix):
            if t[len(prop_prefix):] in prop_tags and t not in kept:
                kept.append(t)
            elif t[len(prop_prefix):] not in prop_tags:
                dropped.append(t)
            continue
        if t in classes or t in tags or t in subs:
            if t not in kept:
                kept.append(t)
        else:
            dropped.append(t)
    # 「必须有」同样只认合法属性；非法值丢掉（记进 audit），别整卡作废
    req_kept, req_dropped = [], []
    for t in out.get("require") or []:
        if isinstance(t, str) and t.startswith(prop_prefix):
            if t[len(prop_prefix):] in prop_tags and t not in req_kept:
                req_kept.append(t)
            elif t[len(prop_prefix):] not in prop_tags:
                req_dropped.append(t)
        else:
            req_dropped.append(str(t))
    # 同一属性既禁又必须 = 没有材料可选：必须有是更强的意图，删掉禁项那条
    clash = [t for t in kept if t in req_kept]
    if clash:
        kept = [t for t in kept if t not in req_kept]
    if "require" in out:
        if req_kept:
            out["require"] = req_kept
        else:
            out.pop("require", None)
    if dropped or clash:
        out["forbid"] = kept
    extra = {}
    if req_dropped:
        extra["dropped_require"] = req_dropped
    if clash:
        extra["require_conflicts"] = clash
    return out, dropped, extra


def parse_reply(content, shorts, tags):
    data = extract_json(content)
    if not isinstance(data, dict):
        raise ValueError("模型返回的 JSON 不是对象")
    card_raw = data.get("card", data)
    dropped = []
    extra = {}
    if isinstance(card_raw, dict):
        card_raw, dropped, extra = _drop_unknown_forbid(card_raw, tags)
    card = validate_card(card_raw, shorts, tags)
    audit = card.setdefault("audit", {})
    if dropped:
        audit["dropped_forbid"] = dropped
    audit.update(extra)
    rationale = []
    for item in (data.get("rationale") or [])[:5]:
        text = _text(item, 160, "理由")
        if text:
            rationale.append(text)
    return card, rationale


def mock_reply(kind="ok"):
    if kind == "double":
        return json.dumps(mock_reply("ok"), ensure_ascii=False)
    if kind == "bad":
        return "这不是 JSON，模型跑偏了。"
    if kind == "missing":
        return json.dumps({"card": {"brief": "缺名字"}, "rationale": []}, ensure_ascii=False)
    return json.dumps({"card": MOCK_CARD, "rationale": MOCK_RATIONALE}, ensure_ascii=False)


AUDIT_MOCK = {
    "veto_add": [["硬度", "max", 2, "前五里的硬质材料不适合该场景（mock 自审）"]],
    "forbid_add": [],
    "weights": {},
    "dir": {},
    "reason": "mock 自审：前五含硬质材料，补一条硬度上限否决。",
}


def mock_audit():
    return json.dumps(AUDIT_MOCK, ensure_ascii=False)


def _grade_name(v):
    return {5: "很高", 4: "高", 3: "中", 2: "低", 1: "很低"}.get(v, str(v))


def _cand_text(rows):
    """列出候选材料及其可用优点（不带分差，优点只是软加分）。"""
    tiers = {}
    try:
        tiers = load_meta()[2].get("merit_tags") or {}
    except Exception:
        pass
    out = []
    for r in rows:
        mat = r.get("mat") or {}
        merits = [t for t in (mat.get("merits") or []) if tiers.get(t)]
        if not merits:
            continue
        opts = "、".join("%s(%.2f)" % (t, MERIT_BONUS.get(str(tiers[t]), 0)) for t in merits)
        out.append("- %s：%.2f 分；可用优点：%s" % (mat.get("short"), r["score"], opts))
    if not out:
        return "候选材料：无（前五都没有优点标签）"
    return "候选材料（可加优点修正：列出该材料的全部优点，单材料 ≤0.80，材料个数不限）：\n" + "\n".join(out)


def build_audit_messages(text, card, rows, meta, tags, flags=None):
    """结果回灌自审：把引擎算出的前几名交给模型挑物理荒谬项。"""
    lines = []
    for r in rows:
        dims = "，".join("%s %s（权重 %.2f）" % (d, _grade_name(v), w) for d, v, w in r["key_dims"])
        lines.append("- %s：%.2f 分；%s" % (r["short"], r["score"], dims))
    veto_desc = []
    for item in card.get("veto") or []:
        if len(item) >= 4:
            veto_desc.append("%s %s %d" % (item[0], item[1], item[2]))
        else:
            veto_desc.append("%s min %s" % (item[0], item[1]))
    system = (
        "你是材料选型的复核人。引擎已经按规则卡算过一遍排名，你的任务只有一件："
        "判断前几名里有没有物理上明显荒谬的组合（例如贴身衣物出现金属、绝缘场景出现铜铝、"
        "高温场景出现塑料、承力件出现玻璃），并给出最小的修补。\n\n"
        "如果 user 里给了「体检结论」，那些是程序算出来的确定性信号（不是猜的），优先按它们改。\n\n"
        "你能改的只有五样：否决 veto_add、禁项 forbid_add、已存在维度的权重 weights、方向 dir、"
        "以及「优点加分」bias_add——只能给 user 列出的候选材料加分，且标签必须真在该材料上。"
        "不能删材料、不能新增维度、不能改场景本身。\n\n"
        "输出一个 JSON 对象：\n"
        '{"veto_add": [["维度","min"或"max",1-5整数,"≤120字理由"]], '
        '"forbid_add": ["标签"], "weights": {"已有维度": 数值}, "dir": {"已有维度": 1 或 -1}, '
        '"bias_add": {"材料短名": [0.10 或 0.20 或 0.30, "优点：标签 —— 事实依据"]}, '
        '"reason": "≤200字，指出哪几条荒谬、为什么"}\n\n'
        "硬约束：veto_add 最多 2 条，档位 1–5；weights 只能改卡里已经有的键，数值 >0；"
        "dir 只能对已有维度；bias_add 条数不限（只给真实拥有该优点的材料），加分必须与标签档位一致（3 档 0.30 / 2 档 0.20 / 1 档 0.10），"
        "依据 ≤60 字；forbid_add 只能取给定标签。\n"
        "bias_add 的处理原则：user 会列出候选材料与它们可用的优点标签。候选非空时，"
        "给出至少一条合法 bias_add，或在 reason 里说明这些优点与本场景无关；候选为空则 bias_add 必须是 {}。"
        "如果前五都合理，veto_add 给空数组并在 reason 里写「前五合理」。"
    )
    user = (
        "场景原话：%s\n\n"
        "当前规则卡：权重 %s；方向 %s；否决 %s；禁项 %s\n\n"
        "引擎排名（前 %d，共 %d 个存活、%d 个出局）：\n%s\n\n"
        "可用失效标签：%s\n\n%s"
        % (text, json.dumps(card.get("weights"), ensure_ascii=False),
           json.dumps(card.get("dir") or {}, ensure_ascii=False),
           "；".join(veto_desc) or "无",
           "、".join(card.get("forbid") or []) or "无",
           len(rows), meta.get("alive", 0), meta.get("dead", 0),
           "\n".join(lines), "、".join(tags), _cand_text(rows))
    )
    if flags:
        user += "\n\n体检结论（程序算出，必须逐条处理）：\n" + "\n".join(
            "- [%s] %s" % (f["code"], f["text"]) for f in flags)
        user += (
            "\n处理要求：light_double 就把密度与比强度里较小的那项压到 0.15 以下；"
            "top_weak 就给该维加一条下限否决；expect_miss 就修权重与否决让预期至少命中一个；"
            "over_veto / category_wipe / veto_cost 先看被否掉的名单里有没有本场唯一合格项，"
            "只把杀得最多的那条否决放宽一档（min 4→3 或 max 2→3），不要整条删除；"
            "dominant 把该维压到 0.35 以下，差额分给能把第 1 与第 2 名拉开的那一维；"
            "rank_fragile 说明排序不稳，缩小领先维权重或给落后者补一条有依据的下限否决。")
    diff = None
    try:
        import preview as _pv
        diff = _pv.top2_diff(card)
    except Exception:
        diff = None
    if diff:
        pairs = "；".join("%s 第1名 %.3f / 第2名 %.3f" % (d, a, b) for d, a, b in diff["pairs"])
        user += ("\n\n分数构成（差最大的三维）：%s vs %s —— %s。"
                 "若第 1 名靠一个本不该主导的维赢，就改它。"
                 % (diff["a"], diff["b"], pairs))
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_patch(content):
    data = extract_json(content)
    if not isinstance(data, dict):
        raise ValueError("自审返回的不是对象")
    return {
        "veto_add": data.get("veto_add") or [],
        "forbid_add": data.get("forbid_add") or [],
        "weights": data.get("weights") or {},
        "dir": data.get("dir") or {},
        "bias_add": data.get("bias_add") or {},
        "reason": _text(data.get("reason"), 200, "自审理由") if data.get("reason") else "",
    }


def apply_patch(card, patch, tags):
    """只增不减：非法项丢弃，权重重新归一，主维度取最大权重。"""
    out = json.loads(json.dumps(card))
    applied = []

    weights = dict(out.get("weights") or {})
    for k, v in (patch.get("weights") or {}).items():
        if k not in weights:
            continue
        try:
            val = float(v)
        except (TypeError, ValueError):
            continue
        if val > 0:
            weights[k] = val
    total = sum(weights.values())
    if total > 0:
        out["weights"] = fix_sum({k: round(v / total, 4) for k, v in weights.items()})
        out["primary"] = max(out["weights"], key=lambda k: out["weights"][k])
        if abs(total - 1) > 1e-9:
            applied.append("权重重排")

    dirs = dict(out.get("dir") or {})
    for k, v in (patch.get("dir") or {}).items():
        if k in out["weights"] and v in (-1, 1):
            dirs[k] = v
    if dirs:
        out["dir"] = dirs

    bias = dict(out.get("bias") or {})
    try:
        allowed = set(load_meta()[0])
    except Exception:
        allowed = set()
    for short, pair in (patch.get("bias_add") or {}).items():
        if short not in allowed or not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        v, why = pair[0], pair[1]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not isinstance(why, str):
            continue
        v = round(float(v), 2)
        if not (0.05 < v < 0.85):
            continue
        # 容错：模型有时只写标签名或「标签 —— 依据」，这里补齐前缀并按档位纠正加分
        why = why.strip()
        if not why.startswith("优点："):
            why = "优点：" + why
        want = merit_want(why)
        if want <= 0:
            continue
        v = min(want, 0.80)
        if len(why) > 90:
            continue
        bias[short] = [v, why]
    if bias:
        out["bias"] = bias
        applied.append("优点修正 %d 条" % len(bias))

    veto = list(out.get("veto") or [])
    for item in (patch.get("veto_add") or [])[:2]:
        if not isinstance(item, (list, tuple)):
            continue
        if len(item) >= 4:
            dim, mode, line, reason = item[0], item[1], item[2], item[3]
        elif len(item) == 3:
            dim, mode, line, reason = item[0], "min", item[1], item[2]
        else:
            continue
        if dim not in VETO_DIMS or mode not in ("min", "max"):
            continue
        if isinstance(line, bool) or not isinstance(line, int) or not 1 <= line <= 5:
            continue
        text = _text(reason, 120, "否决理由") or "（自审设定）"
        entry = [dim, line, text] if mode == "min" else [dim, "max", line, text]
        if any(v[0] == dim and (len(v) >= 4) == (mode == "max") for v in veto):
            continue
        veto.append(entry)
        applied.append("%s %s %s" % (dim, mode, line))
    out["veto"] = veto[:4]

    forbid = list(out.get("forbid") or [])
    for t in (patch.get("forbid_add") or [])[:2]:
        if t in tags and t not in forbid:
            forbid.append(t)
            applied.append("禁项 " + t)
    out["forbid"] = forbid[:4]

    out["audit"] = {"applied": applied, "reason": patch.get("reason", "")}
    return out


def structural_guard(card):
    """确定性兜底：反向权重 ≥0.2 必须有上限否决，≥0.3 收紧到 2 档。

    已有更松的 max（例如模型写 4）会被收紧；不依赖任何场景词。
    """
    out = json.loads(json.dumps(card))
    veto = list(out.get("veto") or [])
    added = []
    loose = 0
    # 单一维权重 >0.45 时压到 0.40，差额按比例分给其余维，避免一维定结果
    weights = dict(out.get("weights") or {})
    if len(weights) >= 4:
        for dim, x in list(weights.items()):
            if x > 0.45 + 1e-9:
                excess = x - 0.40
                others = {k: v for k, v in weights.items() if k != dim and v > 0}
                base = sum(others.values())
                weights[dim] = 0.40
                if base > 0:
                    for k in others:
                        weights[k] = others[k] + excess * others[k] / base
                added.append("%s 权重 %.2f→0.40" % (dim, x))
        if added:
            out["weights"] = {k: round(v, 4) for k, v in weights.items()}
    for dim, w in (out.get("weights") or {}).items():
        if w < 0.2 or (out.get("dir") or {}).get(dim) != -1:
            continue
        cap = 2 if w >= 0.3 else 3
        idx = next((i for i, v in enumerate(veto)
                    if v[0] == dim and len(v) >= 4 and v[1] == "max"), None)
        if idx is not None:
            line = veto[idx][2]
            if line > cap:
                old = list(veto[idx])
                old[2] = cap
                veto[idx] = old
                loose += 1
                added.append("%s 上限 %s→%s" % (dim, line, cap))
            continue
        if len(veto) >= 4:
            break
        veto.append([dim, "max", cap, "反向权重高，设上限"])
        added.append("%s 上限 %s" % (dim, cap))
    # 主维权重高时给出工程下限：这类维度是「合格线」，不能让 2/3 档混进前几
    BAR_DIMS = ("比强度/比刚度", "硬度", "韧性", "疲劳寿命")
    for dim, w in (out.get("weights") or {}).items():
        if dim not in BAR_DIMS or w < 0.35 or (out.get("dir") or {}).get(dim) == -1:
            continue
        idx = next((i for i, v in enumerate(veto) if v[0] == dim and (len(v) == 3 or (len(v) >= 4 and v[1] == "min"))), None)
        if idx is not None:
            line = veto[idx][1] if len(veto[idx]) == 3 else veto[idx][2]
            if line < 4:
                if len(veto[idx]) == 3:
                    veto[idx] = [veto[idx][0], 4, veto[idx][2]]
                else:
                    old = list(veto[idx]); old[2] = 4; veto[idx] = old
                added.append("%s 下限 %s→4" % (dim, line))
            continue
        if len(veto) >= 4:
            continue
        veto.append([dim, "min", 4, "主维权重高，按工程线设下限"])
        added.append("%s 下限 4" % dim)

    # 硬度与韧性互斥：硬度主维时，韧性门槛抬到 3 会把所有高硬度材料否掉
    if (out.get("weights") or {}).get("硬度", 0) >= 0.3 and (out.get("dir") or {}).get("硬度") != -1:
        for i, v in enumerate(veto):
            if v[0] != "韧性":
                continue
            line = v[1] if len(v) == 3 else v[2]
            if line >= 3:
                if len(v) == 3:
                    veto[i] = [v[0], 2, v[2]]
                else:
                    old = list(v); old[2] = 2; veto[i] = old
                added.append("韧性下限 %s→2（硬度与韧性互斥）" % line)

    # 高硬度材料普遍「脆断无预警」：硬度主维时禁这条标签等于把整类材料否掉
    if (out.get("weights") or {}).get("硬度", 0) >= 0.3 and (out.get("dir") or {}).get("硬度") != -1:
        fb = list(out.get("forbid") or [])
        if "脆断无预警" in fb:
            fb.remove("脆断无预警")
            out["forbid"] = fb
            added.append("移除禁项「脆断无预警」（硬度主维下与高硬度材料互斥）")

    if added:
        out["veto"] = veto
        prev = (out.get("audit") or {}).get("applied", [])
        reason = (out.get("audit") or {}).get("reason", "")
        out["setdefault"] = None
        out.pop("setdefault", None)
        out["audit"] = {
            "applied": prev + ["结构兜底：" + a for a in added],
            "reason": (reason + "；" if reason else "") + "结构规则补/收紧上限否决",
        }
        if loose:
            out["audit"]["loosened"] = loose
    return out




ANALYZE_SYSTEM = """你是材料选型评审。用户给你一份【已经算好的前五名】和程序体检信号。你要逐个评价前五名「放这个位置合不合理」，给一句原因。

只输出 JSON：
{"summary":"一句话总评，<=40字",
 "items":[{"short":"材料短名","verdict":"合理|可疑|不合理","why":"<=40字，说明为什么这个名次合理或不合理"}]}

硬约束：
- items 必须正好覆盖给出的前五名，顺序一致，不要增删材料。
- short 必须逐字照抄给的名字。
- 判断标准：该材料的强项/短板是否与这个场景的权重和否决一致；有明显物理矛盾的写「不合理」，勉强可接受的写「可疑」。
- 不要重排、不要改权重、不要编造数据。
- 只许依据上面给出的「事实」行；引用档位必须与事实一致，没写的不要猜。
"""

def build_analysis_messages(card, rows, flags, breakdown, kills):
    """rows: 前5 [{short,score,key}]"""
    lines = []
    w = card.get("weights") or {}
    lines.append("权重：" + "、".join("%s %.2f" % (k, v) for k, v in sorted(w.items(), key=lambda kv: -kv[1])))
    if w.get("成本"):
        cs = card.get("cost_split") or {}
        lines.append("成本拆分：料费 %.2f / 工艺 %.2f" % (cs.get("材料单价", 0.5), cs.get("制造性", 0.5)))
    if card.get("veto"):
        lines.append("否决：" + "；".join(str(v) for v in card["veto"]))
    if card.get("forbid"):
        lines.append("禁项：" + "、".join(card["forbid"]))
    if card.get("dir"):
        lines.append("反向维：" + "、".join(k for k, v in card["dir"].items() if v == -1))
    lines.append("")
    lines.append("前五（按名次）：")
    for i, r in enumerate(rows, 1):
        lines.append("%d. %s %.2f（%s）" % (i, r.get("short"), r.get("score", 0), r.get("key", "")))
        if r.get("facts"):
            lines.append("   事实：" + r["facts"])
    if flags:
        lines.append("")
        lines.append("程序体检：")
        for f in flags:
            lines.append("- [%s] %s" % (f.get("code"), f.get("text", "")))
    return [
        {"role": "system", "content": ANALYZE_SYSTEM},
        {"role": "user", "content": "场景卡：%s\n\n%s" % (card.get("name") or "未命名", "\n".join(lines))},
    ]

VERDICT_WORDS = ("合理", "可疑", "不合理")

def parse_analysis(obj, shorts, dims):
    if not isinstance(obj, dict):
        return None
    def cut(x, n):
        return str(x or "").strip()[:n]
    by = {}
    for it in (obj.get("items") or [])[:6]:
        if not isinstance(it, dict):
            continue
        sh = str(it.get("short") or "").strip()
        if sh not in shorts:
            continue
        v = str(it.get("verdict") or "").strip()
        if v not in VERDICT_WORDS:
            v = "可疑"
        by[sh] = {"short": sh, "verdict": v, "why": cut(it.get("why"), 40)}
    items = [by[sh] for sh in shorts if sh in by]
    if not items:
        return None
    return {"summary": cut(obj.get("summary"), 40), "items": items}


def local_analysis(flags, rows):
    txt = "；".join(f.get("text", "") for f in flags) or "程序体检没发现明显异常。"
    items = [{"short": r["short"], "verdict": "可疑", "why": "未调用模型，仅程序体检"} for r in rows]
    return {"summary": ("本地体检：" + txt)[:40], "items": items}


VERDICT_SYSTEM = """你在评审材料选型的教学题。用户给出场景卡与 4 个候选材料（含事实行：九维档位、优点、失效标签、是否被本场否决）。
逐个判断「这个材料放进这个场景，工程上合不合理」，给一句理由。

只输出 JSON：
{"items":[{"short":"材料短名","verdict":"合理|可行|不合理","why":"<=60字"}]}

判定口径：
- 合理：满足场景硬约束，且是工程上常见的选法。
- 可行：能满足约束但有明显代价（贵、工艺难、寿命短、需要额外防护），属于「能用但要想清楚」。
- 不合理：被本场否决，或物理上与场景要求相反（如要保温却选高导热）。
硬约束：short 逐字照抄；必须覆盖全部候选；理由只许引用事实行里出现的维度/标签，引用档位必须一致；不要编数据。
"""

def build_verdict_messages(card, items):
    """items: [{short, score, veto, facts}] —— 任意候选，不必是前五"""
    w = card.get("weights") or {}
    lines = ["权重：" + "、".join("%s %.2f" % (k, v) for k, v in sorted(w.items(), key=lambda kv: -kv[1]))]
    if card.get("veto"):
        lines.append("否决：" + "；".join(str(v) for v in card["veto"]))
    if card.get("forbid"):
        lines.append("禁项：" + "、".join(card["forbid"]))
    lines.append("")
    lines.append("候选：")
    for it in items:
        tag = "已被本场否决" if it.get("veto") else ("%.2f 分" % it.get("score", 0))
        lines.append("- %s（%s）" % (it.get("short"), tag))
        if it.get("facts"):
            lines.append("   事实：" + it["facts"])
    return [
        {"role": "system", "content": VERDICT_SYSTEM},
        {"role": "user", "content": "场景卡：%s\n\n%s" % (card.get("name") or "未命名", "\n".join(lines))},
    ]

def parse_verdicts(obj, shorts):
    if not isinstance(obj, dict):
        return None
    out = {}
    for it in (obj.get("items") or [])[:8]:
        if not isinstance(it, dict):
            continue
        sh = str(it.get("short") or "").strip()
        if sh not in shorts:
            continue
        v = str(it.get("verdict") or "").strip()
        if v not in ("合理", "可行", "不合理"):
            v = "可行"
        out[sh] = {"short": sh, "verdict": v, "why": str(it.get("why") or "").strip()[:60]}
    rows = [out[s] for s in shorts if s in out]
    return rows or None

def local_verdicts(items):
    """无模型兜底：按名次与否决给保守判定"""
    out = []
    for it in items:
        if it.get("veto"):
            out.append({"short": it["short"], "verdict": "不合理", "why": "本场否决条件命中", "source": "local"})
        elif it.get("rank", 99) <= 3:
            out.append({"short": it["short"], "verdict": "合理", "why": "得分进入本场前三", "source": "local"})
        else:
            out.append({"short": it["short"], "verdict": "可行", "why": "能过门槛，但不是本场最优", "source": "local"})
    return out
