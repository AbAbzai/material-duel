/* 一致性测试用：从 stdin 读一组规则卡，用 engine.js 算排名，输出 JSON。
   由 validate_web.py 调用，和 Python 的 score.rank 逐名逐分比对。 */
const fs = require("fs");
const path = require("path");
const DD = require("../engine.js");

const dir = path.join(__dirname, "..", "data");
const data = JSON.parse(fs.readFileSync(path.join(dir, "materials.json"), "utf8"));
DD.configure({ sub_tags: data.sub_tags || {}, classes: data.classes || [] });

const cards = JSON.parse(fs.readFileSync(0, "utf8"));
const out = cards.map((card) => {
  try {
    const { alive, dead } = DD.rank(data.materials, card);
    return {
      alive: alive.map((r) => [r.mat.short, r.score, r.rank]),
      dead: dead.map((r) => [r.mat.short, DD.vetoText(r.veto)]),
    };
  } catch (err) {
    return { error: String(err.message || err) };
  }
});
process.stdout.write(JSON.stringify(out));
