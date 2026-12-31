"""A tiny synthetic Ocarina of Time RomFS for the PS5 prompt mod's tests (no game data).

    fx = build(root)            writes the tree under `root` (a RomFS folder) and returns a Fixture
    fx.font_otf, fx.bntx, fx.table, fx.dicts, fx.linear   what was put in (decompressed / unwrapped)

The tree has the five files the mod reads or changes, at the game's paths: Pack/ZsDic.pack.zs (a SARC
of two zstd dictionaries, IDs 1 and 3), a bfotf font (zstd with dictionary 1, wrapped), a BNTX with
two ocarina textures (ASTC 4x4 sRGB), one KeyTexFont mask (BC4) and one unrelated texture (plain
zstd), a Common blarc (zstd with dictionary 1: a SARC holding the action HUD layout `DoCommand_00.buil` four
times under one name, as the game does, and an unrelated member), and the RESTBL size table.
`docommand_buil()` builds the layout in the game's binary shape (a pane table of 0x44-byte records, the names
and the Switch diamond of the real file); `pane_words`/`set_pane_words` read and edit a record. The font's cmap has the button glyphs of GLYPHS and a D-pad glyph.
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
BLARC = 'UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.blarc.zs'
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


# ---- the action HUD layout (a .buil) ------------------------------------------------------------

LAYOUT = 'DoCommand_00.buil'
STRIDE = 0x44
_F = {'null': 0x255500b, 'base': 0x2555089, 'icon': 0x255508b, 'win': 0x2554889, 'dec': 0x2555002, 'guide': 0x2554909,
      'key': 0x2555109}


def _panes():
    """(name, parent name, kind, (sx, sy), (x, y), (w, h)) of every pane, in the real file's order and values."""
    P = [('RootPane', None, 'null', (1, 1), (234, -660), (200, 200)),
         ('N_PosType_00', 'RootPane', 'null', (1, 1), (0, 0), (90, 120)),
         ('N_InOut_00', 'N_PosType_00', 'null', (1, 1), (0, 0), (90, 120)),
         ('N_MainButton_00', 'N_InOut_00', 'null', (1, 1), (0, 0), (90, 120))]
    # per letter: the highlighted slot, the other letters' slots in the Switch diamond, the base's scale, the pill's
    slot = {'A': (80, 0), 'B': (0, -80), 'X': (0, 80), 'Y': (-80, 0)}
    base = {'A': (1, 1), 'B': (1, 1), 'X': (1, -1), 'Y': (-1, 1)}
    icons = {'A': [('P_B_00', 'B'), ('P_X_00', 'X'), ('P_Y_00', 'Y')], 'B': [('P_A_00', 'A'), ('P_X_02', 'X'), ('P_Y_02', 'Y')],
             'X': [('P_A_02', 'A'), ('P_B_03', 'B'), ('P_Y_04', 'Y')], 'Y': [('P_A_01', 'A'), ('P_B_02', 'B'), ('P_X_03', 'X')]}
    # the pill's panes: (name pattern, parent index into the list, kind, position, size) for the right-extending
    # slots A, B and X; Y is the mirror (windows scaled -1 in x, positions negated, the guide text anchored differently)
    pill = {'A': [(-80, 0), (-80, 0), (0, 0), (64, 0), (0, 12)], 'B': [(-80, 0), (0, 0), (-80, 0), (64, 0), (0, 12)],
            'X': [(-80, 0), (0, 0), (-80, 0), (64, 0), (0, 12)], 'Y': [(80, 0), (0, 0), (80, 0), (-68, 0), (0, 12)]}
    for g in 'ABXY':
        grp = f'N_{g}_00'
        P.append((grp, 'N_MainButton_00', 'null', (1, 1), (0, 0), (90, 120)))
        P.append((f'P_Base{g}_00', grp, 'base', base[g], (0, 0), (320, 320)))
        for nm, letter in icons[g]: P.append((nm, grp, 'icon', (1, 1), slot[letter], (96, 96)))
        btn = f'N_Btn{g}_00'
        P.append((btn, grp, 'null', (1, 1), slot[g], (90, 120)))
        sx = -1 if g == 'Y' else 1
        pl = pill[g]
        P.append((f'W_Base{g}_00', btn, 'win', (sx, 1), pl[0], (460, 160)))
        P.append((f'N_Base{g}Decide_00', btn, 'dec', (1, 1), pl[1], (200, 200)))
        P.append((f'W_Base{g}Decide_00', f'N_Base{g}Decide_00', 'win', (sx, 1), pl[2], (460, 160)))
        P.append((f'T_Guide{g}_00', btn, 'guide', (1, 1), pl[3], (424, 90)))
        P.append((f'T_Key{g}_00', btn, 'key', (1, 1), pl[4], (104, 160)))
    return P


