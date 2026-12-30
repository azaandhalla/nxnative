# 06 OoT mod builder CLI

Status: ready-for-agent
Type: task
Spec: ../spec.md
Blocked by: 04, 05

`dm/tools/oot_ps5_glyphs.py`: `--romfs --out [--preview] [--astcenc]` (spec Implementation Decisions). SHA-256 of every input file checked against the values recorded from the real RomFS (identical in 1.1.1 and 1.1.3), font + BNTX edits, size table raised only where needed and written only then, report of every replacement and raised entry, nothing written unless everything succeeded, deterministic output mirroring RomFS paths.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network.

## Acceptance
- `dm/tools/tests/test_oot_ps5_glyphs.py`: the spec's Seam 1 checks, end to end through `main()` on the fixture.
- The host-run `oot-ps5-mod` command builds the real overlay (if the encoder is installed), reporting what it replaced and whether the size table was written.
