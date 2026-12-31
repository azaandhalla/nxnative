// Collectibles checklist core (the Checklist tab of a game's pause menu; Ocarina of Time first, docs: .scratch/oot-checklist/spec.md). Pure and header-only like home_quit.h, so
// tests/t_checklist.c checks it without a game, a window or a controller. Four parts:
//   1. the table (ck_parse): UTF-8 TSV, `#` lines are comments, one row per entry: id, area, category, name, rule. `#scene<TAB>scene name<TAB>area` comments map the game's
//      scene names to an area; `#category<TAB>name` comments give the sidebar's category order. Rules: `collected <u64>` (the id is in the game's collected table), `flag <name>` (a game-data boolean, stored as its MurmurHash3 x86_32 with
//      seed 0), `atleast <name> <n>` (a game-data integer >= n), `any <rule> | <rule> ...` (any of those three) and `none <reason>` (cannot be tracked: shown without a tick,
//      not counted). Areas keep the order of their first row, categories that of their `#category` rows, then of their first row.
//   2. the state of every entry (ck_eval) through a reader the game side fills in (ck_reader: each call answers a value or unknown) and the counts (ck_count).
//   3. the page model (ck_page): the selected category (or All), Hide collected, the focus (sidebar or column 1 to 3), the cursor and scroll of each column, the rows flowed
//      into three columns under area headings, and the navigation with hold-to-accelerate (ck_repeat, which the caller ticks).
//   4. the tab decisions (ck_tab_step): from "pause menu open", the game's current tab and the pad's new presses, whether the page is shown and which presses the game still
//      gets.
// Memory is the caller's to free (ck_free, ck_page_free).
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CK_UNKNOWN (-1)           // a reader or a state that could not be read
#define CK_MAX_ALT 8              // alternatives in one `any` rule

// ---- MurmurHash3 x86_32, seed 0: the game's hash of a game-data name
static inline uint32_t ck_murmur3(const char *s, size_t len) {
    const uint32_t c1 = 0xcc9e2d51u, c2 = 0x1b873593u;
    uint32_t h = 0;
    size_t nb = len / 4;
    for (size_t i = 0; i < nb; i++) {
        uint32_t k = (uint32_t)(uint8_t)s[i * 4] | (uint32_t)(uint8_t)s[i * 4 + 1] << 8 | (uint32_t)(uint8_t)s[i * 4 + 2] << 16 | (uint32_t)(uint8_t)s[i * 4 + 3] << 24;
        k *= c1; k = (k << 15) | (k >> 17); k *= c2;
        h ^= k; h = (h << 13) | (h >> 19); h = h * 5 + 0xe6546b64u;
    }
    const uint8_t *t = (const uint8_t *)s + nb * 4;
    uint32_t k = 0;
    switch (len & 3) {
    case 3: k ^= (uint32_t)t[2] << 16; // fall through
    case 2: k ^= (uint32_t)t[1] << 8;  // fall through
    case 1: k ^= t[0]; k *= c1; k = (k << 15) | (k >> 17); k *= c2; h ^= k;
    }
    h ^= (uint32_t)len;
    h ^= h >> 16; h *= 0x85ebca6bu; h ^= h >> 13; h *= 0xc2b2ae35u; h ^= h >> 16;
    return h;
}

// ---- the table
typedef enum { CK_R_NONE, CK_R_COLLECTED, CK_R_FLAG, CK_R_ATLEAST, CK_R_ANY } ck_rule_kind;
typedef struct { ck_rule_kind kind; uint64_t id; uint32_t hash; int64_t n; } ck_atom;   // one collected, flag or atleast rule
typedef struct {
    ck_rule_kind kind;
    uint64_t id; uint32_t hash; int64_t n;    // as in ck_atom, for the three simple kinds
    int nalt; ck_atom alt[CK_MAX_ALT];        // CK_R_ANY
} ck_rule;

typedef struct { const char *id, *name; int area, cat; ck_rule rule; } ck_entry;

typedef struct {
    ck_entry *e; int n;
    const char **areas; int nareas;
    const char **cats; int ncats;
    const char **scene_name, **scene_area; int nscenes;
    char *buf;
} ck_table;

static inline void ck_free(ck_table *t) {
    if (!t) return;
    free(t->e); free(t->areas); free(t->cats); free(t->scene_name); free(t->scene_area); free(t->buf);
    memset(t, 0, sizeof *t);
}

