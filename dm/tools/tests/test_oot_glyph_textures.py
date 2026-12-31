"""Tests for dm/tools/oot_glyph_textures.py (no game data): the BC4 encoder against an independent decoder,
the plate/mask redrawing on synthetic plates, and the BNTX pass on the synthetic RomFS of oot_fixture.py with
a fake astcenc.  Needs numpy, Pillow and texture2ddecoder (the Mac tool venv).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import random
import stat
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_fixture as fx            # noqa: E402
import oot_formats as of            # noqa: E402
import oot_glyph_textures as gt     # noqa: E402


def bc4_decode(data: bytes, w: int, h: int) -> np.ndarray:
    """Reference BC4_UNORM decoder written from the format description (not from the encoder)."""
    wb, hb = -(-w // 4), -(-h // 4)
    out = np.zeros((hb * 4, wb * 4), dtype=np.int32)
    for by in range(hb):
        for bx in range(wb):
            blk = data[(by * wb + bx) * 8:(by * wb + bx) * 8 + 8]
            a0, a1 = blk[0], blk[1]
            if a0 > a1:
                pal = [a0, a1] + [((7 - i) * a0 + i * a1 + 3) // 7 for i in range(1, 7)]
            else:
                pal = [a0, a1] + [((5 - i) * a0 + i * a1 + 2) // 5 for i in range(1, 5)] + [0, 255]
            bits = int.from_bytes(blk[2:8], 'little')
            for i in range(16):
                out[by * 4 + i // 4, bx * 4 + i % 4] = pal[(bits >> (3 * i)) & 7]
    return out[:h, :w]


def plate(letter: str = 'I', gradient: bool = False, n: int = 93, stroke: float = 7.0) -> np.ndarray:
    """A round plate (white, or a horizontal gradient) with a black letter: RGBA uint8, antialiased."""
    ss = 4
    shape = Image.new('L', (n * ss, n * ss), 0)
    ImageDraw.Draw(shape).ellipse((3 * ss, 3 * ss, (n - 3) * ss - 1, (n - 3) * ss - 1), fill=255)
    ink = Image.new('L', (n * ss, n * ss), 0)
    d = ImageDraw.Draw(ink)
    c = n * ss / 2
    if letter == 'I':
        d.rectangle((c - stroke * ss / 2, 28 * ss, c + stroke * ss / 2 - 1, 65 * ss - 1), fill=255)
    elif letter == 'X':
        d.line((30 * ss, 28 * ss, 63 * ss, 65 * ss), fill=255, width=int(stroke * ss * 0.8))
        d.line((63 * ss, 28 * ss, 30 * ss, 65 * ss), fill=255, width=int(stroke * ss * 0.8))
    alpha = np.asarray(shape.reduce(ss), dtype=np.float64) / 255
    cov = np.asarray(ink.reduce(ss), dtype=np.float64) / 255
    x = np.arange(n)[None, :].repeat(n, 0)
    base = (200 + x * 55 / n) if gradient else np.full((n, n), 255.0)
    rgb = base * (1 - cov)
    out = np.zeros((n, n, 4), dtype=np.uint8)
    out[..., :3] = np.round(rgb)[..., None].astype(np.uint8)
    out[..., 3] = np.round(alpha * 255).astype(np.uint8)
    out[alpha == 0, :3] = 255
    return out


def ink_box(rgba: np.ndarray, thr: int = 128):
    ys, xs = np.nonzero((rgba[..., 3] > 0) & (rgba[..., 0] < thr))
    return ys.min(), ys.max(), xs.min(), xs.max()


class Bc4Test(unittest.TestCase):
    def test_two_level_and_three_level_blocks_are_exact(self):
        rng = random.Random(3)
        for levels in ((0, 255), (0, 128, 255), (17, 200)):
            img = np.array([[rng.choice(levels) for _ in range(16)] for _ in range(8)], dtype=np.uint8)
            back = bc4_decode(gt.encode_bc4(img), 16, 8)
            self.assertTrue((back == img).all(), levels)

    def test_random_blocks_stay_within_half_a_step(self):
        rng = np.random.default_rng(5)
        img = rng.integers(0, 256, (12, 20), dtype=np.uint8)
        back = bc4_decode(gt.encode_bc4(img), 20, 12)
        self.assertLessEqual(np.abs(back - img.astype(int)).max(), 21)

    def test_size_and_determinism(self):
        img = np.arange(64 * 64, dtype=np.uint32).reshape(64, 64).astype(np.uint8)
        a = gt.encode_bc4(img)
        self.assertEqual(len(a), 16 * 16 * 8)
        self.assertEqual(a, gt.encode_bc4(img.copy()))


class PlateTest(unittest.TestCase):
    def test_letter_is_replaced_by_the_symbol_in_size_and_weight(self):
        src = plate('I')
        y0, y1, x0, x1 = ink_box(src)
        out = gt.redraw_plate(src, 'Circle')
        self.assertEqual(out.shape, src.shape)
        self.assertGreater(out[46, 46, 0], 240, 'the old stem is painted over with the plate colour')
        ys0, ys1, xs0, xs1 = ink_box(out)
        self.assertLessEqual(abs((ys1 - ys0) - (y1 - y0)), 3, 'symbol is as tall as the letter')
        row = out[46, :, 0].astype(int) < 128
        runs = np.diff(np.flatnonzero(np.diff(np.r_[0, row, 0])))[::2]
        self.assertEqual(len(runs), 2, 'a ring crosses the middle row twice')
        self.assertLessEqual(abs(runs.mean() - 7), 2, 'ring weight matches the letter stroke')
        self.assertLessEqual(abs((ys0 + ys1) / 2 - (y0 + y1) / 2), 1.5)

    def test_everything_but_the_letter_is_untouched(self):
        for label in gt.PLATE_LABELS.values():
            src = plate('X')
            out = gt.redraw_plate(src, label)
            self.assertTrue((out[..., 3] == src[..., 3]).all(), label)
            self.assertTrue((out[src[..., 3] == 0] == src[src[..., 3] == 0]).all(), label)
            yy, xx = np.mgrid[0:93, 0:93]
            far = (yy < 20) | (yy > 73) | (xx < 20) | (xx > 73)
            self.assertTrue((out[far] == src[far]).all(), label)

    def test_gradient_plate_colour_is_carried_through(self):
        src = plate('I', gradient=True)
        out = gt.redraw_plate(src, 'Cross')
        gap = (slice(30, 36), slice(42, 51))          # top of the old stem, away from the X arms
        old = src[gap][..., 0].astype(int)
        new = out[gap][..., 0].astype(int)
        lit = new > 150                                # not symbol ink
        expect = 200 + np.arange(42, 51) * 55 / 93
        diff = np.abs(new - expect[None, :])[lit]
        self.assertLess(diff.max(), 6)
        self.assertTrue((old < 60).any())

    def test_every_plate_label_draws_and_is_deterministic(self):
        for label in gt.PLATE_LABELS.values():
            src = plate('X')
            a = gt.redraw_plate(src, label)
            self.assertTrue((a == gt.redraw_plate(src.copy(), label)).all())
            self.assertTrue((a != src).any(), label)
            self.assertLess(ink_box(a)[0], 93)

    def test_symbol_stays_inside_the_plate(self):
        src = plate('I')
        out = gt.redraw_plate(src, 'R1')
        dark = (out[..., 0] < 128) & (out[..., 3] > 0)
        self.assertTrue(dark.any())
        self.assertTrue((out[..., 3][dark] == 255).all())


class MaskTest(unittest.TestCase):
    def mask(self):
        m = np.zeros((64, 64), dtype=np.uint8)
        m[20:44, 29:35] = 255                          # a stem 6 wide, 24 tall
        return m

    def test_mask_symbol_matches_height_and_weight(self):
        out = gt.redraw_mask(self.mask(), 'Circle')
        self.assertEqual(out.shape, (64, 64))
        self.assertEqual(out[32, 32], 0)
        ys = np.flatnonzero((out > 128).any(axis=1))
        self.assertLessEqual(abs((ys.max() - ys.min() + 1) - 24), 3)
        row = out[32] > 128
        runs = np.diff(np.flatnonzero(np.diff(np.r_[0, row, 0])))[::2]
        self.assertLessEqual(abs(runs.mean() - 6), 2)
        self.assertEqual(out[0, 0], 0)
        self.assertEqual(out[63, 63], 0)
        self.assertEqual(int(out.max()), 255)

    def letters(self):
        """Synthetic letter masks (antialiased): name -> (mask, true stroke width)."""
        out = {}
        for w in (4, 6):
            ss = 8
            im = Image.new('L', (64 * ss, 64 * ss), 0)
            d = ImageDraw.Draw(im)
            x0 = (32 - w / 2) * ss
            d.rectangle((x0, 18 * ss, x0 + w * ss - 1, 46 * ss - 1), fill=255)                  # stem 28 tall
            d.rectangle((20 * ss, 18 * ss, 44 * ss - 1, 18 * ss + w * ss - 1), fill=255)        # top bar, 24 wide
            out[w] = (np.asarray(im.reduce(ss)), w)
        return out

    def test_stroke_width_estimate_matches_a_drawn_line(self):
        for w in (3, 4.5, 6):
            ss = 8
            im = Image.new('L', (64 * ss, 64 * ss), 0)
            ImageDraw.Draw(im).line((0, 32 * ss, 64 * ss, 32 * ss), fill=255, width=round(w * ss))
            self.assertAlmostEqual(gt.stroke_width(np.asarray(im.reduce(ss)) / 255.0), w, delta=0.4)

    def test_face_symbols_match_the_letter_box_and_stroke(self):
        for w, (mask, _) in self.letters().items():
            want_h = 28
            want_w = gt.stroke_width(mask / 255.0)
            for label in ('Cross', 'Circle', 'Square', 'Triangle'):
                out = gt.redraw_mask(mask, label)
                cov = out / 255.0
                ys, xs = np.nonzero(cov > 0.5)
                self.assertLessEqual(abs((ys.max() - ys.min() + 1) - want_h), 1, (label, w, 'height'))
                self.assertLessEqual(abs((ys.max() + ys.min() + 1) / 2 - 32), 1.5, (label, w, 'centre'))
                if label in ('Cross', 'Square', 'Circle'):
                    self.assertLessEqual(abs((xs.max() - xs.min() + 1) - want_h), 2, (label, w, 'width'))
                got = gt.stroke_width(cov)
                self.assertLessEqual(abs(got - want_w), 0.12 * want_w + 0.25, (label, w, got, want_w))

    def test_symbols_are_antialiased_like_the_letter_they_replace(self):
        # a letter whose edges are softer than a box-filtered symbol's: the symbol gets blurred to the letter's softness
        ss = 8
        im = Image.new('L', (64 * ss, 64 * ss), 0)
        ImageDraw.Draw(im).rectangle((int(29.5 * ss), int(18.5 * ss), int(35.5 * ss) - 1, int(46.5 * ss) - 1), fill=255)
        soft = np.asarray(gt._blur(np.asarray(im.reduce(ss), dtype=np.float64), 0.45))
        want = gt.edge_softness(soft / 255.0)
        for label in ('Cross', 'Circle', 'Square', 'Triangle'):
            out = gt.redraw_mask(np.clip(soft, 0, 255).astype(np.uint8), label)
            got = gt.edge_softness(out / 255.0)
            self.assertGreaterEqual(got, want - 0.12, (label, got, want))     # not crisper than the letter
            self.assertLessEqual(got, want + 0.6, (label, got, want))         # and not much softer (thin strokes overshoot the measure)
            self.assertGreaterEqual(got, gt.edge_softness(gt._symbol_coverage(label, (64, 64), 28, 6, 32, 32)) - 0.01)

    def test_match_softness_never_sharpens(self):
        cov = np.zeros((32, 32))
        cov[8:24, 8:24] = 1
        cov = gt._blur(cov, 1.0)
        self.assertIs(gt.match_softness(cov, 0.5), cov)
        sharp = np.zeros((32, 32))
        sharp[8:24, 8:24] = 1
        out = gt.match_softness(sharp, 1.5)
        self.assertGreater(gt.edge_softness(out), 1.2)
        self.assertAlmostEqual(float(out.sum()), float(sharp.sum()), delta=1.0)

    def test_all_four_face_symbols(self):
        for label in ('Cross', 'Circle', 'Square', 'Triangle'):
            out = gt.redraw_mask(self.mask(), label)
            self.assertTrue((out > 128).any(), label)
            self.assertEqual(out[:12].max(), 0, label)


# ---- the BNTX pass with a fake astcenc ---------------------------------------------------------

FAKE = '''#!/bin/sh
exec "{py}" "{script}" "$@"
'''
FAKE_PY = '''
import hashlib, os, sys
from PIL import Image
a = sys.argv[1:]
assert a[0] == '-cs' and a[3] == '4x4', a
src, dst = a[1], a[2]
im = Image.open(src).convert('RGBA')
dump = os.environ.get('FAKE_ASTC_DUMP')
if dump:
    with open(os.path.join(dump, 'log.txt'), 'a') as f: f.write(' '.join(a[3:]) + '\\n')
    im.save(os.path.join(dump, os.path.basename(dst) + '.png'))
w, h = im.size
px = im.load()
hdr = bytes([0x13, 0xAB, 0xA1, 0x5C, 4, 4, 1]) + w.to_bytes(3, 'little') + h.to_bytes(3, 'little') + (1).to_bytes(3, 'little')
body = bytearray()
for by in range(-(-h // 4)):
    for bx in range(-(-w // 4)):
        blk = bytes(v for y in range(4) for x in range(4) for v in px[min(bx * 4 + x, w - 1), min(by * 4 + y, h - 1)])
        body += hashlib.sha256(blk).digest()[:16]
open(dst, 'wb').write(hdr + body)
'''


def fake_blocks(png: Path) -> bytes:
    im = Image.open(png).convert('RGBA')
    w, h = im.size
    px = im.load()
    body = bytearray()
    for by in range(-(-h // 4)):
        for bx in range(-(-w // 4)):
            blk = bytes(v for y in range(4) for x in range(4) for v in px[min(bx * 4 + x, w - 1), min(by * 4 + y, h - 1)])
            body += hashlib.sha256(blk).digest()[:16]
    return bytes(body)


class BntxPassTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.fx = fx.build(self.tmp / 'RomFS')
        script = self.tmp / 'fake_astc.py'
        script.write_text(FAKE_PY)
        self.enc = self.tmp / 'astcenc'
        self.enc.write_text(FAKE.format(py=sys.executable, script=script))
        self.enc.chmod(self.enc.stat().st_mode | stat.S_IXUSR)
        self.dump = self.tmp / 'dump'
        self.dump.mkdir()
        os.environ['FAKE_ASTC_DUMP'] = str(self.dump)
        self.addCleanup(os.environ.pop, 'FAKE_ASTC_DUMP', None)

    def test_listed_textures_change_and_the_rest_is_identical(self):
        new, done = gt.replace_glyph_textures(self.fx.bntx, str(self.enc))
        self.assertEqual(sorted(done), ['KeyTexFontA_00', 'OcarinaButtonA_00', 'OcarinaButtonB_00'])
        self.assertEqual(len(new), len(self.fx.bntx))
        ts = {t['name']: t for t in of.bntx_textures(self.fx.bntx)}
        self.assertEqual(of.bntx_textures(new), of.bntx_textures(self.fx.bntx))
        for name, t in ts.items():
            same = of.bntx_read(new, t) == of.bntx_read(self.fx.bntx, t)
            self.assertEqual(same, name not in done, name)
        spans = [(t['off'], t['off'] + t['size']) for n, t in ts.items() if n in done]
        for i, (a, b) in enumerate(zip(self.fx.bntx, new)):
            if a != b:
                self.assertTrue(any(s <= i < e for s, e in spans), f'byte {i} changed outside the glyph textures')

    def test_encoder_gets_the_redrawn_plates_as_srgb_4x4(self):
        new, _ = gt.replace_glyph_textures(self.fx.bntx, str(self.enc))
        log = (self.dump / 'log.txt').read_text().split('\n')
        self.assertEqual(len([ln for ln in log if ln]), 2)
        self.assertTrue(all(ln.startswith('4x4') for ln in log if ln))
        t = {t['name']: t for t in of.bntx_textures(new)}['OcarinaButtonA_00']
        pngs = sorted(self.dump.glob('*.png'))
        self.assertEqual(len(pngs), 2)
        blocks = of.bntx_read(new, t)
        self.assertIn(blocks, [fake_blocks(p) for p in pngs])

    def test_missing_encoder_is_a_clear_error_and_nothing_is_returned(self):
        for enc in (None, str(self.tmp / 'nope')):
            with self.assertRaises(gt.EncoderError) as cm:
                gt.replace_glyph_textures(self.fx.bntx, enc)
            self.assertIn('github.com/ARM-software/astc-encoder/releases', str(cm.exception))

    def test_failing_encoder_is_an_error(self):
        bad = self.tmp / 'bad'
        bad.write_text('#!/bin/sh\necho boom >&2\nexit 3\n')
        bad.chmod(0o755)
        with self.assertRaises(gt.EncoderError) as cm:
            gt.replace_glyph_textures(self.fx.bntx, str(bad))
        self.assertIn('boom', str(cm.exception))

    def test_deterministic(self):
        a, _ = gt.replace_glyph_textures(self.fx.bntx, str(self.enc))
        b, _ = gt.replace_glyph_textures(bytes(self.fx.bntx), str(self.enc))
        self.assertEqual(a, b)

    def test_without_astc_textures_no_encoder_is_needed(self):
        only = fx.build(self.tmp / 'R2', textures={'KeyTexFontA_00': (0x1d01, 16, 16, 1)})
        new, done = gt.replace_glyph_textures(only.bntx, None)
        self.assertEqual(done, ['KeyTexFontA_00'])
        self.assertNotEqual(new, only.bntx)


class FindEncoderTest(unittest.TestCase):
    def test_explicit_path_then_path_then_python_bin(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            exe = d / 'astcenc-neon'
            exe.write_text('#!/bin/sh\n')
            exe.chmod(0o755)
            self.assertEqual(gt.find_astcenc(str(exe)), str(exe))
            self.assertIsNone(gt.find_astcenc(str(d / 'missing'), search_path=''))
            self.assertEqual(gt.find_astcenc(None, search_path=str(d), python_bin=d / 'none'), str(exe))
            self.assertEqual(gt.find_astcenc(None, search_path='', python_bin=d), str(exe))
            self.assertIsNone(gt.find_astcenc(None, search_path='', python_bin=d / 'none'))


if __name__ == '__main__':
    unittest.main()
