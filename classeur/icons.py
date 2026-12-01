from __future__ import annotations

import io
import math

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
