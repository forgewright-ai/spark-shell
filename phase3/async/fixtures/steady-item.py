#!/usr/bin/env python3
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
    status="Active"
    @dbus.service.signal(ITEM,signature="s")
    def NewStatus(self,value):
        self.status=value
    def change(self):
        self.NewStatus({"Active":"Passive","Passive":"NeedsAttention","NeedsAttention":"Active"}[self.status])
        print(self.status,flush=True)
        return True
    def props(self):
        """Every property of the item, typed as the specification has it: a host asks for them one by one."""
        return {"Category": "ApplicationStatus", "Id": "proof-oversized", "Title": "Open sample", "Status": self.status,
                "WindowId": dbus.UInt32(0), "IconThemePath": "", "IconName": "",
                "IconPixmap": dbus.Array([dbus.Struct((dbus.Int32(SIDE),dbus.Int32(SIDE),dbus.ByteArray(PIXELS)))],signature="(iiay)"),
                "OverlayIconName": "", "OverlayIconPixmap": no_pixmap(), "AttentionIconName": "chromium", "AttentionIconPixmap": no_pixmap(),
                "AttentionMovieName": "", "ToolTip": dbus.Struct(("", no_pixmap(), TITLE, ""), signature="sa(iiay)ss"),
                "ItemIsMenu": False, "Menu": dbus.ObjectPath("/NO_DBUSMENU")}

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
    def Get(self, interface, name):
        if name=="IconPixmap":
            import time
            print("reading image",flush=True)
            time.sleep(0.85)
        props = self.props()
        if name not in props:
            raise dbus.exceptions.DBusException("no property " + name, name="org.freedesktop.DBus.Error.UnknownProperty")
        return props[name]

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        return self.props()

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def Activate(self, x, y):
        print("activated",flush=True)

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def SecondaryActivate(self, x, y):
        print("secondary",flush=True)

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def ContextMenu(self, x, y):
        print("context",flush=True)

    @dbus.service.method(ITEM, in_signature="is", out_signature="")
    def Scroll(self, delta, orientation):
        print("scroll",delta,orientation,flush=True)


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = "%s-%d-1" % (ITEM, os.getpid())
    held = dbus.service.BusName(name, bus)
    item=Item(held,"/StatusNotifierItem")
    import signal
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,signal.SIGUSR1,item.change)
    def register(owner):
        if not owner:
            return
        bus.get_object("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher").RegisterStatusNotifierItem(
            name, dbus_interface="org.kde.StatusNotifierWatcher")
        print("registered", flush=True)
    watch=bus.watch_name_owner("org.kde.StatusNotifierWatcher",register)
    def dual(owner):
        if owner:
            bus.get_object("org.freedesktop.StatusNotifierWatcher","/StatusNotifierWatcher").RegisterStatusNotifierItem(name,dbus_interface="org.freedesktop.StatusNotifierWatcher")
    if len(sys.argv)>2:
        watch2=bus.watch_name_owner("org.freedesktop.StatusNotifierWatcher",dual)
    GLib.MainLoop().run()


if __name__ == "__main__":
    sys.exit(main())
