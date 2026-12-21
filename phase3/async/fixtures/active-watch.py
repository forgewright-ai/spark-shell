import dbus,dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
NS='org.kde.StatusNotifierWatcher'
class Watcher(dbus.service.Object):
    items=[]
    @dbus.service.method(NS,in_signature='s',out_signature='')
    def RegisterStatusNotifierItem(self,item):
        self.items.append(str(item)+'/StatusNotifierItem')
        self.StatusNotifierItemRegistered(self.items[-1])
        print("item joins",flush=True)
    @dbus.service.signal(NS,signature='s')
    def StatusNotifierItemRegistered(self,item): pass
    @dbus.service.method(NS,in_signature='s',out_signature='')
    def RegisterStatusNotifierHost(self,name):
        print("host joins",flush=True)
    @dbus.service.method('org.freedesktop.DBus.Properties',in_signature='ss',out_signature='v')
    def Get(self,iface,name):
        return dbus.Array(self.items,signature='s')
held=dbus.service.BusName(NS,bus)
watcher=Watcher(held,"/StatusNotifierWatcher")
print('ready',flush=True)
GLib.MainLoop().run()
