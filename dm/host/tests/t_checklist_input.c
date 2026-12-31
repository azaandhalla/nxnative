// The checklist's input gate (checklist_input.h): what a pad source's buttons become for the game while the overlay may be shown
#include "../checklist_input.h"
#include <stdio.h>

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

int main(void) {
    ck_tab t = {0}; ck_src s = {0}; ck_tab_out o;
    unsigned g;
    g = ck_gate(&t, &s, CK_PAD_ZR | CK_PAD_A, &o);
    CHECK(g == (CK_PAD_ZR | CK_PAD_A) && !o.show, "hidden: nothing is taken");
    // A held when the overlay opens stays away from the game until let go
    ck_tab_set(&t, 1);
    g = ck_gate(&t, &s, CK_PAD_ZR | CK_PAD_A, &o);
    CHECK(g == 0 && o.show && !o.page, "shown: a button already held is not the game's, and no new press for the page");
    g = ck_gate(&t, &s, CK_PAD_DOWN, &o);
    CHECK(g == 0 && (o.page & CK_PAD_DOWN), "Down goes to the page only");
    g = ck_gate(&t, &s, CK_PAD_DOWN | CK_PAD_B, &o);
    CHECK(g == 0 && o.page == CK_PAD_B, "B goes to the page (which closes it)");
    ck_tab_set(&t, 0);
    g = ck_gate(&t, &s, CK_PAD_B, &o);
    CHECK(g == 0 && !o.show, "the B that closed it stays hidden from the game while held");
    g = ck_gate(&t, &s, 0, &o);
    g = ck_gate(&t, &s, CK_PAD_B, &o);
    CHECK(g == CK_PAD_B, "a new press reaches the game");
    // two sources share the toggle
    ck_tab t3 = {0}; ck_src kb = {0}, pad = {0};
    ck_tab_set(&t3, 1);
    ck_gate(&t3, &kb, CK_PAD_A, &o);
    g = ck_gate(&t3, &pad, CK_PAD_DOWN, &o);
    CHECK(o.show && g == 0, "another source's Down goes to the page");
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
