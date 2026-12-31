# 12 — Rules from the Achievements mod's flags and the heart-piece anchors

Status: resolved
Type: task
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md`. No game run needed.

The Longshot Achievements mod (`<OoT NSP folder>/Longshot-Achievements/mod/src`, GPL: take the facts — flag hashes and map parameter names — not code) checks these kinds by plain GameData flags, "cross-referenced against the Ocarina Atlas v2.6.0 tracker":
- `checks.ts`: `fairyThoughtChecks` (19 sets of hashes, any-of), `fairyChecks` (Great Fairies), `beanChecks` (10 planting plots), `bottleChecks` (hash + count), `scarecrowSongCheck`; `flag-names.ts` named flags.
- Heart pieces: each `HeartPieceAnchor` placement in a map has `HeartPieceAnchor_GameDataPath`; its last path component is a GameData flag, done when it is 1 (`rewards.ts` `readCollectibleChecks`, `main.tsx` line ~481). Anchors without the path link to placements instead (those stay with ticket 13).

Change the builder (`dm/tools/oot_checklist.py`) so these entries get `flag` / `any` / `atleast` rules (the core already evaluates them by hash; add a rule form that takes a hash directly, e.g. `flaghash 0x…`, if a name is not known), matching each to its checklist row (Fairy Thoughts by area/spot, beans by plot, heart pieces by map placement). Test-first with synthetic fixtures; regenerate the table with host-run `oot-checklist-table`. Report per kind how many rows moved from `collected` to flag rules and any left unmatched.

## Comments

Folded into `.scratch/oot-checklist-ticks/issues/03` and `04`.
