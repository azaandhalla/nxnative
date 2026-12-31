// The checklist's Mac views (checklist_mac.h), built offscreen without a game, a window or a controller from a synthetic table: the tab bar's five labels and its
// highlight, the page's texts, counts and ticks, the selection styling, Hide collected, and the mouse and scroll actions on the page model, at a small and a TV-sized
// window. DM_CHECKLIST_CAPTURE=<folder> also writes PNGs of both (over a stand-in picture) for review.
#import "../checklist_mac.h"
#include <stdio.h>

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

// (two more untracked ones, 42 and 43, make the category Epsilon, which is untracked as a whole)
// 40 entries: id i, area i/14 (three areas), category i%4 (four), done when i % 3 == 0; then an unreadable one (40, Alpha, Lon Lon Ranch) and an untracked one (41, Beta)
static const char *CAT[4] = { "Alpha", "Beta", "Gamma", "Delta" };
static const char *AREA[3] = { "Hyrule Field", "Kakariko Village", "Lon Lon Ranch" };
static NSString *table_text(void) {
    NSMutableString *s = [NSMutableString stringWithString:@"#scene\tkakariko\tKakariko Village\n"];
    for (int i = 0; i < 40; i++) [s appendFormat:@"e%d\t%s\t%s\tItem %02d\tcollected %d\n", i, AREA[i / 14], CAT[i % 4], i, i];
    [s appendString:@"e40\tLon Lon Ranch\tAlpha\tItem 40\tcollected 40\ne41\tLon Lon Ranch\tBeta\tItem 41\tnone no id\n"
     "e42\tLon Lon Ranch\tEpsilon\tItem 42\tnone no record\ne43\tLon Lon Ranch\tEpsilon\tItem 43\tnone no record\n"];
    return s;
}
static int rd_collected(void *ctx, uint64_t id) { (void)ctx; return id == 40 ? CK_UNKNOWN : id % 3 == 0; }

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

typedef struct { ck_table t; signed char *state; ck_page p; } Model;
static void model(Model *m, int area) {
    NSString *s = table_text();
    char err[128];
    int bad = ck_parse(&m->t, s.UTF8String, strlen(s.UTF8String), err, sizeof err);
    if (bad) { fprintf(stderr, "table: %s\n", err); exit(2); }
    m->state = (signed char *)malloc((size_t)m->t.n);
    ck_reader r = { 0, rd_collected, 0, 0, 0 };
    ck_eval(&m->t, &r, m->state);
    ck_page_init(&m->p, &m->t, m->state, area, 8);
}
static void model_free(Model *m) { ck_page_free(&m->p); ck_free(&m->t); free(m->state); }

