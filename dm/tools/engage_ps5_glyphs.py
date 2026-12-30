#!/usr/bin/env python3
"""Build the PlayStation 5 button-prompt overlay for Fire Emblem Engage 2.0.0 (0100A6301214E000, v327680).

    engage_ps5_glyphs.py --romfs <RomFS folder or RomFS.img> --out <overlay folder> [--preview <folder>] [--verify]

Redraws Engage's own button prompts (A B X Y L R ZL ZR Plus Minus and the stick clicks) as PS5
glyphs (ps5_glyphs.py) in three places and writes only the changed bundles, at their RomFS paths, so
the output folder is a `--romfs-overlay`:

  * atlas `Button_Filled` (KeyHelp footers and most screens), translucent plates;
  * atlas `Button` (outline only, tinted by the game);
  * the TextMeshPro `System` sprite sheet (inline icons in text).

Left alone: the D-pad and ArrowKey, StickL / StickR (stick movement), Home, Capture, and the
Muscle Exercises stick textures.  The mod only looks right with "Buttons by letter" (DM_PAD_LETTERS=1).

The table below belongs to this one build and is refused on any other: every bundle read must have
the SHA-256 it had in the 2.0.0 RomFS (nothing is written otherwise), and bundle_sprites.py then
needs every listed sprite in its bundle.  Nothing is written unless everything succeeded; the output is
deterministic.  Needs UnityPy and Pillow (the shared tool venv).  The game files stay in the NSP
folder: nothing of them is stored in the repository.  Findings: the work folder's ps5_glyphs/notes.md
and the game note.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle_sprites   # noqa: E402  (loads unitypy_safe before any UnityPy import)
import ps5_glyphs       # noqa: E402
import romfs            # noqa: E402

AA = 'Data/StreamingAssets/aa/Switch/fe_assets_ui/icon/'
FILLED = AA + 'buttonoutline/button_filled.bundle'
OUTLINE = AA + 'button/button.bundle'
SHEET = AA + 'spritetexture/system.bundle'
SHEET_ASSET = AA + 'spriteassets/system.bundle'    # the TMP sprite asset: read for the check, not changed

# Sprites replaced in the atlases (every one is a 48x48 sprite; Button has no StickLPush).
FACE = ['A', 'B', 'X', 'Y', 'L', 'R', 'ZL', 'ZR', 'Plus', 'Minus']


@dataclass(frozen=True)
class Atlas:
    """A sprite atlas bundle: which of its sprites are redrawn, in which style."""
    bundle: str
    style: str                  # ps5_glyphs style: 'filled' or 'outline'
    sprites: tuple[str, ...]


@dataclass(frozen=True)
class Sheet:
    """A texture holding glyph cells (TextMeshPro sprite sheet), redrawn cell by cell."""
    bundle: str
    texture: str
    cells: dict[str, tuple[int, int]]       # glyph name -> (x, y) of its CELL x CELL cell, origin bottom-left


@dataclass(frozen=True)
class Build:
    name: str
    bundle_hashes: dict[str, str]           # every bundle read -> its SHA-256 in this build
    atlases: tuple[Atlas, ...]
    sheet: Sheet


BUILD = Build(
    name='Fire Emblem Engage 2.0.0 (v327680)',
    # SHA-256 of the bundles the table was made from (sizes 32,532 / 18,931 / 144,446 / 24,017 bytes)
    bundle_hashes={
        FILLED: 'dd2403fb36320b1a6cd833972ac393f65b73fb121320389691b203990d9bf9c1',
        OUTLINE: 'bccf7e9961ab8ddfe6c06a01617ebb8a339c853c404a090400e4433678c5ed87',
        SHEET: '26b3978c9bbfae69261c2187c4c2ffd8833d85fe790819e1a5552c4531b3586a',
        SHEET_ASSET: '2ecb384fed2cba84d7441290f7eedc31dc3f73bba94012deaf7d699887938ae1',
    },
    atlases=(
        Atlas(FILLED, 'filled', tuple(FACE + ['StickLPush', 'StickRPush'])),
        Atlas(OUTLINE, 'outline', tuple(FACE + ['StickRPush'])),
    ),
    # TMP glyph cells (48x48) of texture `System` (2048x256, origin bottom-left); no StickLPush glyph exists
    sheet=Sheet(SHEET, 'System', {
        'A': (1, 207), 'B': (201, 207), 'L': (801, 157), 'Minus': (1301, 157), 'Plus': (1701, 157),
        'R': (1851, 157), 'StickRPush': (1051, 107), 'X': (1351, 107), 'Y': (1401, 107),
        'ZL': (1451, 107), 'ZR': (1501, 107)}),
)
CELL = 48


def open_romfs(arg: Path):
    """A path object for the RomFS folder or the RomFS.img image (read in place)."""
    p = romfs.Path(arg)
    if not p.exists():
        raise bundle_sprites.ToolError(f'{arg}: not found')
    return p


def check_build(root) -> None:
    bad = []
    for rel, want in BUILD.bundle_hashes.items():
        f = root / rel
        if not f.is_file():
            bad.append(f'{rel}: missing')
        elif sha256(f.read_bytes()).hexdigest() != want:
            bad.append(f'{rel}: not the {BUILD.name} file')
    if bad:
        raise bundle_sprites.ToolError(
            f'this RomFS is not {BUILD.name}, which the prompt table was made for:\n  ' + '\n  '.join(bad))


def table_rows(art: Path) -> list[str]:
    """Render every glyph to PNGs under `art`; the rows of the bundle_sprites table."""
    rows = []
    for atlas in BUILD.atlases:
        for n in atlas.sprites:
            png = art / f'{atlas.style}_{n}.png'
            ps5_glyphs.render_glyph(n, atlas.style, CELL).save(png)
            rows.append(f'{atlas.bundle}\t{n}\t{png.name}')
    sheet = BUILD.sheet
    for n, (x, y) in sheet.cells.items():
        png = art / f'sheet_{n}.png'
        ps5_glyphs.render_glyph(n, 'outline', CELL).save(png)
        rows.append(f'{sheet.bundle}\t{sheet.texture}@{x},{y},{CELL},{CELL}\t{png.name}')
    return rows


def build(root, out: Path) -> list[str]:
    check_build(root)
    with tempfile.TemporaryDirectory() as t:
        art = Path(t)
        table = art / 'table.tsv'
        table.write_text('\n'.join(table_rows(art)) + '\n')
        return bundle_sprites.run(root, table, out)


def changed_bundles(out: Path) -> list[str]:
    """RomFS paths of the build's bundles present in the overlay `out`, sorted."""
    return sorted(p for p in BUILD.bundle_hashes if (out / p).is_file())


