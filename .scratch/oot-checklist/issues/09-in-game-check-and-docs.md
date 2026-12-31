# 09 — In-game check on the Mac, docs and regression check

Status: ready-for-agent
Type: task
Blocked by: 08, 10

Spec: `.scratch/oot-checklist/spec.md` (Testing Decisions → In game; Further Notes → docs). AGENTS.md rules for notes, reference entries, symptom index, regress check.

- Run the game through host-run (`oot-mac-build`, `oot-mac-run`, DM_CTL lines in the work folder's `checklist/ctl.txt`) from `slot_04`: open the pause menu, step to Checklist, check tab bar and counts against the save, leave to System and back to Items, close with B; pick up the green rupee (and the blue one nearby), reopen, check their ticks. Window screenshots into the work folder.
- Game note section "Collectibles checklist (Mac)" (what it shows, how the table is built and pinned, what it reads, icon sources per category, what's open), "Found on this game" lines; reference entries for general mechanisms; `python3 dm/tools/docs_symptoms.py`; `dm/tools/tests/test_docs.py`.
- `scripts/regress.py check --games` on five local games the host change could reach, or record why fewer are available; report in the integration branch's notes.
- Report the per-category icon sources and text-only categories to the user.
