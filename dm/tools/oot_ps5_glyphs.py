#!/usr/bin/env python3
"""Build the PlayStation 5 button-prompt overlay for The Legend of Zelda: Ocarina of Time (0400486024DEC000, 1.1.1 / 1.1.3).

    oot_ps5_glyphs.py --romfs <RomFS folder or RomFS.img> --out <overlay folder> [--preview <folder>] [--astcenc <path>]

Redraws the game's own button prompts as PS5 glyphs in the game's art style and writes only the changed
files, at their RomFS paths, so the output folder is a `--romfs-overlay`:

  * the External font (`Font2/Scalable/External...bfotf.zs`): A B X Y L R ZL ZR + - and the stick presses
    (oot_glyph_font.py), decompressed with its zstd dictionary, unwrapped, edited, wrapped, recompressed;
  * `Common.bntx` (`UI/Layout2Archive/...bntx.zs`): the ocarina note plates and the action-HUD letter masks
    (oot_glyph_textures.py; ASTC needs ARM's astcenc, `brew install astc-encoder`);
  * `Common.blarc` (`UI/Layout2Archive/...blarc.zs`, the same folder): the action-command HUD's diamond is put in
    PlayStation order, Cross at the bottom and Circle right, Square left and Triangle top, the highlight with it
    (oot_glyph_layout.py; the four copies of `DoCommand_00.buil` in it, edited in place, same size);
  * the ResourceSizeTable, only when a changed file outgrew its entry: that entry alone is raised, keeping
    its type's overhead over the file (oot_formats.Restbl; an entry of the bare size makes the game refuse
    the file).

Left alone: the D-pad, sticks and stick directions, HOME, capture, the Zelda Notes icon and every other byte.
The mod only looks right with "Buttons by letter" (DM_PAD_LETTERS=1).

The table below belongs to this one build and is refused on any other: each of the five files read must have
the SHA-256 it had in the 1.1.1 RomFS (the font, pack and table are not UI files: they were only checked in
1.1.1, see the game note), every listed glyph and texture must be found and replaced, and the size table must
have an entry for each changed file.  Nothing is written unless everything succeeded (a size table left
by an earlier run that this run does not need is removed); the output is deterministic.  Needs fontTools,
zstandard, numpy, Pillow and texture2ddecoder (the shared tool venv).  The game files stay in the NSP folder:
nothing of them is stored in the repository.  Findings: the game note.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oot_formats as of            # noqa: E402
import oot_glyph_font as glyph_font         # noqa: E402
import oot_glyph_layout as glyph_layout     # noqa: E402
import oot_glyph_textures as glyph_textures  # noqa: E402

PACK = 'Pack/ZsDic.pack.zs'
FONT = 'Font2/Scalable/External.Nin_Ounce_NVN2.bfotf.zs'
BNTX = 'UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx.zs'
BLARC = 'UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.blarc.zs'
TABLE = 'System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs'


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class Build:
    name: str
    hashes: dict[str, str]          # every file read -> SHA-256 of the file as stored (compressed)
    glyphs: dict[int, str]          # code point -> symbol label; all must be replaced
    textures: tuple[str, ...]       # BNTX texture names; all must be replaced
    relayout: bool = True           # also put the action HUD's diamond in PlayStation order (the BLARC is then read)


BUILD = Build(
    name='Ocarina of Time 1.1.1 (v131072)',
    # SHA-256 of the files as stored in the v131072 RomFS (sizes 132,490 / 11,689 / 64,862,732 / 326,573 / 1,395,286 bytes)
    hashes={
        PACK: '1f35801d24503905093bb2f6634e5779c1413ca7e6756421160e44d996e60904',
        FONT: 'fb371ef34f505da2c16fcac49a764798143cb5368f4e6482fa4d16afaff3d578',
        BNTX: '26c9232bdbf5e2ad3431add5d92c90553f42bbb37aa4d3e901289c8cda5a0186',
        BLARC: '0e377658dfc5e68e21aad87c6fa77ea86df8b3261b65c70cb0e985138d67c4ef',
        TABLE: '15bd6f03ce65e943fea7e0c2fc7cee2a9548b54f06ba943bc58ebde6b1cac64e',
    },
    glyphs=dict(glyph_font.GLYPH_LABELS),
    textures=tuple(glyph_textures.PLATE_LABELS) + tuple(glyph_textures.MASK_LABELS),
)


def read_inputs(root: of.RomFS, build: Build) -> dict[str, bytes]:
    files, bad = {}, []
    for rel, want in build.hashes.items():
        if rel == BLARC and not build.relayout: continue
        try:
            data = root.read(rel)
        except FileNotFoundError:
            bad.append(f'{rel}: missing')
            continue
        if sha256(data).hexdigest() != want:
            bad.append(f'{rel}: not the {build.name} file')
        files[rel] = data
    if bad:
        raise ToolError(f'this RomFS is not {build.name}, which the prompt table was made for:\n  ' + '\n  '.join(bad))
    return files


def main(argv=None, build: Build | None = None) -> int:
    build = build or BUILD
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--romfs', required=True, type=Path, help='extracted RomFS folder or RomFS.img')
    ap.add_argument('--out', required=True, type=Path, help='overlay folder to write (use as --romfs-overlay)')
    ap.add_argument('--preview', type=Path, help='also write PNGs of each changed glyph and texture here')
    ap.add_argument('--astcenc', help="path of ARM's astcenc (default: PATH, then the Python venv's bin)")
    a = ap.parse_args(argv)
    try:
        lines, outputs, preview = _build(a, build)
    except (ToolError, of.FormatError, FileNotFoundError, glyph_textures.EncoderError) as e:
        print(f'oot_ps5_glyphs: {e}', file=sys.stderr)
        return 1
    print('\n'.join(lines), flush=True)       # the report first: a folder that cannot be written still shows what was built
    try:
        if a.preview:                           # before --out: a preview that fails leaves no overlay
            a.preview.mkdir(parents=True, exist_ok=True)
            for name, save in preview.items():
                save(a.preview / name)
                print(f'preview {a.preview / name}')
        for rel, data in outputs.items():
            p = a.out / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print(f'wrote {rel} ({len(data):,} bytes)')
        if TABLE not in outputs:
            (a.out / TABLE).unlink(missing_ok=True)
    except OSError as e:
        print(f'oot_ps5_glyphs: cannot write {e.filename or a.out}: {e}', file=sys.stderr)
        return 1
    return 0


def _build(a, build: Build):
    root = of.RomFS(a.romfs)
    files = read_inputs(root, build)
    dicts = of.load_dicts(files[PACK])
    lines: list[str] = []
    preview: dict = {}
    # font
    zs = files[FONT]
    old_font = of.zs_decompress(zs, dicts)
    wrapper, otf = of.bfotf_unwrap(old_font)
    new_otf, done = glyph_font.replace_glyphs(otf, build.glyphs)
    missing = sorted(set(build.glyphs) - {cp for cp, _ in done})
    if missing:
        raise ToolError('glyphs not found or not the expected shape in the font: ' + ' '.join(f'U+{cp:04X}' for cp in missing))
    lines += [f'replaced glyph U+{cp:04X} {label}' for cp, label in done]
    new_font = of.bfotf_wrap(wrapper, new_otf)
    preview['font_preview.png'] = lambda p: glyph_font.preview_sheet(otf, new_otf, [cp for cp, _ in done]).save(p)
    # textures
    old_bntx = of.zs_decompress(files[BNTX], dicts)
    encoder = glyph_textures.find_astcenc(a.astcenc) or a.astcenc      # a bad --astcenc stays, for its error message
    new_bntx, names = glyph_textures.replace_glyph_textures(old_bntx, encoder)
    missing = sorted(set(build.textures) - set(names))
    if missing:
        raise ToolError('textures not found in the BNTX: ' + ' '.join(missing))
    lines += [f'replaced texture {n}' for n in names]
    preview['textures.png'] = lambda p: glyph_textures.preview_sheet(old_bntx, new_bntx, names, p)
    # action HUD layout
    old_blarc = None
    if build.relayout:
        old_blarc = of.zs_decompress(files[BLARC], dicts)
        new_blarc, lines_l = glyph_layout.replace_layouts(old_blarc)
        lines += [f'relaid out the action HUD diamond: {n}' for n in lines_l]
        preview['action_hud_layout.png'] = lambda p: glyph_layout.preview_sheet(
            of.sarc_files(old_blarc)[glyph_layout.LAYOUT], of.sarc_files(new_blarc)[glyph_layout.LAYOUT], p)
    # size table
    table = of.Restbl(of.zs_decompress(files[TABLE], dicts))
    outputs = {FONT: of.zs_compress(new_font, dicts, of.frame_dict_id(zs)),
               BNTX: of.zs_compress(new_bntx, dicts, of.frame_dict_id(files[BNTX]))}
    raised = []
    changed = [(FONT, old_font, new_font), (BNTX, old_bntx, new_bntx)]
    if build.relayout:
        outputs[BLARC] = of.zs_compress(new_blarc, dicts, of.frame_dict_id(files[BLARC]))
        changed.append((BLARC, old_blarc, new_blarc))
    for rel, old, new in changed:
        entry = table.get(rel)
        if entry is None:
            raise ToolError(f'the size table has no entry for {rel}')
        if table.fit(rel, len(old), len(new)):
            raised.append(f'raised {rel[:-3]} in the size table: {entry:,} -> {table.get(rel):,} (file {len(old):,} -> {len(new):,})')
    if raised:
        lines += raised
        outputs[TABLE] = of.zs_compress(table.pack(), dicts, of.frame_dict_id(files[TABLE]))
        lines.append('size table: written')
    else:
        lines.append('size table: not written (every entry already holds the new size)')
    return lines, outputs, preview


if __name__ == '__main__':
    sys.exit(main())
