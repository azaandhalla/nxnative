// Ocarina of Time (build 1.1.1) game reader for the collectibles checklist (checklist.h; ticket 06 of .scratch/oot-checklist, layouts from its ticket 01 notes). Pure and
// header-only over a memory-read callback (on the host a checked read like rd() in hle_fpslock.c), so tests/t_oot_reader.c checks it on a synthetic memory image.
//
//   oot_open(r, read, ctx, main_base, text_len, build_id, why, whyn)   1 when the reader is active; 0 when off (wrong build), with the one log line in why either way
//   oot_reader_of(r)                                                    the ck_reader to hand to ck_eval / ck_area_from_scenes
//   oot_pause(r, &open, &tab)                                           "Plus menu open" and the Plus menu's current tab (ticket 10), the pause-menu signal of the front end
//
// GameDataMgr (found through its global's slot, which is read on every query because the manager is made after boot):
//   +0xc58 u32 count, +0xc60 pointer: the collected table, 16-byte entries sorted by u64 id; the byte at +12 is 1 when collected
//   a group (booleans at +0x10, integers at +0xd0, scene names at +0x670): count u32 @0, rows pointer @8, hash index pointer @0x10, bucket count u32 @0x1c; the index is (hash, row)
//   u32 pairs probed linearly from hash % buckets, a zero hash ends a probe. Boolean rows: 0x18 bytes, value byte at +0x16. Integer rows: 0x28 bytes, s32 at +0x1c.
//   Scene rows: 0x90 bytes, u32 string count @+0x70, strings pointer @+0x78, strings 0x50 apart: char* @0, u32 size @8.
// Every answer is read twice and compared (a table being rewritten mid-read is not shown; three tries, then unknown); a read that fails or a structure that makes no sense is unknown.
// A hash that is not in its group is unknown too (a name the game does not have must not show as "not done"). An id that is not in the collected table is "not collected".
#pragma once
#include "checklist.h"
#include <strings.h>

#define OOT_BUILD_ID "e0f3ccfaf50065ae4ea01eb5aeb13b1a"   // main of 1.1.1 (the NSO build ID)
#define OOT_MGR_SLOT 0x4e842a8ull                         // main offset of the GameDataMgr* global in that build
#define OOT_OFF_COUNT 0xc58u
#define OOT_OFF_TABLE 0xc60u
#define OOT_OFF_BOOLS 0x10u
#define OOT_OFF_INTS 0xd0u
#define OOT_OFF_SCENES 0x670u
#define OOT_SCENE_HASH 0xc458f1ebu
#define OOT_MAX_SCENES 8
#define OOT_SCENE_LEN 64
#define OOT_TRIES 3
// The pause menu (ticket 10; notes in the game note, "Pause menu signal"). Two objects, both found from globals in main's bss:
//   UI manager: the pointer at main+0x4e84518; u32 count @+8 and the pointer to an array of that many object pointers @+0x10 (the screens and the AI-graph nodes, null entries allowed).
//     The array holds the pointer to UIPlusMenuScreen's second base (its vptr is main+0x4bebea0, entry 2 in 1.1.1; found by that vptr, not by the index). u32 @+0x1a8 of it is 1 while
//     the Plus menu is closed and 0 from its first frame (0.4 s after the press) to the frame it closes (0.3 s after B); it is a "hidden" flag, so any other value is unknown.
//   Menu state: the pointer at main+0x4e7cfa8; s32 @+0x538 (copy at +0x530) is the Plus menu's page, set by the AI-graph node SeqExecuteTransitionPlusMenu (main+0x32c5400):
//     0 Collection, 3 Equipment, 4 Items, 5 System. It keeps the last page while the menu is closed (and the menu reopens on it), so it means a tab only while the menu is open.
#define OOT_UIMGR_SLOT 0x4e84518ull
#define OOT_MENU_SLOT 0x4e7cfa8ull
#define OOT_PLUS_VPTR 0x4bebea0ull
#define OOT_PLUS_HIDDEN 0x1a8u
#define OOT_PLUS_PAGE 0x538u
#define OOT_MAX_SCREENS 512

typedef int (*oot_read_fn)(void *ctx, uint64_t addr, void *out, size_t n);   // 1 when all n bytes were read

