#!/usr/bin/env python3
"""PS5 button textures for Ocarina of Time (Nintendo Switch Online): the ocarina-note plates and the action
HUD letter masks, redrawn inside the decompressed Common BNTX.

    replace_glyph_textures(bntx_bytes, encoder_path_or_None) -> (new BNTX bytes, [names of replaced textures])

`OcarinaButtonA/B/X/Y/L/R_00` (ASTC 4x4 sRGB, 93x93) keep their plate and colours: the letter (the part that
differs from the plate fill) is painted over with the plate's own colour, then the PS5 symbol (Cross, Circle,
Square, Triangle, L1, R1) is drawn in the letter's colour at the letter's height and stroke weight.
`KeyTexFontA/B/X/Y_00` (BC4 64x64 white-letter masks) get the symbol mask the same way.  Each symbol is
supersampled 8x and then blurred, only if needed, to the edge softness of the letter it replaces (edge_softness:
the originals' edges climb over 0.9-1.1 px, a bare box-filtered symbol over 0.85-0.95, so on screen, magnified,
the new edges looked slightly crisper and stepped).  Same formats, sizes
and offsets, so the BNTX size does not change.  BC4 is encoded here; ASTC goes through ARM's `astcenc`
(find_astcenc).  Without an encoder, nothing is produced (EncoderError).

Needs numpy, Pillow and texture2ddecoder (the tool venv); ps5_glyphs.symbol_paths supplies the shapes.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oot_formats as of    # noqa: E402
import ps5_glyphs           # noqa: E402

RELEASES = 'https://github.com/ARM-software/astc-encoder/releases'
ENCODERS = ('astcenc', 'astcenc-neon', 'astcenc-avx2', 'astcenc-sse4.1', 'astcenc-sse2')
BC4 = next(k for k, v in of.FORMATS.items() if v == 'BC4_UNORM')
ASTC_SRGB = next(k for k, v in of.FORMATS.items() if v == 'ASTC_4x4_SRGB')
SS = 8                  # supersampling of the symbol raster
SYMBOL_SCALE = 1.04     # symbol height as a share of the letter height (a thin ring or box reads smaller than a letter)

# texture name -> PS5 symbol; ocarina plates are ASTC RGBA, KeyTexFont masks BC4
PLATE_LABELS = {'OcarinaButtonA_00': 'Cross', 'OcarinaButtonB_00': 'Circle', 'OcarinaButtonX_00': 'Square',
                'OcarinaButtonY_00': 'Triangle', 'OcarinaButtonL_00': 'L1', 'OcarinaButtonR_00': 'R1'}
MASK_LABELS = {'KeyTexFontA_00': 'Cross', 'KeyTexFontB_00': 'Circle', 'KeyTexFontX_00': 'Square',
               'KeyTexFontY_00': 'Triangle'}


class EncoderError(RuntimeError):
    pass


def _missing(what: str) -> EncoderError:
    return EncoderError(f'{what}; ASTC textures need ARM\'s astcenc (any of {", ".join(ENCODERS)}). Download it from '
                        f'{RELEASES}, then pass it with --astcenc or put it on PATH (or in the Python venv\'s bin).')


def find_astcenc(explicit: str | None = None, search_path: str | None = None, python_bin: Path | None = None):
    """Path of an astcenc executable: `explicit` if given (and present), else PATH, else the Python's bin folder."""
    if explicit:
        p = Path(explicit)
        return str(p) if p.is_file() and os.access(p, os.X_OK) else None
    path = os.environ.get('PATH', '') if search_path is None else search_path
    for name in ENCODERS:
        hit = shutil.which(name, path=path) if path else None
        if hit: return hit
    for base in ([python_bin] if python_bin is not None else
                 [Path(sys.executable).parent, Path(sys.prefix) / 'bin']):
        for name in ENCODERS:
            p = Path(base) / name
            if p.is_file() and os.access(p, os.X_OK): return str(p)
    return None


# ---- BC4 -----------------------------------------------------------------------------------------

