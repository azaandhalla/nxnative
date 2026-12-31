"""Tests for dm/tools/oot_glyph_layout.py: the PlayStation order of Ocarina of Time's action-command diamond, on the
synthetic `DoCommand_00.buil` of oot_fixture.py (the real file's pane table shape, names and Switch values; no game data).
Needs Pillow only for the preview (the Mac tool venv)."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_fixture as fx            # noqa: E402
import oot_formats as of            # noqa: E402
import oot_glyph_layout as gl       # noqa: E402

SWITCH = {'A': (80, 0), 'B': (0, -80), 'X': (0, 80), 'Y': (-80, 0)}      # right, bottom, top, left
PLAYSTATION = {'A': (0, -80), 'B': (80, 0), 'X': (-80, 0), 'Y': (0, 80)}  # bottom, right, left, top


def f(w: int) -> float:
    return struct.unpack('<f', struct.pack('<I', w))[0]


def pos(words, name):
    return f(words[name][7]), f(words[name][8])


class RelayoutTest(unittest.TestCase):
    def setUp(self):
        self.old = fx.docommand_buil()
        self.new = gl.relayout_docommand(self.old)
        self.ow, self.nw = fx.pane_words(self.old), fx.pane_words(self.new)

    def test_every_groups_slots_are_the_playstation_ones(self):
        for g, slots in gl.diamond(self.new).items():
            self.assertEqual(sorted(slots), ['A', 'B', 'X', 'Y'])
            for letter, p in slots.items():
                self.assertAlmostEqual(p[0], PLAYSTATION[letter][0], places=3, msg=f'{g}/{letter}')
                self.assertAlmostEqual(p[1], PLAYSTATION[letter][1], places=3, msg=f'{g}/{letter}')
        for g, slots in gl.diamond(self.old).items():      # the fixture really is the Switch layout
            for letter, p in slots.items():
                self.assertAlmostEqual(p[0], SWITCH[letter][0], places=3)
                self.assertAlmostEqual(p[1], SWITCH[letter][1], places=3)

    def test_only_transforms_flags_and_base_indices_change_and_the_file_keeps_its_length(self):
        self.assertEqual(len(self.new), len(self.old))
        self.assertEqual(self.old[:0x200], self.new[:0x200])            # header, name tables
        allowed = {gl.SX, gl.SY, gl.TX, gl.TY, gl.W, gl.H, gl.FLAGS, gl.REF1, gl.REF2}
        for name, ow in self.ow.items():
            for i, (a, b) in enumerate(zip(ow, self.nw[name])):
                if a != b: self.assertIn(i, allowed, f'{name} word {i}')
                if i in (gl.PARENT, 13) or i not in allowed: self.assertEqual(a, b, f'{name} word {i}')
        # the names, parents and the pane count are the same: only the records' words moved
        self.assertEqual(list(self.ow), list(self.nw))

    def test_the_highlighted_pill_leaves_the_new_slot_like_the_original_does_there(self):
        # bottom slot (now Cross) draws as B did, right slot (Circle) as A did, left (Square) as Y did, top (Triangle) as X did
        for new, old in (('A', 'B'), ('B', 'A'), ('X', 'Y'), ('Y', 'X')):
            for pat in gl.BTN_PARTS:
                n, o = pat.format(new), pat.format(old)
                for w in gl.BTN_WORDS:
                    self.assertEqual(self.nw[n][w], self.ow[o][w], f'{n} word {w} should be {o}\'s')
        # mirrored on the left: Square's pill windows are scaled -1 in x, Triangle's are not
        self.assertEqual(f(self.nw['W_BaseX_00'][gl.SX]), -1.0)
        self.assertEqual(f(self.nw['W_BaseY_00'][gl.SX]), 1.0)
        self.assertEqual(f(self.nw['W_BaseA_00'][gl.SX]), 1.0)

    def test_the_base_pictures_follow_the_highlight(self):
        for new, old in (('A', 'B'), ('B', 'A'), ('X', 'Y'), ('Y', 'X')):
            for w in gl.BASE_WORDS:
                self.assertEqual(self.nw[gl.BASES[new]][w], self.ow[gl.BASES[old]][w])
        # notch at the bottom for Cross: the unflipped B-type picture; Square's notch is on the left: the horizontally mirrored A-type
        self.assertEqual((f(self.nw['P_BaseA_00'][gl.SX]), f(self.nw['P_BaseA_00'][gl.SY])), (1.0, 1.0))
        self.assertEqual((f(self.nw['P_BaseX_00'][gl.SX]), f(self.nw['P_BaseX_00'][gl.SY])), (-1.0, 1.0))
        self.assertEqual((f(self.nw['P_BaseY_00'][gl.SX]), f(self.nw['P_BaseY_00'][gl.SY])), (1.0, -1.0))

    def test_output_is_deterministic(self):
        self.assertEqual(gl.relayout_docommand(self.old), self.new)

    def test_a_layout_already_changed_is_refused(self):
        with self.assertRaises(gl.LayoutError):
            gl.relayout_docommand(self.new)

    def test_a_moved_icon_is_refused(self):
        moved = fx.set_pane_word(self.old, 'P_X_00', gl.TY, struct.unpack('<I', struct.pack('<f', 79.0))[0])
        with self.assertRaises(gl.LayoutError) as c:
            gl.relayout_docommand(moved)
        self.assertIn('P_X_00', str(c.exception))

    def test_a_pair_that_differs_in_kind_is_refused(self):
        odd = fx.set_pane_word(self.old, 'W_BaseA_00', gl.FLAGS, 0x2555089)
        with self.assertRaises(gl.LayoutError):
            gl.relayout_docommand(odd)

    def test_a_missing_pane_is_refused(self):
        broken = bytearray(self.old)
        names_at, = struct.unpack_from('<Q', broken, 0x118)
        sp, = struct.unpack_from('<Q', broken, names_at + 8 * 9)       # rename the ninth pane
        broken[sp:sp + 2] = b'ZZ'
        with self.assertRaises(gl.LayoutError):
            gl.relayout_docommand(bytes(broken))

    def test_not_a_pane_table_is_refused(self):
        with self.assertRaises(gl.LayoutError):
            gl.relayout_docommand(bytes(0x400))


class ArchiveTest(unittest.TestCase):
    def test_every_copy_of_the_layout_is_redone_and_nothing_else_changes(self):
        blarc = fx.common_blarc()
        new, report = gl.replace_layouts(blarc)
        self.assertEqual(len(new), len(blarc))
        self.assertEqual(report, ['DoCommand_00.buil (4 copies)'])
        copies = of.sarc_members(new, gl.LAYOUT)
        self.assertEqual(len(copies), 4)
        want = gl.relayout_docommand(fx.docommand_buil())
        for off, size in copies:
            self.assertEqual(new[off:off + size], want)
        keep = bytearray(new)
        for off, size in copies: keep[off:off + size] = blarc[off:off + size]
        self.assertEqual(bytes(keep), blarc)        # outside the four copies, byte for byte

    def test_an_archive_without_the_layout_is_refused(self):
        with self.assertRaises(of.FormatError):
            gl.replace_layouts(fx.sarc({'Other_00.buil': b'x' * 40}))

    def test_a_copy_that_differs_is_refused_whole(self):
        buil = fx.docommand_buil()
        odd = fx.set_pane_word(buil, 'P_Y_00', gl.TX, 0)
        blarc = fx.sarc_dup([(gl.LAYOUT, buil), (gl.LAYOUT, odd)])
        with self.assertRaises(gl.LayoutError):
            gl.replace_layouts(blarc)

    def test_preview_sheet_is_written(self):
        old = fx.docommand_buil()
        with tempfile.TemporaryDirectory() as t:
            gl.preview_sheet(old, gl.relayout_docommand(old), Path(t) / 'p.png')
            self.assertGreater((Path(t) / 'p.png').stat().st_size, 100)


if __name__ == '__main__':
    unittest.main()