typedef struct {
    oot_read_fn read; void *ctx;
    uint64_t slot;                 // guest address of the GameDataMgr* global
    uint64_t main_base;
    uint64_t plus;                 // the UIPlusMenuScreen subobject last found (0 = not yet)
    char scene_buf[OOT_MAX_SCENES][OOT_SCENE_LEN + 1];
} oot_reader;

static inline int oot_build_ok(const char *build_id) { return build_id && !strcasecmp(build_id, OOT_BUILD_ID); }

// ---- the structural locator: `ldr w, [xN, #0xc58]` then within 3 instructions `ldr x, [xN, #0xc60]`; xN comes from `ldr xN, [xM]` after `adrp xK` / `add xM, xK, #imm` (the slot)
static inline uint32_t oot_ldr_w(uint32_t i) { return (i & 0xffc00000u) == 0xb9400000u && ((i >> 10) & 0xfff) == 0xc58u / 4 ? (i >> 5) & 31 : 32; }   // base register, or 32
static inline uint32_t oot_ldr_x(uint32_t i) { return (i & 0xffc00000u) == 0xf9400000u && ((i >> 10) & 0xfff) == 0xc60u / 8 ? (i >> 5) & 31 : 32; }

// The address that the code before insn[at] builds and loads through into register `want` (insn[0] is at pc0), or 0
static inline uint64_t oot_trace_slot(const uint32_t *insn, int at, uint64_t pc0, uint32_t want) {
    uint64_t add = 0; int loaded = 0, added = 0;
    for (int k = at - 1; k >= 0 && k >= at - 14; k--) {
        uint32_t i = insn[k];
        if (!loaded && (i & 0xffc0001fu) == (0xf9400000u | want)) { want = (i >> 5) & 31; loaded = 1; continue; }              // ldr want, [xM]
        if (loaded && !added && (i & 0xffc0001fu) == (0x91000000u | want)) { add = (i >> 10) & 0xfff; want = (i >> 5) & 31; added = 1; continue; }   // add want, xK, #imm
        if (added && (i & 0x9f000000u) == 0x90000000u && (i & 31) == want) {                                                    // adrp want
            int64_t imm = (int64_t)((((i >> 5) & 0x7ffff) << 2) | ((i >> 29) & 3));
            if (imm & 0x100000) imm -= 0x200000;
            return (uint64_t)((int64_t)((pc0 + (uint64_t)k * 4) & ~0xfffull) + imm * 4096) + add;
        }
    }
    return 0;
}

// Scans text_len bytes at main_base through the read function; returns the main offset of the slot that most sites agree on (at least 3 sites and a majority), else 0
static inline uint64_t oot_locate_slot(const oot_reader *r, uint64_t main_base, uint64_t text_len) {
    enum { CH = 0x10000, MAXV = 16 };
    static uint32_t buf[CH / 4 + 16];
    uint64_t cand[MAXV]; int votes[MAXV], nc = 0, total = 0;
    for (uint64_t off = 0; off < text_len; off += CH) {
        size_t n = text_len - off < CH ? (size_t)(text_len - off) : CH;
        if (!r->read(r->ctx, main_base + off, buf, n)) continue;     // an unreadable chunk is skipped
        int ni = (int)(n / 4);
        for (int i = 0; i < ni; i++) {
            uint32_t b = oot_ldr_w(buf[i]);
            if (b == 32) continue;
            for (int j = 1; j <= 3 && i + j < ni; j++) {
                if (oot_ldr_x(buf[i + j]) != b) continue;
                uint64_t s = oot_trace_slot(buf, i, off, b);
                if (!s) break;
                int f = 0;
                for (; f < nc; f++) if (cand[f] == s) break;
                if (f == nc) { if (nc == MAXV) break; cand[nc] = s; votes[nc++] = 0; }
                votes[f]++; total++;
                break;
            }
        }
    }
    int best = -1;
    for (int i = 0; i < nc; i++) if (best < 0 || votes[i] > votes[best]) best = i;
    return best >= 0 && votes[best] >= 3 && votes[best] * 2 > total ? cand[best] : 0;
}

