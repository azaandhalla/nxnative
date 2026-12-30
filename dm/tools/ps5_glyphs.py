#!/usr/bin/env python3
"""Original PlayStation 5 button glyphs drawn in Fire Emblem Engage's prompt style (Pillow only).

Engage's prompts (Button_Filled and Button atlases, TMP `System` icons) are drawn here from
geometry, not from any artwork: plate shapes, stroke weights and the dark fill and halo come from
the measurements in the game note (STYLE below is that data). Nothing from the game is read.

    render_glyph(name, style, size=48, box=None) -> RGBA image

`name` is the Engage sprite name of the Switch button (A B X Y L R ZL ZR Plus Minus StickL StickR
StickLPush StickRPush); the glyph is its PS5 equivalent (GLYPH_LABELS). `style` is 'outline' (pure
white ink, transparent inside: atlas `Button` and TMP `System`, tinted by the game) or 'filled'
(white ink on a translucent black plate with a soft black halo: atlas `Button_Filled`). `size` is
the square cell edge in pixels (the game's sprites are 48x48 cells; the design scales with it);
`box=(x, y, w, h)` crops the cell (top-left origin) for sprites the atlas stores trimmed.

    ps5_glyphs.py contact-sheet <ps5_glyphs work folder>

writes contact_sheet.png there: each glyph beside Engage's crop of the same sprite.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

# Everything below is in units of a 48-pixel cell (measured on Engage's sprites, see
# games/0100A6301214E000 note): white 2 px stroke, plate 7..41, black fill alpha ~126, halo ~6 px.
STYLE = {
    'stroke': 2.0,         # plate outline and symbol stroke
    'fill_alpha': 126,     # translucent black inside the plate (filled style)
    'halo_alpha': 156,     # peak of the soft black halo (reaches ~145 at the stroke's edge)
    'halo_sigma': 2.0,     # blur of the halo
    'halo_grow': 3.0,      # halo silhouette is grown by this before blurring (fades out ~6 px away)
    'circle_r': 17.0,      # outer radius of round plates
    'plate_lo': 7.0,       # shoulder plates span x 7..42 (measured on Engage's crops)
    'plate_hi': 42.0,
    'corner_small': 11.0,   # rounded outer corner of L/R plates
    'corner_large': 18.0,  # rounded outer corner of ZL/ZR plates
}

# Switch sprite name -> label of the PS5 button it now shows
GLYPH_LABELS = {
    'A': 'Cross', 'B': 'Circle', 'X': 'Square', 'Y': 'Triangle',
    'L': 'L1', 'R': 'R1', 'ZL': 'L2', 'ZR': 'R2',
    'Plus': 'Options', 'Minus': 'Create',
    'StickL': 'StickL', 'StickR': 'StickR', 'StickLPush': 'L3', 'StickRPush': 'R3',
}
STYLES = ('outline', 'filled')

# Stroke font for the labels: polylines in a box of width W x height 1 (y down).
_FONT = {
    'L': (0.6, [[(0, 0), (0, 1), (0.6, 1)]]),
    'R': (0.62, [[(0, 1), (0, 0), (0.42, 0), (0.58, 0.1), (0.62, 0.25), (0.58, 0.4), (0.42, 0.5), (0, 0.5)],
                 [(0.36, 0.5), (0.62, 1)]]),
    '1': (0.4, [[(0, 0.22), (0.3, 0), (0.3, 1)]]),
    '2': (0.6, [[(0, 0.2), (0.1, 0.06), (0.3, 0), (0.5, 0.06), (0.6, 0.22), (0.55, 0.4), (0, 1), (0.6, 1)]]),
    '3': (0.6, [[(0, 0.12), (0.15, 0.03), (0.3, 0), (0.5, 0.05), (0.6, 0.22), (0.52, 0.4), (0.28, 0.48),
                 (0.52, 0.58), (0.6, 0.78), (0.5, 0.95), (0.3, 1), (0.1, 0.97), (0, 0.88)]]),
}


class _Canvas:
    """Supersampled masks for one glyph: `ink` (white strokes) and `plate` (outer silhouette)."""

    def __init__(self, size: int, ss: int):
        self.k = size * ss / 48.0
        self.n = size * ss
        self.ink = Image.new('L', (self.n, self.n), 0)
        self.plate = Image.new('L', (self.n, self.n), 0)
        self.di = ImageDraw.Draw(self.ink)
        self.dp = ImageDraw.Draw(self.plate)

    def _box(self, cx, cy, r):
        k = self.k
        return [(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k]

    def disc(self, cx, cy, r, ink=True, plate=False, value=255):
        if ink:
            self.di.ellipse(self._box(cx, cy, r), fill=value)
        if plate:
            self.dp.ellipse(self._box(cx, cy, r), fill=255)

    def ring(self, cx, cy, r_outer, width):
        self.disc(cx, cy, r_outer)
        self.disc(cx, cy, r_outer - width, value=0)

    def line(self, pts, width=None):
        w = (STYLE['stroke'] if width is None else width) * self.k
        p = [(x * self.k, y * self.k) for x, y in pts]
        self.di.line(p, fill=255, width=max(1, round(w)), joint='curve')
        for x, y in (p[0], p[-1]):   # round caps
            r = w / 2
            self.di.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def rrect(self, x0, y0, x1, y1, radius, corners, width=None):
        """Plate outline: rounded rectangle (rounding only on `corners`), also the plate silhouette."""
        k, w = self.k, (STYLE['stroke'] if width is None else width)
        box = [x0 * k, y0 * k, x1 * k, y1 * k]
        self.di.rounded_rectangle(box, radius * k, fill=255, corners=corners)
        inner = [(x0 + w) * k, (y0 + w) * k, (x1 - w) * k, (y1 - w) * k]
        self.di.rounded_rectangle(inner, max(0.0, radius - w) * k, fill=0, corners=corners)
        self.dp.rounded_rectangle(box, radius * k, fill=255, corners=corners)

    def text(self, label, cx, cy, height, width=None):
        for pts, w in _text_lines(label, cx, cy, height, width):
            self.line(pts, w)

    def run(self, ops):
        for op in ops:
            if op[0] == 'line':
                self.line(op[1], op[2])
            else:
                self.ring(*op[1:])



# ---- geometry layer: the symbols as primitives (design units of the 48-pixel cell) and as closed paths

FILL_RULE = 'nonzero'   # fill rule of symbol_paths(): a point is inside when its winding number is not 0
SYMBOL_LABELS = ('Cross', 'Circle', 'Square', 'Triangle', 'L1', 'R1', 'L2', 'R2', 'L3', 'R3', 'Options', 'Create')
_ARC_STEPS = 32


def _text_lines(label, cx, cy, height, width=None):
    """Stroke-font text as [(polyline, stroke width or None)] centred on (cx, cy)."""
    glyphs = [_FONT[c] for c in label]
    gap = 0.28 * height
    total = sum(g[0] * height for g in glyphs) + gap * (len(glyphs) - 1)
    x = cx - total / 2
    out = []
    for adv, strokes in glyphs:
        for s in strokes:
            out.append(([(x + px * height, cy - height / 2 + py * height) for px, py in s], width))
        x += adv * height + gap
    return out


def _text_ops(label, cx, cy, height, width=None):
    return [('line', pts, w) for pts, w in _text_lines(label, cx, cy, height, width)]


def _symbol_ops(label: str, stroke: float | None = None):
    """The symbol of a PS5 button (without its plate) as drawing ops in 48-cell units:
    ('line', polyline, stroke width or None for the default) and ('ring', cx, cy, r_outer, width).
    `stroke` (cell units) replaces the default stroke width everywhere; None keeps the style's."""
    s = STYLE['stroke'] if stroke is None else stroke
    d_ = None if stroke is None else stroke       # the width of "default" lines
    if label == 'Cross':
        d = 6.2
        return [('line', [(24 - d, 24 - d), (24 + d, 24 + d)], s * 1.2),
                ('line', [(24 - d, 24 + d), (24 + d, 24 - d)], s * 1.2)]
    if label == 'Circle':
        return [('ring', 24, 24, 7.6, s)]
    if label == 'Square':
        h = 6.8
        return [('line', [(24 - h, 24 - h), (24 + h, 24 - h), (24 + h, 24 + h), (24 - h, 24 + h), (24 - h, 24 - h)], d_)]
    if label == 'Triangle':
        w, top, bot = 8.2, 24 - 8.0, 24 + 6.0
        return [('line', [(24, top), (24 + w, bot), (24 - w, bot), (24, top)], d_)]
    if label == 'Options':
        return [('line', [(17, 24 + dy), (31, 24 + dy)], d_) for dy in (-5.0, 0.0, 5.0)]
    if label == 'Create':
        return [('line', [(18.5, 23), (24, 17.5), (29.5, 23)], d_),
                ('line', [(24, 17.5), (24, 28.5)], d_),
                ('line', [(17.5, 29.5), (17.5, 32), (30.5, 32), (30.5, 29.5)], d_)]
    if label in ('L3', 'R3'):
        return _text_ops(label, 24, 24, 11.5, d_)
    if label in ('L1', 'R1', 'L2', 'R2'):
        y0, y1 = _shoulder_span(label)[:2]
        return _text_ops(label, 24, (y0 + y1) / 2 + (1.5 if label.endswith('2') else 0.5), 12, d_)
    raise KeyError(f'no PS5 symbol {label!r}; known: {SYMBOL_LABELS}')


