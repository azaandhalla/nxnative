# Spec: Collectibles checklist tab for The Legend of Zelda: Ocarina of Time (Mac)

Status: ready-for-agent

## Problem Statement

I play The Legend of Zelda: Ocarina of Time (Switch 2, profile `0400486024DEC000`, update 1.1.1, `main` build `e0f3ccfaf50065ae4ea01eb5aeb13b1a`) through nxnative on the Mac. I want to know what I still have to collect (Gold Skulltulas, heart pieces, chests, silver rupees, songs, upgrades and the rest) without leaving the game or keeping a website or spreadsheet up to date by hand.

The community mods that do this don't fit:
- Hero's Chronicle (`nicuvam/heros-chronicle`, branch `nightly`) draws ticked icons, pins, Navi and directional guidance on the game's map. It's a Longshot JS mod, and nxnative doesn't run Longshot. I don't want any of its map changes or guidance.
- Zelda Notes (`Diefrttt/zelda-notes`) is a desktop companion and an emulator-specific native mod.

Neither gives me what I want: a plain checklist inside the game that ticks itself as I pick things up.

## Solution

A **Checklist** tab in the game's pause menu, between Items and System: Collection | Equipment | Items | **Checklist** | System. It lists about 525 collectibles grouped by area and category, each ticked automatically from the game's own state.

- Ticks appear the moment an item is picked up. Loading an existing save shows everything it already has as ticked.
- The page follows the look of the Longshot Achievements mod's pause page:
  - **Sidebar:** an overall count card; "All" and every category with its count and the game's own icon where it has one; a "Hide collected" toggle.
  - **Top panel:** the selected entry's name, area and category.
  - **Main area:** three scrolling columns of entries under area headings, with per-area counts.
- It opens on the area Link is in.
- It's English only, Mac only and 1.1.1 only.
- There are no hints, directions, requirement text, age or night tags, map changes, pins or manual ticking.

The host draws the tab over the game's pause background. The game's own menu code and files are not changed. The game draws its own pause menu with four tabs; the host draws a five-label tab bar over it and shows the page while Checklist is selected, keeping R/L from the game until you leave the tab.

The checklist data is generated once from the two community data sets by a tool in the repo and committed to the game's profile.

Found while designing (grilling session, 2026-12-30). Sources: the clones in the NSP folder (`zelda-notes` at `9ed55f8`, `mods/heros-chronicle` with `origin/nightly` at `677e971`, `Longshot-Achievements` at `0880409`) and a static survey of the 1.1.1 RomFS and `main` (scratch in the work folder's `checklist_survey/`):

- **Zelda Notes data.** It lists 632 markers, 592 with a 64-bit game ID. "Collected" means the ID is in a sorted table of collected IDs in the game's `GameDataMgr`; the same IDs are saved in each slot's `progress.sav`.
  - The Fritchii mod reads the table live: the count at `GameDataMgr+0xc58` and the table pointer at `+0xc60`. Entries are 16 bytes: the u64 ID, then a u32 "collected" equal to 1 at +12.
  - Game-data booleans live in a hash group at `GameDataMgr+0x10`: rows of 0x18 bytes, the value byte at +0x16, an index of (hash, row) pairs with linear probing.
  - The current scene names are a string-array row in the group at `+0x670`, hash `0xc458f1eb`.
  - Hashes are MurmurHash3 (seed 0) of the full flag name, as the game note documents.
  - Its exporter treats a marker as trackable only when its ID is unique: 39 entries in the included categories share an ID and can't be ticked that way.
- **Hero's Chronicle data.** It was built on Zelda Notes' list, names and hints, but replaced the ID machinery with Longshot's Progress catalogue (chests, Skulltulas, hearts, beans: not available here) and its own rules (`data/lines.tsv`).
  - Its 29 `bool IsGet.<item>` prize rules cover most of Zelda Notes' untrackable entries.
  - It lists 181 chests to Zelda Notes' 144 (counting `MapParam.TBox` entries plus "Chest…" names). The difference is Gerudo Training Ground (23 against 0) and Inside Ganon's Castle (16 against 1).
  - Its names are in `strings/en.json` under `notes.<kind>.<area>.<spot>.n`; `.h` (hint) and `.r` (requirements) are guidance and are not used.
- **The pause menu.** The game's Plus menu has four tabs (Collection, Equipment, Items, System), with a 4-slot tab bar layout. The Achievements tab in the reference screenshot is drawn by Longshot (`ui.createPausePage(..., { before: "system" })` with Longshot's own UI kit), not by the game. There is no reusable list page in the game.
  - Candidate anchors for detecting the menu and its tab: the `UIPlusMenuScreen` and `UIMenuOverlayScreen` class stubs at `main+0x33f7d20` and `+0x33e68a0`, and the AI-graph nodes `SeqOneShotSetCurrentFullScreenUIType` and `SeqExecuteTransitionPlusMenu` (execute functions not yet resolved). Longshot's `f_<addr>` names are `main` offset + `0x80020000`.
