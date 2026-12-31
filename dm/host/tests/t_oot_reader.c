// The Ocarina of Time 1.1.1 reader (oot_reader.h) over a synthetic memory image: a fake `main` text with the GameDataMgr code pattern, the global's slot, and a manager with a
// collected table, a boolean, an integer and a scene group, read through a fake read function that can refuse pages or tear a read.
#include "../oot_reader.h"

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

#define MAIN 0x200000000ull
#define HEAP 0x300000000ull
#define HSIZE 0x40000
#define MGR  (HEAP + 0x2230)
#define TEXT_LEN 0x1000
#define SLOT_PAGE (MAIN + 0x4e84000ull)

typedef struct { uint64_t base; size_t size; uint8_t *p; } region;
typedef struct {
    region reg[4]; int nreg;
    uint64_t dead_lo, dead_hi;          // reads touching [lo, hi) fail
    long reads, tear_after; uint64_t flap_addr; uint64_t tear_addr; uint8_t tear_val; int torn;   // after tear_after reads one byte changes, once
} mem;

static uint8_t *at_(mem *m, uint64_t a) { for (int i = 0; i < m->nreg; i++) if (a >= m->reg[i].base && a < m->reg[i].base + m->reg[i].size) return m->reg[i].p + (a - m->reg[i].base); return NULL; }
static int mread(void *c, uint64_t a, void *out, size_t n) {
    mem *m = c;
    m->reads++;
    if (m->tear_after && !m->torn && m->reads > m->tear_after) {
        for (int i = 0; i < m->nreg; i++) if (m->tear_addr >= m->reg[i].base && m->tear_addr < m->reg[i].base + m->reg[i].size) m->reg[i].p[m->tear_addr - m->reg[i].base] = m->tear_val;
        m->torn = 1;
    }
    if (m->flap_addr) *at_(m, m->flap_addr) ^= 1;
    if (m->dead_hi && a < m->dead_hi && a + n > m->dead_lo) return 0;
    for (int i = 0; i < m->nreg; i++) if (a >= m->reg[i].base && a + n <= m->reg[i].base + m->reg[i].size) { memcpy(out, m->reg[i].p + (a - m->reg[i].base), n); return 1; }
    return 0;
}
static uint8_t *at(mem *m, uint64_t a) { for (int i = 0; i < m->nreg; i++) if (a >= m->reg[i].base && a < m->reg[i].base + m->reg[i].size) return m->reg[i].p + (a - m->reg[i].base); return NULL; }
static void w8(mem *m, uint64_t a, uint8_t v) { *at(m, a) = v; }
static void w32(mem *m, uint64_t a, uint32_t v) { memcpy(at(m, a), &v, 4); }
static void w64(mem *m, uint64_t a, uint64_t v) { memcpy(at(m, a), &v, 8); }

// A group at mgr+goff with n rows of `stride` bytes at `rows`, indexed by hashes[] (row i has hash hashes[i]) in `buckets` buckets at `index`
static void group(mem *m, uint32_t goff, uint64_t rows, uint64_t index, uint32_t n, uint32_t buckets, const uint32_t *hashes) {
    uint64_t g = MGR + goff;
    w32(m, g, n); w64(m, g + 8, rows); w64(m, g + 0x10, index); w32(m, g + 0x1c, buckets);
    for (uint32_t i = 0; i < n; i++) {
        uint32_t b = hashes[i] % buckets;
        for (;; b = (b + 1) % buckets) { uint32_t k; memcpy(&k, at(m, index + (uint64_t)b * 8), 4); if (!k) break; }
        w32(m, index + (uint64_t)b * 8, hashes[i]); w32(m, index + (uint64_t)b * 8 + 4, i);
    }
}

static uint32_t adrp(uint32_t rd, int64_t pages) { uint32_t i = (uint32_t)pages & 0x1fffff; return 0x90000000u | (i & 3) << 29 | (i >> 2) << 5 | rd; }
static uint32_t addi(uint32_t rd, uint32_t rn, uint32_t imm) { return 0x91000000u | imm << 10 | rn << 5 | rd; }
static uint32_t ldrx(uint32_t rt, uint32_t rn, uint32_t byteoff) { return 0xf9400000u | (byteoff / 8) << 10 | rn << 5 | rt; }
static uint32_t ldrw(uint32_t rt, uint32_t rn, uint32_t byteoff) { return 0xb9400000u | (byteoff / 4) << 10 | rn << 5 | rt; }
static const uint32_t NOP = 0xd503201fu;

