"""Tests for dm/tools/oot_glyph_font.py: the Ocarina of Time button glyphs of the External font
redrawn as PS5 symbols. The fixture font has box plates (no game data); a second class runs on
the real decoded font when it is present (the Mac work folder) and writes a comparison sheet.
Needs fontTools and Pillow (the Mac tool venv).
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import unittest

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_fixture as fx          # noqa: E402
import oot_glyph_font as ogf      # noqa: E402

REAL = Path('/Users/azaandhalla/Developer/workspace/nxnative/games/The Legend of Zelda Ocarina of Time [NUP]/'
            '0400486024DEC000-work/out/fonts/External.otf')
FIXTURE_REPLACED = [0xE040, 0xE041, 0xE044, 0xE04B]
ALL = [0xE040, 0xE041, 0xE042, 0xE043, 0xE044, 0xE045, 0xE046, 0xE047, 0xE04B, 0xE04C, 0xE056, 0xE057]


def font_of(otf):
    from fontTools.ttLib import TTFont
    return TTFont(io.BytesIO(otf), recalcBBoxes=False, recalcTimestamp=False)


def outline(font, name):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    pen = DecomposingRecordingPen(font.getGlyphSet())
    font.getGlyphSet()[name].draw(pen)
    return pen.value


def bounds(font, name):
    from fontTools.pens.boundsPen import BoundsPen
    pen = BoundsPen(font.getGlyphSet())
    font.getGlyphSet()[name].draw(pen)
    return pen.bounds


def contours(font, name, steps=12):
    """Flattened closed contours of a glyph: lists of (x, y)."""
    out, cur, last = [], [], None
    for op, args in outline(font, name):
        if op == 'moveTo':
            cur, last = [args[0]], args[0]
        elif op == 'lineTo':
            cur.append(args[0])
            last = args[0]
        elif op == 'curveTo':
            p0, (p1, p2, p3) = last, args
            for i in range(1, steps + 1):
                t = i / steps
                u = 1 - t
                cur.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
            last = p3
        elif op == 'closePath':
            out.append(cur)
    return out


def masks(polys, x0, y0, x1, y1, n=240):
    """(nonzero, evenodd) coverage of closed polygons over a window, n x n samples (y up)."""
    xs = x0 + (np.arange(n) + 0.5) * (x1 - x0) / n
    ys = y1 - (np.arange(n) + 0.5) * (y1 - y0) / n
    px, py = np.meshgrid(xs, ys)
    wind = np.zeros(px.shape, dtype=int)
    par = np.zeros(px.shape, dtype=int)
    for poly in polys:
        for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
            if ay == by:
                continue
            t = (py - ay) / (by - ay)
            hit = (t >= 0) & (t < 1) & (px < ax + t * (bx - ax))
            wind += np.where(hit, 1 if by > ay else -1, 0)
            par += hit
    return wind != 0, par % 2 == 1


def ink(font, name, x0, y0, x1, y1, n=240):
    return masks(contours(font, name), x0, y0, x1, y1, n)[0]


def at(mask, x, y, x0, y0, x1, y1):
    n = mask.shape[0]
    return mask[int((y1 - y) / (y1 - y0) * n), int((x - x0) / (x1 - x0) * n)]


class FixtureFont(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = fx.make_otf()
        cls.new, cls.replaced = ogf.replace_glyphs(cls.old)
        cls.fold, cls.fnew = font_of(cls.old), font_of(cls.new)

    def test_reports_the_replaced_code_points_with_labels(self):
        self.assertEqual(self.replaced, [(0xE040, 'Cross'), (0xE041, 'Circle'), (0xE044, 'L1'), (0xE04B, 'Options')])

    def test_listed_glyphs_change_and_all_others_are_identical(self):
        self.assertEqual(self.fold.getGlyphOrder(), self.fnew.getGlyphOrder())
        self.assertEqual(self.fold.getBestCmap(), self.fnew.getBestCmap())
        changed = {f'uni{cp:04X}' for cp in FIXTURE_REPLACED}
        for name in self.fold.getGlyphOrder():
            with self.subTest(glyph=name):
                same = outline(self.fold, name) == outline(self.fnew, name)
                self.assertEqual(same, name not in changed)

    def test_advance_widths_are_unchanged(self):
        self.assertEqual(self.fold['hmtx'].metrics, self.fnew['hmtx'].metrics)

    def test_output_is_deterministic(self):
        self.assertEqual(self.new, ogf.replace_glyphs(self.old)[0])

    def test_input_without_a_listed_glyph_replaces_only_the_ones_it_has(self):
        small = fx.make_otf({0xE041: 'B', 0xE049: 'DPad'})
        _, rep = ogf.replace_glyphs(small)
        self.assertEqual(rep, [(0xE041, 'Circle')])

    def test_cross_is_knocked_out_of_the_plate_and_the_overlap_stays_a_hole(self):
        w = (0, 0, 1000, 1000)                        # plate 50..850; the cross crosses at (450, 450)
        m = ink(self.fnew, 'uniE040', *w)
        self.assertFalse(at(m, 450, 450, *w))
        self.assertTrue(at(m, 100, 450, *w) and at(m, 450, 100, *w) and at(m, 800, 800, *w))
        self.assertFalse(at(m, 20, 450, *w))          # outside the plate

    def test_circle_is_a_ring_knocked_out_of_the_plate(self):
        w = (0, 0, 1000, 1000)
        m = ink(self.fnew, 'uniE041', *w)
        row = [at(m, 450 + d, 450, *w) for d in range(0, 395, 5)]
        runs = [row[0]] + [b for a, b in zip(row, row[1:]) if a != b]
        self.assertEqual(runs, [True, False, True])   # plate, ring hole, plate

    def test_no_stroke_overlaps_left_in_the_outlines(self):
        # with overlapping same-winding strokes the non-zero and even-odd areas would differ
        w = (0, 0, 1000, 1000)
        for cp in FIXTURE_REPLACED:
            with self.subTest(cp=hex(cp)):
                nz, eo = masks(contours(self.fnew, f'uni{cp:04X}'), *w)
                self.assertTrue((nz == eo).all())

    def test_plate_is_reused_so_the_glyph_extent_is_kept(self):
        for cp in FIXTURE_REPLACED:
            name = f'uni{cp:04X}'
            self.assertEqual(bounds(self.fold, name), bounds(self.fnew, name))


@unittest.skipUnless(REAL.exists(), 'decoded External.otf not present')
class RealFont(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = REAL.read_bytes()
        cls.new, cls.replaced = ogf.replace_glyphs(cls.old)
        cls.fold, cls.fnew = font_of(cls.old), font_of(cls.new)

    def test_replaces_all_twelve_and_nothing_else(self):
        self.assertEqual([cp for cp, _ in self.replaced], ALL)
        want = {f'uni{cp:04X}' for cp in ALL}
        for name in self.fold.getGlyphOrder():
            same = outline(self.fold, name) == outline(self.fnew, name)
            self.assertEqual(same, name not in want, name)
        self.assertEqual(self.fold['hmtx'].metrics, self.fnew['hmtx'].metrics)

    def test_no_overlaps(self):
        for cp in ALL:
            polys = contours(self.fnew, f'uni{cp:04X}')
            xs = [x for p in polys for x, _ in p]
            ys = [y for p in polys for _, y in p]
            nz, eo = masks(polys, min(xs) - 5, min(ys) - 5, max(xs) + 5, max(ys) + 5, 400)
            self.assertLess((nz != eo).sum(), 0.002 * nz.size, hex(cp))

    def test_symbols_are_holes_in_the_plate(self):
        w = (0, 0, 640, 640)
        cross, circle = (ink(self.fnew, f'uni{cp:04X}', *w) for cp in (0xE040, 0xE041))
        self.assertFalse(at(cross, 320, 301, *w))     # the crossing of the Cross
        self.assertTrue(at(cross, 320, 60, *w))       # plate
        self.assertTrue(at(circle, 320, 301, *w))     # the middle of the Circle's ring is plate

    def test_writes_comparison_sheet(self):
        out = Path(os.environ.get('OOT_FONT_PREVIEW', REPO / 'scratch/font_preview.png'))
        out.parent.mkdir(parents=True, exist_ok=True)
        ogf.preview_sheet(self.old, self.new, [cp for cp, _ in self.replaced]).save(out)
        self.assertTrue(out.exists())
        out.with_name('font_size.txt').write_text(f'{len(self.old)} -> {len(self.new)}\n')
        ogf.preview_sheet(self.old, self.new, [0xE044, 0xE045, 0xE046, 0xE047], size=400).save(out.with_name(out.stem + '_shoulders.png'))
        ogf.preview_sheet(self.old, self.new, [0xE040, 0xE041, 0xE042, 0xE043, 0xE04B, 0xE04C], size=330).save(out.with_name(out.stem + '_discs.png'))
        ogf.preview_sheet(self.old, self.new, [0xE056, 0xE057], size=520).save(out.with_name(out.stem + '_sticks.png'))


if __name__ == '__main__':
    unittest.main()
