# 02 Bundle sprite rewriter (fixture-tested core)

Status: resolved
Type: task
Spec: ../spec.md

The general core of the mod-builder: given a RomFS folder, a table of {bundle path, sprite/texture name → replacement RGBA image}, and an output folder, write changed bundles under the same RomFS-relative paths. Keep every other object, file names and compression; when a sprite lives in a shared atlas, change only its rectangle. Fail closed (non-zero exit, nothing written) when any listed sprite is missing. Deterministic output.

Testing seam (spec, Testing Decisions): the CLI end to end on a Unity bundle generated inside the test (no game data). Prior art: `dm/tools/tests/test_exefs_patch.py`, `test_exl_mod.py`.

## Acceptance
- Tests from the spec's checks pass: replaced sprites keep size/pivot/rect; other pixels and objects unchanged; RomFS-mirrored output; missing sprite → error and no output; two runs identical.