// One site of the pattern at text word `w`: the slot is at main offset `slot_off`
static void site(mem *m, int w, uint64_t slot_off, uint32_t tab_off) {
    uint32_t *t = (uint32_t *)at(m, MAIN);
    int64_t pages = (int64_t)(slot_off >> 12) - (int64_t)((uint64_t)w * 4 >> 12);
    t[w] = adrp(8, pages); t[w + 1] = addi(8, 8, (uint32_t)(slot_off & 0xfff)); t[w + 2] = ldrx(9, 8, 0);
    t[w + 3] = ldrw(10, 9, OOT_OFF_COUNT); t[w + 4] = NOP; t[w + 5] = ldrx(11, 9, tab_off);
}

enum { H_A = 0x11111111, H_B = 0x22222222, H_C = 0x33333333, H_D = 0x44444444 };   // collide in the 7-bucket index: 0x11111111 % 7 == 1, 0x22222222 % 7 == 2, ...

static mem build(int sites_main) {
    mem m = {0};
    m.reg[0] = (region){ MAIN, TEXT_LEN, calloc(1, TEXT_LEN) };
    m.reg[1] = (region){ SLOT_PAGE, 0x1000, calloc(1, 0x1000) };
    m.reg[2] = (region){ HEAP, HSIZE, calloc(1, HSIZE) };
    m.nreg = 3;
    for (int i = 0; i < TEXT_LEN / 4; i++) ((uint32_t *)m.reg[0].p)[i] = NOP;
    for (int s = 0; s < sites_main; s++) site(&m, 16 + s * 8, 0x4e842a8, OOT_OFF_TABLE);
    w64(&m, MAIN + 0x4e842a8, MGR);
    // collected table: 5 entries sorted by id, ids 10 20 30 40 50; 20 and 40 collected
    uint64_t tab = HEAP + 0x10000;
    w32(&m, MGR + OOT_OFF_COUNT, 5); w64(&m, MGR + OOT_OFF_TABLE, tab);
    for (int i = 0; i < 5; i++) { w64(&m, tab + i * 16, 10 + i * 10); w8(&m, tab + i * 16 + 12, (i == 1 || i == 3) ? 1 : 0); }
    // booleans: A set, B clear (0x18-byte rows, value at +0x16)
    uint32_t bh[] = { H_A, H_B }; uint64_t brow = HEAP + 0x11000;
    group(&m, OOT_OFF_BOOLS, brow, HEAP + 0x12000, 2, 7, bh);
    w8(&m, brow + 0x16, 1);
    // integers: C = 12 (row 0x28, s32 at +0x1c), D = -3
    uint32_t ih[] = { H_C, H_D }; uint64_t irow = HEAP + 0x13000;
    group(&m, OOT_OFF_INTS, irow, HEAP + 0x14000, 2, 7, ih);
    w32(&m, irow + 0x1c, 12); w32(&m, irow + 0x28 + 0x1c, (uint32_t)-3);
    // scenes: row 1 of a 2-row group; 4 strings of which the 1st and 3rd are set
    uint32_t sh[] = { 0x01010101, OOT_SCENE_HASH }; uint64_t srow = HEAP + 0x15000, strs = HEAP + 0x16000;
    group(&m, OOT_OFF_SCENES, srow, HEAP + 0x17000, 2, 5, sh);
    w32(&m, srow + 0x90 + 0x70, 4); w64(&m, srow + 0x90 + 0x78, strs);
    for (int i = 0; i < 4; i++) w32(&m, strs + i * 0x50 + 8, 64);
    w64(&m, strs, HEAP + 0x18000); memcpy(at(&m, HEAP + 0x18000), "KokiriForest", 13);
    w64(&m, strs + 0x50, HEAP + 0x18100);                       // empty string
    w64(&m, strs + 0xa0, HEAP + 0x18200); memcpy(at(&m, HEAP + 0x18200), "Link", 5);
    return m;
}
static void drop(mem *m) { for (int i = 0; i < m->nreg; i++) free(m->reg[i].p); }

