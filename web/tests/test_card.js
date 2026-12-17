/* 用 node 跑 card.js：往返编解码 + 五组拒绝用例，输出给 validate_web.py 断言。 */
const fs = require("fs");
const path = require("path");
const CARD = require("../card.js");

const dir = path.join(__dirname, "..", "data");
const materials = JSON.parse(fs.readFileSync(path.join(dir, "materials.json"), "utf8"));
const shorts = materials.materials.map((m) => m.short);
const tags = [...new Set(materials.materials.flatMap((m) => m.fails.map((f) => f[0])))].sort();
const subs = Object.keys(materials.sub_tags || {});
const classes = materials.classes || [];
const opts = {
  shorts, tags, subs, classes,
  prop_prefix: materials.prop_prefix || "属性:",
  prop_tags: materials.prop_tags || [],
};

const base = {
  v: 1,
  key: "probe-custom",
  name: "探针卡",
  brief: "测试用",
  weights: { "比强度/比刚度": 0.5, 制造性: 0.5 },
  dir: { 制造性: -1 },
  primary: "比强度/比刚度",
  veto: [["高温性能", 4, "测试否决"]],
  forbid: [tags[0]],
  bias: { [shorts[0]]: [1, "测试修正"] },
};

function reject(label, mutate) {
  const obj = JSON.parse(JSON.stringify(base));
  mutate(obj);
  try {
    CARD.validateCard(obj, opts);
    return [label, "ACCEPTED"];
  } catch (err) {
    return [label, err.message];
  }
}

const out = {};
out.roundtrip = (() => {
  const card = CARD.validateCard(base, opts);
  const text = CARD.encodeCard(card);
  const back = CARD.decodeCard(text);
  const again = back.ok ? CARD.validateCard(back.obj, opts) : null;
  return { len: text.length, equal: JSON.stringify(card) === JSON.stringify(again), card };
})();

out.legacyShort = (() => {
  const r = CARD.validateCard({ ...base, bias: { "CMC SiC/SiC": [1, "旧名"] } }, opts);
  return { ok: true, key: Object.keys(r.bias)[0] };
})();

// 2026-12 起不限制优点修正的材料个数：4 个材料也要能过校验
out.biasFour = (() => {
  const bias = {};
  shorts.slice(0, 4).forEach((s, i) => {
    bias[s] = [0.1, `优点：${tags[i % tags.length]} —— 测试`];
  });
  try {
    const c = CARD.validateCard({ ...JSON.parse(JSON.stringify(base)), bias }, opts);
    return { ok: true, n: Object.keys(c.bias).length };
  } catch (err) {
    return { ok: false, error: err.message };
  }
})();

out.rejects = [
  reject("zero-weights", (o) => (o.weights = { "比强度/比刚度": 0, 制造性: 0 })),
  reject("unknown-tag", (o) => (o.forbid = ["不存在的标签"])),
  reject("unknown-dim", (o) => (o.weights = { 不存在的维度: 1 })),
  reject("long-name", (o) => (o.name = "字".repeat(31))),
  reject("bad-veto-line", (o) => (o.veto = [["高温性能", 6, "超范围"]])),
  reject("bad-dir-value", (o) => (o.dir = { 制造性: 2 })),
  reject("bad-veto-mode", (o) => (o.veto = [["高温性能", "over", 4, "方向写错"]])),
  reject("veto-mode-missing-reason", (o) => (o.veto = [["高温性能", "max", 4]])),
  reject("dir-not-in-weights", (o) => (o.dir = { 导热: -1 })),
];

out.vetoModes = (() => {
  const four = JSON.parse(JSON.stringify(base));
  four.veto = [["硬度", "max", 2, "太硬不贴身"]];
  const three = JSON.parse(JSON.stringify(base));
  three.veto = [["高温性能", 4, "旧格式仍可用"]];
  const a = CARD.validateCard(four, opts).veto[0];
  const b = CARD.validateCard(three, opts).veto[0];
  return { four: a, threeLen: b.length };
})();

