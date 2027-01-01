// The Mac front end of the collectibles checklist (Ocarina of Time 1.1.1; .scratch/oot-checklist/spec.md). It ties the pure parts together:
//   checklist.h (table, rules, page model, toggle), checklist_input.h (what the game still gets of a press), checklist_mac.h (the view), oot_reader.h (the game's memory),
//   ds5_buttons_mac.h (a DualSense's mute button).
// What it does, all on the Mac and only for a profile with DM_CHECKLIST_DIR/checklist.tsv on the 1.1.1 build (otherwise it stays off, one log line; DM_CHECKLIST=0 turns it off):
//   - loads the table, the category icons and the UI font from DM_CHECKLIST_DIR (made at pack time, dm/tools/oot_checklist_assets.py);
//   - shows the page as an overlay over the game, in play or in a menu, toggled by a DualSense's mute button, the Window menu's Checklist item (Cmd-Shift-L) or the DM_CTL
//     line `checklist`; B (Circle with "Buttons by letter") goes back a column, and closes it from the region column; X toggles Hide collected;
//   - lists only the regions the player has been in (the table's #visit rules: the game's own IsVisitLocation flags, so per save file) and the one the player is in;
//   - gates player 1's keyboard, controller and scripted keys (dm_input_set_filter) through ck_gate: while the page shows no press and no stick reaches the game;
//   - reads the game's memory when the page opens and about 4 times a second while it shows (the states, the visits and the area the player is in), never while it is hidden;
//   - keeps the highlighted region and category from one opening to the next (the region the player is in comes first), and Hide collected in the user defaults (per game: checklist.hide.<title ID>);
//   - the DM_CTL line `windowshot <path>` saves the game's picture with the overlay on top as a PNG.
// The game keeps running under the overlay.
#import <Cocoa/Cocoa.h>
#import <CoreText/CoreText.h>
#include <os/lock.h>
#include <mach/mach.h>
#include <stdatomic.h>
#include <sys/stat.h>
#include <unistd.h>
#include "dm.h"
#include "dm_input.h"
#include "game_profile.h"
#include "checklist_mac.h"
#include "checklist_input.h"
#include "oot_reader.h"
#include "ds5_buttons_mac.h"

void dm_gfx_shot_at(long k, const char *path);

// ---- the overlay container: lets every click outside its views through to the game
@interface CkRoot : NSView
@property (copy) void (^onLayout)(NSSize);
@end
@implementation CkRoot
- (BOOL)isFlipped { return YES; }
- (NSView *)hitTest:(NSPoint)p { NSView *h = [super hitTest:p]; return h == self ? nil : h; }
- (void)layout { [super layout]; if (self.onLayout) self.onLayout(self.bounds.size); }
@end

static struct {
    int state;                 // 0 not tried, 1 on, -1 off for good
    NSWindow *win;
    CkRoot *root;
    CkPageView *view;
    NSTimer *timer;
    NSFont *font; NSArray *icons;
    ck_table t; signed char *st, *vis; ck_page p;
    oot_reader rd; ck_reader rdr;
    int hide;
    ck_repeat rep;
    double polled;
    int cat, region;           // the page's highlighted category and region, kept between openings
} C = { .cat = -1, .region = -1 };

static os_unfair_lock g_lock = OS_UNFAIR_LOCK_INIT;   // guards g_tab and g_src (the filter runs on the input threads)
static ck_tab g_tab; static ck_src g_src[3];   // sources: 0 keyboard, 1 controller, 2 scripted keys (DM_KEYS, DM_CTL)
static _Atomic int g_shown;                            // whether the page view is up (the last tick's)
static _Atomic unsigned g_held;                        // the page's direction buttons held (CK_PAD_UP..RIGHT)
static _Atomic int g_accept, g_back, g_hidekey;        // A, B and X presses the page took since the last tick

static void ck_front_set(int on, const char *why);
void ck_front_toggle(void);

static int vm_rd(void *ctx, uint64_t a, void *out, size_t n) {
    (void)ctx; vm_size_t got = 0;
    return a >= 0x1000 && vm_read_overwrite(mach_task_self(), (vm_address_t)a, n, (vm_address_t)out, &got) == KERN_SUCCESS && got == n;
}