// Opens the reader. Returns 1 when active, 0 when off; why gets the one log line either way. Only the 1.1.1 build is accepted. The slot comes from the locator, else from the
// build's fixed offset.
static inline int oot_open(oot_reader *r, oot_read_fn read, void *ctx, uint64_t main_base, uint64_t text_len, const char *build_id, char *why, size_t whyn) {
    memset(r, 0, sizeof *r);
    r->read = read; r->ctx = ctx; r->main_base = main_base;
    if (!oot_build_ok(build_id)) {
        if (why && whyn) snprintf(why, whyn, "checklist: off, main build %s is not Ocarina of Time 1.1.1 (%s)", build_id && *build_id ? build_id : "unknown", OOT_BUILD_ID);
        return 0;
    }
    uint64_t s = oot_locate_slot(r, main_base, text_len);
    const char *how = "found by its code";
    if (!s) { s = OOT_MGR_SLOT; how = "fixed 1.1.1 offset"; }
    r->slot = main_base + s;
    if (why && whyn) snprintf(why, whyn, "checklist: on, GameDataMgr global at main+0x%llx (%s)", (unsigned long long)s, how);
    return 1;
}

// ---- reads
static inline int oot_rd(const oot_reader *r, uint64_t a, void *out, size_t n) { return a >= 0x1000 && r->read(r->ctx, a, out, n); }
static inline int oot_mgr(const oot_reader *r, uint64_t *mgr) { return oot_rd(r, r->slot, mgr, 8) && *mgr >= 0x1000; }

// One lookup of a hash in the group at mgr+goff. 1 with the row address; 0 when unreadable, absent or nonsense
static inline int oot_row(const oot_reader *r, uint64_t mgr, uint32_t goff, uint32_t hash, uint32_t stride, uint64_t *row) {
    if (!hash) return 0;
    uint32_t count, buckets; uint64_t rows, index;
    uint64_t g = mgr + goff;
    if (!oot_rd(r, g, &count, 4) || !oot_rd(r, g + 8, &rows, 8) || !oot_rd(r, g + 0x10, &index, 8) || !oot_rd(r, g + 0x1c, &buckets, 4)) return 0;
    if (!count || !buckets || !rows || !index || count > (1u << 24) || buckets > (1u << 25)) return 0;
    uint32_t b = hash % buckets;
    for (uint32_t step = 0; step < buckets; step++, b = b + 1 == buckets ? 0 : b + 1) {
        uint32_t kv[2];
        if (!oot_rd(r, index + (uint64_t)b * 8, kv, 8)) return 0;
        if (kv[0] == hash) { if (kv[1] >= count) return 0; *row = rows + (uint64_t)kv[1] * stride; return 1; }
        if (kv[0] == 0) return 0;
    }
    return 0;
}

// Runs a read until two in a row agree (OOT_TRIES times at most), else unknown
#define OOT_TWICE(T, unk, expr) \
    do { for (int _try = 0; _try < OOT_TRIES; _try++) { T _a = (expr), _b = (expr); if (_a == _b) return _a; } return (unk); } while (0)

static inline int oot_collected_once(const oot_reader *r, uint64_t id) {
    uint64_t mgr, tab; uint32_t n;
    if (!oot_mgr(r, &mgr) || !oot_rd(r, mgr + OOT_OFF_COUNT, &n, 4) || !oot_rd(r, mgr + OOT_OFF_TABLE, &tab, 8) || !n || n > (1u << 24) || !tab) return CK_UNKNOWN;
    uint32_t lo = 0, hi = n;
    while (lo < hi) {
        uint32_t mid = lo + (hi - lo) / 2; uint8_t e[16]; uint64_t k;
        if (!oot_rd(r, tab + (uint64_t)mid * 16, e, 16)) return CK_UNKNOWN;
        memcpy(&k, e, 8);
        if (k == id) return e[12] == 1;
        if (k < id) lo = mid + 1; else hi = mid;
    }
    return 0;
}
static inline int oot_collected(void *c, uint64_t id) { const oot_reader *r = c; OOT_TWICE(int, CK_UNKNOWN, oot_collected_once(r, id)); }

