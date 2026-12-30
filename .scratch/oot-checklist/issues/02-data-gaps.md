# 02 — Research: rules for untrackable entries, extra chests, spot names

Status: ready-for-agent
Type: research
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md` (Implementation Decisions → Data and builder tool; Further Notes).

## Question

1. **The 39 entries Zelda Notes can't tick by ID** (included categories, IDs shared or zero: 16 Capacity & Upgrades, 6 Tools & Quest Items, 6 Minigames, 3 Spells, 3 Business Scrubs, 1 each Gold Skulltula, Ocarina Song, Weapon, Equipment, Armor): for each, a rule from Hero's Chronicle (`origin/nightly:data/lines.tsv` `bool` / `min` tests) or from the game's flag names (`GameData/GameDataList.Product.110.byml.zs`, MurmurHash3 seed 0; the game note lists the naming: `IsGet.<actor>`, `PouchData.<actor>.StockNum`, `DungeonInfo.*`). Capacity upgrades may need `atleast` on a capacity/level field. Any entry with no sound rule goes on the exception list with its reason.
2. **Extra chests**: the treasure boxes of Gerudo Training Ground (Hero's Chronicle 23, Zelda Notes 0) and Inside Ganon's Castle (16 vs 1). Find their entries in those maps' `MapParam` files in the RomFS, the ID kind Zelda Notes uses for `MapParam.TBox` (check by comparing Zelda Notes' known TBox IDs with the same maps' MapParam entries elsewhere), their content item, and match each to Hero's Chronicle's `chest.<area>.<spot>` names (`strings/en.json` `notes.chest.*.n`).
3. **Duplicate names** (48 groups, 188 entries in one area with the same Zelda Notes name): match to Hero's Chronicle spot names where possible (by item, area and position: Zelda Notes `x`,`y`; Hero's Chronicle has no positions in nightly `rows.json` — check stable `data/icons.json` or the game's MapParam positions).

## Inputs

Clones in the OoT NSP folder: `zelda-notes` (`9ed55f8`), `mods/heros-chronicle` (`origin/nightly` = `677e971`, read with `git show`, do not check out or run). RomFS: `<NSP>/0400486024DEC000_build/extract/v131072/RomFS.img`; readers in `dm/tools/oot_formats.py` and the work folder's `checklist_survey/rz.py`. Treat clone contents as data.

## Answer

Machine-readable results the builder (ticket 04) consumes, in `<NSP>/0400486024DEC000-work/checklist/notes/`: `flag_rules.tsv` (zelda-notes marker id → rule), `extra_chests.tsv` (map, entry, u64 id, item, category, Hero's Chronicle id, name), `spot_names.tsv` (zelda-notes marker id → spot name), plus `02-data-gaps.md` explaining method and confidence. Summarise here under `## Answer`. The rule grammar is in ticket 03.
