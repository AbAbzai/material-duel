/* 材料标本块：32×32 像素网格 + 硬边，纯 SVG、无依赖。
   接口：Swatch.svg(short, size) / Swatch.draw(short, size) / Swatch.list() / Swatch.spec(short)。
   键名与 web/data/materials.json 的 short 完全一致（62 种）。
   draw() 返回 [x,y,w,h,color,opacity] 指令，svg() 与截图脚本共用同一份。 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.Swatch = factory();
})(typeof self !== "undefined" ? self : this, function () {
  var BG = "#f7f9fb", BD = "#dde3ec";

  /* [短名, 形态, 底色, 纹理, 印记, 一句话] */
  var TABLE = [
    ["低碳钢 Q235", "plate", "#9aa0a6", "rust", "", "热轧板 · 锈斑 · 灰"],
    ["中碳钢 45", "plate", "#a8a9a2", "brushV", "", "轧制 · 细纹 · 灰"],
    ["不锈钢 304", "plate", "#b4b5ad", "brushH", "", "冷轧 · 横纹 · 暖灰"],
    ["不锈钢 316L", "plate", "#96aab9", "brushV", "", "轧制 · 竖拉丝 · 冷蓝"],
    ["双相钢 2205", "plate", "#a7adb3", "band", "", "双相层带 · 银灰"],
    ["铝合金 6061", "plate", "#c3c8cc", "soft", "", "挤压板 · 哑光 · 浅灰"],
    ["铝合金 7075", "plate", "#b9c0c6", "brushH", "", "航空板 · 细纹"],
    ["钛合金 TC4", "plate", "#8b96a7", "hatch", "", "板 · 斜向刀纹"],
    ["工业纯钛 TA2", "plate", "#b6bcc2", "metal", "", "板 · 柔光 · 浅银"],
    ["镁合金 AZ91D", "plate", "#b3b7ba", "grain", "", "铸态 · 麻面"],
    ["黄铜 H62", "plate", "#c9a24b", "brushH", "", "板 · 金黄"],
    ["铍铜 QBe2", "plate", "#c48a5a", "metal", "", "铜色 · 高导电"],
    ["镍基 Inconel 718", "plate", "#8a8578", "brushV", "", "橄榄灰 · 耐高温"],
    ["冷作模具钢 Cr12MoV", "plate", "#8f949a", "soft", "", "镜面 · 深灰"],
    ["钠钙玻璃", "sheet", "#cfe6df", "glass", "", "透明 · 微绿 · 气泡"],
    ["硼硅玻璃 3.3", "sheet", "#cfe2ea", "glass", "", "透明 · 微蓝 · 气泡"],
    ["石英玻璃", "sheet", "#dbeef2", "glass", "", "透明 · 无色 · 气泡"],
    ["氧化铝陶瓷 99%", "tile", "#f0ebdd", "fine", "", "陶瓷 · 象牙白"],
    ["SiC 陶瓷（烧结）", "tile", "#4a4f52", "grain", "", "陶瓷 · 深灰"],
    ["氮化硅陶瓷 Si₃N₄", "tile", "#535960", "grain", "", "陶瓷 · 深灰"],
    ["氧化锆陶瓷 ZrO₂", "tile", "#efe9d8", "fine", "", "陶瓷 · 奶白"],
    ["石墨", "tile", "#4a4a4a", "sheen", "", "石墨 · 金属光泽"],
    ["金刚石 CVD", "sheet", "#dff2f0", "sparkle", "", "透明 · 高导热"],
    ["氮化铝陶瓷 AlN", "tile", "#dfe3e5", "fine", "", "陶瓷 · 浅灰"],
    ["碳化硼陶瓷 B₄C", "tile", "#3f4245", "grain", "", "陶瓷 · 近黑"],
    ["水泥砂浆", "tile", "#b9b4aa", "rough", "", "水泥 · 粗颗粒"],
    ["聚乙烯 HDPE", "sheet", "#e8ecef", "milky", "", "半透 · 乳白"],
    ["聚丙烯 PP", "sheet", "#d9dde0", "milky", "", "半透 · 灰白"],
    ["PVC-U 硬质", "plate", "#cfd4d6", "soft", "", "硬质 · 浅灰"],
    ["ABS", "plate", "#d9d6cf", "fine", "", "工程塑料 · 米灰"],
    ["亚克力 PMMA", "sheet", "#e6f2f7", "gloss", "", "透明 · 高透"],
    ["聚碳酸酯 PC", "sheet", "#cfe4ee", "gloss", "", "透明 · 微蓝"],
    ["尼龙 PA6", "plate", "#e3e1d8", "fine", "", "工程塑料 · 米白"],
    ["聚甲醛 POM", "plate", "#e6e4de", "soft", "", "工程塑料 · 白"],
    ["聚酯 PET", "sheet", "#dfeef2", "gloss", "", "透明 · 微蓝"],
    ["聚酰亚胺 PI", "sheet", "#b98a3f", "gloss", "", "琥珀膜 · 耐高温"],
    ["聚四氟乙烯 PTFE", "plate", "#f2f4f2", "soft", "", "蜡白 · 不粘"],
    ["环氧树脂 EP", "plate", "#a9782f", "gloss", "", "琥珀 · 浇注"],
    ["酚醛树脂 PF", "plate", "#6b4a35", "fine", "", "深棕 · 热固"],
    ["天然橡胶 NR", "plate", "#6b6257", "rubber", "", "哑光 · 深灰褐"],
    ["硅橡胶 VMQ", "plate", "#d8d5cf", "rubber", "", "哑光 · 浅灰"],
    ["丁腈橡胶 NBR", "plate", "#4f4a44", "rubber", "", "哑光 · 深灰"],
    ["CFRP T300/环氧", "weave", "#24272d", "twill", "", "斜纹编织 · 黑"],
    ["GFRP 玻纤/环氧", "weave", "#b9cfc2", "twill", "", "玻纤布 · 浅绿灰"],
    ["芳纶/环氧", "weave", "#c9b25a", "twill", "", "芳纶布 · 土黄"],
    ["GF-PA6", "plate", "#cfd3c7", "speckle", "", "玻纤增强 · 麻点"],
    ["CF/PEEK", "weave", "#2f3236", "twill", "", "斜纹 · 深灰"],
    ["玻纤/乙烯基酯", "weave", "#cfe0d8", "twill", "", "船用玻纤 · 浅绿"],
    ["碳/玻混杂", "weave", "#4a4f52", "mixed", "", "碳玻混编"],
    ["SiC/Al 金属基", "plate", "#9aa0a4", "speckle", "", "金属基 · 颗粒"],
    ["钢/铝复合板", "plate", "#b0b6ba", "band", "", "双层复合"],
    ["SiC/SiC 陶瓷基", "tile", "#8a8f8c", "grain", "", "陶瓷基 · 灰"],
    ["C/C 复合材料", "tile", "#3a3a3a", "porous", "", "碳/碳 · 多孔黑"],
    ["铝蜂窝夹层", "honeycomb", "#c3c9cf", "", "", "铝蜂窝 · 银"],
    ["泡沫铝", "foam", "#b8bec4", "", "", "泡沫铝 · 多孔"],
    ["单晶硅", "wafer", "#bbc2ca", "iridescent", "semi", "镜面圆片 · 彩虹晕"],
    ["PZT 压电陶瓷", "tile", "#c2ab7e", "speckle", "piezo", "陶瓷 · 土黄"],
    ["NdFeB 钕铁硼", "magnet", "#4a4f57", "metal", "", "磁体 · N/S 端"],
    ["NiTi 形状记忆", "plate", "#a8aeb5", "metal", "", "记忆合金 · 银灰"],
    ["砷化镓 GaAs", "wafer", "#6b6f74", "iridescent", "semi", "镜面圆片 · 深灰"],
    ["锰锌铁氧体 MnZn", "tile", "#5a5a5f", "sheen", "magnet", "软磁 · 深灰"],
    ["碲化铋 Bi₂Te₃", "tile", "#8f9aa6", "sheen", "semi", "热电 · 灰蓝"]
  ];

  /* 手工调过的调色（其余按底色自动明暗） */
  var FIX = {
    "不锈钢 304": { light: "#dedfd8", dark: "#85867e", outline: "#5d5e57" },
    "不锈钢 316L": { light: "#d7e5ee", dark: "#5f7484", outline: "#43545f" },
    "钛合金 TC4": { light: "#ccd5df", dark: "#5c6774", outline: "#3f4852" },
    "CFRP T300/环氧": { light: "#3d424a", dark: "#14161a", outline: "#0b0d10" },
    "CF/PEEK": { light: "#4a4f55", dark: "#1c1e21", outline: "#0e1012" },
    "PZT 压电陶瓷": { light: "#e3d2ab", dark: "#8f794a", outline: "#6b5834" },
    "氮化硅陶瓷 Si₃N₄": { light: "#767d85", dark: "#34383d", outline: "#232629" },
    "氧化铝陶瓷 99%": { light: "#ffffff", dark: "#c9bfaa", outline: "#b3aa97" },
    "聚碳酸酯 PC": { light: "#eef9fd", dark: "#6fa3bd", outline: "#4c7f99" },
    "NdFeB 钕铁硼": { light: "#929aa3", dark: "#2b2f34", outline: "#1b1e22" },
    "单晶硅": { light: "#f0f4f8", dark: "#7e868e", outline: "#5b6269" },
    "砷化镓 GaAs": { light: "#9aa1a8", dark: "#454a4f", outline: "#2b2f33" },
    "黄铜 H62": { light: "#e2c47c", dark: "#8d7134", outline: "#543f1f" },
    "铍铜 QBe2": { light: "#dfb08a", dark: "#8a5c37", outline: "#523722" },
    "镍基 Inconel 718": { light: "#b0aca2", dark: "#615d54", outline: "#3a3732" },
    "石墨": { light: "#7d7d7d", dark: "#343434", outline: "#1f1f1f" },
    "C/C 复合材料": { light: "#6b6b6b", dark: "#242424", outline: "#141414" },
    "金刚石 CVD": { light: "#ffffff", dark: "#9fb6b2", outline: "#5e7570" },
    "聚酰亚胺 PI": { light: "#d9a75c", dark: "#81602c", outline: "#4d391a" },
    "酚醛树脂 PF": { light: "#a38a7a", dark: "#4b3425", outline: "#2d1f16" },
    "天然橡胶 NR": { light: "#9a948c", dark: "#4b453d", outline: "#2d2924" },
    "碳/玻混杂": { light: "#8fa89a", dark: "#2c3033", outline: "#1a1d1f" },
    "铝蜂窝夹层": { light: "#e6eaee", dark: "#8b959e", outline: "#5f6870" },
    "泡沫铝": { light: "#dfe3e7", dark: "#7f878f", outline: "#565e66" }
  };

  function shade(hex, f) {
    var n = parseInt(hex.slice(1), 16);
    var r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    function mix(c) { return Math.round(f > 0 ? c + (255 - c) * f : c * (1 + f)); }
    return "#" + [mix(r), mix(g), mix(b)].map(function (v) {
      return ("0" + Math.max(0, Math.min(255, v)).toString(16)).slice(-2);
    }).join("");
  }

  var DATA = {};
  TABLE.forEach(function (row) {
    var short = row[0], base = row[2];
    var fix = FIX[short] || {};
    DATA[short] = {
      form: row[1], base: base, tex: row[3],
      marks: row[4] ? row[4].split(",") : [],
      note: row[5],
      light: fix.light || shade(base, 0.38),
      dark: fix.dark || shade(base, -0.30),
      outline: fix.outline || shade(base, -0.58)
    };
  });

  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function spec(short) { return DATA[short] || null; }
  function list() { return Object.keys(DATA); }
  function rc(c, x, y, w, h, fill, op) { c.push([x, y, w, h, fill, op === undefined ? 1 : op]); }

  function glyph(c, x, y, bmp, fill) {
    for (var j = 0; j < bmp.length; j++) {
      for (var i = 0; i < bmp[j].length; i++) {
        if (bmp[j].charAt(i) === "1") rc(c, x + i, y + j, 1, 1, fill, 1);
      }
    }
  }

  function seeded(short) {
    var s = 17;
    for (var i = 0; i < short.length; i++) s = (s * 33 + short.charCodeAt(i)) % 2147483647;
    return function () { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; };
  }

  function plateCmds(d, size, short) {
    var c = [];
    var rows = [[9, 10, 23], [10, 9, 24], [11, 8, 25], [12, 7, 26], [13, 6, 27],
      [14, 5, 27], [15, 5, 27], [16, 5, 27], [17, 5, 27], [18, 5, 27],
      [19, 5, 27], [20, 5, 27], [21, 5, 27], [22, 6, 26]];
    for (var r = 0; r < rows.length; r++) {
      var y = rows[r][0], x0 = rows[r][1], x1 = rows[r][2];
      for (var x = x0; x <= x1; x++) {
        var col;
        if (x === x0 || x === x1) col = d.outline;
        else if (y === 22) col = d.dark;
        else if (y <= 12) col = ((x + y) % 7 === 0) ? d.base : d.light;
        else col = d.base;
        rc(c, x, y, 1, 1, col, 1);
      }
    }
    var rnd = seeded(short || "metal");
    if (d.tex === "brushH") {
      for (var ty = 14; ty <= 21; ty += 2) {
        for (var tx = 7; tx <= 25; tx += 4) rc(c, tx, ty, 2, 1, d.light, 0.5);
      }
    } else if (d.tex === "brushV") {
      for (var vx = 8; vx <= 25; vx += 3) rc(c, vx, 14, 1, 8, d.light, 0.42);
    } else if (d.tex === "hatch") {
      for (var hy = 13; hy <= 21; hy++) {
        for (var hx = 6; hx <= 26; hx++) {
          if ((hx - hy + 64) % 3 === 0) rc(c, hx, hy, 1, 1, d.light, 0.25);
        }
      }
    } else if (d.tex === "metal") {
      for (var k = 0; k < 12; k++) rc(c, 7 + ((k * 7) % 18), 13 + ((k * 5) % 8), 1, 1, d.light, 0.35);
    } else if (d.tex === "band") {
      for (var by = 13; by <= 21; by++) {
        if ((by - 13) % 4 < 2) rc(c, 6, by, 21, 1, d.light, 0.22);
        else rc(c, 6, by, 21, 1, d.dark, 0.12);
      }
    } else if (d.tex === "rust") {
      for (var rp = 0; rp < 9; rp++) {
        var rx = 7 + Math.floor(rnd() * 18), ry = 14 + Math.floor(rnd() * 7);
        rc(c, rx, ry, 2, 1, "#a8613a", 0.75);
        rc(c, rx + 1, ry + 1, 1, 1, "#8a4a2b", 0.6);
      }
    } else if (d.tex === "speckle") {
      for (var s = 0; s < 20; s++) rc(c, 6 + Math.floor(rnd() * 21), 13 + Math.floor(rnd() * 9), 1, 1, rnd() < 0.5 ? d.light : d.dark, 0.5);
    } else if (d.tex === "grain") {
      for (var g = 0; g < 16; g++) rc(c, 6 + Math.floor(rnd() * 21), 13 + Math.floor(rnd() * 9), 1, 1, d.light, 0.35);
    } else if (d.tex === "rubber") {
      for (var q = 0; q < 18; q++) rc(c, 6 + Math.floor(rnd() * 21), 13 + Math.floor(rnd() * 9), 1, 1, d.dark, 0.3);
    } else if (d.tex === "gloss") {
      for (var e = 0; e < 6; e++) rc(c, 8 + e, 14 + e, 1, 1, d.light, 0.35);
    } else {
      for (var f = 0; f < 10; f++) rc(c, 8 + f, 14 + f, 1, 1, d.light, 0.35);
    }
    for (var sp = 0; sp < 8; sp++) rc(c, 12 + sp, 10, 1, 1, "#ffffff", 0.20);
    for (var b = 6; b <= 26; b += 2) rc(c, b, 23, 1, 1, "#8b97a8", 0.30);
    return c;
  }

  function tileCmds(d, size, short) {
    var c = [];
    for (var y = 8; y <= 24; y++) {
      for (var x = 7; x <= 24; x++) {
        var edge = (x === 7 || x === 24 || y === 8 || y === 24);
        var col;
        if (edge) col = d.outline;
        else if (y === 9 || x === 8) col = d.light;
        else if (y === 23 || x === 23) col = d.dark;
        else col = d.base;
        rc(c, x, y, 1, 1, col, 1);
      }
    }
    var rnd = seeded(short || "tile");
    if (d.tex === "speckle") {
      for (var i = 0; i < 30; i++) rc(c, 9 + Math.floor(rnd() * 14), 10 + Math.floor(rnd() * 13), 1, 1, rnd() < 0.35 ? d.dark : d.light, 0.9);
    } else if (d.tex === "grain") {
      for (var j = 0; j < 22; j++) rc(c, 9 + Math.floor(rnd() * 14), 10 + Math.floor(rnd() * 13), 1, 1, d.light, 0.4);
    } else if (d.tex === "fine") {
      for (var k = 0; k < 22; k++) rc(c, 9 + Math.floor(rnd() * 14), 10 + Math.floor(rnd() * 13), 1, 1, d.dark, 0.35);
    } else if (d.tex === "sheen") {
      for (var s = 0; s < 14; s++) rc(c, 9 + Math.floor(rnd() * 14), 10 + Math.floor(rnd() * 13), 1, 1, d.light, 0.5);
      for (var s2 = 0; s2 < 6; s2++) rc(c, 12 + s2, 18 - s2 * 2, 1, 1, "#ffffff", 0.22);
    } else if (d.tex === "rough") {
      for (var r = 0; r < 14; r++) rc(c, 9 + Math.floor(rnd() * 13), 10 + Math.floor(rnd() * 12), 2, 2, rnd() < 0.5 ? d.dark : d.light, 0.55);
    } else if (d.tex === "porous") {
      for (var p = 0; p < 7; p++) {
        var px = 9 + Math.floor(rnd() * 12), py = 10 + Math.floor(rnd() * 11);
        rc(c, px, py, 2, 2, "#0d0d0d", 0.9);
        rc(c, px, py, 1, 1, "#555555", 0.5);
      }
    }
    return c;
  }

  function weaveCmds(d, size, short) {
    var c = [];
    for (var y = 7; y <= 25; y++) {
      for (var x = 6; x <= 25; x++) {
        var edge = (x === 6 || x === 25 || y === 7 || y === 25);
        if (edge) { rc(c, x, y, 1, 1, d.outline, 1); continue; }
        var on = (((x - 7) + (y - 8)) % 4) < 2;
        rc(c, x, y, 1, 1, on ? d.light : d.base, 1);
      }
    }
    for (var gx = 7; gx <= 24; gx += 2) {
      for (var gy = 8; gy <= 23; gy += 2) {
        if (((Math.floor((gx - 7) / 2) + Math.floor((gy - 8) / 2)) % 4) === 0) rc(c, gx, gy, 1, 1, d.dark, 0.45);
      }
    }
    return c;
  }

  function sheetCmds(d, size, short) {
    var c = [];
    for (var y = 9; y <= 24; y++) {
      for (var x = 7; x <= 24; x++) {
        var on = ((x >> 1) + (y >> 1)) % 2 === 0;
        rc(c, x, y, 1, 1, on ? "#e7eef6" : "#f6fafc", 1);
      }
    }
    var tint = d.form === "sheet" && d.tex === "milky" ? 0.55 : (d.tex === "sparkle" ? 0.06 : 0.13);
    for (var ty = 9; ty <= 24; ty++) {
      for (var tx = 7; tx <= 24; tx++) rc(c, tx, ty, 1, 1, d.base, tint);
    }
    if (d.tex === "sparkle") {
      var rnd = seeded(short || "spark");
      for (var s = 0; s < 10; s++) rc(c, 8 + Math.floor(rnd() * 16), 10 + Math.floor(rnd() * 13), 1, 1, "#ffffff", 0.85);
    } else if (d.tex === "milky") {
      for (var m = 0; m < 10; m++) rc(c, 8 + m * 2, 12 + (m % 3) * 4, 2, 1, "#ffffff", 0.18);
    } else if (d.tex === "glass") {
      var bg = seeded(short || "glass");
      for (var b = 0; b < 5; b++) {
        var bx = 9 + Math.floor(bg() * 13), by = 10 + Math.floor(bg() * 11);
        rc(c, bx, by, 2, 1, d.dark, 0.55);
        rc(c, bx, by + 1, 1, 1, d.dark, 0.35);
        rc(c, bx + 1, by - 1, 1, 1, "#ffffff", 0.7);
      }
    }
    for (var i = 0; i < 9; i++) rc(c, 9 + i * 2, 22 - i, 2, 1, "#ffffff", 0.5);
    for (var fy = 8; fy <= 25; fy++) {
      rc(c, 6, fy, 1, 1, d.outline, 1);
      rc(c, 25, fy, 1, 1, d.outline, 1);
    }
    for (var fx = 6; fx <= 25; fx++) {
      rc(c, fx, 8, 1, 1, d.outline, 1);
      rc(c, fx, 25, 1, 1, d.outline, 1);
    }
    return c;
  }

  function waferCmds(d, size, short) {
    var c = [];
    var cx = 16, cy = 16, r = 10;
    for (var y = cy - r; y <= cy + r; y++) {
      var dx = Math.floor(Math.sqrt(r * r - (y - cy) * (y - cy)));
      var x0 = cx - dx, x1 = cx + dx;
      for (var x = x0; x <= x1; x++) {
        var col;
        if (x === x0 || x === x1) col = d.outline;
        else if (x < 17 && y < 19 && (x * 3 + y * 5) % 11 === 0) col = d.light;
        else col = d.base;
        rc(c, x, y, 1, 1, col, 1);
      }
    }
    for (var i = 0; i < 16; i++) {
      var ang = Math.PI * (1.05 + i * 0.055);
      var px = Math.floor(cx + Math.cos(ang) * 8.2), py = Math.floor(cy + Math.sin(ang) * 8.2);
      rc(c, px, py, 1, 1, i % 2 ? "#c77fb3" : "#8fc7c0", 0.40);
    }
    for (var k = 0; k < 4; k++) rc(c, 11 + k, 11 + k, 1, 1, "#ffffff", 0.5);
    rc(c, 15, 27, 2, 1, d.dark, 1);
    return c;
  }

  function magnetCmds(d, size, short) {
    var c = plateCmds(d, size, short);
    for (var y = 13; y <= 21; y++) {
      for (var x = 6; x <= 9; x++) rc(c, x, y, 1, 1, "#c0392b", 0.95);
      for (var x2 = 23; x2 <= 26; x2++) rc(c, x2, y, 1, 1, "#2c5d8a", 0.95);
    }
    if (size >= 72) {
      glyph(c, 7, 16, ["110", "101", "101", "101", "101"], "#ffffff");
      glyph(c, 24, 16, ["011", "100", "010", "001", "110"], "#ffffff");
    }
    return c;
  }

  function honeycombCmds(d, size, short) {
    var c = [];
    for (var y = 7; y <= 25; y++) {
      for (var x = 5; x <= 26; x++) {
        rc(c, x, y, 1, 1, d.light, 1);
      }
    }
    for (var row = 0; row < 3; row++) {
      var oy = 9 + row * 6;
      var off = (row % 2) ? 2 : 0;
      for (var col = 0; col < 4; col++) {
        var ox = 6 + col * 5 + off;
        if (ox + 4 > 26) continue;
        for (var yy = oy; yy < oy + 4; yy++) {
          for (var xx = ox; xx < ox + 4; xx++) {
            var wall = (xx === ox || xx === ox + 3 || yy === oy || yy === oy + 3);
            rc(c, xx, yy, 1, 1, wall ? d.dark : "#eef1f4", 1);
          }
        }
      }
    }
    return c;
  }

  function foamCmds(d, size, short) {
    var c = [];
    for (var y = 7; y <= 25; y++) {
      for (var x = 5; x <= 26; x++) rc(c, x, y, 1, 1, (x + y) % 5 === 0 ? d.light : d.base, 1);
    }
    var rnd = seeded(short || "foam");
    for (var i = 0; i < 16; i++) {
      var px = 6 + Math.floor(rnd() * 19), py = 8 + Math.floor(rnd() * 16);
      var sz = rnd() < 0.5 ? 2 : 3;
      for (var yy = py; yy < py + sz; yy++) {
        for (var xx = px; xx < px + sz; xx++) {
          var rim = (xx === px || xx === px + sz - 1 || yy === py || yy === py + sz - 1);
          rc(c, xx, yy, 1, 1, rim ? d.dark : "#dfe4ea", 1);
        }
      }
    }
    return c;
  }

  function mark(kind, size, c) {
    if (size < 64) return;
    rc(c, 23, 23, 7, 7, "#ffffff", 1);
    for (var i = 0; i < 7; i++) {
      rc(c, 23 + i, 23, 1, 1, BD, 1);
      rc(c, 23 + i, 29, 1, 1, BD, 1);
      rc(c, 23, 23 + i, 1, 1, BD, 1);
      rc(c, 29, 23 + i, 1, 1, BD, 1);
    }
    if (kind === "piezo") glyph(c, 25, 24, ["010", "110", "011", "010"], "#8a5a12");
    if (kind === "semi") glyph(c, 25, 25, ["100", "110", "111"], "#1F3864");
    if (kind === "magnet") glyph(c, 25, 24, ["101", "101", "101", "111"], "#8a2a22");
  }

  function draw(short, size) {
    var d = DATA[short];
    if (!d) return [];
    size = size || 44;
    var c = [];
    rc(c, 0, 0, 32, 32, BG, 1);
    rc(c, 0, 0, 32, 1, BD, 1);
    rc(c, 0, 31, 32, 1, BD, 1);
    rc(c, 0, 0, 1, 32, BD, 1);
    rc(c, 31, 0, 1, 32, BD, 1);
    var body;
    if (d.form === "tile") body = tileCmds(d, size, short);
    else if (d.form === "weave") body = weaveCmds(d, size, short);
    else if (d.form === "sheet") body = sheetCmds(d, size, short);
    else if (d.form === "wafer") body = waferCmds(d, size, short);
    else if (d.form === "magnet") body = magnetCmds(d, size, short);
    else if (d.form === "honeycomb") body = honeycombCmds(d, size, short);
    else if (d.form === "foam") body = foamCmds(d, size, short);
    else body = plateCmds(d, size, short);
    c = c.concat(body);
    for (var m = 0; m < d.marks.length; m++) mark(d.marks[m], size, c);
    return c;
  }

  function rectXML(r) {
    return '<rect x="' + r[0] + '" y="' + r[1] + '" width="' + r[2] + '" height="' + r[3] +
      '" fill="' + r[4] + '"' + (r[5] < 1 ? ' opacity="' + r[5] + '"' : '') + '/>';
  }

  function svg(short, size) {
    if (!DATA[short]) return "";
    size = size || 44;
    var c = draw(short, size);
    var h = '<svg xmlns="http://www.w3.org/2000/svg" width="' + size + '" height="' + size +
      '" viewBox="0 0 32 32" shape-rendering="crispEdges" style="image-rendering:pixelated" role="img" aria-label="' + esc(short) + '">';
    for (var i = 0; i < c.length; i++) h += rectXML(c[i]);
    h += "</svg>";
    return h;
  }

  return { svg: svg, draw: draw, list: list, spec: spec, data: DATA };
});