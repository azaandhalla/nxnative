"""Tests for dm/tools/oot_formats.py on the synthetic RomFS of oot_fixture.py (no game data).
Needs zstandard and fontTools (the Mac tool venv).
"""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_fixture as fx   # noqa: E402
import oot_formats as of   # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.fx = fx.build(self.tmp / 'RomFS')
        self.rom = of.RomFS(self.tmp / 'RomFS')
        self.dicts = of.load_dicts(self.rom.read(fx.PACK))


class RomFSTest(Case):
    def test_folder_and_image_read_the_same_bytes(self):
        import romfs_image
        romfs_image.pack(self.tmp / 'RomFS', self.tmp / 'RomFS.img')
        img = of.RomFS(self.tmp / 'RomFS.img')
        for rel, data in self.fx.files().items():
            self.assertEqual(img.read(rel), data, rel)
            self.assertEqual(self.rom.read(rel), data, rel)

    def test_missing_file(self):
        self.assertFalse(self.rom.exists('Font2/nope'))
        with self.assertRaises(FileNotFoundError): self.rom.read('Font2/nope')


class ZstdTest(Case):
    def test_pack_holds_both_dictionaries_by_id(self):
        self.assertEqual(sorted(self.dicts), [1, 3])
        self.assertEqual(self.dicts, self.fx.dicts)

    def test_frame_picks_dictionary_by_id(self):
        font = self.rom.read(fx.FONT)
        self.assertEqual(of.frame_dict_id(font), 1)
        self.assertEqual(of.frame_dict_id(self.rom.read(fx.BNTX)), 0)
        self.assertEqual(of.zs_decompress(font, self.dicts), self.fx.font_wrapped)
        self.assertEqual(of.zs_decompress(self.rom.read(fx.BNTX), self.dicts), self.fx.bntx)

    def test_recompress_round_trips_with_and_without_dictionary(self):
        for did in (1, 3, 0):
            z = of.zs_compress(self.fx.font_wrapped, self.dicts, did)
            self.assertEqual(of.frame_dict_id(z), did)
            self.assertEqual(of.zs_decompress(z, self.dicts), self.fx.font_wrapped)

    def test_compression_is_deterministic(self):
        self.assertEqual(of.zs_compress(self.fx.bntx, self.dicts), of.zs_compress(self.fx.bntx, self.dicts))

    def test_frame_with_unknown_dictionary_is_refused(self):
        with self.assertRaises(of.FormatError): of.zs_decompress(self.rom.read(fx.FONT), {})


class BfotfTest(Case):
    def test_unwrap_recovers_otf_header_and_key(self):
        w, otf = of.bfotf_unwrap(self.fx.font_wrapped)
        self.assertEqual(otf, self.fx.font_otf)
        self.assertEqual((w.magic, w.key), (fx.MAGIC, fx.KEY))
        self.assertEqual(otf[:4], b'OTTO')

    def test_rewrap_is_byte_identical(self):
        w, otf = of.bfotf_unwrap(self.fx.font_wrapped)
        self.assertEqual(of.bfotf_wrap(w, otf), self.fx.font_wrapped)

    def test_the_header_holds_the_otfs_length(self):
        # the real External font's header: 14,560 bytes of OTF
        self.assertEqual(int.from_bytes(bytes.fromhex('a601bde2'), 'big') ^ of.BFOTF_SIZE_MASK, 14_560)

    def test_rewrapping_a_longer_otf_gives_its_new_length(self):
        # the crash this guards against: the old length kept, the game read only that much of a grown font
        w, otf = of.bfotf_unwrap(self.fx.font_wrapped)
        grown = otf + bytes(2184)
        data = of.bfotf_wrap(w, grown)
        self.assertEqual(int.from_bytes(data[4:8], 'big') ^ of.BFOTF_SIZE_MASK, len(grown))
        self.assertEqual(of.bfotf_unwrap(data), (w, grown))

    def test_a_header_whose_length_disagrees_is_refused(self):
        bad = bytearray(self.fx.font_wrapped)
        bad[7] ^= 0x10
        with self.assertRaises(of.FormatError): of.bfotf_unwrap(bytes(bad))

    def test_wrapped_bytes_are_not_the_otf(self):
        self.assertNotEqual(self.fx.font_wrapped[8:], self.fx.font_otf)

    def test_garbage_is_refused(self):
        with self.assertRaises(of.FormatError): of.bfotf_unwrap(bytes(range(40)))


