# 03: Heart pieces, Big Poes, bean spots and Fairy Thoughts from the map files

**What to build:** These rows tick from what the game records for them. The builder reads the Static and Dynamic Banc map files of every scene holding an included entry, each pinned by SHA-256, including the actors' `Dynamic` parameters and `Links`.
- Heart pieces (`HeartPieceAnchor`), first match wins:
  - `HeartPieceAnchor_GameDataPath` gives a flag (last path component);
  - else a link to a non-chest placement gives `collected <id>`;
  - else a link to a chest gives that chest's flag (ticket 01).
  - An anchor with none of these fails the build.
- Big Poes: the `PoeBig_IsCleared` parameter's flag.
- Magic Bean Spots: the `DiveInsectGameData` flag.
- Fairy Thoughts: actor `HrlField_Note_NN` → `flag HaveReadHrlField_NoteNN`.
- The report counts each rule source per category.

Spec: `.scratch/oot-checklist-ticks/spec.md` (Implementation Decisions → Data generator; Further Notes).

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Builder tests (synthetic Banc with Dynamic params and Links): heart piece through each of path, placement link, chest link; unresolvable anchor fails; Poe and bean parameter flags; Fairy Thought name rule; changed map-file hash refused
- [ ] Table regenerated and committed: 36 heart pieces (16 path, 14 placement, 6 chest), 10 Big Poes, 10 bean spots and 23 Fairy Thoughts with real rules
- [ ] Offline check against the player's saves (ticket 01's script) and agreement with Hero's Chronicle `stable` on the 36 heart pieces; result in `## Answer`
