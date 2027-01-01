#!/usr/bin/env python3
"""Build the collectibles checklist table of The Legend of Zelda: Ocarina of Time (0400486024DEC000, 1.1.1) for the host's Checklist tab.

    oot_checklist.py --zelda-notes <clone> --heros-chronicle <clone> --romfs <RomFS folder or RomFS.img> --notes <folder>
                     --out <dm/games/0400486024DEC000/checklist.tsv> --notices <.../checklist_NOTICES.txt>

Inputs (nothing of them is stored in the repository except what this tool derives):
  * Zelda Notes (MIT), the clone at the pinned commit: the markers of the included categories are the base list, with its category
    order, English names, areas, and the scene-name to area table (`SCENE_TO_AREA`) the page uses to open on Link's area;
  * Hero's Chronicle (MIT), `origin/nightly` at the pinned commit, read with `git show`: its Gerudo Training Ground and Inside Ganon's
    Castle silver rupee rows (which Zelda Notes lacks);
  * the 1.1.1 RomFS: the Banc files of those two dungeons, whose actor hashes are the ids of their chests and silver rupees, and GameDataList,
    whose treasure-box struct (hash 0xce0c4dfe: MurmurHash3 of a chest's decimal placement id -> the Bool hash of its "opened" flag) gives every
    chest its rule `flag 0x<hash>`, and which every flag and count of the table must exist in as a Bool or an Int (every file read must have
    the SHA-256 it had in 1.1.1), and the Static and Dynamic Banc map files of the scenes holding heart pieces, Big Poes, bean spots and Fairy
    Thoughts (`MAP_PINS`, each pinned the same way): a heart piece's `HeartPieceAnchor` actor gives its rule (the flag named by its
    `HeartPieceAnchor_GameDataPath` parameter, else `collected <id>` of the heart piece it links to, else its linked chest's flag), a Big Poe's
    `PoeBig_IsCleared` and a bean spot's `DiveInsectGameData` parameter name their flags, and an `HrlField_Note_NN` actor gives `HaveReadHrlField_NoteNN`;
  * the research result files of the checklist work (`--notes`): `flag_rules.tsv` (the rule of each entry whose Zelda Notes id is shared or
    not a number), `extra_chests.tsv` (the dungeon chests Zelda Notes lacks) and `spot_names.tsv` (names that tell duplicates apart).

Beside the table it writes `checklist_icons/` (the community icons of the categories the table has, from Hero's Chronicle at the pinned commit, and
`checklist_icons.tsv` with each file's SHA-256): the pack-time tool oot_checklist_assets.py uses them where the game has no picture.

Output: one TSV (the grammar of dm/host/checklist.h ck_parse: id, area, category, name, rule, plus `#scene` rows and `#visit` rows: the rule that says the player
has been in an area, from GameDataList's IsVisitLocation struct) and a notices file with both
licences.  Rows are sorted by area (the order of the scene table), then category (Zelda Notes' menu order), then name; as that scrambles the order of
first appearance, `#category<TAB>name` header rows give the sidebar's category order (Zelda Notes' menu order; ck_parse honours them).  Fails closed, writing nothing: another commit or file hash, a missing input, an
entry without a rule that is not on the exception list (Build.exceptions, each with its reason), a stale rule, a chest that is not in its map,
a silver rank beyond the scene's actors, duplicate names left.  The output is deterministic.  Needs zstandard and git.  The game files stay in
the NSP folder.  Findings and decisions: the game note.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oot_byml                      # noqa: E402
import oot_formats as of             # noqa: E402
import oot_checklist_assets as ca    # noqa: E402

PACK = 'Pack/ZsDic.pack.zs'
GDL = 'GameData/GameDataList.Product.110.byml.zs'
CHEST_STRUCT = 0xce0c4dfe       # GameDataList's treasure-box struct: MurmurHash3 of a chest placement's decimal id -> the Bool hash of its "opened" flag
VISIT_STRUCT = 0x59eb9ab3       # GameDataList's struct `IsVisitLocation`: MurmurHash3 of a location name (Work/Location/<name>) -> the Bool `IsVisitLocation.<name>`, set once the player has been there
VISIT_FLAG = 'IsVisitLocation.'
NIGHTLY = 'origin/nightly'
# the two dungeons Zelda Notes lacks chests and silver rupees of: scene (Banc folder) -> the area their entries get (as Zelda Notes' chests there)
EXTRA_SCENES = {'GerudoTrainingGround': "Gerudo's Fortress", 'InsideGanonCastle': "Ganon's Castle"}
# the categories of the checklist (Zelda Notes' names; its two "Weapons" categories are one here)
INCLUDED = ('Gold Skulltulas', 'Heart Pieces', 'Heart Containers', 'Silver Rupees', 'Small Keys', 'Boss Keys', 'Dungeon Maps', 'Compasses',
            'Other Treasure', 'Tools & Quest Items', 'Capacity & Upgrades', 'Weapons', 'Equipment & Tools', 'Armor & Shields', 'Shields', 'Masks',
            'Bottles', 'Spells', 'Ocarina Songs', 'Fairy Thoughts', 'Business Scrubs', 'Big Poes', 'Cows', 'Magic Bean Spots', 'Minigames')
CHEST_CATEGORIES = INCLUDED
# the categories whose rule comes from the entry's actor in the map files, and the actor each kind of entry is
MAP_CATEGORIES = ('Heart Pieces', 'Big Poes', 'Magic Bean Spots', 'Fairy Thoughts')
ANCHOR = 'HeartPieceAnchor'
ANCHOR_PATH = 'HeartPieceAnchor_GameDataPath'       # the anchor's Dynamic parameter naming the flag of its heart piece (the path's last component)
POE_FLAG = 'PoeBig_IsCleared'
BEAN_FLAG = 'DiveInsectGameData'
SRC_CHEST, SRC_ANCHOR_FLAG, SRC_ANCHOR_PIECE, SRC_ANCHOR_CHEST = 'chest struct', 'anchor flag', 'anchor link', 'anchor chest'
SRC_PARAM, SRC_NAME, SRC_TABLE, SRC_NAMED, SRC_NONE = 'actor parameter', 'actor name', 'collected table', 'named flag', 'none'
# the rows of each source are separate (a heart piece that records its flag in a chest is `anchor chest`, not `chest struct`)
RULE_SOURCES = (SRC_CHEST, SRC_ANCHOR_FLAG, SRC_ANCHOR_PIECE, SRC_ANCHOR_CHEST, SRC_PARAM, SRC_NAME, SRC_TABLE, SRC_NAMED)
# what the checklist lists but cannot tick, by category: the reason is the table's `none` text and the report's; and what it leaves out, with why
UNTRACKED = {'Business Scrubs': 'the game keeps a record per scrub but which one means bought is not known',
             'Minigames': 'the game records only that the facility is open, not the prize won'}
DROPPED_CATEGORIES = {'Cows': 'cows give milk again on every visit and the game keeps no record of them'}
TRAPPED_CHEST = 'Obj_TBox_A_04'      # a treasure box that holds nothing (a trap)
SPOT_CONFIDENCE = ('exact', 'high', 'medium')          # a "low" spot name is a guess and is not used
HC_CHEST_CONFIDENCE = ('high', 'medium')
LON_LON = dict(minX=123.5, maxX=133.8, minY=-152.5, maxY=-145.8)      # Zelda Notes' resolveMarkerArea


class ToolError(RuntimeError):
    pass


def _banc(scene: str, kind: str) -> str:
    return f'Banc/{scene.split("_")[0]}/{scene}_{kind}.bcett.byml.zs'


@dataclass(frozen=True)
class Build:
    name: str
    zn_commit: str                  # a commit id or its prefix (at least 7 characters)
    hc_commit: str                  # the commit origin/nightly must be at
    romfs_hashes: dict[str, str]    # every RomFS file read -> SHA-256 of the file as stored (compressed)
    map_scenes: tuple[str, ...] = ()    # the scenes (Banc folders) whose Static and Dynamic files give the rules of heart pieces, Big Poes, bean spots and Fairy Thoughts
    exceptions: dict[str, str] = field(default_factory=dict)      # Zelda Notes marker id -> why it cannot be ticked (shown without a tick, not counted)
    community_icons: dict[str, str] = field(default_factory=dict)  # category -> a PNG of Hero's Chronicle at its pinned commit, the category's icon where the game has none
    visit_extra: dict[str, tuple[str, ...]] = field(default_factory=dict)  # area -> game locations that also mark it visited, where none of its Zelda Notes scene names is a location


MAP_PINS = {      # scene -> SHA-256 of its Static and of its Dynamic Banc file as stored (the scenes that hold the entries of MAP_CATEGORIES, with their Adult / Child twins)
    'BottomOfTheWell': (
        '72f311d735d54d4aeefdb0c3b8095a9f26d5b7504e151ecce0569db80e738280',
        '29bb4f6dce1d4a99f47128e25b14c96427a54362e161bec2662fe770c89c72d8'),
    'DeathMountainCrater_Adult': (
        'fe55388f505ba9e16cce21e748a0f684b5c6d181289b8b31a41768650d6f3d89',
        'aa92dd228f74ca9b2cf11cf5fa95bff50b8cdd27802538164bd4be9605062b69'),
    'DeathMountainCrater_Child': (
        '5dfce425917a46e6610776f38b32ea41a221825d87427dca5f757afead0a93ad',
        'ee1db1da17a2e27a4575dfcf1590ed7ef23c16960f7a96218a0e6904024a64f2'),
    'DeathMountainTrail_Adult': (
        'bfd0fcfbb26bc9461d3b31b4825791de63f075a7427a7de1ae199bf1a6ac8c17',
        'dbae9452f1ad03b5b7cb319056a6af3b454f1c82afaf7aec5331241c7d8b230d'),
    'DeathMountainTrail_Child': (
        '71256fb47486c60c7a8b5e655213e48d25458a1abc218764e8e6bdad837328bc',
        'ee39e9e6d06fdcd76600f67cfcde026146da7495457aac7608b88968cbdc5bbd'),
    'DesertColossus_Adult': (
        'f819af51e71344fba55e39713d5fe314be7c9ab47aa6f9da209f54a77baf5d3a',
        '18bb2152cda36b29c59c0cf27c42a91ea28ae3d019366f08062c01f2e989cddb'),
    'DesertColossus_Child': (
        '128ba04e40af0c41c031512df9641a7c1fe039f58ab95b75d7aa2f90c50c43c3',
        '2c2dbc6907d38490131065f52779bc0b6d94130545d1964ad79ac1c67748abed'),
    'FireTemple': (
        '4f31711e0d708386f36b567a2df91d7c642b2d778ac2f1e7cdcd1fc14def0e81',
        'a3303135ce0fb0c14be00eefd9725388f50e774811ecaba97be08f42cc49a91e'),
    'ForestTemple': (
        '17efca1e536c5b96f8946b668531dcd4fa6d0028f2d8052af676332e10f2d9e8',
        'cb3b0442470427046c5a47dbac5347ac5e89f67581e0e2744326acb2a72f2d74'),
    'GerudoFortress_Adult': (
        '3c4be6efc19ae063632c43ca70ac1bc314b5a2f3bb2418bdf8a7459519e11a2a',
        'dd13a9fc1861e24b4a1124aff0a5ff69474f28c499aa33ec3a21b95270aeb5f8'),
    'GerudoValley_Adult': (
        'def6548b1b1939dc64bdf7be99076947feb53e6e98cc57699bee1ab94ee5e30f',
        'ad5c91b4b688cfce073bb22388e5b3889caed4386e18735f249049daa266fc0f'),
    'GerudoValley_Child': (
        '5607b9788547dc99850708066182efae213bf25348656a783f256e378fa19679',
        'df046d1849369e1a8234b01ceb1d6d435e880de879743cb6266f1082a47be9f2'),
    'GoronCity_Child': (
        'b152e0a4b3a75f14fe4b9c7de40072ea947b5ec04e62bdb872c335bfb80196e2',
        'b184fb5b5be3f7150d4d960daf37d933055ab2eba4a5981e4a5e5461a140e263'),
    'Graveyard_Adult': (
        '42f60b5695eb6b4615e7de4aee842ba836fdfd3d14bd00cb2b0245de09e11280',
        '259ac8192271010375bbe4e886837d4f8d47cb64af065fdf395820fb1233b6b5'),
    'Graveyard_Child': (
        '548ab2521b54062b04c3b85e93b3cc338e940e8e340f75f42308eaf5a4acbf79',
        '7c6e13c7c9540a9e47732f676b36dc3429313bbc87c8ba23de67eb4f6d6e4dc4'),
    'HyruleField_Adult': (
        '7de30a3fc8f5cf19d17ebc6310b72e2b1508f030f2990a544022529740b4802c',
        'e00483fcbcc71911b6d9260b079e5eb26b2408f005e4bdb2d7b610c40fab4557'),
    'HyruleField_Child': (
        '0d423073dd50bed456b06c7a0421cd98044800c8c577b7052e9a266e3bf28b4f',
        'fd1fa8f63e67ee3f51c9381640a01f77a0e6946ed351dc19d9e37399faccb5f3'),
    'IceCavern': (
        '1d6fcf6479b82b02dbb91dc54c03380df861ffd2529b9568cf8b2a2ef84c7b31',
        '6f3182672c221607e56ff3cfbde507fb8762b651a7654ed36f5421e6cdd81eb0'),
    'KakarikoVillage_Adult': (
        'e84946a15321a8876bd71cf83040e94c75529a22d348b8611aacbeb9a95a20a6',
        '840d6f888acd319b178d248d104e4e1cfd91285b5f14515519b42420652d56bb'),
    'KakarikoVillage_Adult_Alternative': (
        'a8dc00dced8d2e4ffd11815f5ef1bd54943f6cb2c32a8f356e31a51e5a4b2748',
        'ee6669b3e24fd05fe053c184cc2f3cfe889e3bd3c15f9b1f441b95aaf9548516'),
    'KakarikoVillage_Child': (
        '166fbb2abebde992cf0e1345e4b4a06c109e4d5ac228abb1785dc5de3b720dde',
        'bbbbccd14a84d679da113f8a69720ac40c3fcfbfdd78824467ccf073a7e365bb'),
    'KokiriForest_Adult': (
        '8f055ded716b20e103e48c62c166196d8fcc8ad71012fc94aecd3390c3e9f2fd',
        '4583326f65c9ec07e9e49f9cae493461be8dd3b1b09329441816b9afac92582f'),
    'KokiriForest_Child': (
        '008869c0349bce0ac82378391e8bd79b5e9862c481bf4fe2816d9212ff9d291b',
        'd5e4c39658ae2a6fdc722ea0531d52e5022bf7505a22dfcef351293d8443662a'),
    'LostWood_Adult': (
        '5e415ea7611fc7fa31eb1360a2f813cbdf5e1ca4c14391d0e2d3cf86301025e1',
        '3d28a183d0ca790556906c2766d2ed1a90a6921d8c6902c9a041d6917e09c35d'),
    'LostWood_Child': (
        '5cdb3934979554aca0074245784afe8459860aed0b8cc8821b341ef7d3592592',
        '4a48258d6d5f359234f83742a1d571adf0c9cc500f3cdd23e8e8e94fd094e843'),
    'Market_Child': (
        '5ed751f63083964aafa1c47b9b48e999ffcca598691a8ba9e1bbf379e26e06b5',
        'aaeb05fa4da70fa308f2bafb38f04624ed19891d03f52d927c0053b9540311d0'),
    'ShadowTemple': (
        'a4233f8731ec01ef3e16cb18f1f4df66bdf802d939a1698141941963a67d1587',
        '58b72dd295dcadd43062bb02206ccc69be81d5e122c713014cfc0c2867c7a2e6'),
    'WaterTemple': (
        '7defc8b0e7d4b1fb187ce892037fa829d7d5d02e1b8a37456fbd3a59ac26d80c',
        '1747e059412828cdb1aa2ae61bf941b703607871082901e0188aaf69674531a7'),
    'ZoraDomain_Child': (
        'a416be4ac87217262a8c95ff7aec65326f04945ff1f1799d9e836a68698cd1d6',
        'fa0cfda21d64bf11ea8a7aa7bd43a91d5d31e66a3cecdf48ddddcb7b3a2230a1'),
    'ZoraFountain_Adult': (
        '631e5a178fc54bcddbf6c42305649d9f3b4daf3fe19c9316614a81e1458c22b0',
        'fc3dfdd426a7139c591a32867e8ac1a39188dd141f28bfac6d97f0463bc0bdbd'),
    'ZoraRiver_Adult': (
        'f1e56fd6a2c367fbc0a7cdaba858c3713227dcb6661026ce792ee55f2671e635',
        'eb58e1ca46a27425d686d8b330b259df50f86625a6ba3d5f5d101209999a3f65'),
    'ZoraRiver_Child': (
        '9a7e799f2fef2acbc476712bfc77be523cc92fb82d806245e4b21ec0b5b91676',
        '6c247924577350732f793fd7927bce1c3b0c19ff0f08d6822e81bba8e372e726'),
}


BUILD = Build(
    name='Ocarina of Time 1.1.1 (v131072)',
    zn_commit='9ed55f8',
    hc_commit='677e971',
    romfs_hashes={
        PACK: '1f35801d24503905093bb2f6634e5779c1413ca7e6756421160e44d996e60904',
        GDL: 'e7000369f9f8d838cc35e076d756014874f8193a5e0b6cc8e74bb649516de7f1',
        _banc('GerudoTrainingGround', 'Static'): 'd312e8842f3b3b245362529047d9c0b2d4bd405f4bcef5787e14290150b3e81d',
        _banc('GerudoTrainingGround', 'Dynamic'): 'ce31d06105455d661d9e2d6aa74c78b2f0d5a116749fef44656108806eb18749',
        _banc('InsideGanonCastle', 'Static'): 'a664c0fa9b171b80b7ddae98a0f46e1653c05106c6fb8ab7e3bf3789bfbedfaf',
        _banc('InsideGanonCastle', 'Dynamic'): '12b9c4ff3995e8af682833d344712d35746267a73f3c26c5913cb387b4347fc1',
        **{_banc(sc, k): h for sc, hs in MAP_PINS.items() for k, h in zip(('Static', 'Dynamic'), hs)},
    },
    map_scenes=tuple(MAP_PINS),
    exceptions={},
    # the game has no picture for these (oot_checklist_assets.py has its own for the others); Zelda Notes' SVGs of the same things are not used: nothing here rasterizes them
    community_icons={'Silver Rupees': 'icons/silver.png', 'Fairy Thoughts': 'icons/panel/fairy-thought.png'},
    # the grove is the far end of the meadow: the game has no location of its own for it (GameDataList's IsVisitLocation struct has 36 members, no grove);
    # Zelda Notes spells Jabu-Jabu's scene names otherwise than the game's location
    visit_extra={'Sacred Grove': ('SacredForestMeadow',), "Inside Jabu-Jabu's Belly": ('InsideJabuJabuBelly',)},
)


# ---- git and files ------------------------------------------------------------------------------

def git(repo: Path, *args: str) -> bytes:
    try:
        r = subprocess.run(['git', '-C', str(repo), *args], capture_output=True)
    except FileNotFoundError as e:
        raise ToolError('git is not installed') from e
    if r.returncode:
        raise ToolError(f'git {" ".join(args)} failed in {repo}: {r.stderr.decode(errors="replace").strip()}')
    return r.stdout


def pinned(repo: Path, ref: str, want: str, what: str) -> str:
    if not repo.is_dir(): raise ToolError(f'{what}: {repo} is not a folder')
    have = git(repo, 'rev-parse', '--verify', f'{ref}^{{commit}}').decode().strip()
    if len(want) < 7 or not have.startswith(want):
        raise ToolError(f'{what} is at {have[:12]} ({ref}), not at the pinned {want}')
    return have


def show(repo: Path, commit: str, path: str) -> bytes:
    return git(repo, 'show', f'{commit}:{path}')


def read_tsv(path: Path, need: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        text = path.read_text(encoding='utf-8')
    except OSError as e:
        raise ToolError(f'cannot read {path}: {e.strerror}') from e
    lines = [l for l in text.splitlines() if l and not l.startswith('#')]
    if not lines: raise ToolError(f'{path.name}: no header row')
    head = lines[0].split('\t')
    missing = [c for c in need if c not in head]
    if missing: raise ToolError(f'{path.name}: columns {", ".join(missing)} missing')
    out = []
    for n, l in enumerate(lines[1:], 2):
        f = l.split('\t')
        if len(f) != len(head): raise ToolError(f'{path.name}: row {n} has {len(f)} columns, the header {len(head)}')
        out.append(dict(zip(head, f)))
    return out


# ---- Zelda Notes ----------------------------------------------------------------------------------

def scene_to_area(index_mjs: str) -> list[tuple[str, str]]:
    m = re.search(r'SCENE_TO_AREA\s*=\s*\{(.*?)\n\};', index_mjs, re.S)
    if not m: raise ToolError('Zelda Notes: SCENE_TO_AREA not found in packages/core/src/index.mjs')
    out = [(k, a or b) for k, a, b in re.findall(r'^\s*([A-Za-z0-9_]+)\s*:\s*(?:\'([^\']*)\'|"([^"]*)")\s*,?\s*$', m.group(1), re.M)]
    if not out: raise ToolError('Zelda Notes: SCENE_TO_AREA is empty')
    return out


def text_ok(s: str, what: str) -> str:
    """The normalisation of Zelda Notes' exporter (curly quotes, dashes, ellipsis, bullets) and a check the table can hold the text."""
    for a, b in (('‘', "'"), ('’', "'"), ('‚', "'"), ('‛', "'"), ('“', '"'), ('”', '"'), ('„', '"'), ('‟', '"'),
                 ('–', '-'), ('—', '-'), ('−', '-'), ('…', '...'), ('•', '*'), (' ', ' ')):
        s = s.replace(a, b)
    s = s.strip()
    if not s or any(c in s for c in '\t\r\n') or any(ord(c) > 0x7ff for c in s):
        raise ToolError(f'{what}: {s!r} cannot be a table field')
    return s


