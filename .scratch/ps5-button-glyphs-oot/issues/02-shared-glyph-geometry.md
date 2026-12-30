# 02 Shared PS5 glyph geometry

Status: resolved
Type: task
Spec: ../spec.md

Give `dm/tools/ps5_glyphs.py` a geometry layer: the ✕ ○ □ △ symbols, the L1 R1 L2 R2 L3 R3 labels, Options (≡) and Create as closed vector paths in unit coordinates (fill rule stated), independent of Pillow. Engage's raster renderer draws from it and its output stays byte-identical. The OoT tool (04, 05) turns the paths into font outlines and texture art.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network.

## Acceptance
- Existing `test_ps5_glyphs.py` / `test_engage_ps5_glyphs.py` pass where the venv allows (UnityPy is not in `.venv`; say so if skipped); new tests: each symbol has paths, paths are deterministic, and rasterising the paths matches the existing renderer's output.

## Answer

`dm/tools/ps5_glyphs.py` has `SYMBOL_LABELS` (Cross Circle Square Triangle L1 R1 L2 R2 L3 R3 Options Create), `FILL_RULE = 'nonzero'` and `symbol_paths(label)`: closed contours in unit coordinates (0..1 over the 48 px cell, y down), symbol only, no plate. Strokes are overlapping round-capped contours of one winding; the Circle hole is a reversed contour. Engage's renderer draws from the same ops (`_symbol_ops`), so its output is byte-identical (golden SHA-256 of 56 renders in `test_ps5_glyph_geometry.py`). Tests: `test_ps5_glyph_geometry.py` (paths exist, deterministic, raster of the paths matches the renderer's ink within 20% of ink area, since Pillow draws about 1/8 supersample px fat) and `test_ps5_glyphs.py`: 19 pass on the Mac. `test_engage_ps5_glyphs.py` could not run (no UnityPy in `.venv`).
