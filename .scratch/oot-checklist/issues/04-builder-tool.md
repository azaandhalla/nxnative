# 04 — Checklist builder tool and committed table

Status: ready-for-agent
Type: task
Blocked by: 02

Spec: `.scratch/oot-checklist/spec.md` (Data and builder tool; Testing Decisions → Builder tool). Table format: ticket 03.

A Python tool in `dm/tools/` (beside the OoT format tools) that reads the two clones (pinned commits, Hero's Chronicle through `git show origin/nightly:…`), the RomFS image and ticket 02's result files, and writes `dm/games/0400486024DEC000/checklist.tsv` plus the notices file, failing closed (commit/hash refusal, entry without a rule not on the exception list) and deterministic. Report per spec story 53. Include the scene→area mapping (from Zelda Notes' `SCENE_TO_AREA`) the core needs, as a header block or second TSV.

Tests in `dm/tools/tests/` with synthetic fixtures (prior art: `oot_fixture.py`, `test_oot_ps5_glyphs.py`); run with host-run `test`. Then run the tool on the real inputs (container `python3 -I` if its dependencies are present, else add a host-run command) and commit the table. Keep ticket 02's TSVs as inputs by path argument; don't copy game data into the repo.
