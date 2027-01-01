"""Tests for dm/tools/oot_checklist_assets.py (the pack-time icons and font of the Ocarina of Time checklist), run through its main() on the
synthetic RomFS of oot_fixture.py and a synthetic profile folder (no game data, no real clones).  Needs numpy, Pillow, texture2ddecoder,
fontTools and zstandard (the Mac tool venv).
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_checklist_assets as oca          # noqa: E402
import oot_fixture as fx                    # noqa: E402

TABLE = (
    '# a table\n'
    '#category\tHeart Pieces\n'
    '#category\tGold Skulltulas\n'
    '#category\tSilver Rupees\n'
    '#category\tCompasses\n'
    '#scene\tKakMain\tKakariko Village\n'
    'a\tKakariko Village\tGold Skulltulas\tGS\tcollected 1\n'
    'b\tKakariko Village\tHeart Pieces\tHP\tcollected 2\n'
    'c\tKakariko Village\tSilver Rupees\tSR\tcollected 3\n'
    'd\tKakariko Village\tCompasses\tCompass\tcollected 4\n'
    'e\tKakariko Village\tGold Skulltulas\tGS 2\tcollected 5\n')


def png(color, size=(10, 6)) -> bytes:
    b = io.BytesIO()
    Image.new('RGBA', size, color).save(b, 'PNG')
    return b.getvalue()


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()} if root.exists() else {}


class AssetsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.romfs, self.profile, self.out = self.tmp / 'RomFS', self.tmp / 'profile', self.tmp / 'out'
        self.fx = fx.build(self.romfs)
        self.profile.mkdir()
        (self.profile / 'checklist.tsv').write_text(TABLE, encoding='utf-8')
        (self.profile / 'checklist_NOTICES.txt').write_text('notices\n', encoding='utf-8')
        self.community = self.profile / 'checklist_icons'
        self.community.mkdir()
        self.silver = png((200, 200, 220, 255))
        (self.community / 'silver_rupees.png').write_bytes(self.silver)
        self.write_sources({'Silver Rupees': ('silver_rupees.png', hashlib.sha256(self.silver).hexdigest(), 'icons/silver.png')})
        files = fx.PACK, fx.FONT, fx.BNTX
        self.spec = oca.Build(name='fixture', hashes={rel: hashlib.sha256((self.romfs / rel).read_bytes()).hexdigest() for rel in files},
                              textures={'Gold Skulltulas': 'OcarinaButtonA_00', 'Heart Pieces': 'OcarinaButtonB_00'},
                              fonts={'font.otf': fx.FONT, 'font_medium.otf': fx.FONT})

    def write_sources(self, rows):
        lines = ['# category\tfile\tsha256\tsource path']
        lines += [f'{c}\t{f}\t{h}\t{p}' for c, (f, h, p) in rows.items()]
        (self.community / 'checklist_icons.tsv').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    def go(self, spec=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = oca.main(['--romfs', str(self.romfs), '--profile', str(self.profile), '--out', str(self.out)], build=spec or self.spec)
        return code, out.getvalue(), err.getvalue()

    def sources(self):
        return {r[0]: r[1:] for r in (l.split('\t') for l in (self.out / 'icons.tsv').read_text().splitlines() if l and not l.startswith('#'))}

    def test_a_category_the_game_has_a_texture_for_gets_that_icon_as_a_square_png(self):
        code, out, err = self.go()
        self.assertEqual((code, err), (0, ''), out)
        im = Image.open(self.out / 'icons/gold_skulltulas.png')
        self.assertEqual(im.format, 'PNG')
        self.assertEqual(im.mode, 'RGBA')
        self.assertEqual(im.size[0], im.size[1])
        self.assertEqual(self.sources()['Gold Skulltulas'], ['game', 'icons/gold_skulltulas.png', 'OcarinaButtonA_00'])
        self.assertIn('icon Gold Skulltulas: game OcarinaButtonA_00', out)

    def item_icon(self, file_name: str, texture: str) -> oca.Build:
        """The fixture build with Compasses drawn from the item icon file_name (one texture, named texture) of UI/Tex/Icon."""
        rel = f'{oca.ICONS}{file_name}.bntx.zs'
        bn, _ = fx.bntx({texture: (0x2d06, 24, 24, 1)}, seed=7)
        (self.romfs / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.romfs / rel).write_bytes(fx.zs(bn))
        return dataclasses.replace(self.spec, hashes={**self.spec.hashes, rel: hashlib.sha256((self.romfs / rel).read_bytes()).hexdigest()},
                                   item_icons={'Compasses': file_name})

    def test_a_category_the_common_bntx_lacks_takes_its_item_icon(self):
        code, out, err = self.go(self.item_icon('Item_Dungeon_Compass', 'Item_Dungeon_Compass'))
        self.assertEqual((code, err), (0, ''), out)
        im = Image.open(self.out / 'icons/compasses.png')
        self.assertEqual((im.mode, im.size[0]), ('RGBA', im.size[1]))
        self.assertEqual(self.sources()['Compasses'], ['game', 'icons/compasses.png', 'Item_Dungeon_Compass'])
        self.assertIn('icon Compasses: game Item_Dungeon_Compass', out)

    def test_an_item_icon_file_whose_texture_is_not_its_name_is_an_error_and_nothing_is_written(self):
        code, out, err = self.go(self.item_icon('Item_Dungeon_Compass', 'Item_Dungeon_Map'))
        self.assertEqual(code, 1)
        self.assertIn('Item_Dungeon_Compass', err)
        self.assertEqual(tree(self.out), {})

    def test_an_item_icon_without_a_recorded_hash_is_an_error(self):
        spec = dataclasses.replace(self.spec, item_icons={'Compasses': 'Item_Dungeon_Compass'})
        code, out, err = self.go(spec)
        self.assertEqual(code, 1)
        self.assertIn('no SHA-256', err)

    def test_the_flat_style_keeps_a_few_flat_colours_inside_an_outline_of_the_map_icons_darkest_colour(self):
        import numpy as np
        ref = np.zeros((20, 20, 4), np.uint8)
        ref[..., 3] = 255
        ref[:4, :, :3] = (90, 30, 10)                 # the darkest fifth: the outline colour
        ref[4:, :, :3] = (230, 140, 50)
        outline = oca.outline_colour(ref)
        self.assertEqual(outline, (90, 30, 10))
        item = np.zeros((96, 96, 4), np.uint8)
        yy, xx = np.mgrid[:96, :96]
        disc = (yy - 48) ** 2 + (xx - 48) ** 2 < 30 ** 2
        item[..., 0], item[..., 1], item[..., 2] = xx * 2, yy * 2, 255 - xx      # a smooth gradient: many colours
        item[..., 3] = np.where(disc, 255, 0)
        out = oca.flat_style(item, outline)
        self.assertEqual(set(np.unique(out[..., 3])), {0, 255})
        inside = {tuple(c) for c in out[disc][:, :3]}
        self.assertLessEqual(len(inside), oca.FLAT_COLOURS)
        ring = (out[..., 3] == 255) & ~disc
        self.assertTrue(ring.any())
        self.assertEqual({tuple(c) for c in out[ring][:, :3]}, {outline})

    def test_a_category_without_a_game_texture_takes_the_community_icon(self):
        code, out, err = self.go()
        self.assertEqual(code, 0, err)
        im = Image.open(self.out / 'icons/silver_rupees.png')
        self.assertEqual(im.size[0], im.size[1])
        self.assertEqual(im.getpixel((im.size[0] // 2, im.size[1] // 2)), (200, 200, 220, 255))      # the picture, centred in the square
        self.assertEqual(self.sources()['Silver Rupees'], ['heros-chronicle', 'icons/silver_rupees.png', 'icons/silver.png'])
        self.assertIn('icon Silver Rupees: heros-chronicle icons/silver.png', out)

    def test_a_category_with_no_icon_at_all_is_text_only(self):
        code, out, err = self.go()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sources()['Compasses'], ['text', '', ''])
        self.assertFalse((self.out / 'icons/compasses.png').exists())
        self.assertIn('icon Compasses: text', out)

    def test_every_category_is_listed_in_table_order_and_the_game_wins_over_the_community(self):
        self.write_sources({'Silver Rupees': ('silver_rupees.png', hashlib.sha256(self.silver).hexdigest(), 'icons/silver.png'),
                            'Gold Skulltulas': ('silver_rupees.png', hashlib.sha256(self.silver).hexdigest(), 'icons/silver.png')})
        self.go()
        self.assertEqual(list(self.sources()), ['Heart Pieces', 'Gold Skulltulas', 'Silver Rupees', 'Compasses'])
        self.assertEqual(self.sources()['Gold Skulltulas'][0], 'game')

    def test_categories_without_category_rows_follow_the_entries(self):
        (self.profile / 'checklist.tsv').write_text(''.join(l for l in TABLE.splitlines(True) if not l.startswith('#category')), encoding='utf-8')
        self.go()
        self.assertEqual(list(self.sources()), ['Gold Skulltulas', 'Heart Pieces', 'Silver Rupees', 'Compasses'])

    def test_a_community_icon_that_is_not_the_recorded_file_is_not_used(self):
        (self.community / 'silver_rupees.png').write_bytes(png((1, 2, 3, 255)))
        code, out, err = self.go()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sources()['Silver Rupees'][0], 'text')
        self.assertIn('[RED]', out + err)

    def test_the_two_fonts_are_the_games_unwrapped_otf(self):
        code, out, err = self.go()
        self.assertEqual(code, 0, err)
        for name in ('font.otf', 'font_medium.otf'):
            self.assertEqual((self.out / name).read_bytes(), self.fx.font_otf)
        self.assertEqual((self.out / 'font.otf').read_bytes()[:4], b'OTTO')

    def test_the_table_and_notices_are_carried_beside_them(self):
        self.go()
        self.assertEqual((self.out / 'checklist.tsv').read_text(), TABLE)
        self.assertEqual((self.out / 'checklist_NOTICES.txt').read_text(), 'notices\n')

    def test_another_game_build_gets_no_game_icons_or_font_but_the_community_icons_and_the_table(self):
        spec = dataclasses.replace(self.spec, hashes={**self.spec.hashes, fx.BNTX: '0' * 64})
        code, out, err = self.go(spec)
        self.assertEqual(code, 0, err)
        self.assertIn('[RED]', out + err)
        self.assertEqual({k: v[0] for k, v in self.sources().items()}, {'Heart Pieces': 'text', 'Gold Skulltulas': 'text', 'Silver Rupees': 'heros-chronicle', 'Compasses': 'text'})
        self.assertFalse((self.out / 'font.otf').exists())
        self.assertTrue((self.out / 'checklist.tsv').is_file())

    def test_a_profile_without_a_table_writes_nothing(self):
        (self.profile / 'checklist.tsv').unlink()
        code, out, err = self.go()
        self.assertEqual(code, 0, err)
        self.assertEqual(tree(self.out), {})

    def test_a_texture_the_build_names_but_the_bntx_lacks_is_an_error_and_nothing_is_written(self):
        spec = dataclasses.replace(self.spec, textures={**self.spec.textures, 'Compasses': 'NoSuchTexture_00'})
        code, out, err = self.go(spec)
        self.assertEqual(code, 1)
        self.assertIn('NoSuchTexture_00', err)
        self.assertEqual(tree(self.out), {})

    def test_the_output_is_deterministic_and_a_second_run_replaces_stale_files(self):
        self.go()
        first = tree(self.out)
        (self.out / 'icons/stale.png').write_bytes(b'x')
        self.go()
        self.assertEqual(tree(self.out), first)


if __name__ == '__main__':
    unittest.main()
