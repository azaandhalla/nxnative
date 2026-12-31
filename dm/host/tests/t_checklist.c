// The collectibles checklist core (checklist.h): the table parser, MurmurHash3, rules over a fake reader, counts, the page model and the pause-menu tab decisions
#include "../checklist.h"
#include <stdio.h>

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

static const char TABLE[] =
    "# sources: test\n"
    "#scene\tCastle\tHyrule Castle\n"
    "#scene\tKakMain\tKakariko Village\n"
    "gs1\tKakariko Village\tGold Skulltulas\tSkulltula on the tree\tcollected 18446744073709551615\n"
    "hp1\tKakariko Village\tHeart Pieces\tPiece of Heart\tflag IsGet.HeartPiece01\n"
    "bag\tHyrule Castle\tCapacity & Upgrades\tQuiver\tatleast Pouch.Quiver 2\n"
    "gs2\tHyrule Castle\tGold Skulltulas\tSkulltula in the moat\tany collected 7 | flag IsGet.Moat\n"
    "gs3\tKakariko Village\tGold Skulltulas\tSkulltula by the well\tnone shared id\n";

static ck_table T;

// #category rows order the sidebar's categories; categories they do not name follow in order of first appearance, names no entry uses are ignored
static const char ORDERED[] =
    "#category\tCapacity & Upgrades\n"
    "#category\tNobody Has This\n"
    "#category\tGold Skulltulas\n"
    "#category\tGold Skulltulas\n"
    "a1\tKakariko Village\tGold Skulltulas\tGS\tnone x\n"
    "a2\tKakariko Village\tHeart Pieces\tHP\tnone x\n"
    "a3\tHyrule Castle\tCapacity & Upgrades\tQuiver\tnone x\n"
    "a4\tHyrule Castle\tBottles\tBottle\tnone x\n";

static void order_tests(void) {
    ck_table o;
    char err[128];
    CHECK(ck_parse(&o, ORDERED, sizeof ORDERED - 1, err, sizeof err) == 0, "a table with #category rows parses");
    CHECK(o.ncats == 4 && !strcmp(o.cats[0], "Capacity & Upgrades") && !strcmp(o.cats[1], "Gold Skulltulas") && !strcmp(o.cats[2], "Heart Pieces") && !strcmp(o.cats[3], "Bottles"),
          "listed categories first in the listed order, the others after them by first appearance");
    CHECK(o.e[0].cat == 1 && o.e[1].cat == 2 && o.e[2].cat == 0 && o.e[3].cat == 3, "entries follow their category to its new place");
    CHECK(!strcmp(o.cats[o.e[2].cat], "Capacity & Upgrades") && !strcmp(o.cats[o.e[3].cat], "Bottles"), "entry category names stay right");
    ck_free(&o);
}

// `flag 0x...` and `atleast 0x... n` give the 32-bit hash itself (the table's chests carry the hash of their "opened" flag); a name is hashed
static void hash_form_tests(void) {
    static const char H[] =
        "c1\tA\tC\tChest\tflag 0xa0000003\n"
        "c2\tA\tC\tShort\tflag 0x1f\n"
        "c3\tA\tC\tCount\tatleast 0xba6bd213 5\n"
        "c4\tA\tC\tEither\tany collected 7 | flag 0xBA6BD213\n"
        "c5\tA\tC\tNamed\tflag test\n"
        "c6\tA\tC\tNamed count\tatleast test 5\n";
    char err[128];
    ck_table t;
    int line = ck_parse(&t, H, sizeof H - 1, err, sizeof err);
    CHECK(line == 0, "a table with hash forms parses");
    if (line) return;
    CHECK(t.e[0].rule.kind == CK_R_FLAG && t.e[0].rule.hash == 0xa0000003u, "flag takes 0x and up to 8 hex digits as the hash");
    CHECK(t.e[1].rule.kind == CK_R_FLAG && t.e[1].rule.hash == 0x1fu, "a short hash is the number itself");
    CHECK(t.e[2].rule.kind == CK_R_ATLEAST && t.e[2].rule.hash == 0xba6bd213u && t.e[2].rule.n == 5, "atleast takes a hash and a count");
    CHECK(t.e[3].rule.alt[1].kind == CK_R_FLAG && t.e[3].rule.alt[1].hash == 0xba6bd213u, "a hash form works inside any, in either case");
    CHECK(t.e[4].rule.hash == t.e[2].rule.hash && t.e[4].rule.kind == CK_R_FLAG, "the hash form and the named form (murmur3 of test) give the same atom");
    CHECK(t.e[5].rule.kind == CK_R_ATLEAST && t.e[5].rule.hash == t.e[2].rule.hash && t.e[5].rule.n == t.e[2].rule.n, "the same for atleast");
    ck_free(&t);
    const char *bad[] = {
        "a\tX\tY\tN\tflag 0x\n",                         // no digits
        "a\tX\tY\tN\tflag 0x123456789\n",                // nine digits
        "a\tX\tY\tN\tflag 0xzz\n",                       // not hex
        "a\tX\tY\tN\tflag 0x12g4\n",
        "a\tX\tY\tN\tatleast 0x 3\n",
        "# c\n\na\tX\tY\tN\tflag A\nb\tX\tY\tN\tatleast 0xfffffffff 3\n",   // line 4
    };
    int want[] = {1, 1, 1, 1, 1, 4};
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        ck_table b;
        int l = ck_parse(&b, bad[i], strlen(bad[i]), err, sizeof err);
        CHECK(l == want[i] && err[0], "a malformed hash is rejected with its line number and a message");
        if (!l) ck_free(&b);
    }
}

