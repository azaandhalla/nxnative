"""Tests for dm/tools/oot_ps5_glyphs.py (the Ocarina of Time PS5 prompt mod builder), run through its main() on
the synthetic RomFS of oot_fixture.py with a fake astcenc (no game data, no real encoder).  Needs fontTools,
numpy, Pillow, texture2ddecoder and zstandard (the Mac tool venv).
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import io
from pathlib import Path
import stat
import sys
import tempfile
import unittest

from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_fixture as fx                    # noqa: E402
import oot_formats as of                    # noqa: E402
import oot_ps5_glyphs as opg                # noqa: E402
from test_oot_glyph_textures import FAKE, FAKE_PY   # noqa: E402

GLYPHS = {0xE040: 'Cross', 0xE041: 'Circle', 0xE044: 'L1', 0xE04B: 'Options'}
TEXTURES = ('OcarinaButtonA_00', 'OcarinaButtonB_00', 'KeyTexFontA_00')
INPUTS = (fx.PACK, fx.FONT, fx.BNTX, fx.BLARC, fx.TABLE)


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()} if root.exists() else {}


def outline(otf: bytes, cp: int):
    f = TTFont(io.BytesIO(otf))
    pen = RecordingPen()
    f.getGlyphSet()[f.getBestCmap()[cp]].draw(pen)
    return pen.value


def make_build(root: Path) -> opg.Build:
    return opg.Build(name='fixture', hashes={rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in INPUTS},
                     glyphs=GLYPHS, textures=TEXTURES)


class ModBuilderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        script = self.tmp / 'fake_astc.py'
        script.write_text(FAKE_PY)
        self.enc = self.tmp / 'astcenc'
        self.enc.write_text(FAKE.format(py=sys.executable, script=script))
        self.enc.chmod(self.enc.stat().st_mode | stat.S_IXUSR)
        self.romfs = self.tmp / 'RomFS'
        self.out = self.tmp / 'out'
        self.build()

    def build(self, **kw):
        self.fx = fx.build(self.romfs, **kw)
        self.spec = make_build(self.romfs)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = opg.main([str(a) for a in argv], build=self.spec)
        return code, out.getvalue(), err.getvalue()

    def go(self, out=None, *extra):
        return self.run_main('--romfs', self.romfs, '--out', out or self.out, '--astcenc', self.enc, *extra)

    def decoded(self, rel, root=None):
        d = of.load_dicts((self.romfs / fx.PACK).read_bytes())
        return of.zs_decompress(((root or self.out) / rel).read_bytes(), d)

    def test_listed_glyphs_and_textures_change_and_nothing_else(self):
        code, out, err = self.go()
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(sorted(tree(self.out)), sorted([fx.FONT, fx.BNTX, fx.BLARC, fx.TABLE]))   # same paths as the RomFS; the font grew
        _, otf = of.bfotf_unwrap(self.decoded(fx.FONT))
        for cp in GLYPHS:
            self.assertNotEqual(outline(otf, cp), outline(self.fx.font_otf, cp), hex(cp))
        self.assertEqual(outline(otf, 0xE049), outline(self.fx.font_otf, 0xE049))   # the D-pad
        new = self.decoded(fx.BNTX)
        self.assertEqual(len(new), len(self.fx.bntx))
        covered = bytearray(len(new))
        for t in of.bntx_textures(self.fx.bntx):
            a, b = t['off'], t['off'] + t['size']
            self.assertEqual(new[a:b] == self.fx.bntx[a:b], t['name'] not in TEXTURES, t['name'])
            covered[a:b] = b'\1' * t['size']
        outside = [i for i in range(len(new)) if not covered[i] and new[i] != self.fx.bntx[i]]
        self.assertEqual(outside, [])

    def test_report_lists_every_replacement(self):
        code, out, _ = self.go()
        self.assertEqual(code, 0)
        for cp, label in GLYPHS.items():
            self.assertIn(f'glyph U+{cp:04X} {label}', out)
        for n in TEXTURES:
            self.assertIn(f'texture {n}', out)
        self.assertIn('size table: written', out)
        self.assertIn('relaid out the action HUD diamond: DoCommand_00.buil (4 copies)', out)

    def test_size_table_raises_only_the_font_entry_keeping_its_overhead(self):
        code, out, _ = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(tree(self.out)), sorted([fx.FONT, fx.BNTX, fx.BLARC, fx.TABLE]))
        font = self.decoded(fx.FONT)
        old, new = of.Restbl(self.fx.table), of.Restbl(self.decoded(fx.TABLE))
        self.assertGreater(len(font), len(self.fx.font_wrapped))
        r32 = lambda n: (n + 31) & ~31
        n = len(self.fx.font_wrapped)
        self.assertEqual(new.get(fx.FONT), r32(len(font)) + old.get(fx.FONT) - r32(n))
        self.assertEqual(new.name_len, old.name_len)
        self.assertEqual(len(old.crc) + len(old.names), len(new.crc) + len(new.names))
        diff = [(a, b) for a, b in zip(old.crc + old.names, new.crc + new.names) if a != b]
        self.assertEqual(len(diff), 1)       # the font's; the blarc keeps its size, so its entry is not touched
        self.assertIn(f'raised {fx.FONT[:-3]}', out)
        self.assertEqual(new.get(fx.BLARC), old.get(fx.BLARC))

    def test_checksum_mismatch_refuses_and_writes_nothing(self):
        for rel in INPUTS:
            p = self.romfs / rel
            good = p.read_bytes()
            p.write_bytes(good + b'\0')
            code, _, err = self.go()
            self.assertNotEqual(code, 0, rel)
            self.assertIn(rel, err)
            self.assertEqual(tree(self.out), {}, rel)
            p.write_bytes(good)

    def test_missing_input_file_refuses(self):
        (self.romfs / fx.TABLE).unlink()
        code, _, err = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn(fx.TABLE, err)
        self.assertEqual(tree(self.out), {})

    def test_a_glyph_the_font_lacks_fails_closed(self):
        self.spec = dataclasses.replace(self.spec, glyphs={**GLYPHS, 0xE042: 'Square'})
        code, _, err = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn('E042', err)
        self.assertEqual(tree(self.out), {})

    def test_a_texture_the_bntx_lacks_fails_closed(self):
        self.spec = dataclasses.replace(self.spec, textures=TEXTURES + ('OcarinaButtonX_00',))
        code, _, err = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn('OcarinaButtonX_00', err)
        self.assertEqual(tree(self.out), {})

    def test_a_size_table_without_the_font_entry_fails_closed(self):
        sizes = dict(self.fx.sizes)
        del sizes[fx.FONT[:-3]]
        (self.romfs / fx.TABLE).write_bytes(fx.zs(fx.restbl(sizes)))
        self.spec = make_build(self.romfs)       # the table is a checked input: re-record its hash
        code, _, err = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn('size table', err)
        self.assertEqual(tree(self.out), {})

    def test_a_size_table_without_the_blarc_entry_fails_closed(self):
        sizes = dict(self.fx.sizes)
        del sizes[fx.BLARC[:-3]]
        (self.romfs / fx.TABLE).write_bytes(fx.zs(fx.restbl(sizes)))
        self.spec = make_build(self.romfs)
        code, _, err = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn(fx.BLARC, err)
        self.assertEqual(tree(self.out), {})

    def test_the_action_diamond_is_in_playstation_order_in_the_output(self):
        code, out, err = self.go()
        self.assertEqual((code, err), (0, ''), out)
        new = self.decoded(fx.BLARC)
        self.assertEqual(len(new), len(self.fx.blarc))
        copies = of.sarc_members(new, opg.glyph_layout.LAYOUT)
        self.assertEqual(len(copies), 4)
        want = opg.glyph_layout.relayout_docommand(fx.docommand_buil())
        for off, size in copies:
            self.assertEqual(new[off:off + size], want)
        for g, slots in opg.glyph_layout.diamond(want).items():       # Cross bottom, Circle right, Square left, Triangle top
            for letter, p in slots.items():
                self.assertEqual((round(p[0]), round(p[1])), {'A': (0, -80), 'B': (80, 0), 'X': (-80, 0), 'Y': (0, 80)}[letter])

    def test_a_layout_that_is_not_the_switch_one_fails_closed(self):
        blarc = fx.common_blarc(fx.set_pane_word(fx.docommand_buil(), 'N_BtnA_00', 7, 0))
        (self.romfs / fx.BLARC).write_bytes(fx.zs(blarc, 1))
        self.spec = make_build(self.romfs)
        code, _, err = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn('N_BtnA_00', err)
        self.assertEqual(tree(self.out), {})

    def test_without_the_layout_pass_the_blarc_is_not_read_or_written(self):
        self.spec = dataclasses.replace(self.spec, relayout=False)
        (self.romfs / fx.BLARC).unlink()
        code, out, err = self.go()
        self.assertEqual((code, err), (0, ''), out)
        self.assertNotIn(fx.BLARC, tree(self.out))

    def test_missing_encoder_is_a_clear_error_and_writes_nothing(self):
        code, _, err = self.run_main('--romfs', self.romfs, '--out', self.out, '--astcenc', self.tmp / 'nope')
        self.assertNotEqual(code, 0)
        self.assertIn('astcenc', err)
        self.assertIn('github.com/ARM-software/astc-encoder/releases', err)
        self.assertEqual(tree(self.out), {})

    def test_two_runs_give_identical_output(self):
        self.assertEqual(self.go(self.tmp / 'a')[0], 0)
        self.assertEqual(self.go(self.tmp / 'b')[0], 0)
        self.assertEqual(tree(self.tmp / 'a'), tree(self.tmp / 'b'))
        self.assertTrue(tree(self.tmp / 'a'))

    def test_a_stale_size_table_from_an_earlier_run_is_replaced(self):
        (self.out / fx.TABLE).parent.mkdir(parents=True)
        (self.out / fx.TABLE).write_bytes(b'stale')
        self.assertEqual(self.go()[0], 0)
        self.assertIsNotNone(of.Restbl(self.decoded(fx.TABLE)).get(fx.FONT))

    def test_preview_folder_gets_pngs(self):
        # BC4 masks only: the fake encoder's blocks are not valid ASTC, which the preview's decoder cannot read
        masks = {n: v for n, v in fx.TEXTURES.items() if v[0] == 0x1d01}
        self.build(textures=masks)
        self.spec = dataclasses.replace(self.spec, textures=('KeyTexFontA_00',))
        prev = self.tmp / 'prev'
        code, _, _ = self.go(None, '--preview', prev)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.name for p in prev.iterdir()), ['action_hud_layout.png', 'font_preview.png', 'textures.png'])

    def test_a_preview_that_fails_leaves_no_overlay(self):
        blocked = self.tmp / 'prev'
        blocked.write_text('a file where the preview folder should go')
        code, _, err = self.go(None, '--preview', blocked)
        self.assertNotEqual(code, 0)
        self.assertIn('prev', err)
        self.assertEqual(tree(self.out), {})

    def test_a_preview_renderer_that_raises_leaves_no_overlay(self):
        def boom(*a, **k):
            raise RuntimeError('preview failed')
        saved = opg.glyph_font.preview_sheet
        opg.glyph_font.preview_sheet = boom
        self.addCleanup(setattr, opg.glyph_font, 'preview_sheet', saved)
        with self.assertRaises(RuntimeError):
            self.go(None, '--preview', self.tmp / 'prev')
        self.assertEqual(tree(self.out), {})

    def test_the_shipped_build_table_is_complete(self):
        b = opg.BUILD
        self.assertEqual(sorted(b.hashes), sorted(INPUTS))
        self.assertTrue(all(len(h) == 64 for h in b.hashes.values()))
        self.assertEqual(sorted(b.glyphs), sorted(opg.glyph_font.GLYPH_LABELS))
        self.assertEqual(len(b.textures), 10)


if __name__ == '__main__':
    unittest.main()
