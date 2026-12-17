/* 判定引擎：与 斗蛐蛐/scenario.py 同规则，纯函数，无 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.DD = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const SCORE = { 很高: 5, 高: 4, 中: 3, 低: 2, 很低: 1 };
  const GRADE_OF = { 5: "很高", 4: "高", 3: "中", 2: "低", 1: "很低" };
  const COST = "成本";
  const COST_KEYS = ["材料单价", "制造性"];
// 材料单价 10 档（10＝最便宜），折回 5 分制后与其余维同量纲；与 score.py 的 PRICE_MAX 对齐
const PRICE_MAX = 10;
function priceScore(mat) { return mat.price * (5 / PRICE_MAX); }
  const MERGED = "成本与可制造";
  const DEFAULT_SPLIT = { 材料单价: 0.5, 制造性: 0.5 };

  function cleanSplit(split) {
    if (!split || typeof split !== "object") return { ...DEFAULT_SPLIT };
    const a = Number(split["材料单价"]);
    const b = Number(split["制造性"]);
    if (!isFinite(a) || !isFinite(b) || a < 0 || b < 0 || a + b <= 0) return { ...DEFAULT_SPLIT };
    return { 材料单价: a / (a + b), 制造性: b / (a + b) };
  }

  // 纯函数、不做缓存：调用方（编辑器/预览）会原地改卡，按对象身份缓存会返回旧结果。
  function normalizeCard(scene) {
    if (!scene || typeof scene !== "object") return { weights: {}, veto: [], dir: {}, cost_split: { ...DEFAULT_SPLIT } };
    const out = Object.assign({}, scene);
    const w = Object.assign({}, scene.weights || {});
    let migrated = !!scene.migrated;
    const dropped = [];
    const p = w["材料单价"]; delete w["材料单价"];
    const m = w["制造性"]; delete w["制造性"];
    const g = w["成本与可制造"]; delete w["成本与可制造"];
    let add = 0, derived = null;
    if (p !== undefined || m !== undefined) {
      const pp = Number(p) || 0, mm = Number(m) || 0;
      add += pp + mm;
      if (pp + mm > 0) derived = { 材料单价: pp / (pp + mm), 制造性: mm / (pp + mm) };
      migrated = true;
    }
    if (g !== undefined) { add += Number(g) || 0; migrated = true; }
    if (add) w[COST] = round6((Number(w[COST]) || 0) + add);

    const split = cleanSplit(derived || scene.cost_split);
    const veto = [];
    for (const item of scene.veto || []) {
      if (item && (COST_KEYS.includes(item[0]) || item[0] === MERGED)) { dropped.push(item[0]); continue; }
      veto.push(item);
    }
    // 同一维既要求「≥ A 档」又要求「≤ B 档」且 A ≥ B：两条矛盾，保留工程底线（min），丢掉 max（与 score.py 一致）。
    const gateOf = (item) => {
      const four = item.length >= 4;
      return [item[0], four ? item[1] : "min", Number(four ? item[2] : item[1])];
    };
    const floors = {};
    for (const item of veto) {
      if (!item) continue;
      const [dim, mode, line] = gateOf(item);
      if (mode === "min") floors[dim] = Math.max(floors[dim] === undefined ? -1e9 : floors[dim], line);
    }
    const keptVeto = [];
    const conflicts = [];
    for (const item of veto) {
      if (item) {
        const [dim, mode, line] = gateOf(item);
        if (mode === "max" && floors[dim] !== undefined && floors[dim] >= line) { conflicts.push(item); continue; }
      }
      keptVeto.push(item);
    }
    veto.length = 0;
    for (const item of keptVeto) veto.push(item);

    let primary = scene.primary;
    if (COST_KEYS.includes(primary) || primary === MERGED) primary = COST;
    const dir = {};
    for (const [k, v] of Object.entries(scene.dir || {})) {
      if (!COST_KEYS.includes(k) && k !== MERGED) dir[k] = v;
    }
    Object.assign(out, { weights: w, veto, primary, dir, cost_split: split });
    if (migrated) out.migrated = true;
    if (dropped.length) out.migrated_veto = Array.from(new Set(dropped)).sort();
    if (conflicts.length) out.veto_conflicts = conflicts;

    // 「必须有」：同一属性既禁又必须，等于把材料全灭。必须有是更强的意图，
    // 删掉冲突的禁项并记一笔（与 score.py 一致）。
    const propPrefix = TAG_DATA.prop_prefix || "属性:";
    const require = [];
    for (const item of scene.require || []) {
      if (typeof item !== "string" || !item.startsWith(propPrefix)) continue;
      if (item.slice(propPrefix.length) && !require.includes(item)) require.push(item);
    }
    if (require.length) {
      out.require = require;
      const clash = (out.forbid || []).filter((t) => require.includes(t));
      if (clash.length) {
        out.forbid = (out.forbid || []).filter((t) => !require.includes(t));
        out.require_conflicts = clash;
      }
    } else {
      delete out.require;
    }
    return out;
  }

  function round6(x) { return Math.round(x * 1e6) / 1e6; }

  function rawScore(mat, dim, split) {
    if (dim === COST) {
      const s = split || DEFAULT_SPLIT;
      return (s["材料单价"] || 0) * priceScore(mat) + (s["制造性"] || 0) * mat.make;
    }
    if (dim === "材料单价") return priceScore(mat);
    if (dim === "制造性") return mat.make;
    if (dim === "硬度") return mat.hardness;
    if (dim === MERGED) return (priceScore(mat) + mat.make) / 2;
    // 认不出的维度按 0 分计（与 score.py 的 SCORE.get(..., 0) 一致）；
    // 以前返回 undefined 会让整张卡算成 NaN，排名变成随机顺序。
    const g = SCORE[mat.dims[dim]];
    return g === undefined ? 0 : g;
  }

  function isLegacy(scene) {
    return !!normalizeCard(scene).migrated;
  }

  function dimScore(mat, dim, dir, split) {
    const base = rawScore(mat, dim, split);
    return dir && dir[dim] === -1 ? 6 - base : base;
  }

  function round3(x) {
    return Math.round(x * 1000) / 1000;
  }

  // 禁项拆成两组：失效标签 fails、属性值 props（大类在入口处已拒绝）
  let TAG_DATA = {};
  const FORBID_CACHE = new WeakMap();
  function configure(tagData) {
    TAG_DATA = tagData || {};
    if (FORBID_CACHE.clear) FORBID_CACHE.clear();
  }
  function forbidSet(rawScene) {
    const scene = normalizeCard(rawScene);
    if (FORBID_CACHE.has(scene)) return FORBID_CACHE.get(scene);
    const subs = TAG_DATA.sub_tags || {};
    const classes = TAG_DATA.classes || [];
    const prefix = TAG_DATA.prop_prefix || "属性:";
    const out = { fails: new Set(), props: new Set() };
    for (const item of scene.forbid || []) {
      if (classes.includes(item)) throw new Error("大类不能作为禁项：" + item);
      if (item.startsWith(prefix)) out.props.add(item.slice(prefix.length));
      else if (subs[item]) for (const t of subs[item]) out.fails.add(t);
      else out.fails.add(item);
    }
    FORBID_CACHE.set(scene, out);
    return out;
  }

  function requireProps(scene) {
    const prefix = TAG_DATA.prop_prefix || "属性:";
    const out = [];
    for (const item of scene.require || []) {
      if (typeof item !== "string" || !item.startsWith(prefix)) continue;
      const v = item.slice(prefix.length);
      if (v && !out.includes(v)) out.push(v);
    }
    return out;
  }

  function evaluate(mat, rawScene) {
    const scene = normalizeCard(rawScene);
    const split = scene.cost_split;
    let total = 0;
    for (const [dim, w] of Object.entries(scene.weights)) total += w * dimScore(mat, dim, scene.dir, split);
    const b = scene.bias && scene.bias[mat.short];
    const bias = b ? b[0] : 0;
    const biasReason = b ? b[1] : "";

    let veto = null;
    for (const item of scene.veto || []) {
      const four = item.length >= 4;
      const dim = item[0];
      const mode = four ? item[1] : "min";
      const line = four ? item[2] : item[1];
      const reason = four ? item[3] : item[2];
      const value = rawScore(mat, dim, split);
      const hit = mode === "max" ? value > line : value < line;
      if (hit) {
        // 成本这类维度原值可能是小数，与 score.py 一致：四舍五入到档位，取不到就写原值
        const g = GRADE_OF[Math.round(value)];
        const gs = g === undefined ? String(value) : g;
        veto = mode === "max"
          ? dim + "过高（" + gs + "），" + reason
          : dim + "=" + gs + "，" + reason;
        break;
      }
    }
    if (!veto) {
      const forbid = forbidSet(scene);
      for (const [mode, mitigated] of mat.fails) {
        if (forbid.fails.has(mode) && !mitigated) {
          veto = "失效：" + mode;
          break;
        }
      }
      // 属性是客观事实：命中即出局，没有 mitigated 放行（与 score.py 一致）
      if (!veto) {
        for (const prop of mat.props || []) {
          if (forbid.props.has(prop)) {
            veto = "属性不符：" + prop;
            break;
          }
        }
      }
      // 「必须有」：缺任一必需属性即出局（与 score.py 一致）
      if (!veto) {
        for (const need of requireProps(scene)) {
          if (!(mat.props || []).includes(need)) {
            veto = "缺少属性：" + need;
            break;
          }
        }
      }
    }
    return { mat, base: round3(total), bias, biasReason, score: round3(total + bias), veto, legacy: isLegacy(scene) };
  }

  function rank(materials, rawScene) {
    const scene = normalizeCard(rawScene);
    const split = scene.cost_split;
    const rows = materials.map((m) => evaluate(m, scene));
    const idx = new Map(materials.map((m, i) => [m.short, i]));
    // 成本只是末位 tie-breaker（与 score.py 一致）：先总分、再主维度、最后成本、再材料序号。
    const alive = rows.filter((r) => !r.veto);
    alive.sort(
      (a, b) =>
        b.score - a.score ||
        dimScore(b.mat, scene.primary, scene.dir, split) - dimScore(a.mat, scene.primary, scene.dir, split) ||
        rawScore(b.mat, COST, split) - rawScore(a.mat, COST, split) ||
        idx.get(a.mat.short) - idx.get(b.mat.short)
    );
    alive.forEach((r, i) => (r.rank = i + 1));
    const dead = rows.filter((r) => r.veto).sort((a, b) => b.score - a.score);
    return { alive, dead };
  }

  function vetoText(veto) {
    if (!veto) return "";
    if (veto.startsWith("失效：")) return "出局：" + veto.slice(3).split("，")[0];
    return "出局：" + veto.split("，")[0].replace("=", " ");
  }

  function explain(mat, rawScene) {
    const scene = normalizeCard(rawScene);
    const dir = (scene && scene.dir) || {};
    const split = scene.cost_split;
    const items = Object.keys((scene && scene.weights) || {}).map((dim) => {
      const w = Number(scene.weights[dim]) || 0;
      const g = dimScore(mat, dim, dir, split);
      return { dim, w, grade: g, contrib: round3(w * g) };
    });
    items.sort((a, b) => b.contrib - a.contrib);
    const ev = evaluate(mat, scene);
    const rawTotal = items.reduce((acc, it) => acc + it.w * it.grade, 0);
    return {
      score: ev.score, base: round3(rawTotal), bias: ev.bias, biasReason: ev.biasReason,
      veto: ev.veto, contributions: items, totalContrib: round3(rawTotal),
    };
  }

  function normalizeWeights(weights) {
    const entries = Object.entries(weights || {}).filter(([, w]) => w > 0);
    const sum = entries.reduce((s, [, w]) => s + w, 0);
    if (!entries.length || !(sum > 0)) return null;
    const out = {};
    for (const [k, w] of entries) out[k] = w / sum;
    return out;
  }

  function topDims(scene, n) {
    return Object.entries(scene.weights)
      .sort((a, b) => b[1] - a[1])
      .slice(0, n || 2)
      .map(([dim, w]) => ({ dim, w }));
  }

  function compare(matA, matB, rawScene, order) {
    const scene = normalizeCard(rawScene);
    const split = scene.cost_split;
    const a = evaluate(matA, scene);
    const b = evaluate(matB, scene);
    const dims = Object.entries(scene.weights).map(([dim, w]) => {
      const ga = dimScore(matA, dim, scene.dir, split);
      const gb = dimScore(matB, dim, scene.dir, split);
      return { dim, w, ga, gb, ca: w * ga, cb: w * gb, diff: w * (ga - gb) };
    });

    let winner = "tie";
    let reason = "";
    if (a.veto && b.veto) {
      reason = "双出局";
    } else if (a.veto) {
      winner = "b";
      reason = "对方出局";
    } else if (b.veto) {
      winner = "a";
      reason = "对方出局";
    } else if (Math.abs(a.score - b.score) > 1e-9) {
      winner = a.score > b.score ? "a" : "b";
      reason = "分高 " + Math.abs(a.score - b.score).toFixed(2);
    } else {
      const pa = dimScore(matA, scene.primary, scene.dir, split);
      const pb = dimScore(matB, scene.primary, scene.dir, split);
      if (pa !== pb) {
        winner = pa > pb ? "a" : "b";
        reason = "总分相同，比主维度 " + scene.primary;
      } else if (matA.short === matB.short) {
        reason = "同一个材料";
      } else {
        const ia = (order && order[matA.short]) || 0;
        const ib = (order && order[matB.short]) || 0;
        winner = ia <= ib ? "a" : "b";
        reason = "总分与主维度都相同，按材料序号";
      }
    }
    return { a, b, winner, reason, dims };
  }

  return { SCORE, GRADE_OF, COST, COST_KEYS, DEFAULT_SPLIT, cleanSplit, normalizeCard, dimScore, evaluate, rank, compare, explain, vetoText, topDims, normalizeWeights, isLegacy, forbidSet, configure };
});
