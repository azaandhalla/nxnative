#!/usr/bin/env python3
"""Replace sprites (or whole textures) inside Unity asset bundles of an extracted RomFS.

    bundle_sprites.py --romfs <RomFS dir> --table <table.tsv> --out <overlay dir>

The table has one tab-separated row per replacement (blank lines and '#' lines are
skipped):

    <bundle path relative to the RomFS root> <TAB> <target> <TAB> <RGBA PNG>

where <target> is a Sprite name, a Texture2D name (the whole texture), or
<Texture2D name>@x,y,w,h (a rectangle of it in pixels, origin bottom-left, as in TextMeshPro
sprite sheets; it need not sit on block boundaries).

The PNG path is relative to the table file.  A sprite's image must have the sprite's
size (its m_Rect); the part that lands in the atlas (the sprite's textureRect at its
offset) is written over that rectangle of the atlas texture and nothing else.  A
Texture2D is replaced whole and its image must have the texture's size.

Output: every bundle that has a replacement is written under --out at the same
RomFS-relative path, with the same file name and the same compression; it is usable as a
LayeredFS-style overlay (--romfs-overlay).  All other objects stay as they were: sprites,
atlases and prefabs are byte for byte, and in the atlas texture only the 4x4 (or
whatever the format's block size) blocks that touch a replaced rectangle are re-encoded,
so pixels elsewhere do not change even though ASTC is lossy.  The tool fails closed:
if any listed bundle, sprite or texture is missing or unsupported it exits 1 and writes
nothing.  The output is deterministic.

Supported textures: ASTC (any block size), pixels in the bundle's .resS stream, plain or
Switch block-linear (platform blob), with any number of mip levels.  Each mip level is
patched the same way: the replacement is box-filtered down to the level, laid over the
decoded level, and only the blocks that touch it are re-encoded (a rectangle that shares a
block with neighbouring pixels keeps their decoded values as far as ASTC allows).  Textures
with pixels inline in the object, other formats, cube/array textures are refused.
Needs UnityPy and Pillow (the shared tool venv).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unitypy_safe   # noqa: E402  (before any other UnityPy import)

from PIL import Image   # noqa: E402
from UnityPy.enums import BuildTarget, TextureFormat   # noqa: E402
from UnityPy.export.Texture2DConverter import image_to_texture2d, parse_image_data   # noqa: E402
from UnityPy.helpers import TextureSwizzler   # noqa: E402
from UnityPy.streams import EndianBinaryReader   # noqa: E402

UnityPy = unitypy_safe.UnityPy


class ToolError(Exception):
    pass


@dataclass
class Row:
    bundle: str
    name: str
    image: Path


@dataclass
class Patch:
    """One rectangle of one texture to overwrite; Unity coordinates (origin bottom-left)."""
    label: str
    x: int
    y: int
    image: Image.Image   # RGBA, already cropped to the rectangle, Unity orientation (row 0 = bottom)


@dataclass
class TexturePatches:
    obj: object
    patches: list[Patch] = field(default_factory=list)


def read_table(path: Path) -> list[Row]:
    rows = []
    for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        cols = line.split('\t')
        if len(cols) != 3 or not all(c.strip() for c in cols):
            raise ToolError(f'{path}:{n}: expected "<bundle>\\t<name>\\t<png>"')
        rows.append(Row(cols[0].strip(), cols[1].strip(), path.parent / cols[2].strip()))
    if not rows:
        raise ToolError(f'{path}: no replacements listed')
    return rows


def freeze(v):
    """Hashable form of a typetree value (GUID dicts inside tuples)."""
    if isinstance(v, dict):
        return tuple(sorted((k, freeze(x)) for k, x in v.items()))
    if isinstance(v, (list, tuple)):
        return tuple(freeze(x) for x in v)
    return v


def local_pptr(pptr: dict, what: str) -> int:
    if pptr['m_FileID'] != 0:
        raise ToolError(f'{what} lives in another file (m_FileID {pptr["m_FileID"]})')
    return pptr['m_PathID']


def find_named(env, name: str, bundle: str):
    hits = []
    for obj in env.objects:
        if obj.type.name in ('Sprite', 'Texture2D') and obj.peek_name() == name:
            hits.append(obj)
    if not hits:
        raise ToolError(f'{bundle}: no Sprite or Texture2D named {name!r}')
    if len(hits) > 1:
        raise ToolError(f'{bundle}: {name!r} is ambiguous ({len(hits)} objects)')
    return hits[0]


def sprite_target(obj, bundle: str):
    """(texture object, atlas-space rect floats x,y,w,h, offset x,y, sprite size w,h)."""
    d = obj.parse_as_dict()
    rd = d['m_RD']
    sf = obj.assets_file
    if local_pptr(rd['texture'], 'sprite texture') == 0:
        atlas_id = local_pptr(d['m_SpriteAtlas'], 'sprite atlas')
        if atlas_id == 0 or atlas_id not in sf.objects:
            raise ToolError(f'{bundle}: sprite {d["m_Name"]!r} has no texture and no atlas')
        atlas = sf.objects[atlas_id].parse_as_dict()
        key = freeze(d['m_RenderDataKey'])
        for k, v in atlas['m_RenderDataMap']:
            if freeze(k) == key:
                rd = v
                break
        else:
            raise ToolError(f'{bundle}: sprite {d["m_Name"]!r} is not in its atlas render data')
    tex_id = local_pptr(rd['texture'], 'atlas texture')
    if tex_id not in sf.objects or sf.objects[tex_id].type.name != 'Texture2D':
        raise ToolError(f'{bundle}: texture of {d["m_Name"]!r} is not in this bundle')
    r, o, m = rd['textureRect'], rd['textureRectOffset'], d['m_Rect']
    return sf.objects[tex_id], (r['x'], r['y'], r['width'], r['height']), (o['x'], o['y']), (round(m['width']), round(m['height']))


def load_image(path: Path) -> Image.Image:
    try:
        return Image.open(path).convert('RGBA')
    except OSError as e:
        raise ToolError(f'cannot read image {path}: {e}')


def parse_target(name: str) -> tuple[str, tuple[int, int, int, int] | None]:
    """'Name' or 'Name@x,y,w,h' (a rectangle of a Texture2D, origin bottom-left)."""
    base, sep, rect = name.partition('@')
    if not sep:
        return name, None
    try:
        x, y, w, h = (int(v) for v in rect.split(','))
    except ValueError:
        raise ToolError(f'{name!r}: rectangle must be x,y,w,h in whole pixels')
    if w <= 0 or h <= 0:
        raise ToolError(f'{name!r}: empty rectangle')
    return base, (x, y, w, h)


def plan_bundle(env, bundle: str, rows: list[Row]) -> dict[int, TexturePatches]:
    plans: dict[int, TexturePatches] = {}
    for row in rows:
        name, rect = parse_target(row.name)
        obj = find_named(env, name, bundle)
        img = load_image(row.image)
        if rect is not None and obj.type.name != 'Texture2D':
            raise ToolError(f'{bundle}: {row.name}: a rectangle needs a Texture2D, {name!r} is a {obj.type.name}')
        if obj.type.name == 'Sprite':
            tex, (x, y, w, h), (ox, oy), size = sprite_target(obj, bundle)
            if img.size != size:
                raise ToolError(f'{bundle}: {row.name}: image is {img.size[0]}x{img.size[1]}, sprite is {size[0]}x{size[1]}')
            x0, y0, x1, y1 = round(x), round(y), round(x + w), round(y + h)
            ox, oy = round(ox), round(oy)
            pw, ph = x1 - x0, y1 - y0
            if ox < 0 or oy < 0 or ox + pw > size[0] or oy + ph > size[1]:
                raise ToolError(f'{bundle}: {row.name}: atlas rectangle does not fit the sprite')
            unity = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            piece = unity.crop((ox, oy, ox + pw, oy + ph))
        else:
            tex = obj
            td = obj.parse_as_dict()
            x0, y0, rw, rh = rect if rect else (0, 0, td['m_Width'], td['m_Height'])
            if img.size != (rw, rh):
                raise ToolError(f'{bundle}: {row.name}: image is {img.size[0]}x{img.size[1]}, target is {rw}x{rh}')
            piece = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        plan = plans.setdefault(tex.path_id, TexturePatches(tex))
        plan.patches.append(Patch(f'{bundle}: {row.name}', x0, y0, piece))
    return plans


def block_info(fmt: TextureFormat) -> tuple[int, int]:
    if not fmt.name.startswith('ASTC'):
        raise ToolError(f'unsupported texture format {fmt.name} (only ASTC)')
    return TextureSwizzler.TEXTURE_FORMAT_BLOCK_SIZE_MAP[fmt]


@dataclass
class Level:
    """One mip level inside the texture's byte stream."""
    w: int
    h: int
    cols: int      # blocks per row of the image
    rows: int
    pcols: int     # blocks per row as stored (Switch block-linear storage pads to whole GOBs)
    prows: int
    gobs: int      # GOBs per block height used by this level (shrinks for small mips)
    offset: int
    size: int


