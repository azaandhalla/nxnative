#!/usr/bin/env python3
"""Pack-time assets of the Ocarina of Time Checklist tab (0400486024DEC000, 1.1.1): the category icons and the UI font, into the build folder.

    oot_checklist_assets.py --romfs <RomFS folder or RomFS.img> --profile <dm/games/0400486024DEC000> --out <folder>

Reads the profile's `checklist.tsv` (the categories, from its `#category` rows, else in order of first appearance) and writes to --out:

  * `checklist.tsv`, `checklist_NOTICES.txt`   the profile's table and the notices of the community data it carries, so the folder is the whole input of the host;
  * `icons/<slug>.png`   one square RGBA picture per category that has one, and `icons.tsv` (category, source, file, detail; one row per category in table order):
      game             the game's own picture, cropped to its picture and padded to a square: a map or menu icon of UI/Layout2Archive/Common...bntx.zs
                       (`Build.textures`), else an item icon of the pause menu (`Build.item_icons`: UI/Tex/Icon/<name>.bntx.zs, one ASTC texture of that name), redrawn flat as the
                       map icons are (their own colours cut to a few flat ones, inside the outline colour of `Build.flat_from`) so the two kinds look alike;
      heros-chronicle  the community icon of `checklist_icons/` in the profile (MIT, made by oot_checklist.py from the pinned Hero's Chronicle commit; the file's
                       SHA-256 is recorded in `checklist_icons.tsv` beside it and checked here);
      text             none: the host draws the category's name only.
    The game wins over the community.  The report names the source of every category (spec story 12);
  * `font.otf`, `font_medium.otf`   the game's UI body font (Cetra Display Pro Regular and Medium, the faces the pause menu's text uses: Font2/Font.Product.100.bfarc)
    unwrapped from its bfotf, for the views (`Build.fonts`).

The game files of this table belong to the 1.1.1 build: each RomFS file read must have the SHA-256 it had there.  On another build the game icons and the
fonts are left out (a [RED] line says so; the community icons and the table are still written) because the pack must not fail on a game this table does not
know.  A texture or font the build names that the files lack is an error (exit 1, nothing written).  A profile without a table writes nothing.  The output is
deterministic and replaces what an earlier run left.  Needs numpy, Pillow, texture2ddecoder and zstandard (the shared tool venv).  The game files stay in the NSP
folder: nothing of them is stored in the repository.  Findings: the game note.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import io
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oot_formats as of            # noqa: E402

PACK = 'Pack/ZsDic.pack.zs'
BNTX = 'UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx.zs'
FONTS = 'Font2/Scalable/'
ICONS = 'UI/Tex/Icon/'      # the pause menu's item pictures, one texture per file
SIDE = 256                  # largest icon edge written


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class Build:
    name: str
    hashes: dict[str, str]          # every RomFS file read -> SHA-256 of the file as stored (compressed)
    textures: dict[str, str]        # category -> texture of the BNTX
    fonts: dict[str, str]           # output file -> RomFS path of a bfotf
    item_icons: dict[str, str] = field(default_factory=dict)       # category -> item icon (ICONS + name + '.bntx.zs'), for a category textures lacks
    flat_from: str = ''             # a map icon of the BNTX whose outline colour the item icons are redrawn with (flat_style), so they sit with the map icons; '' = as rendered


BUILD = Build(
    name='Ocarina of Time 1.1.1 (v131072)',
    hashes={
        PACK: '1f35801d24503905093bb2f6634e5779c1413ca7e6756421160e44d996e60904',
        BNTX: '26c9232bdbf5e2ad3431add5d92c90553f42bbb37aa4d3e901289c8cda5a0186',
        FONTS + 'CetraDisplayPro-Regular.Nin_Ounce_NVN2.bfotf.zs': '0f1aa693fb8dc9aa55acefd1aa822ad0d39775ace3f80d8f022ecc52dc957623',
        FONTS + 'CetraDisplayPro-Medium.Nin_Ounce_NVN2.bfotf.zs': '1b446b5383f3bfc309edceb8de989c05e8cdc68720823380ff5a1915484325de',
        ICONS + 'Item_Bottle_BigPoe.bntx.zs': 'e9c30c6213d5656a1b9e7b40717ddd42b030c1ca006d422529ef30a6b418648c',
        ICONS + 'Weapon_Sword_Master.bntx.zs': '16b35cd2ca003ff66fee8f1decdd0e78771989fc623b5770f8e557be01b0dd9f',
        ICONS + 'Armor_Adult_Goron.bntx.zs': '63e8dcec86d49f2c90188190687061507c2716acc7e65f64597db2aac0ad94df',
        ICONS + 'Item_ZeldaLetter.bntx.zs': '64728e1fea09bd00049a6aeb3e93d93944ded2cc6941d89f9c23dfe5181e84c9',
        ICONS + 'Item_BombBag_Large.bntx.zs': '59a766b70db5a3705b6d459fdb6a49b77094249a49f612f90aa63700e9fcfba2',
        ICONS + 'Weapon_Shield_Hylian.bntx.zs': 'cc8cb544fbc5beab8487ba3d1e98cbe47fcc25cc27ba3463ca8b68eda76cdc0f',
        ICONS + 'Item_Dungeon_Map.bntx.zs': 'b2df48292cc9be7a37973c31112e904c8bcb571cc6d4ff4943f790f83b712ccb',
        ICONS + 'Item_Dungeon_Compass.bntx.zs': '26110a742e76a6ed3a8e5ff3764db6cb5b3a911707e05f3bb5eede972ca26c84',
        ICONS + 'Item_Dungeon_SmallKey.bntx.zs': '601e3f14243a2e9573535ebf9e9dce604ae53f1e24495abcbbf28fcafb3bdcf0',
        ICONS + 'Item_Dungeon_BossKey.bntx.zs': '25d88a39d5a0f85920343e6dd56339298c88368567a6cbdedb9ac8615e5dc8ce',
        ICONS + 'Item_ScrubBusinessSeed.bntx.zs': '7a815c52388504997723121cfda78c2cf06dc5e1aa5bb7c4d51c6b7f3ba1b42e',
    },
    # the game's picture for a category (the map and menu icons of the Common BNTX); the others have a community icon or are text
    textures={
        'Gold Skulltulas': 'MapIconCollectSkullSign_00',
        'Heart Pieces': 'MapIconCollectHeartPiece_00',
        'Heart Containers': 'CollectHeartBase_00',
        'Bottles': 'NumDisplayBottleIcon_00',
        'Ocarina Songs': 'OcarinaMelodyIcon_00',
        'Minigames': 'MapIconMiniGameTarget_00',
        'Magic Bean Spots': 'MapIconMagicBean_00',
        'Masks': 'MapIconShopMask_00',
        'Spells': 'MapIconGreatFairy_00',
        'Other Treasure': 'MapIconTreasure_00',
        'Equipment & Tools': 'MapIconTreasure_00',
    },
    # the pause menu's picture of an item of the category, for those the Common BNTX has no icon for
    item_icons={
        'Big Poes': 'Item_Bottle_BigPoe',
        'Weapons': 'Weapon_Sword_Master',
        'Armor & Shields': 'Armor_Adult_Goron',
        'Tools & Quest Items': 'Item_ZeldaLetter',
        'Capacity & Upgrades': 'Item_BombBag_Large',
        'Shields': 'Weapon_Shield_Hylian',
        'Dungeon Maps': 'Item_Dungeon_Map',
        'Compasses': 'Item_Dungeon_Compass',
        'Small Keys': 'Item_Dungeon_SmallKey',
        'Boss Keys': 'Item_Dungeon_BossKey',
        'Business Scrubs': 'Item_ScrubBusinessSeed',          # the seed a scrub sells: the game has no picture of a scrub
    },
    flat_from='MapIconTreasure_00',
    fonts={'font.otf': FONTS + 'CetraDisplayPro-Regular.Nin_Ounce_NVN2.bfotf.zs', 'font_medium.otf': FONTS + 'CetraDisplayPro-Medium.Nin_Ounce_NVN2.bfotf.zs'},
)


def slug(category: str) -> str:
    return re.sub(r'[^a-z0-9]+', '_', category.lower()).strip('_')


def categories(table: str) -> list[str]:
    """The checklist's categories in the sidebar's order: the `#category` rows, else the order of first appearance of the entry rows."""
    ordered, seen = [], []
    for line in table.splitlines():
        if line.startswith('#category\t'):
            if line[10:] not in ordered: ordered.append(line[10:])
        elif line and not line.startswith('#'):
            f = line.split('\t')
            if len(f) > 2 and f[2] not in seen: seen.append(f[2])
    return [c for c in ordered if c in seen] + [c for c in seen if c not in ordered]


def square_png(rgba) -> bytes:
    """The picture of an RGBA image: cropped to its visible part, centred in a transparent square, at most SIDE px."""
    from PIL import Image
    im = rgba.convert('RGBA')
    box = im.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
    if box: im = im.crop(box)
    edge = max(im.size)
    sq = Image.new('RGBA', (edge, edge), (0, 0, 0, 0))
    sq.paste(im, ((edge - im.size[0]) // 2, (edge - im.size[1]) // 2))
    if edge > SIDE: sq = sq.resize((SIDE, SIDE), Image.LANCZOS)
    b = io.BytesIO()
    sq.save(b, 'PNG')
    return b.getvalue()


FLAT_COLOURS = 5           # colours an item keeps (the map icons are drawn in a few flat colours)
FLAT_OUTLINE = 0.035       # outline width, a fraction of the picture's larger edge


def outline_colour(ref) -> tuple[int, int, int]:
    """The outline colour of a map icon (RGBA array): the median colour of the darkest fifth of its opaque pixels."""
    import numpy as np
    px = ref[ref[..., 3] > 200][:, :3].astype(np.float64)
    if len(px) < 5: raise ToolError('the map icon of the flat style has no opaque pixels')
    px = px[np.argsort(px @ (0.299, 0.587, 0.114), kind='stable')]
    return tuple(int(v) for v in np.median(px[:max(1, len(px) // 5)], axis=0))


def flat_style(item, outline):
    """An item render (RGBA array) redrawn as the map icons are drawn: its own colours, smoothed, a little more saturated and cut to FLAT_COLOURS
    flat colours, inside an outline of the map icons' dark brown."""
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter
    im = Image.fromarray(item, 'RGBA')
    a = np.asarray(im.getchannel('A')) > 96
    k = max(3, round(max(item.shape[:2]) / 48) | 1)           # smoothing: the map icons have no fine detail
    rgb = ImageEnhance.Contrast(ImageEnhance.Color(im.convert('RGB').filter(ImageFilter.MedianFilter(k))).enhance(1.35)).enhance(1.1)
    out = np.zeros(item.shape, np.uint8)
    out[..., :3] = np.asarray(rgb.quantize(colors=FLAT_COLOURS, method=Image.Quantize.MEDIANCUT).convert('RGB'))
    out[..., 3] = np.where(a, 255, 0)
    r = max(1, round(FLAT_OUTLINE * max(item.shape[:2])))
    ring = np.asarray(Image.fromarray(np.where(a, 255, 0).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * r + 1))) > 0
    edge = ring & ~a
    out[edge, :3], out[edge, 3] = outline, 255
    return out


