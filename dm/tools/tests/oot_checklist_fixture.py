"""A tiny synthetic world for the checklist builder's tests (no game data, no real clones).

    w = World(root)        writes four inputs under `root` and has `w.build` (an oot_checklist.Build that pins them)
      w.zn          a Zelda Notes clone (a real repository, one commit): data/{markers,categories}.json, packages/core/src/index.mjs, LICENSE
      w.hc          a Hero's Chronicle clone whose origin/nightly is one commit: data/lines.tsv, LICENSE
      w.romfs       a RomFS folder: Pack/ZsDic.pack.zs, a GameDataList (`gdl_doc`: Bool and Int entries and the treasure-box struct) and the Banc files of two scenes (GerudoTrainingGround, InsideGanonCastle)
      w.notes       the research result files (flag_rules.tsv, extra_chests.tsv, spot_names.tsv)
    The tables below are the contents; a test changes one and calls `w.rewrite_*()` (or edits files directly).
    byml(obj, big=True) writes a BYML v7 document of dicts, lists, str, bool, int, uint (`U64(n)` for 64-bit), float.
Needs zstandard (the Mac tool venv).
"""
from __future__ import annotations

import hashlib
import json
import struct
import subprocess
from pathlib import Path

import oot_fixture as fx

PACK, SCENES = 'Pack/ZsDic.pack.zs', ('GerudoTrainingGround', 'InsideGanonCastle')
GDL = 'GameData/GameDataList.Product.110.byml.zs'
CHEST_STRUCT = 0xce0c4dfe                  # the treasure-box struct of GameDataList: MurmurHash3(decimal placement id) -> the chest's "opened" Bool hash
VISIT_STRUCT = 0x59eb9ab3                  # GameDataList's IsVisitLocation struct: MurmurHash3(location name) -> the Bool hash of IsVisitLocation.<name>


def mm3(text: str) -> int:
    """MurmurHash3 x86_32, seed 0 (the fixture's own copy: the tests compare the tool's with it and with known vectors)."""
    d, M = text.encode(), 0xffffffff
    h, n = 0, len(d)
    for i in range(0, n - n % 4, 4):
        k = int.from_bytes(d[i:i + 4], 'little') * 0xcc9e2d51 & M
        k = (k << 15 | k >> 17) & M
        h ^= k * 0x1b873593 & M
        h = ((h << 13 | h >> 19) & M) * 5 + 0xe6546b64 & M
    t = d[n - n % 4:]
    if t:
        k = int.from_bytes(t, 'little') * 0xcc9e2d51 & M
        k = (k << 15 | k >> 17) & M
        h ^= k * 0x1b873593 & M
    h ^= n
    h ^= h >> 16; h = h * 0x85ebca6b & M; h ^= h >> 13; h = h * 0xc2b2ae35 & M; h ^= h >> 16
    return h


def banc_path(scene: str, kind: str) -> str:
    return f'Banc/{scene.split("_")[0]}/{scene}_{kind}.bcett.byml.zs'


class U64(int):
    pass


def byml(root, big: bool = True) -> bytes:
    e = '>' if big else '<'
    keys, strs = set(), set()

    def scan(o):
        if isinstance(o, dict):
            for k, v in o.items():
                keys.add(k)
                scan(v)
        elif isinstance(o, list):
            for v in o:
                scan(v)
        elif isinstance(o, str):
            strs.add(o)
    scan(root)
    K, S = sorted(keys), sorted(strs)

    def table(items):
        n = len(items)
        body, offs = b'', []
        base = 4 + 4 * (n + 1)
        for s in items:
            offs.append(base + len(body))
            body += s.encode() + b'\0'
        offs.append(base + len(body))
        t = bytes([0xc2]) + n.to_bytes(3, 'big' if big else 'little') + b''.join(struct.pack(e + 'I', o) for o in offs) + body
        return t + bytes(-len(t) % 4)
    kt, st = table(K), table(S)
    blob = bytearray()                       # nodes and 64-bit values, placed after the tables
    base = 16 + len(kt) + len(st)

    def cnt(n): return n.to_bytes(3, 'big' if big else 'little')

    def enc(o):                              # -> (type, u32 value)
        if isinstance(o, bool): return 0xd0, int(o)
        if isinstance(o, str): return 0xa0, S.index(o)
        if isinstance(o, U64):
            while len(blob) % 8: blob.append(0)
            off = base + len(blob)
            blob.extend(struct.pack(e + 'Q', int(o)))
            return 0xd5, off
        if isinstance(o, int):
            return (0xd1, struct.unpack(e + 'I', struct.pack(e + 'i', o))[0]) if o < 0 else (0xd3, o)
        if isinstance(o, float): return 0xd2, struct.unpack(e + 'I', struct.pack(e + 'f', o))[0]
        if o is None: return 0xff, 0
        if isinstance(o, list): return 0xc0, node(o)
        return 0xc1, node(o)

    def node(o):
        if isinstance(o, list):
            items = [enc(v) for v in o]
            b = bytes([0xc0]) + cnt(len(o)) + bytes(t for t, _ in items)
            b += bytes(-len(b) % 4) + b''.join(struct.pack(e + 'I', v) for _, v in items)
        else:
            items = sorted((K.index(k), enc(v)) for k, v in o.items())
            b = bytes([0xc1]) + cnt(len(o))
            for ki, (t, v) in items:
                b += (ki.to_bytes(3, 'big' if big else 'little')) + bytes([t]) + struct.pack(e + 'I', v)
        while len(blob) % 4: blob.append(0)
        off = base + len(blob)
        blob.extend(b)
        return off
    rootoff = node(root)
    return (b'BY' if big else b'YB') + struct.pack(e + 'HIII', 7, 16, 16 + len(kt), rootoff) + kt + st + bytes(blob)


