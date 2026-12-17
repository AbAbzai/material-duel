/* 引擎回归：normalizeCard 不再按对象缓存，原地改卡要立刻生效；认不出的维度记 0 分而不是 NaN。 */
const fs = require("fs");
const path = require("path");
const DD = require("../engine.js");

const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "materials.json"), "utf8"));
DD.configure({ sub_tags: data.sub_tags || {}, classes: data.classes || [] });
const mats = data.materials;

// 1. 原地改卡后重排，必须按新权重算（以前 WeakMap 缓存会返回旧卡）
const card = { weights: { 硬度: 1 }, primary: "硬度", veto: [], forbid: [] };
DD.normalizeCard(card);
card.weights = { 高温性能: 1 };
card.primary = "高温性能";
const after = DD.rank(mats, card).alive[0].mat.short;
const fresh = DD.rank(mats, { weights: { 高温性能: 1 }, primary: "高温性能", veto: [], forbid: [] }).alive[0].mat.short;
if (after !== fresh) throw new Error("改卡后排名没变：缓存陈旧 " + after + " != " + fresh);

// 2. 认不出的维度名按 0 分算（与 score.py 的 SCORE.get(..., 0) 一致），不能出 NaN
const alias = DD.rank(mats, { weights: { 耐温: 1 }, primary: "耐温", veto: [], forbid: [] });
if (!alias.alive.length) throw new Error("别名卡不该全出局");
for (const r of alias.alive.concat(alias.dead)) {
  if (!Number.isFinite(r.score)) throw new Error("分数不是有限数：" + r.mat.short + " " + r.score);
}

// 3. 同一张卡连排两次结果一致
const a1 = DD.rank(mats, card).alive.map((r) => r.mat.short).join("|");
const a2 = DD.rank(mats, card).alive.map((r) => r.mat.short).join("|");
if (a1 !== a2) throw new Error("同一张卡两次排名不一致");

console.log("ALL ENGINE CACHE CHECKS PASSED");
