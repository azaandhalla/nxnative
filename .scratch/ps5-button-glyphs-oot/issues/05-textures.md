# 05 Texture replacement (ocarina notes, action HUD)

Status: resolved
Type: task
Spec: ../spec.md
Blocked by: 02, 03

Redraw `OcarinaButtonA/B/X/Y/L/R_00` (ASTC 4×4 sRGB, 93×93) as ✕ ○ □ △ L1 R1 keeping each note's plate, colours and look (decode the original, keep the plate, replace only the letter), and `KeyTexFontA/B/X/Y_00` (BC4 64×64 letter masks) as ✕ ○ □ △ masks at the original letters' size and weight. BC4 encoded in the tool; ASTC through an external `astcenc` (option `--astcenc`; otherwise search PATH and the running Python's `bin` for `astcenc`, `astcenc-neon`, `astcenc-avx2`, `astcenc-sse4.1`, `astcenc-sse2`). Missing encoder → clear error naming ARM's releases page, nothing written. Same format, size and offset, so the BNTX size is unchanged.

Work folder (game data, extraction scripts, decoded font, texture lists): `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/` (`tools/`, `out/`). Tests run on the Mac through host-run (`test` command, root `.venv`); the container has no Pillow/fontTools/zstandard and no network. The real encoder may not be installed yet; tests use a fake encoder.

## Acceptance
- Fixture tests with a fake encoder: the listed textures change, all other BNTX bytes identical; missing encoder → error, no output; deterministic.
- Preview PNGs (decoded with texture2ddecoder) of the real textures, new beside original, in the work folder's `ps5_glyphs/preview/` once the real encoder is available (note in the ticket if not).

## Answer

`dm/tools/oot_glyph_textures.py` (numpy, Pillow, texture2ddecoder; tests `dm/tools/tests/test_oot_glyph_textures.py`, 18 pass on the Mac).

- `replace_glyph_textures(bntx_bytes, encoder_path_or_None) -> (new bytes, [names replaced])`; `find_astcenc(explicit=None)` (explicit path, else PATH, else the Python's bin; names astcenc, -neon, -avx2, -sse4.1, -sse2); `EncoderError` (names ARM's releases page; raised before any work when an ASTC texture needs it); `preview_sheet(old, new, names, png)`; `PLATE_LABELS`, `MASK_LABELS`; `encode_bc4`, `redraw_plate`, `redraw_mask`.
- Method: letter = pixels differing from the plate's median fill; painted over by diffusion from the surrounding plate; symbol from `symbol_paths` scaled to the letter's height, strokes grown to the letter's measured weight, drawn in the letter's colour, shrunk if it would leave the plate. ASTC via `astcenc -cs in.png out.astc 4x4 -thorough`.
- Real encoder: `.venv/bin/astcenc` exists on the Mac and works. Review sheet (original above, new below): `0400486024DEC000-work/ps5_glyphs/preview/textures.png`.
