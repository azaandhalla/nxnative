"""Tests for the geometry layer of dm/tools/ps5_glyphs.py: symbol paths shared by Engage's raster
renderer and other mods (Ocarina of Time turns them into font outlines and texture art)."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import unittest

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))

import ps5_glyphs   # noqa: E402

LABELS = ('Cross', 'Circle', 'Square', 'Triangle', 'L1', 'R1', 'L2', 'R2', 'L3', 'R3', 'Options', 'Create')

# Output of render_glyph before the geometry layer existed (first 16 hex digits of SHA-256 of the
# RGBA bytes, Pillow on the Mac): Engage's rasters must stay byte-identical.
GOLDEN = """
outline A 48 68a2e6d4e9ceff8e
outline A 96 d9bb33ce0b788aaa
outline B 48 d31993108f29d6d5
outline B 96 104d0a6a4e8ac181
outline X 48 e1705cf4e4783c30
outline X 96 e701f161264233a3
outline Y 48 96833d3a57eb7e8d
outline Y 96 09d1564e6278a7cd
outline L 48 f361cb930ae6c83a
outline L 96 31ded13a066fa049
outline R 48 8926a0fc37311b1f
outline R 96 31d0a83214de3011
outline ZL 48 3eea95cb7cda5e55
outline ZL 96 2b1cef2001382f56
outline ZR 48 7c2dd856e87e140d
outline ZR 96 cea41aa13eb6f9f1
outline Plus 48 8d04cc604827feab
outline Plus 96 91210512a18053fb
outline Minus 48 38cbb353437166e8
outline Minus 96 f2b490160b025d80
outline StickL 48 35a13010c108da8b
outline StickL 96 68ff655f3d948e03
outline StickR 48 e9fc4758187fa02d
outline StickR 96 79d76e506454b82b
outline StickLPush 48 a85d38694495551d
outline StickLPush 96 55d6ff007ee7d4e2
outline StickRPush 48 10213facda152f0b
outline StickRPush 96 a07f4da3e4d6b1a5
filled A 48 eb4283fd69d77392
filled A 96 9f137a0e7479e2ae
filled B 48 1a66e6b39edd7b41
filled B 96 1363e57f3b017f78
filled X 48 cd84c2752602150a
filled X 96 5ed55febe0f4551f
filled Y 48 ec02fdbfc5dd83d0
filled Y 96 09f6bb4bcbbaaedc
filled L 48 aa59a3b5f5217f8e
filled L 96 2cccceb8f68ebd24
filled R 48 55ca60120eb2ebad
filled R 96 a42db2ef69226e8b
filled ZL 48 32bcc40bdd143943
filled ZL 96 c94ad1706847fdb4
filled ZR 48 775f489901023e33
filled ZR 96 fe19412bf3226b19
filled Plus 48 e0e1df2764e56b30
filled Plus 96 60d539b4c0badd1c
filled Minus 48 317c99bcf6e406ad
filled Minus 96 da6a0666ecb297f0
filled StickL 48 dd1a6e68f8e3f15a
filled StickL 96 f84d876901501285
filled StickR 48 17b95c2805fc8bf5
filled StickR 96 7607fbf2c446113a
filled StickLPush 48 82bc2fadf5892c49
filled StickLPush 96 440a5bad40ff7183
filled StickRPush 48 b7c1d937cfd6f370
filled StickRPush 96 0626bf1a962e5c2e
"""


def winding_mask(paths, n, ss=4):
    """Rasterise closed contours (unit coordinates) with the non-zero rule: n x n float coverage."""
    m = n * ss
    c = (np.arange(m) + 0.5) / m
    px, py = np.meshgrid(c, c)
    wind = np.zeros((m, m), dtype=int)
    for poly in paths:
        for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
            if y0 == y1:
                continue
            t = (py - y0) / (y1 - y0)
            cross = (t >= 0) & (t < 1) & (px < x0 + t * (x1 - x0))   # ray to +x crosses this edge
            wind += np.where(cross, 1 if y1 > y0 else -1, 0)
    return (wind != 0).reshape(n, ss, n, ss).mean(axis=(1, 3))


def region(label, n):
    """Symbol area of the cell: inside the plate outline, in 48-cell units, as a boolean mask."""
    ys, xs = (np.arange(n) + 0.5) * 48 / n, (np.arange(n) + 0.5) * 48 / n
    X, Y = np.meshgrid(xs, ys)
    if label in ('L1', 'R1', 'L2', 'R2'):
        return (X > 10) & (X < 39) & (Y > 11) & (Y < 36)
    return (X - 24) ** 2 + (Y - 24) ** 2 < 13 ** 2


class SymbolPaths(unittest.TestCase):
    def test_every_symbol_has_closed_paths_inside_the_unit_cell(self):
        self.assertEqual(tuple(ps5_glyphs.SYMBOL_LABELS), LABELS)
        for label in LABELS:
            with self.subTest(label=label):
                paths = ps5_glyphs.symbol_paths(label)
                self.assertTrue(paths)
                for poly in paths:
                    self.assertGreaterEqual(len(poly), 3)
                    for x, y in poly:
                        self.assertTrue(0 <= x <= 1 and 0 <= y <= 1, (x, y))

    def test_fill_rule_is_stated(self):
        self.assertEqual(ps5_glyphs.FILL_RULE, 'nonzero')

    def test_paths_are_deterministic_and_fresh_each_call(self):
        for label in LABELS:
            a, b = ps5_glyphs.symbol_paths(label), ps5_glyphs.symbol_paths(label)
            self.assertEqual(a, b)
            a[0].append((9.0, 9.0))
            self.assertNotEqual(a, ps5_glyphs.symbol_paths(label))

    def test_unknown_label_is_refused(self):
        with self.assertRaises(KeyError):
            ps5_glyphs.symbol_paths('Up')

    def test_stroke_argument_makes_every_symbol_heavier_and_the_default_unchanged(self):
        for label in LABELS:
            with self.subTest(label=label):
                default = ps5_glyphs.symbol_paths(label)
                self.assertEqual(default, ps5_glyphs.symbol_paths(label, None))
                self.assertEqual(default, ps5_glyphs.symbol_paths(label, ps5_glyphs.STYLE['stroke']))
                heavy = ps5_glyphs.symbol_paths(label, 3.0)
                ink = lambda paths: winding_mask(paths, 192).sum()
                self.assertGreater(ink(heavy), 1.25 * ink(default))

    def test_symbol_ops_spell_out_every_width_and_follow_the_stroke_argument(self):
        for label in LABELS:
            with self.subTest(label=label):
                for op in ps5_glyphs.symbol_ops(label):
                    self.assertIn(op[0], ('line', 'ring'))
                    self.assertTrue(op[2] > 0 if op[0] == 'line' else op[4] > 0)
                widths = {op[2] for op in ps5_glyphs.symbol_ops(label, 3.0) if op[0] == 'line'}
                self.assertTrue(all(min(abs(w - 3.0), abs(w - 3.6)) < 1e-9 for w in widths))   # the Cross's bars are 1.2 x
        self.assertEqual(ps5_glyphs.symbol_ops('Circle')[0], ('ring', 24, 24, 7.6, ps5_glyphs.STYLE['stroke']))

    def test_circle_symbol_is_a_ring(self):
        m = winding_mask(ps5_glyphs.symbol_paths('Circle'), 96)
        self.assertEqual(m[48, 48], 0)            # hole in the middle
        self.assertEqual(m[48, 48 + 12:48 + 15].min(), 1.0)   # ring spans r 5.6..7.6 cells = 11.2..15.2 px

    def test_rasterised_paths_match_the_renderers_symbol_ink(self):
        sprite = {v: k for k, v in ps5_glyphs.GLYPH_LABELS.items()}
        n = 96
        for label in LABELS:
            with self.subTest(label=label):
                ink = np.frombuffer(ps5_glyphs.render_glyph(sprite[label], 'outline', n).tobytes(),
                                    dtype=np.uint8).reshape(n, n, 4)[:, :, 3] / 255.0
                mine = winding_mask(ps5_glyphs.symbol_paths(label), n)
                r = region(label, n)
                a, b = ink[r], mine[r]
                self.assertGreater(a.sum(), 50)
                # Pillow draws shapes ~1/8 supersample px fat, a few percent of a 2 px stroke; a wrong shape is far off
                self.assertLess(np.abs(a - b).sum() / a.sum(), 0.2)


class EngageRasterUnchanged(unittest.TestCase):
    def test_render_glyph_is_byte_identical_to_before_the_geometry_layer(self):
        for line in GOLDEN.split('\n'):
            if not line:
                continue
            style, name, size, digest = line.split()
            with self.subTest(style=style, name=name, size=size):
                im = ps5_glyphs.render_glyph(name, style, int(size))
                self.assertEqual(hashlib.sha256(im.tobytes()).hexdigest()[:16], digest)


if __name__ == '__main__':
    unittest.main()
