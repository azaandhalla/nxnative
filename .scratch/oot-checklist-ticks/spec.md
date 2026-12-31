# Spec: Checklist ticks from the game's own records (Ocarina of Time 1.1.1)

Status: ready-for-agent

Follows `.scratch/oot-checklist/spec.md` (the Checklist tab). Replaces that feature's tickets 11, 12 and 13; its ticket 14 (live confirmation) and the open part of ticket 09 are finished here.

## Problem Statement

The Checklist tab in Ocarina of Time's pause menu lists 561 collectibles, but almost nothing ever ticks. I opened the chests in Mido's house and the Kokiri Sword chest, and the page still showed them as not collected. 317 of the 561 rows can never tick:

- Their rules ask the game for something it never writes.
- 176 chest rows look for the chest's placement in the game's table of collected placements, but opening a chest sets a separate per-chest flag instead.
- 137 rows (heart pieces, Fairy Thoughts, Big Poes, Magic Bean Spots, songs, NPC gifts and others) use an ID that is only a map placement of an NPC, an anchor or a sign. The game never records it as a flag.

The list also has entries that can never be collected or recorded: cows (a cow gives milk again on every visit) and trapped chests (they hold nothing). Some kinds the game records in a way we don't know yet (Business Scrubs) or only as "facility opened" (Minigames).

## Solution

Every listed entry that can tick reads the record the game itself writes when that thing is collected. The checklist data generator finds those records in the game's own files and writes them into the table. The host only reads flags it already knows how to read.

- **Chests:** each placement is mapped to its "opened" flag through the game-data struct the game keeps for treasure boxes.
- **Heart pieces:** followed from their map anchor to the flag, placement or chest that records them.
- **Big Poes and Magic Bean Spots:** the flag named in the actor's own parameters.
- **Fairy Thoughts:** the matching "have read" flag.
- **Gold Skulltulas, heart containers and silver rupees:** keep reading the collected-placement table, which the game itself uses for them.
- **Songs, tools, bottles, masks, armour and weapons given by NPCs:** a named game flag.

Cows and trapped chests leave the list. Business Scrubs and Minigames stay as untracked entries: listed, never ticked, not counted. The page lists 547 entries, of which 519 are counted and tick from the game.

Found while analysing the gap (2026-12-31). Facts that back this spec:

- **Hero's Chronicle branches.** Its `stable` branch (v1.0.0, `5437855`, the checkout in the NSP folder's `mods/`) stores a `placement`, an `opened` flag or a `flag` per record. The earlier research read `origin/nightly`, which dropped them.
- **Chest flags.** GameDataList's struct with hash `0xce0c4dfe` (206 members) maps MurmurHash3(seed 0) of a placement's decimal ID string to a `Bool` flag hash.
  - All 175 of Hero's Chronicle `stable`'s placement/`opened` pairs follow this rule.
  - It covers every non-Master-Quest chest, including Gerudo Training Ground and Inside Ganon's Castle.
  - The player's save (`slot_04`, Deku Tree) has the flags of Mido's four chests and the Kokiri Sword chest set to 1, while their entries in the collected-placement table are unchanged.
- **Collected-placement table.** `main+0xc7fbf0` looks heart-piece placements up in the table at GameDataMgr `+0xc60` and tests byte `+12 == 1`; this is the live store for Skulltulas, heart containers, silver rupees and loose heart pieces. The save lists such placements as 64-bit IDs (in `slot_04`: loose rupees, hearts, grass, Deku Babas).
- **Other per-placement structs.**
  - Business Scrubs: `0x22cd1003`, `0x67003a3a`, `0x169a147c`; which one means "bought" is unknown.
  - Bean plots: `0x820c6b5e`.
  - Silver-rupee counters: `0x1471894a`.
  - Doors and shutters, and others.
- **Heart pieces.** All 36 `HeartPieceAnchor` placements resolve from the map files: 16 through `HeartPieceAnchor_GameDataPath`, 14 through a link to an `Obj_Heart_Piece` placement and 6 through a link to a chest.
- **Parameter flags.**
  - Big Poes: `PoeBig_IsCleared`.
  - Bean plots: `DiveInsectGameData`.
  - Minigame facilities: `MapIconFacilityIsOpen` ("opened", not "prize won").
  - Fairy Thought actors `HrlField_Note_NN` correspond to `HaveReadHrlField_NoteNN` flags. All 23 listed ones exist.
