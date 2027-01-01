// The Mac view of the collectibles checklist (checklist.h; spec .scratch/oot-checklist/spec.md): an overlay over the game, with a dimmed backdrop, a top panel for what the
// cursor is on, and three columns: the regions the player has been in (the overall count in its heading, a dot before the one the player is in, Hide collected pinned
// under the list), the categories of the highlighted region with their icons and counts (All first), and the entries of the highlighted category there. An AppKit view built
// from the core's page model, so tests/t_checklist_mac.m builds and draws it without a game, a window or a controller. The look follows the Longshot Achievements page (colours, proportions only, no code): cream text, brass accents, dark
// panels with thin brass borders. Sizes follow the view's height (1080 is 1).
//
//   CkPageView                                the page. initWithFrame:table:state:page:icons:font: takes the table, the entry states (ck_eval) and the page model (ck_page_init)
//                                             from the caller, who keeps them alive and owns them; icons is an NSArray with one NSImage or NSNull per category (nil: text only)
//     -reload                                 redraws after the caller changed the states (it calls ck_page_refresh itself) or the frame changed (automatic)
//     -key:(CK_UP .. CK_HIDE)                 a page key: ck_page_nav, then the redraw; NO when the page does not use it (B in the region column: the caller closes)
//     -clickAt:(point in the view)            what a mouse click does: highlight a region or a category, put the cursor on an entry, toggle Hide collected
//     -scrollBy:(lines; positive is up) at:   the wheel: moves the cursor of the column under it, so the list scrolls
//     onHideChanged                           called with the new value when Hide collected is toggled (to store it)
// The view swallows the mouse so a click on the page never reaches the game's view below.
#pragma once
#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#include "checklist.h"

static NSColor *ck_color(double r, double g, double b, double a) { return [NSColor colorWithSRGBRed:r green:g blue:b alpha:a]; }
#define CK_TEXT      ck_color(0xff / 255., 0xf4 / 255., 0xd6 / 255., 1)
#define CK_BRASS     ck_color(0xd9 / 255., 0xb6 / 255., 0x77 / 255., 1)
#define CK_PANEL     ck_color(0x19 / 255., 0x16 / 255., 0x11 / 255., 0xed / 255.)
#define CK_COLUMN    ck_color(0x10 / 255., 0x0f / 255., 0x0e / 255., 0xcc / 255.)
#define CK_BORDER    ck_color(0xd9 / 255., 0xb6 / 255., 0x77 / 255., 0.68)
#define CK_SELECTED  ck_color(0x5e / 255., 0x47 / 255., 0x29 / 255., 1)
#define CK_CHOSEN    ck_color(0x65 / 255., 0x4b / 255., 0x26 / 255., 1)
#define CK_DIM       ck_color(0, 0, 0, 0.62)

// The page's margins, as a share of the view's height (top, bottom) and width (side)
#define CK_PAGE_TOP 0.05
#define CK_PAGE_BOTTOM 0.05
#define CK_PAGE_SIDE 0.04
#define CK_REGION_SHARE 0.29     // the columns' shares of the width between the margins: regions, categories, the rest for the entries
#define CK_CATEGORY_SHARE 0.29

