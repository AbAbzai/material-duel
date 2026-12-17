// 纯展示工具：雷达图、转义、档位名。不依赖页面状态，方便单独改。
(function (global) {
  "use strict";

  function hexA(hex, a) {
    const h = hex.replace("#", "");
    const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  }

  const GRADE_SCORE = { "很高": 5, "高": 4, "中": 3, "低": 2, "很低": 1 };

  function radarValue(mat, dim) {
    if (dim === "硬度") return Number(mat.hardness) || 1;
    const v = (mat.dims || {})[dim];
    const n = Number(v);
    if (isFinite(n) && n > 0) return n;
    return GRADE_SCORE[v] || 0;
  }

  function gradeOf(score) {
    const v = Math.round(Number(score) || 0);
    return ["", "很低", "低", "中", "高", "很高"][Math.max(0, Math.min(5, v))] || "";
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function frame(canvas) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width;
    const cx = W / 2;
    const cy = W / 2 + 6;
    const R = W * 0.33;
    return { ctx, W, cx, cy, R };
  }

  // dims/labels 由调用方传入（页面按 data 决定九轴），color 决定主色
  function drawRadar(canvas, mat, cfg) {
    const { dims, labels } = cfg;
    let color = typeof cfg.color === "function" ? cfg.color(mat) : cfg.color;
    if (!color) color = "#8A8F98";
    if (!dims || !dims.length) return;
    const { ctx, cx, cy, R } = frame(canvas);
    ctx.clearRect(0, 0, canvas.width, canvas.width);
    const n = dims.length;
    const angles = dims.map((_, i) => -Math.PI / 2 + (i * 2 * Math.PI) / n);
    const pt = (i, r) => [cx + Math.cos(angles[i]) * r, cy + Math.sin(angles[i]) * r];

    ctx.strokeStyle = "#E2E5EA";
    ctx.lineWidth = 1;
    for (let ring = 1; ring <= 5; ring++) {
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const [x, y] = pt(i, (R * ring) / 5);
        i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      }
      ctx.closePath();
      ctx.stroke();
    }
    for (let i = 0; i < n; i++) {
      const [x, y] = pt(i, R);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(x, y);
      ctx.stroke();
    }

    ctx.beginPath();
    dims.forEach((dim, i) => {
      const v = radarValue(mat, dim);
      const [x, y] = pt(i, (R * v) / 5);
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    ctx.closePath();
    ctx.fillStyle = hexA(color, 0.16);
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.stroke();

    dims.forEach((dim, i) => {
      const v = radarValue(mat, dim);
      const [x, y] = pt(i, (R * v) / 5);
      ctx.beginPath();
      ctx.arc(x, y, 2.8, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      const [lx, ly] = pt(i, R + 22);
      ctx.font = "13px 'Microsoft YaHei', sans-serif";
      ctx.fillStyle = "#4A5060";
      ctx.textAlign = Math.abs(lx - cx) < 6 ? "center" : lx > cx ? "left" : "right";
      ctx.textBaseline = "middle";
      ctx.fillText(labels[i], lx, ly);
    });
  }

  // 一对一双色雷达：A 实线填充，B 虚线
  function drawDuelRadar(canvas, a, b, cfg) {
    const { dims, labels, colorOf } = cfg;
    const { ctx, cx, cy, R } = frame(canvas);
    ctx.clearRect(0, 0, canvas.width, canvas.width);
    const n = dims.length;
    const angles = dims.map((_, i) => -Math.PI / 2 + (i * 2 * Math.PI) / n);
    const pt = (i, r) => [cx + Math.cos(angles[i]) * r, cy + Math.sin(angles[i]) * r];

    ctx.strokeStyle = "#E2E5EA";
    ctx.lineWidth = 1;
    for (let ring = 1; ring <= 5; ring++) {
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const [x, y] = pt(i, (R * ring) / 5);
        i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      }
      ctx.closePath();
      ctx.stroke();
    }
    for (let i = 0; i < n; i++) {
      const [x, y] = pt(i, R);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(x, y);
      ctx.stroke();
    }

    [a, b].forEach((mat, k) => {
      const color = colorOf(mat);
      ctx.beginPath();
      dims.forEach((dim, i) => {
        const v = radarValue(mat, dim);
        const [x, y] = pt(i, (R * v) / 5);
        i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      });
      ctx.closePath();
      ctx.fillStyle = hexA(color, k ? 0.1 : 0.16);
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.setLineDash(k ? [5, 4] : []);
      ctx.stroke();
      ctx.setLineDash([]);
    });

    ctx.fillStyle = "#4A5060";
    ctx.font = "13px 'Microsoft YaHei', sans-serif";
    dims.forEach((dim, i) => {
      const [lx, ly] = pt(i, R + 22);
      ctx.textAlign = Math.abs(lx - cx) < 6 ? "center" : lx > cx ? "left" : "right";
      ctx.textBaseline = "middle";
      ctx.fillText(labels[i], lx, ly);
    });
  }

  global.UI = { hexA, radarValue, gradeOf, escapeHtml, drawRadar, drawDuelRadar };
})(window);