def compression_mode(bundle: bytes) -> int:
    """The compression bits of a UnityFS header's flags word (after the signature, the version and two version strings)."""
    pos = bundle.index(b'\0') + 1 + 4
    pos = bundle.index(b'\0', pos) + 1
    pos = bundle.index(b'\0', pos) + 1
    return struct.unpack_from('>I', bundle, pos + 16)[0] & 0x3f


TEXTURE_KEYS = ('m_Name', 'm_Width', 'm_Height', 'm_TextureFormat', 'm_MipCount', 'm_CompleteImageSize',
                'm_ColorSpace', 'm_PlatformBlob', 'm_ImageCount', 'm_StreamData')


def texture_problems(path_id: int, source_obj, output_obj) -> list[str]:
    """Texture2D fields the loader reads that differ (the pixels are expected to)."""
    source, output = source_obj.parse_as_dict(), output_obj.parse_as_dict()
    return [f'Texture2D {source["m_Name"]!r} path_id {path_id}: {k} {source.get(k)!r} -> {output.get(k)!r}'
            for k in TEXTURE_KEYS if source.get(k) != output.get(k)]


def object_problems(source_objects: dict, output_objects: dict) -> list[str]:
    """The object set (path_id, type) differing, or an object other than a texture's pixels having changed."""
    if {k: v.type.name for k, v in source_objects.items()} != {k: v.type.name for k, v in output_objects.items()}:
        return ['object set (path_id, type) differs']
    problems = []
    for path_id, source_obj in source_objects.items():
        output_obj = output_objects[path_id]
        if source_obj.type.name == 'Texture2D':
            problems += texture_problems(path_id, source_obj, output_obj)
        elif source_obj.get_raw_data() != output_obj.get_raw_data():
            problems.append(f'{source_obj.type.name} path_id {path_id} changed')
    return problems


