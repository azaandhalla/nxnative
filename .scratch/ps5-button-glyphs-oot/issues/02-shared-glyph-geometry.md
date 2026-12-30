# 02 Shared PS5 glyph geometry

Status: ready-for-agent
Type: task
Spec: ../spec.md

Give `dm/tools/ps5_glyphs.py` a geometry layer: the ✕ ○ □ △ symbols, the L1 R1 L2 R2 L3 R3 labels, Options (≡) and Create as closed vector paths in unit coordinates (fill rule stated), independent of Pillow. Engage's raster renderer draws from it and its output stays byte-identical. The OoT tool (04, 05) turns the paths into font outlines and texture art.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network.

## Acceptance
- Existing `test_ps5_glyphs.py` / `test_engage_ps5_glyphs.py` pass where the venv allows (UnityPy is not in `.venv`; say so if skipped); new tests: each symbol has paths, paths are deterministic, and rasterising the paths matches the existing renderer's output.