class BntxTest(Case):
    def tex(self):
        return {t['name']: t for t in of.bntx_textures(self.fx.bntx)}

    def test_table_lists_name_format_size_and_offset(self):
        t = self.tex()
        self.assertEqual(list(t), list(fx.TEXTURES))
        a = t['OcarinaButtonA_00']
        self.assertEqual((a['fmts'], a['w'], a['h'], a['bh'], a['off']), ('ASTC_4x4_SRGB', 24, 24, 1, self.fx.offsets['OcarinaButtonA_00']))
        self.assertEqual(a['size'], fx.swizzled_size(0x2d06, 24, 24, 1))
        self.assertEqual(t['KeyTexFontA_00']['fmts'], 'BC4_UNORM')

    def test_swizzle_matches_known_gob_addresses(self):
        # ActionCursorGlow_00: BC4 (8 bytes a block), 10 x 3 blocks, pitch 128, block height 1 GOB.
        t = self.tex()['ActionCursorGlow_00']
        linear = bytearray(10 * 3 * 8)
        want = {}                                   # (block x, block y) -> byte offset in the swizzled data
        for (bx, by), at in {(0, 0): 0, (0, 1): 16, (0, 2): 32, (2, 0): 64, (4, 0): 256, (8, 0): 512}.items():
            linear[(by * 10 + bx) * 8:(by * 10 + bx) * 8 + 8] = bytes([0xA0 + len(want)] * 8)
            want[(bx, by)] = (at, 0xA0 + len(want))
        out = of.bntx_write(bytes(self.fx.bntx), t, bytes(linear))
        for (at, tag) in want.values():
            self.assertEqual(out[t['off'] + at:t['off'] + at + 8], bytes([tag] * 8))

    def test_deswizzle_then_reswizzle_is_identity(self):
        for name, t in self.tex().items():
            lin = of.bntx_read(self.fx.bntx, t)
            self.assertEqual(bytes(of.bntx_write(self.fx.bntx, t, lin)), self.fx.bntx, name)

    def test_write_back_changes_only_that_texture(self):
        t = self.tex()['OcarinaButtonB_00']
        wb, hb = 6, 6
        new = bytes((i * 5 + 1) & 255 for i in range(wb * hb * 16))
        out = of.bntx_write(self.fx.bntx, t, new)
        self.assertEqual(of.bntx_read(out, t), new)
        self.assertEqual(len(out), len(self.fx.bntx))
        for n, other in self.tex().items():
            if n != t['name']: self.assertEqual(of.bntx_read(out, other), of.bntx_read(self.fx.bntx, other))
        diff = [i for i in range(len(out)) if out[i] != self.fx.bntx[i]]
        self.assertTrue(diff)
        self.assertTrue(t['off'] <= diff[0] and diff[-1] < t['off'] + t['size'])

    def test_wrong_length_is_refused(self):
        with self.assertRaises(of.FormatError): of.bntx_write(self.fx.bntx, self.tex()['KeyTexFontA_00'], b'\0' * 10)

    def test_not_a_bntx_is_refused(self):
        with self.assertRaises(of.FormatError): of.bntx_textures(b'XXXX' + bytes(64))


def r32(n): return (n + 31) & ~31


