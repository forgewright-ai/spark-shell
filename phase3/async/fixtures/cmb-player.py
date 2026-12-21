#!/usr/bin/env python3
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
import gi
gi.require_version("Gtk","3.0")
from gi.repository import GLib,Gtk

ITEM = "org.kde.StatusNotifierItem"
SIDE = int(sys.argv[1]) if len(sys.argv) > 1 else 32
PIXELS = bytes((0xff, 0xe0, 0x40, 0x20)) * (SIDE * SIDE)   # ARGB, opaque, the proof's orange
TITLE = "t" * 10000


def no_pixmap():
    return dbus.Array([], signature="(iiay)")


class Item(dbus.service.Object):
    def props(self):
        """Every property of the item, typed as the specification has it: a host asks for them one by one."""
        return {"Category": "ApplicationStatus", "Id": "proof-oversized", "Title": "Music player", "Status": "Active",
                "WindowId": dbus.UInt32(0), "IconThemePath": "", "IconName": "missing-icon-test-160",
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
        print("activated",flush=True)

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def SecondaryActivate(self, x, y):
        pass

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def ContextMenu(self, x, y):
        print("context",flush=True)
        self.w=Gtk.Window()
        self.w.set_title("Tray item actions")
        button=Gtk.Button(label="Pause")
        button.connect("clicked",self.action)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.add(Gtk.Button(label="Previous"))
        box.add(button)
        box.add(Gtk.Button(label="Next"))
        self.w.add(box)
        self.w.show_all()
    def action(self,b):
        print("paused",flush=True)
        self.w.hide()

    @dbus.service.method(ITEM, in_signature="is", out_signature="")
    def Scroll(self, delta, orientation):
        pass


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = "%s-%d-1" % (ITEM, os.getpid())
    held = dbus.service.BusName(name, bus)
    Item(held, "/StatusNotifierItem")
    bus.get_object("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher").RegisterStatusNotifierItem(
        name, dbus_interface="org.kde.StatusNotifierWatcher")
    print("registered", flush=True)
    GLib.MainLoop().run()


if __name__ == "__main__":
    sys.exit(main())
