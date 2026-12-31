# 08 — Front-end integration, input, switch and window screenshot

Status: ready-for-agent
Type: task
Blocked by: 05, 06, 07 (10 for the tab signal; integrate it when it lands, ZR fallback until then)

Spec: `.scratch/oot-checklist/spec.md` (Mac front end, DM_CTL, Switches; user stories 1–6, 13–14, 26–30, 43–47, 60–61).

Wire it together in the Mac front end (`dm/host/front_mac.m`): load the table/icons/font, poll the reader only while the pause menu is open (on open, then ~4/s while Checklist shows), feed controller edges to the core's tab decisions before the game sees them (Mac input path near the Home-button handling), show/hide the tab bar and page over the game view, persist Hide collected in the host's per-game settings, `DM_CHECKLIST=0` (row in `docs/env_switches.tsv`, `diagnostic`), and a new `DM_CTL` command that saves the game window with its overlays as PNG (`dm/host/hle_hid.c` ctl_main; document it beside `shot`). Build with host-run `oot-mac-build` (it builds the main checkout: merge to the integration branch first, or ask the orchestrator).