- **Cows:** no flag, struct or placement record exists for any `Animal_Cow*` placement.
- **The u64 array in `progress.sav` from ticket 11** records destroyed and picked-up actors; the checklist doesn't need it.

## User Stories

1. As a player, I want a chest to show as collected the next time I open the Checklist tab after opening it, so that the list matches what I've done.
2. As a player, I want the chests I opened before the checklist existed to show as collected when I load my save, so that I don't have to redo anything.
3. As a player, I want Mido's four chests and the Kokiri Sword chest ticked on my current save, since I opened them.
4. As a player, I want dungeon chests (small keys, boss keys, maps, compasses, equipment, other treasure) ticked from the chest itself, so that each chest is tracked on its own.
5. As a player, I want the chests of Gerudo Training Ground and Inside Ganon's Castle ticked the same way.
6. As a player, I want a Gold Skulltula ticked once I've collected its token.
7. As a player, I want a heart container ticked once I've picked it up after the boss.
8. As a player, I want a silver rupee ticked once I've collected it.
9. As a player, I want a loose heart piece ticked once I've picked it up.
10. As a player, I want a heart piece won from a minigame, a scrub or an NPC ticked once the game records that I've won it.
11. As a player, I want a heart piece that sits in a chest ticked once that chest is opened.
12. As a player, I want a Big Poe ticked once I've defeated it.
13. As a player, I want a Magic Bean Spot ticked once the game records it as planted.
14. As a player, I want a Fairy Thought ticked once I've read it.
15. As a player, I want each ocarina song ticked once I've learnt it.
16. As a player, I want tools and quest items given by NPCs ticked once I have them.
17. As a player, I want each bottle ticked once I've got that bottle from its source.
18. As a player, I want each mask ticked once I've got it.
19. As a player, I want armour, shields and weapons ticked from their own source where the game records the source, so that buying a Deku Shield doesn't tick the Deku Shield chest.
20. As a player, I want an entry with no source record of its own ticked by the game's "have the item" flag, so that it can still tick.
21. As a player, I want capacity upgrades and spells to keep ticking as they do now.
22. As a player, I want Business Scrubs and Minigames listed but never ticked, so that I can still see where they are.
23. As a player, I want untracked entries shown without a tick box and dimmed, with "Not tracked" in the top panel, so that I don't wait for a tick that won't come.
24. As a player, I want untracked categories to show how many entries they hold ("Business Scrubs 15") instead of "0 / 0".
25. As a player, I want untracked entries left out of the overall count, the "All" count and the per-area counts, so that 100% is reachable.
26. As a player, I want cows left out of the list, since the game doesn't record them.
27. As a player, I want trapped chests left out of the list, since there's nothing in them.
28. As a player, I want the overall count to read out of 519, the entries that can tick.
29. As a player, I want ticks only from the game's state, never from my input.
30. As a player, I want switching save slots to show that slot's chests and flags.
31. As a player, I want frame rate unaffected: no new reads during play, the same reads as before while the pause menu is open.
32. As a player, I want the game to run as before when the checklist can't read the game's state.
33. As a maintainer, I want every rule worked out by the generator from the game's own files where the game ties the record to a placement, so that the table doesn't depend on a community data set's guesses.
34. As a maintainer, I want the generator to check the SHA-256 of GameDataList and of every map file it reads, and to refuse other files with nothing written.
35. As a maintainer, I want the generator to fail if a rule names a flag or a hash that GameDataList doesn't have, or that has the wrong type (a `Bool` for a flag rule, an `Int` for an "at least" rule).
36. As a maintainer, I want the generator to fail when a chest placement has no entry in the treasure-box struct, unless the chest is trapped (dropped) or on the exception list with its reason.
37. As a maintainer, I want the generator to fail when a heart-piece anchor has neither a flag path nor a link it can resolve.
38. As a maintainer, I want rules to take a hash where no name is known, and a name where one is, so that the table stays readable.
39. As a maintainer, I want the hand-picked named flags for NPC gifts, songs, tools, bottles, masks, armour and weapons kept where the generator reads them today, each checked against GameDataList.
40. As a maintainer, I want the report to list the rule source per category (chest struct, anchor flag, anchor link, actor parameter, collected table, named flag), the rows that fall back to a "have the item" flag, and the dropped and untracked rows.
41. As a maintainer, I want the generator's output deterministic.
42. As a maintainer, I want the generated table offline-checked against a real save before the live run, so that a wrong mapping shows up early.
43. As a maintainer, I want the result cross-checked once against Hero's Chronicle `stable`'s 175 chest pairs and 36 heart pieces.
44. As a maintainer, I want the core's rule parser to accept `flag 0x…` and `atleast 0x… n` with the same meaning as the named forms.
45. As a maintainer, I want the game note's open items about pickups rewritten with what was found, and the general mechanism (per-placement save flags through GameDataList structs) recorded in the reference docs and the symptom index.
46. As a maintainer, I want the earlier tickets that chased the save's u64 array closed with a pointer to this spec.
47. As an agent, I want to confirm a chest tick live through the runner from the player's Deku Tree save.