def _bc4_block(vals: np.ndarray) -> bytes:
    """Best of the 8-level mode (a0 > a1) and the 6-level mode with explicit 0 and 255 (a0 <= a1)."""
    best = None
    v = vals.astype(np.int32)
    lo, hi = int(v.min()), int(v.max())
    cands = []
    if hi > lo: cands.append((hi, lo))
    inner = v[(v != 0) & (v != 255)]
    ilo, ihi = (int(inner.min()), int(inner.max())) if inner.size else (0, 0)
    cands.append((ilo, ihi))                       # a0 <= a1: 6-level mode
    if lo == hi: cands.append((hi, lo))
    for a0, a1 in cands:
        if a0 > a1:
            pal = [a0, a1] + [((7 - i) * a0 + i * a1 + 3) // 7 for i in range(1, 7)]
        else:
            pal = [a0, a1] + [((5 - i) * a0 + i * a1 + 2) // 5 for i in range(1, 5)] + [0, 255]
        pal = np.array(pal, dtype=np.int32)
        err = np.abs(v[:, None] - pal[None, :])
        idx = err.argmin(axis=1)
        sse = int((err[np.arange(16), idx] ** 2).sum())
        if best is None or sse < best[0]:
            bits = 0
            for i, ix in enumerate(idx): bits |= int(ix) << (3 * i)
            best = (sse, bytes([a0, a1]) + bits.to_bytes(6, 'little'))
    return best[1]


def encode_bc4(img: np.ndarray) -> bytes:
    """BC4_UNORM blocks (row-major, 8 bytes each) of a 2D uint8 array; edges repeat the border pixel."""
    h, w = img.shape
    wb, hb = -(-w // 4), -(-h // 4)
    pad = np.pad(img, ((0, hb * 4 - h), (0, wb * 4 - w)), mode='edge')
    out = bytearray()
    for by in range(hb):
        for bx in range(wb):
            out += _bc4_block(pad[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4].reshape(16))
    return bytes(out)


# ---- the letter: where it is, how big, how heavy -------------------------------------------------

def _stroke_weight(cov: np.ndarray) -> float:
    """Stroke width in pixels: twice the median distance from ridge pixels to the background."""
    ink = cov > 0.5
    ys, xs = np.nonzero(ink)
    bys, bxs = np.nonzero(~ink)
    if not len(ys): return 1.0
    dist = np.empty(len(ys))
    for i in range(0, len(ys), 256):
        dy = ys[i:i + 256, None] - bys[None, :]
        dx = xs[i:i + 256, None] - bxs[None, :]
        dist[i:i + 256] = np.sqrt((dy * dy + dx * dx).min(axis=1))
    d = np.zeros(cov.shape)
    d[ys, xs] = dist
    p = np.pad(d, 1)
    nb = np.max([p[1 + dy:1 + dy + d.shape[0], 1 + dx:1 + dx + d.shape[1]]
                 for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)], axis=0)
    ridge = ink & (d >= nb) & (d >= 1.5)
    if not ridge.any(): return max(1.0, 2 * float(dist.max()) - 1)
    return max(1.0, 2 * (float(np.median(d[ridge])) - 0.5) + 0.5)   # +0.5: even widths put the ridge half a pixel off


def stroke_width(cov: np.ndarray) -> float:
    """Mean stroke width in pixels of an antialiased coverage image: 2 * ink area / edge length (the edge
    length is the summed gradient magnitude, so antialiased edges count once).  Exact for long strokes of any
    direction and for rings; caps and corners bias it by a few percent."""
    gy, gx = np.gradient(cov.astype(np.float64))
    edge = float(np.hypot(gx, gy).sum())
    return 2 * float(cov.sum()) / edge if edge > 0 else 1.0


def edge_softness(cov: np.ndarray) -> float:
    """Width in pixels over which an antialiased coverage image climbs from 10% to 90% across its edges
    (band area over 0.8 x total variation, the length of the edges).  The game's own letters measure 0.9-1.1
    on its masks and plates; a plain box-filtered symbol 0.85-0.95, a little crisper."""
    v = cov.astype(np.float64)
    gy, gx = np.gradient(v)
    edge = float(np.hypot(gx, gy).sum())
    return float(((v > 0.1) & (v < 0.9)).sum()) / (0.8 * edge) if edge > 0 else 0.0


def _blur(cov: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0: return cov
    r = max(1, int(math.ceil(3 * sigma)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = np.pad(cov, r, mode='edge')
    out = sum(k[i] * out[:, i:i + cov.shape[1]] for i in range(2 * r + 1))
    out = sum(k[i] * out[i:i + cov.shape[0], :] for i in range(2 * r + 1))
    return out


def match_softness(cov: np.ndarray, target: float) -> np.ndarray:
    """`cov` blurred just enough that its edge_softness reaches `target` (never sharpened, never blurred past
    a 0.6 px sigma), so a redrawn symbol is antialiased like the letter it replaces."""
    if edge_softness(cov) >= target: return cov
    lo, hi = 0.0, 0.6
    for _ in range(12):
        mid = (lo + hi) / 2
        if edge_softness(_blur(cov, mid)) < target: lo = mid
        else: hi = mid
    return _blur(cov, hi)


def _bbox(cov: np.ndarray, thr: float = 0.5):
    ys, xs = np.nonzero(cov > thr)
    if not len(ys): return None
    return ys.min(), ys.max(), xs.min(), xs.max()


# ---- the symbol raster ---------------------------------------------------------------------------

def _symbol_coverage(label: str, shape, height: float, weight: float, cx: float, cy: float,
                     thin: bool = False) -> np.ndarray:
    """Coverage 0..1 of the PS5 symbol: its ink box is `height` tall, strokes `weight` wide, centred on (cx, cy)
    (pixel coordinates, pixel centres at +0.5).  The geometry layer draws thin outlines; the strokes are grown
    to `weight` with a round brush, and the scale is solved so the grown box is `height` tall."""
    paths = ps5_glyphs.symbol_paths(label)
    xs = np.array([p[0] for c in paths for p in c])
    ys = np.array([p[1] for c in paths for p in c])
    uw, uh = xs.max() - xs.min(), ys.max() - ys.min()
    stroke_u = ps5_glyphs.STYLE['stroke'] / 48.0
    k = (height - weight) / (uh - stroke_u) if uh > stroke_u and weight < height else height / uh
    r = max(0.0, (weight - stroke_u * k) / 2)
    if r == 0:
        k = height / uh
        if thin:        # thinner than the geometry's own strokes: draw them thinner (no brush), at the same height
            t = weight * 48.0 / k
            for _ in range(4):
                paths = ps5_glyphs.symbol_paths(label, stroke=t)
                xs = np.array([p[0] for c in paths for p in c])
                ys = np.array([p[1] for c in paths for p in c])
                uw, uh = xs.max() - xs.min(), ys.max() - ys.min()
                k = height / uh
                t = weight * 48.0 / k
    ux, uy = (xs.max() + xs.min()) / 2, (ys.max() + ys.min()) / 2
    h, w = shape
    pos = Image.new('L', (w * SS, h * SS), 0)
    neg = Image.new('L', (w * SS, h * SS), 0)
    band = Image.new('L', (w * SS, h * SS), 0)
    dp, dn, db = ImageDraw.Draw(pos), ImageDraw.Draw(neg), ImageDraw.Draw(band)

    first = ps5_glyphs.polygon_area(paths[0])
    for c in paths:
        pts = [((x - ux) * k + cx, (y - uy) * k + cy) for x, y in c]
        pts = [(x * SS, y * SS) for x, y in pts]
        (dp if ps5_glyphs.polygon_area(c) * first > 0 else dn).polygon(pts, fill=255)
        if r > 0:
            for p0, p1 in zip(pts, pts[1:] + pts[:1]):
                db.line([p0, p1], fill=255, width=max(1, round(2 * r * SS)))
                rr = r * SS
                db.ellipse((p0[0] - rr, p0[1] - rr, p0[0] + rr, p0[1] + rr), fill=255)
    shape_a = np.asarray(pos, dtype=np.uint8) & ~np.asarray(neg, dtype=np.uint8)
    full = np.maximum(shape_a, np.asarray(band, dtype=np.uint8))
    cov = np.asarray(Image.fromarray(full).reduce(SS), dtype=np.float64) / 255.0
    return cov


def _fit_symbol(label, shape, height, weight, cx, cy, want_h, want_w):
    """Symbol coverage whose measured ink height is `want_h` and measured stroke (stroke_width) is `want_w`:
    the drawn height and brush weight are corrected from what the raster measures, a few rounds.
    Returns (coverage, height, weight)."""
    for _ in range(8):
        cov = _symbol_coverage(label, shape, height, weight, cx, cy, thin=True)
        ys = np.flatnonzero((cov > 0.5).any(axis=1))
        got_h, got_w = (ys.max() - ys.min() + 1), stroke_width(cov)
        if abs(got_h - want_h) <= 0.25 and abs(got_w - want_w) <= 0.05 * want_w: break
        height *= want_h / got_h
        weight *= want_w / got_w
    return cov, height, weight


def _draw_symbol(label, shape, letter_cov, allowed, measured=False) -> np.ndarray:
    """Symbol coverage sized from the letter's coverage; shrunk until it lies inside `allowed`.  `measured`
    sizes it to the letter's own ink height and stroke_width (masks); otherwise the plate's estimate and
    SYMBOL_SCALE are used."""
    y0, y1, x0, x1 = _bbox(letter_cov)
    cx, cy = (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2
    if measured:
        want_h, want_w = y1 - y0 + 1, stroke_width(letter_cov)
        height, weight = want_h, want_w
    else:
        height = (y1 - y0 + 1) * SYMBOL_SCALE
        weight = _stroke_weight(letter_cov)
    for _ in range(16):
        if measured:
            cov, height, weight = _fit_symbol(label, shape, height, weight, cx, cy, want_h, want_w)
        else:
            cov = _symbol_coverage(label, shape, height, weight, cx, cy)
        if not (cov[~allowed] > 0.02).any(): return cov
        height *= 0.94
        weight *= 0.97
        if measured: want_h, want_w = want_h * 0.94, want_w * 0.97
    return cov


# ---- plates (RGBA) and masks (R8) ----------------------------------------------------------------

def _inpaint(img: np.ndarray, region: np.ndarray, iters: int = 400) -> np.ndarray:
    """Fill `region` of an HxWxC float image from the pixels around it (diffusion keeps gradients)."""
    out = img.copy()
    p0 = out[~region].mean(axis=0) if (~region).any() else out.mean(axis=(0, 1))
    out[region] = p0
    for _ in range(iters):
        p = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode='edge')
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
        out[region] = avg[region]
    return out


def _dilate(m: np.ndarray, n: int = 1) -> np.ndarray:
    for _ in range(n):
        p = np.pad(m, 1)
        m = np.any([p[1 + dy:1 + dy + m.shape[0], 1 + dx:1 + dx + m.shape[1]] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)
    return m


def redraw_plate(rgba: np.ndarray, label: str) -> np.ndarray:
    """A plate with one letter, as HxWx4 uint8: the letter is replaced by the PS5 symbol `label`."""
    f = rgba.astype(np.float64)
    rgb, a = f[..., :3], f[..., 3]
    solid = a >= 250
    if not solid.any(): return rgba.copy()
    fill = np.median(rgb[solid], axis=0)
    dist = np.sqrt(((rgb - fill) ** 2).sum(axis=2))
    top = dist[solid].max()
    if top < 24: return rgba.copy()                 # nothing differs from the plate: no letter
    ink_rgb = np.median(rgb[solid & (dist >= 0.9 * top)], axis=0)
    axis = ink_rgb - fill
    cov = np.clip(((rgb - fill) @ axis) / float(axis @ axis), 0, 1) * (a > 0)
    region = _dilate(cov > 0.02)
    base = _inpaint(rgb, region)
    allowed = ~_dilate(~(a >= 250), 2)
    sym = match_softness(_draw_symbol(label, a.shape, cov, allowed), edge_softness(cov))
    out = rgb.copy()
    out[region] = base[region]
    out = out * (1 - sym[..., None]) + ink_rgb * sym[..., None]
    res = rgba.copy()
    res[..., :3] = np.clip(np.round(out), 0, 255).astype(np.uint8)
    keep = ~region & (sym == 0)
    res[keep] = rgba[keep]
    return res


def redraw_mask(mask: np.ndarray, label: str) -> np.ndarray:
    """A white-letter-on-black mask (uint8) with the letter replaced by the PS5 symbol `label`."""
    cov = mask.astype(np.float64) / 255.0
    if _bbox(cov) is None: return mask.copy()
    h, w = mask.shape
    allowed = np.zeros(mask.shape, dtype=bool)
    allowed[1:-1, 1:-1] = True
    sym = match_softness(_draw_symbol(label, mask.shape, cov, allowed, measured=True), edge_softness(cov))
    return np.clip(np.round(sym * 255), 0, 255).astype(np.uint8)


# ---- ASTC through astcenc ------------------------------------------------------------------------

def encode_astc(rgba: np.ndarray, encoder: str, workdir: Path, name: str) -> bytes:
    """ASTC 4x4 sRGB blocks (row-major, 16 bytes each) of an RGBA array, via the astcenc CLI."""
    h, w = rgba.shape[:2]
    src, dst = Path(workdir) / f'{name}.png', Path(workdir) / f'{name}.astc'
    Image.fromarray(rgba, 'RGBA').save(src)
    cmd = [encoder, '-cs', str(src), str(dst), '4x4', '-thorough', '-silent']
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not dst.exists():
        raise EncoderError(f'astcenc failed on {name} (exit {r.returncode}): {(r.stderr or r.stdout).strip()}')
    d = dst.read_bytes()
    nb = (-(-w // 4)) * (-(-h // 4))
    if len(d) != 16 + nb * 16 or d[:4] != b'\x13\xab\xa1\x5c' or tuple(d[4:7]) != (4, 4, 1) \
            or int.from_bytes(d[7:10], 'little') != w or int.from_bytes(d[10:13], 'little') != h:
        raise EncoderError(f'astcenc wrote an unexpected .astc for {name} ({len(d)} bytes, header {d[:16].hex()})')
    return d[16:]


# ---- decoding ------------------------------------------------------------------------------------

def decode_texture(d, t: dict) -> np.ndarray:
    """RGBA uint8 array (ASTC) or 2D uint8 mask (BC4) of a texture."""
    import texture2ddecoder as t2d
    raw = of.bntx_read(d, t)
    if t['fmt'] == ASTC_SRGB:
        bgra = np.frombuffer(t2d.decode_astc(raw, t['w'], t['h'], 4, 4), dtype=np.uint8).reshape(t['h'], t['w'], 4)
        return bgra[..., [2, 1, 0, 3]].copy()
    if t['fmt'] == BC4:
        bgra = np.frombuffer(t2d.decode_bc4(raw, t['w'], t['h']), dtype=np.uint8).reshape(t['h'], t['w'], 4)
        return bgra[..., 2].copy()                  # BC4 decodes into the red channel
    raise of.FormatError(f"{t['name']}: {t['fmts']} is not handled")


# ---- the BNTX pass -------------------------------------------------------------------------------

def replace_glyph_textures(bntx: bytes, encoder: str | None) -> tuple[bytes, list[str]]:
    """Redraw the listed ocarina-plate and KeyTexFont textures; returns (new BNTX, names replaced, in file order)."""
    textures = {t['name']: t for t in of.bntx_textures(bntx)}
    plates = [n for n in PLATE_LABELS if n in textures]
    masks = [n for n in MASK_LABELS if n in textures]
    for n in plates:
        if textures[n]['fmt'] != ASTC_SRGB: raise of.FormatError(f"{n}: expected ASTC_4x4_SRGB, found {textures[n]['fmts']}")
    for n in masks:
        if textures[n]['fmt'] != BC4: raise of.FormatError(f"{n}: expected BC4_UNORM, found {textures[n]['fmts']}")
    if plates:
        if encoder is None or find_astcenc(encoder) is None:
            raise _missing('no astcenc encoder found' if encoder is None else f'astcenc not found at {encoder}')
    out = bytearray(bntx)
    done = []
    with tempfile.TemporaryDirectory() as tmp:
        for n in sorted(plates + masks, key=lambda n: textures[n]['off']):
            t = textures[n]
            if n in PLATE_LABELS:
                linear = encode_astc(redraw_plate(decode_texture(bntx, t), PLATE_LABELS[n]), encoder, Path(tmp), n)
            else:
                linear = encode_bc4(redraw_mask(decode_texture(bntx, t), MASK_LABELS[n]))
            out = of.bntx_write(out, t, linear)
            done.append(n)
    return bytes(out), done


# ---- review sheet ----------------------------------------------------------------------------------

def preview_sheet(old: bytes, new: bytes, names: list[str], path, scale: int = 4) -> None:
    """PNG with each texture's original (top) and replacement (bottom), enlarged, on a mid-grey background."""
    ts = {t['name']: t for t in of.bntx_textures(old)}
    cells = []
    for n in names:
        pair = []
        for d in (old, new):
            im = decode_texture(d, ts[n])
            im = np.stack([im] * 3 + [np.full(im.shape, 255, np.uint8)], axis=-1) if im.ndim == 2 else im
            pair.append(Image.fromarray(im, 'RGBA'))
        cells.append(pair)
    cw = max(c[0].width for c in cells) * scale + 8
    ch = max(c[0].height for c in cells) * scale + 8
    sheet = Image.new('RGBA', (cw * len(cells), ch * 2), (70, 70, 70, 255))
    for i, pair in enumerate(cells):
        for j, im in enumerate(pair):
            big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            sheet.alpha_composite(big, (i * cw + 4, j * ch + 4))
    sheet.save(path)
