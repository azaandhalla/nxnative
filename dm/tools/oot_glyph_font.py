"""The button glyphs of Ocarina of Time's External font, redrawn as PS5 symbols.

    new_otf, replaced = replace_glyphs(otf)       # otf: the unwrapped OTF bytes (oot_formats.bfotf_unwrap)
    sheet = preview_sheet(otf, new_otf, [cp for cp, _ in replaced])   # PIL image: original over new

The game draws a button prompt as one private-use glyph: a solid plate (disc, or a shoulder / trigger
shape) with the Switch letter knocked out. For each glyph of GLYPH_LABELS this keeps the plate contour
and its advance width, measures the original letter's weight and position from the outline, and cuts
the PS5 symbol (ps5_glyphs.symbol_paths, the geometry Engage's mod shares) out of the plate at that
weight. Everything else in the font, and every advance width, is unchanged. A glyph the font lacks, or
whose outline is not the expected shape, is left alone and left out of the returned list.

How the symbol is made to look native (all measured from the glyph, nothing per build):
  * weight: 2 x ink area / perimeter of the original letter contours, clamped to a sane share of the
    plate (a plus or minus is heavier than a letter, so Options and Create stay lighter: three bars need
    gaps);
  * size: face and Options / Create discs scale Engage's cell (plate radius = 17 cells) to the plate;
    L1 / R1 / L2 / R2 / L3 / R3 take the cap height of the original letters and sit on the middle of
    their bounding box (the letters are not centred on the slanted plates);
  * the stick glyphs (E056, E057) keep their stick art: only the letter that is cut into the disc
    outline is removed, the notch closed, and L3 / R3 knocked out of the disc below it.

The outlines have one fill rule, non-zero, which CFF uses: the symbol's round-capped strokes are
merged into one outline first (stroke_outline), so that a hole made of overlapping strokes does not
refill where they cross; each outer boundary then gets the winding opposite to the plate's and each
island inside the symbol (the middle of the Circle) the plate's.
Needs fontTools; preview_sheet needs Pillow.
"""
from __future__ import annotations

import io
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ps5_glyphs   # noqa: E402

# code point -> label of the PS5 symbol it shows (ps5_glyphs.SYMBOL_LABELS)
GLYPH_LABELS = {
    0xE040: 'Cross', 0xE041: 'Circle', 0xE042: 'Square', 0xE043: 'Triangle',
    0xE044: 'L1', 0xE045: 'R1', 0xE046: 'L2', 0xE047: 'R2',
    0xE04B: 'Options', 0xE04C: 'Create', 0xE056: 'L3', 0xE057: 'R3',
}
STICKS = (0xE056, 0xE057)
_CELL = 48.0
_FACE_R_CELLS = ps5_glyphs.STYLE['circle_r']      # plate radius of Engage's discs, in cells
_TEXT_CELLS = 12.0                                # cap height of the symbol text, in cells
_WEIGHT_SHARE = {'face': (0.10, 0.19), 'lines': (0.07, 0.115)}   # clamp of the weight, share of the plate radius
_STICK_WEIGHT = 0.17                              # share of the cap height (the original L: 44 of 208, but a '3' clogs at that)
_STICK_CAP = 192.0                                # cap height of L3 / R3: as tall as fits under the notch of the flat disc
_STICK_FLOOR = 46.0                               # gap between the bottom of the disc and the text
_RAY_EPS = 0.1


# ---- the symbol as outlines --------------------------------------------------------------------
# A symbol is round-capped strokes (ps5_glyphs.symbol_ops: polylines with a width, and rings). Their
# union is the distance field "distance to the nearest stroke axis minus half its width", and its
# outline the zero contour of that field (marching squares, linear in the field, so edges are exact to
# a fraction of a unit): no overlapping contours to merge and no slivers where a round cap meets a bar.

_GRID = 1.0            # font units per field cell
_FLATNESS = 0.35       # font units: how far the simplified outline may stray from the contour


def _area(poly):
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1])) / 2


