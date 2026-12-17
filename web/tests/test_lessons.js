// 课堂题库自检：读 web/data/lessons.json，校验结构 + 判定 + 提及的维度/标签真实存在
const fs = require("fs");
const path = require("path");

const here = __dirname;
const lessonsPath = path.join(here, "..", "data", "lessons.json");
const data = JSON.parse(fs.readFileSync(path.join(here, "..", "data", "materials.json"), "utf8"));
if (!fs.existsSync(lessonsPath)) {
  console.log("LESSONS FAIL: lessons.json 不存在，先跑 build/gen_lessons.py");
  process.exit(1);
}
const LS = JSON.parse(fs.readFileSync(lessonsPath, "utf8")).lessons || [];
const dims = new Set(data.weight_dims || []);
const tags = new Set(Object.keys(data.tag_sub || {}));
for (const m of data.materials || []) for (const t of m.merits || []) tags.add(t);

const fail = [];
if (LS.length < 18) fail.push(`lesson count ${LS.length} < 18`);
for (const L of LS) {
  const opts = L.options || [];
  if (opts.length !== 4) fail.push(`${L.id}: ${opts.length} options`);
  if (new Set(opts.map((o) => o.short)).size !== 4) fail.push(`${L.id}: duplicate options`);
  if (!opts.some((o) => o.verdict === "合理")) fail.push(`${L.id}: 没有合理选项`);
  for (const o of opts) {
    if (!["合理", "可行", "不合理"].includes(o.verdict)) fail.push(`${L.id}/${o.short}: verdict ${o.verdict}`);
    if (!o.why || o.why.length > 60) fail.push(`${L.id}/${o.short}: why 长度 ${(o.why || "").length}`);
    for (const d of dims) if (o.why.indexOf(d) >= 0 && !dims.has(d)) fail.push(`${L.id}: 未知维度 ${d}`);
    const mm = (o.why.match(/[「【]([^」】]+)[」】]/g) || []).map((s) => s.slice(1, -1));
    for (const t of mm) if (!tags.has(t) && !dims.has(t)) fail.push(`${L.id}/${o.short}: 未知引用 ${t}`);
  }

  const t = L.title || "";
  if (!/^[\u4e00-\u9fa5]/.test(t)) fail.push(`${L.id}: 标题不是中文 ${t}`);
  if (t.length > 16) fail.push(`${L.id}: 标题过长 ${t.length}`);
  if (/[、，；;。]$/.test(t)) fail.push(`${L.id}: 标题以标点结尾`);
  for (const o of opts) {
    const pf = o.profile || {};
    if (!Array.isArray(pf.good) || !pf.good.length) fail.push(`${L.id}/${o.short}: profile.good 空`);
    if (!Array.isArray(pf.bad) || !pf.bad.length) fail.push(`${L.id}/${o.short}: profile.bad 空`);
    if (!pf.myth || pf.myth.length > 60) fail.push(`${L.id}/${o.short}: myth 长度 ${(pf.myth || "").length}`);
  }
  if (!L.scene || !L.scene.weights || !Object.keys(L.scene.weights).length) fail.push(`${L.id}: 缺 scene.weights`);
}
if (fail.length) {
  console.log("LESSONS FAIL\n" + fail.slice(0, 30).join("\n"));
  process.exit(1);
}
console.log(`LESSONS OK ${LS.length} lessons; 4 options each; verdicts valid`);
