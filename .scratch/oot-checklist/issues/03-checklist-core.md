# 03 — Checklist core (pure C)

Status: resolved
Type: task
Blocked by: —

Spec: `.scratch/oot-checklist/spec.md` (Implementation Decisions → Checklist core; Testing Decisions).

Build the host's pure checklist module, header-only like `dm/host/home_quit.h`, with a test like `dm/host/tests/t_home_quit.c` (portable C: also builds with the container's compiler; add it to `dm/host/tests/Makefile` and a phony `checklist` target, run on the Mac with host-run `host-tests` modules `["checklist"]`).

## Table format (shared with ticket 04)

UTF-8 TSV. Lines starting `#` are comments (header: sources, commits, notices). One row per entry, columns: `id`, `area`, `category`, `name`, `rule`. Area and category order = order of first appearance. Rules:

- `collected <decimal u64>` — the id is in the collected table
- `flag <name>` — game-data boolean (MurmurHash3 x86_32, seed 0, of the full name) is set
- `atleast <name> <n>` — game-data integer ≥ n
- `any <rule> | <rule> …` — any of
- `none <reason>` — can't be tracked: shown without a tick, not counted

## Scope

- Parse (reject malformed rows with a line number).
- Reader interface (callbacks + context): collected(id) / flag_bool(hash) / flag_int(hash) / scene names, each returning a value or UNKNOWN. MurmurHash3 implementation here.
- State per entry (done / not / unknown), counts per category, per area, overall.
- Page model: selected category (All or one), hide-collected, focus (sidebar / column 1–3), cursor and scroll per column, rows flowed into three columns with area headings (heading rows carry per-area counts), initial area from scene names (scene→area map passed in, see ticket 04's table header or a second small table).
- Tab decisions: inputs = pause-menu open, game tab (Collection/Equipment/Items/System/unknown), pad edges; outputs = page shown, presses passed to the game. R on Items → Checklist (swallowed); on Checklist R → forward R (game goes to System), L → page off (game still on Items); B passed; others swallowed; menu closing hides the page; unknown tab → ZR toggles.
- Navigation per spec user stories 23–25 (hold-to-accelerate as a repeat timer the caller ticks).

## Answer

Merged as `31f7ed429` (`dm/host/checklist.h`, `dm/host/tests/t_checklist.c`, Makefile target `checklist`; 113 checks pass on the Mac and in the container under ASAN/UBSAN). Interface prefix `ck_`: `ck_parse`, `ck_reader`, `ck_eval`, `ck_count`, `ck_area_from_scenes`, `ck_page_*`, `ck_repeat_step`, `ck_tab_step`. Decisions: the scene map is `#scene<TAB>scene name<TAB>area` header lines in the table; heading counts cover the selected category and ignore Hide collected; a heading never ends a column; the ZR-opened page stays until closed; mouse handling is left to the views (ticket 05).