static void parse_tests(void) {
    CHECK(ck_murmur3("", 0) == 0u, "murmur3 of the empty string is 0");
    CHECK(ck_murmur3("test", 4) == 0xba6bd213u, "murmur3 of test");
    CHECK(ck_murmur3("Hello, world!", 13) == 0xc0363e43u, "murmur3 of Hello, world!");
    CHECK(ck_murmur3("The quick brown fox jumps over the lazy dog", 43) == 0x2e4ff723u, "murmur3 with a tail of 3 bytes");

    char err[128];
    int line = ck_parse(&T, TABLE, sizeof TABLE - 1, err, sizeof err);
    CHECK(line == 0, "the table parses");
    CHECK(T.n == 5, "five entries, comments skipped");
    CHECK(T.nareas == 2 && !strcmp(T.areas[0], "Kakariko Village") && !strcmp(T.areas[1], "Hyrule Castle"), "areas in order of first appearance");
    CHECK(T.ncats == 3 && !strcmp(T.cats[0], "Gold Skulltulas") && !strcmp(T.cats[1], "Heart Pieces") && !strcmp(T.cats[2], "Capacity & Upgrades"), "categories in order of first appearance");
    CHECK(!strcmp(T.e[0].name, "Skulltula on the tree") && !strcmp(T.e[0].id, "gs1") && T.e[0].area == 0 && T.e[0].cat == 0, "entry fields");
    CHECK(T.e[0].rule.kind == CK_R_COLLECTED && T.e[0].rule.id == 18446744073709551615ull, "collected takes a full u64");
    CHECK(T.e[1].rule.kind == CK_R_FLAG && T.e[1].rule.hash == ck_murmur3("IsGet.HeartPiece01", 18), "flag stores the hash of the name");
    CHECK(T.e[2].rule.kind == CK_R_ATLEAST && T.e[2].rule.n == 2 && T.e[2].rule.hash == ck_murmur3("Pouch.Quiver", 12), "atleast");
    CHECK(T.e[3].rule.kind == CK_R_ANY && T.e[3].rule.nalt == 2 && T.e[3].rule.alt[0].kind == CK_R_COLLECTED && T.e[3].rule.alt[1].kind == CK_R_FLAG, "any of two");
    CHECK(T.e[4].rule.kind == CK_R_NONE, "none");
    CHECK(T.nscenes == 2 && !strcmp(T.scene_area[1], "Kakariko Village") && !strcmp(T.scene_name[0], "Castle"), "scene to area rows");

    const char *bad[] = {
        "a\tX\tY\tN\n",                                   // too few columns
        "a\tX\tY\tN\tbogus 1\n",                          // unknown rule
        "a\tX\tY\tN\tcollected 12x\n",                    // not a number
        "a\tX\tY\tN\tatleast Foo\n",                      // missing count
        "a\tX\tY\tN\tany flag A | none x\n",              // none inside any
        "# ok\n\na\tX\tY\tN\tflag A\nb\tX\tY\tN\tflag\n", // line 4
        "a\tX\tY\tN\tflag A\ta\tX\tY\tN\tflag A\n",       // extra column
    };
    int want[] = {1, 1, 1, 1, 1, 4, 1};
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        ck_table b;
        int l = ck_parse(&b, bad[i], strlen(bad[i]), err, sizeof err);
        CHECK(l == want[i] && err[0], "a malformed row is rejected with its line number and a message");
        if (!l) ck_free(&b);
    }
}