def git(repo: Path, *args: str) -> str:
    env = {'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t',
           'GIT_AUTHOR_DATE': '2026-01-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z', 'PATH': '/usr/bin:/bin:/usr/local/bin'}
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def commit_tree(repo: Path, files: dict[str, str], ref: str | None = None) -> str:
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, 'init', '-q', '-b', 'main')
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
    git(repo, 'add', '-A')
    git(repo, '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'fixture')
    sha = git(repo, 'rev-parse', 'HEAD')
    if ref: git(repo, 'update-ref', ref, sha)
    return sha


CATEGORIES = [
    # id, parent, name, menu_order, img
    ('64000', None, 'Collectibles', None, 'General_Map'),
    ('64001', '64000', 'Gold Skulltulas', 6, 'BotW_Boss'),
    ('64002', '64000', 'Heart Pieces', 4, 'General_Heart'),
    ('64005', '64000', 'Silver Rupees', 11, 'OoT_SilverRupee'),
    ('64008', '64000', 'Ocarina Songs', 10, 'OoT_Song'),
    ('64020', None, 'Treasure Chests', None, 'BotW_Treasure-Chest'),
    ('64021', '64020', 'Other Treasure', 35, 'OoT_Chest'),
    ('64022', '64020', 'Weapons', 28, 'BotW_Weapons'),
    ('64027', '64020', 'Small Keys', 33, 'General_Key'),
    ('64028', '64020', 'Boss Keys', 34, 'General_Key'),
    ('64043', '64040', 'Gossip Stones', 17, 'OoT_GossipStone'),
    ('64044', '64040', 'Cows', 20, 'OoT_Cow'),
    ('64045', '64040', 'Business Scrubs', 36, 'OoT_Scrub'),
    ('64047', '64040', 'Fairy Thoughts', 18, 'OoT_Fairy'),
    ('64048', '64040', 'Big Poes', 19, 'OoT_Poe'),
    ('64049', '64040', 'Magic Bean Spots', 21, 'OoT_Bean'),
    ('64046', '64040', 'Minigames', 37, 'OoT_Minigame'),
    ('64061', '64060', 'Weapons', 22, 'BotW_Weapons'),
    ('64064', '64060', 'Capacity & Upgrades', 25, 'General_Bottle'),
    ('64031', '64030', 'Shops', 12, 'General_Store'),
]
# id, cat, area, name, gameId
MARKERS = [
    ('1001', '64001', 'Kokiri Forest', 'Gold Skulltula - Tree', '1000000000000000001'),
    ('1002', '64002', 'Hyrule Field', 'Piece of Heart - Grotto', '1000000000000000002'),
    ('1003', '64021', 'Kakariko Village', 'Chest - Blue Rupee', '1000000000000000003'),
    ('1004', '64021', 'Kakariko Village', 'Chest - Blue Rupee', '1000000000000000004'),
    ('1005', '64021', 'Kakariko Village', 'Chest - Blue Rupee', '1000000000000000005'),
    ('1006', '64064', 'Lake Hylia', 'Golden Scale', '1000000000000000006'),       # id shared with a shop marker
    ('1007', '64043', 'Lake Hylia', 'Gossip Stone', '1000000000000000007'),
    ('1008', '64031', 'Lake Hylia', 'Shop', '1000000000000000006'),
    ('1009', '64008', 'Graveyard', 'Nocturne of Shadow', 'Dm_MelodyGet_Shadow'),
    ('1010', '64061', 'Market', 'Master Sword', '1000000000000000010'),
    ('1011', '64022', 'Market', 'Chest - Hylian Shield', '1000000000000000011'),
    ('1012', '64005', 'Spirit Temple', 'Silver Rupee', '1000000000000000012'),
    ('1013', '64005', 'Spirit Temple', 'Silver Rupee', '1000000000000000013'),
    ('1014', '64044', 'Kakariko Village', 'Cow', '1000000000000000014'),
    ('1015', '64045', 'Kakariko Village', 'Business Scrub', '1000000000000000015'),
    ('1016', '64046', 'Market', 'Fishing Pond', '1000000000000000006'),          # id shared with a shop marker, and a flag rule: still untracked
    ('1017', '64021', 'Market', 'Chest - Shared Id', '1000000000000000017'),       # a chest whose id Zelda Notes also gave a shop marker: it has a rule in flag_rules.tsv
    ('1018', '64031', 'Market', 'Another Shop', '1000000000000000017'),
    ('1019', '64002', 'Hyrule Field', 'Piece of Heart - Rock', '1000000000000000019'),        # anchors of the field scene (MAP_ACTORS): 1002 has a flag path, 1019 links a placement, 1020 a chest
    ('1020', '64002', 'Hyrule Field', 'Piece of Heart - Chest', '1000000000000000020'),
    ('1021', '64048', 'Hyrule Field', 'Big Poe - Road', '1000000000000000021'),
    ('1022', '64049', 'Hyrule Field', 'Magic Bean Spot', '1000000000000000022'),
    ('1023', '64047', 'Hyrule Field', 'Fairy Thought', '1000000000000000023'),
]
INDEX_MJS = """export const SCENE_TO_AREA = {
  KokiriForest: 'Kokiri Forest',
  HyruleField: 'Hyrule Field',
  KakarikoVillage: 'Kakariko Village',
  Market: 'Market',
  TimeTemple: 'Market',
  LakeHylia: 'Lake Hylia',
  Graveyard: 'Graveyard',
  GanonCastle: "Ganon's Castle",
  GerudoFortress: "Gerudo's Fortress",
  SpiritTemple: 'Spirit Temple',
};

export function sceneToArea(scene) { return SCENE_TO_AREA[scene] ?? null; }
"""
ZN_LICENSE = 'MIT License\n\nCopyright (c) 2026 Diefrttt\n\nPermission is hereby granted (zelda-notes fixture)\n'
HC_LICENSE = 'MIT License\n\nCopyright (c) 2026 Hero Chronicle Authors\n\nPermission is hereby granted (heros-chronicle fixture)\n'

# GTG: chests with these item names; Static actor order matters for silver ranks
GTG_CHESTS = [(2001, 'Obj_TBox_A_01'), (2002, 'Obj_TBox_A_01'), (2003, 'Obj_TBox_A_01'), (2004, 'Obj_TBox_A_04')]      # 2004 is trapped: no flag, nothing in it
GTG_SILVER = [3001, 3002, 3003, 3004]                     # ranks 1..4
IGC_CHESTS = [(4001, 'Obj_TBox_A_03_NoBake')]
IGC_SILVER = [5001, 5002]

# placement id -> the hash of its chest's "opened" flag (the treasure-box struct); the Bool names the flag-rule rows use
MAP_SCENES = ('Field_Adult', 'Field_Child')
# the actors of the map scenes' Banc files: scene -> kind -> [(hash, gyaml, dynamic, links)]; a placement that is in both scenes is the same actor twice (as the game's Adult and Child scenes)
FLAG_PATH, POE_FLAG, BEAN_FLAG, NOTE_FLAG = 'HeartGrotto_IsGet', 'Field_Defeat_BigPoe_01', 'Gimmick_MagicBeanSoil_Field', 'HaveReadHrlField_Note03'
MAP_ACTORS = {
    'Field_Adult': {'Static': [
        (1000000000000000002, 'HeartPieceAnchor', {'HeartPieceAnchor_GameDataPath': 'Field/Heart/' + FLAG_PATH}, []),
        (1000000000000000019, 'HeartPieceAnchor', {}, [(7001, 'Reference')]),
        (7001, 'Obj_Heart_Piece', {}, []),
        (1000000000000000020, 'HeartPieceAnchor', {}, [(1000000000000000011, 'Reference')]),
        (1000000000000000021, 'Enemy_Poe_Big', {'PoeBig_IsCleared': POE_FLAG}, []),
        (1000000000000000022, 'Obj_SmallFarm_A_01', {'DiveInsectGameData': BEAN_FLAG}, []),
        (1000000000000000023, 'HrlField_Note_03', {}, [(7002, 'Reference')])],
     'Dynamic': [(1000000000000000011, 'Obj_TBox_A_02', {}, []), (7002, 'NaviAnchorAction1', {}, [])]},
    'Field_Child': {'Static': [(1000000000000000022, 'Obj_SmallFarm_A_01', {'DiveInsectGameData': BEAN_FLAG}, []),
                              (1000000000000000019, 'HeartPieceAnchor', {}, [(7001, 'Reference')]), (7001, 'Obj_Heart_Piece', {}, [])], 'Dynamic': []},
}
CHEST_FLAGS = {1000000000000000003: 0xa0000003, 1000000000000000004: 0xa0000004, 1000000000000000005: 0xa0000005, 1000000000000000011: 0xa0000011, 1000000000000000017: 0xa0000017,
               2001: 0xa0002001, 2002: 0xa0002002, 2003: 0xa0002003, 4001: 0xa0004001}
FLAG_NAMES = ['IsGet.Item_Scale_Gold', 'MiniGame_Fishing_GetGoldScale', 'IsGet.Item_Song_Shadow', 'IsGet.Weapon_Sword_Master', FLAG_PATH, POE_FLAG, BEAN_FLAG, NOTE_FLAG]
INT_NAMES = ['Rupee_Count']
# the collected-placement table (GameDataList's Bool64bitKey): Skulltulas, silver rupees; the Master Sword (1010) and the heart piece (1002) are not in it
# the game locations of GameDataList's IsVisitLocation struct (Lake Hylia and Graveyard have none here: those areas are always listed)
VISIT_LOCATIONS = ['KokiriForest', 'HyruleField', 'KakarikoVillage', 'Market', 'TimeTemple', 'GanonCastle', 'InsideGanonCastle', 'GerudoFortress', 'GerudoTrainingGround', 'SpiritTemple']
PLACEMENTS = [1000000000000000001, 1000000000000000012, 1000000000000000013, 3001, 3002, 3003, 3004, 5001, 5002]


def gdl_doc(chests=CHEST_FLAGS, bools=FLAG_NAMES, ints=INT_NAMES, placements=PLACEMENTS, visits=VISIT_LOCATIONS) -> dict:
    flags = sorted(set(chests.values()) | {mm3(n) for n in bools} | {mm3('IsVisitLocation.' + l) for l in visits})
    return {'Data': {
        'Bool': [{'DefaultValue': False, 'Hash': h, 'ResetTypeValue': 8, 'SaveFileIndex': 0} for h in flags],
        'Bool64bitKey': [{'DefaultValue': False, 'Hash': h, 'ResetTypeValue': 8, 'SaveFileIndex': 0} for h in map(U64, placements)],
        'Int': [{'DefaultValue': 0, 'Hash': mm3(n), 'ResetTypeValue': 8, 'SaveFileIndex': 0} for n in ints],
        'Struct': [{'DefaultValue': [{'Hash': mm3(str(i)), 'Value': v} for i, v in chests.items()], 'Hash': CHEST_STRUCT, 'ResetTypeValue': 0, 'SaveFileIndex': -1},
                   {'DefaultValue': [{'Hash': mm3(l), 'Value': mm3('IsVisitLocation.' + l)} for l in visits], 'Hash': VISIT_STRUCT, 'ResetTypeValue': 0, 'SaveFileIndex': -1},
                   {'DefaultValue': [{'Hash': 1, 'Value': 2}], 'Hash': 77, 'ResetTypeValue': 0, 'SaveFileIndex': -1}]}}


HC_LINES = '\n'.join([
    '# header comment',
    'silver.gerudo_training_ground.silver_rupee_1\t9\tGerudoTrainingGround\tGerudoTrainingGround\tsilver\tother\tkey @GerudoTrainingGround:Obj_RupeeToken_Silver:3\t\t',
    'silver.gerudo_training_ground.silver_rupee_2\t9\tGerudoTrainingGround\tGerudoTrainingGround\tsilver\tother\tkey @GerudoTrainingGround:Obj_RupeeToken_Silver:1/key @GerudoTrainingGround:Obj_RupeeToken_Silver:4\t\t',
    'silver.inside_ganon_castle.silver_rupee_1\t10\tInsideGanonCastle\tInsideGanonCastle\tsilver\tother\tkey @InsideGanonCastle:Obj_RupeeToken_Silver:2\t\t',
    'silver.spirit_temple.silver_rupee_1\t8\tSpiritTemple\tSpiritTemple\tsilver\tother\tkey @SpiritTemple:Obj_RupeeToken_Silver:1\t\t',
    'chest.gerudo_training_ground.some_chest\t9\tGerudoTrainingGround\tGerudoTrainingGround\tchest\tother\tkey @GerudoTrainingGround:Obj_TBox_A_01:1\t\t',
]) + '\n'

FLAG_HEAD = ['zn_id', 'name', 'area', 'category', 'zn_game_id', 'rule', 'basis', 'confidence', 'note']
FLAG_ROWS = [
    ['1006', 'Golden Scale', 'Lake Hylia', 'Capacity & Upgrades', '1000000000000000006', 'any flag IsGet.Item_Scale_Gold | flag MiniGame_Fishing_GetGoldScale', 'b', 'high', ''],
    ['1009', 'Nocturne of Shadow', 'Graveyard', 'Ocarina Songs', 'Dm_MelodyGet_Shadow', 'flag IsGet.Item_Song_Shadow', 'b', 'high', ''],
    ['1010', 'Master Sword', 'Market', 'Weapons', '1000000000000000010', 'flag IsGet.Weapon_Sword_Master', 'b', 'high', 'the sword is given once; no per-source record'],
    ['1016', 'Fishing Pond', 'Market', 'Minigames', '1000000000000000006', 'flag MiniGame_Fishing_GetGoldScale', 'b', 'high', ''],
    ['1017', 'Chest - Shared Id', 'Market', 'Other Treasure', '1000000000000000017', 'collected 1000000000000000017', 'b', 'high', 'chest opened'],
]
CHEST_HEAD = ['map', 'banc_entry', 'mapparam_entry', 'id_u64', 'item', 'category', 'area', 'name', 'hc_id', 'hc_name', 'hc_candidates', 'hc_confidence', 'room', 'pos_xyz', 'note']
CHEST_ROWS = [
    ['GerudoTrainingGround', 'x', '-', '2001', 'Small Key', 'Small Keys', "Gerudo's Fortress", 'Chest - Small Key', '', '', '', '', 'room 1', '0,0,0', ''],
    ['GerudoTrainingGround', 'x', '-', '2002', 'Blue Rupee', 'Other Treasure', "Gerudo's Fortress", 'Chest - Blue Rupee', 'chest.gerudo_training_ground.some_chest', 'Some chest', '', 'high', 'room 1', '0,0,0', ''],
    ['GerudoTrainingGround', 'x', '-', '2003', 'Blue Rupee', 'Other Treasure', "Gerudo's Fortress", 'Chest - Blue Rupee', 'chest.gerudo_training_ground.other_chest', 'Other chest', '', 'low', 'room 1', '0,0,0', ''],
    ['GerudoTrainingGround', 'x', '-', '2004', 'Nothing', 'Other Treasure', "Gerudo's Fortress", 'Trapped Chest', '', '', '', '', 'room 1', '0,0,0', ''],
    ['InsideGanonCastle', 'x', '-', '4001', 'Boss Key', 'Boss Keys', "Ganon's Castle", 'Boss Key Chest', '', '', '', '', 'room 24', '0,0,0', ''],
]
SPOT_HEAD = ['zn_id', 'area', 'name', 'dup', 'spot_name', 'source', 'confidence', 'hc_id', 'note']
SPOT_ROWS = [
    ['1003', 'Kakariko Village', 'Chest - Blue Rupee', 'Y', 'stump by the shop', 'zn-text', 'exact', '', ''],
    ['1004', 'Kakariko Village', 'Chest - Blue Rupee', 'Y', 'guess', 'zn-text', 'low', '', ''],
    ['1012', 'Spirit Temple', 'Silver Rupee', 'Y', 'No. 7', 'hc-rank', 'exact', '', ''],
    ['1010', 'Market', 'Master Sword', 'N', 'ignored (not a duplicate)', 'zn-text', 'exact', '', ''],
]


def tsv(head, rows, comment='# fixture'):
    return comment + '\n' + '\t'.join(head) + '\n' + ''.join('\t'.join(r) + '\n' for r in rows)


def actors(items, silver, static_extra=()):
    return [{'Gyaml': g, 'Hash': U64(h), 'Name': '', 'Translate': [0.0, 0.0, 0.0]} for h, g in items] + \
           [{'Gyaml': 'Obj_RupeeToken_Silver', 'Hash': U64(h), 'Name': '', 'Translate': [0.0, 0.0, 0.0]} for h in silver] + list(static_extra)


class World:
    def __init__(self, root, big: bool = True):
        from oot_checklist import Build
        self.root = Path(root)
        self.big = big
        self.zn, self.hc, self.romfs, self.notes = (self.root / n for n in ('zn', 'hc', 'RomFS', 'notes'))
        self.notes.mkdir(parents=True, exist_ok=True)
        self.zn_sha = commit_tree(self.zn, {
            'data/categories.json': json.dumps([dict(id=i, parent_id=p, name=n, menu_order=o, img=im) for i, p, n, o, im in CATEGORIES]),
            'data/markers.json': json.dumps([dict(id=i, cat=c, area=a, name=n, gameId=g, map='65000', x=0, y=0, text='') for i, c, a, n, g in MARKERS]),
            'packages/core/src/index.mjs': INDEX_MJS, 'LICENSE': ZN_LICENSE, 'data/icons/oot/SilverRupee.svg': '<svg/>'})
        self.hc_sha = commit_tree(self.hc, {'data/lines.tsv': HC_LINES, 'LICENSE': HC_LICENSE, 'icons/silver.png': 'SILVER', 'icons/poe.png': 'POE'}, ref='refs/remotes/origin/nightly')
        self.write_notes()
        self.write_romfs()
        self.build = Build(
            name='fixture', zn_commit=self.zn_sha, hc_commit=self.hc_sha,
            romfs_hashes={rel: hashlib.sha256((self.romfs / rel).read_bytes()).hexdigest() for rel in self.romfs_files()},
            exceptions={}, map_scenes=MAP_SCENES, community_icons={'Silver Rupees': 'icons/silver.png', 'Big Poes': 'icons/poe.png'})

    def write_notes(self, flag=FLAG_ROWS, chests=CHEST_ROWS, spots=SPOT_ROWS):
        (self.notes / 'flag_rules.tsv').write_text(tsv(FLAG_HEAD, flag))
        (self.notes / 'extra_chests.tsv').write_text(tsv(CHEST_HEAD, chests))
        (self.notes / 'spot_names.tsv').write_text(tsv(SPOT_HEAD, spots))

    def romfs_files(self):
        return [PACK, GDL] + [banc_path(s, k) for s in SCENES + MAP_SCENES for k in ('Static', 'Dynamic')]

    def write_romfs(self, gtg_silver=GTG_SILVER, gdl=None, map_actors=None):
        d = fx.dicts()
        files = {PACK: fx.zs(fx.sarc({'zs.zsdic': d[1], 'bcett.byml.zsdic': d[3]}))}
        docs = {('GerudoTrainingGround', 'Static'): GTG_CHESTS[:1], ('GerudoTrainingGround', 'Dynamic'): GTG_CHESTS[1:],
                ('InsideGanonCastle', 'Static'): IGC_CHESTS, ('InsideGanonCastle', 'Dynamic'): []}
        files[GDL] = fx.zs(byml(gdl or gdl_doc(), self.big), 3)
        silver = {('GerudoTrainingGround', 'Static'): gtg_silver, ('InsideGanonCastle', 'Static'): IGC_SILVER}
        for (s, k), chests in docs.items():
            files[banc_path(s, k)] = fx.zs(byml({'Actors': actors([(h, g) for h, g in chests], silver.get((s, k), [])), 'Version': 7}, self.big), 3)
        for scene, kinds in (map_actors or MAP_ACTORS).items():
            for kind, acts in kinds.items():
                files[banc_path(scene, kind)] = fx.zs(byml({'Actors': [dict(Gyaml=g, Hash=U64(h), Name='', Translate=[0.0, 0.0, 0.0], **({'Dynamic': dyn} if dyn else {}),
                                                                      **({'Links': [dict(Dst=U64(d), Gyaml='Reference', Name=n, Src=U64(h)) for d, n in links]} if links else {}))
                                                           for h, g, dyn, links in acts], 'Version': 7}, self.big), 3)
        for rel, data in files.items():
            p = self.romfs / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
