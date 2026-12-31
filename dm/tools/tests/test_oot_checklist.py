"""Tests for dm/tools/oot_checklist.py (the Ocarina of Time checklist table builder), run through its main() on the
synthetic inputs of oot_checklist_fixture.py (a fake Zelda Notes repository, a fake Hero's Chronicle repository, a
synthetic RomFS and result files; no game data).  Needs zstandard (the Mac tool venv) and git.
"""
from __future__ import annotations

import contextlib
import dataclasses
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import oot_byml                              # noqa: E402
import oot_checklist as oc                   # noqa: E402
import oot_checklist_fixture as fx           # noqa: E402


def rows(text):
    """The entry rows of a table: [id, area, category, name, rule]."""
    return [l.split('\t') for l in text.splitlines() if l and not l.startswith('#')]


class BymlTest(unittest.TestCase):
    def test_big_and_little_endian_documents_read_back(self):
        doc = {'Actors': [{'Gyaml': 'A', 'Hash': fx.U64(2 ** 64 - 1), 'N': -5, 'F': 1.5, 'B': True, 'Z': None}], 'Version': 7}
        for big in (True, False):
            got = oot_byml.parse(fx.byml(doc, big))
            self.assertEqual(got, {'Actors': [{'Gyaml': 'A', 'Hash': 2 ** 64 - 1, 'N': -5, 'F': 1.5, 'B': True, 'Z': None}], 'Version': 7})

    def test_garbage_is_refused(self):
        with self.assertRaises(oot_byml.BymlError):
            oot_byml.parse(b'nope')


class BuilderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.w = fx.World(self.tmp / 'world')
        self.out = self.tmp / 'out' / 'checklist.tsv'
        self.notices = self.tmp / 'out' / 'checklist_NOTICES.txt'

    def go(self, build=None, **kw):
        w = self.w
        argv = ['--zelda-notes', w.zn, '--heros-chronicle', w.hc, '--romfs', w.romfs, '--notes', w.notes,
                '--out', self.out, '--notices', self.notices]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = oc.main([str(a) for a in argv], build=build or w.build)
        return code, out.getvalue(), err.getvalue()

    def table(self, build=None):
        code, out, err = self.go(build)
        self.assertEqual((code, err), (0, ''), out)
        return self.out.read_text(encoding='utf-8')

    def by_id(self, build=None):
        return {r[0]: r for r in rows(self.table(build))}

    # ---- which entries, in what order

    def test_only_the_included_categories_are_listed_with_their_area_and_category(self):
        t = self.by_id()
        self.assertEqual(t['zn:1001'][1:4], ['Kokiri Forest', 'Gold Skulltulas', 'Gold Skulltula - Tree'])
        self.assertNotIn('zn:1007', t)      # a gossip stone
        self.assertNotIn('zn:1008', t)      # a shop
        self.assertEqual(len([i for i in t if i.startswith('zn:')]), 13)      # the cow is dropped; the scrub and the minigame stay, untracked

    def test_rows_are_sorted_by_area_then_category_menu_order_and_equal_category_names_merge(self):
        r = rows(self.table())
        cats = ['Heart Pieces', 'Gold Skulltulas', 'Ocarina Songs', 'Silver Rupees', 'Weapons', 'Capacity & Upgrades', 'Small Keys', 'Boss Keys', 'Other Treasure', 'Business Scrubs', 'Minigames']
        areas = []
        for x in r:
            if x[1] not in areas: areas.append(x[1])
        self.assertEqual(areas, ['Kokiri Forest', 'Hyrule Field', 'Kakariko Village', 'Market', 'Lake Hylia', 'Graveyard', "Ganon's Castle", "Gerudo's Fortress", 'Spirit Temple'])
        for area in areas:
            ranks = [cats.index(x[2]) for x in r if x[1] == area]
            self.assertEqual(ranks, sorted(ranks), area)
        seen = []
        for x in r:
            if x[2] not in seen: seen.append(x[2])
        self.assertEqual(seen, ['Gold Skulltulas', 'Heart Pieces', 'Other Treasure', 'Business Scrubs', 'Weapons', 'Minigames', 'Capacity & Upgrades', 'Ocarina Songs', 'Silver Rupees', 'Boss Keys', 'Small Keys'])
        self.assertEqual(sorted(seen), sorted(cats))      # "Weapons" of both Zelda Notes categories is one

    def test_scene_rows_carry_the_scene_to_area_map(self):
        text = self.table()
        scenes = [l.split('\t')[1:] for l in text.splitlines() if l.startswith('#scene\t')]
        self.assertIn(['TimeTemple', 'Market'], scenes)
        self.assertIn(['GanonCastle', "Ganon's Castle"], scenes)
        self.assertEqual(len(scenes), 10)

    def test_category_rows_give_the_sidebar_order_of_zelda_notes_menu_not_of_first_appearance(self):
        text = self.table()
        cats = [l.split('\t')[1:] for l in text.splitlines() if l.startswith('#category\t')]
        self.assertEqual(cats, [[c] for c in ['Heart Pieces', 'Gold Skulltulas', 'Ocarina Songs', 'Silver Rupees', 'Weapons', 'Capacity & Upgrades', 'Small Keys', 'Boss Keys', 'Other Treasure', 'Business Scrubs', 'Minigames']])
        seen = []
        for x in rows(text):
            if x[2] not in seen: seen.append(x[2])
        self.assertNotEqual(seen, [c[0] for c in cats])       # the rows alone would scramble it: that is why the rows exist

    # ---- rules

    def test_unique_ids_are_collected_rules(self):
        t = self.by_id()
        self.assertEqual(t['zn:1001'][4], 'collected 1000000000000000001')

    def test_an_id_shared_with_an_excluded_marker_or_not_a_number_takes_its_flag_rule(self):
        t = self.by_id()
        self.assertEqual(t['zn:1006'][4], 'any flag IsGet.Item_Scale_Gold | flag MiniGame_Fishing_GetGoldScale')
        self.assertEqual(t['zn:1009'][4], 'flag IsGet.Item_Song_Shadow')

    def test_an_entry_without_a_rule_fails_the_build_and_writes_nothing(self):
        self.w.write_notes(flag=fx.FLAG_ROWS[:1])
        code, out, err = self.go()
        self.assertEqual(code, 1)
        self.assertIn('zn:1009', err)
        self.assertIn('Nocturne of Shadow', err)
        self.assertFalse(self.out.exists() or self.notices.exists())

    def test_an_entry_on_the_exception_list_is_listed_without_a_tick_rule(self):
        self.w.write_notes(flag=fx.FLAG_ROWS[:1])
        b = dataclasses.replace(self.w.build, exceptions={'1009': 'flag not found in this build'})
        code, out, err = self.go(b)
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(self.by_id(b)['zn:1009'][4], 'none flag not found in this build')
        self.assertIn('exception zn:1009', out)

    def test_a_stale_flag_rule_for_an_entry_that_has_a_unique_id_fails(self):
        self.w.write_notes(flag=fx.FLAG_ROWS + [['1001', 'Gold Skulltula - Tree', 'Kokiri Forest', 'Gold Skulltulas', '', 'flag Nope', 'b', 'high', '']])
        code, out, err = self.go()
        self.assertEqual(code, 1)
        self.assertIn('1001', err)

    def test_an_exception_for_an_unknown_marker_fails(self):
        b = dataclasses.replace(self.w.build, exceptions={'9999': 'x'})
        code, out, err = self.go(b)
        self.assertEqual(code, 1)
        self.assertIn('9999', err)

    # ---- dropped and untracked

    def test_cows_and_trapped_chests_are_dropped(self):
        t = self.by_id()
        self.assertNotIn('zn:1014', t)                  # a cow: it gives milk again on every visit
        self.assertNotIn('xc:2004', t)                  # Obj_TBox_A_04, a trapped chest: nothing in it
        self.assertIn('xc:2003', t)                     # the other chests of its scene stay
        self.assertNotIn('Cows', [r[2] for r in t.values()])

    def test_business_scrubs_and_minigames_are_listed_as_untracked_with_a_reason_even_with_an_id_or_a_flag_rule(self):
        t = self.by_id()
        self.assertEqual(t['zn:1015'][1:4], ['Kakariko Village', 'Business Scrubs', 'Business Scrub'])
        self.assertTrue(t['zn:1015'][4].startswith('none ') and len(t['zn:1015'][4]) > 6, t['zn:1015'][4])
        self.assertTrue(t['zn:1016'][4].startswith('none ') and len(t['zn:1016'][4]) > 6, t['zn:1016'][4])
        self.assertEqual(t['zn:1016'][2], 'Minigames')

    def test_the_untracked_categories_are_in_the_category_rows_and_the_dropped_one_is_not(self):
        cats = [l.split('\t')[1] for l in self.table().splitlines() if l.startswith('#category\t')]
        self.assertIn('Business Scrubs', cats)
        self.assertIn('Minigames', cats)
        self.assertNotIn('Cows', cats)

    def test_the_report_lists_the_dropped_and_untracked_rows(self):
        code, out, err = self.go()
        self.assertEqual(code, 0, err)
        self.assertIn('dropped 2 (1 cows, 1 trapped chests)', out)
        self.assertIn('dropped zn:1014 Cow (Kakariko Village, Cows)', out)
        self.assertIn('dropped xc:2004 Trapped Chest (Gerudo\'s Fortress, Obj_TBox_A_04)', out)
        self.assertIn('untracked 2 (1 Business Scrubs, 1 Minigames)', out)
        self.assertIn('untracked zn:1015 Business Scrub (Kakariko Village, Business Scrubs): ', out)
        self.assertIn('untracked zn:1016 Fishing Pond (Market, Minigames): ', out)
        self.assertNotIn('Cows 1', out)                 # dropped rows are not in the per-category counts
        self.assertNotIn('Business Scrubs 1\n', out)    # nor are untracked ones: those count what can tick

    # ---- duplicates

    def test_duplicate_names_get_a_spot_name_or_k_of_n(self):
        t = self.by_id()
        self.assertEqual(t['zn:1003'][3], 'Chest - Blue Rupee (stump by the shop)')
        self.assertEqual(t['zn:1004'][3], 'Chest - Blue Rupee (2 of 3)')     # a low-confidence spot name is not used
        self.assertEqual(t['zn:1005'][3], 'Chest - Blue Rupee (3 of 3)')
        self.assertEqual(t['zn:1010'][3], 'Master Sword')                   # not a duplicate: its spot name is ignored

    def test_a_spot_name_two_entries_share_is_not_used(self):
        spots = [list(r) for r in fx.SPOT_ROWS]
        spots[1][4] = 'stump by the shop'; spots[1][6] = 'exact'        # 1004 now has 1003's spot name
        self.w.write_notes(spots=spots)
        t = self.by_id()
        self.assertEqual(t['zn:1003'][3], 'Chest - Blue Rupee (1 of 3)')
        self.assertEqual(t['zn:1004'][3], 'Chest - Blue Rupee (2 of 3)')

    def test_names_are_unique_within_an_area_afterwards(self):
        seen = set()
        for r in rows(self.table()):
            self.assertNotIn((r[1], r[3]), seen)
            seen.add((r[1], r[3]))

    # ---- extras

    def test_extra_chests_become_entries_with_their_category_and_a_collected_rule(self):
        t = self.by_id()
        self.assertEqual(t['xc:2001'][1:], ["Gerudo's Fortress", 'Small Keys', 'Chest - Small Key', 'collected 2001'])
        self.assertEqual(t['xc:4001'][1:], ["Ganon's Castle", 'Boss Keys', 'Boss Key Chest', 'collected 4001'])
        self.assertEqual(t['xc:2002'][3], 'Chest - Blue Rupee (Some chest)')       # a duplicate named by Hero's Chronicle's row
        self.assertEqual(t['xc:2003'][3], 'Chest - Blue Rupee (2 of 2)')           # its row is only low confidence

    def test_an_extra_chest_that_is_not_a_chest_of_its_map_fails(self):
        bad = [list(r) for r in fx.CHEST_ROWS]
        bad[0][3] = '99999'
        self.w.write_notes(chests=bad)
        code, out, err = self.go()
        self.assertEqual(code, 1)
        self.assertIn('99999', err)
        self.assertFalse(self.out.exists())

    def test_silver_rupees_of_the_two_dungeons_follow_hero_chronicles_rows(self):
        t = self.by_id()
        self.assertEqual(t['xs:gerudo_training_ground.1'][1:], ["Gerudo's Fortress", 'Silver Rupees', 'Silver Rupee (No. 1)', 'collected 3003'])
        self.assertEqual(t['xs:gerudo_training_ground.2'][4], 'any collected 3001 | collected 3004')
        self.assertEqual(t['xs:inside_ganon_castle.1'][1:], ["Ganon's Castle", 'Silver Rupees', 'Silver Rupee (No. 1)', 'collected 5002'])      # named by Hero's Chronicle's number even when alone
        self.assertFalse([i for i in t if i.startswith('xs:spirit')])        # zelda-notes has the Spirit Temple's

    def test_a_silver_rank_beyond_the_actors_of_the_scene_fails(self):
        self.w.write_romfs(gtg_silver=fx.GTG_SILVER[:2])
        self.w.build = self.rehash()
        code, out, err = self.go(self.w.build)
        self.assertEqual(code, 1)
        self.assertIn('rank', err)

    def rehash(self):
        import hashlib
        return dataclasses.replace(self.w.build, romfs_hashes={r: hashlib.sha256((self.w.romfs / r).read_bytes()).hexdigest() for r in self.w.romfs_files()})

    def test_little_endian_banc_files_work_too(self):
        w = fx.World(self.tmp / 'le', big=False)
        self.w = w
        self.assertEqual(self.by_id()['xs:gerudo_training_ground.1'][4], 'collected 3003')

    # ---- refusals

    def test_other_commits_and_other_files_are_refused_and_nothing_is_written(self):
        for name, build in (('zn', dataclasses.replace(self.w.build, zn_commit='0' * 7)),
                            ('hc', dataclasses.replace(self.w.build, hc_commit='1234567')),
                            ('romfs', dataclasses.replace(self.w.build, romfs_hashes={**self.w.build.romfs_hashes, fx.PACK: '0' * 64}))):
            code, out, err = self.go(build)
            self.assertEqual(code, 1, name)
            self.assertTrue(err.startswith('oot_checklist:'), err)
            self.assertFalse(self.out.exists() or self.notices.exists(), name)

    def test_a_missing_romfs_file_is_refused(self):
        (self.w.romfs / fx.banc_path('InsideGanonCastle', 'Static')).unlink()
        code, out, err = self.go()
        self.assertEqual(code, 1)
        self.assertIn('InsideGanonCastle_Static', err)

    # ---- outputs

    # ---- the community icons

    def test_the_community_icons_of_present_categories_are_exported_from_the_pinned_commit_beside_the_table(self):
        self.table()
        d = self.out.parent / 'checklist_icons'
        self.assertEqual((d / 'silver_rupees.png').read_bytes(), b'SILVER')
        self.assertFalse((d / 'big_poes.png').exists())         # no Big Poes entry in the fixture
        import hashlib
        row = [l.split('\t') for l in (d / 'checklist_icons.tsv').read_text().splitlines() if l and not l.startswith('#')]
        self.assertEqual(row, [['Silver Rupees', 'silver_rupees.png', hashlib.sha256(b'SILVER').hexdigest(), 'icons/silver.png']])

    def test_the_report_names_the_community_icons(self):
        code, out, err = self.go()
        self.assertIn('community icon Silver Rupees: heros-chronicle icons/silver.png', out)

    def test_a_community_icon_missing_at_the_pinned_commit_fails_and_writes_nothing(self):
        b = dataclasses.replace(self.w.build, community_icons={'Silver Rupees': 'icons/nope.png'})
        code, out, err = self.go(b)
        self.assertEqual(code, 1)
        self.assertIn('icons/nope.png', err)
        self.assertFalse(self.out.exists())

    def test_the_output_is_deterministic(self):
        a = self.table()
        a2 = self.notices.read_bytes()
        self.out.unlink(); self.notices.unlink()
        self.assertEqual(self.table(), a)
        self.assertEqual(self.notices.read_bytes(), a2)

    def test_the_header_names_the_sources_and_the_notices_carry_both_licenses(self):
        text = self.table()
        head = [l for l in text.splitlines() if l.startswith('#') and not l.startswith('#scene')]
        joined = '\n'.join(head)
        self.assertIn(self.w.zn_sha, joined)
        self.assertIn(self.w.hc_sha, joined)
        self.assertIn('checklist_NOTICES.txt', joined)
        n = self.notices.read_text()
        self.assertIn('Diefrttt', n)
        self.assertIn('Hero Chronicle Authors', n)

    def test_every_row_is_five_columns_and_no_field_has_a_tab(self):
        for l in self.table().splitlines():
            if l and not l.startswith('#'): self.assertEqual(len(l.split('\t')), 5, l)

    def test_the_report_has_the_counts_the_maintainer_needs(self):
        code, out, err = self.go()
        self.assertEqual(code, 0)
        self.assertIn('total 18', out)
        self.assertIn('Gold Skulltulas 1', out)
        self.assertIn('Silver Rupees 5', out)           # 2 from zelda-notes, 3 from the two dungeons
        self.assertIn('flag rules 2', out)              # entries ticked from game-data flags (the research file's rules)
        self.assertIn('extra chests 4', out)
        self.assertIn('extra silver rupees 3', out)
        self.assertIn('disambiguated 7 (3 by spot name, 4 by k of n)', out)
        self.assertIn('exceptions 0', out)
        self.assertIn('icon Silver Rupees: zelda-notes oot/SilverRupee.svg', out)
        self.assertIn('icon Gold Skulltulas: none from zelda-notes (BotW_Boss)', out)


if __name__ == '__main__':
    unittest.main()