// ---- a fake game: what is collected, the booleans and integers by hash, the scene names
typedef struct { uint64_t collected[4]; int ncol; uint32_t bool_hash[4]; int bool_val[4]; int nbool; uint32_t int_hash[4]; int64_t int_val[4]; int nint; const char *scenes[3]; int dead; } fake;
static int f_collected(void *c, uint64_t id) { fake *f = c; if (f->dead) return CK_UNKNOWN; for (int i = 0; i < f->ncol; i++) if (f->collected[i] == id) return 1; return 0; }
static int f_bool(void *c, uint32_t h) { fake *f = c; for (int i = 0; i < f->nbool; i++) if (f->bool_hash[i] == h) return f->bool_val[i]; return CK_UNKNOWN; }
static int64_t f_int(void *c, uint32_t h) { fake *f = c; for (int i = 0; i < f->nint; i++) if (f->int_hash[i] == h) return f->int_val[i]; return CK_INT_UNKNOWN; }
static const char *f_scene(void *c, int i) { fake *f = c; return i < 3 ? f->scenes[i] : NULL; }
static ck_reader reader_of(fake *f) { ck_reader r = { f, f_collected, f_bool, f_int, f_scene }; return r; }

static fake G;

static void state_tests(void) {
    memset(&G, 0, sizeof G);
    G.collected[G.ncol++] = 18446744073709551615ull;
    G.bool_hash[0] = ck_murmur3("IsGet.HeartPiece01", 18); G.bool_val[0] = 0; G.nbool = 1;
    G.int_hash[0] = ck_murmur3("Pouch.Quiver", 12); G.int_val[0] = 3; G.nint = 1;
    ck_reader r = reader_of(&G);
    signed char st[8];
    ck_eval(&T, &r, st);
    CHECK(st[0] == CK_DONE, "an id in the collected table is done");
    CHECK(st[1] == CK_NOT, "a flag that reads false is not done");
    CHECK(st[2] == CK_DONE, "an integer at or above the count is done");
    CHECK(st[3] == CK_UNKNOWN, "any: nothing true and one unreadable is unknown");
    CHECK(st[4] == CK_NONE, "none stays untracked");

    G.int_val[0] = 1;
    ck_eval(&T, &r, st);
    CHECK(st[2] == CK_NOT, "an integer below the count is not done");
    G.bool_hash[1] = ck_murmur3("IsGet.Moat", 10); G.bool_val[1] = 1; G.nbool = 2;
    ck_eval(&T, &r, st);
    CHECK(st[3] == CK_DONE, "any: one true is done");
    G.bool_val[1] = 0; G.collected[G.ncol++] = 7;
    ck_eval(&T, &r, st);
    CHECK(st[3] == CK_DONE, "any: the other alternative true is done");
    G.ncol--;
    ck_eval(&T, &r, st);
    CHECK(st[3] == CK_NOT, "any: all false is not done");
    G.dead = 1;
    ck_eval(&T, &r, st);
    CHECK(st[0] == CK_UNKNOWN, "an unreadable collected table makes its entries unknown");
    CHECK(st[1] == CK_NOT, "and leaves the other kinds alone");
    ck_reader none = { 0 };
    ck_eval(&T, &none, st);
    CHECK(st[0] == CK_UNKNOWN && st[1] == CK_UNKNOWN && st[2] == CK_UNKNOWN && st[4] == CK_NONE, "a reader without callbacks answers unknown");

    G.dead = 0; G.int_val[0] = 3; G.bool_val[1] = 1;
    ck_eval(&T, &r, st);                  // gs1 done, hp1 not, bag done, gs2 done (moat), gs3 none
    ck_counts all = ck_count(&T, st, -1, -1);
    CHECK(all.done == 3 && all.total == 4, "overall: 3 of 4, the untracked one is not counted");
    ck_counts gs = ck_count(&T, st, 0, -1);
    CHECK(gs.done == 2 && gs.total == 2, "category Gold Skulltulas 2 of 2");
    ck_counts kak = ck_count(&T, st, -1, 0);
    CHECK(kak.done == 1 && kak.total == 2, "area Kakariko Village 1 of 2");
    ck_counts kgs = ck_count(&T, st, 0, 0);
    CHECK(kgs.done == 1 && kgs.total == 1, "category and area together");
    st[1] = CK_UNKNOWN;
    CHECK(ck_count(&T, st, -1, -1).total == 4 && ck_count(&T, st, -1, -1).done == 3, "an unknown entry counts in the total, not as done");

    G.scenes[0] = "Title"; G.scenes[1] = "KakMain";
    CHECK(ck_area_from_scenes(&T, &r) == 0, "scene names open on their area (Kakariko Village)");
    G.scenes[0] = "Castle"; G.scenes[1] = NULL;
    CHECK(ck_area_from_scenes(&T, &r) == 1, "the first scene that maps wins (Hyrule Castle)");
    G.scenes[0] = "Nowhere";
    CHECK(ck_area_from_scenes(&T, &r) == -1, "no mapped scene: no area");
    CHECK(ck_area_from_scenes(&T, &none) == -1, "no reader: no area");
}

