/* 用 node 跑 compare()：对称性、同分比主维度、单方出局、双出局、逐维和。 */
const fs = require("fs");
const path = require("path");
const DD = require("../engine.js");

const dir = path.join(__dirname, "..", "data");
const materials = JSON.parse(fs.readFileSync(path.join(dir, "materials.json"), "utf8")).materials;
const scenes = JSON.parse(fs.readFileSync(path.join(dir, "scenes.json"), "utf8")).scenes;
const byShort = Object.fromEntries(materials.map((m) => [m.short, m]));
const order = Object.fromEntries(materials.map((m, i) => [m.short, i]));

const out = {};

// 三场：前三两两对决，正反两次胜者必须互补
out.symmetry = [];
for (const sc of scenes) {
  const { alive } = DD.rank(materials, sc);
  const top = alive.slice(0, 3).map((r) => r.mat);
  for (let i = 0; i < top.length; i += 1) {
    for (let j = i + 1; j < top.length; j += 1) {
      const f = DD.compare(top[i], top[j], sc, order);
      const r = DD.compare(top[j], top[i], sc, order);
      const ok = f.winner === "tie" ? r.winner === "tie" : f.winner !== r.winner && r.winner !== "tie";
      out.symmetry.push([sc.key, top[i].short, top[j].short, f.winner, r.winner, ok]);
    }
  }
}

// 热端：CMC 对 SiC，SiC 被热震否决
const hot = scenes.find((s) => s.key === "hot");
out.veto = (() => {
  const r = DD.compare(byShort["SiC/SiC 陶瓷基"], byShort["SiC 陶瓷（烧结）"], hot, order);
  return { winner: r.winner, reason: r.reason, bVeto: r.b.veto };
})();

// 热端：两个都被否决 → 双出局
out.bothDead = (() => {
  const r = DD.compare(byShort["不锈钢 304"], byShort["低碳钢 Q235"], hot, order);
  return { winner: r.winner, reason: r.reason, aVeto: Boolean(r.a.veto), bVeto: Boolean(r.b.veto) };
})();

// 逐维贡献和 = 基础分差
out.dimSum = scenes.map((sc) => {
  const { alive } = DD.rank(materials, sc);
  const a = alive[0].mat;
  const b = alive[1].mat;
  const r = DD.compare(a, b, sc, order);
  const sum = r.dims.reduce((s, d) => s + d.diff, 0);
  return [sc.key, Math.abs(sum - (r.a.base - r.b.base))];
});

// 同权重单维、同档位：靠材料序号定胜负，且正反互补
out.orderTie = (() => {
  const sc = { weights: { 导热: 1 }, primary: "导热", veto: [], forbid: [], bias: {} };
  const same = materials.filter((m) => m.dims["导热"] === materials[0].dims["导热"]).slice(0, 2);
  if (same.length < 2) return { skipped: true };
  const f = DD.compare(same[0], same[1], sc, order);
  const r = DD.compare(same[1], same[0], sc, order);
  return { winner: f.winner, reason: f.reason, reverse: r.winner };
})();

console.log(JSON.stringify(out));
