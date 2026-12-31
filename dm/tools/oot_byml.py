"""BYML (Nintendo binary YAML) reader for the Ocarina of Time (Switch 2) game files: version 2 to 7, either byte order.

    parse(data) -> dict | list      nodes as Python values (strings, ints, floats, bool, None, list, dict)

64-bit integers come back as plain ints (u64 unsigned, s64 signed).  Anything malformed raises BymlError.
"""
from __future__ import annotations

import struct


class BymlError(ValueError):
    pass


def parse(d: bytes):
    if d[:2] == b'BY': e = '>'
    elif d[:2] == b'YB': e = '<'
    else: raise BymlError('not a BYML file')
    try:
        return _Reader(d, e).root()
    except (struct.error, IndexError, ValueError, UnicodeDecodeError) as ex:
        if isinstance(ex, BymlError): raise
        raise BymlError(f'malformed BYML: {ex}') from ex


class _Reader:
    def __init__(self, d: bytes, e: str):
        self.d, self.e = d, e
        self.big = e == '>'
        self.keys = self.table(self.u32(4))
        self.strs = self.table(self.u32(8))
        self.rootoff = self.u32(12)

    def u32(self, o: int) -> int:
        return struct.unpack_from(self.e + 'I', self.d, o)[0]

    def count(self, o: int) -> int:
        return int.from_bytes(self.d[o + 1:o + 4], 'big' if self.big else 'little')

    def table(self, o: int) -> list[str]:
        if not o: return []
        if self.d[o] != 0xc2: raise BymlError('string table expected')
        n = self.count(o)
        offs = [self.u32(o + 4 + 4 * i) for i in range(n + 1)]
        return [self.d[o + offs[i]:self.d.index(b'\0', o + offs[i])].decode('utf-8') for i in range(n)]

    def root(self):
        if not self.rootoff: return None
        return self.node(self.rootoff)

    def value(self, t: int, v: int):
        e, d = self.e, self.d
        if t == 0xa0: return self.strs[v]
        if t in (0xc0, 0xc1): return self.node(v)
        if t == 0xd0: return bool(v)
        if t == 0xd1: return struct.unpack(e + 'i', struct.pack(e + 'I', v))[0]
        if t == 0xd2: return struct.unpack(e + 'f', struct.pack(e + 'I', v))[0]
        if t == 0xd3: return v
        if t == 0xd4: return struct.unpack_from(e + 'q', d, v)[0]
        if t == 0xd5: return struct.unpack_from(e + 'Q', d, v)[0]
        if t == 0xd6: return struct.unpack_from(e + 'd', d, v)[0]
        if t == 0xff: return None
        raise BymlError(f'unsupported node type 0x{t:02x}')

    def node(self, o: int):
        t, n, d = self.d[o], self.count(o), self.d
        if t == 0xc0:
            ts = d[o + 4:o + 4 + n]
            vo = o + 4 + (n + 3) // 4 * 4
            return [self.value(ts[i], self.u32(vo + 4 * i)) for i in range(n)]
        if t == 0xc1:
            out = {}
            for i in range(n):
                b = o + 4 + 8 * i
                out[self.keys[int.from_bytes(d[b:b + 3], 'big' if self.big else 'little')]] = self.value(d[b + 3], self.u32(b + 4))
            return out
        raise BymlError(f'container node expected, got 0x{t:02x}')