// ---- the page model
static const char *name_of(const ck_page *p, int col, int i) {
    const ck_row *r = ck_page_row(p, col, i);
    return r->heading ? p->t->areas[r->idx] : p->t->e[r->idx].id;
}
// the ids and headings of a column as one string: "[Kakariko Village] gs1 hp1"
static void col_str(const ck_page *p, int col, char *out) {
    out[0] = 0;
    for (int i = 0; i < ck_page_nrows(p, col); i++) {
        const ck_row *r = ck_page_row(p, col, i);
        strcat(out, i ? " " : ""); strcat(out, r->heading ? "[" : ""); strcat(out, name_of(p, col, i)); strcat(out, r->heading ? "]" : "");
    }
}

static void page_tests(void) {
    signed char st[8] = { CK_DONE, CK_NOT, CK_DONE, CK_NOT, CK_NONE };   // gs1 done, hp1 not, bag done, gs2 not, gs3 untracked
    ck_page p;
    char s[200];
    ck_page_init(&p, &T, st, -1, 4);
    CHECK(p.focus == 0 && p.cat == -1 && !p.hide && ck_page_selected(&p) == -1, "opens on the sidebar, All, nothing hidden, nothing selected");
    CHECK(ck_page_nrows(&p, 0) + ck_page_nrows(&p, 1) + ck_page_nrows(&p, 2) == 7, "All: 2 headings and 5 entries");
    col_str(&p, 0, s); CHECK(!strcmp(s, "[Kakariko Village] gs1 hp1"), "column 1 holds the first area's heading and rows");
    col_str(&p, 1, s); CHECK(!strcmp(s, "gs3 [Hyrule Castle] bag"), "column 2 continues, then the next heading");
    col_str(&p, 2, s); CHECK(!strcmp(s, "gs2"), "column 3 gets the rest");

    ck_counts hc = ck_page_heading_counts(&p, 0);
    CHECK(hc.done == 1 && hc.total == 2, "a heading carries its area's counts (the untracked one is not counted)");

    // sidebar: Up/Down move through All, the categories and Hide collected; A chooses
    ck_page_nav(&p, CK_DOWN); ck_page_nav(&p, CK_DOWN);
    CHECK(p.side == 2 && p.cat == -1, "moving in the sidebar does not choose");
    ck_page_nav(&p, CK_ACCEPT);
    CHECK(p.cat == 1, "A chooses the category (Heart Pieces)");
    CHECK(ck_page_nrows(&p, 0) == 2 && ck_page_nrows(&p, 1) == 0, "only that category's rows: a heading is never alone in its column");
    ck_page_nav(&p, CK_UP); ck_page_nav(&p, CK_ACCEPT);
    CHECK(p.cat == 0, "Gold Skulltulas chosen");
    col_str(&p, 0, s); CHECK(!strcmp(s, "[Kakariko Village] gs1"), "column 1");
    col_str(&p, 1, s); CHECK(!strcmp(s, "gs3"), "a heading at the bottom of a column moves to the next one: column 2");
    col_str(&p, 2, s); CHECK(!strcmp(s, "[Hyrule Castle] gs2"), "column 3");
    ck_page_nav(&p, CK_UP); ck_page_nav(&p, CK_ACCEPT);
    CHECK(p.cat == -1 && p.side == 0, "back to All");
    for (int i = 0; i < 20; i++) ck_page_nav(&p, CK_DOWN);
    CHECK(p.side == 4, "Down stops on Hide collected (All, 3 categories, Hide)");
    ck_page_nav(&p, CK_ACCEPT);
    CHECK(p.hide == 1, "A on Hide collected toggles it");
    col_str(&p, 0, s); CHECK(!strcmp(s, "[Kakariko Village] hp1"), "collected entries are hidden");
    col_str(&p, 1, s); CHECK(!strcmp(s, "gs3"), "untracked ones stay");
    col_str(&p, 2, s); CHECK(!strcmp(s, "[Hyrule Castle] gs2"), "an area with nothing left to show would lose its heading");
    ck_page_nav(&p, CK_ACCEPT);
    CHECK(p.hide == 0, "toggles back");

    // columns: Right enters column 1; Left from it returns
    ck_page_nav(&p, CK_RIGHT);
    CHECK(p.focus == 1 && ck_page_selected(&p) == 0, "Right from the sidebar enters column 1 on its first entry");
    ck_page_nav(&p, CK_DOWN);
    CHECK(ck_page_selected(&p) == 1, "Down moves one row");
    ck_page_nav(&p, CK_DOWN);
    CHECK(ck_page_selected(&p) == 1, "and stops at the end of the column");
    ck_page_nav(&p, CK_RIGHT); ck_page_nav(&p, CK_RIGHT); ck_page_nav(&p, CK_RIGHT);
    CHECK(p.focus == 3, "Right goes to column 3 and stops");
    ck_page_nav(&p, CK_UP);
    CHECK(ck_page_selected(&p) == 3, "column 3's only entry, gs2");
    ck_page_nav(&p, CK_LEFT); ck_page_nav(&p, CK_LEFT);
    CHECK(p.focus == 1, "Left goes back");
    CHECK(ck_page_selected(&p) == 1, "each column remembers its cursor");
    ck_page_nav(&p, CK_LEFT);
    CHECK(p.focus == 0 && ck_page_selected(&p) == -1, "Left from column 1 is the sidebar, with nothing selected");
    ck_page_free(&p);

    // the initial area: the cursor on its first entry, its heading at the top of the column
    ck_page_init(&p, &T, st, 1, 4);
    CHECK(p.focus == 2 && ck_page_selected(&p) == 2, "opens in the column of Hyrule Castle on its first entry");
    CHECK(p.scroll[1] == 1, "the area's heading is the top row");
    ck_page_free(&p);
    ck_page_init(&p, &T, st, 7, 4);
    CHECK(p.focus == 0, "an area the table does not have: the sidebar");
    ck_page_free(&p);

    // a long column scrolls to keep the cursor and the heading above it in view
    char big[4000] = ""; char row[200];
    for (int i = 0; i < 12; i++) { snprintf(row, sizeof row, "e%d\tA\tC\tName %d\tflag F%d\n", i, i, i); strcat(big, row); }
    ck_table B; char err[64];
    CHECK(ck_parse(&B, big, strlen(big), err, sizeof err) == 0, "a big table parses");
    signed char bst[12] = {0};
    ck_page_init(&p, &B, bst, 0, 3);   // 13 rows: heading + 12 entries, 5 per column
    CHECK(ck_page_nrows(&p, 0) == 5 && ck_page_nrows(&p, 1) == 5 && ck_page_nrows(&p, 2) == 3, "13 rows flow 5, 5, 3");
    CHECK(p.focus == 1 && ck_page_selected(&p) == 0 && p.scroll[0] == 0, "the cursor starts on the first entry under the heading");
    ck_page_nav(&p, CK_DOWN); ck_page_nav(&p, CK_DOWN);
    CHECK(ck_page_selected(&p) == 2 && p.scroll[0] == 1, "scrolls one row when the cursor passes the 3 visible rows");
    ck_page_nav(&p, CK_UP); ck_page_nav(&p, CK_UP);
    CHECK(ck_page_selected(&p) == 0 && p.scroll[0] == 0, "going back up shows the heading again");
    ck_page_free(&p);
    ck_free(&B);

    // hold-to-accelerate
    ck_repeat rp = { .dir = -1 };
    CHECK(ck_repeat_step(&rp, 0.0, -1) == 0, "nothing held: no steps");
    CHECK(ck_repeat_step(&rp, 1.0, CK_DOWN) == 1, "a press steps once at once");
    CHECK(ck_repeat_step(&rp, 1.2, CK_DOWN) == 0, "and waits before repeating");
    int total = 1;
    for (int i = 1; i <= 120; i++) total += ck_repeat_step(&rp, 1.0 + 0.01 * i + 0.001, CK_DOWN);
    CHECK(total >= 7 && total <= 9, "up to 1.2 s: the first press and a step every 0.12 s from 0.4 s");
    int fast = 0;
    for (int i = 121; i <= 220; i++) fast += ck_repeat_step(&rp, 1.0 + 0.01 * i + 0.001, CK_DOWN);
    CHECK(fast >= 20, "held longer it speeds up (1 s: at least 20 steps)");
    CHECK(ck_repeat_step(&rp, 4.0, -1) == 0, "letting go stops it");
    CHECK(ck_repeat_step(&rp, 4.1, CK_DOWN) == 1, "a new press starts over");
    CHECK(ck_repeat_step(&rp, 4.2, CK_UP) == 1, "another direction steps at once");
    CHECK(ck_repeat_step(&rp, 4.21, CK_UP) == 0, "and starts its own delay");
}