static inline char *ck_trim(char *s) {
    while (*s == ' ') s++;
    char *e = s + strlen(s);
    while (e > s && (e[-1] == ' ' || e[-1] == '\r')) *--e = 0;
    return s;
}

static inline int ck_atoi64(const char *s, int64_t *out) {
    if (!*s) return 0;
    int64_t v = 0;
    for (; *s; s++) { if (*s < '0' || *s > '9' || v > (INT64_MAX - 9) / 10) return 0; v = v * 10 + (*s - '0'); }
    *out = v;
    return 1;
}

// A game-data name's hash: `0x` and 1 to 8 hex digits are the hash itself, any other word is a name and is hashed. Returns 0 on success, else a message
static inline const char *ck_name_hash(const char *w, uint32_t *h) {
    if (w[0] != '0' || w[1] != 'x') { *h = ck_murmur3(w, strlen(w)); return 0; }
    size_t n = strlen(w + 2);
    if (n < 1 || n > 8) return "a hash is 0x and 1 to 8 hex digits";
    uint32_t v = 0;
    for (const char *p = w + 2; *p; p++) {
        int d = *p >= '0' && *p <= '9' ? *p - '0' : *p >= 'a' && *p <= 'f' ? *p - 'a' + 10 : *p >= 'A' && *p <= 'F' ? *p - 'A' + 10 : -1;
        if (d < 0) return "a hash is 0x and 1 to 8 hex digits";
        v = v << 4 | (uint32_t)d;
    }
    *h = v;
    return 0;
}

// One collected / flag / atleast rule. Returns 0 on success, else a message
static inline const char *ck_parse_atom(char *s, ck_atom *a) {
    s = ck_trim(s);
    char *sp = strchr(s, ' ');
    if (!sp) return "rule without an argument";
    *sp = 0;
    char *arg = ck_trim(sp + 1);
    memset(a, 0, sizeof *a);
    if (!strcmp(s, "collected")) {
        if (!*arg) return "collected needs an id";
        uint64_t v = 0;
        for (const char *p = arg; *p; p++) {
            if (*p < '0' || *p > '9') return "collected id is not a decimal number";
            uint64_t d = (uint64_t)(*p - '0');
            if (v > (UINT64_MAX - d) / 10) return "collected id does not fit in 64 bits";
            v = v * 10 + d;
        }
        a->kind = CK_R_COLLECTED; a->id = v;
    } else if (!strcmp(s, "flag")) {
        if (!*arg || strchr(arg, ' ')) return "flag needs one name";
        const char *m = ck_name_hash(arg, &a->hash);
        if (m) return m;
        a->kind = CK_R_FLAG;
    } else if (!strcmp(s, "atleast")) {
        char *sp2 = strrchr(arg, ' ');
        if (!sp2) return "atleast needs a name and a count";
        *sp2 = 0;
        char *name = ck_trim(arg);
        if (!*name || strchr(name, ' ')) return "atleast needs one name";
        if (!ck_atoi64(ck_trim(sp2 + 1), &a->n)) return "atleast count is not a number";
        const char *m = ck_name_hash(name, &a->hash);
        if (m) return m;
        a->kind = CK_R_ATLEAST;
    } else return "unknown rule";
    return 0;
}

static inline const char *ck_parse_rule(char *s, ck_rule *r) {
    memset(r, 0, sizeof *r);
    s = ck_trim(s);
    if (!strncmp(s, "none", 4) && (!s[4] || s[4] == ' ')) { r->kind = CK_R_NONE; return 0; }
    if (!strncmp(s, "any ", 4)) {
        r->kind = CK_R_ANY;
        char *p = s + 4;
        for (;;) {
            char *bar = strchr(p, '|');
            if (bar) *bar = 0;
            if (r->nalt == CK_MAX_ALT) return "too many alternatives";
            const char *m = ck_parse_atom(p, &r->alt[r->nalt]);
            if (m) return m;
            r->nalt++;
            if (!bar) break;
            p = bar + 1;
        }
        return 0;
    }
    ck_atom a;
    const char *m = ck_parse_atom(s, &a);
    if (m) return m;
    r->kind = a.kind; r->id = a.id; r->hash = a.hash; r->n = a.n;
    return 0;
}