// A census of the whole collected table (one pass, for the log line when the page opens): entries, entries with the byte at +12 equal to 1,
// entries with it non-zero, and the first collected id. 0 when the table is unreadable.
typedef struct { uint32_t n, collected, nonzero; uint64_t first_collected; uint32_t nz[8]; } oot_census;   // nz[k]: entries whose byte at +8+k is non-zero
static inline int oot_table_census(const oot_reader *r, oot_census *c) {
    uint64_t mgr, tab; uint32_t n;
    memset(c, 0, sizeof *c);
    if (!oot_mgr(r, &mgr) || !oot_rd(r, mgr + OOT_OFF_COUNT, &n, 4) || !oot_rd(r, mgr + OOT_OFF_TABLE, &tab, 8) || !n || n > (1u << 24) || !tab) return 0;
    for (uint32_t i = 0; i < n; i++) {
        uint8_t e[16];
        if (!oot_rd(r, tab + (uint64_t)i * 16, e, 16)) { memset(c, 0, sizeof *c); return 0; }
        if (e[12] == 1 && !c->collected++) memcpy(&c->first_collected, e, 8);
        if (e[12]) c->nonzero++;
        for (int k = 0; k < 8; k++) c->nz[k] += e[8 + k] != 0;
    }
    c->n = n;
    return 1;
}

// 1 when the id has an entry in the collected table, 0 when it has none, CK_UNKNOWN when the table is unreadable (diagnostic)
static inline int oot_id_present(const oot_reader *r, uint64_t id) {
    uint64_t mgr, tab; uint32_t n;
    if (!oot_mgr(r, &mgr) || !oot_rd(r, mgr + OOT_OFF_COUNT, &n, 4) || !oot_rd(r, mgr + OOT_OFF_TABLE, &tab, 8) || !n || n > (1u << 24) || !tab) return CK_UNKNOWN;
    uint32_t lo = 0, hi = n;
    while (lo < hi) {
        uint32_t mid = lo + (hi - lo) / 2; uint64_t k;
        if (!oot_rd(r, tab + (uint64_t)mid * 16, &k, 8)) return CK_UNKNOWN;
        if (k == id) return 1;
        if (k < id) lo = mid + 1; else hi = mid;
    }
    return 0;
}

static inline int oot_bool_once(const oot_reader *r, uint32_t hash) {
    uint64_t mgr, row; uint8_t v;
    if (!oot_mgr(r, &mgr) || !oot_row(r, mgr, OOT_OFF_BOOLS, hash, 0x18, &row) || !oot_rd(r, row + 0x16, &v, 1)) return CK_UNKNOWN;
    return v != 0;
}
static inline int oot_flag_bool(void *c, uint32_t hash) { const oot_reader *r = c; OOT_TWICE(int, CK_UNKNOWN, oot_bool_once(r, hash)); }

static inline int64_t oot_int_once(const oot_reader *r, uint32_t hash) {
    uint64_t mgr, row; int32_t v;
    if (!oot_mgr(r, &mgr) || !oot_row(r, mgr, OOT_OFF_INTS, hash, 0x28, &row) || !oot_rd(r, row + 0x1c, &v, 4)) return CK_INT_UNKNOWN;
    return v;
}
static inline int64_t oot_flag_int(void *c, uint32_t hash) { const oot_reader *r = c; OOT_TWICE(int64_t, CK_INT_UNKNOWN, oot_int_once(r, hash)); }

