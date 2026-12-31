# 09 — In-game check on the Mac, docs and regression check

Status: resolved
Type: task
Blocked by: — (now `.scratch/oot-checklist-ticks/issues/05`)

Spec: `.scratch/oot-checklist/spec.md` (Testing Decisions → In game; Further Notes → docs). AGENTS.md rules for notes, reference entries, symptom index, regress check.

- Run the game through host-run (`oot-mac-build`, `oot-mac-run`, DM_CTL lines in the work folder's `checklist/ctl.txt`) from `slot_04`: open the pause menu, step to Checklist, check tab bar and counts against the save, leave to System and back to Items, close with B; pick up the green rupee (and the blue one nearby), reopen, check their ticks. Window screenshots into the work folder.
- Game note section "Collectibles checklist (Mac)" (what it shows, how the table is built and pinned, what it reads, icon sources per category, what's open), "Found on this game" lines; reference entries for general mechanisms; `python3 dm/tools/docs_symptoms.py`; `dm/tools/tests/test_docs.py`.
- `scripts/regress.py check --games` on five local games the host change could reach, or record why fewer are available; report in the integration branch's notes.
- Report the per-category icon sources and text-only categories to the user.

## Answer (partial)

Merged as `123498966`. The page's 0/561 matches the save (checked independently on all five slots). The tab bar covers the game's labels at 2560x1440 (`checklist/shots09/`). Docs: game note section, `HOST_BINDING` row and regenerated `game-patches.md`, `DM_CHECKLIST_CAPTURE` / `DM_VENV` rows, symptom index; `test_docs` and `test_env_switches` pass. Reader census added (69 checks). Not done: a pickup never ticked (chests are not in the `+0xc60` table; see ticket 11), so the in-game pickup check stays open; regress not run (only OoT's NSP folder is local; the change is inert without its table and build). Left: absolute work-folder path in `dm/host/tests/Makefile` (`checklistmaccapture`).

## Answer (final)

Resolved by `.scratch/oot-checklist-ticks/issues/05-live-check-docs-close-out.md`: chests tick live on the Mac (6 to 7 of 519 after the Deku Tree chest), the game note and reference are rewritten, and the regress note is there. The `checklistmaccapture` Makefile path and the code-review step are not part of it.