def area_of(m: dict) -> str:
    a = m.get('area')
    if a == 'Lon Lon Ranch': return a
    if str(m.get('map')) == '65000' and a == 'Hyrule Field' and LON_LON['minX'] <= m['x'] <= LON_LON['maxX'] and LON_LON['minY'] <= m['y'] <= LON_LON['maxY']:
        return 'Lon Lon Ranch'
    if not a: raise ToolError(f'Zelda Notes marker {m["id"]} has no area')
    return a


def game_id(m: dict) -> int:
    v = m.get('gameId')
    return int(v) if isinstance(v, str) and re.fullmatch(r'[1-9]\d{0,19}', v) and int(v) < 2 ** 64 else 0


@dataclass
class Entry:
    id: str
    area: str
    cat: str
    name: str
    rule: str
    kind: str                       # zn, chest, silver
    spot: str = ''
    order: tuple = ()
    sort_name: str = ''
    src: str = ''                   # where the rule came from: one of RULE_SOURCES, or SRC_NONE


# ---- rules ------------------------------------------------------------------------------------------

_ATOM = re.compile(r'(collected \d{1,20}|flag [A-Za-z0-9_.]+|atleast [A-Za-z0-9_.]+ \d+)')
_HASH = re.compile(r'0x[0-9a-f]{1,8}')
_COLLECTED = re.compile(r'collected (\d+)')


