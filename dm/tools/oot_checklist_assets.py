#!/usr/bin/env python3
"""Pack-time assets of the Ocarina of Time Checklist tab (0400486024DEC000, 1.1.1): the category icons and the UI font, into the build folder.

    oot_checklist_assets.py --romfs <RomFS folder or RomFS.img> --profile <dm/games/0400486024DEC000> --out <folder>

Reads the profile's `checklist.tsv` (the categories, from its `#category` rows, else in order of first appearance) and writes to --out:

  * `checklist.tsv`, `checklist_NOTICES.txt`   the profile's table and the notices of the community data it carries, so the folder is the whole input of the host;
  * `icons/<slug>.png`   one square RGBA picture per category that has one, and `icons.tsv` (category, source, file, detail; one row per category in table order):
      game             the game's own picture (`Build.textures`: a texture of UI/Layout2Archive/Common...bntx.zs, ASTC, cropped to its picture and padded to a square);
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
from dataclasses import dataclass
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
SIDE = 256                  # largest icon edge written


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class Build:
    name: str
    hashes: dict[str, str]          # every RomFS file read -> SHA-256 of the file as stored (compressed)
    textures: dict[str, str]        # category -> texture of the BNTX
    fonts: dict[str, str]           # output file -> RomFS path of a bfotf


BUILD = Build(
    name='Ocarina of Time 1.1.1 (v131072)',
    hashes={
        PACK: '1f35801d24503905093bb2f6634e5779c1413ca7e6756421160e44d996e60904',
        BNTX: '26c9232bdbf5e2ad3431add5d92c90553f42bbb37aa4d3e901289c8cda5a0186',
        FONTS + 'CetraDisplayPro-Regular.Nin_Ounce_NVN2.bfotf.zs': '0f1aa693fb8dc9aa55acefd1aa822ad0d39775ace3f80d8f022ecc52dc957623',
        FONTS + 'CetraDisplayPro-Medium.Nin_Ounce_NVN2.bfotf.zs': '1b446b5383f3bfc309edceb8de989c05e8cdc68720823380ff5a1915484325de',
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
        'Small Keys': 'MapIconDoor_01',
        'Boss Keys': 'MapIconBoss_01',
    },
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
        for cat, name in build.textures.items():
            if name not in tex: raise ToolError(f'texture {name} (the picture of {cat}) is not in the BNTX')
            px = gt.decode_texture(bntx, tex[name])
            if px.ndim != 3: raise ToolError(f'texture {name} is {tex[name]["fmts"]}, not a colour picture')
            pictures[cat] = square_png(Image.fromarray(px, 'RGBA'))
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
            rows.append(f'{cat}\tgame\ticons/{slug(cat)}.png\t{build.textures[cat]}')
            lines.append(f'icon {cat}: game {build.textures[cat]}')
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
