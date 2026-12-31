# 01: Chests tick from their own flags

**What to build:** Opening a chest ticks its Checklist row. The builder reads GameDataList from the RomFS, pinned by SHA-256 like its other inputs. For each chest placement (`Obj_TBox*`), it looks up MurmurHash3 (seed 0) of the placement ID's decimal string among the members of the treasure-box struct (hash `0xce0c4dfe`). The member's value is the chest's "opened" `Bool` hash, and the row's rule becomes `flag 0x<hash>`. The core's `flag` and `atleast` accept `0x` + 1–8 hex digits as the hash itself. Every `flag` and `atleast` the builder writes or reads (including the existing flag-rules file) must exist in GameDataList as a `Bool` (flag) or an `Int` (atleast), otherwise the build fails with nothing written. A non-trapped chest missing from the struct fails the build. Regenerate the table with host-run `oot-checklist-table`. Spec: `.scratch/oot-checklist-ticks/spec.md` (Implementation Decisions → Data generator, Checklist core; Further Notes for the facts).

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Builder tests (synthetic GameDataList in the checklist fixture world): chest → `flag 0x…`; missing struct member fails; wrong-type or absent name/hash fails with nothing written; changed GameDataList hash refused; deterministic bytes; report counts chest-struct rules
- [ ] Core test: `flag 0x…` / `atleast 0x… n` parse to the same atom as the named form; malformed hex rejected with a line number
- [ ] Table regenerated and committed; 176 chest rows now use the chest flags
- [ ] Offline check (work-folder script, not a repo test): the table evaluated against `games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000_build/checklist/save/0400486024DEC000/save/slot_04/progress.sav` (bools are (hash u32, value u32) pairs) ticks Mido's four chests and the Kokiri Sword chest; result in `## Answer`
- [ ] Cross-check: Hero's Chronicle `stable` (`games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000_build/mods/heros-chronicle`, `data/icons.json`, records with `placement` + `opened`) agrees on all 175 pairs
