# 04: Named flags per source for NPC gifts, songs, tools, bottles, masks, armour, weapons

**What to build:** Every remaining row whose ID is only an NPC, anchor or shop placement ticks from a hand-picked game flag:
- songs, Tools & Quest Items, Bottles, Masks, Armor & Shields, Weapons and Capacity & Upgrades not yet covered;
- per source where the game records the source (a shop record, a per-source flag), else the "have the item" flag (`IsGet.*`).

The rules go in the work folder's flag-rules file (`games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/checklist/notes/flag_rules.tsv`), which the builder already reads. Bottles may use the Achievements mod's hashes, as facts only (it is GPL): `atleast 0xe3407cee 500` for the Poe Collector. The report lists every row that falls back to an `IsGet.*` flag. After this, no included row keeps a `collected` ID that isn't in GameDataList; the builder fails on one.

Spec: `.scratch/oot-checklist-ticks/spec.md` (user stories 15–20; decision Q6 "per source").

**Blocked by:** 01

**Status:** resolved

- [x] Builder test: a `collected` ID absent from GameDataList fails; the fallback rows are reported
- [x] flag_rules.tsv updated with each rule's source and reason; table regenerated and committed
- [x] Offline check: every row's rule exists in GameDataList with the right type; list of fallback rows in `## Answer`

## Answer

Done test-first. Builder (`dm/tools/oot_checklist.py`): GameDataList's `Bool64bitKey` (the collected-placement table) is read. A Zelda Notes marker with a unique id that is a chest or is in that table needs no rule; one that is in neither now needs a rule in `flag_rules.tsv` (or an exception), or the build fails naming it ("not in GameDataList's Bool64bitKey"). A `collected <id>` in any rule (the work folder's rules, silver rupees) must be in the table or the chest struct, or the build fails with nothing written. Rules of untracked categories (scrubs, minigames) are ignored and not checked. The report gains `fallback N (have-the-item IsGet flag, no record of the source)` and one `fallback <id> <name> (<area>, <category>): <rule>` line per row whose flags are all `IsGet.*`.

Scoped check: the categories ticket 03 owns (Heart Pieces, Big Poes, Magic Bean Spots, Fairy Thoughts; `UNRESOLVED_CATEGORIES`) still read `collected <id>` unchecked: 79 rows whose ids are absent from GameDataList. Empty that tuple when 03 lands and the build then fails on any left.

`flag_rules.tsv` (work folder) gained 36 rows, each with its source and reason in `basis`/`note`: songs, tools, weapons, armour, shields, two capacity upgrades, five bottles. Per source: Bomb Bag from Goron 006 (`GoronCity_GetBombBag_fromGoron006`), Lost Woods seed bag (`LostWood_HitTargetOfDekuScrub_FirstClear`, medium: not verified that it is set at hand-over), and the bottles from the Achievements mod's facts: Cucco Lady `MiniGame_CatchCucco_IsCompleted`, Talon `IsClear_Minigame_FindOutCucco`, Ruto `Get_StoneOfWater_GetRutoLetter`, Market `Market_Item_Bottle_TutorialEvent_Cleared`, Poe Collector `atleast GhostShop_CouponNum 500`. The rest use the `IsGet.*` flag. Table regenerated through `oot-checklist-table`: 547 rows, 519 counted; 176 chest, 278 collected-table, 65 named-flag rows.

Fallback rows (45, every `IsGet.*`-only rule): Bolero of Fire, Requiem of Spirit, Sun's Song, Zelda's Lullaby, Song of Time, Nocturne of Shadow, Song of Storms, Scarecrow's Song, Epona's Song, Prelude of Light, Minuet of Forest, Saria's Song, Serenade of Water; Gerudo Membership Card, Broken Goron's Sword, Goron's Bracelet, Zelda's Letter, Ocarina of Time, Fairy Ocarina, Odd Potion, Eye Drops, Odd Mushroom, Poacher's Saw, Magic Beans, Light Arrows, Pocket Egg, Cojiro, Prescription, Eyeball Frog, Claim Check; Giant's Knife, Biggoron's Sword, Master Sword; Goron Tunic (gift), Zora Tunic, Hylian Shield (Kakariko and Market, one flag), Deku Shield; Silver Scale, Magic Meter, Double Magic, Double Defense; Din's Fire, Farore's Wind, Nayru's Love. Songs and gifts have one source, so the "have the item" flag is the record; shops keep no purchase record.

Tests: `test_oot_checklist.py` (46 tests; fixture gains a `Bool64bitKey`, the Master Sword now needs a rule), `test_oot_checklist_assets.py`, `test_docs.py` pass.

Offline check (`0400486024DEC000-work/checklist/notes/ticks/` style script, run from /tmp): of 547 rows, every `flag`/`atleast`/`collected` rule exists in `gdl.pkl` with the right type except the 79 rows of ticket 03's categories. Over slots 00-05 the only non-chest tick is the Deku Shield (slots 01-05); slot_04 still ticks the five Kokiri chests.

Note: `oot-checklist-table` reads `<NSP>/zelda-notes` and `<NSP>/mods/heros-chronicle`; I recreated those two symlinks (relative) in the NSP folder.