// DM_BTN_* (NpadButton bits) <-> CK_PAD_*
static const struct { uint64_t dm; unsigned ck; } k_map[] = {
    { DM_BTN_A, CK_PAD_A }, { DM_BTN_B, CK_PAD_B }, { DM_BTN_X, CK_PAD_X }, { DM_BTN_Y, CK_PAD_Y }, { DM_BTN_L, CK_PAD_L }, { DM_BTN_R, CK_PAD_R },
    { DM_BTN_ZL, CK_PAD_ZL }, { DM_BTN_ZR, CK_PAD_ZR }, { DM_BTN_UP, CK_PAD_UP }, { DM_BTN_DOWN, CK_PAD_DOWN }, { DM_BTN_LEFT, CK_PAD_LEFT }, { DM_BTN_RIGHT, CK_PAD_RIGHT },
    { DM_BTN_PLUS, CK_PAD_PLUS }, { DM_BTN_MINUS, CK_PAD_MINUS },
};
#define NMAP (sizeof k_map / sizeof k_map[0])

static uint64_t front_filter(int src, uint64_t b, int32_t axes[4]) {
    if (C.state != 1 || src < 0 || src > 2) return b;
    unsigned raw = 0; uint64_t mapped = 0;
    for (size_t i = 0; i < NMAP; i++) { mapped |= k_map[i].dm; if (b & k_map[i].dm) raw |= k_map[i].ck; }
    unsigned buttons_only = raw;
    int shown = atomic_load(&g_shown);
    if (shown) {   // the left stick moves the page's cursor too
        const int32_t t = DM_STICK_MAX / 2;
        if (axes[1] > t) raw |= CK_PAD_UP; else if (axes[1] < -t) raw |= CK_PAD_DOWN;
        if (axes[0] > t) raw |= CK_PAD_RIGHT; else if (axes[0] < -t) raw |= CK_PAD_LEFT;
    }
    ck_tab_out o;
    os_unfair_lock_lock(&g_lock);
    unsigned game = ck_gate(&g_tab, &g_src[src], raw, &o);
    os_unfair_lock_unlock(&g_lock);
    if (o.show) {
        atomic_store(&g_held, raw & (CK_PAD_UP | CK_PAD_DOWN | CK_PAD_LEFT | CK_PAD_RIGHT));
        if (o.page & CK_PAD_A) atomic_fetch_add(&g_accept, 1);
        if (o.page & CK_PAD_B) atomic_fetch_add(&g_back, 1);
        if (o.page & CK_PAD_X) atomic_fetch_add(&g_hidekey, 1);
        axes[0] = axes[1] = axes[2] = axes[3] = 0;
    } else if (shown) atomic_store(&g_held, 0);
    game &= buttons_only;
    uint64_t out = b & ~mapped;
    for (size_t i = 0; i < NMAP; i++) if (game & k_map[i].ck) out |= k_map[i].dm;
    return out;
}

// ---- loading
static NSString *ck_dir(void) { const char *d = getenv("DM_CHECKLIST_DIR"); return d && *d ? @(d) : nil; }

static NSFont *load_font(NSString *dir) {
    NSURL *u = [NSURL fileURLWithPath:[dir stringByAppendingPathComponent:@"font.otf"]];
    NSArray *ds = CFBridgingRelease(CTFontManagerCreateFontDescriptorsFromURL((__bridge CFURLRef)u));
    if (!ds.count) return nil;
    return CFBridgingRelease(CTFontCreateWithFontDescriptor((__bridge CTFontDescriptorRef)ds[0], 20, NULL));
}
static NSArray *load_icons(NSString *dir, const ck_table *t) {
    NSString *tsv = [NSString stringWithContentsOfFile:[dir stringByAppendingPathComponent:@"icons/icons.tsv"] encoding:NSUTF8StringEncoding error:nil]
                 ?: [NSString stringWithContentsOfFile:[dir stringByAppendingPathComponent:@"icons.tsv"] encoding:NSUTF8StringEncoding error:nil];
    NSMutableDictionary *byCat = [NSMutableDictionary new];
    for (NSString *l in [tsv componentsSeparatedByString:@"\n"]) {
        NSArray *f = [l componentsSeparatedByString:@"\t"];
        if (f.count < 3 || ![f[2] length]) continue;
        NSImage *im = [[NSImage alloc] initWithContentsOfFile:[dir stringByAppendingPathComponent:f[2]]];
        if (im) byCat[f[0]] = im;
    }
    NSMutableArray *a = [NSMutableArray new];
    for (int i = 0; i < t->ncats; i++) [a addObject:byCat[@(t->cats[i])] ?: (id)NSNull.null];
    return a;
}

