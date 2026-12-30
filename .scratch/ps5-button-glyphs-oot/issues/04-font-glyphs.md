# 04 Font glyph replacement

Status: ready-for-agent
Type: task
Spec: ../spec.md
Blocked by: 02, 03

Replace the CFF outlines of `E040`–`E047`, `E04B`, `E04C`, `E056`, `E057` in the `External` font with fontTools: measure each original glyph's plate (disc or shoulder shape) and the weight of its knocked-out letter, then draw the game's plate with the PS5 symbol knocked out at matching weight (spec Implementation Decisions, Font edit). Advance widths and every other glyph unchanged.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network. The decoded real font is `out/fonts/External.otf`.

## Acceptance
- Fixture tests: listed glyphs change, others and advances are identical; output deterministic.
- A preview PNG of each new glyph beside the original, rendered from the real font, saved to the work folder's `ps5_glyphs/preview/`.