static inline int ck_intern(const char ***list, int *n, const char *s) {
    for (int i = 0; i < *n; i++) if (!strcmp((*list)[i], s)) return i;
    const char **nl = (const char **)realloc((void *)*list, (size_t)(*n + 1) * sizeof *nl);
    if (!nl) return -1;
    *list = nl;
    nl[*n] = s;
    return (*n)++;
}

// The sidebar's category order: the names of the #category rows first, in their order, then the other categories in order of first appearance (a name no entry uses is ignored).
// The rows are sorted by area, so first appearance alone would scramble the generated table's order. Returns an error message or 0
static inline const char *ck_order_cats(ck_table *t, const char **ord, int nord) {
    int *newi = (int *)malloc((size_t)t->ncats * sizeof *newi);
    const char **nc = (const char **)malloc((size_t)t->ncats * sizeof *nc);
    if (!newi || !nc) { free(newi); free((void *)nc); return "out of memory"; }
    for (int i = 0; i < t->ncats; i++) newi[i] = -1;
    int k = 0;
    for (int j = 0; j < nord; j++)
        for (int i = 0; i < t->ncats; i++)
            if (newi[i] < 0 && !strcmp(t->cats[i], ord[j])) { newi[i] = k; nc[k++] = t->cats[i]; break; }
    for (int i = 0; i < t->ncats; i++) if (newi[i] < 0) { newi[i] = k; nc[k++] = t->cats[i]; }
    for (int e = 0; e < t->n; e++) t->e[e].cat = newi[t->e[e].cat];
    memcpy((void *)t->cats, nc, (size_t)t->ncats * sizeof *nc);
    free(newi); free((void *)nc);
    return 0;
}

// Parses the table. Returns 0, or the line number (from 1) of the first malformed row with a message in err (the table is then empty and needs no ck_free)
static inline int ck_parse(ck_table *t, const char *text, size_t len, char *err, size_t errn) {
    memset(t, 0, sizeof *t);
    if (err && errn) err[0] = 0;
    t->buf = (char *)malloc(len + 1);
    if (!t->buf) { if (err && errn) snprintf(err, errn, "out of memory"); return 1; }
    memcpy(t->buf, text, len);
    t->buf[len] = 0;
    int line = 0;
    const char *msg = 0;
    const char **ord = 0; int nord = 0;    // the names of the #category rows
    char *p = t->buf;
    while (*p && !msg) {
        char *nl = strchr(p, '\n');
        if (nl) *nl = 0;
        char *next = nl ? nl + 1 : p + strlen(p);
        line++;
        char *ln = p;
        size_t ll = strlen(ln);
        if (ll && ln[ll - 1] == '\r') ln[--ll] = 0;
        p = next;
        if (!ll) continue;
        if (ln[0] == '#') {
            if (!strncmp(ln, "#category\t", 10)) {
                if (!ln[10] || strchr(ln + 10, '\t')) { msg = "category row needs one name"; break; }
                const char **o = (const char **)realloc((void *)ord, (size_t)(nord + 1) * sizeof *o);
                if (!o) { msg = "out of memory"; break; }
                ord = o;
                ord[nord++] = ln + 10;
            } else if (!strncmp(ln, "#scene\t", 7)) {
                char *name = ln + 7, *tab = strchr(name, '\t');
                if (!tab || strchr(tab + 1, '\t') || !*name || !tab[1]) { msg = "scene row needs a scene name and an area"; break; }
                *tab = 0;
                const char **a = (const char **)realloc((void *)t->scene_name, (size_t)(t->nscenes + 1) * sizeof *a);
                if (!a) { msg = "out of memory"; break; }
                t->scene_name = a;
                const char **b = (const char **)realloc((void *)t->scene_area, (size_t)(t->nscenes + 1) * sizeof *b);
                if (!b) { msg = "out of memory"; break; }
                t->scene_area = b;
                t->scene_name[t->nscenes] = name; t->scene_area[t->nscenes] = tab + 1; t->nscenes++;
            }
            continue;
        }
        char *col[6]; int nc = 0;
        char *c = ln;
        for (;;) {
            if (nc == 6) break;
            col[nc++] = c;
            char *tab = strchr(c, '\t');
            if (!tab) break;
            *tab = 0; c = tab + 1;
        }
        if (nc != 5) { msg = nc < 5 ? "expected 5 tab-separated columns" : "more than 5 columns"; break; }
        for (int i = 0; i < 4; i++) if (!*col[i]) { msg = "empty column"; break; }
        if (msg) break;
        ck_entry *ne = (ck_entry *)realloc(t->e, (size_t)(t->n + 1) * sizeof *ne);
        if (!ne) { msg = "out of memory"; break; }
        t->e = ne;
        ck_entry *e = &t->e[t->n];
        memset(e, 0, sizeof *e);
        e->id = col[0]; e->name = col[3];
        e->area = ck_intern(&t->areas, &t->nareas, col[1]);
        e->cat = ck_intern(&t->cats, &t->ncats, col[2]);
        if (e->area < 0 || e->cat < 0) { msg = "out of memory"; break; }
        const char *m = ck_parse_rule(col[4], &e->rule);
        if (m) { msg = m; break; }
        t->n++;
    }
    if (!msg && nord) msg = ck_order_cats(t, ord, nord);
    free((void *)ord);
    if (msg) {
        if (err && errn) snprintf(err, errn, "line %d: %s", line, msg);
        ck_free(t);
        return line;
    }
    return 0;
}