static NSString *hide_key(void) { return [NSString stringWithFormat:@"checklist.hide.%s", DM_GAME_APP_TITLE_ID]; }

// The reader and the table, once the main module is there. Returns 1 when on
static int ck_try_start(void) {
    if (C.state) return C.state == 1;
    module_t *m = NULL; for (int i = 0; i < g_nmod; i++) if (!strcmp(g_mod[i].name, "main")) m = &g_mod[i];
    if (!m) return 0;
    C.state = -1;
    NSString *dir = ck_dir();
    NSString *txt = dir ? [NSString stringWithContentsOfFile:[dir stringByAppendingPathComponent:@"checklist.tsv"] encoding:NSUTF8StringEncoding error:nil] : nil;
    if (!txt) return 0;   // a profile without a checklist: nothing to say
    char why[256], err[160];
    if (!oot_open(&C.rd, vm_rd, NULL, (uint64_t)(uintptr_t)m->base, m->text_end, m->build_id, why, sizeof why)) { LOG("%s", why); return 0; }
    const char *u = txt.UTF8String;
    if (ck_parse(&C.t, u, strlen(u), err, sizeof err)) { LOG("[RED] checklist: off, the table does not parse: %s", err); return 0; }
    C.st = (signed char *)calloc((size_t)C.t.n + 1, 1);
    C.vis = (signed char *)calloc((size_t)C.t.nareas + 1, 1);
    C.rdr = oot_reader_of(&C.rd);
    C.font = load_font(dir); C.icons = load_icons(dir, &C.t);
    C.hide = [NSUserDefaults.standardUserDefaults boolForKey:hide_key()];
    LOG("%s; %d entries, %d categories, font %s", why, C.t.n, C.t.ncats, C.font ? "loaded" : "missing (system font)");
    C.state = 1;
    return 1;
}

