# 01 Locate Engage's button-prompt assets and loading constraints

Status: resolved
Type: research
Spec: ../spec.md

Find, in the merged 2.0.0 RomFS image (`games/Fire Emblem Engage [NSZ]/0100A6301214E000_build/extract/v327680/RomFS.img`, read with `dm/tools/romfs.py` / `romfs_image.py`; do not extract the whole 16 GB image):

- Which Unity bundles, textures, sprites, sprite atlases and TextMeshPro sprite assets hold the button prompts (A/B/X/Y, L/R, ZL/ZR, +/−, stick clicks, sticks, D-pad), with names, atlas rectangles, pivots, sizes, texture formats.
- Whether prompts differ per language or region.
- Whether inline icons in text come from sprites or a font atlas.
- Engage's prompt style: plate shape, fill/outline colours, stroke weight, label font weight, padding. Save crops of the originals as PNGs.
- Whether the Addressables catalog checks bundle CRC/size/hash (and where the catalog lives), and what a changed bundle needs to load.

Write notes and crops to `games/Fire Emblem Engage [NSZ]/0100A6301214E000-work/ps5_glyphs/` (outside the repo; game-derived data never goes into the repo). Use a container venv with UnityPy (`/tmp/dmvenv/bin/python`; the shared Mac venv does not run here).

## Acceptance
- `notes.md` there lists every prompt asset with the data above, the catalog finding, and open questions.

## Answer

Findings, per-asset data, the catalog result and open questions are in `games/Fire Emblem Engage [NSZ]/0100A6301214E000-work/ps5_glyphs/notes.md` (crops in `crops/`, tables in `sprites.tsv` and `tmp_glyphs.tsv`).

- Prompts live in three language-independent places: SpriteAtlas `Button_Filled` (`fe_assets_ui/icon/buttonoutline/button_filled.bundle`, 21 sprites), SpriteAtlas `Button` (`fe_assets_ui/icon/button/button.bundle`, 19 sprites), and the TMP sprite asset `System` with its 2048x256 texture (`fe_assets_ui/icon/spriteassets/system.bundle` + `fe_assets_ui/icon/spritetexture/system.bundle`) for inline icons in text. Four bundles carry the main set; two more (`hub/muscleexercises/textures/stickl|stickr.bundle`) hold separate 200x200 stick prompts.
- Inline icons are sprites (message control code 0E 08 02 + glyph name), not a font atlas.
- Not per language or region.
- Catalog: `aa/catalog.bundle`, no CRC (all 27,150 entries Crc 0), no hash, `m_BundleSize` unused for local bundles; changed bundles load without a catalog change.
