# 14 — Live confirmation and finishing ticket 09

Status: resolved
Type: task
Blocked by: — (now `.scratch/oot-checklist-ticks/issues/05`)

Re-run ticket 09's in-game check with the new rules: on the current save (slot_04) open one or two chests and confirm their ticks; confirm a flag-ruled kind if one is reachable. Then resolve ticket 09 (the pickup check, the regress note) and run the code review step of the implementation (`/code-review` on `oot-checklist`), including the absolute work-folder path left in `dm/host/tests/Makefile` (`checklistmaccapture`). A save from real play (expected on the user's new Mac) is a final check, not a requirement.

## Answer (final)

Resolved by `.scratch/oot-checklist-ticks/issues/05-live-check-docs-close-out.md`: chests tick live on the Mac (6 to 7 of 519 after the Deku Tree chest), the game note and reference are rewritten, and the regress note is there. The `checklistmaccapture` Makefile path and the code-review step are not part of it.
