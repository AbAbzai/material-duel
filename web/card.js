/* 规则卡编解码与校验：纯函数，无 DOM，浏览器与 node 共用。 */
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CARD = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const DIM8 = ["密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性", "导热", "韧性", "疲劳寿命", "成本与可制造"];
  const LEGACY_SHORTS = {
  "CMC SiC/SiC": "SiC/SiC 陶瓷基",
  "SiC/Al 铝基": "SiC/Al 金属基",
  "碳化硅陶瓷 SiC": "SiC 陶瓷（烧结）",
};
const MERGED = "成本与可制造";
const COST_KEYS = ["材料单价", "制造性"];
const COST = COST_KEYS;
const COST_DIM = "成本";
let DEFAULT_SPLIT = { 材料单价: 0.5, 制造性: 0.5 };
const SHOW7 = DIM8.filter((d) => d !== MERGED);
// 权重固定 9 个键：成本只占一栏；单价/制造性两栏与合并维仅为兼容旧卡保留在 ALL_DIMS
const WEIGHT_DIMS = SHOW7.concat([COST_DIM, "硬度"]);
const VETO_DIMS = SHOW7.concat([COST_DIM, "硬度"]);
const ALL_DIMS = WEIGHT_DIMS.concat(COST_KEYS, [MERGED]);
  // 价格定位档位：只记录与展示，夹取权重由服务端/生成流程负责
  let TIERS = { 入门: 1, 大众: 1, 中端: 1, 高端: 1, 奢侈: 1 };
  let TIER_ALIASES = {
    经济: "入门", 低价: "入门", 便宜: "入门", 入门级: "入门",
    大众化: "大众", 平价: "大众", 主流: "大众",
    中档: "中端", 中等: "中端",
    高档: "高端", 高级: "高端", 专业: "高端",
    豪华: "奢侈", 旗舰: "奢侈", 收藏: "奢侈", 奢侈品: "奢侈",
  };

  function normTier(v) {
    if (!v) return null;
    const s = String(v).trim();
    return TIERS[s] ? s : TIER_ALIASES[s] || null;
  }

  function cleanSplit(split) {
    if (!split || typeof split !== "object") return { ...DEFAULT_SPLIT };
    const a = Number(split["材料单价"]);
    const b = Number(split["制造性"]);
    if (!Number.isFinite(a) || !Number.isFinite(b) || a < 0 || b < 0 || a + b <= 0) {
      return { ...DEFAULT_SPLIT };
    }
    return { 材料单价: a / (a + b), 制造性: b / (a + b) };
  }

  function migrateWeights(weights, split) {
    if (!weights || typeof weights !== "object") return { weights, cost_split: cleanSplit(split), migrated: false };
    const out = {};
    let add = 0;
    let derived = null;
    for (const [k, v] of Object.entries(weights)) {
      if (k === MERGED) { add += Number(v) || 0; continue; }
      if (k === "材料单价" || k === "制造性") { out[k] = Number(v) || 0; continue; }
      out[k] = v;
    }
    const pp = out["材料单价"] || 0;
    const mm = out["制造性"] || 0;
    delete out["材料单价"];
    delete out["制造性"];
    const touched = add > 0 || pp > 0 || mm > 0 || Object.prototype.hasOwnProperty.call(weights, MERGED)
      || Object.prototype.hasOwnProperty.call(weights, "材料单价")
      || Object.prototype.hasOwnProperty.call(weights, "制造性");
    if (pp + mm > 0) derived = { 材料单价: pp / (pp + mm), 制造性: mm / (pp + mm) };
    if (add + pp + mm > 0) out[COST_DIM] = (Number(out[COST_DIM]) || 0) + add + pp + mm;
    return {
      weights: out,
      cost_split: cleanSplit(derived || split),
      migrated: touched,
    };
  }
  const LIMIT = 8000;

  function fail(msg) {
    throw new Error(msg);
  }

  function text(v, max, label) {
    if (v === undefined || v === null) return "";
    if (typeof v !== "string") fail(label + "必须是文本");
    const s = v.trim();
    if (s.length > max) fail(label + "太长（最多 " + max + " 字）");
    return s;
  }

  function normalize(weights) {
    if (!weights || typeof weights !== "object") fail("权重必须是对象");
    const keys = Object.keys(weights);
    if (!keys.length) fail("权重是空的");
    let sum = 0;
    const out = {};
    for (const k of keys) {
      if (!WEIGHT_DIMS.includes(k)) fail("未知维度：" + k);
      const w = Number(weights[k]);
      if (!Number.isFinite(w) || w < 0) fail("权重必须是非负数：" + k);
      out[k] = w;
      sum += w;
    }
    if (!(sum > 0)) fail("权重全为 0，至少给一维加分");
    for (const k of keys) out[k] = Math.round((out[k] / sum) * 1000) / 1000;
    return out;
  }

  function fixSum(weights) {
    const keys = Object.keys(weights);
    const sum = keys.reduce((s, k) => s + weights[k], 0);
    const diff = Math.round((1 - sum) * 1000) / 1000;
    if (diff) {
      const top = keys.reduce((a, b) => (weights[a] >= weights[b] ? a : b));
      weights[top] = Math.round((weights[top] + diff) * 1000) / 1000;
    }
    return weights;
  }

  function validateCard(obj, opts) {
    const known = opts || {};
    const shorts = known.shorts || [];
    const tags = known.tags || [];
    const subs = known.subs || [];
    const classes = known.classes || [];
    const propPrefix = known.prop_prefix || "属性:";
    const propTags = known.prop_tags || [];
    if (!obj || typeof obj !== "object") fail("规则卡必须是对象");
    const name = text(obj.name, 30, "名字");
    if (!name) fail("名字不能为空");

    const mig = migrateWeights(obj.weights, obj.cost_split);
    const weights = fixSum(normalize(mig.weights));
    let primary = obj.primary ? String(obj.primary) : null;
    if (primary && (COST.includes(primary) || primary === MERGED)) primary = COST_DIM;
    if (primary && !(primary in weights)) fail("主维度必须在权重里：" + primary);
    const primaryDim = primary || Object.keys(weights).reduce((a, b) => (weights[a] >= weights[b] ? a : b));

    const veto = [];
    for (const item of obj.veto || []) {
      if (!Array.isArray(item) || item.length < 3) fail("否决项格式应为 [维度, 档位, 理由] 或 [维度, min/max, 档位, 理由]");
      const four = item.length >= 4;
      const dim = item[0];
      const mode = four ? item[1] : "min";
      const line = four ? item[2] : item[1];
      const reason = four ? item[3] : item[2];
      if (dim === MERGED || dim === COST_DIM || COST.includes(dim)) continue;  // 成本只作权重，成本否决直接忽略
      if (!VETO_DIMS.includes(dim)) fail("否决维度不对：" + dim);
      if (four && mode !== "min" && mode !== "max") fail("否决方向只能是 min 或 max：" + mode);
      if (!Number.isInteger(line) || line < 1 || line > 5) fail("否决档位必须是 1–5：" + dim);
      veto.push(four
        ? [dim, mode, line, text(reason, 120, "否决理由") || "（手动设定）"]
        : [dim, line, text(reason, 120, "否决理由") || "（手动设定）"]);
    }

    const forbid = [];
    for (const t of obj.forbid || []) {
      if (classes.includes(t)) fail("大类不能作为禁项，请改小类或具体标签：" + t);
      if (t.startsWith(propPrefix)) {
        if (!propTags.includes(t.slice(propPrefix.length))) fail("未知属性标签：" + t);
      } else if (!tags.includes(t) && !subs.includes(t)) {
        fail("未知禁项标签或小类：" + t);
      }
      if (!forbid.includes(t)) forbid.push(t);
    }

    // 「必须有」：只能写属性（带前缀），且不能和禁项冲突——两边都写等于没有材料可选
    const require = [];
    for (const t of obj.require || []) {
      if (typeof t !== "string" || !t.startsWith(propPrefix)) fail("必须有只能写属性标签，且要带「" + propPrefix + "」前缀：" + t);
      if (!propTags.includes(t.slice(propPrefix.length))) fail("未知属性标签：" + t);
      if (!require.includes(t)) require.push(t);
    }
    const clash = require.filter((t) => forbid.includes(t));
    if (clash.length) fail("同一属性不能既禁项又必须有：" + clash.join("、"));

    const bias = {};
    const biasEntries = Object.entries(obj.bias || {});
    // 2026-12 起不限制材料个数：理由里的优点标签真实在该材料上就给加分（单材料上限仍是 0.80）
    for (const [rawShort, pair] of biasEntries) {
      const short = LEGACY_SHORTS[rawShort] || rawShort;
      if (!shorts.includes(short)) fail("修正里的材料不存在：" + rawShort);
      if (!Array.isArray(pair) || pair.length < 2) fail("修正格式应为 [加分, \"优点：标签 —— 依据\"]");
      let v = Number(pair[0]);
      // 旧卡迁移：整数 ±1 视为 0.20；负数（扣分）直接丢弃
      if (v === 1 || v === -1) v = v > 0 ? 0.2 : 0;
      if (!(v > 0)) continue;
      if (v > 0.801) fail("单个材料的优点加分不能超过 0.80");
      bias[short] = [Math.round(v * 100) / 100, text(pair[1], 120, "修正理由")];
    }

    const dir = {};
    for (const [rawDim, v] of Object.entries(obj.dir || {})) {
      const dim = rawDim === "材料单价" || rawDim === "制造性" || rawDim === MERGED ? COST_DIM : rawDim;
      if (!WEIGHT_DIMS.includes(dim)) fail("方向里的维度不对：" + rawDim);
      if (!(dim in weights)) fail("方向里的维度不在权重里：" + rawDim);
      if (![-1, 1].includes(Number(v))) fail("方向只能是 +1 或 -1：" + rawDim);
      if (Number(v) === -1) dir[dim] = -1;
    }

    const out = {
      v: 1,
      key: text(obj.key, 60, "key") || "custom",
      name,
      brief: text(obj.brief, 200, "场景说明"),
      tier: normTier(obj.tier),
      weights,
      primary: primaryDim,
      veto,
      forbid,
      require,
      bias,
      dir,
      cost_split: mig.cost_split,
      expect: Array.isArray(obj.expect)
        ? obj.expect.map((x) => String(x).trim()).filter(Boolean).slice(0, 4)
        : text(obj.expect, 200, "预期"),
    };
    const cands = [];
    for (const x of (Array.isArray(obj.candidates) ? obj.candidates : [])) {
      const c = LEGACY_SHORTS[String(x).trim()] || String(x).trim();
      if (shorts.includes(c) && !cands.includes(c)) cands.push(c);
      if (cands.length >= 5) break;
    }
    if (cands.length >= 2) out.candidates = cands;
    // 迁移标记不参与序列化（编解码往返要保持逐字节一致）
    Object.defineProperty(out, "migrated", { value: Boolean(mig.migrated), enumerable: false });
    return out;
  }

  function toBase64Url(str) {
    const bytes = new TextEncoder().encode(str);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function fromBase64Url(s) {
    const b64 = s.replace(/-/g, "+").replace(/_/g, "/");
    const pad = b64.length % 4 ? "=".repeat(4 - (b64.length % 4)) : "";
    const bin = atob(b64 + pad);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  function encodeCard(card) {
    const s = toBase64Url(JSON.stringify(card));
    if (s.length > LIMIT) fail("参数太长（" + s.length + " 字符），改用导出文件分享");
    return s;
  }

  function decodeCard(str) {
    if (!str) return { ok: false, error: "链接里没有规则卡" };
    if (str.length > LIMIT) return { ok: false, error: "链接参数太长，已拒绝解析" };
    try {
      return { ok: true, obj: JSON.parse(fromBase64Url(str)) };
    } catch (err) {
      return { ok: false, error: "链接参数损坏，解析失败" };
    }
  }

  let BIAS_CATS = ["工艺成熟度", "供应与价格", "规范强制", "装配与维护", "服役经验"];

  // 由 materials.json 的 rules 块覆盖常量（单一来源在 build/prompt.py）
  function configure(rules) {
    if (!rules || typeof rules !== "object") return;
    TIERS = rules.tiers || TIERS;
    TIER_ALIASES = rules.tier_aliases || TIER_ALIASES;
    BIAS_CATS = rules.bias_cats || BIAS_CATS;
    DEFAULT_SPLIT = rules.default_split || DEFAULT_SPLIT;
  }

  return { configure, DIM8, MERGED, COST, COST_DIM, DEFAULT_SPLIT, cleanSplit, SHOW7, WEIGHT_DIMS, VETO_DIMS, ALL_DIMS, BIAS_CATS, TIERS, TIER_ALIASES, normTier, LIMIT, migrateWeights, validateCard, encodeCard, decodeCard, toBase64Url, fromBase64Url };
});
