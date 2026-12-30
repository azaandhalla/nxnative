# 06 — OoT 1.1.1 game reader

Status: ready-for-agent
Type: task
Blocked by: 01, 03

Spec: `.scratch/oot-checklist/spec.md` (OoT game reader). Addresses and layouts: ticket 01's answer and notes.

C module implementing ticket 03's reader interface plus pause-menu open / current tab, over a memory-read callback (on the host: checked reads like `rd()` in `dm/host/hle_fpslock.c`). Active only when `main`'s build id is 1.1.1's (`g_mod`, AGENTS.md rule on fixed addresses), else off with one log line. Double read and compare per spec story 57; unreadable → UNKNOWN. If ticket 01 chose an observation gate, add it to the profile's `patches.py` (`OBS`) and the gate enum. Tests over a synthetic memory image with a fake read function (collected search, hash probing, torn read, unreadable memory, wrong build).
