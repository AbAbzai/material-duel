/* 擂台：一副牌、每轮 10 题、顺序与左右随机。赔率只看连胜。 */
(function (global) {
  "use strict";
  const PER_ROUND = 10;
  const START = 500;
  const PCTS = [10, 25, 50, 100];   // 押注档位：按当前筹码的百分比
  const KEY = "dd.arena.v1";
  // 赔率随连胜：0→2.00,1→2.03,2→2.22,3→2.33,4~5→3.14,6~7→5.55,8→6.18,9+→8.88
  const STREAK_ODDS = [[0, 0, 2.00], [1, 1, 2.03], [2, 2, 2.22], [3, 3, 2.33],
    [4, 5, 3.14], [6, 7, 5.55], [8, 8, 6.18], [9, 99, 8.88]];

  let DATA = null;      // materials.json
  let DECK = null;      // deck.json
  let state = null;
  let revealed = false;
  let pick = null;      // "left" | "right"
  let stake = 0;
  let betOdds = 0;
  let betStreak = 0;
  let mounted = false;
  let clockTimer = null, clockQ = -1, lastTick = -1;
  let clockEnd = 0;

  function $(s) { return document.querySelector(s); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function mat(short) {
    return (DATA.materials || []).find((m) => m.short === short) || { short: short, dims: {} };
  }
  function oddsFor(n) {
    for (const r of STREAK_ODDS) if (n >= r[0] && n <= r[1]) return r[2];
    return 2.00;
  }
  function payout(chips, odds) { return Math.round(chips * odds); }
  function stakeFor(chips, pct) {
    if (!(chips > 0)) return 0;
    return Math.max(1, Math.min(chips, Math.floor(chips * pct / 100)));
  }
  function stakeOf(pct) { return stakeFor(state.chips, pct); }
  function ratingOf(chips) {
    if (chips <= 0) return { grade: "破产", note: "这轮本金输光了" };
    if (chips >= 3000) return { grade: "S", note: "材料赌神" };
    if (chips >= 2000) return { grade: "A", note: "眼光很准" };
    if (chips >= 1200) return { grade: "B", note: "略赚" };
    if (chips >= 800) return { grade: "C", note: "小亏" };
    if (chips >= 500) return { grade: "D", note: "不赚不亏" };
    return { grade: "E", note: "亏了本金" };
  }

  /* ---------- 纯函数（供测试） ---------- */
  function shuffleTake(n, k, rnd) {
    const r = rnd || Math.random;
    const idx = Array.from({ length: n }, (_, i) => i);
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(r() * (i + 1));
      const t = idx[i]; idx[i] = idx[j]; idx[j] = t;
    }
    return idx.slice(0, Math.min(k, n));
  }
  function sideMap(flip, r) {
    const L = flip ? r.b : r.a;
    const R = flip ? r.a : r.b;
    const sL = flip ? r.scores.b : r.scores.a;
    const sR = flip ? r.scores.a : r.scores.b;
    return { left: L, right: R, sLeft: sL, sRight: sR, winSide: flip ? "right" : "left" };
  }

  /* ---------- 状态 ---------- */
  function blank() {
    return { chips: START, roundNo: 0, idx: 0, hits: 0, roundHits: 0, streak: 0, best: 0, answered: 0, roundSkips: 0, playlist: [], flips: [], recent: [], lastIds: [], miss: [] };
  }
  function loadState() {
    try {
      const s = JSON.parse(localStorage.getItem(KEY) || "null");
      if (s && typeof s.chips === "number") return Object.assign(blank(), s);
    } catch (e) { /* ignore */ }
    return blank();
  }
  function saveState() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }
  function newRound() {
    const core = window.ArenaCore;
    let idxs;
    if (core && core.pickRound) {
      const picked = core.pickRound(DECK.rounds, state.recent || [], PER_ROUND, Math.random);
      idxs = picked.map((r) => DECK.rounds.indexOf(r));
    } else {
      idxs = shuffleTake(DECK.rounds.length, PER_ROUND);
    }
    // 上一轮的题进入 recent；牌不够时不强求
    state.recent = (state.lastIds || []).slice(-20);
    state.lastIds = idxs.map((i) => DECK.rounds[i].id);
    state.playlist = idxs;
    state.flips = idxs.map(() => Math.random() < 0.5);
    state.idx = 0;
    state.roundNo += 1;
    state.roundHits = 0;
    state.roundSkips = 0;
    clockQ = -1;
    revealed = false;
    pick = null;
    saveState();
  }
  function cur() {
    const r = DECK.rounds[state.playlist[state.idx]];
    return r ? Object.assign({}, r, { flip: state.flips[state.idx] }) : null;
  }

  /* ---------- 渲染 ---------- */
  function dimsHTML(m) {
    const dims = DATA.radar_dims || DATA.dims || [];
    return '<div class="dims-mini">' + dims.map((d) => {
      const v = (d === "硬度") ? (m.hardness || 0) : ((m.dims || {})[d] || 0);
      return '<span title="' + esc(d) + '">' + '<i style="height:' + (v / 5 * 100) + '%"></i></span>';
    }).join("") + "</div>";
  }
  function tagsHTML(m) {
    const fails = (m.fails || []).map((f) => (f[1] ? f[0] + "（" + f[2] + "）" : f[0]));
    const merits = m.merits || [];
    if (!fails.length && !merits.length) return "";
    return '<div class="bet-tags">' +
      merits.map((t) => '<span class="tg good">' + esc(t) + "</span>").join("") +
      fails.map((t) => '<span class="tg bad">' + esc(t) + "</span>").join("") + "</div>";
  }
  function figHTML(short, size) {
    return typeof Swatch !== "undefined" && Swatch.svg ? Swatch.svg(short, size) : "";
  }
  function sfx(name) {
    if (typeof SFX !== "undefined" && SFX.play) SFX.play(name);
  }
  function cardHTML(side, short, score, dead, winSide) {
    const m = mat(short);
    const od = oddsFor(state.streak);
    const cat = (DATA.categories || [])[m.cat] || "";
    const isWin = revealed && winSide === side;
    const isLose = revealed && winSide !== side;
    const cls = "bet-card " + side + (revealed ? " open" : "") +
      (pick === side ? " picked" : "") + (isWin ? " win" : "") + (isLose ? " lose" : "") +
      (dead ? " dead" : "");
    let badge = "";
    if (revealed) badge = isWin ? '<span class="bet-badge win">胜</span>' : '<span class="bet-badge lose">败</span>';
    else if (pick === side) badge = '<span class="bet-badge pick">已选</span>';
    // 出局信息在揭晓前不展示（否则等于提示答案）

    return '<div class="' + cls + '" data-side="' + side + '" role="button" tabindex="0" aria-pressed="' + (pick === side) + '">' +
      '<div class="bet-card-top"><span class="cat">' + esc(cat) + '</span><span class="side">' + (side === "left" ? "左" : "右") + '</span></div>' +
      '<div class="bet-fig">' + figHTML(m.short, 84) + '</div>' +
      '<div class="bet-name"><h3>' + esc(m.short) + '</h3><p class="cardname">' + esc(m.name || "") + '</p></div>' +
      dimsHTML(m) + tagsHTML(m) + badge +
      '<div class="bet-card-foot"><span class="bet-odd">×' + od.toFixed(2) + "</span>" +
      (revealed ? '<span class="bet-score">' + (score || 0).toFixed(2) + " 分</span>" : '<span class="bet-score muted">待揭晓</span>') +
      "</div></div>";
  }

  function vsHTML(r, sm) {
    const done = revealed;
    const name = sm.winSide === "left" ? sm.left : sm.right;
    const sub = done
      ? esc(name) + " · 分差 " + Math.abs(sm.sLeft - sm.sRight).toFixed(2)
      : "第 " + (state.idx + 1) + " / " + state.playlist.length + " 题";
    return '<div class="bet-vs' + (done ? " done" : "") + '"><b>' + (done ? "胜" : "VS") + "</b><span>" + sub + "</span></div>";
  }

  function stopClock() {
    if (clockTimer) { clearInterval(clockTimer); clockTimer = null; }
  }
  function startClock() {
    const el = document.getElementById("betClock");
    if (clockTimer) { clearInterval(clockTimer); clockTimer = null; }
    if (!el || revealed) return;
    // 计时覆盖「选边 + 押注」整段；重渲染时沿用同一题的截止时间，不重置
    if (clockQ !== state.idx) { clockEnd = Date.now() + 15000; clockQ = state.idx; lastTick = -1; }
    const tick = function () {
      const left = Math.max(0, clockEnd - Date.now());
      const s = Math.ceil(left / 1000);
      el.textContent = "00:" + (s < 10 ? "0" : "") + s;
      el.classList.toggle("urgent", s <= 5);
      if (left <= 0) { stopClock(); clockQ = -1; sfx("timeup"); skipQuestion(); }
      if (s <= 5 && s !== lastTick) { lastTick = s; sfx("tick"); }
    };
    tick();
    clockTimer = setInterval(tick, 200);
  }
  function skipQuestion() {
    if (revealed) return;
    state.roundSkips = (state.roundSkips || 0) + 1;
    state.idx += 1;
    clockQ = -1;
    pick = null;
    stake = 0;
    saveState();
    render();
  }
  function updatePot(pct) {
    const s1 = stakeOf(pct), win = payout(s1, oddsFor(state.streak));
    const a = document.getElementById("betPotStake"), b = document.getElementById("betPotWin");
    if (a) a.textContent = s1;
    if (b) b.textContent = win;
  }
  function onRootMove(ev) {
    const st = ev.target.closest ? ev.target.closest("[data-pct]") : null;
    if (!st || revealed) return;
    updatePot(Number(st.getAttribute("data-pct")));
  }

  function recapHTML() {
    const answered = state.answered || 0, hits = state.hits || 0;
    const rate = answered ? Math.round((hits / answered) * 100) : 0;
    const miss = (state.miss || []).slice(-3).reverse();
    let h = '<div class="recap"><p>累计 ' + answered + " 题 · 命中 " + hits + " 题（" + rate + "%）· 最长连胜 " + state.best + "</p>";
    if (miss.length) {
      h += '<p class="muted">最近错过：' + miss.map((m) => m.text + "（你押 " + m.pick + "，实际 " + m.winner + "）").join("；") + "</p>";
    }
    return h + "</div>";
  }

  function render() {
    const root = document.getElementById("betRoot");
    if (!root || !DECK) return;
    if (!state.playlist.length) newRound();
    if (state.idx >= state.playlist.length) { renderRoundSummary(root); return; }
    const r = cur();
    const sm = sideMap(r.flip, r);
    root.innerHTML =
      '<div class="bet-head"><span>第 ' + state.roundNo + " 轮 · 第 " + (state.idx + 1) + "/" + state.playlist.length + " 题</span>" +
      '<span class="bet-chips">筹码 ' + state.chips + " · 连胜 " + state.streak +
      '<button type="button" class="ghost bet-sfx" data-sfx="toggle" title="' +
      (typeof SFX !== "undefined" && SFX.muted ? "点击打开音效" : "点击关闭音效") + '">音效 ' +
      (typeof SFX !== "undefined" && SFX.muted ? "已关" : "已开") + "</button>" +
      '<button type="button" class="ghost bet-sfx bet-bgm" data-bgm="toggle" title="' +
      (typeof SFX !== "undefined" && SFX.bgmOn ? "点击关闭音乐" : "点击打开音乐") + '">音乐 ' +
      (typeof SFX !== "undefined" && SFX.bgmOn ? "已开" : "已关") + "</button></span></div>" +
      '<p class="bet-scene">' + esc(r.text) + "</p>" +
      '<p class="bet-src">来源：' + (r.source === "ai" ? "AI 出题" : "题库") + " · 已验证（赢家在该场景合格清单内）" +
      " · 赔率按连胜 ×" + oddsFor(state.streak).toFixed(2) + "</p>" +
      (!revealed ? '<div class="bet-clock-wrap"><span class="bet-clock" id="betClock">00:15</span>' +
        '<span class="bet-clock-cap">选边并押注，超时本题跳过</span></div>' : "") +
      '<div class="bet-stage">' +
      cardHTML("left", sm.left, sm.sLeft, r.flip ? (r.dead || {}).b : (r.dead || {}).a, sm.winSide) +
      vsHTML(r, sm) +
      cardHTML("right", sm.right, sm.sRight, r.flip ? (r.dead || {}).a : (r.dead || {}).b, sm.winSide) + "</div>" +
      (!revealed ? '<div class="bet-dock">' +
        '<button type="button" class="bet-side-btn left" data-side="left"><i>≫</i>押左边</button>' +
        '<div class="bet-dock-mid">' +
        '<div class="bet-stakes' + (pick ? " armed" : "") + '">' +
        PCTS.map((p) => '<button type="button" data-pct="' + p + '"' + (state.chips <= 0 ? " disabled" : "") + ">" +
          (p === 100 ? "全押" : p + "%") + " · " + (state.chips > 0 ? stakeOf(p) : 0) + "</button>").join("") +
        "</div>" +
        '<div class="bet-potline"><span class="bet-warn">落注无悔 · 押错不退</span>' +
        '<span class="bet-pot">押 <b id="betPotStake">' + stakeOf(10) + "</b><span class=\"pot-arrow\">→</span>赢 <b id=\"betPotWin\">" +
        payout(stakeOf(10), oddsFor(state.streak)) + "</b><em>×" + oddsFor(state.streak).toFixed(2) + " 返还</em></span>" +
        "</div></div>" +
        '<button type="button" class="bet-side-btn right" data-side="right">押右边<i>≪</i></button>' +
        "</div>" : "");
    if (revealed) renderRevealInto(root, r, sm);
    if (revealed) stopClock(); else startClock();
  }

  function gradeOf(v) {
    const g = (global.DD && global.DD.GRADE_OF) || {};
    return g[Math.round(v)] || "—";
  }
  function normScene(scene) {
    try { return global.DD.normalizeCard(scene); } catch (e) { return scene || {}; }
  }
  function weightsHTML(scene) {
    const sc = normScene(scene);
    const w = sc.weights || {}, dir = sc.dir || {}, split = sc.cost_split || {};
    const keys = Object.keys(w).filter((k) => w[k] > 0).sort((a, b) => w[b] - w[a]);
    if (!keys.length) return '<p class="muted">等权（这一场没有给权重）</p>';
    const chips = keys.slice(0, 6).map((k) => {
      const arrow = dir[k] === -1 ? '<i class="dir" title="反向：越小越好">↓</i>' : "";
      const sp = (k === "成本" && split.材料单价 != null)
        ? '<em>料 ' + Number(split.材料单价).toFixed(1) + " · 工 " + Number(split.制造性).toFixed(1) + "</em>" : "";
      return '<span class="wchip"><b>' + esc(k) + "</b> " + w[k].toFixed(2) + arrow + sp + "</span>";
    }).join("");
    const vetoes = (sc.veto || []).map((v) => {
      // 3 元组 [维度, 档位, 理由]；4 元组 [维度, "min"|"max", 档位, 理由]
      const four = v.length >= 4;
      const mode = four ? v[1] : "min";
      const line = four ? v[2] : v[1];
      return esc(v[0]) + (mode === "max" ? " ≤ " : " ≥ ") + gradeOf(line);
    });
    const forbid = (sc.forbid || []).slice();
    const forbidTxt = forbid.length
      ? forbid.slice(0, 4).join("、") + (forbid.length > 4 ? " 等 " + forbid.length + " 条" : "")
      : "";
    let h = '<section class="war-verdict"><h4>判据</h4><div class="wchips">' + chips + "</div>";
    h += '<p class="muted">否决：' + (vetoes.length ? vetoes.join("；") : "无") + "</p>";
    if (forbidTxt) h += '<p class="muted">禁项：' + esc(forbidTxt) + "</p>";
    return h + "</section>";
  }
  function cmpRow(d) {
    const df = Number(d.diff) || 0;
    const cls = df > 0 ? "up" : (df < 0 ? "down" : "flat");
    return '<div class="cmp-row"><span class="cd">' + esc(d.dim) + '</span><span class="cg">' + gradeOf(d.ga) +
      '</span><span class="cg">' + gradeOf(d.gb) + '</span><span class="cw">×' + Number(d.w).toFixed(2) +
      '</span><span class="cdiff ' + cls + '">' + (df > 0 ? "+" : "") + df.toFixed(2) + "</span></div>";
  }
  function compareHTML(a, b, scene, sm) {
    let dims = [];
    try { dims = global.DD.compare(a, b, scene).dims || []; } catch (e) { dims = []; }
    dims = dims.slice().sort((x, y) => Math.abs(y.diff) - Math.abs(x.diff));
    if (!dims.length) return "";
    const head = '<div class="cmp-row head"><span class="cd">维度</span><span class="cg">' + esc(sm.left) +
      '</span><span class="cg">' + esc(sm.right) + '</span><span class="cw">权重</span><span class="cdiff">差</span></div>';
    const top = dims.slice(0, 4).map(cmpRow).join("");
    const rest = dims.slice(4).map(cmpRow).join("");
    return '<section class="war-cmp"><h4>差最大的四维</h4>' + head + top +
      (rest ? '<details><summary>看全部九维</summary>' + head + rest + "</details>" : "") + "</section>";
  }
  function sidePros(m, dead, scene) {
    const merits = (m.merits || []).map((t) => '<span class="tg good">' + esc(t) + "</span>").join("");
    const fails = (m.fails || []).map((f) => '<span class="tg bad">' + esc(f[1] ? f[0] + "（" + f[2] + "）" : f[0]) + "</span>").join("");
    let veto = "";
    if (dead) {
      try {
        const v = global.DD.evaluate(m, scene).veto;
        if (v) veto = '<p class="war-veto" title="' + esc(v) + '">出局原因：' + esc(v.length > 60 ? v.slice(0, 60) + "…" : v) + "</p>";
      } catch (e) { /* ignore */ }
    }
    return '<div class="war-side"><p class="ws-name">' + esc(m.short) + "</p>" +
      '<p class="ws-line">优点：' + (merits || '<span class="muted">—</span>') + "</p>" +
      '<p class="ws-line">短板：' + esc(m.weak || "—") + "</p>" +
      (fails ? '<p class="ws-line">失效：' + fails + "</p>" : "") + veto + "</div>";
  }
  function revealHTML(r, sm) {
    const winLeft = sm.winSide === "left";
    const won = pick === sm.winSide;
    const paid = payout(stake, betOdds);
    const net = won ? paid - stake : -stake;
    const mA = mat(sm.left), mB = mat(sm.right);
    const deadL = r.flip ? (r.dead || {}).b : (r.dead || {}).a;
    const deadR = r.flip ? (r.dead || {}).a : (r.dead || {}).b;
    const head = won ? "赢了" : "输了";
    const mine = pick === "left" ? sm.left : sm.right;
    return '<div class="bet-reveal ' + (won ? "win" : "lose") + '">' +
      '<div class="war-head ' + (won ? "win" : "lose") + '">' +
      '<div class="war-res"><b>' + head + "</b> 你押 " + esc(mine) + "</div>" +
      '<div class="war-score">' + sm.sLeft.toFixed(2) + ' <span>vs</span> ' + sm.sRight.toFixed(2) +
      ' <em>分差 ' + Math.abs(sm.sLeft - sm.sRight).toFixed(2) + "</em></div>" +
      '<div class="war-pay">返还 <b>' + (won ? paid : 0) + "</b>（" + (net >= 0 ? "+" : "") + net + "）· 赔率 ×" +
      betOdds.toFixed(2) + "（押注时 " + betStreak + " 连胜）· 赢家 " + esc(winLeft ? sm.left : sm.right) + "</div>" +
      "</div>" +
      '<div class="war-cols">' + weightsHTML(r.scene) + compareHTML(mA, mB, r.scene, sm) + "</div>" +
      '<div class="war-pros">' + sidePros(mA, deadL, r.scene) + sidePros(mB, deadR, r.scene) + "</div>" +
      '<details class="war-top5"><summary>本场前五</summary><p class="muted">' +
      r.top5.map((x, i) => (i + 1) + ". " + esc(x.short) + " " + x.score.toFixed(2)).join(" · ") + "</p></details>" +
      '<button id="betNext" type="button">' + (state.idx + 1 >= state.playlist.length ? "看本轮结果" : "下一题") + "</button></div>";
  }

  function renderRevealInto(root, r, sm) {
    root.insertAdjacentHTML("beforeend", revealHTML(r, sm));
  }

  function renderRoundSummary(root) {
    const n = state.playlist.length;
    const answered = Math.max(0, Math.min((state.idx || n) - (state.roundSkips || 0), n));
    const hits = state.roundHits || 0;
    const rate = answered ? Math.round(hits / answered * 100) : 0;
    const rt = ratingOf(state.chips);
    const broke = state.chips <= 0;
    root.innerHTML =
      '<div class="bet-head"><span>第 ' + state.roundNo + " 轮结束" + (broke ? "（本金输光）" : "") + "</span>" +
      '<span class="bet-chips">总筹码 ' + state.chips + "</span></div>" +
      '<div class="bet-reveal ' + (rate >= 60 ? "win" : "lose") + '">' +
      "<h3>评级 " + rt.grade + " · " + esc(rt.note) + "</h3>" +
      recapHTML() +
      '<p class="muted">本轮 ' + answered + " 题命中 " + hits + " 题（" + rate + "%）· 总筹码 <b>" + state.chips +
      "</b> · 最大连胜 " + state.best + " · 累计命中 " + state.hits + "</p>" +
      (broke ? "" : '<button id="betAgain" type="button">下一轮（' + n + " 题）</button>") +
      '<button id="betReset" type="button" class="ghost">重置筹码</button></div>';
    const again = $("#betAgain");
    if (again) again.addEventListener("click", () => { newRound(); render(); });
    $("#betReset").addEventListener("click", () => {
      state = blank(); saveState(); newRound(); render();
    });
  }

  /* ---------- 揭晓战斗动画：两卡对撞、震屏、火花，结果面板稍后升起 ---------- */
  function playBattle(sm, won) {
    const stage = document.querySelector(".bet-stage");
    const calm = global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (calm || !stage) { sfx("hit"); sfx(won ? "win" : "lose"); return; }
    stage.classList.add("battle");
    const fx = document.createElement("div");
    fx.className = "battle-fx";
    fx.innerHTML = '<i class="flash"></i><i class="ring"></i><i class="ring r2"></i>';
    for (let i = 0; i < 10; i++) {
      const sp = document.createElement("i");
      const ang = (Math.PI * 2 * i) / 10 + Math.random() * 0.3;
      const d = 62 + Math.random() * 40;
      sp.className = "spark";
      sp.style.setProperty("--dx", (Math.cos(ang) * d).toFixed(1) + "px");
      sp.style.setProperty("--dy", (Math.sin(ang) * d * 0.6).toFixed(1) + "px");
      sp.style.animationDelay = (0.34 + Math.random() * 0.06).toFixed(2) + "s";
      fx.appendChild(sp);
    }
    stage.appendChild(fx);
    const rev = document.querySelector(".bet-reveal");
    if (rev) rev.classList.add("battle-late");
    setTimeout(function () { sfx("hit"); }, 360);
    setTimeout(function () { sfx(won ? "win" : "lose"); }, 780);
    // 只收特效，battle 类留着：摘掉它会让 .bet-card.win 的 winPop 重新播一遍
    setTimeout(function () { if (fx.parentNode) fx.parentNode.removeChild(fx); }, 1600);
  }

  /* ---------- 交互 ---------- */
  function selectSide(side) {
    if (revealed) return;
    pick = side;
    // 第一次选边时启动 BGM（浏览器要求用户手势后才能出声）
    if (typeof SFX !== "undefined" && SFX.bgm) SFX.bgm();
    sfx("pick");
    render();
  }
  function doBet(kind) {
    if (revealed || !pick) return;
    const r = cur();
    let v = stakeOf(Number(kind));
    if (!(v > 0) || v > state.chips) return;
    sfx("chip");
    stake = v;
    betOdds = oddsFor(state.streak);
    betStreak = state.streak;
    state.chips -= v;
    revealed = true;
    const sm = sideMap(r.flip, r);
    const won = pick === sm.winSide;
    if (won) {
      state.chips += payout(stake, betOdds);
      state.hits += 1;
      state.roundHits += 1;
      state.streak += 1;
      if (state.streak > state.best) state.best = state.streak;
    } else {
      state.streak = 0;
      state.miss = (state.miss || []).concat([{
        text: (r.text || "").slice(0, 18),
        pick: pick === "left" ? sm.left : sm.right,
        winner: sm.winSide === "left" ? sm.left : sm.right,
      }]).slice(-20);
    }
    state.answered = (state.answered || 0) + 1;
    saveState();
    render();
    playBattle(sm, won);
  }
  function next() {
    if (state.chips <= 0) { state.idx = state.playlist.length; }
    else { state.idx += 1; }
    revealed = false;
    pick = null;
    stake = 0;
    saveState();
    render();
  }

  /* ---------- 挂载 ---------- */
  function onKey(ev) {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    const el = ev.target.closest ? ev.target.closest(".bet-card") : null;
    if (!el || revealed) return;
    ev.preventDefault();
    selectSide(el.getAttribute("data-side"));
  }
  function onRoot(ev) {
    if (ev.target.closest("[data-bgm]")) {
      if (typeof SFX !== "undefined" && SFX.toggleBgm) SFX.toggleBgm();
      render();
      return;
    }
    if (ev.target.closest("[data-sfx]")) {
      if (typeof SFX !== "undefined" && SFX.toggle) SFX.toggle();
      render();
      return;
    }
    const sideBtn = ev.target.closest(".bet-side-btn");
    if (sideBtn && !revealed) { selectSide(sideBtn.getAttribute("data-side")); return; }
    const sideEl = ev.target.closest(".bet-card");
    if (sideEl && !revealed) { selectSide(sideEl.getAttribute("data-side")); return; }
    const st = ev.target.closest("[data-pct]");
    if (st) { doBet(st.getAttribute("data-pct")); return; }
    if (ev.target.id === "betNext") next();
  }

  function reset() {
    if (!DECK) return;            // 数据没加载完，别动
    state = blank();
    saveState();
    newRound();
    render();
  }

  function mount() {
    const resetBtn = document.getElementById("betResetAll");
    if (resetBtn && !resetBtn.dataset.bound) {
      resetBtn.dataset.bound = "1";
      resetBtn.addEventListener("click", reset);
    }
    const root = document.getElementById("betRoot");
    if (!root) return;
    if (!mounted) {
      mounted = true;
      root.addEventListener("click", onRoot);
      root.addEventListener("keydown", onKey);
      root.addEventListener("mouseover", onRootMove);
    }
    if (root.getAttribute("data-ready") === "1") { render(); return; }
    Promise.all([
      fetch("./data/materials.json").then((r) => r.json()),
      fetch("./data/deck.json").then((r) => r.json()),
    ]).then(([d, k]) => {
      DATA = d; DECK = k;
      state = loadState();
      const bad = (state.playlist || []).some((i) => i >= DECK.rounds.length);
      if (!state.playlist.length || bad) newRound();
      root.setAttribute("data-ready", "1");
      render();
    }).catch(() => {
      root.innerHTML = '<p class="bet-src">加载失败：请确认 web/data/deck.json 存在（先跑 build/gen_deck.py）</p>';
    });
  }

  global.Bet = {
    mount,
    _t: { oddsFor, payout, shuffleTake, sideMap, stakeFor, ratingOf, PER_ROUND },
  };
})(window);