out.minimal = (() => {
  try {
    const c = CARD.validateCard({ name: "最小卡", weights: { 导热: 1 } }, opts);
    return { ok: true, primary: c.primary, veto: c.veto.length, forbid: c.forbid.length };
  } catch (err) {
    return { ok: false, error: err.message };
  }
})();

out.migrateCost = (() => {
  const obj = {
    name: "旧卡成本",
    weights: { 成本与可制造: 0.3, 材料单价: 0.2, 制造性: 0.1, 韧性: 0.4 },
    primary: "韧性",
    veto: [["成本与可制造", 2, "旧合并维否决"], ["硬度", "max", 2, "太硬"]],
    forbid: [],
  };
  try {
    const c = CARD.validateCard(obj, opts);
    const sum = Object.values(c.weights).reduce((x, y) => x + y, 0);
    return {
      ok: true,
      migrated: c.migrated === true,
      hasMerged: Object.prototype.hasOwnProperty.call(c.weights, "成本与可制造"),
      price: c.weights["材料单价"],
      make: c.weights["制造性"],
      keys: Object.keys(c.weights).length,
      sum: Math.round(sum * 1000) / 1000,
      vetoLen: c.veto.length,
      vetoDim: c.veto[0] && c.veto[0][0],
    };
  } catch (err) {
    return { ok: false, error: err.message };
  }
})();


out.subForbid = (() => {
  const obj = JSON.parse(JSON.stringify(base));
  obj.forbid = ["水介质腐蚀"];
  try {
    const c = CARD.validateCard(obj, opts);
    return { ok: true, forbid: c.forbid };
  } catch (err) {
    return { ok: false, error: err.message };
  }
})();

// 属性禁项：合法的「属性:绝缘」要过；未登记属性、裸写属性值要报错
out.propForbid = (() => {
  const run = (value) => {
    const obj = JSON.parse(JSON.stringify(base));
    obj.forbid = [value];
    try {
      return CARD.validateCard(obj, opts).forbid;
    } catch (err) {
      return err.message;
    }
  };
  return { ok: run("属性:绝缘"), bad: run("属性:易燃"), bare: run("绝缘") };
})();

// 必须有：只认属性标签，且不许和禁项写同一个值
out.requireProp = (() => {
  const run = (require) => {
    const obj = JSON.parse(JSON.stringify(base));
    obj.require = require;
    try {
      const c = CARD.validateCard(obj, opts);
      return { ok: true, require: c.require };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  };
  const clash = (() => {
    const obj = JSON.parse(JSON.stringify(base));
    obj.forbid = ["属性:绝缘"];
    obj.require = ["属性:绝缘"];
    try {
      CARD.validateCard(obj, opts);
      return "ACCEPTED";
    } catch (err) {
      return err.message;
    }
  })();
  return { good: run(["属性:压电"]), bare: run(["压电"]), bad: run(["属性:易燃"]), clash };
})();

out.classForbid = (() => {
  const obj = JSON.parse(JSON.stringify(base));
  obj.forbid = ["化学腐蚀"];
  try {
    CARD.validateCard(obj, opts);
    return { ok: true };
  } catch (err) {
    return { ok: false, error: err.message };
  }
})();
out.tier = (() => {
  try {
    const a = CARD.validateCard({ name: "价位卡", weights: { 硬度: 1 }, tier: "高档" }, opts);
    const b = CARD.validateCard({ name: "价位卡2", weights: { 硬度: 1 }, tier: "糊弄" }, opts);
    const c = CARD.validateCard({ name: "价位卡3", weights: { 硬度: 1 } }, opts);
    return { ok: true, alias: a.tier, unknown: b.tier, missing: c.tier, tiers: Object.keys(CARD.TIERS) };
  } catch (err) {
    return { ok: false, error: err.message };
  }
})();
out.decodeBroken = CARD.decodeCard("!!!不是base64!!!");
process.stdout.write(JSON.stringify(out));