static NSFont *ck_font(NSFont *base, CGFloat size, BOOL bold, BOOL tabular) {
    NSFontWeight w = bold ? NSFontWeightBold : NSFontWeightRegular;
    if (!base) return tabular ? [NSFont monospacedDigitSystemFontOfSize:size weight:w] : [NSFont systemFontOfSize:size weight:w];
    NSFont *f = [NSFont fontWithDescriptor:base.fontDescriptor size:size] ?: [NSFont systemFontOfSize:size weight:w];
    if (bold) { NSFont *b = [NSFontManager.sharedFontManager convertFont:f toHaveTrait:NSBoldFontMask]; if (b) f = b; }
    return f;
}
// A label of one line whose capitals are vertically centred on midY (the view is flipped), so text lines up with the icons and tick boxes beside it whatever the font's
// line box: the pause menu's Cetra Display has a tall ascender, and centring the line box put its letters well above the middle of the row
static NSTextField *ck_label(NSString *text, NSFont *font, NSColor *color, NSTextAlignment al, CGFloat x, CGFloat midY, CGFloat w) {
    NSTextField *t = [NSTextField labelWithString:text];
    t.font = font; t.textColor = color; t.alignment = al; t.lineBreakMode = NSLineBreakByTruncatingTail;
    CGFloat h = ceil(font.ascender - font.descender + font.leading) + 2;
    t.frame = NSMakeRect(x, 0, w, h);
    CGFloat base = t.firstBaselineOffsetFromTop;
    if (!(base > 0 && base < h)) base = ceil(font.ascender) + 1;
    CGFloat caps = font.capHeight > 0 ? font.capHeight : font.xHeight;
    t.frame = NSMakeRect(x, round(midY + caps / 2 - base), w, h);
    return t;
}

// A flat box: fill, rounded border, an optional bar down its left side. The identifier names its part for the tests and the accessibility tree
@interface CkBox : NSView
@property NSColor *fill, *stroke, *barColor;
@property CGFloat lineWidth, radius, barWidth;
@end
@implementation CkBox
- (BOOL)isFlipped { return YES; }
- (void)drawRect:(NSRect)dirty {
    (void)dirty;
    NSRect r = NSInsetRect(self.bounds, _lineWidth / 2, _lineWidth / 2);
    NSBezierPath *p = [NSBezierPath bezierPathWithRoundedRect:r xRadius:_radius yRadius:_radius];
    if (_fill) { [_fill setFill]; [p fill]; }
    if (_barColor && _barWidth > 0) {
        [NSGraphicsContext saveGraphicsState]; [p addClip];
        [_barColor setFill]; NSRectFill(NSMakeRect(0, 0, _barWidth, self.bounds.size.height));
        [NSGraphicsContext restoreGraphicsState];
    }
    if (_stroke && _lineWidth > 0) { [_stroke setStroke]; p.lineWidth = _lineWidth; [p stroke]; }
}
@end
static CkBox *ck_box(NSString *ident, NSRect f, NSColor *fill, NSColor *stroke, CGFloat line, CGFloat radius) {
    CkBox *b = [[CkBox alloc] initWithFrame:f];
    b.fill = fill; b.stroke = stroke; b.lineWidth = line; b.radius = radius; b.accessibilityIdentifier = ident;
    return b;
}

// The tick box of an entry: empty, ticked (CK_DONE), a dash when the game's state could not be read (CK_UNKNOWN)
@interface CkTick : NSView @property int state; @end
@implementation CkTick
- (BOOL)isFlipped { return YES; }
- (void)drawRect:(NSRect)dirty {
    (void)dirty;
    CGFloat s = self.bounds.size.width, line = MAX(1, s / 14);
    NSBezierPath *box = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(self.bounds, line / 2, line / 2) xRadius:s / 7 yRadius:s / 7];
    if (_state == CK_DONE) { [ck_color(0xd9 / 255., 0xb6 / 255., 0x77 / 255., 0.30) setFill]; [box fill]; }
    [ck_color(0xd9 / 255., 0xb6 / 255., 0x77 / 255., 0.85) setStroke]; box.lineWidth = line; [box stroke];
    NSBezierPath *m = [NSBezierPath bezierPath];
    if (_state == CK_DONE) {
        [m moveToPoint:NSMakePoint(s * 0.22, s * 0.52)]; [m lineToPoint:NSMakePoint(s * 0.43, s * 0.73)]; [m lineToPoint:NSMakePoint(s * 0.80, s * 0.27)];
        m.lineWidth = line * 1.8; m.lineCapStyle = NSLineCapStyleRound; m.lineJoinStyle = NSLineJoinStyleRound;
        [CK_TEXT setStroke]; [m stroke];
    } else if (_state == CK_UNKNOWN) {
        [m moveToPoint:NSMakePoint(s * 0.30, s * 0.5)]; [m lineToPoint:NSMakePoint(s * 0.70, s * 0.5)];
        m.lineWidth = line * 1.4; m.lineCapStyle = NSLineCapStyleRound;
        [ck_color(1, 0.96, 0.84, 0.5) setStroke]; [m stroke];
    }
}
@end
static CkTick *ck_tick(NSString *ident, NSRect f, int state) {
    CkTick *t = [[CkTick alloc] initWithFrame:f];
    t.state = state; t.accessibilityIdentifier = ident;
    t.accessibilityElement = YES; t.accessibilityRole = NSAccessibilityCheckBoxRole;
    t.accessibilityValue = state == CK_DONE ? @"collected" : state == CK_UNKNOWN ? @"unknown" : @"not collected";
    return t;
}

