// Collectibles checklist core (an overlay over the game, toggled by the player; Ocarina of Time first, docs: .scratch/oot-checklist/spec.md). Pure and header-only like home_quit.h, so
// tests/t_checklist.c checks it without a game, a window or a controller. Four parts:
//   1. the table (ck_parse): UTF-8 TSV, `#` lines are comments, one row per entry: id, area, category, name, rule. `#scene<TAB>scene name<TAB>area` comments map the game's
//      scene names to an area; `#category<TAB>name` comments give the sidebar's category order. Rules: `collected <u64>` (the id is in the game's collected table), `flag <name>` (a game-data boolean, stored as its MurmurHash3 x86_32 with
//      seed 0), `atleast <name> <n>` (a game-data integer >= n), `any <rule> | <rule> ...` (any of those three) and `none <reason>` (cannot be tracked: shown without a tick,
//      not counted). Areas keep the order of their first row, categories that of their `#category` rows, then of their first row. `#visit<TAB>area<TAB>rule` comments give
//      the rule that says the player has been in an area (Ocarina of Time: the game's own IsVisitLocation flags); an area without one is always listed.
//   2. the state of every entry (ck_eval) and of every area's visit (ck_eval_visits) through a reader the game side fills in (ck_reader: each call answers a value or
//      unknown) and the counts (ck_count).
//   3. the page model (ck_page): three columns, each with its cursor and scroll: the regions the player has been in (and Hide collected, pinned under them), the categories
//      of the highlighted region (All first), and the entries of the highlighted category there; and hold-to-accelerate (ck_repeat).
//   4. the overlay toggle (ck_tab_step): while the page shows every press is the page's, while it is hidden every press is the game's.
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
    ck_rule *visit; unsigned char *has_visit;   // per area: the rule of its #visit row, when it has one
    char *buf;
} ck_table;