## Implementation Decisions

**Data generator (the existing checklist builder tool)**
- New RomFS inputs, pinned by SHA-256 like the existing ones:
  - GameDataList (`GameData/GameDataList.Product.110.byml.zs`);
  - the Static and Dynamic map files of every scene that holds an included entry.
- Its BYML reader may need to handle any node types GameDataList uses that it doesn't yet support.
- Rule sources, per entry, in this order:
  - **Chest** (an `Obj_TBox*` placement): look up MurmurHash3 of the placement ID's decimal string in the treasure-box struct (`0xce0c4dfe`). The member's value is the flag's hash, and the rule is `flag 0x<hash>`. Chests of kind `Obj_TBox_A_04` (trapped) are dropped.
  - **Heart piece** (a `HeartPieceAnchor` placement), first match wins:
    - its `HeartPieceAnchor_GameDataPath` gives a flag name (last path component), so the rule is `flag <name>`;
    - else it links to an `Obj_Heart_Piece` (or other non-chest) placement, so the rule is `collected <id>`;
    - else it links to a chest, which resolves as a chest.
  - **Big Poe:** `flag <PoeBig_IsCleared>`. **Magic Bean Spot:** `flag <DiveInsectGameData>`.
  - **Fairy Thought:** `flag HaveReadHrlField_Note<NN>`, from the actor name `HrlField_Note_NN`.
  - **Gold Skulltula, heart container, silver rupee:** `collected <id>`, unchanged.
  - **NPC gifts, songs, tools, bottles, masks, armour, weapons:** the hand-picked rule from the work folder's flag-rules file.
    - Per source where the game records the source, else the "have the item" flag.
    - Every fallback row is reported.
    - The Achievements mod's bottle checks (flag hashes and the Poe Collector's count of 500) are facts that may be used as hashes; none of its GPL code is used.
  - **Business Scrubs, Minigames:** `none <reason>`.
  - **Cows:** dropped. **Trapped chests:** dropped.
- Every `flag` name or hash must be a `Bool` in GameDataList, and every `atleast` an `Int`. Otherwise the build fails with nothing written.
- The table format is unchanged except for the hash forms. Header lines record the GameDataList hash alongside the other sources.
- The report adds, per category, the count of each rule source, the fallback rows, the dropped rows and the untracked rows.
- Hero's Chronicle `stable` is not an input. Its pinned `origin/nightly` input stays as it is (silver-rupee rows).

**Checklist core (the existing pure C header)**
- In `flag` and `atleast`, a `0x` followed by 1–8 hex digits is taken as the 32-bit hash itself. Any other word is a name and is hashed as today.
- No new rule kind, and no change to the reader interface or to evaluation.
- Category counts:
  - A category whose entries are all untracked reports its entry count and no done count.
  - Untracked entries stay out of the overall, "All" and per-area counts, as today.
  - The page model exposes whether a category is untracked, so the views can label it.