class RestblTest(Case):
    def setUp(self):
        super().setUp()
        self.raw = of.zs_decompress(self.rom.read(fx.TABLE), self.dicts)
        self.t = of.Restbl(self.raw)

    def test_unchanged_table_packs_identically(self):
        self.assertEqual(self.t.pack(), self.raw)

    def test_lookup_ignores_zs_suffix(self):
        self.assertEqual(self.t.get(fx.FONT), len(self.fx.font_wrapped) + 288)
        self.assertEqual(self.t.get(fx.FONT[:-3]), len(self.fx.font_wrapped) + 288)
        self.assertEqual(self.t.get('Collided/File.bin'), 77)
        self.assertIsNone(self.t.get('No/Such.bin'))

    def test_fit_keeps_the_entrys_overhead_over_the_rounded_size(self):
        n = len(self.fx.font_wrapped)
        overhead = n + 288 - r32(n)                       # what the fixture's entry has over the old file
        self.assertTrue(self.t.fit(fx.FONT, n, n + 1000))
        self.assertEqual(self.t.get(fx.FONT), r32(n + 1000) + overhead)

    def test_fit_changes_one_entry_only(self):
        old = of.Restbl(self.raw)
        n = len(self.fx.font_wrapped)
        self.assertTrue(self.t.fit(fx.FONT, n, n + 1000))
        new = self.t.pack()
        self.assertEqual(len(new), len(self.raw))
        diff = [i for i in range(len(new)) if new[i] != self.raw[i]]
        self.assertTrue(diff and diff[-1] - diff[0] < 4)
        again = of.Restbl(new)
        self.assertEqual(again.get(fx.FONT), self.t.get(fx.FONT))
        for p in (fx.BNTX, fx.OTHER, 'Collided/File.bin'): self.assertEqual(again.get(p), old.get(p))

    def test_fit_never_lowers_and_leaves_a_same_size_file_alone(self):
        n = len(self.fx.font_wrapped)
        self.assertFalse(self.t.fit(fx.FONT, n, 10))
        self.assertFalse(self.t.fit(fx.FONT, n, n))
        self.assertFalse(self.t.fit(fx.FONT, n, r32(n)))  # the same 32-byte size: the entry already holds it
        self.assertEqual(self.t.pack(), self.raw)

    def test_fit_on_the_real_font_numbers(self):
        # 1.1.1's External font: 14,568 bytes, entry 14,856 (14,592 + 264).  The PS5 font is 16,752 bytes; an
        # entry of the bare 16,752 made the game refuse the font and crash at boot; it needs 16,768 + 264.
        t = of.Restbl(fx.restbl({fx.FONT[:-3]: 14_856}, {}))
        self.assertTrue(t.fit(fx.FONT, 14_568, 16_752))
        self.assertEqual(t.get(fx.FONT), 17_032)

    def test_fitting_a_collision_entry(self):
        self.assertTrue(self.t.fit('Collided/File.bin', 40, 99))      # 77 = 64 + 13
        self.assertEqual(of.Restbl(self.t.pack()).get('Collided/File.bin'), 128 + 13)

    def test_unknown_path_raises(self):
        with self.assertRaises(KeyError): self.t.fit('No/Such.bin', 5, 6)

    def test_bad_table_is_refused(self):
        with self.assertRaises(of.FormatError): of.Restbl(self.raw[:-1])
        with self.assertRaises(of.FormatError): of.Restbl(b'RESTBX' + self.raw[6:])


class FixtureTest(Case):
    def test_fixture_font_is_a_cff_font_with_the_listed_glyphs(self):
        from fontTools.ttLib import TTFont
        import io
        f = TTFont(io.BytesIO(self.fx.font_otf))
        cmap = f.getBestCmap()
        self.assertEqual(sorted(cmap), sorted(fx.GLYPHS))
        self.assertIn('CFF ', f)

    def test_two_builds_are_identical(self):
        again = fx.build(self.tmp / 'again')
        self.assertEqual(again.files(), self.fx.files())

    def test_font_slack_is_288_bytes(self):
        self.assertEqual(self.fx.sizes[fx.FONT[:-3]] - len(self.fx.font_wrapped), 288)


if __name__ == '__main__':
    unittest.main()
