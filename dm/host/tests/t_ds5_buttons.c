// A DualSense's mute button from its input reports (ds5_buttons.h)
#include "../ds5_buttons.h"
#include <stdio.h>
#include <string.h>

static int checks, fails;
#define CHECK(c, msg) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); } } while (0)

int main(void) {
    uint8_t usb[64] = { 0x01 }, bt[78] = { 0x31 }, simple[10] = { 0x01 };
    CHECK(ds5_is_dualsense(0x054C, 0x0CE6) && ds5_is_dualsense(0x054C, 0x0DF2) && !ds5_is_dualsense(0x054C, 0x05C4), "DualSense and Edge, not a DualShock 4");
    CHECK(ds5_system_buttons(usb, sizeof usb) == 0, "USB: nothing pressed");
    usb[10] = 0x04 | 0xF0;
    CHECK(ds5_system_buttons(usb, sizeof usb) == DS5_BTN_MUTE, "USB: mute is byte 10 bit 2");
    usb[10] = 0x01;
    CHECK(ds5_system_buttons(usb, sizeof usb) == DS5_BTN_PS, "USB: PS is bit 0");
    bt[11] = 0x04; bt[10] = 0x04;
    CHECK(ds5_system_buttons(bt, sizeof bt) == DS5_BTN_MUTE, "Bluetooth 0x31: mute is byte 11 bit 2");
    bt[11] = 0x00;
    CHECK(ds5_system_buttons(bt, sizeof bt) == 0, "Bluetooth: byte 10 is not the system byte");
    simple[7] = 0xFF;
    CHECK(ds5_system_buttons(simple, sizeof simple) == -1, "the short Bluetooth report has no mute bit");
    ds5_mute m = {0};
    memset(usb + 1, 0, 63);
    CHECK(!ds5_mute_step(&m, usb, sizeof usb), "up: no press");
    usb[10] = 0x04;
    CHECK(ds5_mute_step(&m, usb, sizeof usb), "down: one press");
    CHECK(!ds5_mute_step(&m, usb, sizeof usb), "held: no more");
    CHECK(!ds5_mute_step(&m, simple, sizeof simple), "a report without the bit changes nothing");
    CHECK(!ds5_mute_step(&m, usb, sizeof usb), "still held");
    usb[10] = 0;
    CHECK(!ds5_mute_step(&m, usb, sizeof usb), "up");
    usb[10] = 0x04;
    CHECK(ds5_mute_step(&m, usb, sizeof usb), "a new press");
    printf("t_ds5_buttons: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
