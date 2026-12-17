/* 音效 + BGM：Web Audio 现场合成，不加载任何音频文件。
   用法：SFX.play("pick" | "chip" | "tick" | "win" | "lose" | "timeup" | "hit")
        SFX.toggle() 音效开关；开关存在 localStorage 的 dd.sfx。
        SFX.bgm() / SFX.toggleBgm() 音乐；开关存在 dd.bgm。 */
(function (root) {
  "use strict";
  var KEY = "dd.sfx";
  var ctx = null;
  var muted = false;
  try { muted = root.localStorage.getItem(KEY) === "0"; } catch (e) { /* 隐私模式 */ }

  function ctxRaw() {
    if (!ctx) {
      var C = root.AudioContext || root.webkitAudioContext;
      if (!C) return null;
      try { ctx = new C(); } catch (e) { return null; }
    }
    if (ctx.state !== "running") { try { ctx.resume(); } catch (e) { /* ignore */ } }
    return ctx;
  }
  function ac() {
    if (muted) return null;
    return ctxRaw();
  }
  /* 总线上挂一个压缩器：鼓和贝斯一起进来时不糊，整体也更「顶」 */
  var master = null;
  function dest(c) {
    if (!master) {
      master = c.createGain(); master.gain.value = 1.0;
      var comp = c.createDynamicsCompressor();
      comp.threshold.value = -18; comp.knee.value = 10; comp.ratio.value = 5;
      comp.attack.value = 0.003; comp.release.value = 0.16;
      master.connect(comp); comp.connect(c.destination);
    }
    return master;
  }
  function tone(freq, dur, type, vol, delay) {
    var c = ac();
    if (!c) return;
    var t0 = c.currentTime + (delay || 0);
    var o = c.createOscillator(), g = c.createGain();
    o.type = type || "sine";
    o.frequency.setValueAtTime(freq, t0);
    g.gain.setValueAtTime(0, t0);
    g.gain.linearRampToValueAtTime(vol, t0 + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(dest(c));
    o.start(t0); o.stop(t0 + dur + 0.02);
  }
  function slide(f1, f2, dur, type, vol) {
    var c = ac();
    if (!c) return;
    var t0 = c.currentTime;
    var o = c.createOscillator(), g = c.createGain();
    o.type = type || "sine";
    o.frequency.setValueAtTime(f1, t0);
    o.frequency.exponentialRampToValueAtTime(f2, t0 + dur);
    g.gain.setValueAtTime(vol, t0);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(dest(c));
    o.start(t0); o.stop(t0 + dur + 0.02);
  }
  var SOUNDS = {
    pick: function () { tone(720, 0.09, "square", 0.07); tone(1080, 0.12, "square", 0.07, 0.08); },
    chip: function () { tone(1400, 0.04, "triangle", 0.09); tone(420, 0.09, "triangle", 0.09, 0.02); },
    tick: function () { tone(900, 0.05, "sine", 0.05); },
    // 擂台交锋：低频撞击 + 金属噪声爆点
    hit: function () {
      var c = ac();
      if (!c) return;
      noise(c.currentTime, 0.15, 0.18, 1100);
      tone(110, 0.2, "sine", 0.24);
      slide(320, 70, 0.22, "sawtooth", 0.09);
    },
    win: function () { [523, 659, 784, 1047].forEach(function (f, i) { tone(f, 0.16, "triangle", 0.085, i * 0.09); }); },
    lose: function () { slide(330, 180, 0.35, "sawtooth", 0.07); },
    timeup: function () { tone(260, 0.16, "sine", 0.07); tone(196, 0.22, "sine", 0.07, 0.15); }
  };
  /* ---------- BGM：A 小调四和弦，132 BPM，现场合成（激情版） ---------- */
  var BPM = 132, STEPS = 64, ROOTS = [45, 41, 48, 43];   // Am F C G
  var ARP = [0, 3, 7, 12, 15, 19, 12, 7];
  var LEAD = [12, 15, 19, 24, 19, 15, 12, 7];
  var bgmOn = false, bgmTimer = null, bgmNext = 0, bgmStep = 0, bgmLoop = 0;
  // 默认开：进擂台第一次点击就起 BGM；只有用户显式点「音乐 关」才记成 "0"
  try { bgmOn = root.localStorage.getItem("dd.bgm") !== "0"; } catch (e) { /* ignore */ }
  function mtof(m) { return 440 * Math.pow(2, (m - 69) / 12); }
  function blip(freq, dur, type, vol, at, slideTo) {
    var c = ac(); if (!c) return;
    var o = c.createOscillator(), g = c.createGain(), f = c.createBiquadFilter();
    o.type = type; o.frequency.setValueAtTime(freq, at);
    if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, at + dur);
    f.type = "lowpass"; f.frequency.setValueAtTime(type === "sawtooth" ? 820 : 3200, at);
    g.gain.setValueAtTime(0, at);
    g.gain.linearRampToValueAtTime(vol, at + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, at + dur);
    o.connect(f); f.connect(g); g.connect(dest(c));
    o.start(at); o.stop(at + dur + 0.02);
  }
  var noiseBuf = null;
  function noise(at, dur, vol, hp) {
    var c = ac(); if (!c) return;
    if (!noiseBuf) {
      noiseBuf = c.createBuffer(1, c.sampleRate * 0.3, c.sampleRate);
      var d = noiseBuf.getChannelData(0);
      for (var i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    var src = c.createBufferSource(), g = c.createGain(), f = c.createBiquadFilter();
    src.buffer = noiseBuf; f.type = "highpass"; f.frequency.value = hp || 6000;
    g.gain.setValueAtTime(vol, at); g.gain.exponentialRampToValueAtTime(0.0001, at + dur);
    src.connect(f); f.connect(g); g.connect(dest(c));
    src.start(at); src.stop(at + dur + 0.01);
  }
  function bgmStepPlay(i, at) {
    var bar = Math.floor(i / 16) % 4, root = ROOTS[bar];
    var beat = 60 / BPM, s16 = beat / 4, b = i % 16;
    // 鼓：四拍底鼓 + 反拍补点 + 2/4 拍军鼓 + 16 分踩镲 + 尾小节滚奏
    if (b % 4 === 0) blip(150, 0.22, "sine", 0.22, at, 44);
    if (b === 6 || b === 14) blip(120, 0.16, "sine", 0.13, at, 46);
    if (b === 4 || b === 12) { noise(at, 0.14, 0.10, 1600); blip(200, 0.08, "triangle", 0.05, at, 150); }
    if (b % 2 === 0) noise(at, 0.03, 0.022, 9000);
    if (b % 4 === 2) noise(at, 0.11, 0.05, 7000);
    if (bar === 3 && b >= 12) noise(at, 0.07, 0.05 + (b - 12) * 0.015, 1500);
    // 贝斯：八分音符，每半小节跳一次高八度
    if (b % 2 === 0) blip(mtof(root + (b % 8 === 4 ? 12 : 0)), beat * 0.38, "sawtooth", 0.16, at);
    // 和弦垫：每小节一层
    if (b === 0) {
      blip(mtof(root + 12), beat * 3.8, "sawtooth", 0.045, at);
      blip(mtof(root + 19), beat * 3.8, "sawtooth", 0.035, at);
    }
    // 琶音：十六分音符，满格推进
    var n = ARP[(b + bar * 2) % ARP.length];
    blip(mtof(root + 24 + n), s16 * 0.9, "triangle", 0.075, at);
    if (b % 4 === 2) blip(mtof(root + 36 + n), s16 * 0.5, "square", 0.02, at);
    // 主旋律：每拍一下，隔轮换高八度 + 一点回声
    if (b % 4 === 0) {
      var lv = LEAD[((b / 4) + bar * 2) % LEAD.length];
      var loct = (bgmLoop % 2) ? 36 : 24;
      blip(mtof(root + loct + lv), beat * 0.5, "square", 0.05, at);
      blip(mtof(root + loct + lv), beat * 0.3, "square", 0.014, at + s16 * 3);
    }
  }
  function schedule() {
    var c = ac(); if (!c) return;
    if (!root.document || !root.document.getElementById("betRoot")) { stopBgm(); return; }
    while (bgmNext < c.currentTime + 0.15) {
      bgmStepPlay(bgmStep, bgmNext);
      bgmStep = (bgmStep + 1) % STEPS;
      if (bgmStep === 0) bgmLoop++;
      bgmNext += (60 / BPM) / 4;
    }
  }
  function startBgm() {
    if (!bgmOn || bgmTimer) return;
    var c = ac(); if (!c) return;
    bgmNext = c.currentTime + 0.08; bgmStep = 0; bgmLoop = 0;
    bgmTimer = setInterval(schedule, 25);
  }
  function stopBgm() {
    if (bgmTimer) { clearInterval(bgmTimer); bgmTimer = null; }
  }

  var SFX = {
    play: function (name) { var f = SOUNDS[name]; if (f) { try { f(); } catch (e) { /* ignore */ } } },
    bgm: function () { startBgm(); },
    toggleBgm: function () {
      bgmOn = !bgmOn;
      try { root.localStorage.setItem("dd.bgm", bgmOn ? "1" : "0"); } catch (e) { /* ignore */ }
      if (bgmOn) {
        // 开 BGM 时顺手把静音解除，否则会「开了却没声」
        if (muted) { muted = false; try { root.localStorage.setItem(KEY, "1"); } catch (e) { /* ignore */ } }
        startBgm();
      } else { stopBgm(); }
      return bgmOn;
    },
    get bgmOn() { return bgmOn; },
    toggle: function () {
      muted = !muted;
      try { root.localStorage.setItem(KEY, muted ? "0" : "1"); } catch (e) { /* ignore */ }
      if (!muted) tone(880, 0.08, "triangle", 0.05);
      return !muted;
    },
    get muted() { return muted; }
  };
  root.SFX = SFX;
  // 任意一次点击/触摸就把音频上下文解锁，避免第一次点卡片时被浏览器挂起
  if (root.document && root.document.addEventListener) {
    root.document.addEventListener("pointerdown", function () {
      ctxRaw();
      // 在擂台页第一次点击就把 BGM 接上；离开擂台时 schedule() 会自己停
      if (bgmOn && !bgmTimer && root.document.getElementById("betRoot")) startBgm();
    }, true);
  }
  if (typeof module !== "undefined" && module.exports) module.exports = SFX;
})(typeof window !== "undefined" ? window : globalThis);