def mm3(text: str) -> int:
    """MurmurHash3 x86_32, seed 0: the game's hash of a game-data name (dm/host/checklist.h ck_murmur3)."""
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


def flag_hash(word: str, what: str) -> int:
    """The 32-bit hash a `flag` or `atleast` atom names: `0x<hash>` is the hash itself, anything else is a name to hash."""
    if not word.startswith('0x'): return mm3(word)
    if not _HASH.fullmatch(word): raise ToolError(f'{what}: {word!r} is not 1 to 8 lower-case hex digits')
    return int(word, 16)


def check_rule(rule: str, what: str) -> str:
    alts = rule[4:].split(' | ') if rule.startswith('any ') else [rule]
    if rule.startswith('any ') and len(alts) < 2 or len(alts) > 8 or not all(_ATOM.fullmatch(a) for a in alts):
        raise ToolError(f'{what}: bad rule {rule!r}')
    for a in alts:
        if a.startswith('collected ') and int(a[10:]) >= 2 ** 64: raise ToolError(f'{what}: id does not fit in 64 bits in {rule!r}')
        w = a.split(' ')
        if w[0] != 'collected': flag_hash(w[1], f'{what}: in {rule!r}')
    return rule


class GameData:
    """What the table needs of GameDataList: the Bool and Int hashes (a rule names one of them) and the treasure-box struct."""

    def __init__(self, doc):
        try:
            data = doc['Data']
            self.bools = {e['Hash'] for e in data['Bool']}
            self.ints = {e['Hash'] for e in data['Int']}
            self.placements = {e['Hash'] for e in data['Bool64bitKey']}      # the collected-placement table: Skulltulas, heart containers, silver rupees, loose heart pieces
            structs = [x for x in data['Struct'] if x['Hash'] == CHEST_STRUCT]
            if len(structs) != 1: raise ToolError(f'GameDataList has {len(structs)} structs with hash 0x{CHEST_STRUCT:08x} (the treasure boxes), not one')
            self.chests = {m['Hash']: m['Value'] for m in structs[0]['DefaultValue']}
            visits = [x for x in data['Struct'] if x['Hash'] == VISIT_STRUCT]
            if len(visits) != 1: raise ToolError(f'GameDataList has {len(visits)} structs with hash 0x{VISIT_STRUCT:08x} (IsVisitLocation), not one')
            self.visits = {m['Hash']: m['Value'] for m in visits[0]['DefaultValue']}
        except (KeyError, TypeError) as e:
            raise ToolError(f'GameDataList has not the layout the tool reads: {e!r}') from e

    def visit_flag(self, location: str) -> str | None:
        """`IsVisitLocation.<location>` when the game has that location and its flag is a Bool, else None."""
        v = self.visits.get(mm3(location))
        if v is None: return None
        name = VISIT_FLAG + location
        if v != mm3(name) or v not in self.bools: raise ToolError(f'GameDataList: the visit flag of location {location} is 0x{v:08x}, not the Bool {name}')
        return name

    def chest_flag(self, placement: int, what: str) -> str | None:
        """The rule of a chest: `flag 0x<hash>`, or None when the placement is not in the struct."""
        v = self.chests.get(mm3(str(placement)))
        if v is None: return None
        if v not in self.bools: raise ToolError(f'{what}: its chest flag 0x{v:08x} is not a Bool of GameDataList')
        return f'flag 0x{v:08x}'

    def check(self, rule: str, what: str) -> str:
        """A rule whose every flag is a Bool and every count an Int of GameDataList (a name is hashed, 0x... is the hash)."""
        for a in (rule[4:].split(' | ') if rule.startswith('any ') else [rule]):
            w = a.split(' ')
            if w[0] == 'collected':
                p = int(w[1])
                if p not in self.placements and mm3(str(p)) not in self.chests:
                    raise ToolError(f'{what}: placement {p} is not in GameDataList\'s Bool64bitKey (the collected-placement table), so the game never records it as collected')
                continue
            h = flag_hash(w[1], what)
            kind, have = ('flag', self.bools) if w[0] == 'flag' else ('atleast', self.ints)
            if h not in have:
                other = 'an Int' if h in self.ints else 'a Bool' if h in self.bools else None
                raise ToolError(f'{what}: {w[1]} (0x{h:08x}) is not a {"Bool" if kind == "flag" else "Int"} of GameDataList' + (f' (it is {other})' if other else ''))
        return rule