def mip_layout(w: int, h: int, mips: int, bw: int, bh: int, gobs: int | None) -> list[Level]:
    """gobs None = plain linear blocks; else Switch block-linear with that many GOBs at level 0.

    Switch storage pads each level to whole GOBs (4 blocks wide, 8 block rows) and uses fewer
    GOBs per block for levels with few block rows, as Unity writes them.
    """
    levels, offset = [], 0
    for lv in range(mips):
        lw, lh = max(1, w >> lv), max(1, h >> lv)
        cols, rows = -(-lw // bw), -(-lh // bh)
        if gobs is None:
            g, pcols, prows = 1, cols, rows
        else:
            g = 1
            while g < gobs and g * 8 < rows:
                g *= 2
            pw, ph = TextureSwizzler.get_padded_texture_size(lw, lh, bw, bh, g)
            pcols, prows = -(-pw // bw), -(-ph // bh)
        size = pcols * prows * 16
        levels.append(Level(lw, lh, cols, rows, pcols, prows, g, offset, size))
        offset += size
    return levels


def decode_level(lv: Level, linear: bytes, fmt: TextureFormat, version) -> Image.Image:
    """The level's pixels, RGBA, row 0 = bottom, from its (padded) linear blocks."""
    tight = b''.join(bytes(linear[r * lv.pcols * 16:r * lv.pcols * 16 + lv.cols * 16]) for r in range(lv.rows))
    return parse_image_data(tight, lv.w, lv.h, fmt, version, 0, None, flip=False).convert('RGBA')


def window(p: Patch, level: int, lv: Level) -> tuple[int, int, int, int]:
    """The rectangle (x0, y0, x1, y1) a patch covers at a mip level: every pixel it touches."""
    pw, ph = p.image.size
    x0, y0 = p.x >> level, p.y >> level
    x1, y1 = -(-(p.x + pw) >> level), -(-(p.y + ph) >> level)
    return x0, y0, min(max(x1, x0 + 1), lv.w), min(max(y1, y0 + 1), lv.h)


def patch_texture(env, bundle: str, plan: TexturePatches) -> None:
    obj = plan.obj
    d = obj.parse_as_dict()
    name = d['m_Name']
    fmt = TextureFormat(d['m_TextureFormat'])
    bw, bh = block_info(fmt)
    w, h, mips = d['m_Width'], d['m_Height'], d['m_MipCount']
    if d.get('m_ImageCount', 1) != 1 or d.get('m_TextureDimension', 2) != 2:
        raise ToolError(f'{bundle}: texture {name!r} is not a single 2D image')
    sd = d['m_StreamData']
    if not sd['size'] or not sd['path']:
        raise ToolError(f'{bundle}: texture {name!r} keeps its pixels inline (only .resS streams supported)')
    res_name = PurePosixPath(sd['path']).name
    res = env.file.files.get(res_name)
    if res is None:
        raise ToolError(f'{bundle}: texture {name!r}: stream {res_name} is not in the bundle')
    stream = bytes(res.bytes)
    off, size = sd['offset'], sd['size']
    raw = stream[off:off + size]
    if len(raw) != size:
        raise ToolError(f'{bundle}: texture {name!r}: stream is shorter than its data')

    platform, blob = obj.platform, d.get('m_PlatformBlob') or None
    gobs = TextureSwizzler.get_switch_gobs_per_block(blob) if TextureSwizzler.is_switch_swizzled(platform, blob) else None
    levels = mip_layout(w, h, mips, bw, bh, gobs)
    if levels[-1].offset + levels[-1].size != size:
        raise ToolError(f'{bundle}: texture {name!r}: {size} data bytes, but its {mips} mip level(s) need '
                        f'{levels[-1].offset + levels[-1].size} (unknown layout)')

    claimed = Image.new('1', (w, h), 0)
    for p in plan.patches:
        pw_, ph_ = p.image.size
        if p.x < 0 or p.y < 0 or p.x + pw_ > w or p.y + ph_ > h:
            raise ToolError(f'{p.label}: rectangle {p.x},{p.y},{pw_},{ph_} is outside texture {name!r} ({w}x{h})')
        box = (p.x, p.y, p.x + pw_, p.y + ph_)
        if claimed.crop(box).getbbox() is not None:
            raise ToolError(f'{p.label}: overlaps another replacement in texture {name!r}')
        claimed.paste(1, box)

    def linear_of(lv: Level) -> bytearray:
        data = raw[lv.offset:lv.offset + lv.size]
        if gobs is None:
            return bytearray(data)
        return bytearray(TextureSwizzler.deswizzle(data, lv.pcols * bw, lv.prows * bh, bw, bh, lv.gobs))

    # level 0: decode and overlay the replacements; the lower mips are boxed down from it
    lin0 = linear_of(levels[0])
    comp0 = decode_level(levels[0], lin0, fmt, obj.version)
    for p in plan.patches:
        comp0.paste(p.image, (p.x, p.y))

    out = bytearray()
    for lv_no, lv in enumerate(levels):
        if lv_no == 0:
            linear, img = lin0, comp0
        else:
            linear = linear_of(lv)
            # decode the level as it is, then lay the downsampled replacement over its window
            img = decode_level(lv, linear, fmt, obj.version)
            ref = comp0.resize((lv.w, lv.h), Image.Resampling.BOX)
        touched: set[tuple[int, int]] = set()
        for p in plan.patches:
            x0, y0, x1, y1 = window(p, lv_no, lv)
            if lv_no:
                img.paste(ref.crop((x0, y0, x1, y1)), (x0, y0))
            for by in range(y0 // bh, (y1 - 1) // bh + 1):
                for bx in range(x0 // bw, (x1 - 1) // bw + 1):
                    touched.add((bx, by))
        enc, _ = image_to_texture2d(img, fmt, 0, None, flip=False)   # tight linear blocks, row 0 = bottom
        enc = bytes(enc)
        for bx, by in sorted(touched):      # untouched blocks keep their original bytes
            s, t = (by * lv.cols + bx) * 16, (by * lv.pcols + bx) * 16
            linear[t:t + 16] = enc[s:s + 16]
        if gobs is None:
            out += linear
        else:
            out += TextureSwizzler.swizzle(linear, lv.pcols * bw, lv.prows * bh, bw, bh, lv.gobs)

    patched = stream[:off] + bytes(out) + stream[off + size:]
    reader = EndianBinaryReader(patched)
    reader.flags = getattr(res, 'flags', 0)
    env.file.files[res_name] = reader



def process_bundle(romfs: Path, bundle: str, rows: list[Row]) -> bytes:
    src = romfs / bundle
    if not src.is_file():
        raise ToolError(f'{bundle}: not found under {romfs}')
    env = UnityPy.load(src.read_bytes())
    if type(env.file).__name__ != 'BundleFile':
        raise ToolError(f'{bundle}: not a UnityFS bundle')
    plans = plan_bundle(env, bundle, rows)
    for plan in plans.values():
        patch_texture(env, bundle, plan)
    return bytes(env.file.save(packer='original'))


def run(romfs: Path, table: Path, out: Path) -> list[str]:
    rows = read_table(table)
    by_bundle: dict[str, list[Row]] = {}
    for r in rows:
        rel = PurePosixPath(r.bundle)
        if rel.is_absolute() or '..' in rel.parts:
            raise ToolError(f'{r.bundle}: bundle path must be relative to the RomFS root')
        by_bundle.setdefault(r.bundle, []).append(r)
    results: dict[str, bytes] = {}
    errors: list[str] = []
    for bundle in sorted(by_bundle):
        try:
            results[bundle] = process_bundle(romfs, bundle, by_bundle[bundle])
        except ToolError as e:
            errors.append(str(e))
    if errors:
        raise ToolError('\n'.join(errors))
    for bundle, data in results.items():       # nothing is written before everything succeeded
        dst = out / bundle
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    return [f'{b}: {r.name}' for b in sorted(by_bundle) for r in by_bundle[b]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--romfs', required=True, type=Path, help='extracted RomFS root')
    ap.add_argument('--table', required=True, type=Path, help='TSV: bundle, sprite or texture name, PNG')
    ap.add_argument('--out', required=True, type=Path, help='overlay folder to write (RomFS-relative paths)')
    a = ap.parse_args(argv)
    try:
        done = run(a.romfs, a.table, a.out)
    except ToolError as e:
        print(f'bundle_sprites: {e}', file=sys.stderr)
        return 1
    for line in done:
        print(f'replaced {line}')
    print(f'{len(done)} replacement(s) written under {a.out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
