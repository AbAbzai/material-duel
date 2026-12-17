/* 页面逻辑：读 JSON → 场景排名 → 可调规则卡 → 存档/分享 → 材料卡弹层。 */
(() => {
  const COLORS = ["#1F3864", "#2E6B4F", "#A45A1E", "#5B4B8A", "#8C2F39"];

  // 展示工具来自 ui.js，避免同一段画图代码在页面里再写一遍
  const hexA = UI.hexA;
  const radarValue = UI.radarValue;
  const gradeOf = UI.gradeOf;
  const escapeHtml = UI.escapeHtml;
  const colorOf = (m) => COLORS[m.cat] || "#8A8F98";
  const radarCfg = () => ({ dims: radarDims(), labels: radarLabels(), color: colorOf });
  const duelCfg = () => ({ dims: radarDims(), labels: radarLabels(), colorOf });
  const AXIS = ["密度", "高温", "比强度", "尺寸", "导热", "韧性", "疲劳", "成本", "硬度"];
  const radarDims = () => DATA.radar_dims || DATA.dims;
  const radarLabels = () => DATA.radar_labels || AXIS;
  const GRADES = ["无", "很低", "低", "中", "高", "很高"];
  function gradeName(v) {
    const n = Number(v);
    if (!isFinite(n)) return "—";
    if (n >= 4.5) return "很高";
    if (n >= 3.5) return "高";
    if (n >= 2.5) return "中";
    if (n >= 1.5) return "低";
    return "很低";
  }
  const STORE_KEY = "dd.card.v1";
  const $ = (sel) => document.querySelector(sel);

  let DATA = null;
  let SCENES = [];
  let scenesList = [];   // 自定义卡（若有）排在最前
  let custom = null;     // 从链接 / 本机 / 导入得到的规则卡
  let scene = null;
  let draft = null;
  let tags = [];
  let subs = [];
  let classes = [];
  let aiCard = null;     // AI 生成、尚未应用的规则卡

  const COST_DIM = "成本";
  // 成本栏内拆分显示：先归一，避免旧卡 0.6/0.5 这类和为 1.1 的脏数据直接显示
  const splitPair = (sp) => {
    const a = Number((sp || {})["材料单价"] ?? 0.5);
    const b = Number((sp || {})["制造性"] ?? 0.5);
    const t = a + b;
    if (!isFinite(t) || t <= 0) return [0.5, 0.5];
    return [a / t, b / t];
  };
  const clone = (o) => JSON.parse(JSON.stringify(o));
  // 场景统一成 9 键（成本一栏）+ cost_split，旧场景/旧卡在这里一次性迁移
  const prepScene = (sc) => {
    const base = clone(sc);
    try {
      return DD.normalizeCard(base);
    } catch (err) {
      return base;
    }
  };

  function cardOpts() {
    return {
      shorts: DATA ? DATA.materials.map((m) => m.short) : [],
      tags, subs, classes,
      prop_prefix: (DATA && DATA.prop_prefix) || "属性:",
      prop_tags: (DATA && DATA.prop_tags) || [],
    };
  }

  /* ---------- 启动 ---------- */

  // 价格档位下拉：选项来自 rules，避免 HTML 与 Python 各写一份
  function fillTiers() {
    const sel = $("#aiTier");
    const tiers = (DATA && DATA.rules && DATA.rules.tiers) || null;
    if (!sel || !tiers) return;
    const hint = { 入门: "9.9 包邮、一次性耗材", 大众: "家电、普通工业件", 中端: "专业设备", 高端: "万元级、专业器材", 奢侈: "收藏品、航天/医疗" };
    sel.innerHTML = '<option value="">自动（由模型判断）</option>' +
      Object.keys(tiers).map((t) => `<option value="${t}">${t}：${hint[t] || ""}</option>`).join("");
  }

  async function boot() {
    try {
      const [m, s] = await Promise.all([
        fetch("./data/materials.json").then((r) => r.json()),
        fetch("./data/scenes.json").then((r) => r.json()),
      ]);
      DATA = m;
      if (CARD && CARD.configure) CARD.configure(DATA.rules);   // 常量单一来源：materials.json 的 rules 块
      SCENES = s.scenes;
      fillTiers();
      tags = [...new Set(DATA.materials.flatMap((x) => x.fails.map((f) => f[0])))].sort((a, b) =>
        a.localeCompare(b, "zh")
      );
      subs = DATA.subs || [];
      classes = DATA.classes || [];
      DD.configure({ sub_tags: DATA.sub_tags || {}, classes, prop_prefix: DATA.prop_prefix || "属性:", prop_tags: DATA.prop_tags || [] });
    } catch (err) {
      $("#brief").textContent =
        "数据没读出来。浏览器直接打开本地文件时通常不允许读 JSON —— 请在 斗蛐蛐 目录运行 python -m http.server 8000，再访问 http://localhost:8000/web/";
      return;
    }

    loadFromLinkOrStore();
    buildSceneList();

    $("#scene").addEventListener("change", () => {
      const sel = $("#scene");
      scene = scenesList[Number(sel.value)];
      draft = prepScene(scene);
      closeDetail();
      buildEditor();
      renderAll();
      syncAnalyzeBtn();
      renderAnalyzeDiff(null, null); // 换场景后排名分析区那句回灌说明作废
    });
    $("#closeBtn").addEventListener("click", closeDetail);
    $("#q").addEventListener("input", (e) => {
      query = e.target.value.trim().toLowerCase();
      renderTable(activeScene());
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && document.activeElement !== $("#q") && !/^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName)) {
        e.preventDefault();
        $("#q").focus();
      }
      if (e.key === "Escape" && document.activeElement === $("#q")) {
        $("#q").value = "";
        query = "";
        renderTable(activeScene());
        $("#q").blur();
      }
    });
    $("#modal").addEventListener("click", (e) => {
      if (e.target === $("#modal")) closeDetail();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeDetail();
    });
    $("#toggleEditor").addEventListener("click", () => {
      const box = $("#editor");
      box.hidden = !box.hidden;
      $("#toggleEditor").textContent = box.hidden ? "调整这场" : "收起调整";
    });
    $("#resetBtn").addEventListener("click", () => {
      draft = prepScene(scene);
      buildEditor();
      renderAll();
      setStatus("已还原到原始参数");
    });
    $("#copyBtn").addEventListener("click", copyCardJson);
    $("#saveBtn").addEventListener("click", saveLocal);
    $("#clearBtn").addEventListener("click", clearLocal);
    $("#linkBtn").addEventListener("click", copyLink);
    $("#importBtn").addEventListener("click", importCard);
    $("#aiBtn").addEventListener("click", aiGenerate);
    $("#aiText").addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") aiGenerate();
    });

    $("#scene").value = "0";
    scene = scenesList[0];
    draft = prepScene(scene);
    buildEditor();
    buildDuel();
    renderAll();
  }

  function buildSceneList() {
    scenesList = (custom ? [custom] : []).concat(SCENES);
    const sel = $("#scene");
    sel.innerHTML = scenesList
      .map((s, i) => `<option value="${i}">${s.key && s.key.endsWith("-custom") ? "自定义 · " : ""}${s.name}</option>`)
      .join("");
    sel.value = "0";
  }

  function loadFromLinkOrStore() {
    const hash = (location.hash || "").replace(/^#/, "");
    if (hash.startsWith("c=")) {
      const res = CARD.decodeCard(hash.slice(2));
      if (!res.ok) {
        setWarn("链接无效：" + res.error + "（已回到默认场景）");
        return;
      }
      try {
        custom = CARD.validateCard(res.obj, cardOpts());
        custom.key = (custom.key || "custom") + "-custom";
        setStatus("已从链接载入规则卡");
        return;
      } catch (err) {
        setWarn("链接里的规则卡不合法：" + err.message + "（已回到默认场景）");
        return;
      }
    }
    let raw = null;
    try {
      raw = localStorage.getItem(STORE_KEY);
    } catch (err) {
      raw = null;
    }
    if (!raw) return;
    try {
      custom = CARD.validateCard(JSON.parse(raw), cardOpts());
      custom.key = (custom.key || "custom") + "-custom";
    } catch (err) {
      setWarn("本机保存的规则卡读不出来：" + err.message);
    }
  }

  /* ---------- 当前生效场景 ---------- */

  function activeScene() {
    // 只保留合法权重键，防止编辑器里残留的 undefined 之类的脏键混进算分
    const ok = new Set([...(DATA.weight_dims || DATA.dims || []), COST_DIM]);
    const clean = {};
    for (const [k, v] of Object.entries(draft.weights || {})) {
      if (ok.has(k) && Number(v) > 0) clean[k] = Number(v);
    }
    const norm = DD.normalizeWeights(clean);
    const split = draft.cost_split || (DATA.cost_split_default || { 材料单价: 0.5, 制造性: 0.5 });
    const base = norm ? { ...draft, weights: norm } : { ...draft, weights: draft.weights };
    return { ...base, cost_split: split };
  }

  function weightOk() {
    return DD.normalizeWeights(draft.weights) !== null;
  }

  function currentCard() {
    const sc = activeScene();
    return CARD.validateCard(
      {
        v: 1,
        key: (sc.key || "custom").replace(/-custom$/, "") + "-custom",
        name: sc.name,
        brief: sc.brief || "",
        tier: sc.tier || null,
        weights: sc.weights,
        cost_split: sc.cost_split,
        primary: sc.primary,
        veto: sc.veto || [],
        forbid: sc.forbid || [],
        require: sc.require || [],
        bias: sc.bias || {},
        dir: sc.dir || {},
        expect: sc.expect || "",
      },
      cardOpts()
    );
  }

  /* ---------- 渲染 ---------- */

  window.getData = () => DATA;

  function renderAll() {
    const sc = activeScene();
    renderMeta(sc);
    renderTable(sc);
    syncEditorUi();
    markDuelStale();
  }

  function renderMeta(sc) {
    $("#brief").textContent = sc.brief || "";
    $("#weights").innerHTML = Object.entries(sc.weights)
      .sort((a, b) => b[1] - a[1])
      .map(([dim, w]) => {
        const rev = sc.dir && sc.dir[dim] === -1;
        let label = dim;
        if (dim === COST_DIM) {
          const [a, b] = splitPair(sc.cost_split);
          label = `成本（单价 ${a.toFixed(2)} · 制造 ${b.toFixed(2)}）`;
        } else if (dim === "成本与可制造") {
          label = "成本（旧）→已拆分";
        }
        return `<span class="chip${rev ? " rev" : ""}"><b>${rev ? "↓ " : ""}${escapeHtml(label)}</b><i>${w.toFixed(2)}</i></span>`;
      })
      .join("");
    const veto = (sc.veto || []).map((item) => {
      const four = item.length >= 4;
      const dim = item[0];
      const mode = four ? item[1] : "min";
      const line = four ? item[2] : item[1];
      const reason = four ? item[3] : item[2];
      return `<li><b>${dim}</b> ${mode === "max" ? "高于" : "低于"} <b>${gradeName(line)}</b> 出局 —— ${reason}</li>`;
    });
    const forbid =
      sc.forbid && sc.forbid.length
        ? `<li>命中禁项（标签或小类）即出局：${sc.forbid
            .map((v) => forbidLabel(v))
            .join("、")}（有对策的不算）</li>`
        : "";
    const must =
      sc.require && sc.require.length
        ? `<li>必须有（缺了即出局）：${sc.require.map((v) => forbidLabel(v)).join("、")}</li>`
        : "";
    $("#veto").innerHTML = `<ul>${veto.join("")}${forbid}${must}</ul>`;
    $("#expect").textContent = sc.expect ? `预期：${sc.expect}` : "预期：—";
    const spEl = $("#weightRows input[data-split='材料单价']");
    if (spEl) {
      const sp = draft.cost_split || { 材料单价: 0.5, 制造性: 0.5 };
      spEl.value = String(sp["材料单价"] ?? 0.5);
      spEl.parentElement.querySelector(".sval").textContent = Number(sp["材料单价"] ?? 0.5).toFixed(1);
      const mEl = $("#weightRows input[data-split='制造性']");
      mEl.value = String(sp["制造性"] ?? 0.5);
      mEl.parentElement.querySelector(".sval").textContent = Number(sp["制造性"] ?? 0.5).toFixed(1);
    }
    const biases = Object.entries(sc.bias || {});
    $("#biasNote").innerHTML = biases.length
      ? "修正说明：" + biases
          .map(([short, pair]) => biasText(short, pair[0], pair[1]))
          .join("；")
      : "本场景没有 ±1 修正。";
  }

  const BIAS_CATS = ["工艺成熟度", "供应与价格", "规范强制", "装配与维护", "服役经验"];
  function biasText(short, v, why) {
    const t = String(why || "");
    const tag = t.startsWith("优点：") ? t.slice(3).split(/——|--|—/)[0].trim() : "";
    const body = t.startsWith("优点：") ? t.slice(3).split(/——|--|—/).slice(1).join("——").trim() : t;
    const num = Number(v) > 0 ? "+" + Number(v).toFixed(2) : "—";
    return `${escapeHtml(short)} ${num}${tag ? " · " + escapeHtml(tag) : ""} —— ${escapeHtml(body)}`;
  }

  let query = "";

  function haystack(mat) {
    const cats = (DATA.categories || [])[mat.cat] || "";
    const fails = (mat.fails || []).map((f) => f[0]).join(" ");
    return [mat.short, mat.name, cats, mat.strong, mat.weak, fails].join(" ").toLowerCase();
  }

  function matched(r) {
    if (!query) return true;
    return haystack(r.mat).includes(query);
  }

  // 空榜兜底（最简版）：只提示、不改卡。逐条否决各让一步，看能救回几种材料。
  function vetoLiftHint(sc) {
    const veto = sc.veto || [];
    const out = [];
    veto.forEach((v, i) => {
      if (!Array.isArray(v) || !v.length) return;
      const dim = v[0];
      const mode = v.length >= 4 ? v[1] : "min";
      const line = Number(v.length >= 4 ? v[2] : v[1]);
      if (!dim || !isFinite(line)) return;
      const count = (to) => {
        if (to < 1 || to > 5) return -1;
        const trial = Object.assign({}, sc, {
          veto: veto.map((x, j) => (j === i ? [dim, mode, to, (x[3] || "")] : x)),
        });
        return DD.rank(DATA.materials, trial).alive.length;
      };
      const step = mode === "max" ? line + 1 : line - 1;
      const full = mode === "max" ? 5 : 1;
      out.push({ dim, mode, line, step, n: count(step), full, nFull: count(full) });
    });
    if (!out.length) {
      return "空榜：没有可放宽的门槛 —— 先看「必须有」是不是写多了，或禁项把候选全毙了。";
    }
    out.sort((x, y) => y.n - x.n || y.nFull - x.nFull);
    if (out[0].n > 0) {
      const top = out
        .filter((h) => h.n > 0)
        .slice(0, 2)
        .map((h) => `${h.dim} ${h.mode === "max" ? "≤" : "≥"} ${gradeName(h.line)} → ${gradeName(h.step)} 能回来 ${h.n} 种`)
        .join("；");
      return `空榜：门槛太严。${top}。`;
    }
    const far = out.find((h) => h.nFull > 0);
    if (far) {
      return `空榜：只让一档不够。把 ${far.dim} 放宽到 ${far.mode === "max" ? "≤ " : "≥ "}${gradeName(far.full)} 能回来 ${far.nFull} 种。`;
    }
    return "空榜：逐条门槛全放宽也救不回材料 —— 先看「必须有」是不是写多了，或禁项把候选全毙了。";
  }

  function renderTable(sc) {
    const { alive: aliveAll, dead: deadAll } = DD.rank(DATA.materials, sc);
    const alive = aliveAll.filter(matched);
    const dead = deadAll.filter(matched);
    const hit = alive.length + dead.length;
    const row = (r, isDead) => {
      const rank = isDead ? "—" : r.rank;
      const dims = DD.topDims(sc, 2)
        .map((d) => `${d.dim} ${gradeName(DD.dimScore(r.mat, d.dim))}`)
        .join(" ｜ ");
      const bias = r.bias > 0 ? `+${Number(r.bias).toFixed(2)}` : "—";
      const biasTitle = r.bias ? ` title="${r.biasReason}"` : "";
      const status = isDead ? DD.vetoText(r.veto) : "进榜";
      return `<tr class="${isDead ? "dead" : ""}" data-id="${r.mat.short}">
        <td class="num">${rank}</td>
        <td class="mat"><span class="dot" style="background:${COLORS[r.mat.cat]}"></span>${r.mat.short}</td>
        <td class="num">${r.score.toFixed(2)}</td>
        <td class="dims">${dims}</td>
        <td class="num bias"${biasTitle}>${bias}</td>
        <td class="status">${status}</td>
      </tr>`;
    };
    $("#tbody").innerHTML =
      alive.map((r) => row(r, false)).join("") + dead.map((r) => row(r, true)).join("");
    $("#qcount").textContent = query ? `命中 ${hit} / ${DATA.materials.length}` : "";
    const emptyHint = weightOk() && !aliveAll.length ? " " + vetoLiftHint(sc) : "";
    $("#summary").textContent = weightOk()
      ? `有效候选 ${aliveAll.length} / ${DATA.materials.length}，出局 ${deadAll.length}。点任意一行看材料卡。` + emptyHint
      : "权重全为 0，先给至少一维加分。";
    if (!alive.length && !dead.length) {
      $("#tbody").innerHTML = `<tr><td colspan="6" class="muted">没有匹配「${escapeHtml(query)}」的材料。</td></tr>`;
    }
    $("#tbody")
      .querySelectorAll("tr")
      .forEach((tr) => tr.addEventListener("click", () => openDetail(tr.dataset.id)));
  }

  /* ---------- 编辑器 ---------- */

  function buildEditor() {
    if (!buildEditor.meritBound) {
      buildEditor.meritBound = true;
      const add = $("#meritAdd");
      if (add) add.addEventListener("click", addMerit);
      const list = $("#meritList");
      if (list)
        list.addEventListener("click", (e) => {
          const btn = e.target.closest("[data-remove]");
          if (btn) removeMerit(btn.dataset.remove);
        });
    }
    const dims = DATA.weight_dims || ["密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性", "导热", "韧性", "疲劳寿命", "成本", "硬度"];
    $("#weightRows").innerHTML = dims
      .map(
        (dim) => `<div class="wrow" data-dim="${dim}">
          <label>${dim}</label>
          <input type="range" min="0" max="1" step="0.05" data-dim="${dim}" />
          <span class="wval">0.00 · 0%</span>
          <button class="dirbtn" type="button" data-dim="${dim}" title="反向计分（越低越好）">↑</button>
          ${
            dim === COST_DIM
              ? `<div class="splitrow">
            <label>料费 <input type="range" min="0" max="1" step="0.1" data-split="材料单价" /><i class="sval">0.5</i></label>
            <label>工艺 <input type="range" min="0" max="1" step="0.1" data-split="制造性" /><i class="sval">0.5</i></label>
          </div>`
              : ""
          }
        </div>`
      )
      .join("");

    $("#vetoRows").innerHTML = (DATA.veto_dims || ["密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性", "导热", "韧性", "疲劳寿命", "硬度"])
      .map(
        (dim) => `<div class="vrow" data-dim="${dim}">
          <label>${dim}</label>
          <select class="vmode" data-dim="${dim}"><option value="min">低于</option><option value="max">高于</option></select>
          <select class="vlevel" data-dim="${dim}">${GRADES.map((g) => `<option>${g}</option>`).join("")}</select>
        </div>`
      )
      .join("");

    const subTags = (DATA && DATA.sub_tags) || {};
    const subClass = (DATA && DATA.sub_class) || {};
    $("#tagRows").innerHTML = (classes.length ? classes : ["未分类"])
      .map((cls) => {
        const rows = subs
          .filter((sub) => subClass[sub] === cls)
          .map((sub) => {
            const members = (subTags[sub] || [])
              .map((t) => `<label class="trow tchild"><input type="checkbox" value="${t}" /><span>${t}</span></label>`)
              .join("");
            return `<div class="tgroup"><label class="trow"><input type="checkbox" value="${sub}" /><span>${sub}</span></label>${members}</div>`;
          })
          .join("");
        return rows ? `<div class="tclass">${cls}</div>${rows}` : "";
      })
      .join("");

    // 属性标签（中性事实）：只做硬筛，不参与打分；卡里必须带「属性:」前缀
    const propTags = (DATA && DATA.prop_tags) || [];
    const propPrefix = (DATA && DATA.prop_prefix) || "属性:";
    if (propTags.length) {
      $("#tagRows").insertAdjacentHTML(
        "beforeend",
        `<div class="tclass">属性（中性事实）</div>` +
          propTags
            .map((t) => {
              const v = `${propPrefix}${t}`;
              return (
                `<label class="trow prop"><input type="checkbox" data-kind="forbid" value="${v}" /><span>${v}</span>` +
                `<span class="must"><input type="checkbox" data-kind="require" value="${v}" /><span>必须有</span></span></label>`
              );
            })
            .join("")
      );
    }

    $("#weightRows")
      .querySelectorAll("input[type=range][data-dim]")
      .forEach((el) =>
        el.addEventListener("input", () => {
          draft.weights[el.dataset.dim] = Number(el.value);
          closeDetail();
          renderAll();
        })
      );
    $("#weightRows")
      .querySelectorAll("input[data-split]")
      .forEach((el) =>
        el.addEventListener("input", () => {
          const a = Number($("#weightRows input[data-split='材料单价']").value);
          const p = Math.round(a * 10) / 10;
          draft.cost_split = { 材料单价: p, 制造性: Math.round((1 - p) * 10) / 10 };
          closeDetail();
          renderAll();
        })
      );
    $("#weightRows")
      .querySelectorAll(".dirbtn")
      .forEach((el) =>
        el.addEventListener("click", () => {
          const dim = el.dataset.dim;
          draft.dir = draft.dir || {};
          if (draft.dir[dim] === -1) delete draft.dir[dim];
          else draft.dir[dim] = -1;
          closeDetail();
          renderAll();
        })
      );
    $("#vetoRows")
      .querySelectorAll("select")
      .forEach((el) =>
        el.addEventListener("change", () => {
          applyVeto();
          closeDetail();
          renderAll();
        })
      );
    $("#tagRows")
      .querySelectorAll("input[type=checkbox]")
      .forEach((el) =>
        el.addEventListener("change", () => {
          const must = [...$("#tagRows").querySelectorAll('input[data-kind="require"]:checked')].map((x) => x.value);
          // 同一属性既禁又必须 = 没有材料可选：勾上「必须有」就自动取消对应的禁项
          const conflict = [];
          for (const v of must) {
            $("#tagRows")
              .querySelectorAll('input[data-kind="forbid"]')
              .forEach((b) => {
                if (b.value === v && b.checked) {
                  b.checked = false;
                  conflict.push(v);
                }
              });
          }
          const checked = [...$("#tagRows").querySelectorAll("input[type=checkbox]:checked")]
            .filter((b) => b.dataset.kind !== "require")
            .map((x) => x.value);
          const chosenSubs = checked.filter((v) => (DATA.sub_tags || {})[v]);
          const covered = new Set(chosenSubs.flatMap((v) => DATA.sub_tags[v]));
          draft.forbid = checked.filter((v) => (DATA.sub_tags || {})[v] || !covered.has(v));
          draft.require = must;
          if (conflict.length) setWarn("同一属性不能既禁项又必须有：" + conflict.join("、") + "，已改成必须有");
          closeDetail();
          renderAll();
        })
      );
  }

  // 优点修正：同一材料可加多条，自动合并；单材料 ≤ 0.80，材料个数不限
  function meritRows() {
    const tiers = DATA.merit_tags || {};
    const bonus = DATA.merit_bonus || {};
    const out = [];
    (DATA.materials || []).forEach((m) =>
      (m.merits || []).forEach((tag) => {
        const tier = tiers[tag] || 1;
        out.push({ short: m.short, tag, bonus: Number(bonus[String(tier)] ?? 0.1) });
      })
    );
    return out;
  }

  function renderMerit() {
    const sel = $("#meritPick");
    const list = $("#meritList");
    if (!sel || !list) return;
    const cur = sel.value;
    sel.innerHTML = meritRows()
      .map((r) => `<option value="${escapeHtml(r.short)}|${escapeHtml(r.tag)}">${escapeHtml(r.short)} · ${escapeHtml(r.tag)}（+${r.bonus.toFixed(2)}）</option>`)
      .join("");
    if (cur) sel.value = cur;
    const bias = draft.bias || {};
    const chips = Object.entries(bias).map(
      ([short, v]) =>
        `<span class="mchip">${escapeHtml(short)} +${Number(v[0]).toFixed(2)} · ${escapeHtml(meritTagsIn(v[1]).join("、"))}<button type="button" data-remove="${escapeHtml(short)}" title="删掉这条">×</button></span>`
    );
    list.innerHTML = chips.join("") || `<span class="hint">未加修正</span>`;
  }

  function meritTagsIn(why) {
    let t = String(why || "").replace(/^优点：/, "");
    t = t.split("——")[0].split("--")[0];
    // 「可粘/复合」本身是一个标签，先认整词，认不出再按 / 拆（与 prompt.py 的 merit_tags_in 一致）
    const tiers = DATA.merit_tags || {};
    const out = [];
    for (const part of t.split(/[、,，]/).map((x) => x.trim()).filter(Boolean)) {
      if (part in tiers) { out.push(part); continue; }
      for (const q of part.split("/").map((x) => x.trim())) if (q in tiers) out.push(q);
    }
    return out;
  }

  function meritSum(tags) {
    const tiers = DATA.merit_tags || {};
    const bonus = DATA.merit_bonus || {};
    return tags.reduce((a, t) => a + Number(bonus[String(tiers[t] || 1)] ?? 0.1), 0);
  }

  function addMerit() {
    const sel = $("#meritPick");
    if (!sel || !sel.value) return;
    const [short, tag] = sel.value.split("|");
    const mat = (DATA.materials || []).find((m) => m.short === short);
    if (!mat || !(mat.merits || []).includes(tag)) return setWarn("该材料没有这个优点");
    draft.bias = draft.bias || {};
    const cur = draft.bias[short];
    const tags = cur ? meritTagsIn(cur[1]) : [];
    if (tags.includes(tag)) return setWarn("这条已经加过了");
    const next = [...tags, tag];
    const sum = meritSum(next);
    if (sum > 0.8001) return setWarn(`该材料优点合计不能超过 0.80（加上是 ${sum.toFixed(2)}）`);
    draft.bias[short] = [Math.round(sum * 100) / 100, `优点：${next.join("、")} —— 手动指定`];
    setWarn("");
    closeDetail();
    renderAll();
  }

  function removeMerit(short) {
    if (draft.bias) delete draft.bias[short];
    setWarn("");
    closeDetail();
    renderAll();
  }

  function applyVeto() {
    const keep = new Map((draft.veto || []).map((item) => {
      const four = item.length >= 4;
      return [item[0], { mode: four ? item[1] : "min", line: four ? item[2] : item[1], reason: four ? item[3] : item[2] }];
    }));
    const next = [];
    $("#weightRows")
      .querySelectorAll(".dirbtn")
      .forEach((el) =>
        el.addEventListener("click", () => {
          const dim = el.dataset.dim;
          draft.dir = draft.dir || {};
          if (draft.dir[dim] === -1) delete draft.dir[dim];
          else draft.dir[dim] = -1;
          closeDetail();
          renderAll();
        })
      );
    $("#vetoRows")
      .querySelectorAll(".vrow")
      .forEach((row) => {
        const dim = row.dataset.dim;
        const modeEl = row.querySelector(".vmode");
        const levelEl = row.querySelector(".vlevel");
        if (!levelEl || levelEl.value === "无") return;
        const mode = modeEl ? modeEl.value : "min";
        const line = DD.SCORE[levelEl.value];
        const old = keep.get(dim);
        const reason = old && old.line === line && old.mode === mode ? old.reason : "（手动设定）";
        next.push([dim, mode, line, reason]);
      });
    draft.veto = next;
  }

  function syncEditorUi() {
    renderMerit();
    const norm = DD.normalizeWeights(draft.weights);
    $("#weightRows")
      .querySelectorAll("input[type=range][data-dim]")
      .forEach((el) => {
        const dim = el.dataset.dim;
        const w = draft.weights[dim] || 0;
        el.value = String(w);
        const pct = norm && norm[dim] ? (norm[dim] * 100).toFixed(0) + "%" : "0%";
        const what = el.parentElement.querySelector(".wval");
        if (dim === COST_DIM) {
          const [sa, sb] = splitPair(draft.cost_split);
          what.textContent = `${w.toFixed(2)} · ${pct} · 单价 ${sa.toFixed(2)} / 制造 ${sb.toFixed(2)}`;
        } else {
          what.textContent = `${w.toFixed(2)} · ${pct}`;
        }
        const btn = el.parentElement.querySelector(".dirbtn");
        if (btn) {
          const rev = draft.dir && draft.dir[dim] === -1;
          btn.textContent = rev ? "↓" : "↑";
          btn.classList.toggle("on", rev);
          btn.title = rev ? "反向计分：越低越好（点击恢复）" : "正向计分：越高越好（点击反向）";
        }
      });

    const vetoByDim = new Map((draft.veto || []).map((item) => {
      const four = item.length >= 4;
      return [item[0], { mode: four ? item[1] : "min", level: gradeOf(four ? item[2] : item[1]) }];
    }));
    $("#weightRows")
      .querySelectorAll(".dirbtn")
      .forEach((el) =>
        el.addEventListener("click", () => {
          const dim = el.dataset.dim;
          draft.dir = draft.dir || {};
          if (draft.dir[dim] === -1) delete draft.dir[dim];
          else draft.dir[dim] = -1;
          closeDetail();
          renderAll();
        })
      );
    $("#vetoRows")
      .querySelectorAll(".vrow")
      .forEach((row) => {
        const v = vetoByDim.get(row.dataset.dim);
        const modeEl = row.querySelector(".vmode");
        const levelEl = row.querySelector(".vlevel");
        if (modeEl) modeEl.value = v ? v.mode : "min";
        if (levelEl) levelEl.value = v ? v.level : "无";
      });

    const forbid = new Set(draft.forbid || []);
    const must = new Set(draft.require || []);
    $("#tagRows")
      .querySelectorAll("input[type=checkbox]")
      .forEach((el) => {
        el.checked = el.dataset.kind === "require" ? must.has(el.value) : forbid.has(el.value);
      });

    const ok = weightOk();
    $("#copyBtn").disabled = !ok;
    $("#saveBtn").disabled = !ok;
    $("#linkBtn").disabled = !ok;
    $("#editorWarn").textContent = ok ? "" : "权重全为 0：先给至少一维加分，否则没法排名和导出。";
  }

  function setStatus(msg) {
    $("#editorStatus").textContent = msg;
    clearTimeout(setStatus.t);
    setStatus.t = setTimeout(() => ($("#editorStatus").textContent = ""), 2800);
  }

  function setWarn(msg) {
    $("#editorWarn").textContent = msg;
  }

  /* ---------- 存档与分享 ---------- */

  function cardText() {
    return JSON.stringify(currentCard(), null, 2);
  }

  async function copyCardJson() {
    const text = cardText();
    try {
      await navigator.clipboard.writeText(text);
      setStatus("规则卡 JSON 已复制");
    } catch (err) {
      $("#importText").value = text;
      setStatus("剪贴板不可用，已放到下方文本框");
    }
  }

  function saveLocal() {
    let card;
    try {
      card = currentCard();
    } catch (err) {
      setWarn("保存失败：" + err.message);
      return;
    }
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(card));
      setStatus("已保存到本机，刷新后仍会用这张卡");
    } catch (err) {
      setWarn("本机保存不可用，请用「复制链接」");
    }
  }

  function clearLocal() {
    try {
      localStorage.removeItem(STORE_KEY);
    } catch (err) {
      /* 忽略 */
    }
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
    custom = null;
    buildSceneList();
    scene = scenesList[0];
    draft = prepScene(scene);
    buildEditor();
    renderAll();
    setStatus("已清除本机保存");
  }

  async function copyLink() {
    let url;
    try {
      const hash = "#c=" + CARD.encodeCard(currentCard());
      location.hash = hash;
      url = location.origin + location.pathname + hash;
    } catch (err) {
      setWarn("生成链接失败：" + err.message);
      return;
    }
    try {
      await navigator.clipboard.writeText(url);
      setStatus("链接已复制，打开即是这张卡");
    } catch (err) {
      $("#linkBox").value = url;
      $("#linkBox").hidden = false;
      setStatus("剪贴板不可用，已显示链接");
    }
  }

  function applyCard(obj) {
    const card = CARD.validateCard(obj, cardOpts());
    card.key = (card.key || "custom").replace(/-custom$/, "") + "-custom";
    custom = card;
    buildSceneList();
    scene = scenesList[0];
    draft = prepScene(scene);
    buildEditor();
    buildDuel();
    renderAll();
    setWarn("");
  }

  function importCard() {
    const raw = $("#importText").value.trim();
    if (!raw) {
      setWarn("先把规则卡 JSON 粘进文本框");
      return;
    }
    let obj;
    try {
      obj = JSON.parse(raw);
    } catch (err) {
      setWarn("不是合法 JSON");
      return;
    }
    try {
      applyCard(obj);
      setStatus("导入成功，已切换为自定义场景");
    } catch (err) {
      setWarn("导入失败：" + err.message);
    }
  }

  /* ---------- AI 生成场景卡 ---------- */

  function aiAliveCount() {
    const norm = DD.normalizeWeights(aiCard.weights);
    const sc = { ...aiCard, weights: norm || aiCard.weights };
    try {
      return DD.rank(DATA.materials, sc).alive.length;
    } catch (err) {
      return null;
    }
  }

  async function aiGenerate() {
    const text = $("#aiText").value.trim();
    const msg = $("#aiMsg");
    const btn = $("#aiBtn");
    msg.className = "";
    msg.textContent = "";
    if (!text) {
      msg.className = "bad";
      msg.textContent = "先写一句场景描述，例如「海边盐雾环境里的承力支架」。";
      return;
    }
    btn.disabled = true;
    const label = btn.textContent;
    btn.textContent = "生成中…";
    $("#aiPreview").hidden = true;
    aiCard = null;
    try {
      const resp = await fetch("/api/scene", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          tier: $("#aiTier").value || undefined,
          mode: ($("#aiMode") || {}).value || undefined,
        }),
      });
      const data = await resp.json().catch(() => null);
      if (!data) throw new Error("后端没返回 JSON（python web/server.py 起了吗？）");
      if (!data.ok) {
        const e = data.error || {};
        msg.className = "bad";
        msg.textContent = (e.message || "生成失败") + (e.hint ? "：" + e.hint : "");
        return;
      }
      aiCard = CARD.validateCard(data.card, cardOpts());
      renderAiPreview(aiCard, data.rationale || [], data.raw_card);
      renderAnalyzeDiff(data.raw_card, aiCard);
    const ab = $("#analyzeBtn");
    if (ab) ab.disabled = false;
      const bits = [];
      if (data.model) bits.push("模型：" + data.model);
      if (data.cached) bits.push("缓存命中，没有重复调用");
      const MODE_LABEL = { auto: "智能（最多补问 1 轮）", deep: "深度（多问 1–2 轮）", clean: "干净（不回灌）" };
      if (data.mode) bits.push("出卡：" + (MODE_LABEL[data.mode] || data.mode));
      msg.textContent = bits.join(" · ");
    } catch (err) {
      msg.className = "bad";
      msg.textContent = "生成失败：" + err.message;
    } finally {
      btn.disabled = false;
      btn.textContent = label;
    }
  }

  function syncAnalyzeBtn() {
    const ab = $("#analyzeBtn");
    if (ab) ab.disabled = !DATA || !DATA.materials;
  }

  function renderAnalysis(rep) {
    const out = $("#analyzeOut");
    if (!out) return;
    out.hidden = false;
    const cls = { "合理": "ok", "可疑": "warn", "不合理": "bad" };
    const rows = (rep.items || [])
      .map(
        (x, i) =>
          `<li><b class="${cls[x.verdict] || ""}">${i + 1}. ${escapeHtml(x.short)} — ${escapeHtml(
            x.verdict
          )}</b>：${escapeHtml(x.why || "")}</li>`
      )
      .join("");
    out.innerHTML =
      `<p class="ai-line"><b>${escapeHtml(rep.summary || "")}</b>${
        rep.source === "local" ? "（本地体检，非模型分析）" : ""
      }</p>` + (rows ? `<ul class="ai-why">${rows}</ul>` : "");
  }

  // 回灌前后差了多少：AI 预览的「改了什么」块与排名分析区顶部那句共用同一份统计
  function diffStats(raw, card) {
    const empty = { wrow: [], newGates: [], newForbid: [], newBias: [], prim: "", head: "", n: 0 };
    if (!raw || !raw.weights) return empty;
    const ow = raw.weights || {};
    const nw = card.weights || {};
    const tie = (v) => {
      if (!Array.isArray(v)) return null;
      return v.length >= 4
        ? { dim: v[0], mode: v[1], line: v[2], why: v[3] }
        : { dim: v[0], mode: "min", line: v[1], why: v[2] || "" };
    };
    const wrow = [...new Set([...Object.keys(ow), ...Object.keys(nw)])]
      .map((d) => [d, Number(ow[d] || 0), Number(nw[d] || 0)])
      .filter((r) => Math.abs(r[2] - r[1]) >= 0.005)
      .sort((a, b) => Math.abs(b[2] - b[1]) - Math.abs(a[2] - a[1]));
    const oldSet = new Set(
      (raw.veto || []).map(tie).filter(Boolean).map((g) => g.dim + "|" + g.mode + "|" + g.line)
    );
    const newGates = (card.veto || [])
      .map(tie)
      .filter(Boolean)
      .filter((g) => !oldSet.has(g.dim + "|" + g.mode + "|" + g.line));
    const oldF = new Set(raw.forbid || []);
    const newForbid = (card.forbid || []).filter((t) => !oldF.has(t));
    const newBias = Object.entries(card.bias || {}).filter(([k]) => !(raw.bias || {})[k]);
    const prim =
      raw.primary && raw.primary !== card.primary
        ? `<li>主维：${escapeHtml(raw.primary)} → ${escapeHtml(card.primary)}</li>`
        : "";
    const head = [
      wrow.length ? `权重 ${wrow.length} 处` : "",
      newGates.length ? `补门槛 ${newGates.length} 条` : "",
      newForbid.length ? `禁项 ${newForbid.length} 个` : "",
      newBias.length ? `优点分 ${newBias.length} 个` : "",
    ]
      .filter(Boolean)
      .join(" · ");
    const n = wrow.length + newGates.length + newForbid.length + newBias.length;
    return { wrow, newGates, newForbid, newBias, prim, head, n };
  }

  // 回灌前后对比：模型第一版 → 终版，权重变化 + 回灌补上的门槛/禁项/优点分
  function diffBlock(raw, card) {
    if (!raw || !raw.weights) return "";
    const st = diffStats(raw, card);
    const li =
      st.wrow
        .map(([d, a, b]) => `<li>${escapeHtml(d)} 权重 ${a.toFixed(2)} → <b>${b.toFixed(2)}</b></li>`)
        .join("") +
      st.newGates
        .map(
          (g) =>
            `<li>补门槛：${escapeHtml(g.dim)} ${g.mode === "max" ? "不高于" : "不低于"}「${GRADES[g.line] || g.line}」${g.why ? "（" + escapeHtml(g.why) + "）" : ""}</li>`
        )
        .join("") +
      st.newForbid.map((t) => `<li>加禁项：${escapeHtml(t)}</li>`).join("") +
      st.newBias
        .map(([k, p]) => `<li>加优点分：${escapeHtml(k)} +${Number(p[0]).toFixed(2)}${p[1] ? "（" + escapeHtml(p[1]) + "）" : ""}</li>`)
        .join("");
    const summary = st.n ? `回灌改了什么：${st.head}` : "回灌：这一版没改（模型第一遍就写对了）";
    return (
      `<details class="ai-diff"><summary>${escapeHtml(summary)}</summary>` +
      `<p class="ai-line">模型第一版 → 回灌后终版；数字是这个维度的权重（合计 1）。</p>` +
      (li || st.prim ? `<ul class="ai-why">${li}${st.prim}</ul>` : "") +
      `</details>`
    );
  }

  // 排名分析区顶部那句话：这份排名是在回灌后的卡上算的，还是模型第一遍的原卡
  function renderAnalyzeDiff(raw, card) {
    const el = $("#analyzeDiff");
    if (!el) return;
    if (!raw || !raw.weights) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    const st = diffStats(raw, card);
    el.hidden = false;
    el.textContent =
      st.n || st.prim
        ? `回灌改了什么：${st.head || "主维"}。排名按回灌后的卡计算；逐条改动见下方「说场景」里的回灌对比。`
        : "回灌：这一版没改，模型第一遍就写对了。排名就是模型的原始判断。";
  }

  function renderAiPreview(card, why, raw) {
    const norm = DD.normalizeWeights(card.weights) || card.weights;
    const chips = Object.entries(norm)
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => {
        const rev = card.dir && card.dir[k] === -1;
        return `<span class="chip${rev ? " rev" : ""}">${rev ? "↓ " : ""}${escapeHtml(k)}<i>${v.toFixed(2)}</i></span>`;
      })
      .join("");
    const veto = card.veto.length
      ? card.veto
          .map((v) => {
            const four = v.length >= 4;
            const dim = v[0];
            const mode = four ? v[1] : "min";
            const line = four ? v[2] : v[1];
            const reason = four ? v[3] : v[2];
            const word = mode === "max" ? "高于" : "低于";
            return `<li>${escapeHtml(dim)} ${word}「${GRADES[line]}」→ 出局（${escapeHtml(reason)}）</li>`;
          })
          .join("")
      : "<li>无</li>";
    const forbid = card.forbid.length ? card.forbid.map(escapeHtml).join("、") : "无";
    const n = aiAliveCount();
    const box = $("#aiPreview");
    box.innerHTML =
      `<h3>${escapeHtml(card.name)}</h3>` +
      `<p class="ai-brief">${escapeHtml(card.brief || "（没有写场景说明）")}</p>` +
      (Array.isArray(card.candidates) && card.candidates.length >= 2
        ? `<p class="ai-line">候选：${card.candidates.map(escapeHtml).join("、")}</p>`
        : "") +
      (card.tier
        ? `<p class="ai-line ai-tierline">价格定位：<b>${escapeHtml(card.tier)}</b>（${
            card.audit && card.audit.tier && card.audit.tier.source === "manual" ? "手动指定" : "自动判定"
          }；成本 ${Number(card.weights[COST_DIM] || 0).toFixed(2)}（单价 ${splitPair(card.cost_split)[0].toFixed(
            2
          )} · 制造 ${splitPair(card.cost_split)[1].toFixed(2)}）</p>`
        : "") +
      `<div class="chips">${chips}</div>` +
      ((card.migrated || (card.brief || "").includes("缺弹性极限维"))
        ? `<p class="ai-line ai-audit">${card.migrated ? "这张卡用了旧的合并成本维，已按对半拆成「材料单价 / 制造性」。" : ""}${
            (card.brief || "").includes("缺弹性极限维") ? "材料池没有弹性极限维，回弹类需求按近似维度评估。" : ""
          }</p>`
        : "") +
      `<ul class="ai-veto">${veto}</ul>` +
      `<p class="ai-line">禁项：${forbid}</p>` +
      `<p class="ai-line">预计候选：${n === null ? "—" : n} / ${DATA.materials.length}</p>` +
      (card.expect ? `<p class="ai-line">预期：${escapeHtml(Array.isArray(card.expect) ? card.expect.join("、") : card.expect)}</p>` : "") +
      (card.research ? `<p class="ai-line ${card.research.ok || card.research.skipped ? "" : "ai-audit"}">${(
        card.research.error
          ? `联网核对未完成：${escapeHtml(card.research.error)}`
          : card.research.skipped
            ? "联网核对：已关闭"
            : `联网核对：检索到 ${escapeHtml((card.research.names || []).join("、") || "（空）")}；预期与检索重合 ${(card.research.expect_hit || []).length} 个`
      )}</p>` : "") +
      (card.consistency ? `<p class="ai-line ${card.consistency.ok ? "" : "ai-audit"}">${
        card.consistency.ok
          ? `自洽：预期与打分重合 ${card.consistency.hit} 个`
          : `自洽性不足：预期与前五只重合 ${card.consistency.hit} 个（前五 ${escapeHtml((card.consistency.top5 || []).slice(0, 3).join("、"))}）`
      }</p>` : "") +
      diffBlock(raw, card) +
      (card.audit && card.audit.flags && card.audit.flags.length
        ? `<p class="ai-line ai-audit">体检：${card.audit.flags.map(escapeHtml).join("；")}</p>`
        : "") +
      (card.audit && card.audit.applied && card.audit.applied.length
        ? `<p class="ai-line ai-audit">自审：${escapeHtml(card.audit.applied.join("、"))}${
            card.audit.reason ? "（" + escapeHtml(card.audit.reason) + "）" : ""
          }</p>`
        : "") +
      (Object.keys(card.bias || {}).length
        ? `<p class="ai-line ai-audit">修正：${Object.entries(card.bias)
            .map(([k, pair]) => biasText(k, pair[0], pair[1])).join("；")}</p>`
        : "") +
      (card.audit && card.audit.dropped_bias && card.audit.dropped_bias.length
        ? `<p class="ai-line ai-audit">丢弃 ${card.audit.dropped_bias.length} 条无据修正：${card.audit.dropped_bias
            .map((d) => escapeHtml(d.short) + "（" + escapeHtml(d.reason) + "）").join("；")}</p>`
        : "") +
      (why.length ? `<ul class="ai-why">${why.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>` : "") +
      `<div class="ai-actions"><button id="aiApply" type="button">用这张卡</button><button id="aiAnalyze" type="button">分析这次排名</button>` +
      `<button id="aiCopy" type="button">复制 JSON</button></div>`;
    box.hidden = false;
    $("#aiApply").addEventListener("click", () => {
      applyCard(aiCard);
      setStatus("已应用 AI 规则卡，可继续在「调整这场」里改");
      box.hidden = true;
      $("#aiText").value = "";
    });
    $("#analyzeBtn").addEventListener("click", async () => {
      const btn = $("#analyzeBtn");
      const label = btn.textContent;
      btn.disabled = true;
      btn.textContent = "分析中…";
      try {
        const r = await fetch("/api/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ card: currentCard() }),
        });
        const data = await r.json();
        if (!data.ok) throw new Error((data.error && data.error.message) || "分析失败");
        renderAnalysis(data.report);
      } catch (err) {
        setStatus("分析失败：" + err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = label;
      }
    });
    $("#aiCopy").addEventListener("click", async () => {
      const text = JSON.stringify(aiCard, null, 2);
      try {
        await navigator.clipboard.writeText(text);
        setStatus("AI 规则卡 JSON 已复制");
      } catch (err) {
        $("#importText").value = text;
        setStatus("剪贴板不可用，已放到导入框里");
      }
    });
  }

  /* ---------- 一对一 ---------- */

  function buildDuel() {
    const selA = $("#duelA");
    const selB = $("#duelB");
    const opts = DATA.materials.map((m) => `<option value="${m.short}">${m.short}</option>`).join("");
    selA.innerHTML = opts;
    selB.innerHTML = opts;
    const { alive } = DD.rank(DATA.materials, activeScene());
    const top = alive.slice(0, 2).map((r) => r.mat.short);
    if (top.length >= 2) {
      selA.value = top[0];
      selB.value = top[1];
    } else if (top.length === 1) {
      selA.value = top[0];
      const other = DATA.materials.find((m) => m.short !== top[0]);
      if (other) selB.value = other.short;
    }
    if (!buildDuel.bound) {
      selA.addEventListener("change", markDuelStale);
      selB.addEventListener("change", markDuelStale);
      $("#duelBtn").addEventListener("click", runDuel);
      buildDuel.bound = true;
    }
  }

  function markDuelStale() {
    const out = $("#duelOut");
    if (!out || !out.dataset.played) return;
    out.classList.add("stale");
    const tip = out.querySelector(".duel-extra");
    if (tip) tip.textContent = "参数已变：点「开打」按当前权重重算。";
  }

  function runDuel() {
    if (!weightOk()) {
      setWarn("权重全为 0：先给至少一维加分，才能对决。");
      return;
    }
    const a = DATA.materials.find((m) => m.short === $("#duelA").value);
    const b = DATA.materials.find((m) => m.short === $("#duelB").value);
    if (!a || !b) return;
    const order = {};
    DATA.materials.forEach((m, i) => (order[m.short] = i));
    const r = DD.compare(a, b, activeScene(), order);
    renderDuelResult(r, a, b);
    const out = $("#duelOut");
    out.dataset.played = "1";
    out.classList.remove("stale");
    setWarn("");
  }

  function renderDuelResult(r, a, b) {
    const na = `<b>${a.short}</b>`;
    const nb = `<b>${b.short}</b>`;
    let verdict;
    if (r.reason === "同一个材料") {
      verdict = "两边选了同一个材料，换个对手再打。";
    } else if (r.reason === "双出局") {
      verdict = `双出局：${na} ${DD.vetoText(r.a.veto)}；${nb} ${DD.vetoText(r.b.veto)} —— 本场景都不能用。`;
    } else if (r.reason === "对方出局") {
      verdict =
        r.winner === "a"
          ? `${na} 胜 —— ${nb} ${DD.vetoText(r.b.veto)}。`
          : `${nb} 胜 —— ${na} ${DD.vetoText(r.a.veto)}。`;
    } else if (r.winner === "tie") {
      verdict = `平局：${na} 与 ${nb} 打平。`;
    } else {
      verdict =
        r.winner === "a"
          ? `${na} 胜（${r.a.score.toFixed(2)} vs ${r.b.score.toFixed(2)}）—— ${r.reason}。`
          : `${nb} 胜（${r.b.score.toFixed(2)} vs ${r.a.score.toFixed(2)}）—— ${r.reason}。`;
    }

    const rows = [...r.dims].sort((x, y) => Math.abs(y.diff) - Math.abs(x.diff));
    const body = rows
      .map((d) => {
        const cls = d.diff > 0 ? "win" : d.diff < 0 ? "lose" : "";
        return `<tr>
          <td>${d.dim}</td>
          <td class="num">${d.w.toFixed(2)}</td>
          <td class="num">${gradeName(d.ga)}</td>
          <td class="num">${gradeName(d.gb)}</td>
          <td class="num ${cls}">${d.diff > 0 ? "+" : ""}${d.diff.toFixed(2)}</td>
        </tr>`;
      })
      .join("");

    $("#duelOut").innerHTML = `
      <p class="duel-verdict">${verdict}</p>
      <div class="duel-body">
        <div>
          <canvas id="duelCanvas" width="420" height="420"></canvas>
          <div class="duel-legend">
            <span><i style="background:${COLORS[a.cat]}"></i>${a.short}</span>
            <span><i style="background:${COLORS[b.cat]}"></i>${b.short}</span>
          </div>
        </div>
        <div>
          <table class="duel-table">
            <thead><tr><th>维度</th><th class="num">权重</th><th class="num">${a.short}</th><th class="num">${b.short}</th><th class="num">贡献差</th></tr></thead>
            <tbody>${body}</tbody>
          </table>
          <p class="duel-extra">总分差 ${(r.a.score - r.b.score).toFixed(2)}；修正差 ${r.a.bias - r.b.bias}；权重来自当前场景卡（含「调整这场」里的改动）。</p>
        </div>
      </div>`;
    UI.drawDuelRadar($("#duelCanvas"), a, b, duelCfg());
  }

  /* ---------- 材料卡弹层 ---------- */

  // 禁项显示名：属性写成「属性·导电」，小类写成「小类·腐蚀」
  function forbidLabel(t) {
    const prefix = (DATA && DATA.prop_prefix) || "属性:";
    if (typeof t === "string" && t.indexOf(prefix) === 0) return "属性·" + t.slice(prefix.length);
    return ((DATA && DATA.sub_tags) || {})[t] ? "小类·" + t : t;
  }

  // 中性属性（导电/透明/铁磁……）：客观事实，只作硬筛，不带分数
  function propsBlock(mat) {
    const props = mat.props || [];
    if (!props.length) return "";
    return `<p class="props"><b>属性：</b>${props.map((p) => `<span class="tag prop">${p}</span>`).join("")}</p>`;
  }

  // 材料标本：像素块由 swatch.js 生成；没登记的材料返回空串，页面照常显示文字
  function swatchHTML(short, size) {
    return typeof Swatch !== "undefined" && Swatch.svg ? Swatch.svg(short, size) : "";
  }

  // 优点标签：详情页按标签展示，带上该标签的加分档位（三档 0.30/0.20/0.10）
  function meritBlock(mat) {
    const tags = mat.merits || [];
    if (!tags.length) return "";
    const tier = DATA.merit_tags || {};
    const bonus = DATA.merit_bonus || {};
    const chips = tags
      .map((t) => {
        const lv = tier[t];
        const b = lv === undefined ? null : (bonus[String(lv)] || bonus[lv]);
        const v = b === null || b === undefined ? "" : `<i>+${Number(b).toFixed(2)}</i>`;
        return `<span class="tag merit" title="优点标签：${escapeHtml(t)}">${escapeHtml(t)}${v}</span>`;
      })
      .join("");
    return `<p class="merits"><b>优点：</b>${chips}</p>`;
  }

  function biasLine(mat) {
    const b = draft.bias && draft.bias[mat.short];
    if (!b) return "";
    const v = b[0] > 0 ? "+" + b[0] : String(b[0]);
    return `<p class="bias-why"><b>本场景优点修正 ${Number(b[0]).toFixed(2)}：</b>${escapeHtml(b[1])}</p>`;
  }

  function explainBlock(mat) {
    const sc = activeScene();
    const ex = DD.explain(mat, sc);
    const grades = { 5: "很高", 4: "高", 3: "中", 2: "低", 1: "很低" };
    const list = ex.contributions.slice(0, 5);
    const rest = ex.contributions.slice(5).reduce((a, it) => a + it.contrib, 0);
    const rows = list
      .map(
        (it) => `<li><span>${it.dim}</span><i>${it.w.toFixed(2)} × ${(grades[it.grade] || it.grade)}</i><b>${it.contrib.toFixed(2)}</b></li>`
      )
      .join("");
    const head = `<div class="explain"><p class="explain-h"><b>这一场的分数构成</b>（总分 ${ex.score.toFixed(2)}${
      ex.bias ? "，含修正 " + (ex.bias > 0 ? "+" : "") + ex.bias : ""
    }）</p><ul class="explain-list">${rows}<li class="rest"><span>其余 ${Math.max(0, ex.contributions.length - 5)} 维</span><i></i><b>${rest.toFixed(2)}</b></li></ul>`;

    let diff = "";
    if (!ex.veto) {
      const { alive } = DD.rank(DATA.materials, sc);
      const top = alive[0];
      if (top && top.mat.short !== mat.short) {
        const cmp = DD.compare(mat, top.mat, sc);
        const pick = cmp.dims.slice().sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff)).slice(0, 2);
        const txt = pick
          .map((d) => `${d.dim} ${grades[d.ga] || d.ga} vs ${grades[d.gb] || d.gb}（${d.diff > 0 ? "+" : ""}${d.diff.toFixed(2)}）`)
          .join("；");
        diff = `<p class="diff"><b>与第 1 名 ${top.mat.name}</b>（${top.score.toFixed(2)} vs ${ex.score.toFixed(2)}）：${txt}</p>`;
      } else if (top && top.mat.short === mat.short) {
        diff = `<p class="diff"><b>本场第 1</b>：领先第 2 名 ${(top.score - (alive[1] ? alive[1].score : top.score)).toFixed(2)}。</p>`;
      }
    }
    return head + diff + "</div>";
  }

  function openDetail(id) {
    const mat = DATA.materials.find((m) => m.short === id);
    if (!mat) return;
    const dims = radarDims()
      .map((dim) => {
        if (dim === "硬度") {
          const h = mat.hardness || 1;
          return `<li><span>硬度</span><i class="g g-${h}">${h}</i></li>`;
        }
        const g = mat.dims[dim];
        return `<li><span>${dim}</span><i class="g g-${DD.SCORE[g]}">${g}</i></li>`;
      })
      .join("");
    const fails = mat.fails
      .map(
        ([mode, mitigated, proc]) =>
          `<span class="tag ${mitigated ? "ok" : "bad"}">${mode}${mitigated ? "（" + (proc || "有对策") + "）" : ""}</span>`
      )
      .join("");
    const explainHtml = explainBlock(mat);
    $("#card").innerHTML = `
      <div class="detail-head">
        <div class="specimen">${swatchHTML(mat.short, 64)}</div>
        <div><h3>${mat.name}</h3><p class="cat">${DATA.categories[mat.cat]}</p></div>
      </div>
      <div class="card-body">
        <canvas id="radar" width="340" height="340"></canvas>
        <div>
          <ul class="dims-list">${dims}</ul>
          <p class="judge">判定：单价 <b>${mat.price}</b>（5＝最便宜）· 制造性 <b>${mat.make}</b>（5＝最好造）</p>
          ${biasLine(mat)}
          <p class="tags">${fails}</p>
          <p class="pros"><b>强项：</b>${mat.strong}</p>
          ${propsBlock(mat)}
          ${meritBlock(mat)}
          <p class="cons"><b>短板：</b>${mat.weak}</p>
          ${explainHtml}
        </div>
      </div>`;
    $("#modal").hidden = false;
    document.body.style.overflow = "hidden";
    UI.drawRadar(document.getElementById("radar"), mat, radarCfg());
    $("#closeBtn").focus();
  }

  function closeDetail() {
    if ($("#modal").hidden) return;
    $("#modal").hidden = true;
    document.body.style.overflow = "";
  }

  boot();
})();