# ---- the RomFS ----------------------------------------------------------------------------------------

def visit_rules(entries, scenes: list[tuple[str, str]], build: Build, gd: GameData) -> tuple[list[tuple[str, str]], list[str]]:
    """The `#visit` rows: each area with the rule that says the player has been there (any of the IsVisitLocation flags of its game locations: those of its
    Zelda Notes scene names that are locations, the dungeons of EXTRA_SCENES, Build.visit_extra), in the order of first appearance; and the areas with none."""
    areas = list(dict.fromkeys(e.area for e in entries))
    locs: dict[str, list[str]] = {a: [] for a in areas}
    for s, ar in scenes:
        if ar in locs and gd.visit_flag(s) and s not in locs[ar]: locs[ar].append(s)
    for s, ar in list(EXTRA_SCENES.items()) + [(l, a) for a, ls in build.visit_extra.items() for l in ls]:
        if ar not in locs: continue
        if not gd.visit_flag(s): raise ToolError(f'{s} (visit location of {ar}) is not a member of GameDataList\'s IsVisitLocation struct')
        if s not in locs[ar]: locs[ar].append(s)
    rows = []
    for a in areas:
        ls = locs[a]
        if not ls: continue
        if len(ls) > 8: raise ToolError(f'{a}: {len(ls)} visit locations, more than an `any` rule holds (8)')
        flags = [f'flag {gd.visit_flag(l)}' for l in ls]
        rows.append((a, flags[0] if len(flags) == 1 else 'any ' + ' | '.join(flags)))
    return rows, [a for a in areas if not locs[a]]


