# 03 PS5 glyph renderer in Engage's style

Status: resolved
Type: task
Spec: ../spec.md
Blocked by: 01

Draw original PS5 glyphs (✕ ○ □ △, L1 R1 L2 R2 L3 R3, Options, Create; sticks recognisable) at a requested pixel size, matching Engage's prompt style measured in ticket 01's notes (style parameters as data, not Sony artwork). Pillow only.

## Acceptance
- Tests: every glyph renders at the requested size with transparent background and the given style; output deterministic.
- A contact sheet of all glyphs beside Engage's originals saved to the work folder for review.