def symbol_ops(label: str, stroke: float | None = None) -> list[tuple]:
    """The symbol of `label` as strokes in 48-cell units (y down): ('line', [(x, y), ...], width) with
    round caps and joins, and ('ring', cx, cy, r_outer, width). The same ops the renderer draws and
    symbol_paths turns into contours, with every width spelled out; for a host that builds its own outline."""
    s = STYLE['stroke'] if stroke is None else stroke
    return [(op[0], op[1], s if op[2] is None else op[2]) if op[0] == 'line' else op
            for op in _symbol_ops(label, stroke)]


def _circle(cx, cy, r):
    return [(cx + r * math.cos(2 * math.pi * i / _ARC_STEPS), cy + r * math.sin(2 * math.pi * i / _ARC_STEPS))
            for i in range(_ARC_STEPS)]


def _area(poly):
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1])) / 2


def _stroke_contours(pts, width):
    """A round-capped, round-joined stroke as overlapping closed contours of one winding."""
    out, r = [], width / 2
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        n = math.hypot(dx, dy)
        if n == 0:
            continue
        nx, ny = -dy / n * r, dx / n * r
        out.append([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])
    out.extend(_circle(x, y, r) for x, y in pts)
    return [c if _area(c) > 0 else c[::-1] for c in out]