static oot_reader open_ok(mem *m, uint64_t *slot_off) {
    oot_reader r; char why[200];
    int ok = oot_open(&r, mread, m, MAIN, TEXT_LEN, OOT_BUILD_ID, why, sizeof why);
    CHECK(ok, "opens on the 1.1.1 build");
    if (slot_off) *slot_off = r.slot - MAIN;
    return r;
}

int main(void) {
    // wrong build: off, one line, no reads
    {
        mem m = build(3); oot_reader r; char why[200];
        CHECK(!oot_open(&r, mread, &m, MAIN, TEXT_LEN, "00000000000000000000000000000000", why, sizeof why), "another build is off");
        CHECK(strstr(why, "not Ocarina of Time 1.1.1") && !strchr(why, '\n'), "one log line names the problem");
        CHECK(!oot_open(&r, mread, &m, MAIN, TEXT_LEN, "", why, sizeof why) && strstr(why, "unknown"), "no build id is off");
        CHECK(m.reads == 0, "an off reader reads nothing");
        CHECK(oot_open(&r, mread, &m, MAIN, TEXT_LEN, "e0f3ccfaf50065ae4ea01eb5aeb13b1b", why, sizeof why) == 0, "a build id one digit off is off");
        drop(&m);
    }
    // the locator finds the slot from code, and a fixed offset covers code without the pattern
    {
        mem m = build(4); uint64_t s;
        open_ok(&m, &s);
        CHECK(s == 0x4e842a8, "locator finds the slot");
        drop(&m);
        // slot elsewhere than the fixed offset: only the locator can find it
        m = build(0);
        for (int i = 0; i < 4; i++) site(&m, 16 + i * 8, 0x4e84400, OOT_OFF_TABLE);
        w64(&m, MAIN + 0x4e84400, MGR);
        oot_reader r = open_ok(&m, &s);
        CHECK(s == 0x4e84400, "the locator's slot wins over the fixed offset");
        ck_reader k = oot_reader_of(&r);
        CHECK(k.collected(k.ctx, 20) == 1, "reads through the located slot");
        drop(&m);
        m = build(0);
        char why[200]; oot_reader r2;
        CHECK(oot_open(&r2, mread, &m, MAIN, TEXT_LEN, OOT_BUILD_ID, why, sizeof why) && r2.slot == MAIN + OOT_MGR_SLOT && strstr(why, "fixed"), "no pattern: the fixed offset");
        drop(&m);
        // two sites against a decoy majority: too few votes, the fixed offset
        m = build(2);
        CHECK(oot_open(&r2, mread, &m, MAIN, TEXT_LEN, OOT_BUILD_ID, why, sizeof why) && strstr(why, "fixed"), "two sites are not enough votes");
        drop(&m);
        // a minority site for another slot does not win
        m = build(4);
        site(&m, 100, 0x4e84500, OOT_OFF_TABLE);
        open_ok(&m, &s);
        CHECK(s == 0x4e842a8, "the majority wins");
        drop(&m);
        // a pair with different base registers is not a site
        m = build(0);
        for (int i = 0; i < 4; i++) { site(&m, 16 + i * 8, 0x4e84400, OOT_OFF_TABLE); ((uint32_t *)m.reg[0].p)[16 + i * 8 + 5] = ldrx(11, 12, OOT_OFF_TABLE); }
        CHECK(oot_open(&r2, mread, &m, MAIN, TEXT_LEN, OOT_BUILD_ID, why, sizeof why) && r2.slot == MAIN + OOT_MGR_SLOT, "a different base register is no site");
        drop(&m);
    }
    // table census (logged when the page opens, so a live run can tell "nothing collected" from "wrong byte")
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL); oot_census c;
        CHECK(oot_table_census(&r, &c) && c.n == 5 && c.collected == 2 && c.nonzero == 2, "census counts the entries and the collected ones");
        w8(&m, HEAP + 0x10000 + 12, 2);   // an entry whose byte is 2: not collected, but not zero
        CHECK(oot_table_census(&r, &c) && c.collected == 2 && c.nonzero == 3 && c.first_collected == 20, "census separates byte 1 from other non-zero bytes");
        CHECK(c.nz[4] == 3 && c.nz[0] == 0, "census counts non-zero bytes per position");
        w64(&m, MGR, 0); w64(&m, MAIN + 0x4e842a8, 0);
        CHECK(!oot_table_census(&r, &c), "census of an unreadable table is refused");
        drop(&m);
    }
    // is an id in the table at all (a diagnostic: an id the table lacks can never tick)
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL);
        CHECK(oot_id_present(&r, 20) == 1 && oot_id_present(&r, 30) == 1 && oot_id_present(&r, 25) == 0 && oot_id_present(&r, 99) == 0, "id present or absent");
        w64(&m, MGR, 0); w64(&m, MAIN + 0x4e842a8, 0);
        CHECK(oot_id_present(&r, 20) == CK_UNKNOWN, "an unreadable table says unknown");
        drop(&m);
    }
    // collected table: binary search, collected byte, absent ids
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL); ck_reader k = oot_reader_of(&r);
        CHECK(k.collected(k.ctx, 20) == 1 && k.collected(k.ctx, 40) == 1, "collected ids");
        CHECK(k.collected(k.ctx, 10) == 0 && k.collected(k.ctx, 30) == 0 && k.collected(k.ctx, 50) == 0, "ids not collected (first, middle, last)");
        CHECK(k.collected(k.ctx, 25) == 0 && k.collected(k.ctx, 5) == 0 && k.collected(k.ctx, 99) == 0, "an id that is not in the table is not collected");
        CHECK(k.collected(k.ctx, 0xffffffffffffff00ull) == 0, "a large id");
        w64(&m, MGR, 0);
        w64(&m, MAIN + 0x4e842a8, 0);
        CHECK(k.collected(k.ctx, 20) == CK_UNKNOWN, "the manager not made yet: unknown");
        w64(&m, MAIN + 0x4e842a8, MGR);
        CHECK(k.collected(k.ctx, 20) == 1, "and known once it is");
        w32(&m, MGR + OOT_OFF_COUNT, 0);
        CHECK(k.collected(k.ctx, 20) == CK_UNKNOWN, "an empty table is unknown");
        w32(&m, MGR + OOT_OFF_COUNT, 5);
        m.dead_lo = HEAP + 0x10000 + 32; m.dead_hi = HEAP + 0x10000 + 48;   // the middle entry
        CHECK(k.collected(k.ctx, 40) == CK_UNKNOWN && k.collected(k.ctx, 20) == CK_UNKNOWN, "an unreadable entry on the way is unknown");
        m.dead_lo = m.dead_hi = 0; m.dead_hi = 0;
        CHECK(k.collected(k.ctx, 20) == 1, "readable again");
        drop(&m);
    }
    // booleans and integers by hash, with probing past a collision
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL); ck_reader k = oot_reader_of(&r);
        CHECK(k.flag_bool(k.ctx, H_A) == 1 && k.flag_bool(k.ctx, H_B) == 0, "booleans");
        CHECK(k.flag_int(k.ctx, H_C) == 12 && k.flag_int(k.ctx, H_D) == -3, "integers (signed)");
        CHECK(k.flag_bool(k.ctx, 0x55555555) == CK_UNKNOWN, "a hash the group does not have is unknown");
        CHECK(k.flag_int(k.ctx, 0x55555555) == CK_INT_UNKNOWN && k.flag_bool(k.ctx, 0) == CK_UNKNOWN, "same for integers and hash 0");
        CHECK(ck_murmur3("x", 1) != 0, "uses the core's hash");
        drop(&m);
        // two hashes in the same bucket: the second sits one bucket on
        m = build(4);
        uint32_t c1 = 7 * 1000 + 3, c2 = 7 * 2000 + 3;   // both % 7 == 3
        uint32_t ch[] = { c1, c2 };
        group(&m, OOT_OFF_BOOLS, HEAP + 0x11000, HEAP + 0x12800, 2, 7, ch);
        w8(&m, HEAP + 0x11000 + 0x16, 0); w8(&m, HEAP + 0x11000 + 0x18 + 0x16, 1);
        r = open_ok(&m, NULL); k = oot_reader_of(&r);
        CHECK(k.flag_bool(k.ctx, c1) == 0 && k.flag_bool(k.ctx, c2) == 1, "linear probing finds the second of a collision");
        // full buckets without the hash end the walk (no endless loop)
        uint32_t full[7] = { 1, 8, 15, 22, 29, 36, 43 };
        group(&m, OOT_OFF_INTS, HEAP + 0x13000, HEAP + 0x14800, 7, 7, full);
        CHECK(k.flag_int(k.ctx, 50) == CK_INT_UNKNOWN, "a full index without the hash is unknown");
        // a row index past the count is nonsense
        w32(&m, HEAP + 0x12800 + 8 * (c1 % 7) + 4, 99);
        CHECK(k.flag_bool(k.ctx, c1) == CK_UNKNOWN, "a row number past the count is unknown");
        // nonsense header
        w32(&m, MGR + OOT_OFF_BOOLS + 0x1c, 0);
        CHECK(k.flag_bool(k.ctx, c2) == CK_UNKNOWN, "no buckets is unknown");
        drop(&m);
    }
    // scene names
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL); ck_reader k = oot_reader_of(&r);
        CHECK(k.scene(k.ctx, 0) && !strcmp(k.scene(k.ctx, 0), "KokiriForest"), "first scene name");
        CHECK(k.scene(k.ctx, 1) && !strcmp(k.scene(k.ctx, 1), "Link"), "empty strings are skipped");
        CHECK(k.scene(k.ctx, 2) == NULL && k.scene(k.ctx, -1) == NULL, "none after the last");
        // 64 characters with no terminator are cut at the size
        memset(at(&m, HEAP + 0x18000), 'Z', 64); w8(&m, HEAP + 0x18000 + 64, 'Q');
        CHECK(strlen(k.scene(k.ctx, 0)) == 64, "a full string is cut at its size");
        m.dead_lo = HEAP + 0x18200; m.dead_hi = HEAP + 0x18210;
        CHECK(k.scene(k.ctx, 0) == NULL, "an unreadable name gives no scenes");
        m.dead_lo = m.dead_hi = 0;
        // through the core: the area of the scene
        ck_table t; char err[100];
        const char *tab = "#scene\tKokiriForest\tKokiri Forest\nx\tKokiri Forest\tC\tN\tnone r\n";
        w8(&m, HEAP + 0x18000 + 12, 0); memcpy(at(&m, HEAP + 0x18000), "KokiriForest", 13);
        CHECK(ck_parse(&t, tab, strlen(tab), err, sizeof err) == 0 && ck_area_from_scenes(&t, &k) == 0, "ck_area_from_scenes over the reader");
        ck_free(&t);
        drop(&m);
    }
    // a torn read: a byte changes between the two reads of an answer; the answer is the settled one
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL); ck_reader k = oot_reader_of(&r);
        m.reads = 0; m.tear_after = 5; m.tear_addr = HEAP + 0x10000 + 16 + 12; m.tear_val = 1;   // lands between the two reads of the first answer (5 reads each): 0 then 1
        w8(&m, m.tear_addr, 0);
        CHECK(k.collected(k.ctx, 20) == 1 && m.reads > 10, "a torn read is retried and gives the settled value");
        CHECK(m.torn, "the tear happened during the query");
        drop(&m);
        // a table that changes on every read never settles: unknown
        m = build(4); r = open_ok(&m, NULL); k = oot_reader_of(&r);
        m.flap_addr = HEAP + 0x10000 + 16 + 12;
        CHECK(k.collected(k.ctx, 20) == CK_UNKNOWN, "an answer that never settles is unknown");
        m.flap_addr = 0;
        CHECK(k.collected(k.ctx, 20) == 1, "and settles once it stops");
        drop(&m);
    }
    // the pause menu: the screen found by its vptr in the UI manager's array, its hidden flag, and the page in the menu state object
    {
        mem m = build(4); oot_reader r = open_ok(&m, NULL);
        m.reg[3] = (region){ MAIN + 0x4e7c000ull, 0x1000, calloc(1, 0x1000) }; m.nreg = 4;
        uint64_t uim = HEAP + 0x20000, arr = HEAP + 0x20100, other = HEAP + 0x21000, scr = HEAP + 0x22000, st = HEAP + 0x23000;
        w64(&m, MAIN + OOT_UIMGR_SLOT, uim); w32(&m, uim + 8, 4); w64(&m, uim + 16, arr);
        w64(&m, arr, 0); w64(&m, arr + 8, other); w64(&m, arr + 16, scr); w64(&m, arr + 24, 0);   // null entries are skipped
        w64(&m, other, MAIN + 0x4be8e60); w64(&m, scr, MAIN + OOT_PLUS_VPTR);
        w64(&m, MAIN + OOT_MENU_SLOT, st);
        int open; ck_gametab tab;
        w32(&m, scr + OOT_PLUS_HIDDEN, 1); w32(&m, st + OOT_PLUS_PAGE, 4);
        CHECK(oot_pause(&r, &open, &tab) && !open && tab == CK_TAB_UNKNOWN, "closed: not open, the stale page is not a tab");
        w32(&m, scr + OOT_PLUS_HIDDEN, 0);
        CHECK(oot_pause(&r, &open, &tab) && open && tab == CK_TAB_ITEMS, "open on page 4 is Items");
        w32(&m, st + OOT_PLUS_PAGE, 3); CHECK(oot_pause(&r, &open, &tab) && open && tab == CK_TAB_EQUIPMENT, "page 3 is Equipment");
        w32(&m, st + OOT_PLUS_PAGE, 0); CHECK(oot_pause(&r, &open, &tab) && open && tab == CK_TAB_COLLECTION, "page 0 is Collection");
        w32(&m, st + OOT_PLUS_PAGE, 5); CHECK(oot_pause(&r, &open, &tab) && open && tab == CK_TAB_SYSTEM, "page 5 is System");
        w32(&m, st + OOT_PLUS_PAGE, 9); CHECK(oot_pause(&r, &open, &tab) && open && tab == CK_TAB_UNKNOWN, "a page the build does not use is an unknown tab, the menu still open");
        w32(&m, st + OOT_PLUS_PAGE, 4);
        w32(&m, scr + OOT_PLUS_HIDDEN, 7); CHECK(!oot_pause(&r, &open, &tab) && !open && tab == CK_TAB_UNKNOWN, "a hidden flag that is neither 0 nor 1 is unknown");
        w32(&m, scr + OOT_PLUS_HIDDEN, 0);
        // the screen moves (a new array entry): found again by its vptr; the old address is no longer trusted
        w64(&m, scr, 0); uint64_t scr2 = HEAP + 0x24000; w64(&m, scr2, MAIN + OOT_PLUS_VPTR); w64(&m, arr + 24, scr2); w32(&m, scr2 + OOT_PLUS_HIDDEN, 1);
        CHECK(oot_pause(&r, &open, &tab) && !open, "a moved screen is found again");
        // no screen with that vptr, an unreadable array or a nonsense count: unknown
        w64(&m, scr2, 0); CHECK(!oot_pause(&r, &open, &tab) && !open, "no screen is unknown");
        w64(&m, scr2, MAIN + OOT_PLUS_VPTR);
        m.dead_lo = arr; m.dead_hi = arr + 32; r.plus = 0; CHECK(!oot_pause(&r, &open, &tab), "an unreadable array is unknown");
        m.dead_lo = m.dead_hi = 0;
        w32(&m, uim + 8, 100000); r.plus = 0; CHECK(!oot_pause(&r, &open, &tab), "a nonsense count is unknown");
        w32(&m, uim + 8, 4);
        drop(&m);
    }
    printf("%d checks, %d failures\n", checks, fails);
    return fails != 0;
}
