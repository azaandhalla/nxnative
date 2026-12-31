// The checklist's input gate (checklist_input.h): what a pad source's buttons become for the game while the pause menu is open and the page may be shown
#include "../checklist_input.h"
#include <stdio.h>

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

int main(void) {
    ck_tab t = {0}; ck_src s = {0}; ck_tab_out o;
    unsigned g;
    // menu closed (or unknown): everything reaches the game, ZR included
    g = ck_gate(&t, &s, 0, CK_TAB_UNKNOWN, CK_PAD_ZR | CK_PAD_A, &o);
    CHECK(g == (CK_PAD_ZR | CK_PAD_A) && !o.show, "menu closed: nothing is taken");
    g = ck_gate(&t, &s, 0, CK_TAB_UNKNOWN, 0, &o);
    // R on Items enters the page and the game does not see R, even while it stays held
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, CK_PAD_R, &o);
    CHECK(o.show && g == 0, "R on Items is taken");
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, CK_PAD_R, &o);
    CHECK(o.show && g == 0, "R held: still not the game's");
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, 0, &o);
    // on the page: Down goes to the page, B to the game
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, CK_PAD_DOWN, &o);
    CHECK(o.show && g == 0 && (o.page & CK_PAD_DOWN), "Down goes to the page only");
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, CK_PAD_DOWN | CK_PAD_B, &o);
    CHECK(g == CK_PAD_B && o.pass == CK_PAD_B, "B reaches the game");
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, 0, &o);
    // R on the page: the game gets it (Items to System) and the page goes
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, CK_PAD_R, &o);
    CHECK(!o.show && g == CK_PAD_R, "R leaves the page and reaches the game");
    g = ck_gate(&t, &s, 1, CK_TAB_ITEMS, 0, &o);
    // a press that began on the page and is still held when the menu closes stays hidden from the game until released
    ck_tab t2 = {0}; ck_src s2 = {0};
    ck_gate(&t2, &s2, 1, CK_TAB_ITEMS, CK_PAD_R, &o);
    ck_gate(&t2, &s2, 1, CK_TAB_ITEMS, 0, &o);
    ck_gate(&t2, &s2, 1, CK_TAB_ITEMS, CK_PAD_A, &o);
    g = ck_gate(&t2, &s2, 0, CK_TAB_ITEMS, CK_PAD_A, &o);
    CHECK(g == 0 && !o.show, "a held page press is not the game's after the menu closes");
    g = ck_gate(&t2, &s2, 0, CK_TAB_ITEMS, 0, &o);
    g = ck_gate(&t2, &s2, 0, CK_TAB_ITEMS, CK_PAD_A, &o);
    CHECK(g == CK_PAD_A, "a new press reaches the game");
    // two sources share the tab state: the keyboard's press enters, the pad's Down goes to the page
    ck_tab t3 = {0}; ck_src kb = {0}, pad = {0};
    ck_gate(&t3, &kb, 1, CK_TAB_ITEMS, CK_PAD_R, &o);
    g = ck_gate(&t3, &pad, 1, CK_TAB_ITEMS, CK_PAD_DOWN, &o);
    CHECK(o.show && g == 0, "another source's Down goes to the page");
    // tab unknown, menu open: ZR toggles the page, taken
    ck_tab t4 = {0}; ck_src s4 = {0};
    g = ck_gate(&t4, &s4, 1, CK_TAB_UNKNOWN, CK_PAD_ZR, &o);
    CHECK(o.show && g == 0, "ZR with an unreadable tab shows the page");
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
