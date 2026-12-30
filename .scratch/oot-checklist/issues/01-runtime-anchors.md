# 01 — Research: runtime anchors in 1.1.1 (GameDataMgr, collected table, scene, pause menu and tab)

Status: ready-for-agent
Type: research
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md` (Further Notes → open research; "OoT game reader").

## Question

For `main` build `e0f3ccfaf50065ae4ea01eb5aeb13b1a` (1.1.1), find and confirm on a live run:

1. Where `GameDataMgr` lives: the `main` offset of the global that points to it (Zelda Notes' Fritchii mod resolves it as the symbol `GameDataMgrPtr` through its loader; find it in `main` by disassembly: callers of the game-data getters, `GameDataMgr` strings). Prefer a structural locator (a code pattern that finds the global) over a bare offset; a build-gated offset is acceptable.
2. Confirm Zelda Notes' layout on the live game: collected count at `+0xc58`, table pointer at `+0xc60`, 16-byte sorted entries (u64 id, u32 collected at +12); bool group at `+0x10` (rows 0x18, value byte +0x16, hash index of (hash,row) pairs with linear probing: count at +0, values +8, index +0x10, buckets +0x1c); scene-name row in the group at `+0x670`, hash `0xc458f1eb`. Find the integer group the same way (for `PouchData.*` / count fields) and its row value offset.
3. Pause menu: a readable signal for "Plus menu open" and "current Plus tab" (Collection / Equipment / Items / System). Anchors from the static survey: `UIPlusMenuScreen` class stub `main+0x33f7d20`, `UIMenuOverlayScreen` `main+0x33e68a0`, AI-graph nodes `SeqExecuteTransitionPlusMenu`, `SeqOneShotSetCurrentFullScreenUIType` (stub `main+0x32e0a50`); Longshot's `f_<addr>` = `main` offset + `0x80020000`. A memory field reachable from a global is preferred (the host polls it); an observation gate (`patches.py` `OBS`, `gate_obs_set`) is the fallback. If no reliable tab signal is found, record that so the ZR fallback is used.

## How

- Static: the work folder's `checklist_survey/` (RomFS reader `rz.py`, patched `main` text `text.bin`, `xref.py`), `aarch64-linux-gnu-objdump`, or the REA MCP tools.
- Live: host-run `oot-mac-build` (only when the code changed) and `oot-mac-run` with worktree `/Users/azaandhalla/Developer/workspace/nxnative`; drive it by appending lines to `<OoT NSP folder>/0400486024DEC000-work/checklist/ctl.txt` (`docs/agents/05-debugging.md` → DM_CTL: presses, `shot <path>`, `peek <addr> <n>`, `memdump <addr> <bytes> <path>`, `#stop` ends the run). Save: `slot_04` (most recent), Link in Kokiri Forest next to a green rupee, a blue rupee nearby. Load route in the game note (`dm/games/0400486024DEC000/README.md` → Driving it on the Mac). `Plus~0.15` opens the Items page; R/L switch tabs. Only one game run at a time.
- Guest addresses: the run log prints module bases; `DM_PROBE` is Mac-only diagnostics if needed.

## Answer

Write notes to `<OoT NSP folder>/0400486024DEC000-work/checklist/notes/01-runtime-anchors.md` (offsets, how found, the live evidence: values before/after picking up the green rupee, tab values per page) and summarise here under `## Answer`. Never print key values.
