/* 校验擂台牌堆：web/data/deck.json（34 场景 × 3 题） */
const fs = require("fs");
const path = require("path");

const file = process.argv[2] || path.join(__dirname, "..", "data", "deck.json");
const D = JSON.parse(fs.readFileSync(file, "utf8"));
const fail = [];

if (D.version !== 2) fail.push("version 不是 2");
if (D.count !== 102) fail.push(`轮数 ${D.count} != 102`);
if (!Array.isArray(D.rounds) || D.rounds.length !== D.count) fail.push("rounds 数量与 count 不符");
if (!D.rules || D.rules.per_scene !== 3) fail.push("缺 rules.per_scene");

const byScene = new Map();
const seen = new Set();
const winnerCount = new Map();

for (const r of D.rounds) {
  const w = r.id || "?";
  if (!r.verified) fail.push(`${w}: 未标记 verified`);
  if (r.source !== "bank") fail.push(`${w}: source 应为 bank`);
  if (!r.text) fail.push(`${w}: 缺场景描述`);
  if (!r.scene || !r.scene.weights) fail.push(`${w}: 缺 scene.weights`);
  if (!r.a || !r.b || r.a === r.b) fail.push(`${w}: 材料对非法`);
  if (r.winner !== r.a) fail.push(`${w}: winner 不是 a`);
  if (!(r.expect_names || []).includes(r.winner)) fail.push(`${w}: 赢家不在 expect_names`);
  if (r.dead && r.dead.a) fail.push(`${w}: 赢家被判出局`);
  if (!(r.scores.a > r.scores.b)) fail.push(`${w}: 分数未体现赢家`);
  if (!(r.winner_rank >= 1)) fail.push(`${w}: 缺 winner_rank`);
  if (!["strong", "dead"].includes(r.kind)) fail.push(`${w}: kind 非法`);
  if (r.kind === "strong" && !(r.gap >= 0.45 && r.gap <= 0.9)) fail.push(`${w}: 强题 gap ${r.gap}`);
  if (r.kind === "dead" && !(r.gap >= 0.3)) fail.push(`${w}: 出局题 gap ${r.gap}`);
  if (r.kind === "dead" && r.dead && !r.dead.b) fail.push(`${w}: 出局题对手未出局`);
  if (r.kind === "strong" && r.dead && r.dead.b) fail.push(`${w}: 强题对手不应出局`);
  if (!Array.isArray(r.top5) || !r.top5.length) fail.push(`${w}: top5 空`);
  else if (!r.top5.some((x) => x.short === r.winner) && !(r.winner_rank <= 10)) fail.push(`${w}: 赢家既不在 top5 也不在前 10（rank=${r.winner_rank}）`);
  const k = `${r.scene.key}|${[r.a, r.b].sort().join("|")}`;
  if (seen.has(k)) fail.push(`${w}: 同场景同材料对重复`);
  seen.add(k);
  const s = r.scene.key;
  byScene.set(s, (byScene.get(s) || 0) + 1);
  winnerCount.set(r.winner, (winnerCount.get(r.winner) || 0) + 1);
}

if (byScene.size !== 34) fail.push(`场景数 ${byScene.size} != 34`);
for (const [s, n] of byScene) if (n !== 3) fail.push(`${s}: ${n} 题（应 3）`);
const CAP = (D.rules && D.rules.max_as_winner) || 6;
for (const [name, n] of winnerCount) if (n > CAP) fail.push(`赢家 ${name} 出现 ${n} 次（>${CAP}）`);

const kinds = D.rounds.reduce((m, r) => ((m[r.kind] = (m[r.kind] || 0) + 1), m), {});
if (kinds.strong !== 68 || kinds.dead !== 34) fail.push(`kind 分布 ${JSON.stringify(kinds)}`);

if (fail.length) {
  console.log("DECK FAIL");
  fail.slice(0, 20).forEach((f) => console.log(" -", f));
  process.exit(1);
}
console.log(`DECK OK ${D.count} 轮 / ${byScene.size} 场景 / strong ${kinds.strong} + dead ${kinds.dead}`);