// The non-empty scene names of the current scene row into out; returns how many, or -1 when unreadable
static inline int oot_scenes_once(const oot_reader *r, char out[OOT_MAX_SCENES][OOT_SCENE_LEN + 1]) {
    uint64_t mgr, row, strs; uint32_t n; int k = 0;
    if (!oot_mgr(r, &mgr) || !oot_row(r, mgr, OOT_OFF_SCENES, OOT_SCENE_HASH, 0x90, &row)) return -1;
    if (!oot_rd(r, row + 0x70, &n, 4) || !oot_rd(r, row + 0x78, &strs, 8) || !strs || n > OOT_MAX_SCENES) return -1;
    for (uint32_t i = 0; i < n; i++) {
        uint64_t sp; uint32_t size;
        if (!oot_rd(r, strs + (uint64_t)i * 0x50, &sp, 8) || !oot_rd(r, strs + (uint64_t)i * 0x50 + 8, &size, 4)) return -1;
        if (!sp || !size) continue;
        if (size > OOT_SCENE_LEN) size = OOT_SCENE_LEN;
        char tmp[OOT_SCENE_LEN + 1] = {0};
        if (!oot_rd(r, sp, tmp, size)) return -1;
        tmp[size] = 0;
        if (!tmp[0]) continue;
        memcpy(out[k++], tmp, sizeof tmp);
    }
    return k;
}
static inline const char *oot_scene(void *c, int i) {
    oot_reader *r = c;
    char a[OOT_MAX_SCENES][OOT_SCENE_LEN + 1], b[OOT_MAX_SCENES][OOT_SCENE_LEN + 1];
    for (int t = 0; t < OOT_TRIES; t++) {
        int na = oot_scenes_once(r, a), nb = oot_scenes_once(r, b);
        if (na < 0 || na != nb) continue;
        int same = 1;
        for (int k = 0; k < na; k++) if (strcmp(a[k], b[k])) same = 0;
        if (!same) continue;
        for (int k = 0; k < na; k++) memcpy(r->scene_buf[k], a[k], sizeof a[k]);
        return i >= 0 && i < na ? r->scene_buf[i] : NULL;
    }
    return NULL;   // unreadable: no scene names (the page opens on the sidebar)
}

// ---- the pause menu
static inline int oot_plus_vptr(const oot_reader *r, uint64_t p) { uint64_t v; return oot_rd(r, p, &v, 8) && v == r->main_base + OOT_PLUS_VPTR; }
static inline uint64_t oot_find_plus(oot_reader *r) {
    if (r->plus && oot_plus_vptr(r, r->plus)) return r->plus;
    r->plus = 0;
    uint64_t mgr, arr; uint32_t n;
    if (!oot_rd(r, r->main_base + OOT_UIMGR_SLOT, &mgr, 8) || !oot_rd(r, mgr + 8, &n, 4) || !oot_rd(r, mgr + 16, &arr, 8) || n == 0 || n > OOT_MAX_SCREENS) return 0;
    for (uint32_t i = 0; i < n; i++) {
        uint64_t p;
        if (oot_rd(r, arr + 8ull * i, &p, 8) && p && oot_plus_vptr(r, p)) return r->plus = p;
    }
    return 0;
}
static inline int oot_pause_once(oot_reader *r, int *open, ck_gametab *tab) {
    uint64_t scr = oot_find_plus(r), st; uint32_t hidden; int32_t page;
    if (!scr || !oot_rd(r, scr + OOT_PLUS_HIDDEN, &hidden, 4) || hidden > 1) return 0;
    *open = !hidden; *tab = CK_TAB_UNKNOWN;
    if (*open && oot_rd(r, r->main_base + OOT_MENU_SLOT, &st, 8) && st >= 0x1000 && oot_rd(r, st + OOT_PLUS_PAGE, &page, 4))
        *tab = page == 0 ? CK_TAB_COLLECTION : page == 3 ? CK_TAB_EQUIPMENT : page == 4 ? CK_TAB_ITEMS : page == 5 ? CK_TAB_SYSTEM : CK_TAB_UNKNOWN;
    return 1;
}
// Whether the Plus menu is open and its tab. Returns 0 when the signal cannot be read (open 0, tab unknown: the core's fallback and the page stay off); the tab is CK_TAB_UNKNOWN
// when it cannot be read or is a value the build does not use. Read twice and compared, like the other answers
static inline int oot_pause(oot_reader *r, int *open, ck_gametab *tab) {
    *open = 0; *tab = CK_TAB_UNKNOWN;
    for (int i = 0; i < OOT_TRIES; i++) {
        int o1, o2; ck_gametab t1, t2;
        if (!oot_pause_once(r, &o1, &t1)) return 0;
        if (!oot_pause_once(r, &o2, &t2)) return 0;
        if (o1 == o2 && t1 == t2) { *open = o1; *tab = t1; return 1; }
    }
    return 0;
}

static inline ck_reader oot_reader_of(oot_reader *r) { ck_reader k = { r, oot_collected, oot_flag_bool, oot_flag_int, oot_scene }; return k; }