// ---- state: what the game says about each entry
#define CK_INT_UNKNOWN INT64_MIN   // flag_int's answer for a value that could not be read
enum { CK_NOT = 0, CK_DONE = 1, CK_NONE = 2 };   // an entry's state (besides CK_UNKNOWN): not done, done, untracked (rule `none`)

// What the game side answers. Each callback may be NULL and answers a value or unknown: collected 1/0/CK_UNKNOWN, flag_bool 1/0/CK_UNKNOWN, flag_int the value or
// CK_INT_UNKNOWN, scene the i-th current scene name (NULL after the last)
typedef struct {
    void *ctx;
    int (*collected)(void *ctx, uint64_t id);
    int (*flag_bool)(void *ctx, uint32_t hash);
    int64_t (*flag_int)(void *ctx, uint32_t hash);
    const char *(*scene)(void *ctx, int i);
} ck_reader;

static inline int ck_eval_atom(const ck_atom *a, const ck_reader *r) {
    switch (a->kind) {
    case CK_R_COLLECTED: { if (!r->collected) return CK_UNKNOWN; int v = r->collected(r->ctx, a->id); return v < 0 ? CK_UNKNOWN : v != 0; }
    case CK_R_FLAG:      { if (!r->flag_bool) return CK_UNKNOWN; int v = r->flag_bool(r->ctx, a->hash); return v < 0 ? CK_UNKNOWN : v != 0; }
    case CK_R_ATLEAST:   { if (!r->flag_int) return CK_UNKNOWN; int64_t v = r->flag_int(r->ctx, a->hash); return v == CK_INT_UNKNOWN ? CK_UNKNOWN : v >= a->n; }
    default: return CK_UNKNOWN;
    }
}

// The state of one rule: CK_DONE, CK_NOT, CK_UNKNOWN or CK_NONE. `any` is done when one alternative is, unknown when none is but one could not be read
static inline int ck_eval_rule(const ck_rule *rule, const ck_reader *r) {
    if (rule->kind == CK_R_NONE) return CK_NONE;
    if (rule->kind == CK_R_ANY) {
        int unk = 0;
        for (int i = 0; i < rule->nalt; i++) {
            int v = ck_eval_atom(&rule->alt[i], r);
            if (v == CK_DONE) return CK_DONE;
            if (v == CK_UNKNOWN) unk = 1;
        }
        return unk ? CK_UNKNOWN : CK_NOT;
    }
    ck_atom a = { rule->kind, rule->id, rule->hash, rule->n };
    return ck_eval_atom(&a, r);
}

// Fills state[0..t->n) (signed char each)
static inline void ck_eval(const ck_table *t, const ck_reader *r, signed char *state) {
    for (int i = 0; i < t->n; i++) state[i] = (signed char)ck_eval_rule(&t->e[i].rule, r);
}

// done and total count the tracked entries; entries counts every entry, untracked ones too; untracked is set when there are entries and all of them are untracked (rule `none`)
typedef struct { int done, total, entries, untracked; } ck_counts;

// Counts over a category and an area (-1 for all of them). Untracked entries are not counted in done and total; an unknown one counts in the total only
static inline ck_counts ck_count(const ck_table *t, const signed char *state, int cat, int area) {
    ck_counts c = {0, 0, 0, 0};
    for (int i = 0; i < t->n; i++) {
        if ((cat >= 0 && t->e[i].cat != cat) || (area >= 0 && t->e[i].area != area)) continue;
        c.entries++;
        if (state[i] == CK_NONE) continue;
        c.total++;
        if (state[i] == CK_DONE) c.done++;
    }
    c.untracked = c.entries > 0 && c.total == 0;
    return c;
}

