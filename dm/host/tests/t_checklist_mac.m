// The checklist's Mac view (checklist_mac.h), built offscreen without a game, a window or a controller from a synthetic table: the page's texts, counts and ticks, the
// region / category / entry columns, the regions not yet visited left out, the selection styling, Hide collected, the text centred on the icons and ticks beside it, and the
// mouse and scroll actions on the page model, at a small and a TV-sized window. DM_CHECKLIST_CAPTURE=<folder> also writes PNGs (over a stand-in picture) for review; with
// DM_CHECKLIST_ASSETS=<a packed checklist folder> too, one of Ocarina of Time's table with the packed font and icons.
#import "../checklist_mac.h"
#import <CoreText/CoreText.h>
#include <stdio.h>

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

// (two more untracked ones, 42 and 43, make the category Epsilon, which is untracked as a whole)
// 40 entries: id i, area i/14 (three areas), category i%4 (four), done when i % 3 == 0; then an unreadable one (40, Alpha, Lon Lon Ranch) and an untracked one (41, Beta)
static const char *CAT[4] = { "Alpha", "Beta", "Gamma", "Delta" };
static const char *AREA[3] = { "Hyrule Field", "Kakariko Village", "Lon Lon Ranch" };
// Lon Lon Ranch has a visit rule (flag 0x7), Hyrule Field too (0x8); the reader says only Hyrule Field's is set, so Lon Lon Ranch is left out until the player is there
static NSString *table_text(void) {
    NSMutableString *s = [NSMutableString stringWithString:@"#scene\tkakariko\tKakariko Village\n#visit\tLon Lon Ranch\tflag 0x7\n#visit\tHyrule Field\tflag 0x8\n"];
    for (int i = 0; i < 40; i++) [s appendFormat:@"e%d\t%s\t%s\tItem %02d\tcollected %d\n", i, AREA[i / 14], CAT[i % 4], i, i];
    [s appendString:@"e40\tLon Lon Ranch\tAlpha\tItem 40\tcollected 40\ne41\tLon Lon Ranch\tBeta\tItem 41\tnone no id\n"
     "e42\tLon Lon Ranch\tEpsilon\tItem 42\tnone no record\ne43\tLon Lon Ranch\tEpsilon\tItem 43\tnone no record\n"];
    return s;
}
static int rd_collected(void *ctx, uint64_t id) { (void)ctx; return id == 40 ? CK_UNKNOWN : id % 3 == 0; }
static int rd_bool(void *ctx, uint32_t h) { (void)ctx; return h == 0x8; }

