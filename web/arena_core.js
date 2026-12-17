/* 擂台核心纯函数：抽题（避开最近两轮）与连胜赔率。无 DOM，可在 node 里直接测。 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.ArenaCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  var STREAK_ODDS = [2.0, 2.03, 2.22, 2.33, 3.14, 5.55, 6.18, 8.88];

  function oddsFor(streak) {
    var n = Math.max(0, Math.floor(streak || 0));
    return STREAK_ODDS[Math.min(n, STREAK_ODDS.length - 1)];
  }

  // rounds: [{id,...}]; recentIds: 最近两轮出现过的 id；n: 本轮题数
  function pickRound(rounds, recentIds, n, rand) {
    var rnd = rand || Math.random;
    var rec = {};
    (recentIds || []).forEach(function (id) { rec[id] = true; });
    var pool = (rounds || []).filter(function (x) { return !rec[x.id]; });
    if (pool.length < n) pool = (rounds || []).slice();   // 牌不够就允许重见
    var idx = pool.map(function (_, i) { return i; });
    for (var i = idx.length - 1; i > 0; i--) {
      var j = Math.floor(rnd() * (i + 1));
      var t = idx[i]; idx[i] = idx[j]; idx[j] = t;
    }
    return idx.slice(0, Math.min(n, pool.length)).map(function (i) { return pool[i]; });
  }

  return { STREAK_ODDS: STREAK_ODDS, oddsFor: oddsFor, pickRound: pickRound };
});