def read_romfs(root: of.RomFS, build: Build) -> dict[str, bytes]:
    files, bad = {}, []
    for rel, want in build.romfs_hashes.items():
        try:
            data = root.read(rel)
        except FileNotFoundError:
            bad.append(f'{rel}: missing')
            continue
        if sha256(data).hexdigest() != want: bad.append(f'{rel}: not the {build.name} file')
        files[rel] = data
    if bad: raise ToolError(f'this RomFS is not {build.name}, which the checklist table was made for:\n  ' + '\n  '.join(bad))
    return files


def banc_actors(files: dict[str, bytes], dicts: dict[int, bytes], scene: str) -> list[dict]:
    """The actors of a scene in file order: its Static file, then its Dynamic file."""
    out = []
    for kind in ('Static', 'Dynamic'):
        rel = _banc(scene, kind)
        if rel not in files: raise ToolError(f'{rel} is not among the pinned files of the build')
        doc = oot_byml.parse(of.zs_decompress(files[rel], dicts))
        for a in doc.get('Actors', []):
            out.append({'gyaml': a['Gyaml'], 'hash': a['Hash'], 'kind': kind, 'scene': scene, 'dynamic': a.get('Dynamic') or {},
                        'links': [l['Dst'] for l in a.get('Links') or [] if isinstance(l, dict) and 'Dst' in l]})
    return out


class MapIndex:
    """The actors of the map scenes by placement id, and the rule each category's actor gives its entry."""

    def __init__(self, actors: dict[str, list[dict]], gd: GameData):
        self.gd = gd
        self.by_hash: dict[int, list[dict]] = {}
        for acts in actors.values():
            for a in acts: self.by_hash.setdefault(a['hash'], []).append(a)

    def rule(self, cat: str, placement: int, what: str) -> tuple[str, str]:
        """(rule, source) of the entry whose placement id is `placement`; a placement in several scenes (Adult and Child) must give one rule."""
        acts = self.by_hash.get(placement)
        if not acts: raise ToolError(f'{what}: placement {placement} is in none of the map files of the build')
        got = {self.one(cat, a, f'{what}: placement {placement} in {a["scene"]}') for a in acts}
        if len(got) > 1: raise ToolError(f'{what}: placement {placement} gives different rules in its scenes: {sorted(got)}')
        return got.pop()

    def one(self, cat: str, a: dict, what: str) -> tuple[str, str]:
        gd, g, dyn = self.gd, a['gyaml'], a['dynamic']
        if cat == 'Heart Pieces':
            if g != ANCHOR: raise ToolError(f'{what} is a {g}, not a {ANCHOR}')
            if ANCHOR_PATH in dyn:
                return gd.check(check_rule(f'flag {str(dyn[ANCHOR_PATH]).rsplit("/", 1)[-1]}', what), what), SRC_ANCHOR_FLAG
            dst = [d for l in a['links'] for d in self.by_hash.get(l, [])]
            # a link to the heart piece (any non-chest `...Heart_Piece` actor) gives its placement; failing that, a link to a chest gives the chest's flag; other links (areas, anchors) say nothing
            piece = [d for d in dst if not d['gyaml'].startswith('Obj_TBox') and 'Heart_Piece' in d['gyaml']]
            if piece: return f'collected {piece[0]["hash"]}', SRC_ANCHOR_PIECE
            chest = [d for d in dst if d['gyaml'].startswith('Obj_TBox')]
            if chest:
                rule = gd.chest_flag(chest[0]['hash'], what)
                if not rule: raise ToolError(f'{what}: its chest {chest[0]["hash"]} has no member in the treasure-box struct 0x{CHEST_STRUCT:08x}')
                return rule, SRC_ANCHOR_CHEST
            raise ToolError(f'{what} has no {ANCHOR_PATH} and no link to a heart piece or a chest')
        if cat == 'Big Poes':
            if g != 'Enemy_Poe_Big': raise ToolError(f'{what} is a {g}, not an Enemy_Poe_Big')
            return self.param(dyn, POE_FLAG, what), SRC_PARAM
        if cat == 'Magic Bean Spots':
            return self.param(dyn, BEAN_FLAG, what), SRC_PARAM
        m = re.fullmatch(r'HrlField_Note_(\d\d)', g)
        if not m: raise ToolError(f'{what} is a {g}, not an HrlField_Note_NN')
        return self.gd.check(f'flag HaveReadHrlField_Note{m.group(1)}', what), SRC_NAME

    def param(self, dyn: dict, key: str, what: str) -> str:
        if not isinstance(dyn.get(key), str): raise ToolError(f'{what} has no {key} parameter')
        return self.gd.check(check_rule(f'flag {dyn[key]}', what), what)


# ---- the table ----------------------------------------------------------------------------------------------

