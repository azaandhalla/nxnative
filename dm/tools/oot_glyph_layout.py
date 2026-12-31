#!/usr/bin/env python3
"""PlayStation layout of the action-command diamond for Ocarina of Time (Nintendo Switch Online): the
`DoCommand_00` HUD layout inside `UI/Layout2Archive/Common...blarc`.

    relayout_docommand(buil_bytes) -> new buil bytes (same length)
    replace_layouts(blarc_bytes)   -> (new blarc bytes, [report lines])

The HUD shows four small button icons in a diamond with the pressed action's button highlighted as a pill with
the guide text.  The game draws one group of panes per button (`N_A_00`, `N_B_00`, `N_X_00`, `N_Y_00`), each with
the three other buttons' icons (`P_*`) and its own highlighted button (`N_Btn*`), and the slots are the Switch
face button positions: Y left, X top, A right, B bottom.  The mod redraws A as Cross, B as Circle, X as Square
and Y as Triangle ("Buttons by letter"), so without this pass the diamond puts Cross on the right.  PlayStation
puts Cross at the bottom, Circle right, Square left, Triangle top, i.e. A and B trade places and X and Y trade
places.  The pass edits only the pane records of that one layout (a `.buil`, Nintendo's UI layout binary:
`BFFH` header, then tables of 64-bit offsets; the pane table is the names array at +0x118, the record array at
+0x120 and the pane count at +0x130, each record 0x44 bytes: u32 words, scale x y at 4 5, translation x y at 7 8,
parent at 10, size w h at 11 12, flags at 14, table indices at 15 16):

  * each group's icons (`P_*`, three per group) move to the PlayStation slot of their letter;
  * each highlighted button's panes (`N_Btn*` and its five children: the pill windows and the two texts) take
    the transform (scale, translation, size, flags) that its new slot's button had, so the pill leaves the slot
    the way the original does there: the bottom and right and top slots extend right, the left slot is mirrored
    and extends left.  Pairs: A with B, X with Y;
  * the diamond base pictures (`P_Base*`: three discs with a notch where the highlight sits, drawn from
    `DoCommandCrossBase_A_00` / `_B_00`, mirrored for X and Y) trade their scale and picture indices the same way
    (A with B, X with Y), so the notch follows the highlight.

Fail-closed: the pane table must have the expected names, parents, old slot positions and matching flags, or
nothing is changed.  Same layout in, same bytes out; the file keeps its length.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oot_formats as of    # noqa: E402

LAYOUT = 'DoCommand_00.buil'
STRIDE = 0x44
NAMES_AT, RECORDS_AT, COUNT_AT = 0x118, 0x120, 0x130
SX, SY, TX, TY, PARENT, W, H, FLAGS, REF1, REF2 = 4, 5, 7, 8, 10, 11, 12, 14, 15, 16
BTN_WORDS = (SX, SY, TX, TY, W, H, FLAGS)
BASE_WORDS = (SX, SY, REF1, REF2)

# slot centres (x right, y up) of the Switch face-button diamond and of the PlayStation one
SWITCH = {'A': (80.0, 0.0), 'B': (0.0, -80.0), 'X': (0.0, 80.0), 'Y': (-80.0, 0.0)}
PLAYSTATION = {'A': (0.0, -80.0), 'B': (80.0, 0.0), 'X': (-80.0, 0.0), 'Y': (0.0, 80.0)}
SWAPS = (('A', 'B'), ('X', 'Y'))
GROUPS = {'A': 'N_A_00', 'B': 'N_B_00', 'X': 'N_X_00', 'Y': 'N_Y_00'}
BTN_PARTS = ('N_Btn{}_00', 'W_Base{}_00', 'N_Base{}Decide_00', 'W_Base{}Decide_00', 'T_Guide{}_00', 'T_Key{}_00')
# per group: the icon pane of each of the other three letters
ICONS = {'A': {'B': 'P_B_00', 'X': 'P_X_00', 'Y': 'P_Y_00'},
         'B': {'A': 'P_A_00', 'X': 'P_X_02', 'Y': 'P_Y_02'},
         'X': {'A': 'P_A_02', 'B': 'P_B_03', 'Y': 'P_Y_04'},
         'Y': {'A': 'P_A_01', 'B': 'P_B_02', 'X': 'P_X_03'}}
BASES = {'A': 'P_BaseA_00', 'B': 'P_BaseB_00', 'X': 'P_BaseX_00', 'Y': 'P_BaseY_00'}


class LayoutError(of.FormatError):
    pass


class Panes:
    """The pane records of a .buil: `names`, `offset` of each record, word access."""

    def __init__(self, d: bytearray):
        self.d = d
        try:
            names_at, = struct.unpack_from('<Q', d, NAMES_AT)
            recs_at, = struct.unpack_from('<Q', d, RECORDS_AT)
            n, = struct.unpack_from('<I', d, COUNT_AT)
            if not 0 < n < 4096: raise LayoutError(f'pane count {n}')
            self.names = []
            self.offsets = []
            for i in range(n):
                p, = struct.unpack_from('<Q', d, names_at + 8 * i)
                self.names.append(bytes(d[p:d.index(b'\0', p)]).decode('ascii'))
                o, = struct.unpack_from('<Q', d, recs_at + 8 * i)
                if o + STRIDE > len(d): raise LayoutError('pane record outside the file')
                self.offsets.append(o)
        except (struct.error, ValueError, UnicodeDecodeError) as e:
            raise LayoutError(f'not a pane table of the expected shape: {e}') from None
        self.index = {nm: i for i, nm in enumerate(self.names)}
        if len(self.index) != n: raise LayoutError('duplicate pane names')

    def pane(self, name: str) -> int:
        try:
            return self.index[name]
        except KeyError:
            raise LayoutError(f'pane {name} not found') from None

    def get(self, name: str, word: int) -> int:
        return struct.unpack_from('<I', self.d, self.offsets[self.pane(name)] + 4 * word)[0]

    def set(self, name: str, word: int, value: int) -> None:
        struct.pack_into('<I', self.d, self.offsets[self.pane(name)] + 4 * word, value)

    def getf(self, name: str, word: int) -> float:
        return struct.unpack('<f', struct.pack('<I', self.get(name, word)))[0]

    def setf(self, name: str, word: int, value: float) -> None:
        self.set(name, word, struct.unpack('<I', struct.pack('<f', value))[0])

    def pos(self, name: str) -> tuple[float, float]:
        return self.getf(name, TX), self.getf(name, TY)

    def parent(self, name: str) -> str | None:
        p = self.get(name, PARENT)
        return self.names[p] if p < len(self.names) else None


def _near(a, b) -> bool:
    return abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) < 0.01


def relayout_docommand(buil: bytes) -> bytes:
    """`DoCommand_00.buil` with the diamond in PlayStation order (see the module docstring)."""
    d = bytearray(buil)
    p = Panes(d)
    # --- check everything first: the layout must be the Switch one, with the shapes the pass assumes
    for g, grp in GROUPS.items():
        for letter, name in ICONS[g].items():
            if p.parent(name) != grp: raise LayoutError(f'{name} is not a child of {grp}')
            if not _near(p.pos(name), SWITCH[letter]):
                raise LayoutError(f'{name} is at {p.pos(name)}, not the Switch slot {SWITCH[letter]}: layout already changed?')
        btn = BTN_PARTS[0].format(g)
        if p.parent(btn) != grp: raise LayoutError(f'{btn} is not a child of {grp}')
        if not _near(p.pos(btn), SWITCH[g]):
            raise LayoutError(f'{btn} is at {p.pos(btn)}, not the Switch slot {SWITCH[g]}: layout already changed?')
        if p.parent(BASES[g]) != grp: raise LayoutError(f'{BASES[g]} is not a child of {grp}')
    for a, b in SWAPS:
        for pa in BTN_PARTS:
            na, nb = pa.format(a), pa.format(b)
            if p.pane(na) - p.get(na, PARENT) != p.pane(nb) - p.get(nb, PARENT):
                raise LayoutError(f'{na} and {nb} sit differently in their trees')
            if (p.get(na, FLAGS) ^ p.get(nb, FLAGS)) & ~0x1000:
                raise LayoutError(f'{na} and {nb} differ in more than the alignment flag: {p.get(na, FLAGS):#x} {p.get(nb, FLAGS):#x}')
        if p.get(BASES[a], FLAGS) != p.get(BASES[b], FLAGS): raise LayoutError(f'{BASES[a]} and {BASES[b]} differ in kind')
    # --- the icons: each to the PlayStation slot of its letter
    for g in GROUPS:
        for letter, name in ICONS[g].items():
            p.setf(name, TX, PLAYSTATION[letter][0])
            p.setf(name, TY, PLAYSTATION[letter][1])
    # --- highlighted buttons and base pictures: trade their transforms in pairs
    for a, b in SWAPS:
        for pat in BTN_PARTS:
            _swap(p, pat.format(a), pat.format(b), BTN_WORDS)
        _swap(p, BASES[a], BASES[b], BASE_WORDS)
    # --- the highlighted button of each group sits at its PlayStation slot now (checked: the pairs' slots)
    for g in GROUPS:
        btn = BTN_PARTS[0].format(g)
        if not _near(p.pos(btn), PLAYSTATION[g]):
            raise LayoutError(f'{btn} ended at {p.pos(btn)}, not {PLAYSTATION[g]}')
    return bytes(d)


def _swap(p: Panes, a: str, b: str, words) -> None:
    for w in words:
        va, vb = p.get(a, w), p.get(b, w)
        p.set(a, w, vb)
        p.set(b, w, va)


def replace_layouts(blarc: bytes) -> tuple[bytes, list[str]]:
    """The Common archive (decompressed SARC) with its DoCommand layout redone in every copy the archive holds
    (the UI archives store each layout four times under one name); the report lines."""
    new, n = of.sarc_replace(blarc, LAYOUT, relayout_docommand)
    return new, [f'{LAYOUT} ({n} copies)']


def diamond(buil: bytes) -> dict[str, dict[str, tuple[float, float]]]:
    """For a review or a test: per group, the position of each letter's slot ('A' ... 'Y': the highlighted button
    and the three icons)."""
    p = Panes(bytearray(buil))
    out = {}
    for g in GROUPS:
        slots = {g: p.pos(BTN_PARTS[0].format(g))}
        for letter, name in ICONS[g].items(): slots[letter] = p.pos(name)
        out[g] = slots
    return out


def preview_sheet(old: bytes, new: bytes, path, scale: float = 0.9) -> None:
    """PNG schematic of the four button states, before (top row) and after (bottom row): a disc per icon labelled
    with its letter, the highlighted button as a wider rounded box (it leaves its slot to the right, or to the
    left when its pane is mirrored), the base picture's notch not drawn."""
    from PIL import Image, ImageDraw
    cell = 280
    img = Image.new('RGB', (cell * 4, cell * 2), (70, 70, 70))
    dr = ImageDraw.Draw(img)
    for row, buil in enumerate((old, new)):
        p = Panes(bytearray(buil))
        for col, g in enumerate(GROUPS):
            cx, cy = col * cell + cell // 2, row * cell + cell // 2
            for letter, (x, y) in diamond(buil)[g].items():
                px, py = cx + x * scale, cy - y * scale
                if letter == g:
                    mirrored = p.getf(f'W_Base{g}_00', SX) < 0
                    x0, x1 = (px - 90, px + 16) if mirrored else (px - 16, px + 90)
                    dr.rounded_rectangle((x0, py - 16, x1, py + 16), 16, fill=(236, 236, 236))
                    dr.ellipse((px - 14, py - 14, px + 14, py + 14), fill=(20, 20, 20))
                else:
                    dr.ellipse((px - 22, py - 22, px + 22, py + 22), fill=(120, 120, 120))
                dr.text((px - 3, py - 5), letter, fill=(255, 255, 255) if letter != g else (255, 255, 255))
    img.save(path)
