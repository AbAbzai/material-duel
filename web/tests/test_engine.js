/* 用 node 跑一遍引擎，输出每个场景的排名，给 validate_web.py 对照 Python 结果。 */
const fs = require("fs");
const path = require("path");
const DD = require("../engine.js");

const dir = path.join(__dirname, "..", "data");
const materials = JSON.parse(fs.readFileSync(path.join(dir, "materials.json"), "utf8"));
const scenes = JSON.parse(fs.readFileSync(path.join(dir, "scenes.json"), "utf8")).scenes;
DD.configure({ sub_tags: materials.sub_tags || {}, classes: materials.classes || [] });

const out = {};
for (const sc of scenes) {
  const { alive, dead } = DD.rank(materials.materials, sc);
  out[sc.key] = {
    alive: alive.map((r) => [r.mat.short, r.score, r.rank]),
    dead: dead.map((r) => [r.mat.short, r.score, DD.vetoText(r.veto)]),
  };
}
const soft = {
  weights: { 硬度: 1 },
  primary: "硬度",
  dir: { 硬度: -1 },
  veto: [],
  forbid: [],
  bias: {},
};
const hard = { ...soft, dir: {} };
out.hard = {
  softTop: DD.rank(materials.materials, soft).alive[0].mat.short,
  hardTop: DD.rank(materials.materials, hard).alive[0].mat.short,
};

const thermal = {
  weights: { 导热: 1 },
  primary: "导热",
  dir: { 导热: -1 },
  veto: [],
  forbid: [],
  bias: {},
};
out.dir = {};
{
  const minus = DD.rank(materials.materials, thermal).alive;
  const plus = DD.rank(materials.materials, { ...thermal, dir: {} }).alive;
  out.dir = { minusTop: minus[0].mat.short, plusTop: plus[0].mat.short };
}

const thermos = {
  weights: {
    导热: 0.25,
    成本与可制造: 0.2,
    尺寸稳定性: 0.15,
    韧性: 0.15,
    密度优势: 0.1,
    高温性能: 0.05,
    "比强度/比刚度": 0.05,
    疲劳寿命: 0.05,
  },
  primary: "导热",
  dir: { 导热: -1 },
  veto: [
    ["尺寸稳定性", 2, "杯体受热变形影响密封与外观"],
    ["韧性", 2, "日常跌落不能脆裂"],
  ],
  forbid: ["腐蚀", "脆断无预警", "吸湿", "长期氧化"],
  bias: {},
};
out.thermos = {};
{
  const { alive, dead } = DD.rank(materials.materials, thermos);
  out.thermos = {
    top: alive.slice(0, 3).map((r) => [r.mat.short, r.score]),
    carbonDead: dead.some((r) => r.mat.short === "低碳钢 Q235"),
    steelAlive: alive.some((r) => r.mat.short === "不锈钢 304"),
  };
}

const tee = {
  weights: { 硬度: 0.30, 材料单价: 0.25, 制造性: 0.20, 密度优势: 0.15, 导热: 0.10 },
  primary: "硬度",
  dir: { 硬度: -1 },
  veto: [["硬度", "max", 2, "硬度高于 2 的硬质材料不适合贴身"]],
  forbid: [],
  bias: {},
};
out.tee = {};
{
  const { alive, dead } = DD.rank(materials.materials, tee);
  out.tee = {
    top5: alive.slice(0, 5).map((r) => [r.mat.short, r.score]),
    steelDead: dead.some((r) => r.mat.short === "低碳钢 Q235"),
    metalInTop5: alive.slice(0, 5).filter((r) => r.mat.cat === "金属").length,
  };
}

out.vetoMax = {};
{
  const softOnly = { weights: { 硬度: 1 }, primary: "硬度", dir: {}, veto: [["硬度", "max", 2, "测试"]], forbid: [], bias: {} };
  const minOnly = { ...softOnly, veto: [["硬度", 2, "测试"]] };
  const maxAlive = DD.rank(materials.materials, softOnly).alive;
  out.vetoMax = {
    maxTop: maxAlive[0].mat.short,
    maxAllSoft: maxAlive.every((r) => r.mat.hardness <= 2),
    minAllSoft: DD.rank(materials.materials, minOnly).alive.every((r) => r.mat.hardness <= 2),
  };
}

out.norm = {
  half: DD.normalizeWeights({ a: 1, b: 3 }),
  zero: DD.normalizeWeights({ a: 0, b: 0 }),
  one: DD.normalizeWeights({ a: 0.4 }),
  mixed: DD.normalizeWeights({ a: 0, b: 2, c: 2 }),
};
out.legacyCost = {};
{
  // 旧卡：合并成本维 0.3（其余 0.7 给韧性），迁移语义 = 单价/制造性各 0.15
  const legacy = { weights: { 成本与可制造: 0.3, 韧性: 0.7 }, primary: "韧性", dir: {}, veto: [], forbid: [], bias: {} };
  const migrated = { weights: { 材料单价: 0.15, 制造性: 0.15, 韧性: 0.7 }, primary: "韧性", dir: {}, veto: [], forbid: [], bias: {} };
  const a = DD.rank(materials.materials, legacy).alive;
  const b = DD.rank(materials.materials, migrated).alive;
  const steel = materials.materials.find((m) => m.short === "低碳钢 Q235");
  out.legacyCost = {
    legacyFlag: a[0].legacy,
    migratedFlag: b[0].legacy,
    sameOrder: a.map((r) => r.mat.short).join("|") === b.map((r) => r.mat.short).join("|"),
    scoreGap: Math.abs(a.find((r) => r.mat.short === "低碳钢 Q235").score - b.find((r) => r.mat.short === "低碳钢 Q235").score),
    steelPrice: steel.price,
    steelMake: steel.make,
  };
}


