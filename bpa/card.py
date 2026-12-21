"""The link preview card (og:image): the latest year's revenue by source, drawn from the page's own data.

Uses the font that ships inside Pillow, so the card looks the same on every machine.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = (1200, 630)  # the size link previews expect; site/index.html states it too
SCALE = 2           # drawn larger, then reduced, for smooth edges
INK, MUTED, BG, BAR = "#191919", "#666666", "#ffffff", "#257de0"  # the page's light colors
MARGIN = 64
REST = "All other revenue"  # always last, as on the page


class CardError(RuntimeError):
    pass


def sources(rows: list[dict]) -> tuple[int, float, list[tuple[str, float]]]:
    """Latest year, its total revenue, and each source, largest first."""
    rev = [r for r in rows if r["section"] == "Operating" and r["item"] == "Revenues"]
    year = max(r["year"] for r in rev)
    rev = [r for r in rev if r["year"] == year]
    total = next(r["nominal"] for r in rev if r["level"] == "item")
    parts = [(r["label"], r["nominal"]) for r in rev if r["level"] == "group" and r["nominal"]]
    if abs(sum(v for _, v in parts) - total) > len(parts):  # each is rounded to the dollar
        raise CardError(f"card: {year} revenue sources don't add up to the Revenues line.")
    return year, total, sorted(parts, key=lambda p: (p[0] == REST, -p[1]))


def draw(statement: Path, dest: Path) -> None:
    year, total, parts = sources(json.loads(statement.read_text(encoding="utf-8"))["rows"])
    img = Image.new("RGB", (SIZE[0] * SCALE, SIZE[1] * SCALE), BG)
    d = ImageDraw.Draw(img)

    def font(size):
        return ImageFont.load_default(size * SCALE)

    def text(x, y, s, size, fill, anchor="ls"):
        d.text((x * SCALE, y * SCALE), s, font=font(size), fill=fill, anchor=anchor)

    def width(s, size):
        return d.textlength(s, font=font(size)) / SCALE

    text(MARGIN, 104, f"Where Toronto's ${total / 1e9:.1f}B comes from", 60, INK)
    text(MARGIN, 154, f"Operating budget revenue by source, {year}", 30, MUTED)

    top, bottom = 184, 546
    step = (bottom - top) / len(parts)
    label = min(30, step * 0.62)
    bar_h = min(30, step * 0.6)
    x0 = MARGIN + max(width(n, label) for n, _ in parts) + 28
    room = SIZE[0] - MARGIN - x0 - width("100%", label) - 14
    biggest = max(v for _, v in parts)
    for i, (name, v) in enumerate(parts):
        mid = top + step * (i + 0.5)
        w = max(v, 0) / biggest * room
        text(MARGIN, mid, name, label, INK, "lm")
        if w >= 1:
            d.rounded_rectangle([x0 * SCALE, (mid - bar_h / 2) * SCALE, (x0 + w) * SCALE, (mid + bar_h / 2) * SCALE],
                                radius=4 * SCALE, fill=BAR, corners=(False, True, True, False))
        text(x0 + w + 14, mid, f"{v / total:.0%}", label, INK, "lm")

    text(MARGIN, 594, "Independent analysis built on Budgetpedia Toronto. Approved budgets, not actual spending.", 24, MUTED)
    img.resize(SIZE, Image.LANCZOS).save(dest, optimize=True)
