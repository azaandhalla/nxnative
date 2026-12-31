# 08 — Front-end integration, input, switch and window screenshot

Status: resolved
Type: task
Blocked by: 05, 06, 07 (10 for the tab signal; integrate it when it lands, ZR fallback until then)

Spec: `.scratch/oot-checklist/spec.md` (Mac front end, DM_CTL, Switches; user stories 1–6, 13–14, 26–30, 43–47, 60–61).

Wire it together in the Mac front end (`dm/host/front_mac.m`): load the table/icons/font, poll the reader only while the pause menu is open (on open, then ~4/s while Checklist shows), feed controller edges to the core's tab decisions before the game sees them (Mac input path near the Home-button handling), show/hide the tab bar and page over the game view, persist Hide collected in the host's per-game settings, `DM_CHECKLIST=0` (row in `docs/env_switches.tsv`, `diagnostic`), and a new `DM_CTL` command that saves the game window with its overlays as PNG (`dm/host/hle_hid.c` ctl_main; document it beside `shot`). Build with host-run `oot-mac-build` (it builds the main checkout: merge to the integration branch first, or ask the orchestrator).

## Answer

Merged (through `559aeb587`): `dm/host/checklist_front.m`, hooks in `front_mac.m`, `hle_hid.c`, `dm_input.h`; input gate with `t_checklist_input.c` (target `checklistinput`); pause/tab from `oot_pause` (unreadable → no press is taken; page only via Window → Show Checklist Page ⌘⇧L or DM_CTL `checklist`); DM_CTL `windowshot <path>`; `DM_CHECKLIST=0` row; Hide collected in user defaults `checklist.hide.<title id>`. Live run: R on Items opens the page (opens on Kokiri Forest), navigation, R to System, L back, B closes; screenshots in the work folder's `checklist/shots08/` and `shots08b/`. Open for 09: counts read 0/561 on the run's save (0 rupees, 3 hearts) — not yet compared with the save or checked with a pickup; tab-bar overlay alignment over the game's labels (first run showed the game's labels through it; `559aeb587` adds an opaque band); Joy-Con input through `dm_joy_set` bypasses the gate; `test_docs.py` (stale build-keyed row at `oot_reader.h:19`) and `test_env_switches.py` (`DM_CHECKLIST_CAPTURE`, `DM_VENV`) fail.
