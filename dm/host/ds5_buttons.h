// A DualSense's buttons that GameController does not report: the microphone mute button, read from the controller's own input reports (Mac: ds5_buttons_mac.h). Pure, so
// tests/t_ds5_buttons.c checks it without a controller. Layout from the controllers wiki's DualSense data structures (as Linux hid-playstation and SDL read it):
//   USB, report 0x01 (64 bytes with the ID): byte 0 the ID, 1-4 sticks, 5-6 triggers, 7 a counter, 8-10 buttons; byte 10 bit 0 PS, bit 1 touchpad press, bit 2 mute.
//   Bluetooth, report 0x31 (78 bytes): the same block one byte later (byte 1 is a sequence tag), so mute is byte 11 bit 2.
//   Bluetooth's short report 0x01 (10 bytes, before the host asks for full reports) has no mute bit; GameController asks for full reports as soon as it reads the pad.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define DS5_VID 0x054C
static inline int ds5_is_dualsense(int vid, int pid) { return vid == DS5_VID && (pid == 0x0CE6 || pid == 0x0DF2); }   // DualSense, DualSense Edge

enum { DS5_BTN_PS = 1u << 0, DS5_BTN_TOUCHPAD = 1u << 1, DS5_BTN_MUTE = 1u << 2 };

// The PS / touchpad / mute bits of an input report (report ID first), or -1 for a report that does not carry them
static inline int ds5_system_buttons(const uint8_t *r, size_t len) {
    if (len >= 64 && r[0] == 0x01) return r[10] & 0x07;
    if (len >= 12 && r[0] == 0x31) return r[11] & 0x07;
    return -1;
}

// Edge detection over a stream of reports: returns 1 on the report where mute goes down
typedef struct { int down; } ds5_mute;   // start zeroed
static inline int ds5_mute_step(ds5_mute *m, const uint8_t *r, size_t len) {
    int b = ds5_system_buttons(r, len);
    if (b < 0) return 0;
    int down = (b & DS5_BTN_MUTE) != 0, press = down && !m->down;
    m->down = down;
    return press;
}
