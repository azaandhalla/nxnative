# 01 — Research: runtime anchors in 1.1.1 (GameDataMgr, collected table, scene, pause menu and tab)

Status: resolved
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

## Answer

Notes: `<OoT NSP folder>/0400486024DEC000-work/checklist/notes/01-runtime-anchors.md`. Resolved in part: items 1 and 2 are confirmed live; item 3 (pause-menu signal) found no memory field, so the ZR fallback (or a later observation gate) applies.

1. **GameDataMgr**: the global slot is `main+0x4e842a8` (build `e0f3ccfa...`), confirmed live. Structural locator: scan `.text` for `ldr w,[xN,#0xc58]` followed within 3 instructions by `ldr x,[xN,#0xc60]` (38 sites), walk back to the `adrp/add` (or the GOT-like slot `main+0x4c7e180`) that makes the base register and vote; the direct ones all give `0x4e842a8`. A build-gated fixed offset is fine too. The manager sits at a fixed offset inside the guest heap, but `main`'s base and the heap base are random per run.
2. **Layout** (live): count `+0xc58` = 11,657 and table pointer `+0xc60` with 16-byte entries sorted by u64 id (byte at +12 is `collected`, byte at +15 a kind enum) are confirmed structurally, but no entry had `collected == 1` in the test save (the green rupee is not a table entry), so the `== 1` value still needs one live check. Bool group `+0x10` (rows 0x18, value byte +0x16, hash index with linear probing, buckets at +0x1c) confirmed with the child flag `0xcea220d3` = 1 and `IsGet.*` names in the same group. Scene row at `+0x670`, hash `0xc458f1eb` (row stride 0x90, strings at row+0x78, 0x50 apart) read back "KokiriForest". Integer group is at `+0xd0` (1,259 rows, 0x28 bytes each, current value `s32` at row+0x1c; found with `PouchData.Bottle*.StockNum` and `PlayerStatus.Life/MaxLife` = 12).
3. **Pause menu/tab**: not found. Data/bss, the manager and its 3 MB heap neighbourhood were dumped in gameplay, Items, Equipment, Collection, System and closed: no tab- or menu-correlated word; a 2.3 GB heap scan found no instances of the `UIPlusMenuScreen` / `UIMenuOverlayScreen` vtables (`main+0x4bebe10`, `+0x4be8e10`). Use the spec's ZR fallback; gate candidates (layout creators referencing `LayoutMsg/PlusMenu_00`, the `PlusMenu` user at `main+0xd59f4c`) are listed in the notes, unverified.
4. Runner findings: the host log is block-buffered until exit, bases are random per run (find `main` by scanning for a code pattern), and a cold run spends ~700 s on pipelines unless `DM_PSO_ARCHIVE`/`DM_PSO_USER` persist (I added that to the work folder's `checklist/run.py`; `driver.py`, `snap.sh`, `ctl.sh` there too).