// The area of the first current scene name that the table maps, or -1
static inline int ck_area_from_scenes(const ck_table *t, const ck_reader *r) {
    if (!r->scene) return -1;
    for (int i = 0; i < 64; i++) {
        const char *s = r->scene(r->ctx, i);
        if (!s) break;
        for (int k = 0; k < t->nscenes; k++)
            if (!strcmp(t->scene_name[k], s))
                for (int a = 0; a < t->nareas; a++) if (!strcmp(t->areas[a], t->scene_area[k])) return a;
    }
    return -1;
}

// ---- the page model
// The rows of the three columns: an area heading (idx = the area) or an entry (idx = its index in the table). Cursors stand on entries only.
typedef struct { int heading; int idx; } ck_row;
enum { CK_UP, CK_DOWN, CK_LEFT, CK_RIGHT, CK_ACCEPT };   // the page's keys

typedef struct {
    const ck_table *t;
    const signed char *state;   // the entries' states (ck_eval), owned by the caller; ck_page_refresh after they change
    int cat;                    // the chosen category, -1 for All
    int hide;                   // Hide collected
    int focus;                  // 0 the sidebar, 1 to 3 a column
    int side;                   // the sidebar's cursor: 0 All, 1..ncats a category, ncats + 1 Hide collected
    int cur[3], scroll[3];      // per column: the cursor row and the top visible row, as indexes into the column
    int vis;                    // rows visible in a column (the front end's, at least 2)
    ck_row *rows; int nrows;    // the flow: the three columns are consecutive stretches of it
    int start[4];               // column c is rows[start[c] .. start[c + 1])
} ck_page;

static inline int ck_page_nrows(const ck_page *p, int col) { return p->start[col + 1] - p->start[col]; }
static inline const ck_row *ck_page_row(const ck_page *p, int col, int i) { return &p->rows[p->start[col] + i]; }

// Whether a category (an index into the table's categories) holds only untracked entries: the views show its entry count instead of "done / total"
static inline int ck_page_cat_untracked(const ck_page *p, int cat) { return ck_count(p->t, p->state, cat, -1).untracked; }

// The counts a heading shows: its area within the chosen category (Hide collected does not change them)
static inline ck_counts ck_page_heading_counts(const ck_page *p, int area) { return ck_count(p->t, p->state, p->cat, area); }

static inline void ck_page_flow(ck_page *p) {
    free(p->rows);
    p->rows = (ck_row *)malloc((size_t)(p->t->n + p->t->nareas + 1) * sizeof(ck_row));
    p->nrows = 0;
    for (int a = 0; a < p->t->nareas && p->rows; a++) {
        int head = -1;
        for (int i = 0; i < p->t->n; i++) {
            const ck_entry *e = &p->t->e[i];
            if (e->area != a || (p->cat >= 0 && e->cat != p->cat) || (p->hide && p->state[i] == CK_DONE)) continue;
            if (head < 0) { head = p->nrows; p->rows[p->nrows].heading = 1; p->rows[p->nrows++].idx = a; }
            p->rows[p->nrows].heading = 0; p->rows[p->nrows++].idx = i;
        }
    }
    // three stretches of ceil(n / 3) rows; a heading is never the last row of a column (it moves down, or takes the row below when it would stand alone)
    int cap = (p->nrows + 2) / 3, s = 0;
    p->start[0] = 0;
    for (int c = 0; c < 3; c++) {
        int end = c == 2 ? p->nrows : (s + cap < p->nrows ? s + cap : p->nrows);
        if (c < 2 && end < p->nrows && end > s && p->rows[end - 1].heading) end += (end - 1 > s) ? -1 : 1;
        p->start[c + 1] = s = end;
    }
}

static inline int ck_page_is_entry(const ck_page *p, int col, int i) { return i >= 0 && i < ck_page_nrows(p, col) && !ck_page_row(p, col, i)->heading; }

