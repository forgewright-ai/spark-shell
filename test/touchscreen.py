"""A touchscreen made with uinput, for the desktop proofs' touch steps (#a4-touch): a direct multitouch device (type
B slots) whose surface is one screen's pixels, so a tap lands where the proof says. sway takes it through its libinput
backend, mapped to the headless screen, and gives the bar, the pad and the dialog real wl_touch events: a down, a
motion and an up, as a finger does. Python's standard library only. It needs /dev/uinput writable, a machine's
own: CI's runner, never the reference machine, where it needs root."""

import fcntl
import os
import struct
import time

EV_SYN, EV_KEY, EV_ABS = 0x00, 0x01, 0x03
SYN_REPORT = 0
BTN_TOUCH = 0x14a
ABS_X, ABS_Y = 0x00, 0x01
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID = 0x2f, 0x35, 0x36, 0x39
INPUT_PROP_DIRECT = 0x01
BUS_VIRTUAL = 0x06

# the uinput ioctls (linux/uinput.h): _IOW('U', n, int) and _IO('U', n)
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT, UI_SET_PROPBIT = 0x40045564, 0x40045565, 0x40045567, 0x4004556e
UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
ABS_CNT = 0x40
NAME = b"spark-shell proof touchscreen"


def available():
    """Whether a touchscreen can be made here: /dev/uinput there and writable."""
    return os.access("/dev/uinput", os.W_OK)


class Touchscreen:
    """One finger at a time on a w x h screen, by slot 0; `second` puts a finger on slot 1 too."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        self.track = 0
        for bit in (EV_SYN, EV_KEY, EV_ABS):
            fcntl.ioctl(self.fd, UI_SET_EVBIT, bit)
        fcntl.ioctl(self.fd, UI_SET_KEYBIT, BTN_TOUCH)
        for bit in (ABS_X, ABS_Y, ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID):
            fcntl.ioctl(self.fd, UI_SET_ABSBIT, bit)
        fcntl.ioctl(self.fd, UI_SET_PROPBIT, INPUT_PROP_DIRECT)
        # struct uinput_user_dev: the name, the id, ff_effects_max, then absmax, absmin, absfuzz, absflat
        absmax, absmin = [0] * ABS_CNT, [0] * ABS_CNT
        for axis, top in ((ABS_X, w - 1), (ABS_Y, h - 1), (ABS_MT_POSITION_X, w - 1), (ABS_MT_POSITION_Y, h - 1),
                          (ABS_MT_SLOT, 1), (ABS_MT_TRACKING_ID, 65535)):
            absmax[axis] = top
        dev = struct.pack("80sHHHHi", NAME, BUS_VIRTUAL, 0x1d6b, 0x0104, 1, 0)
        dev += struct.pack("%di" % ABS_CNT, *absmax) + struct.pack("%di" % ABS_CNT, *absmin)
        dev += struct.pack("%di" % (2 * ABS_CNT), *([0] * (2 * ABS_CNT)))
        os.write(self.fd, dev)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(1)   # udev and the compositor see it

    def _event(self, kind, code, value):
        now = time.time()
        os.write(self.fd, struct.pack("llHHi", int(now), int((now % 1) * 1e6), kind, code, value))

    def _sync(self):
        self._event(EV_SYN, SYN_REPORT, 0)

    def _at(self, x, y):
        self._event(EV_ABS, ABS_MT_POSITION_X, int(x))
        self._event(EV_ABS, ABS_MT_POSITION_Y, int(y))

    def down(self, x, y, slot=0):
        self.track += 1
        self._event(EV_ABS, ABS_MT_SLOT, slot)
        self._event(EV_ABS, ABS_MT_TRACKING_ID, self.track)
        self._at(x, y)
        if slot == 0:
            self._event(EV_KEY, BTN_TOUCH, 1)
            self._event(EV_ABS, ABS_X, int(x))
            self._event(EV_ABS, ABS_Y, int(y))
        self._sync()

    def move(self, x, y, slot=0):
        self._event(EV_ABS, ABS_MT_SLOT, slot)
        self._at(x, y)
        if slot == 0:
            self._event(EV_ABS, ABS_X, int(x))
            self._event(EV_ABS, ABS_Y, int(y))
        self._sync()

    def up(self, slot=0, last=True):
        self._event(EV_ABS, ABS_MT_SLOT, slot)
        self._event(EV_ABS, ABS_MT_TRACKING_ID, -1)
        if last:
            self._event(EV_KEY, BTN_TOUCH, 0)
        self._sync()

    def tap(self, x, y):
        self.down(x, y)
        time.sleep(0.08)
        self.up()
        time.sleep(0.3)

    def drag(self, start, end, steps=20):
        """A finger down at `start`, moved to `end` in steps, lifted there."""
        self.down(*start)
        time.sleep(0.15)
        for i in range(1, steps + 1):
            self.move(start[0] + (end[0] - start[0]) * i // steps, start[1] + (end[1] - start[1]) * i // steps)
            time.sleep(0.03)
        time.sleep(0.15)
        self.up()
        time.sleep(0.4)

    def close(self):
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        finally:
            os.close(self.fd)
