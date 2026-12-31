"""Container formats of The Legend of Zelda: Ocarina of Time (Switch 2), as the PS5 prompt mod needs them.

Everything here is bytes in, bytes out; nothing touches game data on its own.

    RomFS(path)                      read files from a RomFS folder or a RomFS.img (read, exists)
    sarc_files(sarc)                 members of a SARC by name (the last of a repeated name)
    sarc_members / sarc_replace      every member of a repeated name; replaced in place by a same-length function
    load_dicts(pack_zs)              {dictionary ID: dictionary} from Pack/ZsDic.pack.zs
    zs_decompress(data, dicts)       zstd frame, dictionary chosen by the frame's ID
    zs_compress(data, dicts, id=0)   same, with dictionary `id` (0: none); level ZS_LEVEL
    frame_dict_id(data)              the dictionary ID a frame names (0: none)
    bfotf_unwrap(data) -> (Bfotf, otf); bfotf_wrap(Bfotf, otf)
                                     4-byte magic, the OTF's length (big-endian, XORed with
                                     BFOTF_SIZE_MASK), then the OTF XORed with a repeating 4-byte key
    bntx_textures(bntx)              texture table: dicts with name, fmt, fmts, w, h, bh, size, off ...
    bntx_read(bntx, tex)             linear (deswizzled) block data of a texture
    bntx_write(bntx, tex, linear)    new bytearray: the texture's data swizzled back in place
    Restbl(data)                     RESTBL size table: get / fit / pack
Only the `zstandard` module is needed (Mac tool venv); the rest is stdlib.
"""
from __future__ import annotations

import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

ZS_LEVEL = 19
DICT_MAGIC = b'\x37\xa4\x30\xec'


class FormatError(ValueError):
    pass


# ---- RomFS ---------------------------------------------------------------------------------

class RomFS:
    """A RomFS folder or a DMROMFS1 image (dm/tools/romfs.py). Paths are relative, with '/'."""

    def __init__(self, path):
        self.path = Path(path)
        self._img = None
        if self.path.is_file():
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import romfs
            if not romfs.is_image(str(self.path)): raise FormatError(f'not a RomFS image: {path}')
            self._img = romfs.Image(str(self.path))
        elif not self.path.is_dir():
            raise FileNotFoundError(str(path))

    def exists(self, rel: str) -> bool:
        try:
            self.read(rel)
        except FileNotFoundError:
            return False
        return True

    def read(self, rel: str) -> bytes:
        if self._img is None:
            p = self.path / rel
            if not p.is_file(): raise FileNotFoundError(rel)
            return p.read_bytes()
        try:
            k = self._img.find(rel)
        except (FileNotFoundError, NotADirectoryError):
            raise FileNotFoundError(rel) from None
        off, size, _, _, kind, _ = self._img.entry(k)
        if not kind: raise FileNotFoundError(rel)
        with open(self._img.path, 'rb') as f:
            f.seek(off)
            return f.read(size)


# ---- SARC + zstd ---------------------------------------------------------------------------

def sarc_files(d: bytes) -> dict[str, bytes]:
    if d[:4] != b'SARC': raise FormatError('not a SARC')
    e = '<' if d[6:8] == b'\xff\xfe' else '>'
    hl, = struct.unpack_from(e + 'H', d, 4)
    data_off, = struct.unpack_from(e + 'I', d, 0xc)
    if d[hl:hl + 4] != b'SFAT': raise FormatError('SARC without SFAT')
    cnt, = struct.unpack_from(e + 'H', d, hl + 6)
    names0 = hl + 12 + 16 * cnt + 8
    out = {}
    for i in range(cnt):
        _, no, s, eo = struct.unpack_from(e + 'IIII', d, hl + 12 + 16 * i)
        no = (no & 0xffffff) * 4 + names0
        out[d[no:d.index(b'\0', no)].decode()] = d[data_off + s:data_off + eo]
    return out


def sarc_members(d: bytes, name: str) -> list[tuple[int, int]]:
    """(offset, size) of every member of the SARC called `name` (the game's UI archives hold each layout
    several times under one name: 4 copies in Common), in table order."""
    if d[:4] != b'SARC': raise FormatError('not a SARC')
    e = '<' if d[6:8] == b'\xff\xfe' else '>'
    hl, = struct.unpack_from(e + 'H', d, 4)
    data_off, = struct.unpack_from(e + 'I', d, 0xc)
    if d[hl:hl + 4] != b'SFAT': raise FormatError('SARC without SFAT')
    cnt, = struct.unpack_from(e + 'H', d, hl + 6)
    names0 = hl + 12 + 16 * cnt + 8
    out = []
    for i in range(cnt):
        _, no, s, eo = struct.unpack_from(e + 'IIII', d, hl + 12 + 16 * i)
        no = (no & 0xffffff) * 4 + names0
        if d[no:d.index(b'\0', no)].decode() == name: out.append((data_off + s, eo - s))
    return out