// 小类禁项：禁「水介质腐蚀」应带走 304/316L（缝隙腐蚀），但不带走 7075（应力腐蚀）
const subForbid = {
  weights: { "韧性": 0.5, "比强度/比刚度": 0.5 },
  primary: "韧性",
  veto: [],
  forbid: ["水介质腐蚀"],
  bias: {},
};
const bySub = DD.rank(materials.materials, subForbid);
out.subForbid = {
  dead: bySub.dead.map((r) => [r.mat.short, DD.vetoText(r.veto)]),
  steel304Dead: bySub.dead.some((r) => r.mat.short === "不锈钢 304"),
  al7075Alive: bySub.alive.some((r) => r.mat.short === "铝合金 7075"),
};
// 大类禁项必须报错
try {
  DD.rank(materials.materials, { ...subForbid, forbid: ["化学腐蚀"] });
  out.classForbid = { threw: false };
} catch (err) {
  out.classForbid = { threw: true, message: String(err.message || err) };
}
// 分数构成：贡献之和应等于 base；出局卡也应给出构成
const exScene = {
  weights: { "比强度/比刚度": 0.4, "韧性": 0.3, "材料单价": 0.2, "硬度": 0.1 },
  primary: "比强度/比刚度",
  dir: {},
  veto: [],
  forbid: [],
  bias: {},
};
const exMat = materials.materials.find((m) => m.short === "不锈钢 304");
const ex = DD.explain(exMat, exScene);
const exSum = ex.contributions.reduce((a, it) => a + it.contrib, 0);
out.explain = {
  topDim: ex.contributions[0].dim,
  sorted: ex.contributions.every((it, i, arr) => i === 0 || arr[i - 1].contrib >= it.contrib),
  sumGap: Math.abs(exSum - ex.base),
  sumOk: Math.abs(exSum - ex.base) <= 0.005,
  score: ex.score,
  veto: ex.veto,
};
const exZero = DD.explain(exMat, { weights: {}, primary: null, veto: [], forbid: [], bias: {} });
out.explainZero = { count: exZero.contributions.length, score: exZero.score };

// 属性禁项（中性事实）：禁「属性:导电」「属性:半导体」→ 金属全出局，玻璃/塑料仍在，分数不变
const propCard = {
  weights: { "比强度/比刚度": 0.4, "韧性": 0.3, "材料单价": 0.2, "硬度": 0.1 },
  primary: "比强度/比刚度",
  dir: {},
  veto: [],
  forbid: ["属性:导电", "属性:半导体"],
  bias: {},
};
out.propForbid = {};
{
  const res = DD.rank(materials.materials, propCard);
  const aliveShort = res.alive.map((r) => r.mat.short);
  const dead304 = res.dead.find((r) => r.mat.short === "不锈钢 304");
  const open = DD.rank(materials.materials, { ...propCard, forbid: [] }).alive;
  const get = (rows, s) => (rows.find((r) => r.mat.short === s) || {}).score;
  out.propForbid = {
    metalDead: res.dead.filter((r) => (r.mat.props || []).includes("导电")).length,
    metalsAlive: aliveShort.filter((s) => ["不锈钢 304", "低碳钢 Q235", "铝合金 6061", "钛合金 TC4"].includes(s)),
    glassAlive: aliveShort.includes("硼硅玻璃 3.3"),
    pmmaAlive: aliveShort.includes("亚克力 PMMA"),
    pcAlive: aliveShort.includes("聚碳酸酯 PC"),
    sameScore: Math.abs(get(res.alive, "硼硅玻璃 3.3") - get(open, "硼硅玻璃 3.3")) < 1e-9,
    why: dead304 ? DD.vetoText(dead304.veto) : "",
  };
}

// 「必须有」（require）：只认属性、AND 语义；和禁项写同一个值时禁项让位
const reqCard = {
  weights: { "比强度/比刚度": 0.4, "韧性": 0.3, "材料单价": 0.2, "硬度": 0.1 },
  primary: "比强度/比刚度",
  dir: {},
  veto: [],
  forbid: [],
  require: ["属性:压电"],
  bias: {},
};
out.requireProp = {};
{
  const res = DD.rank(materials.materials, reqCard);
  const clash = DD.rank(materials.materials, { ...reqCard, forbid: ["属性:压电"] });
  const firstDead = res.dead[0];
  out.requireProp = {
    alive: res.alive.map((r) => r.mat.short),
    deadWhy: firstDead ? DD.vetoText(firstDead.veto) : "",
    clashAlive: clash.alive.map((r) => r.mat.short),
  };
}

process.stdout.write(JSON.stringify(out));