**Mac views**
- The sidebar shows an untracked category as "<name> <entries>" with no "done / total".
- Untracked rows are already drawn without a box, dimmed, with "Not tracked" in the detail panel.

**OoT game reader:** unchanged. Chest and other flags are `Bool` rows in the group it already reads; its live count (11,292) equals GameDataList's `Bool` count.

**Tickets** (in this spec's `issues/`)
- **01:** the generator (rule sources, checks, report), the core's hash forms and untracked-category counts, the views' label, and the regenerated table and notices.
- **02:** offline check against the player's saves, plus the Hero's Chronicle `stable` cross-check.
- **03:** live check through the runner from `slot_04`; game note, reference and symptom-index updates; the regression note; the code review.

The old `oot-checklist` tickets 11 and 13 are closed as replaced, 12 is folded into 01, and 14 and the rest of 09 point to 03. One commit per ticket on `oot-checklist`, with the repo's commit identity and message format, never pushed.

## Testing Decisions

- Tests check behaviour at a module's surface (given files, a table, a fake reader: what's written, what's ticked, what's shown), not internal structure.
- **Generator:** extend its existing test suite and synthetic world. The world gains a synthetic GameDataList (a treasure-box struct, `Bool` and `Int` entries, placement records) and map files whose actors carry `Dynamic` parameters and `Links`. Cases:
  - a chest maps to `flag 0x<hash>` through the struct;
  - a chest missing from the struct fails the build, unless the chest is trapped (then it's dropped);
  - a heart piece resolves through a path flag, a placement link and a chest link, and one with none of these fails;
  - Big Poe and bean parameter flags; the Fairy Thought name rule;
  - Skulltulas, containers and silver rupees keep `collected`;
  - scrubs and minigames become `none`; cows are dropped;
  - a flag-rules name absent from GameDataList, or of the wrong type, fails with nothing written;
  - a changed GameDataList or map-file hash is refused;
  - deterministic bytes; the report's new lines.
- **Core:**
  - Parse and evaluate `flag 0x…` and `atleast 0x… n`.
  - A hash form and its named form give the same atom.
  - Malformed hex is rejected with a line number.
  - Counts for a category that is wholly untracked; untracked rows are left out of the totals.
  - Prior art: the existing core test with its inline table and fake reader.
- **Mac views:** the existing offscreen view test checks an untracked category's sidebar label at both window sizes.
- **Outside the suite** (evidence in the tickets, not repository tests):
  - a work-folder script evaluates the generated table against `slot_04`'s `progress.sav` (bools as hash/value pairs, placements as listed 64-bit IDs), and Mido's four chests and the Kokiri Sword chest must come out done;
  - a one-off comparison with Hero's Chronicle `stable` (175 chest pairs, 36 heart pieces);
  - the live runner check: the Kokiri chests ticked on load, then the Deku Tree chest opened and ticked on reopening the tab.
- `scripts/regress.py check --games` as AGENTS.md asks. Only this game's NSP folder is local and the change is inert without its table, so the report says so.

## Out of Scope

- Tracking Business Scrubs (which per-scrub struct means "bought" is unknown) and minigame prizes as their own entries.
- Cows and trapped chests.
- Master Quest chests (not in the list).
- Resolving placements at runtime from game memory (the `flags.placement` approach); the generator resolves them at build time.
- The save's u64 array of destroyed and picked-up actors.
- Any change to the OoT game reader, the pause-tab code, input handling or the tab bar.
- Other builds, iOS and other languages, as in the parent spec.

## Further Notes

- **Licences:** the Achievements mod is GPL-3.0; only facts (flag hashes, the parameter name `HeartPieceAnchor_GameDataPath`) are used. Hero's Chronicle `stable` (MIT) is used only to cross-check.
- **The general mechanism** (per-placement save flags in GameDataList structs keyed by MurmurHash3 of the decimal placement ID) is a candidate reference entry, as it likely holds for other games on this engine.
- **Saves for checking:** the NSP folder's `0400486024DEC000_build/checklist/save/0400486024DEC000/save/`. Slots 04 and 05 are inside the Deku Tree; slots 00–03 are in Kokiri Forest.