// Keeps the cursor of a column on an entry and the cursor and its heading in view
static inline void ck_page_fit(ck_page *p, int c) {
    int n = ck_page_nrows(p, c);
    if (p->cur[c] >= n) p->cur[c] = n - 1;
    if (p->cur[c] < 0) p->cur[c] = 0;
    if (n && !ck_page_is_entry(p, c, p->cur[c])) {
        int i = p->cur[c];
        while (i < n && !ck_page_is_entry(p, c, i)) i++;
        if (i == n) { i = p->cur[c]; while (i >= 0 && !ck_page_is_entry(p, c, i)) i--; }
        if (i >= 0) p->cur[c] = i;
    }
    int cur = p->cur[c], vis = p->vis < 2 ? 2 : p->vis;
    if (p->scroll[c] > cur) p->scroll[c] = cur;
    if (cur >= p->scroll[c] + vis) p->scroll[c] = cur - vis + 1;
    if (cur > 0 && p->scroll[c] > cur - 1 && !ck_page_is_entry(p, c, cur - 1)) p->scroll[c] = cur - 1;
    if (p->scroll[c] < 0 || n == 0) p->scroll[c] = 0;
}

static inline void ck_page_refresh(ck_page *p) {
    ck_page_flow(p);
    for (int c = 0; c < 3; c++) ck_page_fit(p, c);
}

// area: the area to open on (ck_area_from_scenes), -1 for none: the cursor stands on its first entry with its heading at the top of its column; without one the focus is the sidebar
static inline void ck_page_init(ck_page *p, const ck_table *t, const signed char *state, int area, int vis) {
    memset(p, 0, sizeof *p);
    p->t = t; p->state = state; p->cat = -1; p->vis = vis;
    ck_page_refresh(p);
    if (area < 0) return;
    for (int c = 0; c < 3; c++)
        for (int i = 0; i < ck_page_nrows(p, c); i++) {
            const ck_row *r = ck_page_row(p, c, i);
            if (r->heading && r->idx == area && ck_page_is_entry(p, c, i + 1)) {
                p->focus = c + 1; p->cur[c] = i + 1; p->scroll[c] = i;
                ck_page_fit(p, c);
                return;
            }
        }
}

static inline void ck_page_free(ck_page *p) { free(p->rows); memset(p, 0, sizeof *p); }

// The entry under the cursor, -1 when the focus is the sidebar (or the column is empty)
static inline int ck_page_selected(const ck_page *p) {
    if (!p->focus) return -1;
    int c = p->focus - 1;
    return ck_page_is_entry(p, c, p->cur[c]) ? ck_page_row(p, c, p->cur[c])->idx : -1;
}

static inline void ck_page_nav(ck_page *p, int key) {
    int nside = p->t->ncats + 2;
    if (!p->focus) {
        switch (key) {
        case CK_UP: if (p->side > 0) p->side--; break;
        case CK_DOWN: if (p->side < nside - 1) p->side++; break;
        case CK_RIGHT: for (int c = 0; c < 3; c++) if (ck_page_nrows(p, c)) { p->focus = c + 1; break; } break;
        case CK_ACCEPT:
            if (p->side == nside - 1) { p->hide = !p->hide; ck_page_refresh(p); }
            else {
                p->cat = p->side - 1;
                for (int c = 0; c < 3; c++) p->cur[c] = p->scroll[c] = 0;
                ck_page_refresh(p);
            }
            break;
        }
        return;
    }
    int c = p->focus - 1;
    switch (key) {
    case CK_UP: case CK_DOWN: {
        int d = key == CK_UP ? -1 : 1;
        for (int i = p->cur[c] + d; i >= 0 && i < ck_page_nrows(p, c); i += d)
            if (ck_page_is_entry(p, c, i)) { p->cur[c] = i; ck_page_fit(p, c); break; }
        break; }
    case CK_LEFT: {
        int to = 0;
        for (int k = c - 1; k >= 0; k--) if (ck_page_nrows(p, k)) { to = k + 1; break; }
        p->focus = to;
        break; }
    case CK_RIGHT:
        for (int k = c + 1; k < 3; k++) if (ck_page_nrows(p, k)) { p->focus = k + 1; break; }
        break;
    }
}

// Hold-to-accelerate for Up and Down (and any key): the caller ticks it with the direction held now (or -1), and takes that many steps (ck_page_nav) each time. A press steps at once,
// then after CK_REPEAT_DELAY every CK_REPEAT_SLOW seconds, and every CK_REPEAT_FAST once held CK_REPEAT_RAMP.
#define CK_REPEAT_DELAY 0.4
#define CK_REPEAT_SLOW  0.12
#define CK_REPEAT_FAST  0.04
#define CK_REPEAT_RAMP  1.2
typedef struct { int dir; double since, next; } ck_repeat;   // start with dir = -1

