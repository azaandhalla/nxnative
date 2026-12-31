# 03: Heart pieces, Big Poes, bean spots and Fairy Thoughts from the map files

**What to build:** These rows tick from what the game records for them. The builder reads the Static and Dynamic Banc map files of every scene holding an included entry, each pinned by SHA-256, including the actors' `Dynamic` parameters and `Links`.
- Heart pieces (`HeartPieceAnchor`), first match wins:
  - `HeartPieceAnchor_GameDataPath` gives a flag (last path component);
  - else a link to a non-chest placement gives `collected <id>`;
  - else a link to a chest gives that chest's flag (ticket 01).
  - An anchor with none of these fails the build.
- Big Poes: the `PoeBig_IsCleared` parameter's flag.
- Magic Bean Spots: the `DiveInsectGameData` flag.
- Fairy Thoughts: actor `HrlField_Note_NN` → `flag HaveReadHrlField_NoteNN`.
- The report counts each rule source per category.

Spec: `.scratch/oot-checklist-ticks/spec.md` (Implementation Decisions → Data generator; Further Notes).

**Blocked by:** 01

**Status:** resolved

- [x] Builder tests (synthetic Banc with Dynamic params and Links): heart piece through each of path, placement link, chest link; unresolvable anchor fails; Poe and bean parameter flags; Fairy Thought name rule; changed map-file hash refused
- [x] Table regenerated and committed: 36 heart pieces (16 path, 14 placement, 6 chest), 10 Big Poes, 10 bean spots and 23 Fairy Thoughts with real rules
- [x] Offline check against the player's saves (ticket 01's script) and agreement with Hero's Chronicle `stable` on the 36 heart pieces; result in `## Answer`

## Answer

Resolved. `dm/tools/oot_checklist.py` pins the Static and Dynamic Banc files of 32 scenes (`MAP_PINS`: every scene holding a heart piece, Big Poe, bean spot or Fairy Thought, with its Adult / Child twins; 64 SHA-256 values in `romfs_hashes`, `Build.map_scenes`). Banc paths are `Banc/<scene up to the first "_">/<scene>_<kind>.bcett.byml.zs`. The new `MapIndex` indexes every actor by placement id (with its `Dynamic` parameters and the `Dst` of its `Links`) and gives the rule of an entry in one of the four categories. The table header names the scenes read.

- Heart pieces: the actor must be a `HeartPieceAnchor`. `HeartPieceAnchor_GameDataPath` gives `flag <last path component>`; else a link to a non-chest `...Heart_Piece` actor gives `collected <its id>`; else a link to a chest gives the chest's `flag 0x<hash>` (the struct, ticket 01). Links to anything else (areas, other anchors) are ignored; an anchor with none of these fails. 16 by path, 14 by placement link, 6 by chest link (the report counts the last two as "anchor link": 20).
- Big Poes: `PoeBig_IsCleared` of an `Enemy_Poe_Big`; bean spots: `DiveInsectGameData`; Fairy Thoughts: `HrlField_Note_NN` gives `HaveReadHrlField_NoteNN`. Every flag must be a Bool of GameDataList.
- A placement found in several scenes (Adult / Child twins) must give the same rule in all of them, or the build fails (they all agree). A link may point into another scene (Hidden Chest's chest is in `HyruleField_Adult_Dynamic`).
- Report: `rule sources: chest struct 176, anchor flag 16, anchor link 20, actor parameter 20, actor name 23, collected table 235, named flag 29`, and a line per category (`rule sources Heart Pieces: anchor flag 16, anchor link 20`, ...). Total still 519.

Tests: `test_oot_checklist.py` (65 tests; the fixture gains map scenes `Field_Adult` / `Field_Child` with a flag-path anchor, a placement-link anchor, a chest-link anchor, a Poe, a bean spot and a Fairy Thought, and categories for them) covers each path, the failures (no path or link, link to a non-heart-piece non-chest, chest missing from the struct, path or flag not a Bool, missing Poe or bean parameter, wrong actor kind, actor in no map file, scenes that disagree, changed or missing map file), cross-scene link, report and header. The table is regenerated: only the 36 + 10 + 10 + 23 rows of these categories changed.

Offline check (`0400486024DEC000-work/checklist/notes/ticks/offline03.py <worktree>`): none of the four categories' rows tick on slots 00-05 (the saves have no heart piece, Poe, bean or Fairy Thought collected; the chest check of ticket 01 still holds). All 65 flag rules name a flag that is present in `slot_04`'s save (as 0 or 1), so the hashes are real saved flags. Hero's Chronicle `stable`: its 36 `heart` records (16 `flag`, 14 `placement`, 6 `placement` + `opened`) give 36 distinct rules (16 `flag <name>`, 14 `collected <id>`, 6 `flag 0x<mm3(opened)>`) and the table's 36 Heart Pieces rows have exactly the same 36 rules: AGREE.

`C141`, `C142` (found by ticket 01 without a table row): the two goal chests of Dampe's Race in `Graveyard_Adult_Static` (placements `033f5b9324bf56aa` and `3bfd359c80644eeb`, both `Obj_TBox_A_01_NoBake`, `GetEventName` `MiniGame_DampeRace_OpenGoalTBox`, dropping a red and a blue rupee, both with a link to one placement). Each has its member in the treasure-box struct and its flag (`ZmTVeSkypPiGI_94`, `ZmTyB9fn848B0FTN`) is a Bool, so the struct rule holds, but Zelda Notes has no marker for them (they are minigame prize chests), so they are not list entries. Not added: the spec leaves minigame prizes untracked.

Work-folder note: `flag_rules.tsv` in the shared notes folder was already changed by ticket 04 (rules for unique-id markers, which this branch's builder refuses), so the table was regenerated through a throwaway test that built from a copy with those rows left out (`oot-checklist-table` fails on them until 04 is merged).