// ---- the tab decisions
static void tab_tests(void) {
    ck_tab t = {0};
    ck_tab_out o;

    o = ck_tab_step(&t, 0, CK_TAB_ITEMS, CK_PAD_R | CK_PAD_A);
    CHECK(!o.show && o.pass == (CK_PAD_R | CK_PAD_A) && !o.page, "pause menu closed: the page is off and the game gets everything");

    o = ck_tab_step(&t, 1, CK_TAB_COLLECTION, CK_PAD_R);
    CHECK(!o.show && o.pass == CK_PAD_R, "R on Collection is the game's");
    o = ck_tab_step(&t, 1, CK_TAB_EQUIPMENT, CK_PAD_R | CK_PAD_L);
    CHECK(!o.show && o.pass == (CK_PAD_R | CK_PAD_L), "so are L and R on Equipment");
    o = ck_tab_step(&t, 1, CK_TAB_SYSTEM, CK_PAD_L);
    CHECK(!o.show && o.pass == CK_PAD_L, "and L on System");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_L | CK_PAD_A);
    CHECK(!o.show && o.pass == (CK_PAD_L | CK_PAD_A), "L on Items goes to Equipment, as before");

    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_R | CK_PAD_A);
    CHECK(o.show && o.pass == CK_PAD_A && !o.page, "R on Items enters Checklist and is swallowed; the rest of that frame still goes to the game");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, 0);
    CHECK(o.show && !o.pass && !o.page, "the game stays on Items while Checklist shows");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_DOWN | CK_PAD_A | CK_PAD_UP | CK_PAD_LEFT | CK_PAD_RIGHT | CK_PAD_ZR | CK_PAD_X);
    CHECK(o.show && !o.pass && o.page == (CK_PAD_DOWN | CK_PAD_A | CK_PAD_UP | CK_PAD_LEFT | CK_PAD_RIGHT | CK_PAD_ZR | CK_PAD_X), "other buttons go to the page and never to the game");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_B);
    CHECK(o.show && o.pass == CK_PAD_B && !o.page, "B is the game's, which closes the menu");
    o = ck_tab_step(&t, 0, CK_TAB_ITEMS, 0);
    CHECK(!o.show, "the menu closing hides the page");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, 0);
    CHECK(!o.show, "and it stays off when the menu opens again");

    ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_R);
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_R);
    CHECK(!o.show && o.pass == CK_PAD_R && !o.page, "R on Checklist is forwarded: the game goes from Items to System");
    o = ck_tab_step(&t, 1, CK_TAB_SYSTEM, 0);
    CHECK(!o.show, "and the page stays off");

    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_R);
    CHECK(o.show, "back on Items, R enters again");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_L);
    CHECK(!o.show && !o.pass && !o.page, "L on Checklist leaves it; the game is still on Items and does not get the L");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_R | CK_PAD_L);
    CHECK(o.show && o.pass == 0, "R and L together on Items: R enters, L is swallowed with the page");

    o = ck_tab_step(&t, 1, CK_TAB_COLLECTION, 0);
    CHECK(!o.show, "the game on another tab hides the page");

    // an unreadable tab: ZR in the pause menu toggles the page
    memset(&t, 0, sizeof t);
    o = ck_tab_step(&t, 1, CK_TAB_UNKNOWN, CK_PAD_R | CK_PAD_A);
    CHECK(!o.show && o.pass == (CK_PAD_R | CK_PAD_A), "tab unknown: R is not taken");
    o = ck_tab_step(&t, 1, CK_TAB_UNKNOWN, CK_PAD_ZR | CK_PAD_A);
    CHECK(o.show && o.pass == CK_PAD_A, "ZR opens the page and is swallowed");
    o = ck_tab_step(&t, 1, CK_TAB_UNKNOWN, CK_PAD_R | CK_PAD_L | CK_PAD_DOWN);
    CHECK(o.show && !o.pass && o.page == (CK_PAD_R | CK_PAD_L | CK_PAD_DOWN), "in the fallback the page takes everything except B");
    o = ck_tab_step(&t, 1, CK_TAB_ITEMS, CK_PAD_DOWN);
    CHECK(o.show && o.page == CK_PAD_DOWN, "a tab that reads again does not close a page opened with ZR");
    o = ck_tab_step(&t, 1, CK_TAB_UNKNOWN, CK_PAD_B);
    CHECK(o.show && o.pass == CK_PAD_B, "B is the game's");
    o = ck_tab_step(&t, 1, CK_TAB_UNKNOWN, CK_PAD_ZR);
    CHECK(!o.show && !o.pass, "ZR again closes it");
    ck_tab_step(&t, 1, CK_TAB_UNKNOWN, CK_PAD_ZR);
    o = ck_tab_step(&t, 0, CK_TAB_UNKNOWN, 0);
    CHECK(!o.show, "the menu closing hides it");
    o = ck_tab_step(&t, 0, CK_TAB_UNKNOWN, CK_PAD_ZR);
    CHECK(!o.show && o.pass == CK_PAD_ZR, "ZR outside the pause menu is the game's");
}

