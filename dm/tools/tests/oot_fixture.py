"""A tiny synthetic Ocarina of Time RomFS for the PS5 prompt mod's tests (no game data).

    fx = build(root)            writes the tree under `root` (a RomFS folder) and returns a Fixture
    fx.font_otf, fx.bntx, fx.table, fx.dicts, fx.linear   what was put in (decompressed / unwrapped)

The tree has the four files the mod reads or changes, at the game's paths: Pack/ZsDic.pack.zs (a SARC
of two zstd dictionaries, IDs 1 and 3), a bfotf font (zstd with dictionary 1, wrapped), a BNTX with
two ocarina textures (ASTC 4x4 sRGB), one KeyTexFont mask (BC4) and one unrelated texture (plain
zstd), and the RESTBL size table. The font's cmap has the button glyphs of GLYPHS and a D-pad glyph.
Lower-level builders (sarc, bntx, restbl, make_otf, dicts) are public for tests of single formats.
Needs zstandard and fontTools (the Mac tool venv).
"""
from __future__ import annotations

import functools
import io
import random
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

PACK = 'Pack/ZsDic.pack.zs'
FONT = 'Font2/Scalable/External.Nin_Ounce_NVN2.bfotf.zs'
BNTX = 'UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx.zs'
TABLE = 'System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs'
OTHER = 'UI/Layout2Archive/Other.bin.zs'          # a file the mod never touches

# code point: glyph name; 0xE049 (D-pad) is the one the mod must leave alone
GLYPHS = {0xE040: 'A', 0xE041: 'B', 0xE044: 'L', 0xE04B: 'Plus', 0xE049: 'DPad'}
# texture name: (format code, width, height, block-height log2)
TEXTURES = {'OcarinaButtonA_00': (0x2d06, 24, 24, 1), 'OcarinaButtonB_00': (0x2d06, 24, 24, 1),
            'KeyTexFontA_00': (0x1d01, 16, 16, 1), 'ActionCursorGlow_00': (0x1d01, 40, 12, 0)}
BLOCK_BYTES = {0x2d06: 16, 0x1d01: 8}
MAGIC = bytes.fromhex('d99b871a')
SIZE_MASK = 0xA6018502          # header word 2 = OTF length ^ this, big-endian (1.1.1's External: 14,560 -> a601bde2)
KEY = bytes.fromhex('8a31c4e7')


# ---- zstd dictionaries and SARC --------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def dicts() -> dict[int, bytes]:
    import zstandard
    rng = random.Random(7)
    words = [''.join(rng.choice('abcdefghijklmnopqrstuvwxyz_') for _ in range(rng.randint(3, 9))) for _ in range(60)]
    out = {}
    for did in (1, 3):
        samples = [' '.join(rng.choice(words) for _ in range(120)).encode() for _ in range(400)]
        out[did] = zstandard.train_dictionary(8192, samples, dict_id=did).as_bytes()
    return out


def zs(data: bytes, dict_id: int = 0) -> bytes:
    import zstandard
    kw = {'dict_data': zstandard.ZstdCompressionDict(dicts()[dict_id])} if dict_id else {}
    return zstandard.ZstdCompressor(level=3, write_checksum=False, **kw).compress(data)


def sarc(files: dict[str, bytes]) -> bytes:
    def h(name):
        v = 0
        for c in name.encode(): v = (v * 0x65 + c) & 0xffffffff
        return v
    items = sorted(files.items(), key=lambda kv: h(kv[0]))
    names, data, ents = bytearray(), bytearray(), []
    for name, d in items:
        while len(data) % 8: data.append(0)
        no = len(names) // 4
        names += name.encode() + b'\0'
        while len(names) % 4: names.append(0)
        ents.append((h(name), 0x01000000 | no, len(data), len(data) + len(d)))
        data += d
    sfat = b'SFAT' + struct.pack('<HHI', 12, len(ents), 0x65) + b''.join(struct.pack('<IIII', *e) for e in ents)
    sfnt = b'SFNT' + struct.pack('<HH', 8, 0) + bytes(names)
    data_off = 0x14 + len(sfat) + len(sfnt)
    data_off = (data_off + 7) // 8 * 8
    body = sfat + sfnt
    body += bytes(data_off - 0x14 - len(body)) + bytes(data)
    return b'SARC' + struct.pack('<HHIIHH', 0x14, 0xFEFF, 0x14 + len(body), data_off, 0x100, 0) + body


# ---- font --------------------------------------------------------------------------------------

def _box(x0, y0, x1, y1, cw=False):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return pts[::-1] if cw else pts


def _shape(name: str):
    """Contours (point lists) of a glyph: a plate with a hole, or the D-pad cross."""
    if name == 'DPad': return [[(300, 0), (600, 0), (600, 300), (900, 300), (900, 600), (600, 600), (600, 900), (300, 900),
                                (300, 600), (0, 600), (0, 300), (300, 300)]]
    wide = name in ('L', 'Plus')
    plate = _box(50, 50, 950 if wide else 850, 850, cw=False)
    hole = _box(300, 300, 600, 600, cw=True) if name != 'B' else _box(250, 250, 650, 650, cw=True)
    return [plate, hole]


