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
    the SHA-256 it had in 1.1.1);
  * the research result files of the checklist work (`--notes`): `flag_rules.tsv` (the rule of each entry whose Zelda Notes id is shared or
    not a number), `extra_chests.tsv` (the dungeon chests Zelda Notes lacks) and `spot_names.tsv` (names that tell duplicates apart).

Beside the table it writes `checklist_icons/` (the community icons of the categories the table has, from Hero's Chronicle at the pinned commit, and
`checklist_icons.tsv` with each file's SHA-256): the pack-time tool oot_checklist_assets.py uses them where the game has no picture.

Output: one TSV (the grammar of dm/host/checklist.h ck_parse: id, area, category, name, rule, plus `#scene` rows) and a notices file with both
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
NIGHTLY = 'origin/nightly'
# the two dungeons Zelda Notes lacks chests and silver rupees of: scene (Banc folder) -> the area their entries get (as Zelda Notes' chests there)
EXTRA_SCENES = {'GerudoTrainingGround': "Gerudo's Fortress", 'InsideGanonCastle': "Ganon's Castle"}
# the categories of the checklist (Zelda Notes' names; its two "Weapons" categories are one here)
INCLUDED = ('Gold Skulltulas', 'Heart Pieces', 'Heart Containers', 'Silver Rupees', 'Small Keys', 'Boss Keys', 'Dungeon Maps', 'Compasses',
            'Other Treasure', 'Tools & Quest Items', 'Capacity & Upgrades', 'Weapons', 'Equipment & Tools', 'Armor & Shields', 'Shields', 'Masks',
            'Bottles', 'Spells', 'Ocarina Songs', 'Fairy Thoughts', 'Business Scrubs', 'Big Poes', 'Cows', 'Magic Bean Spots', 'Minigames')
CHEST_CATEGORIES = INCLUDED
# what the checklist lists but cannot tick, by category: the reason is the table's `none` text and the report's; and what it leaves out, with why
UNTRACKED = {'Business Scrubs': 'the game keeps a record per scrub but which one means bought is not known',
             'Minigames': 'the game records only that the facility is open, not the prize won'}
DROPPED_CATEGORIES = {'Cows': 'cows give milk again on every visit and the game keeps no record of them'}
# categories whose ids are still read as `collected` without being checked against the collected-placement table: their rules come from the map files (ticket 03 of
# .scratch/oot-checklist-ticks); empty this when that lands, so that no row keeps a collected id the game does not record
UNRESOLVED_CATEGORIES = ('Heart Pieces', 'Big Poes', 'Magic Bean Spots', 'Fairy Thoughts')
TRAPPED_CHEST = 'Obj_TBox_A_04'      # a treasure box that holds nothing (a trap)
SPOT_CONFIDENCE = ('exact', 'high', 'medium')          # a "low" spot name is a guess and is not used
HC_CHEST_CONFIDENCE = ('high', 'medium')
LON_LON = dict(minX=123.5, maxX=133.8, minY=-152.5, maxY=-145.8)      # Zelda Notes' resolveMarkerArea


class ToolError(RuntimeError):
    pass


def _banc(scene: str, kind: str) -> str:
    return f'Banc/{scene}/{scene}_{kind}.bcett.byml.zs'


@dataclass(frozen=True)
class Build:
    name: str
    zn_commit: str                  # a commit id or its prefix (at least 7 characters)
    hc_commit: str                  # the commit origin/nightly must be at
    romfs_hashes: dict[str, str]    # every RomFS file read -> SHA-256 of the file as stored (compressed)
    exceptions: dict[str, str] = field(default_factory=dict)      # Zelda Notes marker id -> why it cannot be ticked (shown without a tick, not counted)
    community_icons: dict[str, str] = field(default_factory=dict)  # category -> a PNG of Hero's Chronicle at its pinned commit, the category's icon where the game has none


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
    },
    exceptions={},
    # the game has no picture for these (oot_checklist_assets.py has its own for the others); Zelda Notes' SVGs of the same things are not used: nothing here rasterizes them
    # (Hero's Chronicle's poe.png and scrub.png are on its stable branch only, not at the pinned nightly commit)
    community_icons={'Silver Rupees': 'icons/silver.png', 'Fairy Thoughts': 'icons/panel/fairy-thought.png'},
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
    src: str = ''                   # where the rule came from: chest struct, collected table, named flag, none


# ---- rules ------------------------------------------------------------------------------------------

_ATOM = re.compile(r'(collected \d{1,20}|flag [A-Za-z0-9_.]+|atleast [A-Za-z0-9_.]+ \d+)')
_HASH = re.compile(r'0x[0-9a-f]{1,8}')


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


