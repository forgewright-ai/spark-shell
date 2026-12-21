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
    def props(self):
        """Every property of the item, typed as the specification has it: a host asks for them one by one."""
        return {"Category": "ApplicationStatus", "Id": "proof-oversized", "Title": "Open sample", "Status": "Active",
                "WindowId": dbus.UInt32(0), "IconThemePath": "", "IconName": "chromium",
                "IconPixmap": no_pixmap(),
                "OverlayIconName": "", "OverlayIconPixmap": no_pixmap(), "AttentionIconName": "", "AttentionIconPixmap": no_pixmap(),
                "AttentionMovieName": "", "ToolTip": dbus.Struct(("", no_pixmap(), TITLE, ""), signature="sa(iiay)ss"),
                "ItemIsMenu": False, "Menu": dbus.ObjectPath("/Menu")}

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
        print("secondary",flush=True)

    @dbus.service.method(ITEM, in_signature="ii", out_signature="")
    def ContextMenu(self, x, y):
        print("context",flush=True)

    @dbus.service.method(ITEM, in_signature="is", out_signature="")
    def Scroll(self, delta, orientation):
        print("scroll",delta,orientation,flush=True)


MENU="com.canonical.dbusmenu"
class Menu(dbus.service.Object):
    revision=1
    @dbus.service.signal(MENU,signature='ui')
    def LayoutUpdated(self,revision,parent):
        pass
    def update(self):
        self.revision+=1
        self.LayoutUpdated(self.revision,0)
        print('changed',flush=True)
        return True
    @dbus.service.method(MENU,in_signature='i',out_signature='b')
    def AboutToShow(self,node):
        return False
    @dbus.service.method(MENU,in_signature='iias',out_signature='u(ia{sv}av)')
    def GetLayout(self,node,depth,props):
        prop=dbus.Dictionary({'label':('Pause' if self.revision==1 else 'Resume')},signature='sv')
        choice=dbus.Struct((self.revision,prop,dbus.Array([],signature='v')),signature='ia{sv}av',variant_level=1)
        print('layout',self.revision,flush=True)
        return self.revision,(0,dbus.Dictionary({},signature='sv'),dbus.Array([choice],signature='v'))
    @dbus.service.method(MENU,in_signature='isvu',out_signature='')
    def Event(self,node,event,value,stamp):
        print('valid' if node==self.revision else 'stale',node,event,flush=True)

def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = "%s-%d-1" % (ITEM, os.getpid())
    held = dbus.service.BusName(name, bus)
    Item(held, "/StatusNotifierItem")
    import signal
    menu=Menu(held,"/Menu")
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,signal.SIGUSR1,menu.update)
    def register(owner):
        if not owner:
            return
        bus.get_object("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher").RegisterStatusNotifierItem(
            name, dbus_interface="org.kde.StatusNotifierWatcher")
        print("registered", flush=True)
    watch=bus.watch_name_owner("org.kde.StatusNotifierWatcher",register)
    GLib.MainLoop().run()


if __name__ == "__main__":
    sys.exit(main())
