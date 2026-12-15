from __future__ import annotations

import io
import math
import random

from PIL import Image, ImageDraw

PALETTE = {
    "Bleu": "#3b82f6",
    "Vert": "#22c55e",
    "Orange": "#f97316",
    "Rouge": "#ef4444",
    "Violet": "#8b5cf6",
    "Rose": "#ec4899",
    "Jaune": "#eab308",
    "Turquoise": "#14b8a6",
    "Gris": "#9ca3af",
}

SHAPES = ["Classique", "Rond", "Hexagone", "Losange", "Arrondi"]

DEFAULT_COLOR = "#3b82f6"
DEFAULT_SHAPE = "Classique"


def normalize_color(color) -> str:
    if isinstance(color, str) and color.startswith("#") and len(color) == 7:
        return color.lower()
    for hexv in PALETTE.values():
        if isinstance(color, str) and color.lower() == hexv:
            return hexv
    return DEFAULT_COLOR


def normalize_shape(shape) -> str:
    if shape in SHAPES:
        return shape
    return DEFAULT_SHAPE


def _hex_to_rgb(value: str):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def _darken(value: str, factor: float = 0.7):
    r, g, b = _hex_to_rgb(value)
    return "#%02x%02x%02x" % (int(r * factor), int(g * factor), int(b * factor))


def _hexagon(cx, cy, r):
    pts = []
    for k in range(6):
        angle = math.pi / 6 + k * math.pi / 3
        pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return pts


def folder_png_bytes(color, shape, size: int = 32) -> bytes:
    color = normalize_color(color)
    shape = normalize_shape(shape)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    outline = _darken(color)
    width = max(1, size // 14)
    m = size * 0.10
    if shape == "Classique":
        tab_h = size * 0.22
        d.rounded_rectangle(
            [m, m + tab_h * 0.6, size * 0.45, m + tab_h + size * 0.06],
            radius=size * 0.05,
            fill=color,
            outline=outline,
            width=width,
        )
        d.rounded_rectangle(
            [m, m + tab_h, size - m, size - m],
            radius=size * 0.08,
            fill=color,
            outline=outline,
            width=width,
        )
    elif shape == "Rond":
        d.ellipse([m, m, size - m, size - m], fill=color, outline=outline, width=width)
    elif shape == "Hexagone":
        r = (size / 2) - m
        d.polygon(_hexagon(size / 2, size / 2, r), fill=color, outline=outline)
        d.line(_hexagon(size / 2, size / 2, r) + [_hexagon(size / 2, size / 2, r)[0]], fill=outline, width=width)
    elif shape == "Losange":
        cx = cy = size / 2
        r = (size / 2) - m
        d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=color, outline=outline)
        d.line([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy), (cx, cy - r)], fill=outline, width=width)
    else:
        d.rounded_rectangle(
            [m, m, size - m, size - m],
            radius=size * 0.28,
            fill=color,
            outline=outline,
            width=width,
        )
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _wobble_line(d, p1, p2, fill, width, wobble=0.0, rng=None):
    if wobble and rng is not None and p1 != p2:
        x1, y1 = p1
        x2, y2 = p2
        n = max(2, int(math.hypot(x2 - x1, y2 - y1) / max(1.0, width * 2)))
        pts = []
        for i in range(n + 1):
            t = i / n
            x = x1 + (x2 - x1) * t + rng.uniform(-wobble, wobble)
            y = y1 + (y2 - y1) * t + rng.uniform(-wobble, wobble)
            pts.append((x, y))
        d.line(pts, fill=fill, width=width, joint="curve")
    else:
        d.line([p1, p2], fill=fill, width=width)


def mascot_png_bytes(size: int = 256) -> bytes:
    rng = random.Random(42)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256.0
    ink = (30, 41, 59, 255)
    accent = (59, 130, 246, 255)
    paper = (255, 255, 255, 255)
    skin = (255, 224, 178, 255)
    w = lambda v: max(2, int(round(v * s)))

    d.rounded_rectangle([128 * s, 24 * s, 232 * s, 150 * s], radius=10 * s, fill=paper, outline=ink, width=w(5))
    pts = []
    for i in range(46):
        t = i / 45.0
        x = (140 + t * 80) * s
        y = (44 + 14 * math.sin(t * 9.0) + 6 * math.sin(t * 23.0)) * s
        pts.append((x, y))
    d.line(pts, fill=accent, width=w(4), joint="curve")
    for yy in (86 * s, 104 * s, 122 * s):
        _wobble_line(d, (140 * s, yy), (216 * s, yy + rng.uniform(-3, 3) * s), (148, 163, 184, 255), w(3), wobble=2 * s, rng=rng)

    cx, cy = 76 * s, 96 * s
    r = 34 * s
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=skin, outline=ink, width=w(5))
    d.ellipse([cx - 12 * s, cy - 8 * s, cx - 4 * s, cy], fill=ink)
    d.ellipse([cx + 4 * s, cy - 8 * s, cx + 12 * s, cy], fill=ink)
    d.arc([cx - 12 * s, cy + 2 * s, cx + 12 * s, cy + 16 * s], start=20, end=160, fill=ink, width=w(4))
    _wobble_line(d, (cx - 6 * s, cy - 24 * s), (cx + 10 * s, cy - 30 * s), ink, w(4), wobble=1.5 * s, rng=rng)

    _wobble_line(d, (cx, cy + r), (cx - 4 * s, cy + 92 * s), ink, w(5), wobble=2 * s, rng=rng)
    _wobble_line(d, (cx - 4 * s, cy + 92 * s), (cx - 22 * s, cy + 128 * s), ink, w(5), wobble=2 * s, rng=rng)
    _wobble_line(d, (cx - 4 * s, cy + 92 * s), (cx + 14 * s, cy + 128 * s), ink, w(5), wobble=2 * s, rng=rng)
    _wobble_line(d, (cx, cy + r + 18 * s), (cx - 30 * s, cy + r + 44 * s), ink, w(5), wobble=2 * s, rng=rng)
    _wobble_line(d, (cx, cy + r + 18 * s), (cx + 44 * s, cy + r + 2 * s), ink, w(5), wobble=2 * s, rng=rng)
    px, py = cx + 44 * s, cy + r + 2 * s
    d.line([(px, py), (px + 16 * s, py - 10 * s)], fill=(245, 158, 11, 255), width=w(7))
    d.line([(px + 16 * s, py - 10 * s), (px + 20 * s, py - 13 * s)], fill=ink, width=w(4))
    squig = []
    for i in range(24):
        t = i / 23.0
        squig.append(((px + 20 * s + t * 34 * s), (py - 13 * s + 4 * s * math.sin(t * 12))))
    d.line(squig, fill=accent, width=w(3), joint="curve")

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
