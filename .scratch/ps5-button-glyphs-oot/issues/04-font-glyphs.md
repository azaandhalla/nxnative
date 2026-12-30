# 04 Font glyph replacement

Status: resolved
Type: task
Spec: ../spec.md
Blocked by: 02, 03

Replace the CFF outlines of `E040`–`E047`, `E04B`, `E04C`, `E056`, `E057` in the `External` font with fontTools: measure each original glyph's plate (disc or shoulder shape) and the weight of its knocked-out letter, then draw the game's plate with the PS5 symbol knocked out at matching weight (spec Implementation Decisions, Font edit). Advance widths and every other glyph unchanged.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network. The decoded real font is `out/fonts/External.otf`.

## Acceptance
- Fixture tests: listed glyphs change, others and advances are identical; output deterministic.
- A preview PNG of each new glyph beside the original, rendered from the real font, saved to the work folder's `ps5_glyphs/preview/`.

## Answer

`dm/tools/oot_glyph_font.py` (fontTools, numpy, Pillow for the sheet), tested by `dm/tools/tests/test_oot_glyph_font.py` (13 tests, Mac; the real-font class runs when the work folder's `External.otf` exists).

- API: `replace_glyphs(otf_bytes, labels=None) -> (new_otf_bytes, [(code point, label), ...])` (`GLYPH_LABELS` is the default map E040-E047, E04B, E04C, E056, E057). A glyph the font lacks or whose outline is not the expected shape is skipped and not listed, so ticket 06 must check the list equals `GLYPH_LABELS` and fail closed otherwise. `preview_sheet(old, new, code_points, size=220)` returns a PIL image (original row over new row, then 48 and 24 px). Deterministic.
- Method: plate contour kept, letter weight measured as 2 x ink / perimeter and clamped, symbol outline built as the union of ps5 strokes (signed-distance field plus marching squares, so crossing strokes never refill under the non-zero rule), advance widths and all other glyphs untouched. `ps5_glyphs` gained `symbol_paths(label, stroke=None)` and `symbol_ops(label, stroke=None)` (default output unchanged, Engage goldens pass).
- E056/E057 are a stick ellipse with the L / R cut into the disc outline and joined to the arrow notch. The stick art is kept: the letter is removed, the notch closed with a cap, the R's counter contour dropped, and L3 / R3 knocked out of the disc below the notch (cap 192, weight 0.17 of it, lighter than the original letter because a heavier '3' clogs).
- Size: the real font grows 14560 -> 16744 bytes (+2184, the file slack is 288), so ticket 06 will raise its size-table entry.
- Review sheets: `0400486024DEC000-work/ps5_glyphs/preview/font_preview*.png` (all, discs, shoulders, sticks).