- **The look to match** (Achievements mod, look only; its code is GPL and is not used):
  - text cream `#fff4d6`; accent brass `#d9b677`;
  - panels `#191611ed` with 1 px brass borders at about 68% alpha and 6 px corners; columns `#100f0ecc`;
  - selected row `#5e4729` with a 4 px brass left bar; chosen filter `#654b26`; cursor outline cream, 3 px;
  - a sidebar about 21% wide; 65 px rows; type at 22 px (rows), 26 px (filters), 30 px bold (heading), 19 px (counts, tabular figures).

## User Stories

1. As a player, I want a Checklist tab in the pause menu, so that I can see what's left without leaving the game.
2. As a player, I want the tab between Items and System, so that it sits where a list of what I've found belongs.
3. As a player, I want to reach it with R from Items and leave it with R to System or L back to Items, so that it works like the other tabs.
4. As a player, I want B on the Checklist tab to close the pause menu, as on every other tab.
5. As a player, I want the tab bar to show five labels with Checklist highlighted while I'm on it, so that I always know which tab I'm on.
6. As a player, I want the game's own tabs to behave exactly as before when I'm not on Checklist.
7. As a player, I want the page to look like part of the game: its font, colours, panels and borders, so that it doesn't feel pasted in.
8. As a player, I want an overall count ("Checklist 210 / 525") at the top of the sidebar.
9. As a player, I want "All" and each category with its count in the sidebar (e.g. "Gold Skulltulas 19 / 100"), so that I can see progress per kind at a glance.
10. As a player, I want each category to show the game's own icon where one exists, so that categories are recognisable.
11. As a player, I want the icons from the Zelda Notes or Hero's Chronicle data used where the game has none, and plain text otherwise.
12. As the player, I want to be told which categories got a game icon, a community icon or text only, so that I know what to expect.
13. As a player, I want a "Hide collected" toggle in the sidebar, so that I can see only what's missing.
14. As a player, I want "Hide collected" remembered between openings and runs.
15. As a player, I want the chosen category's entries in three scrolling columns grouped under area headings, so that many rows fit on screen.
16. As a player, I want each area heading to show its count ("Kakariko Village 7 / 12").
17. As a player, I want each entry to show a tick when collected and an empty box when not.
18. As a player, I want "All" to list every entry by area, each row showing its category's icon or a short label.
19. As a player, I want the top panel to show the selected entry's name, area and category, and whether it's collected.
20. As a player, I want no hints, directions or requirements anywhere, so that the checklist doesn't spoil how to get things.
21. As a player, I want no child/adult or night tags, for the same reason.
22. As a player, I want the list to open on the area Link is in, so that what's nearby is in front of me.
23. As a player, I want Up and Down to move one row, and holding them to scroll faster.
24. As a player, I want Left and Right to move between the sidebar and the three columns.
25. As a player, I want A on a category to choose it, and A on "Hide collected" to toggle it.
26. As a player, I want the mouse and scroll wheel to work on the page too.
27. As a player, I want ticks to come only from the game, never from my input, so that the list can't drift from my save.
28. As a player, I want an item to be ticked the next time I open the tab after picking it up.
29. As a player, I want an existing save to show everything it already has as ticked when I load it.
30. As a player, I want switching save slots to show that slot's progress.
31. As a player, I want Gold Skulltulas (100) listed.
32. As a player, I want heart pieces (36) and heart containers (8) listed.
33. As a player, I want chests listed by what's inside: small keys, boss keys, maps, compasses, equipment and other treasure.
34. As a player, I want the chests of Gerudo Training Ground and Inside Ganon's Castle listed too, so that the chest list is complete.
35. As a player, I want silver rupees (45) listed.
36. As a player, I want Fairy Thoughts (23) listed.
37. As a player, I want tools and quest items, capacity upgrades, weapons, equipment, armour, shields, masks, bottles and spells listed.
38. As a player, I want Business Scrubs, Big Poes, cows, Magic Bean spots, minigame prizes and ocarina songs listed.
39. As a player, I want places, gossip stones, grottos, warp pads, NPCs, shops, boss doors, dungeon entrances, owl spots and Great Fairy Fountains left out, since they aren't things I collect (a fountain's reward is listed as a spell or upgrade).
40. As a player, I want entries in one area with the same name told apart by a short spot name ("Chest - Blue Rupee (stump by the shop)"), or by "(2 of 3)" when no spot name exists.
41. As a player, I want capacity upgrades, spells and the other entries without a unique ID ticked from the game's flags, so that no included entry is permanently unticked.
42. As a player, I want everything in English.
43. As a player, I want the checklist on every time I play Ocarina of Time 1.1.1, with nothing to set up.
44. As a player, I want the game to run as before when the checklist can't read the game's state (another build, a missing table): no tab, no crash, one line in the log.
45. As a player, I want my PS5 button-prompt mod to keep working alongside the checklist.
46. As a player, I want the game paused as usual while I'm on the Checklist tab, since the pause menu is open.
47. As a player, I want frame rate unaffected during play: the checklist reads the game's state only while the pause menu is open.
48. As a maintainer, I want the checklist data generated by a tool from pinned commits of the two clones and the game's own files, so that it can be rebuilt and reviewed.
49. As a maintainer, I want the generated table committed to the profile with the Zelda Notes and Hero's Chronicle MIT notices, so that building the app doesn't need the clones.
50. As a maintainer, I want the tool to refuse inputs at other commits or with other file hashes, with a clear message and nothing written.
51. As a maintainer, I want the tool to fail if an included entry has no rule to tick it, unless the entry is on a short, explained list of known exceptions.
52. As a maintainer, I want the tool's output deterministic.
53. As a maintainer, I want the tool to report the counts per category, the entries it gave flag rules, the chests it added, the names it disambiguated and the icon source per category.
54. As a maintainer, I want game icons extracted at pack time into the build folder, never committed.
55. As a maintainer, I want the reading of game memory confined to one module gated on the 1.1.1 `main` build ID, so that fixed addresses never run on another build.
56. As a maintainer, I want every memory read bounds- and readability-checked, so that a wrong address returns "unknown" instead of crashing the game.
57. As a maintainer, I want the reader to confirm a snapshot by reading twice and comparing, as Zelda Notes' reader does, so that a table being rewritten mid-read isn't shown.
58. As a maintainer, I want the checklist logic (done state, counts, page model, tab decisions) pure and testable without a game, a window or a controller.
59. As a maintainer, I want the Mac views testable offscreen with PNG output for review.
60. As a maintainer, I want a `DM_CTL` command that screenshots the game window with its overlays, so that the tab can be checked in a scripted run.
61. As a maintainer, I want `DM_CHECKLIST=0` as a diagnostic off-switch, documented in the switch table.
62. As a maintainer, I want the game note to describe the checklist, how its data is built, what it reads, and what's open, with general mechanisms in the reference docs and the symptom index.
63. As an agent, I want to build and run the Mac host through the host runner and drive it with `DM_CTL`, so that I can verify the tab myself.

