# 03 OoT container formats and test fixture

Status: resolved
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

## Answer

`dm/tools/oot_formats.py` (stdlib + `zstandard`) and the fixture builder `dm/tools/tests/oot_fixture.py`, tested by `dm/tools/tests/test_oot_formats.py` (27 tests, Mac).

- API: `RomFS(folder|RomFS.img).read/exists`; `load_dicts`, `zs_decompress`, `zs_compress(data, dicts, dict_id)`, `frame_dict_id`; `bfotf_unwrap -> (Bfotf, otf)`, `bfotf_wrap`; `bntx_textures`, `bntx_read` (linear blocks), `bntx_write` (returns a copy); `Restbl.get/raise_size/pack`.
- Fixture: `oot_fixture.build(root)` writes a synthetic RomFS (pack with dictionaries 1 and 3, wrapped CFF font with glyphs E040/E041/E044/E04B and a D-pad E049, BNTX with two ocarina ASTC textures, a BC4 `KeyTexFontA_00` and an unrelated one, size table with 288 bytes of font slack and a named collision entry) and returns a `Fixture`.
- Real files (RomFS.img, container, stdlib + libzstd): dictionaries 1-4 found; font unwrap/rewrap byte-identical (14568 bytes), recompress with dictionary 1 decompresses back; the font's table slack is 288 bytes; `Common.bntx` lists 878 textures; `OcarinaButtonA..Y/L/R_00` are ASTC_4x4_SRGB 93x93 (block height 4 GOBs) and `KeyTexFontA/B/X/Y_00` BC4_UNORM 64x64; deswizzle then reswizzle of all ten is byte-identical to the file.

## Acceptance
- Round-trip tests on the fixture: every format unwraps/rewraps byte-identically; deswizzle→reswizzle is identity; size-table edit changes one entry only.
- Checked once against the real files in the RomFS image (from the container is fine with stdlib + system libzstd, or via host-run): unwrap/rewrap and recompress-decompress of the real font, the real BNTX table read lists `OcarinaButtonA_00` and `KeyTexFontA_00` with the formats in the spec.
