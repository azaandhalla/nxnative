# 02: Cows and trapped chests dropped; scrubs and minigames untracked

**What to build:** The list holds only things the game can record, plus two categories the player wants to see listed:
- Cows (9 rows) and trapped chests (`Obj_TBox_A_04`, 5 rows) are dropped by the builder.
- Business Scrubs (15) and Minigames (13) become `none <reason>` rows, so they are listed but never ticked or counted.
- In the sidebar, a category whose rows are all untracked reads "<name> <entries>" (e.g. "Business Scrubs 15") instead of "done / total". The page model exposes whether a category is untracked.
- Overall, "All" and per-area counts leave untracked rows out, as today.
- The builder report lists dropped and untracked rows.

Spec: `.scratch/oot-checklist-ticks/spec.md` (user stories 22–28; Implementation Decisions → Checklist core, Mac views).

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Builder tests: cows dropped, trapped chests dropped, scrubs/minigames emitted as `none`, report lines
- [ ] Core test: an all-untracked category exposes its entry count and is flagged untracked; totals exclude it
- [ ] Mac view offscreen test: the untracked category's sidebar label at both window sizes
- [ ] Table regenerated and committed: 547 rows, 519 counted