// ---- the view
static void page_open(void) {
    ck_eval(&C.t, &C.rdr, C.st);
    ck_eval_visits(&C.t, &C.rdr, C.vis);
    int area = ck_area_from_scenes(&C.t, &C.rdr);
    ck_page_free(&C.p);
    ck_page_init(&C.p, &C.t, C.st, C.vis, area, C.region, C.cat < C.t.ncats ? C.cat : -1, 8);
    C.p.hide = C.hide;
    ck_page_refresh(&C.p);
    C.view = [[CkPageView alloc] initWithFrame:C.root.bounds table:&C.t state:C.st page:&C.p icons:C.icons font:C.font];
    C.view.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    C.view.onHideChanged = ^(BOOL h) { C.hide = h; [NSUserDefaults.standardUserDefaults setBool:h forKey:hide_key()]; };
    [C.view reload];
    [C.root addSubview:C.view];
    C.polled = CACurrentMediaTime(); C.rep.dir = -1;
    int idn = 0, idp = 0;   // `collected` rules whose id the game's table has
    for (int i = 0; i < C.t.n; i++) {
        const ck_rule *ru = &C.t.e[i].rule;
        int na = ru->kind == CK_R_ANY ? ru->nalt : 1;
        for (int k = 0; k < na; k++) {
            const ck_atom *at = ru->kind == CK_R_ANY ? &ru->alt[k] : NULL;
            uint64_t id = at ? (at->kind == CK_R_COLLECTED ? at->id : 0) : (ru->kind == CK_R_COLLECTED ? ru->id : 0);
            if (id) { idn++; int pr = oot_id_present(&C.rd, id); idp += pr == 1; }
        }
    }
    LOG("checklist: %d of the %d `collected` ids have an entry in the game's table", idp, idn);
    int nv = 0, nvr = 0, nvu = 0;
    for (int a = 0; a < C.t.nareas; a++) { nvr += C.vis[a] != CK_NONE; nv += C.vis[a] == CK_DONE; nvu += C.vis[a] == CK_UNKNOWN; }
    LOG("checklist: %d of the %d regions with a visit rule visited (%d unreadable); %d regions listed", nv, nvr, nvu, ck_page_nrows(&C.p, 0));
    oot_census cs; ck_counts all = ck_count(&C.t, C.st, -1, -1); int unk = 0; for (int i = 0; i < C.t.n; i++) unk += C.st[i] == CK_UNKNOWN;
    if (oot_table_census(&C.rd, &cs)) LOG("checklist: page shown (area %s): %d / %d ticked (%d unknown); the game's table holds %u entries, %u collected (%u non-zero), first collected id %llu; entries with a non-zero byte at +8..+15: %u %u %u %u %u %u %u %u", area >= 0 ? C.t.areas[area] : "none known", all.done, all.total, unk, cs.n, cs.collected, cs.nonzero, (unsigned long long)cs.first_collected, cs.nz[0], cs.nz[1], cs.nz[2], cs.nz[3], cs.nz[4], cs.nz[5], cs.nz[6], cs.nz[7]);
    else LOG("checklist: page shown (area %s): %d / %d ticked (%d unknown); the game's table is unreadable", area >= 0 ? C.t.areas[area] : "none known", all.done, all.total, unk);
}
static void page_close(void) {
    C.cat = C.p.cat; C.region = C.p.region;
    [C.view removeFromSuperview]; C.view = nil;
    atomic_store(&g_held, 0);
    LOG("checklist: page hidden");
}
// ---- once a frame, on the main thread
static void tick(void) {
    if (!ck_try_start()) { if (C.state == -1) { [C.timer invalidate]; C.timer = nil; dm_input_set_filter(NULL); } return; }
    os_unfair_lock_lock(&g_lock);
    int shown = g_tab.shown;
    os_unfair_lock_unlock(&g_lock);
    if (shown != atomic_load(&g_shown)) {
        if (shown) page_open(); else page_close();
        atomic_store(&g_shown, shown);
        atomic_store(&g_accept, 0); atomic_store(&g_back, 0); atomic_store(&g_hidekey, 0);
    }
    if (!shown) return;
    double now = CACurrentMediaTime();
    unsigned held = atomic_load(&g_held);
    int dir = held & CK_PAD_UP ? CK_UP : held & CK_PAD_DOWN ? CK_DOWN : held & CK_PAD_LEFT ? CK_LEFT : held & CK_PAD_RIGHT ? CK_RIGHT : -1;
    for (int n = ck_repeat_step(&C.rep, now, dir); n > 0; n--) [C.view key:dir];
    for (int a = atomic_exchange(&g_accept, 0); a > 0; a--) [C.view key:CK_ACCEPT];
    for (int x = atomic_exchange(&g_hidekey, 0); x > 0; x--) [C.view key:CK_HIDE];
    for (int b = atomic_exchange(&g_back, 0); b > 0; b--)
        if (![C.view key:CK_BACK]) { ck_front_set(0, "B"); return; }
    if (now - C.polled >= 0.25) {
        C.polled = now; ck_eval(&C.t, &C.rdr, C.st); ck_eval_visits(&C.t, &C.rdr, C.vis);
        int area = ck_area_from_scenes(&C.t, &C.rdr);
        if (area >= 0) ck_page_set_here(&C.p, area);
        [C.view reload];
    }
}

void ck_front_start(NSWindow *win) {
    const char *off = getenv("DM_CHECKLIST");
    if (off && !strcmp(off, "0")) { C.state = -1; LOG("checklist: off (DM_CHECKLIST=0)"); return; }
    if (!ck_dir()) { C.state = -1; return; }
    C.win = win;
    C.root = [[CkRoot alloc] initWithFrame:win.contentView.bounds];
    C.root.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    [win.contentView addSubview:C.root];
    dm_input_set_filter(front_filter);
    ds5_buttons_start(ck_front_toggle);
    C.timer = [NSTimer timerWithTimeInterval:1.0 / 60 repeats:YES block:^(NSTimer *t) { (void)t; tick(); }];
    [NSRunLoop.mainRunLoop addTimer:C.timer forMode:NSRunLoopCommonModes];
}

int ck_front_active(void) { return C.timer != nil && C.state != -1; }

