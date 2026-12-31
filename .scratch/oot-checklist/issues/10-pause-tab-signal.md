# 10 — Pause-menu open and current tab: find hook sites and implement

Status: ready-for-agent
Type: research + task
Blocked by: 03

Spec: `.scratch/oot-checklist/spec.md` (Checklist core → tab decisions; OoT game reader). Ticket 01's `## Answer` and notes (`<OoT NSP folder>/0400486024DEC000-work/checklist/notes/01-runtime-anchors.md`): no memory field tracks the Plus menu or its tab, and no `UIPlusMenuScreen` / `UIMenuOverlayScreen` instance was found by vtable on the heap.

Find code sites in 1.1.1 `main` that run when the Plus menu opens and closes and when its tab changes (candidates: the AI-graph node execute functions behind `SeqExecuteTransitionPlusMenu`, `SeqOneShotSetCurrentFullScreenUIType`, `SeqMenuTabChangeDirectionSelector`; the `UIPlusMenuScreen` methods; ticket 01's unverified leads), verify each on a live run with `DM_PROBE` (Mac diagnostics) through the runner, then implement them as observation gates (profile `patches.py` `OBS`, new gate ids in the `dm.h` enum, `gate_obs_set` handlers) that keep a host-side `menu open` + `current tab` state the front end reads, build-gated to 1.1.1. Tests where the gate plumbing has prior art (`dm/tools/tests` for `patches.py` rows). If no reliable tab signal exists, implement at least `menu open` so the core's ZR fallback works only in the pause menu, and record why.
