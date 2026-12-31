// Ocarina of Time's pause menu state for the Checklist tab (checklist_front.m asks; ticket 10 of .scratch/oot-checklist fills it in).
//
// oot_menu_state(&open, &tab): returns 1 when the host knows, and then *open is 1 while the Plus menu is open (0 closed) and *tab is the game's current tab
// (0 unknown, 1 Collection, 2 Equipment, 3 Items, 4 System: checklist.h ck_gametab). Returns 0 when it does not know. While this answers "not known" the checklist never takes a press
// from the game (it is not known whether the pause menu is open): the page is reached only with the Window menu's Checklist item (⌘⇧L) or the DM_CTL line `checklist`, for testing.
// Called from the front end's main thread about 60 times a second and from the input threads; it must be cheap and must never fault (read guest memory checked, or keep a value an
// observation gate wrote). Gate it on the 1.1.1 `main` build ID (dm_main_build()).
#include "dm.h"

__attribute__((weak)) int oot_menu_state(int *open, int *tab) { *open = 0; *tab = 0; return 0; }