// A category whose entries are all `none` is untracked: it reports how many entries it holds and no count; the totals leave it out
static const char SCRUBS[] =
    "#category\tBusiness Scrubs\n"
    "s1\tKakariko Village\tBusiness Scrubs\tScrub one\tnone which struct means bought is unknown\n"
    "s2\tHyrule Castle\tBusiness Scrubs\tScrub two\tnone which struct means bought is unknown\n"
    "s3\tHyrule Castle\tBusiness Scrubs\tScrub three\tnone which struct means bought is unknown\n"
    "g1\tKakariko Village\tGold Skulltulas\tGS\tcollected 5\n"
    "g2\tHyrule Castle\tGold Skulltulas\tGS two\tnone shared id\n";

static void untracked_tests(void) {
    ck_table u;
    char err[128];
    CHECK(ck_parse(&u, SCRUBS, sizeof SCRUBS - 1, err, sizeof err) == 0, "a table with an untracked category parses");
    signed char st[5] = { CK_NONE, CK_NONE, CK_NONE, CK_DONE, CK_NONE };
    ck_counts s = ck_count(&u, st, 0, -1);
    CHECK(s.entries == 3 && s.total == 0 && s.done == 0 && s.untracked, "an all-untracked category: its entries, nothing counted, flagged untracked");
    ck_counts g = ck_count(&u, st, 1, -1);
    CHECK(g.entries == 2 && g.total == 1 && g.done == 1 && !g.untracked, "a tracked category with one untracked entry is not untracked");
    ck_counts all = ck_count(&u, st, -1, -1);
    CHECK(all.entries == 5 && all.total == 1 && all.done == 1 && !all.untracked, "the overall count leaves the untracked entries out");
    CHECK(ck_count(&u, st, -1, 1).total == 0 && ck_count(&u, st, -1, 1).entries == 3 && ck_count(&u, st, -1, 1).untracked, "an area of untracked entries only is untracked too");
    ck_counts none = ck_count(&u, st, 7, -1);
    CHECK(none.entries == 0 && !none.untracked, "a category without entries is not untracked");
    ck_page p;
    ck_page_init(&p, &u, st, -1, 4);
    CHECK(ck_page_cat_untracked(&p, 0) && !ck_page_cat_untracked(&p, 1), "the page model says which categories are untracked");
    ck_page_free(&p);
    ck_free(&u);
}

int main(void) {
    parse_tests();
    hash_form_tests();
    order_tests();
    state_tests();
    page_tests();
    tab_tests();
    untracked_tests();
    ck_free(&T);
    if (fails) { fprintf(stderr, "t_checklist: %d of %d checks failed\n", fails, checks); return 1; }
    printf("t_checklist: %d checks passed\n", checks);
    return 0;
}
