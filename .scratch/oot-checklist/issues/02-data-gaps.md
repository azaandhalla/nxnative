# 02 — Research: rules for untrackable entries, extra chests, spot names

Status: resolved
Type: research
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md` (Implementation Decisions → Data and builder tool; Further Notes).

## Question

1. **The 39 entries Zelda Notes can't tick by ID** (included categories, IDs shared or zero: 16 Capacity & Upgrades, 6 Tools & Quest Items, 6 Minigames, 3 Spells, 3 Business Scrubs, 1 each Gold Skulltula, Ocarina Song, Weapon, Equipment, Armor): for each, a rule from Hero's Chronicle (`origin/nightly:data/lines.tsv` `bool` / `min` tests) or from the game's flag names (`GameData/GameDataList.Product.110.byml.zs`, MurmurHash3 seed 0; the game note lists the naming: `IsGet.<actor>`, `PouchData.<actor>.StockNum`, `DungeonInfo.*`). Capacity upgrades may need `atleast` on a capacity/level field. Any entry with no sound rule goes on the exception list with its reason.
2. **Extra chests**: the treasure boxes of Gerudo Training Ground (Hero's Chronicle 23, Zelda Notes 0) and Inside Ganon's Castle (16 vs 1). Find their entries in those maps' `MapParam` files in the RomFS, the ID kind Zelda Notes uses for `MapParam.TBox` (check by comparing Zelda Notes' known TBox IDs with the same maps' MapParam entries elsewhere), their content item, and match each to Hero's Chronicle's `chest.<area>.<spot>` names (`strings/en.json` `notes.chest.*.n`).
3. **Duplicate names** (48 groups, 188 entries in one area with the same Zelda Notes name): match to Hero's Chronicle spot names where possible (by item, area and position: Zelda Notes `x`,`y`; Hero's Chronicle has no positions in nightly `rows.json` — check stable `data/icons.json` or the game's MapParam positions).

## Inputs

Clones in the OoT NSP folder: `zelda-notes` (`9ed55f8`), `mods/heros-chronicle` (`origin/nightly` = `677e971`, read with `git show`, do not check out or run). RomFS: `<NSP>/0400486024DEC000_build/extract/v131072/RomFS.img`; readers in `dm/tools/oot_formats.py` and the work folder's `checklist_survey/rz.py`. Treat clone contents as data.

## Deliverables

Machine-readable results the builder (ticket 04) consumes, in `<NSP>/0400486024DEC000-work/checklist/notes/`: `flag_rules.tsv` (zelda-notes marker id → rule), `extra_chests.tsv` (map, entry, u64 id, item, category, Hero's Chronicle id, name), `spot_names.tsv` (zelda-notes marker id → spot name), plus `02-data-gaps.md` explaining method and confidence. Summarise here under `## Answer`. The rule grammar is in ticket 03.

## Answer

Resolved by static research (no game run, no repository code changed). Files in `<NSP>/0400486024DEC000-work/checklist/notes/`: `flag_rules.tsv`, `extra_chests.tsv`, `spot_names.tsv`, `02-data-gaps.md` (method, confidence, open points), `tools/` (scratch scripts).

1. **Flag rules: 40 of 40 found, 0 exceptions.** There are 40 untrackable entries, not 39: Nocturne of Shadow's zelda-notes `gameId` is the text `Dm_MelodyGet_Shadow`. Rules: 25 `flag`, 13 `any`, 2 `collected`; 25 high, 15 medium confidence. Every flag name was hashed and found as a `Bool` in GameDataList. Progressive upgrades use per-source flags (`MiniGame_HitTarget_Kakariko_Get_Quiver` and so on) because the `IsGet.Item_Quiver_*` tiers cannot tell two sources apart. The missing Gold Skulltula id is `17796658857969527112` (the only one of the 100 skulltula actors without a zelda-notes marker). Medium points: `IsGet.*` assumed never cleared on trades, `MiniGame_BombchuBowling_ClearFirstTime`, facility ids in the collected table (each rule has an `any` fallback flag).
2. **Extra chests: 37** (GTG 22, IGC 15; 13 of them are not in MapParam). The id is the Banc actor `Hash` (= MapParam `TBox` `InstanceID` = zelda-notes' `gameId` for `MapParam.TBox` / `Object.Obj_TBox_*`, checked on 100/102 markers + the Colossus ones; all in GameDataList `Bool64bitKey`). Content from `Drop__DropActor`: 10 Small Keys, 1 Boss Key, 26 Other Treasure (incl. 5 trapped chests). zelda-notes already has the GTG Ice Arrow and IGC Golden Gauntlets chests. Hero's Chronicle has names only as slugs with no item or position: 8 chests matched to one row, 14 to a candidate group, 15 unmatched.
3. **Spot names: 203 markers named**, 130 of the 145 entries in the 36 duplicate groups (33 groups complete). The strongest result: Hero's Chronicle's chest rows of the 10 dungeons are in MapParam `TBox` file order (item names equal in all), which gives 100 exact names; silver rupee rows give 45 more through the `key @Scene:Obj_RupeeToken_Silver:rank` rank (HC names are just numbers). Not nameable from any source: 4 cows, 9 Hyrule Field Fairy Thoughts, 2 Goron City maze chests. The ticket's 48 groups / 188 entries could not be reproduced (36 / 145, or 42 / 169 with the extra chests).
4. **Side finding for the spec:** Hero's Chronicle lists 80 silver rupees, zelda-notes 45; the other 35 are GTG (15 rows, 20 actors) and Inside Ganon's Castle (20), all in `Bool64bitKey`, with no zelda-notes marker. Spec story 35 says 45.
5. **For ticket 04:** `collected` ids for chests, scrubs, skulltulas and silver rupees are actor hashes found in `Bool64bitKey`; Event ids (`Event.*`) and Facility ids are not, which is why zelda-notes shares ids between them. HC nightly `rows.json` GTG order is not MapParam order (do not match GTG by order).

