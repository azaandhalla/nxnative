# 01 Housekeeping: keep game data out of git

Status: resolved
Type: task
Spec: ../spec.md

Add `games/` to the root `.gitignore` (check nothing tracked lives there first). Delete the empty Linux venv at `0400486024DEC000-work/venv`.

## Acceptance
- `git check-ignore games/x` matches; `git status` shows no game files; the work folder has no `venv`.

## Answer

`games/` was already ignored: `games/.gitignore` holds `*` (the 1-byte file the survey misread as empty), so no root `.gitignore` change. The empty Linux venv in the work folder is deleted.
