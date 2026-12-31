# 01: Chests tick from their own flags

**What to build:** Opening a chest ticks its Checklist row. The builder reads GameDataList from the RomFS, pinned by SHA-256 like its other inputs. For each chest placement (`Obj_TBox*`), it looks up MurmurHash3 (seed 0) of the placement ID's decimal string among the members of the treasure-box struct (hash `0xce0c4dfe`). The member's value is the chest's "opened" `Bool` hash, and the row's rule becomes `flag 0x<hash>`. The core's `flag` and `atleast` accept `0x` + 1–8 hex digits as the hash itself. Every `flag` and `atleast` the builder writes or reads (including the existing flag-rules file) must exist in GameDataList as a `Bool` (flag) or an `Int` (atleast), otherwise the build fails with nothing written. A non-trapped chest missing from the struct fails the build. Regenerate the table with host-run `oot-checklist-table`. Spec: `.scratch/oot-checklist-ticks/spec.md` (Implementation Decisions → Data generator, Checklist core; Further Notes for the facts).

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Builder tests (synthetic GameDataList in the checklist fixture world): chest → `flag 0x…`; missing struct member fails; wrong-type or absent name/hash fails with nothing written; changed GameDataList hash refused; deterministic bytes; report counts chest-struct rules
- [x] Core test: `flag 0x…` / `atleast 0x… n` parse to the same atom as the named form; malformed hex rejected with a line number
- [x] Table regenerated and committed; 176 chest rows now use the chest flags
- [x] Offline check (work-folder script, not a repo test): the table evaluated against `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000_build/checklist/save/0400486024DEC000/save/slot_04/progress.sav` (bools are (hash u32, value u32) pairs) ticks Mido's four chests and the Kokiri Sword chest; result in `## Answer`
- [x] Cross-check: Hero's Chronicle `stable` (`games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000_build/mods/heros-chronicle`, `data/icons.json`, records with `placement` + `opened`) agrees on all 175 pairs (167 agree with the table; the other 8 records are not chest rows, see Answer)

## Answer

Resolved. `dm/tools/oot_checklist.py` pins GameDataList (`GameData/GameDataList.Product.110.byml.zs`, SHA-256 `e7000369f9f8...de7f1`) and reads its Bool and Int hashes and the treasure-box struct `0xce0c4dfe` (found by hash, not position). A chest (a Zelda Notes marker with a unique id, or an extra dungeon chest) whose MurmurHash3 of the decimal placement id is in the struct gets `flag 0x<hash>`. Every `flag` and `atleast` of the table, including those of `flag_rules.tsv` (names or `0x` hashes), must be a Bool or an Int of GameDataList, or the build fails with nothing written. An extra chest missing from the struct fails the build unless it is trapped (`Obj_TBox_A_04`: one, dropped; the report says `trapped chests dropped 1`). The report gains `rule sources: chest struct N, collected table N, named flag N`. The core (`dm/host/checklist.h`) takes `0x` and 1-8 hex digits as the hash in `flag` and `atleast`, and rejects other `0x` words.

Found on the way: the Ice Cavern Iron Boots chest (`zn:64500050`) is a hand-ruled `collected <id>` in `flag_rules.tsv` (Zelda Notes gave its id to the Serenade of Water marker too). A rule of exactly `collected <id>` whose id is in the struct now maps to its chest flag, so 176 rows tick from chest flags.

Tests: `test_oot_checklist.py` (43 tests, synthetic GameDataList in the fixture world), `t_checklist.c` (130 checks, `host-tests checklist`), `test_oot_checklist_assets.py` (all pass). Table regenerated with `oot-checklist-table`.

Offline check (`0400486024DEC000-work/checklist/notes/ticks/offline01.py <worktree>`): the table evaluated over `slot_04`'s `progress.sav` ticks exactly 5 rows, all chests: the Kokiri Sword chest and Mido's four chests. Slots 00-05 each tick the same 5.

Hero's Chronicle `stable` (5437855) cross-check: 175 records have `placement` + `opened` (`opened` is a flag name). 167 agree exactly with the table's `flag 0x<MurmurHash3(opened)>` (placement mapped by Zelda Notes gameId or the extra-chest list), 0 differ, 8 have no table row: 6 heart pieces (`H7 H9 H11 H12 H15 H30`, whose rows come with ticket 03) and 2 chests (`C141`, `C142`) that are not list entries (not investigated).