def game_files(root: of.RomFS, build: Build) -> tuple[dict[str, bytes] | None, list[str]]:
    """The build's RomFS files if every one is the 1.1.1 file, else (None, what differs)."""
    files, bad = {}, []
    for rel, want in build.hashes.items():
        try:
            data = root.read(rel)
        except FileNotFoundError:
            bad.append(f'{rel}: missing')
            continue
        if want and sha256(data).hexdigest() != want: bad.append(f'{rel}: not the {build.name} file')
        files[rel] = data
    return (None, bad) if bad else (files, [])


def make(a, build: Build):
    """Everything to write, as {relative path: bytes}, and the report lines."""
    profile = Path(a.profile)
    table_path = profile / 'checklist.tsv'
    if not table_path.is_file(): return {}, [f'oot_checklist_assets: {profile} has no checklist.tsv: nothing to do']
    table = table_path.read_text(encoding='utf-8')
    cats = categories(table)
    out: dict[str, bytes] = {'checklist.tsv': table.encode('utf-8')}
    notices = profile / 'checklist_NOTICES.txt'
    if notices.is_file(): out['checklist_NOTICES.txt'] = notices.read_bytes()
    lines = [f'oot_checklist_assets: {build.name}, {len(cats)} categories']

    game = None
    root = of.RomFS(a.romfs)
    game, bad = game_files(root, build)
    dicts = {}
    if game is None:
        lines.append('[RED] this RomFS is not ' + build.name + ': no game icons and no UI font (the table was made for it):')
        lines += ['  ' + b for b in bad]
    else:
        dicts = of.load_dicts(game[PACK])

    pictures: dict[str, bytes] = {}
    if game is not None:
        import oot_glyph_textures as gt
        from PIL import Image
        bntx = of.zs_decompress(game[BNTX], dicts)
        tex = {t['name']: t for t in of.bntx_textures(bntx)}
        def picture(cat, name, d, t, outline=None):
            if t is None: raise ToolError(f'texture {name} (the picture of {cat}) is not in the BNTX')
            px = gt.decode_texture(d, t)
            if px.ndim != 3: raise ToolError(f'texture {name} is {t["fmts"]}, not a colour picture')
            if outline: px = flat_style(px, outline)
            pictures[cat] = square_png(Image.fromarray(px, 'RGBA'))
            return px
        for cat, name in build.textures.items():
            picture(cat, name, bntx, tex.get(name))
        outline = None
        if build.flat_from:
            if build.flat_from not in tex: raise ToolError(f'texture {build.flat_from} (the colours of the item icons) is not in the BNTX')
            px = gt.decode_texture(bntx, tex[build.flat_from])
            if px.ndim != 3: raise ToolError(f'texture {build.flat_from} is {tex[build.flat_from]["fmts"]}, not a colour picture')
            outline = outline_colour(px)
        for cat, name in build.item_icons.items():
            if cat in build.textures: raise ToolError(f'{cat} has both a Common texture and an item icon')
            rel = ICONS + name + '.bntx.zs'
            if rel not in game: raise ToolError(f'{rel} (the picture of {cat}) has no SHA-256 in the build')
            d = of.zs_decompress(game[rel], dicts)
            ts = of.bntx_textures(d)
            if len(ts) != 1: raise ToolError(f'{ICONS}{name}.bntx.zs has {len(ts)} textures, not one')
            picture(cat, name, d, ts[0] if ts[0]['name'] == name else None, outline)
        for fname, rel in build.fonts.items():
            _, otf = of.bfotf_unwrap(of.zs_decompress(game[rel], dicts))
            out[fname] = otf

    community: dict[str, tuple[str, str, str]] = {}          # category -> (file, sha256, source path)
    cdir = profile / 'checklist_icons'
    if (cdir / 'checklist_icons.tsv').is_file():
        for l in (cdir / 'checklist_icons.tsv').read_text(encoding='utf-8').splitlines():
            f = l.split('\t')
            if l and not l.startswith('#') and len(f) == 4: community[f[0]] = (f[1], f[2], f[3])

    rows = ['# category\tsource\tfile\tdetail (generated by oot_checklist_assets.py)']
    for cat in cats:
        if cat in pictures:
            out[f'icons/{slug(cat)}.png'] = pictures[cat]
            name = build.textures.get(cat) or build.item_icons[cat]
            rows.append(f'{cat}\tgame\ticons/{slug(cat)}.png\t{name}')
            lines.append(f'icon {cat}: game {name}')
        elif cat in community:
            fname, want, src = community[cat]
            try:
                data = (cdir / fname).read_bytes()
            except OSError:
                data = b''
            if sha256(data).hexdigest() != want:
                lines.append(f'[RED] community icon of {cat} ({fname}) is not the file recorded in checklist_icons.tsv: text only')
            else:
                from PIL import Image
                out[f'icons/{slug(cat)}.png'] = square_png(Image.open(io.BytesIO(data)))
                rows.append(f'{cat}\theros-chronicle\ticons/{slug(cat)}.png\t{src}')
                lines.append(f'icon {cat}: heros-chronicle {src}')
                continue
            rows.append(f'{cat}\ttext\t\t')
        else:
            rows.append(f'{cat}\ttext\t\t')
            lines.append(f'icon {cat}: text')
            continue
    out['icons.tsv'] = ('\n'.join(rows) + '\n').encode('utf-8')
    counts = {s: sum(1 for r in rows[1:] if r.split('\t')[1] == s) for s in ('game', 'heros-chronicle', 'text')}
    lines.append('icons: ' + ', '.join(f'{n} {s}' for s, n in counts.items()))
    return out, lines


def main(argv=None, build: Build | None = None) -> int:
    build = build or BUILD
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--romfs', required=True, type=Path, help='extracted RomFS folder or RomFS.img')
    ap.add_argument('--profile', required=True, type=Path, help="the game's profile folder (dm/games/<id>): checklist.tsv, checklist_NOTICES.txt, checklist_icons/")
    ap.add_argument('--out', required=True, type=Path, help='the build folder to write')
    a = ap.parse_args(argv)
    try:
        files, lines = make(a, build)
    except (ToolError, of.FormatError, FileNotFoundError) as e:
        print(f'oot_checklist_assets: {e}', file=sys.stderr)
        return 1
    print('\n'.join(lines), flush=True)
    if not files: return 0
    try:
        for stale in ('icons', *build.fonts, 'icons.tsv', 'checklist.tsv', 'checklist_NOTICES.txt'):
            p = a.out / stale
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
        for rel, data in files.items():
            p = a.out / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
    except OSError as e:
        print(f'oot_checklist_assets: cannot write {e.filename or a.out}: {e.strerror}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
