# -*- coding: utf-8 -*-
"""用 Pillow 画九维雷达图（不依赖 matplotlib）。

对外：render_all(outdir) -> 与 MATERIALS 同序的 PNG 路径列表。
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

SS = 2                 # 超采样倍数
SIZE = 600             # 最终边长（px），5.08cm @ 300dpi
CANVAS = SIZE * SS
CENTER = CANVAS // 2
RADIUS = 340           # 数据多边形半径（超采样像素），留出 9 轴标签的位置

AXES = ["密度", "高温", "比强度", "尺寸", "导热", "韧性", "疲劳", "成本", "硬度"]
STEPS = len(AXES)
SCORE = {"很高": 5, "高": 4, "中": 3, "低": 2, "很低": 1}

CAT_COLORS = [
    (0x1F, 0x38, 0x64),   # 金属
    (0x2E, 0x6B, 0x4F),   # 无机
    (0xA4, 0x5A, 0x1E),   # 有机
    (0x5B, 0x4B, 0x8A),   # 复合
    (0x8C, 0x2F, 0x39),   # 功能
]

RING = (0xC9, 0xCE, 0xD6)
SPOKE = (0xDC, 0xE0, 0xE6)
OUTER = (0x7F, 0x87, 0x94)
TEXT = (0x33, 0x33, 0x33)

FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\msyh.ttc", 0),
    (r"C:\Windows\Fonts\simhei.ttf", 0),
]


def load_font(px):
    for path, index in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, px, index=index)
            except OSError:
                continue
    raise RuntimeError("no CJK font found")


def axis_point(i, radius):
    """i 从正上方起顺时针，9 轴均分 360°。"""
    angle = math.radians(-90 + i * (360.0 / STEPS))
    return (CENTER + radius * math.cos(angle), CENTER + radius * math.sin(angle))


def ring_points(radius, n=STEPS):
    return [axis_point(i, radius) for i in range(n)]


def draw_radar(values, color, path):
    img = Image.new("RGB", (CANVAS, CANVAS), "white")
    draw = ImageDraw.Draw(img)
    lw = max(1, SS)

    for k in range(1, 6):
        r = RADIUS * k / 5
        pts = ring_points(r)
        draw.polygon(pts, outline=RING, width=lw)
    for i in range(STEPS):
        draw.line([(CENTER, CENTER), axis_point(i, RADIUS)], fill=SPOKE, width=lw)
    draw.polygon(ring_points(RADIUS), outline=OUTER, width=max(2, SS))

    pts = []
    for i, v in enumerate(values):
        r = RADIUS * v / 5
        pts.append(axis_point(i, r))

    overlay = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.polygon(pts, fill=color + (58,))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)
    draw.line(pts + [pts[0]], fill=color, width=4 * SS // 2, joint="curve")
    for x, y in pts:
        rad = 4 * SS
        draw.ellipse([x - rad, y - rad, x + rad, y + rad], fill="white", outline=color, width=lw)

    font = load_font(24 * SS)
    label_r = RADIUS + 30 * SS
    for i, label in enumerate(AXES):
        x, y = axis_point(i, label_r)
        draw.text((x, y), label, font=font, fill=TEXT, anchor="mm")

    img = img.resize((SIZE, SIZE), Image.LANCZOS)
    img.save(path, "PNG")
    return path


def safe_name(name):
    for ch in '\\/:*?"<>|':
        name = name.replace(ch, "-")
    return name.replace(" ", "")


def render_all(materials, short_names, outdir, hardness):
    os.makedirs(outdir, exist_ok=True)
    paths = []
    keys = ["密度优势", "高温性能", "比强度/比刚度", "尺寸稳定性",
            "导热", "韧性", "疲劳寿命", "成本与可制造"]
    for i, mat in enumerate(materials, start=1):
        values = [SCORE[mat["dims"][dim]] for dim in keys]
        values.append(hardness[short_names[i - 1]])
        path = os.path.join(outdir, f"{i:02d}_{safe_name(short_names[i - 1])}.png")
        paths.append(draw_radar(values, CAT_COLORS[mat["cat"]], path))
    keep = {os.path.basename(p) for p in paths}
    for name in os.listdir(outdir):
        if name.lower().endswith(".png") and name not in keep:
            os.remove(os.path.join(outdir, name))
    return paths


if __name__ == "__main__":
    from build_attrs import MATERIALS, SHORT_NAMES
    from materials_extra import HARD

    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "radar")
    for p in render_all(MATERIALS, SHORT_NAMES, out, HARD):
        print(p)
