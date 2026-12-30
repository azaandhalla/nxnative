# 04 Engage PS5 mod builder: sprite table, catalog, end to end

Status: resolved
Type: task
Spec: ../spec.md
Blocked by: 01, 02, 03

Tie 02 and 03 together for Engage 2.0.0: the sprite table from 01's notes (Switch button → PS5 glyph per the spec's mapping table) as data tied to the build, a check that refuses other builds, handling of the catalog constraint found in 01, and a run that writes `games/Fire Emblem Engage [NSZ]/mods/ps5_glyphs/romfs/` from the RomFS image. Report replaced bundles/sprites.

## Acceptance
- The tool produces the overlay from the real RomFS; a report lists every replaced sprite; the D-pad is untouched.
- Unit tests for the table/build check on fixtures.