def sarc_replace(d: bytes, name: str, fn) -> tuple[bytes, int]:
    """The SARC with every member called `name` replaced in place by fn(member bytes), which must return as
    many bytes as it got (offsets, sizes and every other byte stay).  Returns (SARC, members replaced);
    a name that is not there is an error."""
    members = sarc_members(d, name)
    if not members: raise FormatError(f'{name}: not in the SARC')
    out = bytearray(d)
    for off, size in members:
        new = fn(bytes(d[off:off + size]))
        if len(new) != size: raise FormatError(f'{name}: the SARC member is {size} bytes, not {len(new)}')
        out[off:off + size] = new
    return bytes(out), len(members)


def _zstd():
    try:
        import zstandard
    except ImportError as e:
        raise SystemExit('the zstandard module is missing: pip install zstandard') from e
    return zstandard


def frame_dict_id(data: bytes) -> int:
    return _zstd().get_frame_parameters(data).dict_id


def load_dicts(pack_zs: bytes) -> dict[int, bytes]:
    """The dictionaries in Pack/ZsDic.pack.zs (plain zstd of a SARC), by ID (little-endian u32 at byte 4)."""
    out = {}
    for d in sarc_files(zs_decompress(pack_zs, {})).values():
        if d[:4] == DICT_MAGIC: out[struct.unpack_from('<I', d, 4)[0]] = d
    return out


def zs_decompress(data: bytes, dicts: dict[int, bytes]) -> bytes:
    zstd = _zstd()
    fp = zstd.get_frame_parameters(data)
    kw = {}
    if fp.dict_id:
        if fp.dict_id not in dicts: raise FormatError(f'zstd frame needs dictionary {fp.dict_id}, which is not in the pack')
        kw['dict_data'] = zstd.ZstdCompressionDict(dicts[fp.dict_id])
    dec = zstd.ZstdDecompressor(**kw)
    if fp.content_size in (-1, 2 ** 64 - 1): return dec.decompress(data, max_output_size=1 << 30)
    return dec.decompress(data)


def zs_compress(data: bytes, dicts: dict[int, bytes], dict_id: int = 0, level: int = ZS_LEVEL) -> bytes:
    zstd = _zstd()
    kw = {}
    if dict_id:
        if dict_id not in dicts: raise FormatError(f'dictionary {dict_id} is not in the pack')
        kw['dict_data'] = zstd.ZstdCompressionDict(dicts[dict_id])
    return zstd.ZstdCompressor(level=level, write_checksum=False, write_content_size=True, **kw).compress(data)


# ---- bfotf ---------------------------------------------------------------------------------

_OTF_MAGICS = (b'OTTO', b'\x00\x01\x00\x00', b'true')


# The wrapper's second word is the OTF's length, big-endian, XORed with this (every bfotf and bfttf in the 1.1.1
# RomFS).  The game reads only that many bytes: a longer OTF behind the old length loses its tail (glyphs whose
# charstrings lie there fail in FreeType with Invalid_File_Format and the game reads through null).
BFOTF_SIZE_MASK = 0xA6018502


@dataclass(frozen=True)
class Bfotf:
    magic: bytes    # the first 4 bytes, kept as they are
    key: bytes      # 4 bytes, repeated over the OTF


