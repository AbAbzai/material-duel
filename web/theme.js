/* 深浅色主题：默认跟随系统，手动切过之后记住；?theme=dark|light 可临时覆盖 */
(function (root) {
  var KEY = "dd.theme";
  var doc = root.document;

  function systemDark() {
    try { return !!(root.matchMedia && root.matchMedia("(prefers-color-scheme: dark)").matches); } catch (e) { return false; }
  }
  function stored() {
    try { var v = root.localStorage.getItem(KEY); return v === "dark" || v === "light" ? v : null; } catch (e) { return null; }
  }
  function fromUrl() {
    try {
      var v = new URLSearchParams(root.location.search).get("theme");
      return v === "dark" || v === "light" ? v : null;
    } catch (e) { return null; }
  }
  function current() {
    return doc.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }
  function paintBtn() {
    var b = doc.getElementById("themeBtn");
    if (!b) return;
    var dark = current() === "dark";
    b.textContent = dark ? "☀ 浅色" : "☾ 深色";
    b.setAttribute("title", dark ? "切换到浅色模式" : "切换到深色模式");
    b.setAttribute("aria-pressed", dark ? "true" : "false");
  }
  function apply(t, remember) {
    var v = t === "dark" ? "dark" : "light";
    doc.documentElement.setAttribute("data-theme", v);
    if (remember) { try { root.localStorage.setItem(KEY, v); } catch (e) {} }
    paintBtn();
  }
  function toggle() {
    apply(current() === "dark" ? "light" : "dark", true);
    root.dispatchEvent(new root.Event("themechange"));
  }
  function mount() {
    paintBtn();
    var b = doc.getElementById("themeBtn");
    if (b) b.addEventListener("click", toggle);
  }
  root.addEventListener("storage", function (e) {
    if (e.key === KEY && (e.newValue === "dark" || e.newValue === "light")) apply(e.newValue, false);
  });
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", mount);
  else mount();
  root.Theme = { toggle: toggle, current: current, apply: apply, systemDark: systemDark };
})(window);