// Shows or hides the overlay (main thread)
static void ck_front_set(int on, const char *why) {
    os_unfair_lock_lock(&g_lock);
    ck_tab_set(&g_tab, on);
    os_unfair_lock_unlock(&g_lock);
    LOG("checklist: overlay %s (%s)", on ? "shown" : "hidden", why);
}
void ck_front_toggle(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (!ck_front_active() || C.state == 0) { LOG("checklist: not available (no table, other build, or DM_CHECKLIST=0)"); return; }
        os_unfair_lock_lock(&g_lock);
        int on = !g_tab.shown;
        os_unfair_lock_unlock(&g_lock);
        ck_front_set(on, "mute button, Window menu or DM_CTL checklist");
    });
}

@interface CkMenuTarget : NSObject
- (void)toggleChecklist:(id)sender;
@end
@implementation CkMenuTarget
- (void)toggleChecklist:(id)sender { (void)sender; ck_front_toggle(); }
@end
id ck_front_menu_target(void) { static CkMenuTarget *t; if (!t) t = [CkMenuTarget new]; return t; }

// ---- DM_CTL windowshot: the game's next presented frame (dm_gfx_shot_at) with the overlays drawn over it, as the window shows them
static void window_compose(NSString *game_png, NSString *out) {
    NSImage *g = [[NSImage alloc] initWithContentsOfFile:game_png];
    NSView *cv = C.win.contentView;
    NSSize ws = cv.bounds.size;
    CGImageRef gi = [g CGImageForProposedRect:NULL context:nil hints:nil];
    if (!gi || ws.width < 1) { LOG("[RED] DM_CTL: windowshot: no game picture (%s)", game_png.UTF8String); return; }
    CGFloat scale = MAX(1.0, (CGFloat)CGImageGetWidth(gi) / ws.width);
    NSInteger pw = (NSInteger)lround(ws.width * scale), ph = (NSInteger)lround(ws.height * scale);
    NSBitmapImageRep *canvas = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:pw pixelsHigh:ph bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO
                                                                   colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
    NSGraphicsContext *gc = [NSGraphicsContext graphicsContextWithBitmapImageRep:canvas];
    [NSGraphicsContext saveGraphicsState]; NSGraphicsContext.currentContext = gc;
    [NSColor.blackColor setFill]; NSRectFill(NSMakeRect(0, 0, pw, ph));
    CGFloat gw = (CGFloat)CGImageGetWidth(gi), gh = (CGFloat)CGImageGetHeight(gi), f = MIN(pw / gw, ph / gh);
    CGContextDrawImage(gc.CGContext, CGRectMake((pw - gw * f) / 2, (ph - gh * f) / 2, gw * f, gh * f), gi);
    if (C.root.subviews.count) {
        [C.root layoutSubtreeIfNeeded]; [C.root displayIfNeeded];
        NSBitmapImageRep *rep = [C.root bitmapImageRepForCachingDisplayInRect:C.root.bounds];
        [C.root cacheDisplayInRect:C.root.bounds toBitmapImageRep:rep];
        [rep drawInRect:NSMakeRect(0, 0, pw, ph) fromRect:NSZeroRect operation:NSCompositingOperationSourceOver fraction:1 respectFlipped:NO hints:nil];
    }
    [NSGraphicsContext restoreGraphicsState];
    NSData *png = [canvas representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
    if ([png writeToFile:out atomically:YES]) LOG("DM_CTL: window screenshot (%ldx%ld) → %s", (long)pw, (long)ph, out.UTF8String);
    else LOG("[RED] DM_CTL: windowshot: cannot write %s", out.UTF8String);
}
void ck_front_window_shot(const char *path) {
    if (!C.win) { LOG("[RED] DM_CTL: windowshot: no game window yet"); return; }
    NSString *out = @(path), *tmp = [out stringByAppendingString:@".game.png"];
    unlink(tmp.fileSystemRepresentation);
    dm_gfx_shot_at(1, tmp.fileSystemRepresentation);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        off_t last = -1;
        for (int i = 0; i < 100; i++) {   // up to 10 s for the frame to be written
            struct stat sb;
            if (!stat(tmp.fileSystemRepresentation, &sb) && sb.st_size > 0 && sb.st_size == last) break;
            last = !stat(tmp.fileSystemRepresentation, &sb) ? sb.st_size : -1;
            usleep(100000);
        }
        dispatch_async(dispatch_get_main_queue(), ^{ window_compose(tmp, out); unlink(tmp.fileSystemRepresentation); });
    });
}
