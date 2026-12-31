// Mac: a DualSense's mute button (ds5_buttons.h), which GameController does not report, read passively from the input reports the OS driver already receives, as
// motion_pro_mac.h reads a DualShock 4's sensor: a nonexclusive IOHIDManager on the main run loop, no output reports, GameController keeps the controller. Every connected
// DualSense (USB or Bluetooth) is read; a press on any of them calls the callback on the main thread.
//   ds5_buttons_start(on_mute)   once; does nothing when HID cannot be opened (one log line)
#pragma once
#import <IOKit/hid/IOHIDManager.h>
#import <GameController/GCSyntheticDeviceKeys.h>
#include <stdlib.h>
#include "ds5_buttons.h"

typedef struct ds5_dev { IOHIDDeviceRef hid; ds5_mute mute; uint8_t report[96]; struct ds5_dev *next; } ds5_dev;
static ds5_dev *g_ds5_devs;
static IOHIDManagerRef g_ds5_mgr;
static void (*g_ds5_on_mute)(void);

static void ds5_report(void *ctx, IOReturn result, void *sender, IOHIDReportType type, uint32_t report_id, uint8_t *r, CFIndex len) {
    (void)sender; (void)report_id;
    ds5_dev *d = ctx;
    if (result != kIOReturnSuccess || type != kIOHIDReportTypeInput || len < 1) return;
    if (ds5_mute_step(&d->mute, r, (size_t)len) && g_ds5_on_mute) g_ds5_on_mute();
}
static int ds5_prop(IOHIDDeviceRef hid, CFStringRef key) {
    CFTypeRef v = IOHIDDeviceGetProperty(hid, key); int n = 0;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID()) CFNumberGetValue((CFNumberRef)v, kCFNumberIntType, &n);
    return n;
}
static void ds5_found(void *ctx, IOReturn result, void *sender, IOHIDDeviceRef hid) {
    (void)ctx; (void)sender;
    if (result != kIOReturnSuccess || IOHIDDeviceGetProperty(hid, CFSTR(kIOHIDGCSyntheticDeviceKey)) == kCFBooleanTrue) return;
    if (!ds5_is_dualsense(ds5_prop(hid, CFSTR(kIOHIDVendorIDKey)), ds5_prop(hid, CFSTR(kIOHIDProductIDKey)))) return;
    for (ds5_dev *d = g_ds5_devs; d; d = d->next) if (d->hid == hid) return;
    ds5_dev *d = calloc(1, sizeof *d); if (!d) return;
    d->hid = (IOHIDDeviceRef)CFRetain(hid); d->next = g_ds5_devs; g_ds5_devs = d;
    IOHIDDeviceRegisterInputReportCallback(hid, d->report, sizeof d->report, ds5_report, d);
    LOG("DualSense: reading its mute button (checklist overlay toggle)");
}
static void ds5_removed(void *ctx, IOReturn result, void *sender, IOHIDDeviceRef hid) {
    (void)ctx; (void)result; (void)sender;
    ds5_dev **link = &g_ds5_devs;
    while (*link && (*link)->hid != hid) link = &(*link)->next;
    if (!*link) return;
    ds5_dev *d = *link; *link = d->next;
    IOHIDDeviceRegisterInputReportCallback(hid, d->report, sizeof d->report, NULL, NULL);
    CFRelease(d->hid); free(d);
}
static void ds5_buttons_start(void (*on_mute)(void)) {
    if (g_ds5_mgr) return;
    g_ds5_on_mute = on_mute;
    g_ds5_mgr = IOHIDManagerCreate(kCFAllocatorDefault, kIOHIDOptionsTypeNone); if (!g_ds5_mgr) return;
    NSArray *match = @[@{@kIOHIDVendorIDKey: @(DS5_VID), @kIOHIDProductIDKey: @0x0CE6}, @{@kIOHIDVendorIDKey: @(DS5_VID), @kIOHIDProductIDKey: @0x0DF2}];
    IOHIDManagerSetDeviceMatchingMultiple(g_ds5_mgr, (__bridge CFArrayRef)match);
    IOHIDManagerRegisterDeviceMatchingCallback(g_ds5_mgr, ds5_found, NULL);
    IOHIDManagerRegisterDeviceRemovalCallback(g_ds5_mgr, ds5_removed, NULL);
    IOHIDManagerScheduleWithRunLoop(g_ds5_mgr, CFRunLoopGetMain(), kCFRunLoopCommonModes);
    IOReturn r = IOHIDManagerOpen(g_ds5_mgr, kIOHIDOptionsTypeNone);   // nonexclusive
    if (r != kIOReturnSuccess) {
        LOG("[RED] DualSense mute button: cannot open HID (0x%x); the checklist overlay toggles from the Window menu (Cmd-Shift-L) only", r);
        IOHIDManagerUnscheduleFromRunLoop(g_ds5_mgr, CFRunLoopGetMain(), kCFRunLoopCommonModes);
        CFRelease(g_ds5_mgr); g_ds5_mgr = NULL;
    }
}
