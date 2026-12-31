# 05: Live check, docs and close-out

**What to build:** Show that the Checklist ticks in the running game, and record what was found.
- **Live check:** with host-run `oot-mac-build` and `oot-mac-run`, driven by `DM_CTL` lines (see the old ticket 09/11 drivers in the work folder's `checklist/`), load `slot_04` (inside the Deku Tree) and open the Checklist tab. The Kokiri Forest chests and the Kokiri Sword are ticked. Then open the Deku Tree chest in front of Link, reopen the tab, and its row is ticked. Window screenshots go in the work folder.
- **Game note:** rewrite the game note's "Collectibles checklist (Mac)" section and its pickup Open items.
- **Reference entry and symptom index:** a reference entry for the general mechanism (per-placement save flags in GameDataList structs keyed by MurmurHash3 of the decimal placement ID; the `+0xc60` table for placement records), then `python3 dm/tools/docs_symptoms.py`, `test_docs` and `test_env_switches`.
- **Regression note:** only OoT's NSP folder is local, and the change is inert without its table.
- **Close-out:** resolve the old `.scratch/oot-checklist/issues/09` and `14`.

Spec: `.scratch/oot-checklist-ticks/spec.md` (Testing Decisions → outside the suite).

**Blocked by:** 01, 02, 03, 04

**Status:** ready-for-agent

- [ ] Live: Kokiri chests ticked on load; Deku Tree chest ticked after opening; screenshots listed in `## Answer`
- [ ] Docs updated; docs tests pass
- [ ] Old tickets 09 and 14 resolved with pointers here