static void collect(NSView *v, NSMutableArray<NSString *> *out) {
    if ([v isKindOfClass:NSTextField.class]) [out addObject:((NSTextField *)v).stringValue];
    for (NSView *s in v.subviews) collect(s, out);
}
static NSArray<NSString *> *texts(NSView *v) { NSMutableArray *a = [NSMutableArray new]; collect(v, a); return a; }
static void find_id(NSView *v, NSString *ident, NSMutableArray<NSView *> *out) {
    if ([v.accessibilityIdentifier isEqualToString:ident]) [out addObject:v];
    for (NSView *s in v.subviews) find_id(s, ident, out);
}
static NSArray<NSView *> *views(NSView *v, NSString *ident) { NSMutableArray *a = [NSMutableArray new]; find_id(v, ident, a); return a; }
static NSView *labelled(NSView *v, NSString *ident, NSString *label) {
    for (NSView *x in views(v, ident)) if ([x.accessibilityLabel isEqualToString:label]) return x;
    return nil;
}
static NSRect in_root(NSView *v, NSView *root) { return [root convertRect:v.bounds fromView:v]; }
static void all_inside(NSView *v, NSView *root, NSMutableArray<NSString *> *bad) {
    for (NSView *s in v.subviews) {
        NSRect r = in_root(s, root);
        if (!NSContainsRect(NSInsetRect(root.bounds, -0.5, -0.5), r)) [bad addObject:[NSString stringWithFormat:@"%@ %@", s.class, NSStringFromRect(r)]];
        all_inside(s, root, bad);
    }
}
static int has(NSArray<NSString *> *t, NSString *s) { return [t containsObject:s]; }
static int near(NSColor *c, double r, double g, double b, double a) {
    NSColor *x = [c colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
    return fabs(x.redComponent - r) < 0.01 && fabs(x.greenComponent - g) < 0.01 && fabs(x.blueComponent - b) < 0.01 && fabs(x.alphaComponent - a) < 0.01;
}
#define BRASS 0xd9 / 255., 0xb6 / 255., 0x77 / 255., 1
static int done_ticks(NSView *v) { int n = 0; for (NSView *t in views(v, @"tick")) n += ((CkTick *)t).state == CK_DONE; return n; }
static void click_on(CkPageView *v, NSView *x) { NSRect r = in_root(x, v); [v clickAt:NSMakePoint(NSMidX(r), NSMidY(r))]; [v layoutSubtreeIfNeeded]; }

// A stand-in for the game's pause background
@interface Backdrop : NSView @end
@implementation Backdrop
- (void)drawRect:(NSRect)r { (void)r; [[[NSGradient alloc] initWithColors:@[ck_color(0.10, 0.16, 0.22, 1), ck_color(0.28, 0.24, 0.16, 1)]] drawInRect:self.bounds angle:-70]; }
@end
static void capture(NSView *overlay, NSSize size, const char *dir, NSString *name) {
    NSWindow *w = [[NSWindow alloc] initWithContentRect:NSMakeRect(-100000, -100000, size.width, size.height) styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
    Backdrop *b = [[Backdrop alloc] initWithFrame:NSMakeRect(0, 0, size.width, size.height)];
    w.contentView = b; overlay.frame = b.bounds; [b addSubview:overlay];
    [b layoutSubtreeIfNeeded]; [b displayIfNeeded];
    NSBitmapImageRep *rep = [b bitmapImageRepForCachingDisplayInRect:b.bounds];
    [b cacheDisplayInRect:b.bounds toBitmapImageRep:rep];
    NSString *path = [NSString stringWithFormat:@"%s/%@", dir, name];
    [[rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:path atomically:YES];
    printf("t_checklist_mac: wrote %s\n", path.UTF8String);
    [overlay removeFromSuperview];
}
static NSImage *icon(NSColor *c) {
    return [NSImage imageWithSize:NSMakeSize(64, 64) flipped:NO drawingHandler:^BOOL(NSRect r) { [c setFill]; [[NSBezierPath bezierPathWithOvalInRect:NSInsetRect(r, 6, 6)] fill]; return YES; }];
}

typedef struct { ck_table t; signed char *state, *visited; ck_page p; } Model;
static void model_of(Model *m, const char *text, ck_reader r, int area) {
    char err[128];
    int bad = ck_parse(&m->t, text, strlen(text), err, sizeof err);
    if (bad) { fprintf(stderr, "table: %s\n", err); exit(2); }
    m->state = (signed char *)malloc((size_t)m->t.n); m->visited = (signed char *)malloc((size_t)m->t.nareas);
    ck_eval(&m->t, &r, m->state); ck_eval_visits(&m->t, &r, m->visited);
    ck_page_init(&m->p, &m->t, m->state, m->visited, area, -1, -1, 8);
}
static void model(Model *m, int area) { ck_reader r = { 0, rd_collected, rd_bool, 0, 0 }; model_of(m, table_text().UTF8String, r, area); }
static void model_free(Model *m) { ck_page_free(&m->p); ck_free(&m->t); free(m->state); free(m->visited); }

// Every one-line label that sits beside a tick box, an icon or the here dot has its capitals centred on it (within 1.5 px): the misalignment of the packed font's text
static void markers(NSView *v, NSView *root, NSMutableArray<NSValue *> *out) {
    for (NSView *s in v.subviews) {
        NSString *i = s.accessibilityIdentifier;
        if ([i isEqualToString:@"tick"] || [i isEqualToString:@"hide-tick"] || [i isEqualToString:@"icon"] || [i isEqualToString:@"row-icon"] || [i isEqualToString:@"here-mark"])
            [out addObject:[NSValue valueWithRect:in_root(s, root)]];
        markers(s, root, out);
    }
}
static void labels(NSView *v, NSMutableArray<NSTextField *> *out) { for (NSView *s in v.subviews) { if ([s isKindOfClass:NSTextField.class]) [out addObject:(NSTextField *)s]; labels(s, out); } }
static int misaligned(NSView *root, NSMutableString *why) {
    NSMutableArray<NSValue *> *mk = [NSMutableArray new]; markers(root, root, mk);
    NSMutableArray<NSTextField *> *ls = [NSMutableArray new]; labels(root, ls);
    int bad = 0, seen = 0;
    for (NSTextField *l in ls) {
        NSRect f = in_root(l, root);
        CGFloat caps = l.font.capHeight, mid = f.origin.y + l.firstBaselineOffsetFromTop - caps / 2;
        for (NSValue *m in mk) {
            NSRect r = m.rectValue;
            if (NSMidY(r) < f.origin.y || NSMidY(r) > NSMaxY(f) || r.origin.x > f.origin.x || f.origin.x - NSMaxX(r) > 60) continue;   // a marker just left of the label, in its line
            seen++;
            if (fabs(mid - NSMidY(r)) > 1.5) { bad++; [why appendFormat:@"%@: caps at %.1f, marker at %.1f; ", l.stringValue, mid, NSMidY(r)]; }
        }
    }
    return seen ? bad : -1;
}

int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSRect small = NSMakeRect(0, 0, 1280, 720), tv = NSMakeRect(0, 0, 1920, 1080);
        NSFont *cetra = nil; NSArray *realIcons = nil; NSString *assets = getenv("DM_CHECKLIST_ASSETS") ? @(getenv("DM_CHECKLIST_ASSETS")) : nil;
        if (assets.length) {
            NSURL *u = [NSURL fileURLWithPath:[assets stringByAppendingPathComponent:@"font.otf"]];
            NSArray *ds = CFBridgingRelease(CTFontManagerCreateFontDescriptorsFromURL((__bridge CFURLRef)u));
            if (ds.count) cetra = CFBridgingRelease(CTFontCreateWithFontDescriptor((__bridge CTFontDescriptorRef)ds[0], 20, NULL));
        }

        // ---- the page at both sizes, with the system font and with the packed one
        for (NSValue *sz in @[[NSValue valueWithRect:small], [NSValue valueWithRect:tv]]) {
            NSRect r = sz.rectValue;
            Model m; model(&m, 1);   // the player is in Kakariko Village
            NSMutableArray *icons = [NSMutableArray new];
            for (int c = 0; c < 4; c++) [icons addObject:c < 2 ? (id)icon(NSColor.systemGreenColor) : (id)NSNull.null];
            CkPageView *v = [[CkPageView alloc] initWithFrame:r table:&m.t state:m.state page:&m.p icons:icons font:nil];
            [v layoutSubtreeIfNeeded];
            NSArray<NSString *> *t = texts(v);
            CHECK(has(t, @"REGIONS") && has(t, @"CATEGORIES") && has(t, @"ITEMS"), "the three column captions");
            CHECK(has(t, @"Checklist") && has(t, @"14 / 41"), "the region column's heading: the overall count (14 of 41, the untracked one left out)");
            CHECK(labelled(v, @"region", @"Kakariko Village") && labelled(v, @"region", @"Hyrule Field"), "the regions visited and the one the player is in");
            CHECK(!labelled(v, @"region", @"Lon Lon Ranch"), "a region the game has not recorded a visit to is left out");
            CHECK(views(v, @"here-mark").count == 1, "a dot marks the region the player is in");
            CHECK(m.p.focus == 0 && m.p.region == 1, "the page opens in the region column on the region the player is in");
            CHECK(has(t, @"Kakariko Village") && has(t, @"5 / 14"), "the highlighted region's heading over its categories (ids 14..27, done 15,18,21,24,27)");
            CHECK(labelled(v, @"category", @"All") && labelled(v, @"category", @"Alpha") && labelled(v, @"category", @"Delta"), "All and the region's categories");
            CHECK(has(t, @"Item 14") && has(t, @"Item 15") && !has(t, @"Item 00"), "the region's entries");
            CHECK(has(t, @"You are here") && has(t, @"5 of 14 collected"), "the top panel: the highlighted region, its count, and that the player is there");
            CHECK(has(t, @"Hide collected"), "Hide collected");
            NSMutableArray<NSString *> *bad = [NSMutableArray new]; all_inside(v, v, bad);
            CHECK(bad.count == 0, bad.count ? bad.firstObject.UTF8String : "every view is inside the page");
            NSArray<NSView *> *cols = views(v, @"column");
            CHECK(cols.count == 3, "three columns");
            if (cols.count == 3) {
                NSRect c0 = in_root(cols[0], v), c1 = in_root(cols[1], v), c2 = in_root(cols[2], v);
                CHECK(NSMaxX(c0) <= c1.origin.x && NSMaxX(c1) <= c2.origin.x, "the columns do not overlap, left to right");
                CHECK(fabs(c0.size.width - c1.size.width) < 1 && c2.size.width > c1.size.width, "regions and categories alike, the entries wider");
                NSRect h = in_root(views(v, @"hide-row").firstObject, v);
                CHECK(NSContainsRect(c0, h) && NSMaxY(c0) - NSMaxY(h) < 20 * r.size.height / 1080, "Hide collected is pinned at the bottom of the region column");
            }
            NSArray<NSView *> *ticks = views(v, @"tick");
            CHECK(ticks.count > 8 && done_ticks(v) > 0 && done_ticks(v) < (int)ticks.count, "ticked and empty boxes");
            NSArray<NSView *> *sel = views(v, @"selected");
            CHECK(sel.count == 1 && near(((CkBox *)sel[0]).fill, 0x5e / 255., 0x47 / 255., 0x29 / 255., 1) && near(((CkBox *)sel[0]).barColor, BRASS), "the cursor row: #5e4729 with a brass left bar");
            CHECK(sel.count == 1 && near(((CkBox *)sel[0]).stroke, 1, 0xf4 / 255., 0xd6 / 255., 1) && fabs(((CkBox *)sel[0]).lineWidth - 3 * r.size.height / 1080) < 0.01, "the cursor outline: cream, 3 px at 1080");
            NSArray<NSView *> *ch = views(v, @"chosen");
            CHECK(ch.count == 1 && near(((CkBox *)ch[0]).fill, 0x65 / 255., 0x4b / 255., 0x26 / 255., 1), "the highlighted category (All) is filled #654b26 while the cursor is on the regions");
            CHECK(views(v, @"icon").count == 2 && views(v, @"row-icon").count > 0, "an icon for each category that has one, in the categories and beside All's entries");
            NSMutableString *why = [NSMutableString new];
            int mis = misaligned(v, why);
            CHECK(mis == 0, mis < 0 ? "labels beside markers are found" : why.UTF8String);
            for (NSFont *f in cetra ? @[cetra] : @[]) {
                CkPageView *cv = [[CkPageView alloc] initWithFrame:r table:&m.t state:m.state page:&m.p icons:icons font:f];
                NSMutableString *w2 = [NSMutableString new];
                CHECK(misaligned(cv, w2) == 0, w2.length ? w2.UTF8String : "the packed font's labels are centred on their markers too");
            }

            // the keys: Right to the categories, Down to Alpha, Right to its entries
            [v key:CK_RIGHT];
            CHECK(m.p.focus == 1 && views(v, @"chosen").count == 1, "Right moves to the categories; the region stays filled");
            [v key:CK_DOWN];
            CHECK(m.p.cat == 0 && has(texts(v), @"Item 16") && !has(texts(v), @"Item 15"), "Down highlights Alpha and the entries follow (16, 20, 24)");
            CHECK(has(texts(v), @"Alpha") && has(texts(v), @"1 of 3 collected · Kakariko Village"), "the top panel names the category in its region");
            [v key:CK_RIGHT];
            CHECK(m.p.focus == 2 && ck_page_selected(&m.p) == 16, "Right enters the entries");
            CHECK(has(texts(v), @"Item 16") && has(texts(v), @"Kakariko Village · Alpha") && has(texts(v), @"Not collected"), "the top panel follows the cursor");
            CHECK(views(v, @"row-icon").count == 0, "a category's entries need no icon");
            CHECK([v key:CK_BACK] && m.p.focus == 1, "B goes back a column");
            [v key:CK_LEFT];

            // the mouse: a click on a region highlights it, on a category too, on an entry puts the cursor there
            NSView *hf = labelled(v, @"region", @"Hyrule Field");
            if (hf) {
                click_on(v, hf);
                CHECK(m.p.focus == 0 && m.p.region == 0, "a click on a region highlights it");
                CHECK(has(texts(v), @"Item 00") && !has(texts(v), @"Item 14"), "its categories and entries follow (Alpha stays: it has Alpha)");
            }
            NSView *gamma = labelled(v, @"category", @"Gamma");
            if (gamma) { click_on(v, gamma); CHECK(m.p.focus == 1 && m.p.cat == 2 && has(texts(v), @"Item 02"), "a click on a category highlights it"); }
            NSView *row = labelled(v, @"row", @"Item 06");
            CHECK(row != nil, "entry rows are found");
            if (row) { click_on(v, row); CHECK(m.p.focus == 2 && ck_page_selected(&m.p) == 6 && has(texts(v), @"Collected"), "a click on an entry selects it"); }

            // Hide collected: the callback runs and done rows go
            __block int hid = -1;
            v.onHideChanged = ^(BOOL h) { hid = h; };
            NSView *hide = views(v, @"hide-row").firstObject;
            if (hide) {
                click_on(v, hide);
                CHECK(hid == 1 && m.p.hide == 1 && ck_page_on_hide(&m.p), "a click on Hide collected toggles it and tells the caller");
                CHECK(done_ticks(v) == 0 && views(v, @"tick").count > 0, "no collected entry is listed");
                CHECK(has(texts(v), @"On: collected entries are hidden"), "the top panel says so");
                [v key:CK_HIDE];
                CHECK(hid == 0 && m.p.hide == 0, "X toggles it back");
            }
            // the wheel over the entries moves the cursor there and scrolls the list
            [v key:CK_UP];
            NSView *allc = labelled(v, @"category", @"All");
            if (allc) click_on(v, allc);
            NSRect c2 = in_root(views(v, @"column")[2], v);
            [v scrollBy:-30 at:NSMakePoint(NSMidX(c2), NSMidY(c2))];
            CHECK(m.p.focus == 2 && m.p.scroll[2] > 0, "the wheel scrolls the column under it");
            CHECK(!has(texts(v), @"Item 00"), "the first row has scrolled out");
            [v scrollBy:30 at:NSMakePoint(NSMidX(c2), NSMidY(c2))];
            CHECK(m.p.scroll[2] == 0, "and back");
            NSRect c0 = in_root(views(v, @"column")[0], v);
            [v scrollBy:-30 at:NSMakePoint(NSMidX(c0), NSMidY(c0))];
            CHECK(m.p.focus == 0 && !ck_page_on_hide(&m.p), "the wheel stops on the last region, above Hide collected");
            CHECK(m.p.vis >= 6 && m.p.vis <= 14, "the visible rows follow the window");
            CHECK(![v key:CK_BACK], "B in the region column is not the page's: the caller closes the overlay");

            const char *dir = getenv("DM_CHECKLIST_CAPTURE");
            if (dir && *dir) {
                Model m2; model(&m2, 1);
                CkPageView *pv = [[CkPageView alloc] initWithFrame:r table:&m2.t state:m2.state page:&m2.p icons:icons font:cetra];
                capture(pv, r.size, dir, [NSString stringWithFormat:@"checklist-page-%d.png", (int)r.size.height]);
                Model m3; model(&m3, 0);
                CkPageView *pw = [[CkPageView alloc] initWithFrame:r table:&m3.t state:m3.state page:&m3.p icons:icons font:cetra];
                [pw key:CK_RIGHT]; [pw key:CK_DOWN]; [pw key:CK_DOWN]; [pw key:CK_RIGHT];
                capture(pw, r.size, dir, [NSString stringWithFormat:@"checklist-page-beta-%d.png", (int)r.size.height]);
                model_free(&m2); model_free(&m3);
            }
            model_free(&m);
        }

        // ---- without a font or icons the page still builds (system fallback, text only); with nothing visited and here unknown the region column says how to fill it
        { Model m;
          ck_reader r = { 0, rd_collected, 0, 0, 0 };   // the visits unreadable: every region listed
          model_of(&m, table_text().UTF8String, r, -1);
          CkPageView *v = [[CkPageView alloc] initWithFrame:small table:&m.t state:m.state page:&m.p icons:nil font:nil];
          CHECK(views(v, @"icon").count == 0 && labelled(v, @"category", @"Alpha"), "no icons: text only");
          CHECK(labelled(v, @"region", @"Lon Lon Ranch") != nil, "an unreadable visit lists the region");
          model_free(&m);
          const char *none = "#visit\tA\tflag 0x9\ne1\tA\tC\tOne\tcollected 1\n";
          model_of(&m, none, r, -1);
          v = [[CkPageView alloc] initWithFrame:small table:&m.t state:m.state page:&m.p icons:nil font:nil];
          ck_reader rv = { 0, rd_collected, rd_bool, 0, 0 };
          ck_eval_visits(&m.t, &rv, m.visited); [v reload];
          CHECK(ck_page_nrows(&m.p, 0) == 0 && has(texts(v), @"Walk into a region to list it"), "nothing visited: an empty region column says how to fill it");
          model_free(&m); }

        // ---- Ocarina of Time's own table with the packed font and icons, for review
        const char *dir = getenv("DM_CHECKLIST_CAPTURE");
        if (dir && *dir && assets.length) {
            NSString *tsv = [NSString stringWithContentsOfFile:@"../../games/0400486024DEC000/checklist.tsv" encoding:NSUTF8StringEncoding error:nil];
            NSString *itsv = [NSString stringWithContentsOfFile:[assets stringByAppendingPathComponent:@"icons.tsv"] encoding:NSUTF8StringEncoding error:nil];
            if (tsv && itsv) {
                Model m;
                ck_reader r = { 0, rd_collected, rd_bool, 0, 0 };
                model_of(&m, tsv.UTF8String, r, -1);
                for (int a = 0; a < m.t.nareas; a++) m.visited[a] = a % 3 ? CK_DONE : CK_NOT;   // two regions in three visited
                NSMutableDictionary *byCat = [NSMutableDictionary new];
                for (NSString *l in [itsv componentsSeparatedByString:@"\n"]) {
                    NSArray *f = [l componentsSeparatedByString:@"\t"];
                    if (f.count < 3 || [f[0] hasPrefix:@"#"]) continue;
                    NSImage *im = [[NSImage alloc] initWithContentsOfFile:[assets stringByAppendingPathComponent:f[2]]];
                    if (im) byCat[f[0]] = im;
                }
                NSMutableArray *ic = [NSMutableArray new];
                for (int c = 0; c < m.t.ncats; c++) [ic addObject:byCat[@(m.t.cats[c])] ?: (id)NSNull.null];
                realIcons = ic;
                for (NSValue *sz in @[[NSValue valueWithRect:small], [NSValue valueWithRect:tv]]) {
                    NSRect rr = sz.rectValue;
                    ck_page_free(&m.p); ck_page_init(&m.p, &m.t, m.state, m.visited, 4, -1, -1, 8);
                    CkPageView *pv = [[CkPageView alloc] initWithFrame:rr table:&m.t state:m.state page:&m.p icons:realIcons font:cetra];
                    capture(pv, rr.size, dir, [NSString stringWithFormat:@"checklist-oot-regions-%d.png", (int)rr.size.height]);
                    [pv key:CK_RIGHT]; [pv key:CK_DOWN];
                    capture(pv, rr.size, dir, [NSString stringWithFormat:@"checklist-oot-category-%d.png", (int)rr.size.height]);
                    [pv key:CK_RIGHT];
                    capture(pv, rr.size, dir, [NSString stringWithFormat:@"checklist-oot-items-%d.png", (int)rr.size.height]);
                    [pv key:CK_LEFT]; [pv key:CK_LEFT]; for (int i = 0; i < 40; i++) [pv key:CK_DOWN];
                    capture(pv, rr.size, dir, [NSString stringWithFormat:@"checklist-oot-hide-%d.png", (int)rr.size.height]);
                }
                model_free(&m);
            }
        }
    }
    printf("t_checklist_mac: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