def _xor(d: bytes, key: bytes) -> bytes:
    n = len(d)
    return (int.from_bytes(d, 'little') ^ int.from_bytes((key * (n // 4 + 1))[:n], 'little')).to_bytes(n, 'little')


def _has_tables(otf: bytes, wanted) -> bool:
    n, = struct.unpack_from('>H', otf, 4)
    if not 0 < n <= 64 or len(otf) < 12 + 16 * n: return False
    return all(w in {otf[12 + 16 * i:16 + 16 * i] for i in range(n)} for w in wanted)


def bfotf_unwrap(data: bytes) -> tuple[Bfotf, bytes]:
    if len(data) < 12: raise FormatError('bfotf too short')
    for m in _OTF_MAGICS:
        key = bytes(a ^ b for a, b in zip(data[8:12], m))
        otf = _xor(data[8:], key)
        if otf[:4] == m and _has_tables(otf, (b'cmap', b'head')):
            size, = struct.unpack_from('>I', data, 4)
            if size ^ BFOTF_SIZE_MASK != len(otf):
                raise FormatError(f'bfotf: header gives length {size ^ BFOTF_SIZE_MASK}, the OTF is {len(otf)} bytes')
            return Bfotf(bytes(data[:4]), key), otf
    raise FormatError('bfotf: no OTF magic under any XOR key')


def bfotf_wrap(w: Bfotf, otf: bytes) -> bytes:
    return w.magic + struct.pack('>I', len(otf) ^ BFOTF_SIZE_MASK) + _xor(otf, w.key)


# ---- BNTX ----------------------------------------------------------------------------------

FORMATS = {0x0201: 'R8', 0x0b01: 'R8G8B8A8', 0x0b06: 'R8G8B8A8_SRGB', 0x1a01: 'BC1_UNORM', 0x1a06: 'BC1_SRGB',
           0x1b01: 'BC2_UNORM', 0x1c01: 'BC3_UNORM', 0x1c06: 'BC3_SRGB', 0x1d01: 'BC4_UNORM', 0x1d02: 'BC4_SNORM',
           0x1e01: 'BC5_UNORM', 0x2001: 'BC7_UNORM', 0x2006: 'BC7_SRGB', 0x2d01: 'ASTC_4x4', 0x2d06: 'ASTC_4x4_SRGB'}
# (block width, block height, bytes per block)
BLOCKS = {0x0201: (1, 1, 1), 0x0b01: (1, 1, 4), 0x0b06: (1, 1, 4), 0x1a01: (4, 4, 8), 0x1a06: (4, 4, 8),
          0x1b01: (4, 4, 16), 0x1c01: (4, 4, 16), 0x1c06: (4, 4, 16), 0x1d01: (4, 4, 8), 0x1d02: (4, 4, 8),
          0x1e01: (4, 4, 16), 0x2001: (4, 4, 16), 0x2006: (4, 4, 16), 0x2d01: (4, 4, 16), 0x2d06: (4, 4, 16)}


def bntx_textures(d) -> list[dict]:
    if d[:4] != b'BNTX': raise FormatError('not a BNTX')
    cnt, = struct.unpack_from('<I', d, 0x24)
    ip, = struct.unpack_from('<Q', d, 0x28)
    out = []
    for i in range(cnt):
        o, = struct.unpack_from('<Q', d, ip + 8 * i)
        if d[o:o + 4] != b'BRTI': raise FormatError(f'texture {i}: no BRTI')
        _, dim, tile, _, mips, _, fmt, _, w, h, _, arr, lay = struct.unpack_from('<BBHHHIIIIIIII', d, o + 0x10)
        size, = struct.unpack_from('<I', d, o + 0x50)
        nm, = struct.unpack_from('<Q', d, o + 0x60)
        pt, = struct.unpack_from('<Q', d, o + 0x70)
        n, = struct.unpack_from('<H', d, nm)
        off, = struct.unpack_from('<Q', d, pt)
        out.append(dict(name=bytes(d[nm + 2:nm + 2 + n]).decode(), fmt=fmt, fmts=FORMATS.get(fmt, hex(fmt)), w=w, h=h,
                        mips=mips, tile=tile, bh=lay & 7, arr=arr, dim=dim, size=size, off=off))
    return out


def _geometry(t: dict):
    if t['fmt'] not in BLOCKS: raise FormatError(f"{t['name']}: format {t['fmts']} has no block layout here")
    if t['tile'] != 0 or t['arr'] > 1 or t['mips'] > 1:
        raise FormatError(f"{t['name']}: only single-mip block-linear 2D textures are handled")
    bw, bh, bpp = BLOCKS[t['fmt']]
    wb, hb = -(-t['w'] // bw), -(-t['h'] // bh)
    rows = 8 << t['bh']                         # rows of blocks per block-height unit
    pitch = -(-wb * bpp // 64) * 64
    return wb, hb, bpp, pitch, rows, pitch * (-(-hb // rows) * rows)


def _addr(x: int, y: int, pitch: int, rows: int) -> int:
    """Byte address in a block-linear surface of block row y, byte column x."""
    bhu = rows // 8
    base = (y // rows) * (bhu * 512) * (pitch // 64) + (x // 64) * (bhu * 512) + ((y % rows) // 8) * 512
    return base + (y % 2) * 16 + ((y >> 1) & 1) * 32 + ((x >> 4) & 1) * 64 + ((y >> 2) & 1) * 128 \
        + ((x >> 5) & 1) * 256 + (x % 16)


def bntx_read(d, t: dict) -> bytes:
    wb, hb, bpp, pitch, rows, total = _geometry(t)
    src = bytes(d[t['off']:t['off'] + total])
    if len(src) != total: raise FormatError(f"{t['name']}: data runs past the end of the file")
    out = bytearray(wb * hb * bpp)
    for y in range(hb):
        row = y * wb * bpp
        for xb in range(0, wb * bpp, bpp):
            a = _addr(xb, y, pitch, rows)
            out[row + xb:row + xb + bpp] = src[a:a + bpp]
    return bytes(out)


def bntx_write(d, t: dict, linear: bytes) -> bytearray:
    """A copy of the BNTX with the texture's block data replaced; every other byte stays as it was."""
    wb, hb, bpp, pitch, rows, total = _geometry(t)
    if len(linear) != wb * hb * bpp: raise FormatError(f"{t['name']}: {len(linear)} bytes given, {wb * hb * bpp} needed")
    out = bytearray(d)
    for y in range(hb):
        row = y * wb * bpp
        for xb in range(0, wb * bpp, bpp):
            a = t['off'] + _addr(xb, y, pitch, rows)
            out[a:a + bpp] = linear[row + xb:row + xb + bpp]
    return out


# ---- RESTBL --------------------------------------------------------------------------------

def _round32(n: int) -> int: return (n + 31) & ~31


class Restbl:
    """ResourceSizeTable (RESTBL v1): sorted (CRC32 of path, size) entries plus named collision entries.
    Paths are relative to the RomFS; a `.zs` suffix is ignored.

    An entry is not the file's size plus slack: it is the decompressed size rounded up to 32 bytes plus a
    fixed overhead for the file's type (264 for bfotf, bntx, bfttf and most others; 272 baev and bfevfl,
    312 pack, 4144 blarc ...: measured on every type in the 1.1.1 RomFS).  The game's loader refuses a file
    whose entry is smaller than that, so an edited file's entry keeps its type's overhead (`fit`)."""
    HEAD = struct.Struct('<6sIIII')

    def __init__(self, data: bytes):
        if len(data) < self.HEAD.size: raise FormatError('not a RESTBL v1')
        magic, ver, self.name_len, ncrc, nname = self.HEAD.unpack_from(data, 0)
        if magic != b'RESTBL' or ver != 1: raise FormatError('not a RESTBL v1')
        o = self.HEAD.size
        if len(data) != o + ncrc * 8 + nname * (self.name_len + 4): raise FormatError('RESTBL size does not match its counts')
        self.crc = [list(struct.unpack_from('<II', data, o + 8 * i)) for i in range(ncrc)]
        o += ncrc * 8
        self.names = []
        for i in range(nname):
            self.names.append([bytes(data[o:o + self.name_len]), struct.unpack_from('<I', data, o + self.name_len)[0]])
            o += self.name_len + 4
        self._index = {h: i for i, (h, _) in enumerate(self.crc)}

    def _find(self, path: str):
        if path.endswith('.zs'): path = path[:-3]
        name = path.encode()
        for e in self.names:
            if e[0].rstrip(b'\0') == name: return e
        i = self._index.get(zlib.crc32(name))
        return self.crc[i] if i is not None else None

    def get(self, path: str):
        e = self._find(path)
        return None if e is None else e[1]

    def fit(self, path: str, old_size: int, new_size: int) -> bool:
        """Make the entry for `path` hold a file that went from `old_size` to `new_size` decompressed bytes:
        the new size rounded up to 32 plus the overhead the entry had over the old one.  Never lowered;
        True when it changed."""
        e = self._find(path)
        if e is None: raise KeyError(path)
        need = _round32(new_size) + max(e[1] - _round32(old_size), 0)
        if e[1] >= need: return False
        e[1] = need
        return True

    def pack(self) -> bytes:
        out = bytearray(self.HEAD.pack(b'RESTBL', 1, self.name_len, len(self.crc), len(self.names)))
        for h, s in self.crc: out += struct.pack('<II', h, s)
        for nm, s in self.names: out += nm + struct.pack('<I', s)
        return bytes(out)