def _seg_dist(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = np.clip(((px - a[0]) * dx + (py - a[1]) * dy) / n, 0, 1) if n else 0
    return np.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def stroke_outline(ops):
    """The union of strokes as closed contours in the units of `ops` (font units): ops are
    ('line', [(x, y), ...], width) and ('ring', cx, cy, r_outer, width). Outer boundaries wind
    counter-clockwise (positive area), holes clockwise. Deterministic."""
    pad = 3 * _GRID
    pts = [p for op in ops for p in (op[1] if op[0] == 'line' else [(op[1] - op[3], op[2] - op[3]), (op[1] + op[3], op[2] + op[3])])]
    wmax = max(op[2] if op[0] == 'line' else op[4] for op in ops) / 2
    x0 = math.floor(min(x for x, _ in pts) - wmax - pad)
    y0 = math.floor(min(y for _, y in pts) - wmax - pad)
    nx = int(math.ceil((max(x for x, _ in pts) + wmax + pad - x0) / _GRID)) + 1
    ny = int(math.ceil((max(y for _, y in pts) + wmax + pad - y0) / _GRID)) + 1
    px, py = np.meshgrid(x0 + np.arange(nx) * _GRID, y0 + np.arange(ny) * _GRID)
    field = np.full(px.shape, 1e9)
    for op in ops:
        if op[0] == 'line':
            line, w = op[1], op[2]
            d = _seg_dist(px, py, line[0], line[0]) if len(line) == 1 else None
            for a, b in zip(line, line[1:]):
                d = _seg_dist(px, py, a, b) if d is None else np.minimum(d, _seg_dist(px, py, a, b))
            field = np.minimum(field, d - w / 2)
        else:
            _, cx, cy, r, w = op
            field = np.minimum(field, np.abs(np.hypot(px - cx, py - cy) - (r - w / 2)) - w / 2)
    return [_dp(c) for c in _marching(field, x0, y0)]


def _marching(field, x0, y0):
    """Closed zero contours of `field` (inside where negative): inside on the left of each contour."""
    inside = field < 0
    c0, c1, c2, c3 = inside[:-1, :-1], inside[:-1, 1:], inside[1:, 1:], inside[1:, :-1]
    mixed = ~((c0 == c1) & (c1 == c2) & (c2 == c3))
    nxt = {}
    for j, i in zip(*np.nonzero(mixed)):
        corners = (inside[j, i], inside[j, i + 1], inside[j + 1, i + 1], inside[j + 1, i])      # counter-clockwise
        edges = (('h', i, j), ('v', i + 1, j), ('h', i, j + 1), ('v', i, j))
        cross = [(edges[m], corners[m]) for m in range(4) if corners[m] != corners[(m + 1) % 4]]
        if len(cross) == 2:
            ex = next(e for e, a in cross if a)
            nxt[ex] = next(e for e, a in cross if not a)
        else:                                          # saddle: join through the middle if it is inside
            centre = field[j:j + 2, i:i + 2].mean() < 0
            for m, (e, a) in enumerate(cross):
                if a:
                    nxt[e] = cross[(m + 1) % 4 if centre else (m - 1) % 4][0]

    def pos(node):
        kind, i, j = node
        if kind == 'h':
            a, b = field[j, i], field[j, i + 1]
            return (x0 + (i + a / (a - b)) * _GRID, y0 + j * _GRID)
        a, b = field[j, i], field[j + 1, i]
        return (x0 + i * _GRID, y0 + (j + a / (a - b)) * _GRID)

    out = []
    for start in sorted(nxt):
        if start not in nxt:
            continue
        ring, cur = [], start
        while cur in nxt:
            ring.append(pos(cur))
            cur = nxt.pop(cur)
        if len(ring) >= 3:
            out.append(ring)
    return out


def _dp(ring, tol=_FLATNESS):
    """Douglas-Peucker on a closed ring."""
    if len(ring) < 8:
        return ring
    far = max(range(len(ring)), key=lambda i: math.hypot(ring[i][0] - ring[0][0], ring[i][1] - ring[0][1]))

    def chain(pts):
        if len(pts) < 3:
            return pts[:-1]
        a, b = pts[0], pts[-1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1e-9
        d = [abs(dx * (a[1] - p[1]) - (a[0] - p[0]) * dy) / n for p in pts[1:-1]]
        m = max(range(len(d)), key=d.__getitem__)
        if d[m] <= tol:
            return pts[:1]
        return chain(pts[:m + 2]) + chain(pts[m + 1:])

    return chain(ring[:far + 1]) + chain(ring[far:] + ring[:1])


# ---- reading a glyph ---------------------------------------------------------------------------

def _split(ops):
    """RecordingPen ops -> list of contours, each a list of (op, args) from moveTo to closePath."""
    out, cur = [], None
    for op, args in ops:
        if op == 'moveTo':
            cur = [(op, args)]
        elif op == 'closePath' or op == 'endPath':
            cur.append((op, args))
            out.append(cur)
            cur = None
        else:
            cur.append((op, args))
    return out


def _flatten(contour, steps=8):
    pts, last = [], None
    for op, args in contour:
        if op == 'moveTo' or op == 'lineTo':
            pts.append(tuple(args[0]))
            last = args[0]
        elif op == 'curveTo':
            p0, (p1, p2, p3) = last, args
            for i in range(1, steps + 1):
                t = i / steps
                u = 1 - t
                pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
            last = p3
    return pts


def _bbox(polys):
    xs = [x for p in polys for x, _ in p]
    ys = [y for p in polys for _, y in p]
    return min(xs), min(ys), max(xs), max(ys)


def _perimeter(poly):
    return sum(math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))


def measure(contours):
    """Measure a button glyph given as ops contours: the plate (largest contour), the letters
    (the other contours) and the letters' stroke weight (2 x ink area / perimeter, in font units).
    Returns (plate_index, plate_bbox, letter_bbox or None, weight or None)."""
    flat = [_flatten(c) for c in contours]
    areas = [_area(p) for p in flat]
    pi = max(range(len(flat)), key=lambda i: abs(areas[i]))
    rest = [i for i in range(len(flat)) if i != pi]
    if not rest:
        return pi, _bbox([flat[pi]]), None, None
    sign = 1 if areas[pi] > 0 else -1
    ink = -sum(sign * areas[i] for i in rest)         # the letters have the plate's opposite winding; counters its own
    per = sum(_perimeter(flat[i]) for i in rest)
    return pi, _bbox([flat[pi]]), _bbox([flat[i] for i in rest]), (2 * ink / per if per and ink > 0 else None)


# ---- placing a symbol --------------------------------------------------------------------------

def _symbol(label, k, stroke_cells, cx_cell, cy_cell, tx, ty, plate_sign):
    """The knock-out contours of `label`: PS5 cell coordinates (cx_cell, cy_cell) land on font (tx, ty),
    k font units per cell, wound against the plate (`plate_sign` is the sign of the plate's area)."""
    def pt(p):
        return (tx + k * (p[0] - cx_cell), ty - k * (p[1] - cy_cell))
    ops = []
    for op in ps5_glyphs.symbol_ops(label, stroke_cells):
        if op[0] == 'line':
            ops.append(('line', [pt(p) for p in op[1]], op[2] * k))
        else:
            _, cx, cy, r, w = op
            c = pt((cx, cy))
            ops.append(('ring', c[0], c[1], r * k, w * k))
    out = []
    for c in stroke_outline(ops):
        # outer boundaries wind positive, islands (the middle of the Circle) negative: knock the first
        # out against the plate and give the islands the plate's winding
        positive = (plate_sign < 0) if _area(c) > 0 else (plate_sign > 0)
        out.append(c if (_area(c) > 0) == positive else c[::-1])
    return out


def _ink_bbox(label, stroke_cells):
    xs, ys = [], []
    for op in ps5_glyphs.symbol_ops(label, stroke_cells):
        if op[0] == 'line':
            h = op[2] / 2
            xs += [x - h for x, _ in op[1]] + [x + h for x, _ in op[1]]
            ys += [y - h for _, y in op[1]] + [y + h for _, y in op[1]]
        else:
            xs += [op[1] - op[3], op[1] + op[3]]
            ys += [op[2] - op[3], op[2] + op[3]]
    return min(xs), min(ys), max(xs), max(ys)


def _poly_ops(poly):
    pts = [(round(x), round(y)) for x, y in poly]
    clean = [p for i, p in enumerate(pts) if p != pts[i - 1]]
    return [('moveTo', (clean[0],))] + [('lineTo', (p,)) for p in clean[1:]] + [('closePath', ())]


def _plan_flat(cp, label, contours, weight_fallback):
    """New ops contours for a glyph that is a plate with its letter knocked out, or None."""
    if len(contours) < 2 and cp not in (0xE04B, 0xE04C):
        return None
    pi, (px0, py0, px1, py1), lbox, weight = measure(contours)
    if lbox is None:
        return None
    plate_sign = 1 if _area(_flatten(contours[pi])) > 0 else -1
    pcx, pcy = (px0 + px1) / 2, (py0 + py1) / 2
    radius = min(px1 - px0, py1 - py0) / 2
    face = label in ('Cross', 'Circle', 'Square', 'Triangle', 'Options', 'Create')
    if face:
        kind = 'lines' if label in ('Options', 'Create') else 'face'
        lo, hi = _WEIGHT_SHARE[kind]
        w = min(max(weight or weight_fallback * radius, lo * radius), hi * radius)
        k = radius / _FACE_R_CELLS
        knock = _symbol(label, k, w / k, 24.0, 24.0, pcx, pcy, plate_sign)
    else:
        lcx, lcy = (lbox[0] + lbox[2]) / 2, (lbox[1] + lbox[3]) / 2
        cap = lbox[3] - lbox[1]
        w = min(max(weight or 0.18 * cap, 0.10 * cap), 0.22 * cap)
        k = (cap - w) / _TEXT_CELLS
        bb = _ink_bbox(label, w / k)
        knock = _symbol(label, k, w / k, (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, lcx, lcy, plate_sign)
    return [contours[pi]] + [_poly_ops(c) for c in knock]


def _plan_stick(label, contours):
    """New ops contours for a stick glyph: the letter cut into the disc outline replaced by the closed
    notch, the letter's counters dropped, and L3 / R3 knocked out of the disc; None if not recognised."""
    best = None
    for ci, c in enumerate(contours):
        ops = [op for op, _ in c]
        lines = [i for i, op in enumerate(ops) if op == 'lineTo']
        curves = [i for i, op in enumerate(ops) if op == 'curveTo']
        if len(lines) >= 5 and len(curves) >= 10:
            area = abs(_area(_flatten(c)))
            if best is None or area > best[0]:
                best = (area, ci, lines)
    if best is None:
        return None
    _, ci, lines = best
    c = contours[ci]
    first, last = lines[0], lines[-1]
    # the notch's right edge ends at the first lineTo, its left edge is the last lineTo
    if not (c[first - 1][0] == 'curveTo' and c[last + 1][0] == 'curveTo' and last - first >= 4):
        return None
    a = c[first][1][0]                                   # right end of the notch cap
    b = c[last - 1][1][-1]                               # left end of the notch cap
    seg_pts = [pt for op, args in c[first + 1:last] for pt in args if op == 'lineTo']
    seg_box = _bbox([[a, b] + seg_pts])
    disc = _flatten(c)
    dbox = _bbox([disc])
    plate_sign = 1 if _area(disc) > 0 else -1
    cx = (a[0] + b[0]) / 2
    ybot = min(a[1], b[1]) - 0.0
    mid = (cx, ybot - 26)                                # lowest point of the closed notch cap
    wa, ha = a[0] - cx, a[1] - mid[1]
    wb, hb = cx - b[0], b[1] - mid[1]
    cap_ops = [('curveTo', ((a[0] - 0.26 * wa, a[1] - 0.63 * ha), (cx + 0.38 * wa, mid[1]), mid)),
               ('curveTo', ((cx - 0.38 * wb, mid[1]), (b[0] + 0.26 * wb, b[1] - 0.63 * hb), b))]
    disc_ops = c[:first + 1] + cap_ops + c[last:]
    keep = []
    for i, other in enumerate(contours):
        if i == ci:
            keep.append(disc_ops)
            continue
        bb = _bbox([_flatten(other)])
        inside = bb[0] >= seg_box[0] - 1 and bb[2] <= seg_box[2] + 1 and bb[1] >= seg_box[1] - 1 and bb[3] <= seg_box[3] + 1
        if not inside:
            keep.append(other)
    cap = _STICK_CAP
    w = _STICK_WEIGHT * cap
    k = (cap - w) / _TEXT_CELLS
    bbox = _ink_bbox(label, w / k)
    ty = dbox[1] + _STICK_FLOOR + cap / 2                # low in the disc, clear of the notch above
    knock = _symbol(label, k, w / k, (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2, cx, ty, plate_sign)
    return keep + [_poly_ops(p) for p in knock]


# ---- the font ----------------------------------------------------------------------------------

def replace_glyphs(otf: bytes, labels: dict[int, str] | None = None) -> tuple[bytes, list[tuple[int, str]]]:
    """Redraw the button glyphs of `labels` (default GLYPH_LABELS) in the unwrapped OTF `otf`.
    Returns (new OTF bytes, [(code point, label)] of the glyphs replaced, in code point order)."""
    from fontTools.pens.recordingPen import RecordingPen
    from fontTools.pens.t2CharStringPen import T2CharStringPen
    from fontTools.ttLib import TTFont
    labels = GLYPH_LABELS if labels is None else labels
    font = TTFont(io.BytesIO(otf), recalcBBoxes=False, recalcTimestamp=False)
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    cff = font['CFF '].cff
    strings = cff.topDictIndex[0].CharStrings
    hmtx = font['hmtx'].metrics
    plans = {}
    for cp in sorted(labels):
        name = cmap.get(cp)
        if name is None:
            continue
        rec = RecordingPen()
        gs[name].draw(rec)
        contours = _split(rec.value)
        if cp in STICKS:
            new = _plan_stick(labels[cp], contours)
        else:
            new = _plan_flat(cp, labels[cp], contours, 0.17)
        if new is not None:
            plans[cp] = (name, new)
    replaced = []
    for cp, (name, contours) in plans.items():
        old = strings[name]
        pen = T2CharStringPen(hmtx[name][0], gs)
        for c in contours:
            for op, args in c:
                getattr(pen, op)(*args)
        strings[name] = pen.getCharString(private=old.private, globalSubrs=old.globalSubrs)
        replaced.append((cp, labels[cp]))
    out = io.BytesIO()
    font.save(out)
    return out.getvalue(), replaced


# ---- review sheet ------------------------------------------------------------------------------

def preview_sheet(old_otf: bytes, new_otf: bytes, code_points, size: int = 220):
    """A PIL image for review: one column per code point, the original on the first row, the new glyph
    on the second, both large; then both at 48 px and 24 px (white on grey, like a tinted prompt)."""
    from PIL import Image, ImageDraw, ImageFont
    fonts = {s: (ImageFont.truetype(io.BytesIO(old_otf), s), ImageFont.truetype(io.BytesIO(new_otf), s))
             for s in (size, 48, 24)}
    cell = int(size * 1.15)
    label_h = 22
    rows = [(size, 0), (size, 1), (48, 0), (48, 1), (24, 0), (24, 1)]
    heights = [cell if s == size else (64 if s == 48 else 40) for s, _ in rows]
    img = Image.new('RGB', (cell * len(code_points), sum(heights) + label_h), (52, 52, 58))
    d = ImageDraw.Draw(img)
    for col, cp in enumerate(code_points):
        d.text((col * cell + 6, 4), f'{cp:04X}', fill=(255, 220, 120))
        y = label_h
        for (s, which), h in zip(rows, heights):
            d.text((col * cell + cell // 2, y + h * 0.75), chr(cp), font=fonts[s][which], fill=(255, 255, 255), anchor='ms')
            y += h
    return img