@dataclass
class Result:
    text: str
    notices: str
    report: str
    icons: dict[str, bytes] = field(default_factory=dict)       # file name -> bytes of the checklist_icons/ folder beside the table


def build_table(a, build: Build) -> Result:
    zn_dir, hc_dir, notes = Path(a.zelda_notes), Path(a.heros_chronicle), Path(a.notes)
    zn = pinned(zn_dir, 'HEAD', build.zn_commit, 'Zelda Notes')
    hc = pinned(hc_dir, NIGHTLY, build.hc_commit, "Hero's Chronicle")
    cats_json = json.loads(show(zn_dir, zn, 'data/categories.json'))
    markers = json.loads(show(zn_dir, zn, 'data/markers.json'))
    scenes = scene_to_area(show(zn_dir, zn, 'packages/core/src/index.mjs').decode('utf-8'))
    zn_tree = set(git(zn_dir, 'ls-tree', '-r', '--name-only', zn).decode().splitlines())
    lines = show(hc_dir, hc, 'data/lines.tsv').decode('utf-8').splitlines()
    licenses = (show(zn_dir, zn, 'LICENSE').decode('utf-8'), show(hc_dir, hc, 'LICENSE').decode('utf-8'))

    romfs_files = read_romfs(of.RomFS(a.romfs), build)
    dicts = of.load_dicts(romfs_files[PACK])
    actors = {s: banc_actors(romfs_files, dicts, s) for s in EXTRA_SCENES}
    gd = GameData(oot_byml.parse(of.zs_decompress(romfs_files[GDL], dicts)))
    mapx = MapIndex({s: banc_actors(romfs_files, dicts, s) for s in build.map_scenes}, gd)

    # categories: the included names in Zelda Notes' menu order (the smallest menu order of equal names)
    order: dict[str, tuple] = {}
    img: dict[str, str] = {}
    cat_name = {}
    for c in cats_json:
        cat_name[c['id']] = c['name']
        if c['name'] in INCLUDED and c.get('menu_order') is not None:
            key = (int(c['menu_order']), int(c['id']))
            if c['name'] not in order or key < order[c['name']]:
                order[c['name']] = key
                img[c['name']] = c.get('img') or ''
    area_order = {}
    for _, area in scenes:
        area_order.setdefault(area, len(area_order))

    ids = {}
    for m in markers:
        g = game_id(m)
        ids[g] = ids.get(g, 0) + 1
    included = [m for m in markers if cat_name.get(m['cat']) in INCLUDED]

    flag_rows = read_tsv(notes / 'flag_rules.tsv', ('zn_id', 'rule'))
    # the rules of untracked categories are never used (their entries are `none`), so they are not checked against the game's data
    flag = {}
    for r in flag_rows:
        what = f'flag_rules.tsv {r["zn_id"]}'
        rule = check_rule(r['rule'], what)
        flag[r['zn_id']] = rule if r.get('category') in UNTRACKED else gd.check(rule, what)
    if len(flag) != len(flag_rows): raise ToolError('flag_rules.tsv: a marker has two rules')
    by_marker = {m['id']: m for m in included}
    for k in list(flag) + list(build.exceptions):
        if k not in by_marker: raise ToolError(f'rule or exception for {k}, which is not an included Zelda Notes marker')

    entries: list[Entry] = []
    problems = []
    dropped: list[str] = []          # report lines
    untracked: list[tuple[str, str]] = []
    n_cows = n_trapped = 0
    for m in sorted(included, key=lambda x: int(x['id'])):
        g = game_id(m)
        trackable = g != 0 and ids[g] == 1
        name = text_ok(m['name'], f'marker {m["id"]}')
        if cat_name[m['cat']] in DROPPED_CATEGORIES:
            dropped.append(f'dropped zn:{m["id"]} {name} ({area_of(m)}, {cat_name[m["cat"]]}): {DROPPED_CATEGORIES[cat_name[m["cat"]]]}')
            n_cows += 1
            continue
        if cat_name[m['cat']] in UNTRACKED:
            rule = 'none ' + UNTRACKED[cat_name[m['cat']]]
            entries.append(Entry(f'zn:{m["id"]}', text_ok(area_of(m), f'marker {m["id"]} area'), cat_name[m['cat']], name, rule, 'zn', order=(0, int(m['id']))))
            untracked.append((f'zn:{m["id"]} {name} ({area_of(m)}, {cat_name[m["cat"]]})', UNTRACKED[cat_name[m['cat']]]))
            continue
        chest = gd.chest_flag(g, f'marker {m["id"]} ({name})') if trackable else None
        recorded = trackable and (chest or g in gd.placements or cat_name[m['cat']] in MAP_CATEGORIES)
        if recorded:
            if m['id'] in flag or m['id'] in build.exceptions:
                raise ToolError(f'marker {m["id"]} ({name}) has a unique id and needs no rule, but flag_rules.tsv or the exception list has one')
            rule = chest
            src = SRC_CHEST if rule else SRC_TABLE
            if not rule and cat_name[m['cat']] in MAP_CATEGORIES: rule, src = mapx.rule(cat_name[m['cat']], g, f'marker {m["id"]} ({name})')
            rule = rule or f'collected {g}'
        elif m['id'] in flag and m['id'] in build.exceptions:
            raise ToolError(f'marker {m["id"]} ({name}) is both ruled and an exception')
        elif m['id'] in flag:
            rule, src = flag[m['id']], SRC_NAMED
            shared = _COLLECTED.fullmatch(rule)
            shared_chest = gd.chest_flag(int(shared.group(1)), f'marker {m["id"]} ({name})') if shared else None
            if shared_chest: rule, src = shared_chest, SRC_CHEST         # a chest whose id is shared: its own flag, not the table
            elif rule.startswith('collected') or ' collected ' in rule: src = SRC_TABLE
        elif m['id'] in build.exceptions:
            rule = 'none ' + text_ok(build.exceptions[m['id']], f'exception {m["id"]}')
            src = SRC_NONE
        else:
            why = 'its id is not in GameDataList\'s Bool64bitKey (the game never records it as collected)' if trackable else 'shared or no id'
            problems.append(f'zn:{m["id"]} {name} ({area_of(m)}, {cat_name[m["cat"]]}): no rule ({why}) and not on the exception list')
            continue
        entries.append(Entry(f'zn:{m["id"]}', text_ok(area_of(m), f'marker {m["id"]} area'), cat_name[m['cat']], name, rule, 'zn', src=src, order=(0, int(m['id']))))
    if problems: raise ToolError('\n  '.join(['entries without a rule:'] + problems))
    zn_ids = {game_id(m) for m in markers if game_id(m)}

    # extra chests
    tbox = {s: {x['hash'] for x in acts if x['gyaml'].startswith('Obj_TBox')} for s, acts in actors.items()}
    trapped = {s: {x['hash'] for x in acts if x['gyaml'] == TRAPPED_CHEST} for s, acts in actors.items()}
    seen = set()
    for n, r in enumerate(read_tsv(notes / 'extra_chests.tsv', ('map', 'id_u64', 'category', 'area', 'name', 'hc_name', 'hc_confidence')), 1):
        scene = r['map']
        if scene not in EXTRA_SCENES: raise ToolError(f'extra_chests.tsv row {n}: map {scene} is not one of {", ".join(EXTRA_SCENES)}')
        if not re.fullmatch(r'\d{1,20}', r['id_u64']) or int(r['id_u64']) not in tbox[scene]:
            raise ToolError(f'extra_chests.tsv row {n}: {r["id_u64"]} is not a treasure box of {scene} in the RomFS')
        cid = int(r['id_u64'])
        if cid in zn_ids or cid in seen: raise ToolError(f'extra_chests.tsv row {n}: {cid} is already an entry')
        seen.add(cid)
        if cid in trapped[scene]:
            dropped.append(f'dropped xc:{cid} {text_ok(r["name"], f"chest {cid}")} ({text_ok(r["area"], f"chest {cid} area")}, {TRAPPED_CHEST}): a trapped chest holds nothing')
            n_trapped += 1
            continue
        if r['category'] not in CHEST_CATEGORIES: raise ToolError(f'extra_chests.tsv row {n}: category {r["category"]!r} is not a checklist category')
        spot = r['hc_name'] if r['hc_name'] and r['hc_confidence'] in HC_CHEST_CONFIDENCE else ''
        rule = gd.chest_flag(cid, f'extra_chests.tsv row {n}: chest {cid}')
        if not rule: raise ToolError(f'extra_chests.tsv row {n}: chest {cid} ({r["name"]}) has no member in GameDataList\'s treasure-box struct 0x{CHEST_STRUCT:08x}')
        entries.append(Entry(f'xc:{cid}', text_ok(r['area'], f'chest {cid} area'), r['category'], text_ok(r['name'], f'chest {cid}'), rule, 'chest', src=SRC_CHEST,
                             spot=text_ok(spot, f'chest {cid} spot') if spot else '', order=(1, n)))

    # extra silver rupees: Hero's Chronicle's rows of the two dungeons, ranks resolved to actor hashes
    silver = {s: [x['hash'] for x in acts if x['gyaml'].startswith('Obj_RupeeToken_Silver')] for s, acts in actors.items()}
    n = 0
    for l in lines:
        f = l.split('\t')
        m = re.fullmatch(r'silver\.([a-z_]+)\.silver_rupee_(\d+)', f[0]) if f and not l.startswith('#') else None
        if not m: continue
        if len(f) < 7: raise ToolError(f'lines.tsv {f[0]}: too few columns')
        alts = f[6].split('/')
        sc = [re.fullmatch(r'key @([A-Za-z]+):Obj_RupeeToken_Silver:(\d+)', x) for x in alts]
        if None in sc: raise ToolError(f'lines.tsv {f[0]}: unexpected test {f[6]!r}')
        scene = {x.group(1) for x in sc}
        if len(scene) != 1: raise ToolError(f'lines.tsv {f[0]}: rows of more than one scene')
        scene = scene.pop()
        if scene not in EXTRA_SCENES: continue                     # Zelda Notes lists the other dungeons' silver rupees
        hashes = []
        for x in sorted(sc, key=lambda x: int(x.group(2))):
            rank = int(x.group(2))
            if not 1 <= rank <= len(silver[scene]):
                raise ToolError(f'lines.tsv {f[0]}: silver rank {rank} but {scene} has {len(silver[scene])} silver rupee actors')
            hashes.append(silver[scene][rank - 1])
        if len(set(hashes)) != len(hashes) or set(hashes) & zn_ids or set(hashes) & seen:
            raise ToolError(f'lines.tsv {f[0]}: its actors are already entries')
        seen.update(hashes)
        rule = ' | '.join(f'collected {h}' for h in hashes)
        rule = gd.check(check_rule(('any ' + rule) if len(hashes) > 1 else rule, f[0]), f[0])
        num = int(m.group(2))
        n += 1
        entries.append(Entry(f'xs:{m.group(1)}.{num}', EXTRA_SCENES[scene], 'Silver Rupees', f'Silver Rupee (No. {num})', rule, 'silver', src=SRC_TABLE, order=(2, n)))

    # duplicate names within an area: Hero's Chronicle's / the notes' spot name, else "(k of n)"
    spots = {r['zn_id']: r for r in read_tsv(notes / 'spot_names.tsv', ('zn_id', 'spot_name', 'confidence'))}
    groups: dict[tuple, list[Entry]] = {}
    for e in entries:
        if e.kind != 'silver': groups.setdefault((e.area, e.name), []).append(e)
    by_spot = by_k = 0
    for g in groups.values():
        if len(g) < 2: continue
        g = sorted(g, key=lambda e: e.order)
        for e in g:
            r = spots.get(e.id[3:]) if e.kind == 'zn' else None
            if r and r['confidence'] in SPOT_CONFIDENCE and r['spot_name']: e.spot = text_ok(r['spot_name'], f'spot name of {e.id}')
        shared = {e.spot for e in g if e.spot and sum(1 for o in g if o.spot == e.spot) > 1}
        for e in g:
            if e.spot in shared: e.spot = ''        # two entries, one spot name: it tells nothing apart
        for k, e in enumerate(g, 1):
            if e.spot:
                e.name += f' ({e.spot})'; by_spot += 1
            else:
                e.name += f' ({k} of {len(g)})'; by_k += 1
    taken = {}
    for e in entries:
        if (e.area, e.name) in taken: raise ToolError(f'{e.id} and {taken[(e.area, e.name)]} are both {e.name!r} in {e.area}')
        taken[(e.area, e.name)] = e.id
        if e.cat not in order: raise ToolError(f'{e.id}: category {e.cat!r} is not in Zelda Notes\' menu order')

    entries.sort(key=lambda e: (area_order.get(e.area, len(area_order)), e.area, order[e.cat], e.name, e.order))
    gdl_sha = build.romfs_hashes[GDL]
    head = [
        '# Ocarina of Time 1.1.1 collectibles checklist (generated by dm/tools/oot_checklist.py; do not edit).',
        f'# Sources: Zelda Notes {zn} (data/markers.json, data/categories.json, SCENE_TO_AREA); Hero\'s Chronicle {NIGHTLY} {hc} (data/lines.tsv silver rupee rows);',
        '# the 1.1.1 RomFS (Banc files of Gerudo Training Ground and Inside Ganon\'s Castle; GameDataList sha256 ' + gdl_sha + ': the chests\' flags and the check of every flag);',
        f'# the Static and Dynamic map files of {len(build.map_scenes)} scenes ({", ".join(build.map_scenes)}): the rules of heart pieces, Big Poes, bean spots and Fairy Thoughts;',
        '# notes of the checklist research (flag rules, dungeon chests, spot names).',
        '# Both sources are MIT licensed: their notices are in checklist_NOTICES.txt.',
        '# Columns: id, area, category, name, rule (grammar: dm/host/checklist.h). Sorted by area (scene order), category (Zelda Notes menu order), name.',
    ]
    present = {e.cat for e in entries}
    visit_rows, unvisited = visit_rules(entries, scenes, build, gd)
    body = ([f'#category\t{c}' for c in sorted(present, key=lambda c: order[c])] + [f'#scene\t{s}\t{ar}' for s, ar in scenes]
            + [f'#visit\t{ar}\t{rule}' for ar, rule in visit_rows] + ['\t'.join((e.id, e.area, e.cat, e.name, e.rule)) for e in entries])
    text = '\n'.join(head + body) + '\n'
    notices = ('Notices for dm/games/0400486024DEC000/checklist.tsv.\n\nThe table is derived from the data of two MIT licensed projects:\n\n'
               f'1. Zelda Notes (https://github.com/Diefrttt/zelda-notes), commit {zn}\n\n{licenses[0].rstrip()}\n\n'
               f"2. Hero's Chronicle (https://github.com/nicuvam/heros-chronicle), {NIGHTLY} {hc}\n\n{licenses[1].rstrip()}\n")

    # the report (spec story 53)
    cats: dict[str, int] = {}
    for e in entries:
        if not e.rule.startswith('none'): cats[e.cat] = cats.get(e.cat, 0) + 1
    rep = [f'oot_checklist: {build.name}', f'sources: zelda-notes {zn[:12]}, heros-chronicle {NIGHTLY} {hc[:12]}']
    for c in sorted(cats, key=lambda c: order[c]): rep.append(f'{c} {cats[c]}')
    rep.append(f'total {sum(cats.values())}')
    src = {k: sum(1 for e in entries if e.src == k) for k in RULE_SOURCES}
    rep.append('rule sources: ' + ', '.join(f'{k} {v}' for k, v in src.items()))
    for c in MAP_CATEGORIES:
        per = {k: sum(1 for e in entries if e.cat == c and e.src == k) for k in RULE_SOURCES}
        if any(per.values()): rep.append(f'rule sources {c}: ' + ', '.join(f'{k} {v}' for k, v in per.items() if v))
    rep.append(f'flag rules {src[SRC_NAMED]} (entries ticked from game-data flags, hand-picked in flag_rules.tsv)')
    fallback = [e for e in entries if e.src == SRC_NAMED and all(x.startswith('flag IsGet.') for x in (e.rule[4:].split(' | ') if e.rule.startswith('any ') else [e.rule]))]
    rep.append(f'fallback {len(fallback)} (have-the-item IsGet flag, no record of the source)')
    rep += [f'fallback {e.id} {e.name} ({e.area}, {e.cat}): {e.rule}' for e in fallback]
    rep.append(f'extra chests {sum(1 for e in entries if e.kind == "chest")}')
    rep.append(f'extra silver rupees {sum(1 for e in entries if e.kind == "silver")}')
    rep.append(f'disambiguated {by_spot + by_k} ({by_spot} by spot name, {by_k} by k of n)')
    rep.append(f'dropped {len(dropped)} ({n_cows} cows, {n_trapped} trapped chests)')
    rep += dropped
    kinds: dict[str, int] = {}
    for e in entries:
        if e.cat in UNTRACKED: kinds[e.cat] = kinds.get(e.cat, 0) + 1
    rep.append(f'untracked {len(untracked)} ({", ".join(f"{n} {c}" for c, n in sorted(kinds.items(), key=lambda x: order[x[0]]))})')
    rep += [f'untracked {what}: {why}' for what, why in untracked]
    rep.append(f'visit rows {len(visit_rows)}' + (f' (always listed, no game location: {", ".join(unvisited)})' if unvisited else ''))
    rep.append(f'exceptions {len(build.exceptions)}')
    for k, why in sorted(build.exceptions.items()): rep.append(f'exception zn:{k} {by_marker[k]["name"]}: {why}')
    for c in sorted(cats, key=lambda c: order[c]):
        i = img.get(c, '')
        path = f'data/icons/oot/{i[4:]}.svg' if i.startswith('OoT_') else ''
        rep.append(f'icon {c}: zelda-notes {path[11:]}' if path in zn_tree else f'icon {c}: none from zelda-notes ({i or "no icon name"})')
    # the community icons of the categories the table has, read at the pinned commit; checklist_icons.tsv records each file's hash for the pack-time tool
    icons: dict[str, bytes] = {}
    sums = ['# category\tfile\tsha256\tsource path (Hero\'s Chronicle, MIT; generated by dm/tools/oot_checklist.py; do not edit)']
    for c in sorted((c for c in build.community_icons if c in present), key=lambda c: order[c]):
        path = build.community_icons[c]
        try:
            data = show(hc_dir, hc, path)
        except ToolError as e:
            raise ToolError(f'the community icon of {c} ({path}) is not in Hero\'s Chronicle at {hc[:12]}: {e}') from e
        fname = f'{ca.slug(c)}.png'
        icons[fname] = data
        sums.append(f'{c}\t{fname}\t{sha256(data).hexdigest()}\t{path}')
        rep.append(f'community icon {c}: heros-chronicle {path}')
    icons['checklist_icons.tsv'] = ('\n'.join(sums) + '\n').encode('utf-8')
    return Result(text, notices, '\n'.join(rep) + '\n', icons)


