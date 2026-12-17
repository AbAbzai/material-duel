// 课堂：多选 → 逐个材料给「合理 / 可行 / 不合理」+ 理由（判定由 lessons.json 提供）
(function (global) {
  const esc = (s) => (window.UI && UI.escapeHtml ? UI.escapeHtml(s) : String(s));
  const state = { list: null, i: 0, picked: {}, revealed: false, err: null };
  const KEY = "dd.learn.v1";
  const score = (w) => ({ 很高: 5, 高: 4, 中: 3, 低: 2, 很低: 1 }[w] || 0);

  function data() { return (global.getData && global.getData()) || null; }
  function mat(short) {
    const d = data();
    return d ? (d.materials || []).find((m) => m.short === short) : null;
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify({ i: state.i })); } catch (e) {} }
  function load() {
    try { const st = JSON.parse(localStorage.getItem(KEY) || "{}"); if (typeof st.i === "number") state.i = st.i; } catch (e) {}
  }

  function dimsHTML(m) {
    if (!m) return "";
    const dims = (data() && data().radar_dims) || [];
    return '<div class="dims-mini">' + dims.map((dim) => {
      const v = dim === "硬度" ? Number(m.hardness) || 0 : score((m.dims || {})[dim]);
      return '<span class="dm"><b>' + esc(dim) + "</b><i style=\"width:" + (v / 5) * 100 + '%"></i><u>' +
        (dim === "硬度" ? v : esc((m.dims || {})[dim] || "—")) + "</u></span>";
    }).join("") + "</div>";
  }
  function tagsHTML(m) {
    if (!m) return "";
    const f = (m.fails || []).map((x) => `<span class="tag bad">${esc(x[0])}</span>`);
    const g = (m.merits || []).map((t) => `<span class="tag ok">${esc(t)}</span>`);
    return `<div class="tagrow">${g.join("")}${f.join("")}</div>`;
  }

  const BADGE = { "合理": "ok", "可行": "mid", "不合理": "bad" };


  function profHTML(o) {
    const p = o.profile;
    if (!p) return "";
    const line = (k, arr) => `<p><b>${k}</b>${(arr || []).map(esc).join("；")}</p>`;
    return `<details class="prof"><summary>优点 / 缺点 / 误区</summary>` +
      line("优点：", p.good) + line("缺点：", p.bad) + `<p><b>误区：</b>${esc(p.myth || "")}</p>` +
      `</details>`;
  }

  function optionHTML(o) {
    const m = mat(o.short);
    const on = !!state.picked[o.short];
    let cls = "opt" + (on ? " on" : "");
    let tail = "";
    if (state.revealed) {
      cls += " v-" + (BADGE[o.verdict] || "mid");
      tail = `<div class="verdict-line"><span class="vbadge ${BADGE[o.verdict] || "mid"}">${esc(o.verdict)}</span>` +
        `<span class="vwhy">${esc(o.why || "")}</span></div>`;
    }
    return `<label class="${cls}"><input type="checkbox" data-short="${esc(o.short)}" ${on ? "checked" : ""} ${state.revealed ? "disabled" : ""}>` +
      `<div class="opt-head"><span class="dot c-${esc((m || {}).cat)}"></span><b>${esc(o.short)}</b><small>${esc((m || {}).name || "")}</small></div>` +
      dimsHTML(m) + tagsHTML(m) + tail + (state.revealed ? profHTML(o) : "") + "</label>";
  }

  function lessonHTML(L) {
    const w = Object.entries(L.scene.weights || {}).sort((a, b) => b[1] - a[1]).slice(0, 3)
      .map(([k, v]) => `<span class="chip">${esc(k)} ${Number(v).toFixed(2)}</span>`).join("");
    return `<article class="quiz-card"><h3>${esc(L.title)}</h3>` +
      `<p class="brief">${esc(L.scene.brief || "")}</p>` +
      `<div class="chips">${w}</div>` +
      `<div class="opts">${(L.options || []).map(optionHTML).join("")}</div>` +
      (state.revealed
        ? `<div class="reveal"><p><b>${esc(L.summary || "")}</b></p><p class="hint">材料选择不是单选题：合理即可，代价要看清楚。</p></div>` +
          `<button id="learnNext" type="button">${state.i + 1 >= state.list.length ? "重做" : "下一题"}</button>`
        : `<button id="learnGo" type="button" ${Object.keys(state.picked).length ? "" : "disabled"}>看解析</button>`) +
      "</article>";
  }

  function mount() {
    const box = document.getElementById("view-learn");
    if (!box) return;
    if (state.err) { box.innerHTML = `<p class="hint">课堂加载失败：${esc(state.err)}</p>`; return; }
    if (!state.list) {
      box.innerHTML = '<p class="hint">课堂加载中…</p>';
      fetch("data/lessons.json?v=" + Date.now()).then((r) => r.json()).then((j) => {
        state.list = j.lessons || [];
        load();
        state.i = Math.min(state.i, state.list.length - 1);
        state.picked = {}; state.revealed = false;
        mount();
      }).catch((e) => { state.err = String(e); mount(); });
      return;
    }
    if (!state.list.length) { box.innerHTML = '<p class="hint">题库为空，先跑 build/gen_lessons.py。</p>'; return; }
    const L = state.list[state.i];
    box.innerHTML = `<div class="learn-head"><h2>课堂 · 你会选哪个材料</h2><p class="hint">每题给一个工况和几张材料卡，先自己选，再看逐项解析：合理、可行、不合理的理由，以及被否决卡在哪。</p>` +
      `<p class="hint">第 ${state.i + 1} / ${state.list.length} 题　·　可多选，选你认为「能接受」的方案。</p></div>` +
      lessonHTML(L) + `<p class="hint">判定与理由来自工程数据 + 模型评审，不是唯一答案。</p>`;

    box.querySelectorAll('input[type=checkbox][data-short]').forEach((el) => {
      el.addEventListener("change", () => {
        const s = el.dataset.short;
        if (el.checked) state.picked[s] = true; else delete state.picked[s];
        mount();
      });
    });
    const go = box.querySelector("#learnGo");
    if (go) go.addEventListener("click", () => { state.revealed = true; mount(); });
    const next = box.querySelector("#learnNext");
    if (next) next.addEventListener("click", () => {
      state.i = state.i + 1 >= state.list.length ? 0 : state.i + 1;
      state.picked = {}; state.revealed = false; save(); mount();
    });
  }

  global.Learn = { mount };
})(window);