def check_rule(rule: str, what: str) -> str:
    alts = rule[4:].split(' | ') if rule.startswith('any ') else [rule]
    if rule.startswith('any ') and len(alts) < 2 or len(alts) > 8 or not all(_ATOM.fullmatch(a) for a in alts):
        raise ToolError(f'{what}: bad rule {rule!r}')
    for a in alts:
        if a.startswith('collected ') and int(a[10:]) >= 2 ** 64: raise ToolError(f'{what}: id does not fit in 64 bits in {rule!r}')
        w = a.split(' ')
        if w[0] != 'collected' and w[1].startswith('0x') and not _HASH.fullmatch(w[1]): raise ToolError(f'{what}: {w[1]!r} is not 1 to 8 lower-case hex digits in {rule!r}')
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
        except (KeyError, TypeError) as e:
            raise ToolError(f'GameDataList has not the layout the tool reads: {e!r}') from e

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
            h = int(w[1], 16) if w[1].startswith('0x') else mm3(w[1])
            kind, have = ('flag', self.bools) if w[0] == 'flag' else ('atleast', self.ints)
            if h not in have:
                other = 'an Int' if h in self.ints else 'a Bool' if h in self.bools else None
                raise ToolError(f'{what}: {w[1]} (0x{h:08x}) is not a {"Bool" if kind == "flag" else "Int"} of GameDataList' + (f' (it is {other})' if other else ''))
        return rule


# ---- the RomFS ----------------------------------------------------------------------------------------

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
            out.append({'gyaml': a['Gyaml'], 'hash': a['Hash'], 'kind': kind})
    return out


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
        recorded = trackable and (chest or g in gd.placements or cat_name[m['cat']] in UNRESOLVED_CATEGORIES)
        if recorded:
            if m['id'] in flag or m['id'] in build.exceptions:
                raise ToolError(f'marker {m["id"]} ({name}) has a unique id and needs no rule, but flag_rules.tsv or the exception list has one')
            rule = chest
            src = 'chest struct' if rule else 'collected table'
            rule = rule or f'collected {g}'
        elif m['id'] in flag and m['id'] in build.exceptions:
            raise ToolError(f'marker {m["id"]} ({name}) is both ruled and an exception')
        elif m['id'] in flag:
            rule, src = flag[m['id']], 'named flag'
            if re.fullmatch(r'collected \d+', rule) and gd.chest_flag(int(rule[10:]), f'marker {m["id"]} ({name})'):    # a chest whose id is shared: its own flag, not the table
                rule, src = gd.chest_flag(int(rule[10:]), name), 'chest struct'
            elif rule.startswith('collected') or ' collected ' in rule: src = 'collected table'
        elif m['id'] in build.exceptions:
            rule = 'none ' + text_ok(build.exceptions[m['id']], f'exception {m["id"]}')
            src = 'none'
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
        entries.append(Entry(f'xc:{cid}', text_ok(r['area'], f'chest {cid} area'), r['category'], text_ok(r['name'], f'chest {cid}'), rule, 'chest', src='chest struct',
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
        entries.append(Entry(f'xs:{m.group(1)}.{num}', EXTRA_SCENES[scene], 'Silver Rupees', f'Silver Rupee (No. {num})', rule, 'silver', src='collected table', order=(2, n)))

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
        '# notes of the checklist research (flag rules, dungeon chests, spot names).',
        '# Both sources are MIT licensed: their notices are in checklist_NOTICES.txt.',
        '# Columns: id, area, category, name, rule (grammar: dm/host/checklist.h). Sorted by area (scene order), category (Zelda Notes menu order), name.',
    ]
    present = {e.cat for e in entries}
    body = [f'#category\t{c}' for c in sorted(present, key=lambda c: order[c])] + [f'#scene\t{s}\t{ar}' for s, ar in scenes] + ['\t'.join((e.id, e.area, e.cat, e.name, e.rule)) for e in entries]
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
    src = {k: sum(1 for e in entries if e.src == k) for k in ('chest struct', 'collected table', 'named flag')}
    rep.append('rule sources: ' + ', '.join(f'{k} {v}' for k, v in src.items()))
    rep.append(f'flag rules {src["named flag"]} (entries ticked from game-data flags, hand-picked in flag_rules.tsv)')
    fallback = [e for e in entries if e.src == 'named flag' and all(x.startswith('flag IsGet.') for x in (e.rule[4:].split(' | ') if e.rule.startswith('any ') else [e.rule]))]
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
