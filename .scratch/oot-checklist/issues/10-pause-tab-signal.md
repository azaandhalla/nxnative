# 10 — Pause-menu open and current tab: find hook sites and implement

Status: resolved
Type: research + task
Blocked by: 03

Spec: `.scratch/oot-checklist/spec.md` (Checklist core → tab decisions; OoT game reader). Ticket 01's `## Answer` and notes (`<OoT NSP folder>/0400486024DEC000-work/checklist/notes/01-runtime-anchors.md`): no memory field tracks the Plus menu or its tab, and no `UIPlusMenuScreen` / `UIMenuOverlayScreen` instance was found by vtable on the heap.

Find code sites in 1.1.1 `main` that run when the Plus menu opens and closes and when its tab changes (candidates: the AI-graph node execute functions behind `SeqExecuteTransitionPlusMenu`, `SeqOneShotSetCurrentFullScreenUIType`, `SeqMenuTabChangeDirectionSelector`; the `UIPlusMenuScreen` methods; ticket 01's unverified leads), verify each on a live run with `DM_PROBE` (Mac diagnostics) through the runner, then implement them as observation gates (profile `patches.py` `OBS`, new gate ids in the `dm.h` enum, `gate_obs_set` handlers) that keep a host-side `menu open` + `current tab` state the front end reads, build-gated to 1.1.1. Tests where the gate plumbing has prior art (`dm/tools/tests` for `patches.py` rows). If no reliable tab signal exists, implement at least `menu open` so the core's ZR fallback works only in the pause menu, and record why.

## Answer

Merged (`c2c761074`). Plain memory reads, no gates, verified live on slot_04 through every tab: open/close = the `UIPlusMenuScreen` entry (vptr `main+0x4bebea0`) in the UI manager at `main+0x4e84518` (count +8, array +0x10), u32 at +0x1a8 (1 closed, 0 open); tab = s32 at +0x538 of the menu-state object at `main+0x4e7cfa8` (Collection 0, Equipment 3, Items 4, System 5; stale while closed). Interface: `oot_pause(r, &open, &tab)` in `dm/host/oot_reader.h`, 0 when unreadable (ZR fallback). 61 reader checks. Not tested: entering through the map screen. `test_docs.py` has one error to trace (ticket 09 / review).
