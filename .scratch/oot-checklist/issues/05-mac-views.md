# 05 — Mac views: tab bar and checklist page

Status: ready-for-agent
Type: task
Blocked by: 03

Spec: `.scratch/oot-checklist/spec.md` (Mac front end; look constants in Further Notes; user stories 5–19). Prior art: `dm/host/home_quit_mac.h` and `dm/host/tests/t_home_quit_mac.m` (offscreen views, `DM_HOME_QUIT_CAPTURE` PNGs).

A header of AppKit views built from ticket 03's page model: a five-label tab bar (Collection | Equipment | Items | Checklist | System) to lay over the game's, and the page (sidebar with overall card, categories with icons and counts, Hide collected; top detail panel; three columns with area headings and ticks; selection styling). Icons and font are passed in (images by category, a font or nil for the system fallback). Mouse clicks and scroll map onto page-model actions. Test offscreen at a small and a TV-sized window (texts, counts, ticks, bounds) with an optional capture switch writing PNGs; run with host-run `host-tests`. Attach review PNGs' paths in the ticket.