enum { CK_HIT_ROW = 2, CK_HIT_COLUMN = 3 };
typedef struct { NSRect r; int kind, a, b; } ck_hit;

@interface CkPageView : NSView {
    const ck_table *_t; const signed char *_state; ck_page *_p;
    NSArray *_icons; NSFont *_font;
    NSMutableData *_hits;
    CGFloat _wheel;
    BOOL _building;
}
@property (copy) void (^onHideChanged)(BOOL hide);
- (instancetype)initWithFrame:(NSRect)f table:(const ck_table *)t state:(const signed char *)state page:(ck_page *)p icons:(NSArray *)icons font:(NSFont *)font;
- (void)reload;
- (BOOL)key:(int)key;
- (void)clickAt:(NSPoint)pt;
- (void)scrollBy:(CGFloat)lines at:(NSPoint)pt;
@end

@implementation CkPageView
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return NO; }
- (void)drawRect:(NSRect)dirty { (void)dirty; [CK_DIM setFill]; NSRectFillUsingOperation(self.bounds, NSCompositingOperationSourceOver); }   // the game dimmed under the page
- (instancetype)initWithFrame:(NSRect)f table:(const ck_table *)t state:(const signed char *)state page:(ck_page *)p icons:(NSArray *)icons font:(NSFont *)font {
    if (!(self = [super initWithFrame:f])) return nil;
    _t = t; _state = state; _p = p; _icons = icons; _font = font; _hits = [NSMutableData new];
    self.accessibilityElement = YES; self.accessibilityRole = NSAccessibilityGroupRole; self.accessibilityLabel = @"Checklist";
    [self reload];
    return self;
}
- (void)setFrameSize:(NSSize)s { [super setFrameSize:s]; if (_t && !_building) [self reload]; }

- (NSImage *)iconForCat:(int)c {
    if (c < 0 || c >= (int)_icons.count) return nil;
    id i = _icons[(NSUInteger)c];
    return [i isKindOfClass:NSImage.class] ? i : nil;
}
- (void)addHit:(NSRect)r kind:(int)kind a:(int)a b:(int)b { ck_hit h = { r, kind, a, b }; [_hits appendBytes:&h length:sizeof h]; }
- (NSString *)stateText:(int)s { return s == CK_DONE ? @"Collected" : s == CK_NOT ? @"Not collected" : s == CK_NONE ? @"Not tracked" : @"Unknown"; }
// "done / total", or just the number of entries for a category (or area) that holds only untracked ones
- (NSString *)counts:(ck_counts)c { return c.untracked ? [NSString stringWithFormat:@"%d", c.entries] : [NSString stringWithFormat:@"%d / %d", c.done, c.total]; }
- (NSString *)collected:(ck_counts)c {
    return c.untracked ? [NSString stringWithFormat:@"%d %s · Not tracked", c.entries, c.entries == 1 ? "entry" : "entries"] : [NSString stringWithFormat:@"%d of %d collected", c.done, c.total];
}
- (NSString *)catName:(int)c { return c < 0 ? @"All" : [NSString stringWithUTF8String:_t->cats[c]]; }
- (NSString *)areaName:(int)a { return [NSString stringWithUTF8String:_t->areas[a]]; }
// the cursor box, or the fill of a row that is highlighted while the cursor is in another column
- (void)mark:(NSRect)rr cursor:(BOOL)cursor chosen:(BOOL)chosen k:(CGFloat)k {
    if (cursor) { CkBox *s = ck_box(@"selected", rr, CK_SELECTED, CK_TEXT, 3 * k, 4 * k); s.barColor = CK_BRASS; s.barWidth = 4 * k; [self addSubview:s]; }
    else if (chosen) [self addSubview:ck_box(@"chosen", rr, CK_CHOSEN, nil, 0, 4 * k)];
}
- (void)icon:(NSImage *)ic ident:(NSString *)ident x:(CGFloat)x mid:(CGFloat)mid size:(CGFloat)s {
    NSImageView *iv = [NSImageView imageViewWithImage:ic];
    iv.frame = NSMakeRect(x, round(mid - s / 2), s, s); iv.imageScaling = NSImageScaleProportionallyUpOrDown; iv.accessibilityIdentifier = ident;
    [self addSubview:iv];
}