def make_otf(glyphs: dict[int, str] = GLYPHS, advance: int = 1000) -> bytes:
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.t2CharStringPen import T2CharStringPen
    order = ['.notdef'] + [f'uni{cp:04X}' for cp in glyphs]
    fb = FontBuilder(1000, isTTF=False)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({cp: f'uni{cp:04X}' for cp in glyphs})
    strings = {}
    for gname, shape in zip(order, [[]] + [_shape(n) for n in glyphs.values()]):
        pen = T2CharStringPen(advance, None)
        for c in shape:
            pen.moveTo(c[0])
            for p in c[1:]: pen.lineTo(p)
            pen.closePath()
        strings[gname] = pen.getCharString()
    fb.setupCFF('Fixture-Regular', {'FullName': 'Fixture Regular'}, strings, {})
    fb.setupHorizontalMetrics({g: (advance, 0) for g in order})
    fb.setupHorizontalHeader(ascent=900, descent=-100)
    fb.setupNameTable({'familyName': 'Fixture', 'styleName': 'Regular'})
    fb.setupOS2(sTypoAscender=900, sTypoDescender=-100, usWinAscent=900, usWinDescent=100)
    fb.setupPost()
    fb.setupHead(unitsPerEm=1000, created=0, modified=0)
    buf = io.BytesIO()
    fb.save(buf)
    return buf.getvalue()


def wrap_font(otf: bytes, magic: bytes = MAGIC, key: bytes = KEY) -> bytes:
    n = len(otf)
    x = (int.from_bytes(otf, 'little') ^ int.from_bytes((key * (n // 4 + 1))[:n], 'little')).to_bytes(n, 'little')
    return magic + (n ^ SIZE_MASK).to_bytes(4, 'big') + x


# ---- BNTX --------------------------------------------------------------------------------------

def _blocks(fmt, w, h):
    return -(-w // 4), -(-h // 4), BLOCK_BYTES[fmt]


def swizzled_size(fmt, w, h, bhlog):
    wb, hb, bpp = _blocks(fmt, w, h)
    rows = 8 << bhlog
    return -(-wb * bpp // 64) * 64 * (-(-hb // rows) * rows)


def bntx(textures: dict[str, tuple], seed: int = 1) -> tuple[bytes, dict[str, int]]:
    """A BNTX with the given textures {name: (fmt, w, h, bhlog)}, data filled with a seeded pattern
    (padding included). Returns (bytes, {name: data offset})."""
    rng = random.Random(seed)
    n = len(textures)
    brti0 = 0x200
    data0 = (brti0 + 0x300 * n + 0x1ff) // 0x200 * 0x200
    out = bytearray(data0)
    out[0:4] = b'BNTX'
    struct.pack_into('<I', out, 0x24, n)
    struct.pack_into('<Q', out, 0x28, 0x100)
    offs, pos = {}, data0
    for i, (name, (fmt, w, h, bhlog)) in enumerate(textures.items()):
        b = brti0 + 0x300 * i
        size = swizzled_size(fmt, w, h, bhlog)
        struct.pack_into('<Q', out, 0x100 + 8 * i, b)
        out[b:b + 4] = b'BRTI'
        struct.pack_into('<BBHHHIIIIIIII', out, b + 0x10, 1, 1, 0, 0, 1, 1, fmt, 0, w, h, 1, 1, bhlog)
        struct.pack_into('<II', out, b + 0x50, size, 0x200)
        struct.pack_into('<Q', out, b + 0x60, b + 0x100)
        struct.pack_into('<H', out, b + 0x100, len(name))
        out[b + 0x102:b + 0x102 + len(name)] = name.encode()
        struct.pack_into('<Q', out, b + 0x70, b + 0x180)
        struct.pack_into('<Q', out, b + 0x180, pos)
        offs[name] = pos
        pos += size
    out += bytes(rng.randrange(256) for _ in range(pos - data0))
    return bytes(out), offs


# ---- RESTBL ------------------------------------------------------------------------------------

def restbl(sizes: dict[str, int], collisions: dict[str, int] | None = None, name_len: int = 160) -> bytes:
    """Paths (without .zs) -> decompressed size; `collisions` become named entries."""
    crc = sorted((zlib.crc32(p.encode()), s) for p, s in sizes.items())
    out = bytearray(struct.pack('<6sIIII', b'RESTBL', 1, name_len, len(crc), len(collisions or {})))
    for h, s in crc: out += struct.pack('<II', h, s)
    for p, s in sorted((collisions or {}).items()): out += p.encode().ljust(name_len, b'\0') + struct.pack('<I', s)
    return bytes(out)


# ---- the whole tree ----------------------------------------------------------------------------

@dataclass
class Fixture:
    root: Path
    dicts: dict
    font_otf: bytes
    font_wrapped: bytes
    bntx: bytes
    offsets: dict
    table: bytes
    sizes: dict = field(default_factory=dict)       # path without .zs -> size in the table
    other: bytes = b''

    def files(self) -> dict[str, bytes]:
        """Every file of the tree as stored: path -> bytes."""
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob('*')) if p.is_file()}


def build(root, font_slack: int = 288, bntx_slack: int = 0, textures=TEXTURES) -> Fixture:
    root = Path(root)
    d = dicts()
    otf = make_otf()
    wrapped = wrap_font(otf)
    bn, offs = bntx(textures)
    other = bytes(range(256)) * 4
    sizes = {FONT[:-3]: len(wrapped) + font_slack, BNTX[:-3]: len(bn) + bntx_slack, OTHER[:-3]: len(other)}
    table = restbl(sizes, {'Collided/File.bin': 77})
    packed = sarc({'zs.zsdic': d[1], 'bcett.byml.zsdic': d[3]})
    files = {PACK: zs(packed), FONT: zs(wrapped, 1), BNTX: zs(bn), TABLE: zs(table), OTHER: zs(other)}
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return Fixture(root, d, otf, wrapped, bn, offs, table, sizes, other)