static inline int ck_repeat_step(ck_repeat *r, double now, int dir) {
    if (dir < 0) { r->dir = -1; return 0; }
    if (dir != r->dir) { r->dir = dir; r->since = now; r->next = now + CK_REPEAT_DELAY; return 1; }
    int n = 0;
    while (now >= r->next && n < 8) { n++; r->next += (now - r->since) < CK_REPEAT_RAMP ? CK_REPEAT_SLOW : CK_REPEAT_FAST; }
    if (n == 8) r->next = now + CK_REPEAT_FAST;   // a long stall does not queue up steps
    return n;
}

// ---- the tab decisions
// The game draws its own pause menu with four tabs (Collection, Equipment, Items, System) and the host draws Checklist between Items and System. The game stays on Items while the page
// shows. ck_tab_step runs once per frame while the pause menu may be open, with what the host could read (menu_open, the game's current tab) and the pad's new presses
// (edges, CK_PAD_* bits), and answers whether the page is shown, which presses the game still gets (pass) and which the page takes (page).
//   - R on Items enters Checklist and is swallowed (so is an L pressed with it);
//   - on Checklist R is forwarded (the game goes from Items to System, the page goes off) and L leaves the page without reaching the game (which is still on Items);
//   - B is the game's (it closes the menu); every other press goes to the page and never to the game;
//   - the menu closing, or the game being on another tab, hides the page;
//   - when the tab cannot be read (CK_TAB_UNKNOWN) ZR in the pause menu toggles the page, which then takes everything except B until ZR or the menu closes.
typedef enum { CK_TAB_UNKNOWN, CK_TAB_COLLECTION, CK_TAB_EQUIPMENT, CK_TAB_ITEMS, CK_TAB_SYSTEM } ck_gametab;
enum {
    CK_PAD_A = 1u << 0, CK_PAD_B = 1u << 1, CK_PAD_X = 1u << 2, CK_PAD_Y = 1u << 3, CK_PAD_L = 1u << 4, CK_PAD_R = 1u << 5, CK_PAD_ZL = 1u << 6, CK_PAD_ZR = 1u << 7,
    CK_PAD_UP = 1u << 8, CK_PAD_DOWN = 1u << 9, CK_PAD_LEFT = 1u << 10, CK_PAD_RIGHT = 1u << 11, CK_PAD_PLUS = 1u << 12, CK_PAD_MINUS = 1u << 13,
};
typedef struct { int shown; int via_zr; } ck_tab;                 // start zeroed
typedef struct { int show; unsigned pass, page; } ck_tab_out;

static inline ck_tab_out ck_tab_step(ck_tab *t, int menu_open, ck_gametab tab, unsigned edges) {
    ck_tab_out o = { 0, edges, 0 };
    if (!menu_open) { t->shown = t->via_zr = 0; return o; }
    if (t->shown && t->via_zr) {
        if (edges & CK_PAD_ZR) { t->shown = t->via_zr = 0; o.pass = edges & CK_PAD_B; return o; }
        o.show = 1; o.pass = edges & CK_PAD_B; o.page = edges & ~(unsigned)CK_PAD_B;
        return o;
    }
    if (t->shown) {
        if (tab != CK_TAB_ITEMS && tab != CK_TAB_UNKNOWN) { t->shown = 0; return o; }
        if (edges & CK_PAD_R) { t->shown = 0; o.pass = CK_PAD_R; return o; }          // the game moves from Items to System
        if (edges & CK_PAD_L) { t->shown = 0; o.pass = 0; return o; }                 // back to Items: the game is still there
        o.show = 1; o.pass = edges & CK_PAD_B; o.page = edges & ~(unsigned)CK_PAD_B;
        return o;
    }
    if (tab == CK_TAB_ITEMS && (edges & CK_PAD_R)) { t->shown = 1; o.show = 1; o.pass = edges & ~(unsigned)(CK_PAD_R | CK_PAD_L); return o; }
    if (tab == CK_TAB_UNKNOWN && (edges & CK_PAD_ZR)) { t->shown = t->via_zr = 1; o.show = 1; o.pass = edges & ~(unsigned)CK_PAD_ZR; return o; }
    return o;
}