def external_problems(source_env, output_env) -> list[str]:
    def by_name(env):
        return sorted(env.assets, key=lambda f: f.name)
    return [f'{src.name}: external references differ'
            for src, out in zip(by_name(source_env), by_name(output_env))
            if [e.path for e in src.externals] != [e.path for e in out.externals]]


def bundle_problems(source_bytes: bytes, output_bytes: bytes) -> tuple[list[str], list[str], int]:
    """(problems, internal file names, object count) of an output bundle against its source."""
    problems = []
    if compression_mode(source_bytes) != compression_mode(output_bytes):
        problems.append('compression mode differs')
    source_env = bundle_sprites.UnityPy.load(source_bytes)
    output_env = bundle_sprites.UnityPy.load(output_bytes)
    source_files, output_files = sorted(source_env.file.files), sorted(output_env.file.files)
    if source_files != output_files:
        problems.append(f'internal files differ: {source_files} vs {output_files}')
    source_objects = {o.path_id: o for o in source_env.objects}
    problems += object_problems(source_objects, {o.path_id: o for o in output_env.objects})
    problems += external_problems(source_env, output_env)
    return problems, source_files, len(source_objects)


def verify(root, out: Path) -> list[str]:
    """What the game's loader needs from a changed bundle, checked on the output against the source:
    the same internal file names (CAB), the same compression mode, the same objects (path_id and type), the
    same external references, every non-texture object byte for byte, and each texture with the same
    format, size, mip count and stream size.  Returns one line per bundle."""
    lines = []
    for rel in changed_bundles(out):
        problems, files, objects = bundle_problems((root / rel).read_bytes(), (out / rel).read_bytes())
        if problems:
            raise bundle_sprites.ToolError(f'{rel}: output is not loadable like the source:\n  ' + '\n  '.join(problems))
        lines.append(f'{rel}: {objects} objects, internal files {files}, same ids/refs/compression')
    return lines


def preview(out: Path, folder: Path) -> list[Path]:
    """PNGs of the changed atlases and sheet, decoded from the overlay (dark backdrop for the translucent plates)."""
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for rel in changed_bundles(out):
        env = bundle_sprites.UnityPy.load((out / rel).read_bytes())
        for o in env.objects:
            if o.type.name == 'Texture2D':
                im = o.read().image.convert('RGBA')
                back = Image.new('RGBA', im.size, (38, 66, 112, 255))
                dst = folder / f'{Path(rel).parent.name}_{o.peek_name()[:40]}.png'.replace(' ', '_')
                Image.alpha_composite(back, im).convert('RGB').save(dst)
                paths.append(dst)
    return paths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--romfs', required=True, type=Path, help='extracted RomFS folder or RomFS.img')
    ap.add_argument('--out', required=True, type=Path, help='overlay folder to write (use as --romfs-overlay)')
    ap.add_argument('--preview', type=Path, help='also write a PNG of each changed texture here')
    ap.add_argument('--verify', action='store_true', help='check the output bundles against the source (names, ids, references)')
    a = ap.parse_args(argv)
    try:
        done = build(open_romfs(a.romfs), a.out)
        for line in done:
            print(f'replaced {line}')
        print(f'{len(done)} sprite(s) in {len({d.split(":")[0] for d in done})} bundle(s) written under {a.out}')
        if a.verify:
            for line in verify(open_romfs(a.romfs), a.out):
                print(f'verified {line}')
    except bundle_sprites.ToolError as e:
        print(f'engage_ps5_glyphs: {e}', file=sys.stderr)
        return 1
    if a.preview:
        for p in preview(a.out, a.preview):
            print(f'preview {p}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
