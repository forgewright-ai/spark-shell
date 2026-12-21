import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
ns='org.kde.StatusNotifierWatcher'
obj=bus.get_object(ns,'/StatusNotifierWatcher',introspect=False)
def items():
 return list(obj.Get(ns,'RegisteredStatusNotifierItems',dbus_interface='org.freedesktop.DBus.Properties',timeout=2))
def status(entry):
 addr,_,p=entry.partition('/')
 ref=bus.get_object(addr,'/'+(p or 'StatusNotifierItem'),introspect=False)
 return ref.Get('org.kde.StatusNotifierItem','Status',dbus_interface='org.freedesktop.DBus.Properties',timeout=2)
loop=GLib.MainLoop()
def added(key):
 assert key in items()
 print('peer add',len(items()),flush=True)
def gone(key):
 assert key not in items()
 print('peer remove',len(items()),flush=True)
 loop.quit()
bus.add_signal_receiver(added,'StatusNotifierItemRegistered',ns,bus_name=ns)
bus.add_signal_receiver(gone,'StatusNotifierItemUnregistered',ns,bus_name=ns)
host='org.kde.StatusNotifierHost-7101'
bus.request_name(host)
obj.RegisterStatusNotifierHost(host,dbus_interface=ns,timeout=2)
first=items()
print('peer snapshot',len(first),status(first[0]),flush=True)
loop.run()
