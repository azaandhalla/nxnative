# 02: Cows and trapped chests dropped; scrubs and minigames untracked

**What to build:** The list holds only things the game can record, plus two categories the player wants to see listed:
- Cows (9 rows) and trapped chests (`Obj_TBox_A_04`, 5 rows) are dropped by the builder.
- Business Scrubs (15) and Minigames (13) become `none <reason>` rows, so they are listed but never ticked or counted.
- In the sidebar, a category whose rows are all untracked reads "<name> <entries>" (e.g. "Business Scrubs 15") instead of "done / total". The page model exposes whether a category is untracked.
- Overall, "All" and per-area counts leave untracked rows out, as today.
- The builder report lists dropped and untracked rows.

Spec: `.scratch/oot-checklist-ticks/spec.md` (user stories 22–28; Implementation Decisions → Checklist core, Mac views).

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Builder tests: cows dropped, trapped chests dropped, scrubs/minigames emitted as `none`, report lines
- [x] Core test: an all-untracked category exposes its entry count and is flagged untracked; totals exclude it
- [x] Mac view offscreen test: the untracked category's sidebar label at both window sizes
- [x] Table regenerated and committed: 547 rows, 519 counted

## Answer

Done test-first. Builder (`dm/tools/oot_checklist.py`): the Cows category is dropped (9 rows); a chest of `Obj_TBox_A_04` in `extra_chests.tsv` is dropped by reading its actor's Gyaml in the RomFS (5 rows, so no new input); Business Scrubs and Minigames rows become `none <reason>` whatever id or flag rule they had (the work folder's `flag_rules.tsv` is untouched, its rules for them are ignored). Report adds `dropped N (c cows, t trapped chests)`, one `dropped <id> ...` line each, `untracked N (k Business Scrubs, m Minigames)` and one line each with the reason; "flag rules" no longer counts untracked rows. The stale Cows community icon is gone from `BUILD` and `checklist_icons/cows.png` is deleted.

Core (`dm/host/checklist.h`): `ck_counts` gains `entries` (all entries) and `untracked` (entries > 0 and none tracked), also for areas; `done`/`total` still leave untracked rows out; `ck_page_cat_untracked(p, cat)` exposes it. Mac view (`checklist_mac.h`): an untracked category (or area heading) shows its entry count ("Business Scrubs 15") instead of "done / total"; the top panel reads "15 entries - Not tracked".

Tests: `make checklist checklistmac` pass (new `untracked_tests`, an "Epsilon" untracked category in the view test at both window sizes); `test_oot_checklist.py` (fixture gains a cow, a scrub, a minigame with a flag rule, a trapped chest; 4 new tests), `test_oot_checklist_assets.py`, `test_docs.py` pass. Table regenerated through `oot-checklist-table`: 547 rows, 28 `none` (15 scrubs, 13 minigames), so 519 count.

Note: the `oot-checklist-table` command pointed at `<NSP>/zelda-notes` and `<NSP>/mods/heros-chronicle`, which did not exist (the clones are under `0400486024DEC000_build/mods/`); I made two symlinks in the NSP folder rather than touch the command.
