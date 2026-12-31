// Which of a pad source's buttons reach the game while the checklist overlay may be shown (checklist.h ck_tab_step decides; this keeps what the page took from the game until the
// button is let go, so a held press is never half the game's: the B that closes the page, or a button held when it opens or closes). One ck_src per input source (keyboard,
// controller, scripted keys), one shared ck_tab.
//   ck_gate(tab, src, raw, out)   raw = the source's buttons now (CK_PAD_* bits); returns the buttons the game gets. out->show says the page is up, out->page the presses it takes.
#pragma once
#include "checklist.h"

typedef struct { unsigned prev, swallow; } ck_src;   // start zeroed

static inline unsigned ck_gate(const ck_tab *t, ck_src *s, unsigned raw, ck_tab_out *out) {
    unsigned edges = raw & ~s->prev;
    s->prev = raw;
    ck_tab_out o = ck_tab_step(t, edges);
    if (o.show) s->swallow |= raw;   // everything held while the page shows stays the page's until let go
    s->swallow &= raw;
    if (out) *out = o;
    return raw & ~s->swallow;
}
