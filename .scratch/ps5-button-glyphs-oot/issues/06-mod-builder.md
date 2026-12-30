# 06 OoT mod builder CLI

Status: resolved
Type: task
Spec: ../spec.md
Blocked by: 04, 05

`dm/tools/oot_ps5_glyphs.py`: `--romfs --out [--preview] [--astcenc]` (spec Implementation Decisions). SHA-256 of every input file checked against the values recorded from the real RomFS (identical in 1.1.1 and 1.1.3), font + BNTX edits, size table raised only where needed and written only then, report of every replacement and raised entry, nothing written unless everything succeeded, deterministic output mirroring RomFS paths.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network.

## Acceptance
- `dm/tools/tests/test_oot_ps5_glyphs.py`: the spec's Seam 1 checks, end to end through `main()` on the fixture.
- The host-run `oot-ps5-mod` command builds the real overlay (if the encoder is installed), reporting what it replaced and whether the size table was written.

## Answer

`dm/tools/oot_ps5_glyphs.py` (`--romfs --out [--preview] [--astcenc]`, `main(argv, build=None)`), tested by `dm/tools/tests/test_oot_ps5_glyphs.py` (13 tests, Mac, fixture plus a fake astcenc).

- `Build` holds the build's data: SHA-256 of the four stored (compressed) inputs (dictionary pack, External font, Common bntx, size table), the glyph map and the texture names. Tests pass their own `Build` for the fixture. Hashes were recorded from the v131072 (1.1.1) RomFS image only; no 1.1.3 image is in the build folder, so "identical in 1.1.3" is still the game note's claim, not checked here.
- Fails closed: hash mismatch or missing file, `replace_glyphs` returning anything but the full glyph map, a texture not replaced, a size-table without an entry for a changed file, a missing encoder (the error names ARM's releases page). Everything is built in memory first; a stale size table in `--out` that this run does not need is removed.
- Size table: only the font entry rose on the real files (14,856 -> 16,752); the table is written only then. The BNTX is recompressed with plain zstd.
- The real build computed fully on the Mac (12 glyphs, 10 textures, real astcenc), but the host-run `oot-ps5-mod` job could not create `<NSP folder>/mods` (Operation not permitted for that job's sandbox), so no overlay was written and the determinism and preview checks on the real files are open. Create the `mods` folder (or allow the job to write there) and rerun `oot-ps5-mod`.
- Real build (host-run `oot-ps5-mod`, after creating `<NSP folder>/mods/ps5_glyphs` — the host-run sandbox can't create the parent `mods/`): 12 glyphs and 10 textures replaced; size table raised only for the External font (14,856 → 17,032 since the fix below; first 16,752, which crashed the game at boot: see the game note, Size table); wrote font .zs 13,180 B, Common bntx .zs 64,832,128 B, size table .zs 1,376,558 B. Two runs gave identical SHA-256 for all three files.
