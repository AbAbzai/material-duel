/* 擂台核心纯函数：抽题去重与赔率边界 */
const path = require("path");
const A = require(path.join(__dirname, "..", "arena_core.js"));

const fail = [];
const mk = (n) => Array.from({ length: n }, (_, i) => ({ id: "r" + i }));

// 1. 抽 10 题、不重复
let picked = A.pickRound(mk(51), [], 10, () => 0.5);
if (picked.length !== 10) fail.push("抽题数量不对");
if (new Set(picked.map((x) => x.id)).size !== 10) fail.push("抽题有重复");

// 2. 避开 recent
const all = mk(51);
const recent = all.slice(0, 15).map((x) => x.id);
for (let t = 0; t < 50; t++) {
  const p = A.pickRound(all, recent, 10, Math.random);
  if (p.some((x) => recent.includes(x.id))) { fail.push("抽到了 recent 里的题"); break; }
}

// 3. 连续三轮不重叠（42 题、每轮 10，剔除最近两轮后池子仍 ≥10）
let r1 = A.pickRound(all, [], 10, Math.random).map((x) => x.id);
let r2 = A.pickRound(all, r1, 10, Math.random).map((x) => x.id);
let r3 = A.pickRound(all, r1.concat(r2), 10, Math.random).map((x) => x.id);
const inter = (a, b) => a.filter((x) => b.includes(x)).length;
for (let t = 0; t < 200; t++) {
  const a = A.pickRound(all, [], 10, Math.random).map((x) => x.id);
  const b = A.pickRound(all, a, 10, Math.random).map((x) => x.id);
  const c = A.pickRound(all, a.concat(b), 10, Math.random).map((x) => x.id);
  if (inter(a, b) || inter(a, c) || inter(b, c)) { fail.push("连续三轮出现重叠"); break; }
}

// 4. 牌不够时允许重见但不崩
const p2 = A.pickRound(mk(6), [], 10, () => 0.1);
if (p2.length !== 6) fail.push(`牌不足时应返回全部 6 题，实际 ${p2.length}`);
if (new Set(p2.map((x) => x.id)).size !== 6) fail.push("牌不足时出现重复");

// 5. 赔率边界
const cases = [[0, 2.0], [1, 2.03], [5, 5.55], [8, 8.88], [9, 8.88], [99, 8.88], [-3, 2.0]];
for (const [n, want] of cases) {
  const got = A.oddsFor(n);
  if (Math.abs(got - want) > 1e-9) fail.push(`oddsFor(${n}) = ${got}，应为 ${want}`);
}

if (fail.length) {
  console.log("ARENA FAIL");
  fail.slice(0, 10).forEach((f) => console.log(" -", f));
  process.exit(1);
}
console.log("ARENA OK 抽题去重 / 连续三轮无交集 / 赔率边界");