int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSRect small = NSMakeRect(0, 0, 1280, 720), tv = NSMakeRect(0, 0, 1920, 1080);

        // ---- the tab bar
        for (NSValue *sz in @[[NSValue valueWithRect:small], [NSValue valueWithRect:tv]]) {
            NSRect r = sz.rectValue;
            NSRect bar = NSMakeRect(0, 0, r.size.width, 64 * r.size.height / 720);
            NSView *tb = ck_tabbar_view(bar, 3, nil);
            [tb layoutSubtreeIfNeeded];
            NSArray<NSString *> *want = @[@"Collection", @"Equipment", @"Items", @"Checklist", @"System"];
            NSMutableArray<NSTextField *> *labels = [NSMutableArray new];
            for (NSView *v in tb.subviews) if ([v isKindOfClass:NSTextField.class]) [labels addObject:(NSTextField *)v];
            CHECK(labels.count == 5, "five tab labels");
            for (NSUInteger i = 0; i < labels.count && i < 5; i++) {
                CHECK([labels[i].stringValue isEqualToString:want[i]], "labels in the game's order with Checklist before System");
                if (i) CHECK(NSMinX(labels[i].frame) >= NSMaxX(labels[i - 1].frame), "labels do not overlap, left to right");
                CHECK(NSContainsRect(tb.bounds, labels[i].frame), "a label is inside the bar");
                CHECK(near(labels[i].textColor, BRASS) == (i == 3), "only the selected label is brass");
            }
            NSView *none = ck_tabbar_view(bar, -1, nil); [none layoutSubtreeIfNeeded];
            int brass = 0; for (NSView *v in none.subviews) if ([v isKindOfClass:NSTextField.class]) brass += near(((NSTextField *)v).textColor, BRASS);
            CHECK(brass == 0, "no selected label when -1");
        }

        // ---- the page at both sizes
        for (NSValue *sz in @[[NSValue valueWithRect:small], [NSValue valueWithRect:tv]]) {
            NSRect r = sz.rectValue;
            Model m; model(&m, 1);   // open on Kakariko Village
            NSMutableArray *icons = [NSMutableArray new];
            for (int c = 0; c < 4; c++) [icons addObject:c < 2 ? (id)icon(NSColor.systemGreenColor) : (id)NSNull.null];
            CkPageView *v = [[CkPageView alloc] initWithFrame:r table:&m.t state:m.state page:&m.p icons:icons font:nil];
            [v layoutSubtreeIfNeeded];
            NSArray<NSString *> *t = texts(v);
            CHECK(has(t, @"Checklist") && has(t, @"14 / 41"), "the overall card: its title and count (14 of 41, the untracked one left out)");
            CHECK(has(t, @"All") && has(t, @"Alpha") && has(t, @"Beta") && has(t, @"Gamma") && has(t, @"Delta") && has(t, @"Hide collected"), "All, every category and Hide collected");
            // Alpha: {0,4,..,36}+40 = 11, done 0,12,24,36 = 4. Beta: {1,..,37} = 10 (41 untracked), done 9,21,33 = 3. Gamma: 10, done 6,18,30 = 3. Delta: 10, done 3,15,27,39 = 4
            CHECK(has(t, @"4 / 11") && has(t, @"3 / 10") && has(t, @"4 / 10"), "the per-category counts");
            CHECK(!has(t, @"3 / 11") && !has(t, @"4 / 12"), "the untracked entry is not counted");
            CHECK(has(t, @"Epsilon") && has(t, @"2") && !has(t, @"0 / 0") && !has(t, @"0 / 2"), "an all-untracked category reads its entry count, not done / total");
            CHECK(has(t, @"Kakariko Village") && has(t, @"5 / 14"), "the opening area's heading with its count (ids 14..27, done 15,18,21,24,27)");
            CHECK(has(t, @"Item 14") && has(t, @"Item 15"), "entries of the opening area");
            CHECK(has(t, @"Kakariko Village · Gamma") && has(t, @"Not collected"), "the top panel: the selected entry's area, category and state");
            NSMutableArray<NSString *> *bad = [NSMutableArray new]; all_inside(v, v, bad);
            CHECK(bad.count == 0, bad.count ? bad.firstObject.UTF8String : "every view is inside the page");
            NSArray<NSView *> *side = views(v, @"sidebar"), *cols = views(v, @"column");
            CHECK(side.count == 1 && cols.count == 3, "a sidebar and three columns");
            if (side.count == 1 && cols.count == 3) {
                NSRect s = in_root(side[0], v);
                CHECK(fabs(s.size.width / r.size.width - 0.21) < 0.02, "the sidebar is about 21 % wide");
                NSRect c0 = in_root(cols[0], v), c1 = in_root(cols[1], v), c2 = in_root(cols[2], v);
                CHECK(NSMaxX(s) <= c0.origin.x && NSMaxX(c0) <= c1.origin.x && NSMaxX(c1) <= c2.origin.x, "sidebar and columns do not overlap, left to right");
                CHECK(fabs(c0.size.width - c1.size.width) < 1 && fabs(c1.size.width - c2.size.width) < 1, "equal columns");
            }
            NSArray<NSView *> *ticks = views(v, @"tick");
            CHECK(ticks.count > 8 && done_ticks(v) > 0 && done_ticks(v) < (int)ticks.count, "ticked and empty boxes");
            NSArray<NSView *> *sel = views(v, @"selected");
            CHECK(sel.count == 1 && near(((CkBox *)sel[0]).fill, 0x5e / 255., 0x47 / 255., 0x29 / 255., 1) && near(((CkBox *)sel[0]).barColor, BRASS), "the cursor row: #5e4729 with a brass left bar");
            CHECK(sel.count == 1 && near(((CkBox *)sel[0]).stroke, 1, 0xf4 / 255., 0xd6 / 255., 1) && fabs(((CkBox *)sel[0]).lineWidth - 3 * r.size.height / 1080) < 0.01, "the cursor outline: cream, 3 px at 1080");
            CHECK(views(v, @"icon").count == 2, "an icon for each category that has one");

            // the mouse: a click on Beta chooses it
            NSView *beta = labelled(v, @"side-row", @"Beta");
            CHECK(beta != nil, "sidebar rows are found");
            if (beta) {
                click_on(v, beta);
                CHECK(m.p.cat == 1 && m.p.focus == 0, "a click on a category chooses it");
                NSArray<NSString *> *t2 = texts(v);
                CHECK(has(t2, @"Item 01") && !has(t2, @"Item 02"), "only the chosen category's entries are listed");
                NSArray<NSView *> *ch = views(v, @"chosen");
                CHECK(ch.count == 1 && near(((CkBox *)ch[0]).fill, 0x65 / 255., 0x4b / 255., 0x26 / 255., 1), "the chosen filter: #654b26");
            }
            // Hide collected: the callback runs and done rows go
            __block int hid = -1;
            v.onHideChanged = ^(BOOL h) { hid = h; };
            NSView *hide = views(v, @"hide-row").firstObject;
            CHECK(hide != nil, "Hide collected row exists");
            if (hide) {
                click_on(v, hide);
                CHECK(hid == 1 && m.p.hide == 1, "a click on Hide collected toggles it and tells the caller");
                CHECK(done_ticks(v) == 0 && views(v, @"tick").count > 0, "no collected entry is listed");
                CHECK(!has(texts(v), @"Item 09") && !has(texts(v), @"Item 21"), "a collected entry is gone");
                click_on(v, views(v, @"hide-row").firstObject);
                CHECK(hid == 0 && m.p.hide == 0, "a second click shows them again");
            }
            NSView *all = labelled(v, @"side-row", @"All");
            if (all) click_on(v, all);
            CHECK(m.p.cat == -1, "All chooses every category");
            // a click on an entry puts the cursor there, in its column
            NSView *row3 = labelled(v, @"row", @"Item 03");
            CHECK(row3 != nil, "entry rows are found");
            if (row3) {
                click_on(v, row3);
                CHECK(m.p.focus == 1 && ck_page_selected(&m.p) == 3, "a click on an entry selects it");
                CHECK(has(texts(v), @"Collected") && has(texts(v), @"Hyrule Field · Delta"), "the top panel follows the cursor");
            }
            // the wheel over a column moves the cursor and scrolls the list
            NSRect c0 = in_root(views(v, @"column")[0], v);
            [v scrollBy:-30 at:NSMakePoint(NSMidX(c0), NSMidY(c0))];
            CHECK(m.p.focus == 1 && m.p.scroll[0] > 0, "the wheel scrolls the column under it");
            CHECK(!has(texts(v), @"Item 00"), "the first row has scrolled out");
            [v scrollBy:30 at:NSMakePoint(NSMidX(c0), NSMidY(c0))];
            CHECK(m.p.scroll[0] == 0, "and back");
            [v key:CK_RIGHT];
            CHECK(m.p.focus == 2, "a key goes to the page model: Right moves to the next column");
            CHECK(m.p.vis >= 6 && m.p.vis <= 14, "the visible rows follow the window");

            const char *dir = getenv("DM_CHECKLIST_CAPTURE");
            if (dir && *dir) {
                Model m2; model(&m2, 1);
                CkPageView *pv = [[CkPageView alloc] initWithFrame:r table:&m2.t state:m2.state page:&m2.p icons:icons font:nil];
                capture(pv, r.size, dir, [NSString stringWithFormat:@"checklist-page-%d.png", (int)r.size.height]);
                Model m3; model(&m3, 0);
                CkPageView *pw = [[CkPageView alloc] initWithFrame:r table:&m3.t state:m3.state page:&m3.p icons:icons font:nil];
                [pw key:CK_LEFT]; [pw key:CK_DOWN]; [pw key:CK_DOWN]; [pw key:CK_ACCEPT]; [pw key:CK_RIGHT];
                capture(pw, r.size, dir, [NSString stringWithFormat:@"checklist-page-beta-%d.png", (int)r.size.height]);
                NSSize bs = NSMakeSize(r.size.width, 64 * r.size.height / 720);
                capture(ck_tabbar_view(NSMakeRect(0, 0, bs.width, bs.height), 3, nil), bs, dir, [NSString stringWithFormat:@"checklist-tabbar-%d.png", (int)r.size.height]);
                model_free(&m2); model_free(&m3);
            }
            model_free(&m);
        }

        // ---- without a font or icons the page still builds (system fallback, text only), with the focus in the sidebar
        { Model m; model(&m, -1);
          CkPageView *v = [[CkPageView alloc] initWithFrame:small table:&m.t state:m.state page:&m.p icons:nil font:nil];
          CHECK(views(v, @"icon").count == 0 && has(texts(v), @"Alpha"), "no icons: text only");
          CHECK(views(v, @"selected").count == 0, "with the focus in the sidebar no entry row is selected");
          model_free(&m); }
    }
    printf("t_checklist_mac: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