// Where everything goes, then the views. The page's visible row count comes from the window, so it is set before the model refreshes
- (void)reload {
    _building = YES;
    NSRect B = self.bounds;
    CGFloat W = B.size.width, H = B.size.height, k = H / 1080;
    CGFloat mx = CK_PAGE_SIDE * W, top = CK_PAGE_TOP * H, bottom = H - CK_PAGE_BOTTOM * H, gap = 12 * k, line = MAX(1, k), rad = 6 * k;
    CGFloat mainX = mx, mainW = W - 2 * mx;
    CGFloat rowH = 60 * k, pad = 8 * k, detailH = 104 * k, headH = 92 * k, hideH = 56 * k;
    CGFloat colY = top + detailH + gap, colH = bottom - colY;
    CGFloat inner = mainW - 2 * gap, colW[3] = { round(inner * CK_REGION_SHARE), round(inner * CK_CATEGORY_SHARE), 0 };
    colW[2] = inner - colW[0] - colW[1];
    int vis = (int)floor((colH - headH - 2 * pad - hideH - pad) / rowH);   // column 0 keeps room for Hide collected under its list
    _p->vis = MAX(2, vis);
    ck_page_refresh(_p);

    for (NSView *s in [self.subviews copy]) [s removeFromSuperview];
    _hits.length = 0;
    NSFont *fRow = ck_font(_font, 22 * k, 0, 0), *fFilter = ck_font(_font, 24 * k, 0, 0), *fHead = ck_font(_font, 30 * k, 1, 0), *fCount = ck_font(_font, 19 * k, 0, 1);
    NSFont *fHeadSmall = ck_font(_font, 22 * k, 1, 0), *fCountBold = ck_font(_font, 22 * k, 1, 1), *fCaption = ck_font(_font, 16 * k, 1, 0);
    NSColor *dimText = ck_color(1, 0.96, 0.84, 0.6), *doneText = ck_color(1, 0.96, 0.84, 0.78);

    // ---- the top panel: the entry under the cursor, the category or region highlighted, or Hide collected
    int sel = ck_page_selected(_p), reg = _p->region;
    CkBox *detail = ck_box(@"detail", NSMakeRect(mainX, top, mainW, detailH), CK_PANEL, CK_BORDER, line, rad);
    [self addSubview:detail];
    NSString *title, *sub, *right = nil;
    if (sel >= 0) {
        const ck_entry *e = &_t->e[sel];
        title = [NSString stringWithUTF8String:e->name];
        sub = [NSString stringWithFormat:@"%s · %s", _t->areas[e->area], _t->cats[e->cat]];
        right = [self stateText:_state[sel]];
    } else if (ck_page_on_hide(_p)) {
        title = @"Hide collected"; sub = _p->hide ? @"On: collected entries are hidden" : @"Off: collected entries are listed";
    } else if (_p->focus == 1 && reg >= 0) {
        title = [self catName:_p->cat];
        sub = [NSString stringWithFormat:@"%@ · %@", [self collected:ck_page_counts(_p, reg, _p->cat)], [self areaName:reg]];
    } else if (reg >= 0) {
        title = [self areaName:reg];
        sub = [self collected:ck_page_counts(_p, reg, -1)];
        if (reg == _p->here) right = @"You are here";
    } else {
        title = @"Checklist"; sub = [self collected:ck_page_counts(_p, -1, -1)];
    }
    CGFloat dx = mainX + 22 * k, rightW = right ? 240 * k : 0;
    [self addSubview:ck_label(title, fHead, CK_TEXT, NSTextAlignmentLeft, dx, top + detailH * 0.36, mainW - 44 * k - rightW)];
    [self addSubview:ck_label(sub, fCount, CK_BRASS, NSTextAlignmentLeft, dx, top + detailH * 0.72, mainW - 44 * k - rightW)];
    if (right) [self addSubview:ck_label(right, fFilter, CK_BRASS, NSTextAlignmentRight, NSMaxX(detail.frame) - 22 * k - rightW, top + detailH * 0.5, rightW)];

    // ---- the three columns: regions, the highlighted region's categories, the highlighted category's entries
    CGFloat cx = mainX;
    for (int c = 0; c < 3; cx += colW[c] + gap, c++) {
        CGFloat cw = colW[c];
        NSRect cr = NSMakeRect(cx, colY, cw, colH);
        [self addSubview:ck_box(@"column", cr, CK_COLUMN, CK_BORDER, line, rad)];
        [self addHit:cr kind:CK_HIT_COLUMN a:c b:0];
        // the heading: a caption, then a name and its counts
        CGFloat hx = cx + pad + 8 * k, hw = cw - 2 * pad - 16 * k, countW = 110 * k;
        NSString *caption = c == 0 ? @"REGIONS" : c == 1 ? @"CATEGORIES" : @"ITEMS";
        NSString *headName = c == 0 ? @"Checklist" : reg < 0 ? @"None" : c == 1 ? [self areaName:reg] : [self catName:_p->cat];
        NSString *headCount = c == 0 ? [self counts:ck_page_counts(_p, -1, -1)] : reg < 0 ? @"" : [self counts:ck_page_counts(_p, reg, c == 1 ? -1 : _p->cat)];
        [self addSubview:ck_label(caption, fCaption, dimText, NSTextAlignmentLeft, hx, colY + pad + 22 * k, hw)];
        [self addSubview:ck_label(headName, fHeadSmall, CK_BRASS, NSTextAlignmentLeft, hx, colY + pad + 56 * k, hw - countW)];
        [self addSubview:ck_label(headCount, fCountBold, CK_BRASS, NSTextAlignmentRight, hx + hw - countW, colY + pad + 56 * k, countW)];
        [self addSubview:ck_box(@"heading-rule", NSMakeRect(cx + pad + 4 * k, colY + headH - 4 * k, cw - 2 * pad - 8 * k, MAX(1, k)), CK_BORDER, nil, 0, 0)];
        CGFloat listY = colY + headH + pad;
        int n = ck_page_nrows(_p, c);
        if (!n && c == 0)
            [self addSubview:ck_label(_p->hide ? @"Nothing left to collect where you have been" : @"Walk into a region to list it", fRow, dimText, NSTextAlignmentCenter,
                                      cx + pad, listY + rowH, cw - 2 * pad)];
        for (int i = _p->scroll[c], v = 0; i < n && v < _p->vis; i++, v++) {
            int it = ck_page_item(_p, c, i);
            NSRect r = NSMakeRect(cx + pad, listY + v * rowH, cw - 2 * pad, rowH), rr = NSInsetRect(r, 0, 2 * k);
            CGFloat mid = NSMidY(r);
            BOOL cursor = _p->focus == c && _p->cur[c] == i;
            [self addHit:r kind:CK_HIT_ROW a:c b:i];
            if (c == 0 || c == 1) {   // a region or a category: its name and counts; the highlighted one is filled while the cursor is elsewhere
                BOOL chosen = c == 0 ? it == reg : it == _p->cat;
                [self mark:rr cursor:cursor chosen:chosen k:k];
                NSString *name = c == 0 ? [self areaName:it] : [self catName:it];
                CkBox *hitbox = ck_box(c == 0 ? @"region" : @"category", rr, nil, nil, 0, 0);
                hitbox.accessibilityElement = YES; hitbox.accessibilityRole = NSAccessibilityRadioButtonRole; hitbox.accessibilityLabel = name;
                [self addSubview:hitbox];
                ck_counts rc = c == 0 ? ck_page_counts(_p, it, -1) : ck_page_counts(_p, reg, it);
                BOOL complete = !rc.untracked && rc.done == rc.total;
                CGFloat x = r.origin.x + 14 * k, cell = 36 * k;
                if (c == 0 && it == _p->here) {   // a brass dot before the region the player is in
                    CGFloat d = 12 * k;
                    [self addSubview:ck_box(@"here-mark", NSMakeRect(x + (cell - d) / 2, round(mid - d / 2), d, d), CK_BRASS, nil, 0, d / 2)];
                }
                NSImage *ic = c == 1 ? [self iconForCat:it] : nil;
                if (ic) [self icon:ic ident:@"icon" x:x mid:mid size:cell];
                x += cell + 10 * k;
                [self addSubview:ck_label(name, fRow, complete ? doneText : CK_TEXT, NSTextAlignmentLeft, x, mid, NSMaxX(r) - countW - 16 * k - x)];
                [self addSubview:ck_label([self counts:rc], fCount, CK_BRASS, NSTextAlignmentRight, NSMaxX(r) - countW - 10 * k, mid, countW)];
                continue;
            }
            int e = it, st = _state[e];
            [self mark:rr cursor:cursor chosen:NO k:k];
            CkBox *hitbox = ck_box(@"row", rr, nil, nil, 0, 0);
            hitbox.accessibilityElement = YES; hitbox.accessibilityRole = NSAccessibilityRowRole; hitbox.accessibilityLabel = [NSString stringWithUTF8String:_t->e[e].name];
            hitbox.accessibilityValue = [self stateText:st];
            [self addSubview:hitbox];
            CGFloat x = r.origin.x + 14 * k, ts = 24 * k;
            if (st != CK_NONE) [self addSubview:ck_tick(@"tick", NSMakeRect(x, round(mid - ts / 2), ts, ts), st)];
            x += ts + 14 * k;
            if (_p->cat < 0) {   // All: the category's icon, or a short label
                CGFloat cell = 36 * k;
                NSImage *ic = [self iconForCat:_t->e[e].cat];
                if (ic) [self icon:ic ident:@"row-icon" x:x mid:mid size:cell];
                else {
                    NSString *cn = [NSString stringWithUTF8String:_t->cats[_t->e[e].cat]];
                    NSString *abbr = [(cn.length > 3 ? [cn substringToIndex:3] : cn) uppercaseString];
                    [self addSubview:ck_label(abbr, ck_font(_font, 14 * k, 1, 0), CK_BRASS, NSTextAlignmentCenter, x, mid, cell)];
                }
                x += cell + 10 * k;
            }
            NSColor *tc = st == CK_NONE ? ck_color(1, 0.96, 0.84, 0.45) : st == CK_DONE ? doneText : CK_TEXT;
            [self addSubview:ck_label([NSString stringWithUTF8String:_t->e[e].name], fRow, tc, NSTextAlignmentLeft, x, mid, NSMaxX(r) - x - 8 * k)];
        }
        if (c == 0) {   // Hide collected, pinned at the bottom of the region column
            NSRect r = NSMakeRect(cx + pad, NSMaxY(cr) - pad - hideH, cw - 2 * pad, hideH), rr = NSInsetRect(r, 0, 2 * k);
            CGFloat mid = NSMidY(r), ts = 24 * k, cell = 36 * k, x = r.origin.x + 14 * k;
            [self addSubview:ck_box(@"hide-rule", NSMakeRect(cx + pad + 4 * k, r.origin.y - 2 * k, cw - 2 * pad - 8 * k, MAX(1, k)), CK_BORDER, nil, 0, 0)];
            [self mark:rr cursor:ck_page_on_hide(_p) chosen:NO k:k];
            CkBox *hitbox = ck_box(@"hide-row", rr, nil, nil, 0, 0);
            hitbox.accessibilityElement = YES; hitbox.accessibilityRole = NSAccessibilityCheckBoxRole; hitbox.accessibilityLabel = @"Hide collected";
            [self addSubview:hitbox];
            [self addSubview:ck_tick(@"hide-tick", NSMakeRect(x + (cell - ts) / 2, round(mid - ts / 2), ts, ts), _p->hide ? CK_DONE : CK_NOT)];
            x += cell + 10 * k;
            [self addSubview:ck_label(@"Hide collected", fFilter, CK_TEXT, NSTextAlignmentLeft, x, mid, NSMaxX(r) - x - 8 * k)];
            [self addHit:r kind:CK_HIT_ROW a:0 b:ck_page_nrows(_p, 0)];
        }
    }
    _building = NO;
    self.needsDisplay = YES;
}