def main(argv=None, build: Build | None = None) -> int:
    build = build or BUILD
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--zelda-notes', required=True, type=Path, help='the Zelda Notes clone')
    ap.add_argument('--heros-chronicle', required=True, type=Path, help="the Hero's Chronicle clone (read at origin/nightly)")
    ap.add_argument('--romfs', required=True, type=Path, help='extracted RomFS folder or RomFS.img')
    ap.add_argument('--notes', required=True, type=Path, help='folder of flag_rules.tsv, extra_chests.tsv, spot_names.tsv')
    ap.add_argument('--out', required=True, type=Path, help='the table to write (dm/games/<id>/checklist.tsv)')
    ap.add_argument('--notices', required=True, type=Path, help='the notices file to write')
    a = ap.parse_args(argv)
    try:
        res = build_table(a, build)
    except (ToolError, of.FormatError, oot_byml.BymlError, FileNotFoundError, KeyError, json.JSONDecodeError) as e:
        print(f'oot_checklist: {e!r}' if isinstance(e, KeyError) else f'oot_checklist: {e}', file=sys.stderr)
        return 1
    print(res.report, end='', flush=True)
    try:
        for p, data in ((a.out, res.text), (a.notices, res.notices)):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(data, encoding='utf-8')
        icons = a.out.parent / 'checklist_icons'
        shutil.rmtree(icons, ignore_errors=True)
        for name, data in res.icons.items():
            icons.mkdir(parents=True, exist_ok=True)
            (icons / name).write_bytes(data)
    except OSError as e:
        print(f'oot_checklist: cannot write {e.filename}: {e.strerror}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
