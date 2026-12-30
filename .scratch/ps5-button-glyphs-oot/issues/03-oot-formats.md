# 03 OoT container formats and test fixture

Status: ready-for-agent
Type: task
Spec: ../spec.md

The read/write layer the mod builder needs, for Ocarina of Time's RomFS (findings in the spec's Solution section and the work folder's scripts `lib.py`, `bntx.py`, `tex.py`, `fontscan.py`):
- read files from a RomFS folder or `RomFS.img` (`dm/tools/romfs.py`);
- zstd with the dictionaries from `Pack/ZsDic.pack.zs` (SARC), compress and decompress, choosing the dictionary by frame ID; plain zstd;
- bfotf: unwrap (8-byte header, XOR key from the `OTTO` magic) and re-wrap identically;
- BNTX: texture table (name, format, size, offset, block height), block-linear deswizzle and reswizzle, write a texture's data back in place;
- `RESTBL` size table: read, look up by CRC32 of path without `.zs`, raise an entry, write.
Plus a fixture builder in `dm/tools/tests/` that makes a tiny synthetic RomFS (dictionary pack, wrapped font, small BNTX, size table) for 04–06. No game data in the repo.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network.

## Acceptance
- Round-trip tests on the fixture: every format unwraps/rewraps byte-identically; deswizzle→reswizzle is identity; size-table edit changes one entry only.
- Checked once against the real files in the RomFS image (from the container is fine with stdlib + system libzstd, or via host-run): unwrap/rewrap and recompress-decompress of the real font, the real BNTX table read lists `OcarinaButtonA_00` and `KeyTexFontA_00` with the formats in the spec.