- (BOOL)key:(int)key {
    int hide = _p->hide;
    int used = ck_page_nav(_p, key);
    [self reload];
    if (_p->hide != hide && _onHideChanged) _onHideChanged(_p->hide != 0);
    return used != 0;
}
- (void)clickAt:(NSPoint)pt {
    const ck_hit *h = (const ck_hit *)_hits.bytes;
    int n = (int)(_hits.length / sizeof(ck_hit)), hit = -1;
    for (int i = 0; i < n; i++) if (h[i].kind == CK_HIT_ROW && NSPointInRect(pt, h[i].r)) hit = i;
    if (hit < 0) return;
    int c = h[hit].a, old = _p->hide;
    _p->focus = c;
    ck_page_pick(_p, c, h[hit].b);
    if (ck_page_on_hide(_p)) ck_page_nav(_p, CK_ACCEPT);
    [self reload];
    if (_p->hide != old && _onHideChanged) _onHideChanged(_p->hide != 0);
}
- (void)scrollBy:(CGFloat)lines at:(NSPoint)pt {
    _wheel += -lines;
    int steps = (int)_wheel;
    if (!steps) return;
    _wheel -= steps;
    const ck_hit *h = (const ck_hit *)_hits.bytes;
    int n = (int)(_hits.length / sizeof(ck_hit));
    for (int i = n - 1; i >= 0; i--) {
        if (h[i].kind != CK_HIT_COLUMN || !NSPointInRect(pt, h[i].r)) continue;
        int c = h[i].a, rows = ck_page_nrows(_p, c);
        if (!rows) return;
        _p->focus = c;
        for (int s = 0; s < abs(steps); s++) {
            if (steps > 0 && _p->cur[c] >= rows - 1) break;   // the wheel stops at the last row (in the region column, above Hide collected)
            ck_page_nav(_p, steps < 0 ? CK_UP : CK_DOWN);
        }
        [self reload];
        return;
    }
}
- (void)scrollWheel:(NSEvent *)e {
    CGFloat d = e.hasPreciseScrollingDeltas ? e.scrollingDeltaY / (60 * self.bounds.size.height / 1080) : e.scrollingDeltaY;
    [self scrollBy:d at:[self convertPoint:e.locationInWindow fromView:nil]];
}
- (void)mouseDown:(NSEvent *)e { [self clickAt:[self convertPoint:e.locationInWindow fromView:nil]]; }
- (void)mouseDragged:(NSEvent *)e { (void)e; }
- (void)mouseUp:(NSEvent *)e { (void)e; }
- (void)rightMouseDown:(NSEvent *)e { (void)e; }
- (void)otherMouseDown:(NSEvent *)e { (void)e; }
- (void)magnifyWithEvent:(NSEvent *)e { (void)e; }
@end
