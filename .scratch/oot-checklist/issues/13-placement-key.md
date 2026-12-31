# 13 — Decode the per-placement key (chests, Gold Skulltulas, heart containers) offline

Status: resolved
Type: research + task
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md`. Ticket 11's `## Answer` and notes. No game run needed until the last step.

Longshot answers "is this placement done" with `flags.placement(id)` (used by the Achievements mod for chests, Gold Skulltulas and heart containers); its source is not available. Ticket 11 found what the game stores: a u64 array in `progress.sav` (length 0x1c310, array 0x1c314 in slot_04/05) gaining one hi32:lo32 key per opened chest (`0x0a99e4f5a8913b39`, `0x0a99e4f5e8504223` for two Mido's-house chests).

1. Statically reverse how `Obj_TBox` (and the Skulltula / heart-container actors) build that key when collected: follow the open path in `main` to the write into the set the save serialises (`<work>/checklist_survey/` text.bin, objdump or REA). Identify the inputs (map/scene name, actor instance id or name, Banc `Hash`, `Gyaml`/`SRTHash`…) and the hash.
2. Check the formula offline against the two recorded keys and the Mido's-house chests' map entries (the four candidates in `checklist.tsv`: `zn:64704031`–`64704034`), and against the other 63 keys already in slot_04 where their objects can be identified.
3. Find the live set in memory (a pointer path from `GameDataMgr` or the save manager; the serialisation buffer is not it) and add a rule kind (e.g. `placement <hi> <lo>` or computed from map + instance) to the table, reader and builder, test-first.
4. Only then confirm live: one chest opened in Kokiri Forest (open and close the pause menu once first so Link moves; steer by a screenshot after each step).

## Comments

Superseded by `.scratch/oot-checklist-ticks/spec.md`: chests record an "opened" Bool through a GameDataList struct keyed by MurmurHash3 of the decimal placement id, not the save's u64 array. Work continues in that folder's tickets.
