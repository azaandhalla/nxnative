# 04: Named flags per source for NPC gifts, songs, tools, bottles, masks, armour, weapons

**What to build:** Every remaining row whose ID is only an NPC, anchor or shop placement ticks from a hand-picked game flag:
- songs, Tools & Quest Items, Bottles, Masks, Armor & Shields, Weapons and Capacity & Upgrades not yet covered;
- per source where the game records the source (a shop record, a per-source flag), else the "have the item" flag (`IsGet.*`).

The rules go in the work folder's flag-rules file (`games/The Legend of Zelda Ocarina of Time [NUP]/0400486024DEC000-work/checklist/notes/flag_rules.tsv`), which the builder already reads. Bottles may use the Achievements mod's hashes, as facts only (it is GPL): `atleast 0xe3407cee 500` for the Poe Collector. The report lists every row that falls back to an `IsGet.*` flag. After this, no included row keeps a `collected` ID that isn't in GameDataList; the builder fails on one.

Spec: `.scratch/oot-checklist-ticks/spec.md` (user stories 15–20; decision Q6 "per source").

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Builder test: a `collected` ID absent from GameDataList fails; the fallback rows are reported
- [ ] flag_rules.tsv updated with each rule's source and reason; table regenerated and committed
- [ ] Offline check: every row's rule exists in GameDataList with the right type; list of fallback rows in `## Answer`