def symbol_paths(label: str, stroke: float | None = None) -> list[list[tuple[float, float]]]:
    """The symbol of `label` (one of SYMBOL_LABELS) as closed contours in unit coordinates: x and y
    run 0..1 across the 48-pixel cell, y down. FILL_RULE is 'nonzero': strokes are overlapping
    contours of one winding, and the hole of the Circle ring is a contour of the opposite winding.
    `stroke` is the stroke width in 48-cell units (default: the style's), for a host that needs
    heavier or lighter symbols. Independent of Pillow; pure data, so each call returns fresh lists."""
    contours = []
    for op in _symbol_ops(label, stroke):
        if op[0] == 'line':
            contours.extend(_stroke_contours(op[1], STYLE['stroke'] if op[2] is None else op[2]))
        else:
            _, cx, cy, r, w = op
            contours.append(_circle(cx, cy, r))
            contours.append(_circle(cx, cy, r - w)[::-1])
    return [[(x / 48.0, y / 48.0) for x, y in c] for c in contours]


def _round_plate(c: _Canvas, cx=24.0, cy=24.0, r=None):
    r = STYLE['circle_r'] if r is None else r
    c.ring(cx, cy, r, STYLE['stroke'])
    c.disc(cx, cy, r, ink=False, plate=True)


def _face(c: _Canvas, label: str):
    _round_plate(c)
    c.run(_symbol_ops(label))


def _shoulder_span(label: str):
    if label.endswith('1'):
        return 8.0, 39.0, STYLE['corner_small']
    return 6.0, 41.0, STYLE['corner_large']


def _shoulder(c: _Canvas, label: str):
    lo, hi = STYLE['plate_lo'], STYLE['plate_hi']
    left = label[0] == 'L'
    y0, y1, rad = _shoulder_span(label)
    c.rrect(lo, y0, hi, y1, rad, (left, not left, False, False))
    c.run(_symbol_ops(label))


def _stick(c: _Canvas, letter: str):
    s = STYLE['stroke']
    # Engage's stick cap: outer extent x 8..40, y 7..40; a lower disc of the same radius shows as a crescent
    c.disc(24, 24.5, 15.5, plate=True)
    c.disc(24, 22.5, 15.5, plate=True)
    c.disc(24, 24.5, 15.5)
    c.disc(24, 22.5, 13.5, value=0)          # cap interior is clear, so only the crescent shows below it
    c.ring(24, 22.5, 15.5, s)
    c.ring(24, 22.5, 12.0, 1.6)
    c.text(letter, 24, 22.5, 9.5, 1.6)


def _draw(name: str, ss: int, size: int) -> _Canvas:
    label = GLYPH_LABELS[name]
    c = _Canvas(size, ss)
    if label in ('L1', 'R1', 'L2', 'R2'):
        _shoulder(c, label)
    elif label in ('StickL', 'StickR'):
        _stick(c, label[-1])
    else:
        _face(c, label)
    return c


