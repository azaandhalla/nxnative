# 07 — Icons, font and packing

Status: ready-for-agent
Type: task
Blocked by: 04

Spec: `.scratch/oot-checklist/spec.md` (icons in Data and builder tool; Packing; user stories 10–12, 54).

- A pack-time mode of the builder (or a sibling tool) that extracts category icons from the game's UI texture archive (`UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx.zs`; BNTX/ASTC code from the PS5 mod tools) into the build folder, falls back to Zelda Notes SVGs / Hero's Chronicle PNGs (MIT, notices carried), and reports the source per category.
- The game's UI font unwrapped for the views (bfotf code in `dm/tools/oot_formats.py`), into the build folder.
- `scripts/build_ipa_from_nsp.py` carries the profile's `checklist.tsv`, the icons and the font into the Mac build beside the rewritten modules (as `game_profile.tsv`), and passes their location to the host; a profile without the table packs as before. Tests with synthetic inputs (prior art: `dm/tools/tests/test_nsp_*`).
