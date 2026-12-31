// Which of a pad source's buttons reach the game while the checklist page may be shown (checklist.h ck_tab_step decides; this keeps what a decision took from the game until the
// button is let go, so a held press is never half the game's). One ck_src per input source (keyboard, controller), one shared ck_tab.
//   ck_gate(tab, src, menu_open, gametab, raw, out)   raw = the source's buttons now (CK_PAD_* bits); returns the buttons the game gets. Call it again with the same raw (no edges)
//                                                     to let the page hide when the menu closes. out->show says the page is up, out->page the presses it takes.
#pragma once
#include "checklist.h"

typedef struct { unsigned prev, swallow; } ck_src;   // start zeroed

static inline unsigned ck_gate(ck_tab *t, ck_src *s, int menu_open, ck_gametab gt, unsigned raw, ck_tab_out *out) {
    unsigned edges = raw & ~s->prev;
    s->prev = raw;
    ck_tab_out o = ck_tab_step(t, menu_open, gt, edges);
    s->swallow = (s->swallow | (edges & ~o.pass)) & raw;
    if (out) *out = o;
    return raw & ~s->swallow;
}
