"""Tests for dm/tools/ps5_glyphs.py: original PS5 button glyphs in Fire Emblem Engage's prompt style."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))

import ps5_glyphs   # noqa: E402


def pixels(im):
    """RGBA tuples of an image (Image.getdata is deprecated in Pillow 13)."""
    raw = im.tobytes()
    return [tuple(raw[i:i + 4]) for i in range(0, len(raw), 4)]


class OutlineGlyph(unittest.TestCase):
    def test_outline_face_button_is_transparent_white_ink_at_requested_size(self):
        im = ps5_glyphs.render_glyph('A', 'outline', size=48)
        self.assertEqual(im.mode, 'RGBA')
        self.assertEqual(im.size, (48, 48))
        self.assertEqual(im.getpixel((0, 0))[3], 0)      # corner: transparent
        self.assertEqual(im.getpixel((12, 24))[3], 0)    # inside the plate: outline style has no fill
        self.assertGreater(max(im.getpixel((x, 24))[3] for x in (7, 8)), 0)   # plate outline, left edge
        ink = [p for p in pixels(im) if p[3] > 0]
        self.assertTrue(ink)
        self.assertTrue(all(p[:3] == (255, 255, 255) for p in ink))


ALL = ('A', 'B', 'X', 'Y', 'L', 'R', 'ZL', 'ZR', 'Plus', 'Minus', 'StickL', 'StickR', 'StickLPush', 'StickRPush')


class EveryGlyph(unittest.TestCase):
    def test_every_glyph_in_both_styles_has_ink_and_transparent_corners(self):
        for style in ('outline', 'filled'):
            for name in ALL:
                with self.subTest(style=style, name=name):
                    im = ps5_glyphs.render_glyph(name, style)
                    self.assertEqual(im.size, (48, 48))
                    self.assertEqual(im.getpixel((0, 0))[3], 0)
                    self.assertEqual(im.getpixel((47, 47))[3], 0)
                    white = [p for p in pixels(im) if p[3] == 255 and p[:3] == (255, 255, 255)]
                    self.assertGreater(len(white), 60)

    def test_glyphs_are_distinct(self):
        images = {n: ps5_glyphs.render_glyph(n, 'outline').tobytes() for n in ALL}
        self.assertEqual(len(set(images.values())), len(ALL))

    def test_output_is_deterministic(self):
        for name in ('B', 'ZR', 'StickL'):
            a = ps5_glyphs.render_glyph(name, 'filled')
            b = ps5_glyphs.render_glyph(name, 'filled')
            self.assertEqual(a.tobytes(), b.tobytes())

    def test_unchanged_prompts_and_bad_arguments_are_refused(self):
        with self.assertRaises(KeyError):
            ps5_glyphs.render_glyph('Up', 'outline')      # the D-pad stays the game's own
        with self.assertRaises(ValueError):
            ps5_glyphs.render_glyph('A', 'shiny')


class FilledGlyph(unittest.TestCase):
    def test_filled_has_translucent_black_plate_and_fading_halo(self):
        im = ps5_glyphs.render_glyph('A', 'filled')
        r, g, b, a = im.getpixel((12, 24))
        self.assertEqual((r, g, b), (0, 0, 0))
        self.assertTrue(118 <= a <= 134, a)               # Engage: alpha ~ 0.5 inside the plate
        halo = [im.getpixel((x, 24))[3] for x in range(0, 7)]
        self.assertEqual(halo, sorted(halo))               # grows towards the plate
        self.assertEqual(halo[0], 0)                       # clear at 7 px out
        self.assertGreater(halo[6], 90)                    # strong next to the stroke
        self.assertEqual(im.getpixel((4, 24))[:3], (0, 0, 0))

    def test_outline_has_no_black_anywhere(self):
        im = ps5_glyphs.render_glyph('ZL', 'outline')
        self.assertTrue(all(p[:3] == (255, 255, 255) for p in pixels(im) if p[3]))


class SpriteSizes(unittest.TestCase):
    def test_box_gives_trimmed_sprite_size(self):
        full = ps5_glyphs.render_glyph('L', 'outline')
        trim = ps5_glyphs.render_glyph('L', 'outline', box=(4, 6, 40, 36))   # Engage's trimmed Button/L
        self.assertEqual(trim.size, (40, 36))
        self.assertEqual(trim.tobytes(), full.crop((4, 6, 44, 42)).tobytes())

    def test_design_scales_with_requested_size(self):
        for size in (24, 96, 144):
            im = ps5_glyphs.render_glyph('A', 'outline', size=size)
            self.assertEqual(im.size, (size, size))
            xs = [x for x in range(size) if im.getpixel((x, size // 2))[3] > 32]
            self.assertAlmostEqual(xs[0] / size, 7 / 48, delta=0.03)   # plate edge stays at 7/48 of the cell

    def test_plate_matches_engage_extent(self):
        im = ps5_glyphs.render_glyph('A', 'outline')
        self.assertEqual(im.getchannel('A').point(lambda v: 255 if v > 100 else 0).getbbox(), (7, 7, 41, 41))
        lz = ps5_glyphs.render_glyph('L', 'outline')
        self.assertEqual(lz.getchannel('A').point(lambda v: 255 if v > 100 else 0).getbbox(), (7, 8, 42, 39))

    def test_shoulder_corners_follow_engages_measured_arcs(self):
        # x of the first inked pixel on each row, measured on Engage's own tmp_ZL / tmp_L crops (alpha > 128)
        measured = {'ZL': (6, [21, 18, 16, 14, 13, 12, 11, 10]),     # rows 6.. : the large ZL/ZR arc
                    'L': (8, [15, 12, 11, 10, 9, 8])}                # rows 8.. : the small L/R arc
        for name, (row0, xs) in measured.items():
            im = ps5_glyphs.render_glyph(name, 'outline')
            for i, want in enumerate(xs):
                got = next(x for x in range(48) if im.getpixel((x, row0 + i))[3] > 128)
                with self.subTest(name=name, row=row0 + i):
                    self.assertLessEqual(abs(got - want), 1)

    def test_r2_corner_is_the_mirror_of_l2(self):
        zl = ps5_glyphs.render_glyph('ZL', 'outline').getchannel('A')
        zr = ps5_glyphs.render_glyph('ZR', 'outline').getchannel('A')
        for y in range(6, 14):
            first = next(x for x in range(48) if zl.getpixel((x, y)) > 128)
            last = max(x for x in range(48) if zr.getpixel((x, y)) > 128)
            self.assertLessEqual(abs((first + last) - 48), 1, y)   # plate spans x 7..41: first + last = 48


if __name__ == '__main__':
    unittest.main()
