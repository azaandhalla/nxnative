# 05: Live check, docs and close-out

**What to build:** Show that the Checklist ticks in the running game, and record what was found.
- **Live check:** with host-run `oot-mac-build` and `oot-mac-run`, driven by `DM_CTL` lines (see the old ticket 09/11 drivers in the work folder's `checklist/`), load `slot_04` (inside the Deku Tree) and open the Checklist tab. The Kokiri Forest chests and the Kokiri Sword are ticked. Then open the Deku Tree chest in front of Link, reopen the tab, and its row is ticked. Window screenshots go in the work folder.
- **Game note:** rewrite the game note's "Collectibles checklist (Mac)" section and its pickup Open items.
- **Reference entry and symptom index:** a reference entry for the general mechanism (per-placement save flags in GameDataList structs keyed by MurmurHash3 of the decimal placement ID; the `+0xc60` table for placement records), then `python3 dm/tools/docs_symptoms.py`, `test_docs` and `test_env_switches`.
- **Regression note:** only OoT's NSP folder is local, and the change is inert without its table.
- **Close-out:** resolve the old `.scratch/oot-checklist/issues/09` and `14`.

Spec: `.scratch/oot-checklist-ticks/spec.md` (Testing Decisions → outside the suite).

**Blocked by:** 01, 02, 03, 04

**Status:** resolved

- [x] Live: Kokiri chests ticked on load; Deku Tree chest ticked after opening; screenshots listed in `## Answer`
- [x] Docs updated; docs tests pass
- [x] Old tickets 09 and 14 resolved with pointers here

## Answer

Resolved. Live check on the Mac (2026-12-31, `oot-mac-build` then `oot-mac-run`, slot 4 of the player's save copied into the work folder's `checklist/save`; screenshots in `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/checklist/shots05/` of the work folder, under the NSP folder):
- Loaded the Great Deku Tree save (`b05_load.png`, `c04_loading.png`), Plus then R from Items: Checklist 6 / 519 (`g00.png`; log `page shown ... 6 / 519 ticked`). Weapons 1 / 9 and Armor & Shields 1 / 7 (the sword chest and Deku Shield), matching the offline expectation of six. Not seen on screen: the Kokiri Forest rows themselves (the page scrolls the cursor's column alone; not reached).
- Opened the Deku Tree chest (dungeon map; `o03.png`), reopened: 7 / 519, Inside the Deku Tree 1 / 11, "Large Chest - Dungeon Map" ticked (`q00_checklist_after_chest.png`; before: `d02_R.png`).
- Seen, not fixed: the tab band is drawn during the item-get presentation with the menu closed (`o03.png`); the Items page's text shows faintly under the Checklist page; the first column scrolls alone.
- Tooling: the NSP folder no longer holds NSPs, so `checklist/build.py` (work folder) now passes the extracted build folder when no package is present; `checklist/save` was replaced by a copy of the player's save (old one kept as `save_old_stale`). `oot-mac-run` blocks until the game ends: a driver must run in parallel (I used a foreground script appending to `ctl.txt` while a sub-agent held the job).
- Docs: game note section and Open item rewritten, reference entry in `docs/reference/game-state.md`, symptom index regenerated; `test_docs.py` and `test_env_switches.py` pass.
- Regress: not run. The host headers `dm/host/checklist.h` and `checklist_mac.h` did change in tickets 01-04, but `scripts/regress.py check --games` could not run here (it needs `--games <ids>` and the games' NSP folders; only OoT's is local, and this agent's Linux sandbox has none), and the change is inert without OoT's table and a build that packs it. The live run above is the OoT check; `host-tests` (`checklist checklistmac ootreader`) pass.