## Implementation Decisions

**Data and builder tool (Python, a repo tool beside the OoT format tools)**
- Inputs: the Zelda Notes clone (commit `9ed55f8`), the Hero's Chronicle clone (read from `origin/nightly` at `677e971` through git, without checking it out), and the 1.1.1 packed RomFS image. All three are given as arguments; nothing from them is committed except the derived table and notices.
- It refuses other commits and checks the SHA-256 of every RomFS file it reads, failing closed and writing nothing, like the PS5 mod builder.
- Base list: Zelda Notes markers in the included categories (Gold Skulltulas, Heart Pieces, Heart Containers, Silver Rupees, Small Keys, Boss Keys, Dungeon Maps, Compasses, Other Treasure, Tools & Quest Items, Capacity & Upgrades, Weapons, Equipment & Tools, Armor & Shields, Shields, Masks, Bottles, Spells, Ocarina Songs, Fairy Thoughts, Business Scrubs, Big Poes, Cows, Magic Bean Spots, Minigames), with Zelda Notes' category order and English names.
- Rule per entry, one of:
  - `collected <u64 id>`: the ID is in the collected table. Used for entries whose ID is unique.
  - `flag <name>`: a game-data boolean, stored as its MurmurHash3, true when set.
  - `atleast <name> <n>`: an integer game-data field is at least n.
  - `any` of the above, only if an entry needs it.
