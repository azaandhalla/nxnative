# 07 — Icons, font and packing

Status: resolved
Type: task
Blocked by: 04

Spec: `.scratch/oot-checklist/spec.md` (icons in Data and builder tool; Packing; user stories 10–12, 54).

- A pack-time mode of the builder (or a sibling tool) that extracts category icons from the game's UI texture archive (`UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx.zs`; BNTX/ASTC code from the PS5 mod tools) into the build folder, falls back to Zelda Notes SVGs / Hero's Chronicle PNGs (MIT, notices carried), and reports the source per category.
- The game's UI font unwrapped for the views (bfotf code in `dm/tools/oot_formats.py`), into the build folder.
- `scripts/build_ipa_from_nsp.py` carries the profile's `checklist.tsv`, the icons and the font into the Mac build beside the rewritten modules (as `game_profile.tsv`), and passes their location to the host; a profile without the table packs as before. Tests with synthetic inputs (prior art: `dm/tools/tests/test_nsp_*`).

## Answer

Merged as `25252f762` (`#category` order rows in the table and `ck_parse`; spec numbers 561 / 80) and `30447227e` (`dm/tools/oot_checklist_assets.py`, `checklist_icons/`, packing in the NSP script, `pack_app.py`, `launcher.c`; `DM_CHECKLIST_DIR` names `<build folder>/checklist/` or the app's `Resources/checklist`: table, notices, `icons/<slug>.png`, `icons.tsv`, `font.otf` / `font_medium.otf` = Cetra Display Pro). Icons: game 13 (Gold Skulltulas, Heart Pieces, Heart Containers, Bottles, Ocarina Songs, Minigames, Magic Bean Spots, Masks, Spells, Other Treasure, Equipment & Tools, Small Keys, Boss Keys), Hero's Chronicle 3 (Silver Rupees, Cows, Fairy Thoughts), text 9 (Big Poes, Business Scrubs, Weapons, Armor & Shields, Shields, Tools & Quest Items, Capacity & Upgrades, Dungeon Maps, Compasses). Open: Zelda Notes SVGs unused (no rasterizer); `test_env_switches` complains about `DM_CHECKLIST_CAPTURE` (from 05) and `DM_VENV`.