def docommand_buil() -> bytes:
    """A `.buil` of the real shape holding the action HUD's pane table (names, parents, the Switch slots)."""
    P = _panes()
    idx = {nm: i for i, (nm, *_rest) in enumerate(P)}
    n = len(P)
    names_at, recs_at, str_at = 0x200, 0x200 + 8 * n, 0x200 + 16 * n
    rec0 = str_at + 20 * n
    out = bytearray(rec0 + STRIDE * n + 64)
    out[0:4] = b'BFFH'
    struct.pack_into('<QQ', out, 0x118, names_at, recs_at)
    struct.pack_into('<I', out, 0x130, n)
    for i, (nm, parent, kind, sc, pos, size) in enumerate(P):
        sp = str_at + 20 * i
        out[sp:sp + len(nm) + 1] = nm.encode() + b'\0'
        struct.pack_into('<Q', out, names_at + 8 * i, sp)
        ro = rec0 + STRIDE * i
        struct.pack_into('<Q', out, recs_at + 8 * i, ro)
        w = [0] * 17
        w[10] = idx[parent] if parent else 0xffffffff
        w[14] = _F[kind] | (0x1000 if nm == 'T_GuideY_00' else 0)
        w[15], w[16] = 0xffff0000 | i, (i << 16) | 0xffff          # table indices: unique per pane
        struct.pack_into('<17I', out, ro, *w)
        struct.pack_into('<ff', out, ro + 16, *map(float, sc))
        struct.pack_into('<ff', out, ro + 28, *map(float, pos))
        struct.pack_into('<ff', out, ro + 44, *map(float, size))
    return bytes(out)


def pane_words(buil: bytes) -> dict[str, list[int]]:
    """name -> the 17 u32 words of the pane's record."""
    n, = struct.unpack_from('<I', buil, 0x130)
    names_at, recs_at = struct.unpack_from('<QQ', buil, 0x118)
    out = {}
    for i in range(n):
        sp, = struct.unpack_from('<Q', buil, names_at + 8 * i)
        ro, = struct.unpack_from('<Q', buil, recs_at + 8 * i)
        out[buil[sp:buil.index(b'\0', sp)].decode()] = list(struct.unpack_from('<17I', buil, ro))
    return out


def set_pane_word(buil: bytes, name: str, word: int, value: int) -> bytes:
    n, = struct.unpack_from('<I', buil, 0x130)
    names_at, recs_at = struct.unpack_from('<QQ', buil, 0x118)
    out = bytearray(buil)
    for i in range(n):
        sp, = struct.unpack_from('<Q', buil, names_at + 8 * i)
        if buil[sp:buil.index(b'\0', sp)].decode() == name:
            ro, = struct.unpack_from('<Q', buil, recs_at + 8 * i)
            struct.pack_into('<I', out, ro + 4 * word, value)
            return bytes(out)
    raise KeyError(name)


def common_blarc(buil: bytes | None = None) -> bytes:
    """A SARC like the game's Common archive: the layout four times under one name, plus an unrelated member."""
    buil = docommand_buil() if buil is None else buil
    return sarc_dup([('Other_00.buil', bytes(range(200))), (LAYOUT, buil), (LAYOUT, buil), (LAYOUT, buil), (LAYOUT, buil),
                     ('Tail_00.buil', b'tail' * 50)])


def sarc_dup(items: list[tuple[str, bytes]]) -> bytes:
    """A SARC that keeps the given members in the given order, names may repeat."""
    names, data, ents = bytearray(), bytearray(), []
    for k, (name, d) in enumerate(items):
        while len(data) % 8: data.append(0)
        no = len(names) // 4
        names += name.encode() + b'\0'
        while len(names) % 4: names.append(0)
        ents.append((k, 0x01000000 | no, len(data), len(data) + len(d)))
        data += d
    sfat = b'SFAT' + struct.pack('<HHI', 12, len(ents), 0x65) + b''.join(struct.pack('<IIII', *e) for e in ents)
    sfnt = b'SFNT' + struct.pack('<HH', 8, 0) + bytes(names)
    data_off = (0x14 + len(sfat) + len(sfnt) + 7) // 8 * 8
    body = sfat + sfnt
    body += bytes(data_off - 0x14 - len(body)) + bytes(data)
    return b'SARC' + struct.pack('<HHIIHH', 0x14, 0xFEFF, 0x14 + len(body), data_off, 0x100, 0) + body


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
    blarc: bytes = b''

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
    blarc = common_blarc()
    sizes = {FONT[:-3]: len(wrapped) + font_slack, BNTX[:-3]: len(bn) + bntx_slack, OTHER[:-3]: len(other),
             BLARC[:-3]: ((len(blarc) + 31) & ~31) + 264}
    table = restbl(sizes, {'Collided/File.bin': 77})
    packed = sarc({'zs.zsdic': d[1], 'bcett.byml.zsdic': d[3]})
    files = {PACK: zs(packed), FONT: zs(wrapped, 1), BNTX: zs(bn), BLARC: zs(blarc, 1), TABLE: zs(table), OTHER: zs(other)}
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return Fixture(root, d, otf, wrapped, bn, offs, table, sizes, other, blarc)