- Flag rules for the 39 entries without a unique ID come from Hero's Chronicle's `bool` / `min` rules where they describe the same item. Otherwise the flag is found in the game's `GameDataList` (the game note documents 7,136 identified names, `IsGet.<actor>`, `PouchData.<actor>…`). Hero's Chronicle's BoolExp, placement, Big Poe array and `line` rules are not used.
- Extra chests: the Gerudo Training Ground and Inside Ganon's Castle treasure boxes, with IDs read from those maps' `MapParam` entries in the RomFS (the same kind of ID Zelda Notes uses for `MapParam.TBox`) and names from Hero's Chronicle. Each is put in the category its content gives (key, map, compass, boss key, equipment), else Other Treasure. How Hero's Chronicle's spots match `MapParam` entries is a research item.
- Duplicate names within an area get Hero's Chronicle's spot name where it matches the same spot (by item, area and position), else "(k of n)".
- Area for each entry from Zelda Notes; the scene-name to area mapping comes from Zelda Notes' scene table, so the page can open on Link's area.
- Fails if any included entry ends up without a rule, except entries on a short in-tool exception list, each with its reason. Those show without a tick and are left out of counts.
- Output: one TSV in the profile with one row per entry: stable id, area, category, name, rule. It also writes a header naming the source commits and the notices file.
- Icons: a separate pack-time mode extracts category icons from the game's UI texture archive (the PS5 mod's BNTX/ASTC code) into the build folder. Where the game has none, it uses a Zelda Notes SVG or a Hero's Chronicle PNG (both MIT; the notices are carried); otherwise there's no icon. The tool prints the per-category source.

**Packing**
- The packing script carries the profile's checklist table and the extracted icons into the Mac build beside the rewritten modules, as the game profile table is carried. A profile without the table packs as before.

**Checklist core (C, pure, header-only like the Home quit prompt)**
- Parses the table.
- Evaluates rules through a reader interface: "is ID collected", "flag value by hash", "current scene names", each answering a value or "unknown".
- Computes per-entry state, per-category, per-area and overall counts.
- Holds the page model:
  - the selected category (All or one);
  - Hide collected;
  - the focus (sidebar or column 1–3), cursor and scroll per column;
  - row flow into three columns with area headings;
  - the initial area from the scene names.
- The tab decisions: given "pause menu open", "game's current tab" and pad edges, it decides whether the Checklist page is shown and which presses are passed to the game:
  - R on Items enters Checklist and is swallowed.
  - On Checklist, R moves on to System and L back to Items; the host forwards the R or L the game needs to move from Items.
  - B is passed through, so the game closes the menu.
  - Other buttons on Checklist go to the page and never to the game.
  - If the tab can't be read, the fallback is that ZR in the pause menu toggles the page.

**OoT game reader (C, host, build-gated)**
- Active only when `main`'s build ID is 1.1.1's; otherwise the checklist is off with one log line.
- Finds `GameDataMgr` (from `main` by a structural locator or a fixed 1.1.1 offset, verified by disassembly), then reads:
  - the collected table: count, pointer, binary search;
  - game-data rows by hash in the bool and integer groups;
  - the scene names;
  - the pause-menu open state and the current Plus-menu tab (research item: a memory field reached from the screen objects, or an observation gate on the page-change node).
- Every read goes through a checked memory-read function (as the frame-limit code does) and returns "unknown" on failure. Snapshots are read twice and compared.
- Exposes the core's reader interface. Reads happen only while the pause menu is open: once when it opens, and about four times a second while Checklist is shown.

**Mac front end (AppKit)**
- Views stacked over the game's Metal layer, like the quit prompt: a five-label tab bar drawn over the game's tab bar while the pause menu is open, and the page while Checklist is selected.
- Built from the core's page model. Style constants follow the Achievements look (Further Notes). Text uses the game's UI font, unwrapped from the RomFS at pack time with the PS5 mod's bfotf code, with a system fallback.
- Controller input reaches the core's tab decisions before the game while the pause menu is open.
- The mouse and scroll wheel act on the page.
- "Hide collected" is stored in the host's per-game settings.

