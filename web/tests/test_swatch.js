// 材料标本：62 种与 materials.json 一一对应；未知材料返回空串不抛错
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const data = JSON.parse(fs.readFileSync(path.join(root, "data", "materials.json"), "utf8"));
const S = require(path.join(root, "swatch.js"));

const names = data.materials.map((m) => m.short);
const got = S.list();
const missing = names.filter((n) => got.indexOf(n) < 0);
const extra = got.filter((n) => names.indexOf(n) < 0);
if (missing.length) throw new Error("标本缺材料：" + missing.join("、"));
if (extra.length) throw new Error("标本多出未登记材料：" + extra.join("、"));
if (got.length !== 62) throw new Error("标本数量不是 62：" + got.length);

let rects = 0;
names.forEach((n) => {
  const spec = S.spec(n);
  if (!spec || !spec.form || !spec.base || !spec.note) throw new Error("标本数据不全：" + n);
  const svg = S.svg(n, 96);
  if (svg.indexOf("<svg") !== 0) throw new Error("不是 SVG：" + n);
  if (svg.indexOf('viewBox="0 0 32 32"') < 0) throw new Error("viewBox 不是 32×32：" + n);
  if (S.draw(n, 96).length < 30) throw new Error("像素块太少：" + n);
  if (!S.svg(n, 44).length) throw new Error("44px 出图失败：" + n);
  rects += S.draw(n, 96).length;
});

if (S.svg("不存在的材料", 96) !== "" || S.draw("不存在的材料", 96).length !== 0) {
  throw new Error("未知材料应返回空值");
}
console.log("SWATCH OK：62 种全覆盖，96px 平均 " + Math.round(rects / names.length) + " 个像素块");