def _halo_lut():
    """Blurred-silhouette value (a straight edge: 1 - Phi(d/sigma)) -> halo alpha, with the
    silhouette grown by STYLE['halo_grow'], so the halo fades 145 -> 107 -> 48 -> 0 over ~6 px."""
    sig, grow = STYLE['halo_sigma'], STYLE['halo_grow']

    def phi(x):
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))

    def inv(p):   # inverse normal CDF by bisection
        lo, hi = -8.0, 8.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if phi(mid) < p else (lo, mid)
        return (lo + hi) / 2

    lut = []
    for v in range(256):
        p = min(max(v / 255.0, 1e-6), 1 - 1e-6)
        d = -sig * inv(p)   # signed distance from the edge, positive outside
        lut.append(round(STYLE['halo_alpha'] * phi((grow - d) / sig)) if v else 0)
    return lut


def render_glyph(name: str, style: str, size: int = 48, box: tuple[int, int, int, int] | None = None) -> Image.Image:
    if name not in GLYPH_LABELS:
        raise KeyError(f'no PS5 glyph for sprite {name!r}; known: {sorted(GLYPH_LABELS)}')
    if style not in STYLES:
        raise ValueError(f'style must be one of {STYLES}, not {style!r}')
    ss = 8 if size < 96 else 4
    c = _draw(name, ss, size)
    ink = c.ink.reduce(ss)
    out = Image.new('RGBA', ink.size, (255, 255, 255, 0))
    if style == 'filled':
        plate = c.plate.reduce(ss)
        scale = size / 48.0
        blur = plate.filter(ImageFilter.GaussianBlur(STYLE['halo_sigma'] * scale))
        halo = ImageChops.multiply(blur.point(_halo_lut()), ImageChops.invert(plate))   # outside the plate only
        black = Image.new('RGBA', ink.size, (0, 0, 0, 0))
        black.putalpha(halo)
        out = Image.alpha_composite(out, black)
        fill = Image.new('RGBA', ink.size, (0, 0, 0, 0))
        fill.putalpha(plate.point(lambda v: v * STYLE['fill_alpha'] // 255))
        out = Image.alpha_composite(out, fill)
    white = Image.new('RGBA', ink.size, (255, 255, 255, 0))
    white.putalpha(ink)
    out = Image.alpha_composite(out, white)
    if box is not None:
        x, y, w, h = box
        out = out.crop((x, y, x + w, y + h))
    return out


# ---- contact sheet (review aid; reads Engage's crops from the work folder, never stored in the repo)

def _trim_box(row: list[str]) -> tuple[int, int, int, int]:
    """Cell box of a sprites.tsv row (columns: ... w h offx offy ... sprite_w sprite_h): offsets
    are bottom-left, the box is top-left."""
    w, h, ox, oy = float(row[5]), float(row[6]), float(row[7]), float(row[8])
    cell = float(row[11])
    return round(ox), round(cell - oy - h), round(w), round(h)


def contact_sheet(work: Path) -> Path:
    crops = work / 'crops'
    rows = [r.split('\t') for r in (work / 'sprites.tsv').read_text().splitlines()[1:]]
    boxes = {(r[0], r[1]): _trim_box(r) for r in rows}
    cells = []   # (title, original crop path, glyph)
    for name in GLYPH_LABELS:
        for bundle, prefix, style in (('button_filled', 'filled', 'filled'), ('button', 'button', 'outline')):
            box = boxes.get((bundle, name))
            if box is None:
                continue
            cells.append((f'{prefix}_{name}', crops / f'{prefix}_{name}.png', render_glyph(name, style, box=box)))
        cells.append((f'tmp_{name}', crops / f'tmp_{name}.png', render_glyph(name, 'outline')))
    scale, pad = 4, 8
    cw = 48 * scale + pad
    cols = 3
    per_row = 2 * cols   # (original, ours) pairs
    nrows = -(-len(cells) // cols)
    sheet = Image.new('RGBA', (per_row * cw + pad, nrows * cw + pad), (38, 66, 112, 255))
    for i, (title, orig, ours) in enumerate(cells):
        gx, gy = i % cols, i // cols
        for j, im in enumerate((Image.open(orig).convert('RGBA') if orig.exists() else None, ours)):
            if im is None:
                continue
            big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            tile = Image.new('RGBA', sheet.size, (0, 0, 0, 0))
            tile.paste(big, (pad + (gx * 2 + j) * cw, pad + gy * cw))
            sheet = Image.alpha_composite(sheet, tile)
        ImageDraw.Draw(sheet).text((pad + gx * 2 * cw + 2, pad + gy * cw + 2), title, fill=(255, 220, 120, 255))
    out = work / 'contact_sheet.png'
    sheet.convert('RGB').save(out)
    return out


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == 'contact-sheet':
        print(contact_sheet(Path(argv[2])))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