**DM_CTL**
- A new command saves the game window, overlays included, as a PNG. The existing `shot` command stays as it is.

**Switches**
- `DM_CHECKLIST=0` turns the checklist off; it's a `diagnostic` row in the switch table. There's no launcher setting; the checklist is on whenever the profile has the table and the build matches.

**Runner**
- Two host-runner commands, set up by the user:
  - a Mac development build of the game (`--platform mac`, with the PS5-prompt overlay);
  - a timed headless run with `DM_CTL` at a control file, its own save folder copied from the player's save, and a memory guard.

  The agent appends `DM_CTL` lines from the container and reads the screenshots and log.

## Testing Decisions

- Good tests check behaviour at a module's surface (given inputs, the table, a fake reader, pad edges: what's shown, what's ticked, what reaches the game), not internal structure.
- **Builder tool:** unit tests on synthetic inputs, with no game data or real clones in the repo.
  - Fixtures: a tiny fake Zelda Notes tree, a fake Hero's Chronicle tree (as a git repo or a directory reader seam), and a synthetic RomFS from the existing OoT fixture helper.
  - Cases:
    - category filtering;
    - the rule chosen per entry (unique ID, flag fallback, the exception list);
    - the build failing on an entry without a rule;
    - duplicate-name disambiguation (spot name or k of n);
    - extra chests from synthetic `MapParam` entries, with their categories;
    - commit and hash refusal writing nothing;
    - deterministic bytes;
    - the report's contents.
  - Prior art: the OoT format, glyph-font, glyph-texture and PS5 builder tests with their fixture module.
- **Checklist core:** a C test without a game, window or controller, like the Home quit test.
  - Cases:
    - table parsing;
    - each rule kind with a fake reader, including "unknown";
    - counts per category, area and overall;
    - hide collected;
    - three-column flow with area headings;
    - the cursor moving across columns and the sidebar, and scrolling;
    - the initial area from scene names;
    - the tab decision table (enter from Items, leave to System or Items, B through, other buttons swallowed, the ZR fallback).
  - The OoT reader runs over a synthetic memory image with a fake read function: collected table search, hash-index probing, a torn read caught by the double read, unreadable memory giving "unknown".
- **Mac views:** an offscreen view test like the quit prompt's, checking texts, counts, tick states and layout bounds at a small and a TV-sized window, with an optional capture switch writing PNGs for review.
- **In game (Mac, through the runner):** from the player's save:
  - open the pause menu, step to Checklist, check the tab bar and the counts against the save;
  - step back to Items and on to System;
  - close it with B;
  - collect one nearby item, reopen and check its tick.

  The result goes in the game note with window screenshots.
- `scripts/regress.py check --games` on five local games the host change could reach (the checklist is off without a table, so the check is that nothing else moved), and the docs test.

## Out of Scope

- Map icons, map layers, pins, Navi, the pointer and directional guidance from Hero's Chronicle.
- Hints, requirements, age and night information.
- Achievements of any kind, and toasts or HUD notifications on pickup.
- Manual ticking or notes.
- iOS and iPhone builds.
- Update 1.1.3 and other builds.
- Languages other than English.
- A page drawn by the game itself (new `.buil` layouts, AI-graph edits, a fifth game tab slot).
- Running Longshot mods in nxnative.
- Gossip stones, grottos, warps, shops, NPCs, owl spots, boss doors, dungeon entrances, fountains and area labels.

## Further Notes

- **Licences.** Zelda Notes and Hero's Chronicle are MIT: the committed table carries both notices. The Achievements mod is GPL-3.0: only its look (colours and proportions) is followed, and none of its code is used.
- **Open research, first tickets:**
  - where 1.1.1 keeps "pause menu open" and the current Plus-menu tab;
  - the `MapParam` IDs of the Gerudo Training Ground and Ganon's Castle chests, and how Hero's Chronicle's spots match them;
  - the flag names for the 39 entries Zelda Notes can't tick by ID.
- **Prerequisites from the player:** the two host-runner commands and their sandbox paths, and a copy of a save with some progress (ideally standing near something uncollected) in the work folder's `checklist/save/`.
- The game note gets a "Collectibles checklist (Mac)" section: what it shows, how the table is built and pinned, what it reads, the icon sources, and what's open. The window-screenshot command goes in the debugging docs. Any general mechanism found (pause-state detection through screen objects, an overlay tab over a game menu) goes in the reference docs with a symptom-index update.
