# 11 — Research + fix: what the game records when a chest (and other non-Skulltula pickups) is collected

Status: resolved
Type: research + task
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md`. Ticket 09's `## Answer` and the game note's "Collectibles checklist (Mac)" → Open.

Found in ticket 09 (1.1.1, slot_04, Mido's house):
- Opening a chest changed nothing in the `GameDataMgr+0xc60` table (11,657 entries, none with `+12 == 1`), and the page stayed 0/561.
- The save gained one 16-byte record per chest, e.g. `0x0a99e4f5a8913b39` / `0x0a99e4f5e8504223` (u64 LE), matching no id in the table or GameDataList. The chests' Zelda Notes ids (`MapParam.TBox` InstanceID) are e.g. `12786193094758345086`.
- 137 of the 537 `collected` ids have no entry in the live table at all.
- Zelda Notes' desktop reader claims only Gold Skulltulas, Heart Pieces and bosses from `progress.sav`; its Fritchii mod reads the `+0xc60` table ("CollectSign", which is also the `MapParam` record kind of its 99 Gold Skulltula markers). So the `+0xc60` table probably covers Skulltula-style collect signs only, and chests and other pickups are recorded elsewhere.

Find, per pickup kind (chest, Gold Skulltula, heart piece / container, silver rupee, Fairy Thought, song, Big Poe, scrub, cow, bean spot, minigame prize), what the game records and where the host can read it live: the meaning of the new save records (decode `progress.sav`'s layout around them: the game note's Save image section; the hash/u32 pairs; check for a per-map or per-actor flag array keyed by a hash of the map and the instance, MurmurHash3 seed 0 or another hash, CRC32), the code that writes them when a `Obj_TBox` opens (static RE from the TBox actor's open path), and the in-memory copy (the save image at `heap + 0x5A4DA5D8 + <file offset>` per the game note, or the live structure it is serialised from). Then change the rules / reader / builder so each kind ticks, test-first, and confirm live with the runner (another chest in Mido's house or Kokiri Forest; a Gold Skulltula if reachable). Record per kind what is verified live and what is inferred. Tools and approach as in tickets 01 and 09 (their notes and drivers in the work folder's `checklist/`), run lock as before.

## Answer (partial, stopped by the user)

No code changes. Notes: `<work>/checklist/notes/11-pickup-records.md`; drivers `<work>/checklist/d11/`.
- From the save pair slot_04 → slot_05 (the game's save after a Mido's-house chest): a chest adds a dynamic 64-bit key to a u64 array in `progress.sav` (length at 0x1c310, array at 0x1c314; 63 → 65 entries; new `0x0a99e4f5a8913b39`, `0x0a99e4f5e8504223`). Every entry is hi32:lo32 with few distinct hi values; none is a GameDataList id or a Zelda Notes id. The chest also set `KokiriForest_TreasureBox_NaviChatOff` (0x136b46be, the actor's `GetEventName`) and `IsGet.Obj_Rupee_Blue`.
- hi/lo are not murmur3/crc32 of the chest id, its strings or halves, or the scene names tried: the key's construction needs static RE of the `Obj_TBox` open path.
- The save image in memory (`heap + 0x5A4EA5D8`) exists only after a save: a serialisation buffer, not the live store.
- Live: ~8 runs never opened a chest (Link moves only after the pause menu has been opened and closed once; the camera clips on a pillar). Other pickup kinds not examined.
Superseded by tickets 12–14.

## Comments

Superseded by `.scratch/oot-checklist-ticks/spec.md`: chests record an "opened" Bool through a GameDataList struct keyed by MurmurHash3 of the decimal placement id, not the save's u64 array. Work continues in that folder's tickets.
