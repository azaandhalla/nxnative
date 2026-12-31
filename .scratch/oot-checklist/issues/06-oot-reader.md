# 06 — OoT 1.1.1 game reader

Status: ready-for-agent
Type: task
Blocked by: 01, 03

Spec: `.scratch/oot-checklist/spec.md` (OoT game reader). Addresses and layouts: ticket 01's answer and notes.

C module implementing ticket 03's reader interface (pause-menu open / current tab moved to ticket 10), over a memory-read callback (on the host: checked reads like `rd()` in `dm/host/hle_fpslock.c`). Active only when `main`'s build id is 1.1.1's (`g_mod`, AGENTS.md rule on fixed addresses), else off with one log line. Double read and compare per spec story 57; unreadable → UNKNOWN. Locate GameDataMgr with ticket 01's structural locator (ldr #0xc58 / ldr #0xc60 sites → adrp/add vote) or the build-gated `main+0x4e842a8`; integer group at `+0xd0` (row 0x28, value s32 at +0x1c, inferred: verify against the save's known values, e.g. `PlayerStatus.Life`, through the runner). Tests over a synthetic memory image with a fake read function (collected search, hash probing, torn read, unreadable memory, wrong build).
