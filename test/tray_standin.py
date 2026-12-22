#!/usr/bin/env python3
"""tray_standin.py SIDE -- a tray item for the bar proof: a StatusNotifierItem with a solid SIDE px icon and a
10,000-character title, registered with the session's watcher (sway's tray host is one). Its menu is none and its
actions do nothing unless a receipt file and count are given; it runs until it is ended. 4096 makes the hostile one: its icon, 64 MB, is more than a session bus
carries in one message. Test-only: dbus-python and gi, as lib/notifications.py loads them."""
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

ITEM = "org.kde.StatusNotifierItem"
SIDE = int(sys.argv[1]) if len(sys.argv) > 1 else 32
PIXELS = bytes((0xff, 0xe0, 0x40, 0x20)) * (SIDE * SIDE)   # ARGB, opaque, the proof's orange
TITLE = "t" * 10000


def no_pixmap():
    return dbus.Array([], signature="(iiay)")


class Item(dbus.service.Object):
    def props(self):
        """Every property of the item, typed as the specification has it: a host asks for them one by one."""
        return {"Category": "ApplicationStatus", "Id": "proof-oversized", "Title": TITLE, "Status": "Active",
                "WindowId": dbus.UInt32(0), "IconThemePath": "", "IconName": "",
                "IconPixmap": dbus.Array([dbus.Struct((dbus.Int32(SIDE), dbus.Int32(SIDE), dbus.ByteArray(PIXELS)))], signature="(iiay)"),
                "OverlayIconName": "", "OverlayIconPixmap": no_pixmap(), "AttentionIconName": "", "AttentionIconPixmap": no_pixmap(),
                "AttentionMovieName": "", "ToolTip": dbus.Struct(("", no_pixmap(), TITLE, ""), signature="sa(iiay)ss"),
                "ItemIsMenu": False, "Menu": dbus.ObjectPath("/NO_DBUSMENU")}

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
    def Get(self, interface, name):
        props = self.props()
        if name not in props:
            raise dbus.exceptions.DBusException("no property " + name, name="org.freedesktop.DBus.Error.UnknownProperty")
        return props[name]

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        return self.props()

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def Activate(self, x, y):
        if len(sys.argv) == 4:
            with open(sys.argv[2], "a") as receipt:
                print(self.__dbus_object_path__, file=receipt)

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def SecondaryActivate(self, x, y):
        pass

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def ContextMenu(self, x, y):
        pass

    @dbus.service.method(ITEM, in_signature="is", out_signature="")
    def Scroll(self, delta, orientation):
        pass


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = "%s-%d-1" % (ITEM, os.getpid())
    held = dbus.service.BusName(name, bus)
    watcher = bus.get_object("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher")
    count = int(sys.argv[3]) if len(sys.argv) == 4 else 1
    for i in range(count):
        path = "/StatusNotifierItem" if count == 1 else "/Proof/%d" % i
        Item(held, path)
        watcher.RegisterStatusNotifierItem(name if count == 1 else path, dbus_interface="org.kde.StatusNotifierWatcher")
    print("registered", flush=True)
    GLib.MainLoop().run()


if __name__ == "__main__":
    sys.exit(main())