static inline void ck_free(ck_table *t) {
    if (!t) return;
    free(t->e); free(t->areas); free(t->cats); free(t->scene_name); free(t->scene_area); free(t->visit); free(t->has_visit); free(t->buf);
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
    char **vis = 0; int nvis = 0, *visline = 0;   // the #visit rows (area, rule) and their line numbers, resolved once the areas are known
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
            } else if (!strncmp(ln, "#visit\t", 7)) {
                char *area = ln + 7, *tab = strchr(area, '\t');
                if (!tab || strchr(tab + 1, '\t') || !*area || !tab[1]) { msg = "visit row needs an area and a rule"; break; }
                *tab = 0;
                char **v = (char **)realloc(vis, (size_t)(nvis + 1) * 2 * sizeof *v);
                if (!v) { msg = "out of memory"; break; }
                vis = v;
                int *vl = (int *)realloc(visline, (size_t)(nvis + 1) * sizeof *vl);
                if (!vl) { msg = "out of memory"; break; }
                visline = vl;
                vis[nvis * 2] = area; vis[nvis * 2 + 1] = tab + 1; visline[nvis] = line; nvis++;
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
    if (!msg && t->nareas) {
        t->visit = (ck_rule *)calloc((size_t)t->nareas, sizeof *t->visit);
        t->has_visit = (unsigned char *)calloc((size_t)t->nareas, 1);
        if (!t->visit || !t->has_visit) msg = "out of memory";
    }
    for (int i = 0; i < nvis && !msg; i++) {
        int a = -1;
        for (int k = 0; k < t->nareas; k++) if (!strcmp(t->areas[k], vis[i * 2])) a = k;
        line = visline[i];
        if (a < 0) { msg = "visit row names an area no entry has"; break; }
        if (t->has_visit[a]) { msg = "second visit row for an area"; break; }
        msg = ck_parse_rule(vis[i * 2 + 1], &t->visit[a]);
        if (!msg && t->visit[a].kind == CK_R_NONE) msg = "a visit rule cannot be none";
        t->has_visit[a] = !msg;
    }
    free((void *)ord); free(vis); free(visline);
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

// Fills visited[0..t->nareas): CK_DONE / CK_NOT / CK_UNKNOWN from the area's #visit rule, CK_NONE for an area without one (always listed)
static inline void ck_eval_visits(const ck_table *t, const ck_reader *r, signed char *visited) {
    for (int a = 0; a < t->nareas; a++) visited[a] = (signed char)(t->has_visit && t->has_visit[a] ? ck_eval_rule(&t->visit[a], r) : CK_NONE);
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
// Three columns: column 0 lists the regions (areas) the player has been in, with "Hide collected" pinned under them as one more row; column 1 the categories of the
// highlighted region ("All" first, then each category with an entry there); column 2 the entries of the highlighted category in that region. Highlighting a row fills the
// columns to its right at once. Hide collected leaves out the collected entries, and with them the categories and regions that have nothing left to show.
// Items are area indexes (column 0), category indexes with -1 for All (column 1) and entry indexes (column 2).
enum { CK_UP, CK_DOWN, CK_LEFT, CK_RIGHT, CK_ACCEPT, CK_BACK, CK_HIDE };   // the page's keys (CK_HIDE toggles Hide collected from any column)

typedef struct {
    const ck_table *t;
    const signed char *state;   // the entries' states (ck_eval), owned by the caller; ck_page_refresh after they change
    const signed char *visited; // the areas' visits (ck_eval_visits), owned by the caller, or NULL to list every area
    int hide;                   // Hide collected
    int focus;                  // the column with the cursor: 0 regions, 1 categories, 2 entries
    int here;                   // the area the player is in (listed even before the game records the visit), -1 when unknown
    int region;                 // the highlighted region, -1 when none is listed
    int cat;                    // the highlighted category of that region, -1 for All
    int cur[3], scroll[3];      // per column: the cursor and the top visible item; cur[0] == n[0] is the Hide collected row
    int vis;                    // items visible in a column (the front end's, at least 2)
    int *col[3]; int n[3];      // the columns' items
} ck_page;

static inline int ck_page_nrows(const ck_page *p, int col) { return p->n[col]; }
static inline int ck_page_item(const ck_page *p, int col, int i) { return p->col[col][i]; }
static inline int ck_page_on_hide(const ck_page *p) { return p->focus == 0 && p->cur[0] == p->n[0]; }

// Whether a category (an index into the table's categories) holds only untracked entries: the views show its entry count instead of "done / total"
static inline int ck_page_cat_untracked(const ck_page *p, int cat) { return ck_count(p->t, p->state, cat, -1).untracked; }

// The counts of an area (-1 all), within a category (-1 all); Hide collected does not change them
static inline ck_counts ck_page_counts(const ck_page *p, int area, int cat) { return ck_count(p->t, p->state, cat, area); }

// Whether the player has been in an area, as far as the page is concerned: listed
static inline int ck_page_visited(const ck_page *p, int area) {
    return area == p->here || !p->visited || p->visited[area] != CK_NOT;   // an unreadable visit lists the area rather than hiding it
}

static inline int ck_page_shows(const ck_page *p, int i) { return !(p->hide && p->state[i] == CK_DONE); }
// How many entries of an area (and category, -1 all) the page shows; out (may be NULL) gets their indexes
static inline int ck_page_entries(const ck_page *p, int area, int cat, int *out) {
    int n = 0;
    if (area < 0) return 0;
    for (int i = 0; i < p->t->n; i++) {
        const ck_entry *e = &p->t->e[i];
        if (e->area == area && (cat < 0 || e->cat == cat) && ck_page_shows(p, i)) { if (out) out[n] = i; n++; }
    }
    return n;
}

static inline void ck_page_fit(ck_page *p, int c) {
    int n = p->n[c], vis = p->vis < 2 ? 2 : p->vis, last = c == 0 ? n : n - 1;   // column 0's last row is Hide collected, drawn pinned below the list
    if (p->cur[c] > last) p->cur[c] = last;
    if (p->cur[c] < 0) p->cur[c] = 0;
    int at = p->cur[c] < n ? p->cur[c] : n - 1;
    if (p->scroll[c] > at) p->scroll[c] = at;
    if (at >= p->scroll[c] + vis) p->scroll[c] = at - vis + 1;
    if (p->scroll[c] > n - vis) p->scroll[c] = n - vis;
    if (p->scroll[c] < 0) p->scroll[c] = 0;
}

// Column 2 from the highlighted region and category
static inline void ck_page_fill_entries(ck_page *p) {
    p->n[2] = p->n[1] ? ck_page_entries(p, p->region, p->cat, p->col[2]) : 0;
    ck_page_fit(p, 2);
}

// Column 1 from the highlighted region: the highlighted category stays when the region has it, else All
static inline void ck_page_fill_cats(ck_page *p) {
    p->n[1] = 0;
    if (p->region >= 0 && ck_page_entries(p, p->region, -1, NULL)) {
        p->col[1][p->n[1]++] = -1;
        for (int c = 0; c < p->t->ncats; c++) if (ck_page_entries(p, p->region, c, NULL)) p->col[1][p->n[1]++] = c;
    }
    int at = 0;
    for (int i = 0; i < p->n[1]; i++) if (p->col[1][i] == p->cat) at = i;
    int old = p->cat;
    p->cur[1] = at; ck_page_fit(p, 1);
    p->cat = p->n[1] ? p->col[1][p->cur[1]] : -1;
    if (p->cat != old) p->cur[2] = p->scroll[2] = 0;
    ck_page_fill_entries(p);
}

// Rebuilds the columns (after the states, the visits, Hide collected or here changed). The highlighted region and category stay while they are listed
static inline void ck_page_refresh(ck_page *p) {
    for (int c = 0; c < 3; c++) {
        int need = c == 0 ? p->t->nareas + 1 : c == 1 ? p->t->ncats + 2 : p->t->n + 1;
        if (!p->col[c]) p->col[c] = (int *)malloc((size_t)need * sizeof(int));
        if (!p->col[c]) { p->n[0] = p->n[1] = p->n[2] = 0; return; }
    }
    if (p->here >= p->t->nareas) p->here = -1;
    int on_hide = p->n[0] && p->cur[0] == p->n[0];
    p->n[0] = 0;
    for (int a = 0; a < p->t->nareas; a++) if (ck_page_visited(p, a) && ck_page_entries(p, a, -1, NULL)) p->col[0][p->n[0]++] = a;
    if (on_hide) p->cur[0] = p->n[0];
    else for (int i = 0; i < p->n[0]; i++) if (p->col[0][i] == p->region) p->cur[0] = i;
    ck_page_fit(p, 0);
    int old = p->region, at = p->cur[0] < p->n[0] ? p->cur[0] : p->n[0] - 1;
    if (!on_hide || old < 0 || !ck_page_entries(p, old, -1, NULL) || !ck_page_visited(p, old)) p->region = at >= 0 ? p->col[0][at] : -1;
    if (p->region != old) { p->cur[1] = p->scroll[1] = p->cur[2] = p->scroll[2] = 0; if (old >= 0) p->focus = 0; }   // the region under the cursor went
    ck_page_fill_cats(p);
    if (p->focus && !p->n[p->focus]) p->focus = p->n[1] && p->focus == 2 ? 1 : 0;
}

// here: the area the player is in (ck_area_from_scenes), -1 when unknown. region, cat: the region and category to highlight (the last opening's), -1 for here (or the
// first region) and All. The page opens in the region column
static inline void ck_page_init(ck_page *p, const ck_table *t, const signed char *state, const signed char *visited, int here, int region, int cat, int vis) {
    memset(p, 0, sizeof *p);
    p->t = t; p->state = state; p->visited = visited; p->vis = vis; p->here = here < t->nareas ? here : -1;
    p->region = p->here >= 0 ? p->here : region; p->cat = cat;
    ck_page_refresh(p);
}

// The player moved to another area while the page shows: it is listed from now on
static inline void ck_page_set_here(ck_page *p, int here) {
    if (here == p->here) return;
    p->here = here;
    ck_page_refresh(p);
}

static inline void ck_page_free(ck_page *p) { for (int c = 0; c < 3; c++) free(p->col[c]); memset(p, 0, sizeof *p); }

// The entry under the cursor (column 2), -1 otherwise
static inline int ck_page_selected(const ck_page *p) { return p->focus == 2 && p->n[2] ? p->col[2][p->cur[2]] : -1; }

// Moves column c's cursor to item i (a click, the wheel, Up and Down) and fills the columns to its right; in column 0, i == n[0] is Hide collected (the highlighted region stays)
static inline void ck_page_pick(ck_page *p, int c, int i) {
    if (i < 0 || (c == 0 ? i > p->n[0] : i >= p->n[c])) return;
    p->cur[c] = i; ck_page_fit(p, c);
    if (c == 0 && p->cur[0] < p->n[0]) {
        int a = p->col[0][p->cur[0]];
        if (a != p->region) { p->region = a; p->cur[1] = p->scroll[1] = p->cur[2] = p->scroll[2] = 0; ck_page_fill_cats(p); }
    } else if (c == 1) {
        int k = p->col[1][p->cur[1]];
        if (k != p->cat) { p->cat = k; p->cur[2] = p->scroll[2] = 0; ck_page_fill_entries(p); }
    }
}

// One key. Returns 0 when the page does not use it: B (CK_BACK) in the region column, which the front end takes as "close"
static inline int ck_page_nav(ck_page *p, int key) {
    int c = p->focus;
    switch (key) {
    case CK_HIDE: p->hide = !p->hide; ck_page_refresh(p); return 1;
    case CK_BACK: if (!c) return 0; p->focus = c - 1; return 1;
    case CK_LEFT: if (c) p->focus = c - 1; return 1;
    case CK_UP: case CK_DOWN: {
        int to = p->cur[c] + (key == CK_UP ? -1 : 1), last = c == 0 ? p->n[0] : p->n[c] - 1;
        if (to >= 0 && to <= last) ck_page_pick(p, c, to);
        return 1; }
    case CK_ACCEPT:
        if (ck_page_on_hide(p)) { p->hide = !p->hide; ck_page_refresh(p); return 1; }
        // fall through
    case CK_RIGHT:
        if (ck_page_on_hide(p)) return 1;
        if (c < 2 && p->n[c + 1]) p->focus = c + 1;
        return 1;
    }
    return 1;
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

// ---- the overlay toggle
// The page is an overlay over the game, shown and hidden by a toggle (the front end's: a DualSense's mute button, the Window menu, DM_CTL `checklist`). While it shows, every
// press is the page's and none reaches the game; while it is hidden the game gets everything. ck_tab_step runs with the pad's new presses (edges, CK_PAD_* bits).
enum {
    CK_PAD_A = 1u << 0, CK_PAD_B = 1u << 1, CK_PAD_X = 1u << 2, CK_PAD_Y = 1u << 3, CK_PAD_L = 1u << 4, CK_PAD_R = 1u << 5, CK_PAD_ZL = 1u << 6, CK_PAD_ZR = 1u << 7,
    CK_PAD_UP = 1u << 8, CK_PAD_DOWN = 1u << 9, CK_PAD_LEFT = 1u << 10, CK_PAD_RIGHT = 1u << 11, CK_PAD_PLUS = 1u << 12, CK_PAD_MINUS = 1u << 13,
};
typedef struct { int shown; } ck_tab;                 // start zeroed
typedef struct { int show; unsigned pass, page; } ck_tab_out;

static inline void ck_tab_set(ck_tab *t, int shown) { t->shown = shown != 0; }
static inline ck_tab_out ck_tab_step(const ck_tab *t, unsigned edges) {
    ck_tab_out o = { t->shown, t->shown ? 0 : edges, t->shown ? edges : 0 };
    return o;
}

// The pause menu's tabs as oot_reader.h reads them (oot_pause, a diagnostic since the page became an overlay)
typedef enum { CK_TAB_UNKNOWN, CK_TAB_COLLECTION, CK_TAB_EQUIPMENT, CK_TAB_ITEMS, CK_TAB_SYSTEM } ck_gametab;
