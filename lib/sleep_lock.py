#!/usr/bin/env python3
"""The desktop locked before the machine sleeps, under logind (systemd, elogind).

  sleep_lock.py LOCK-COMMAND...

logind freezes the session before its sleep hooks run, so the lock has to come
first, from inside the session: this takes a delay lock on sleep, and when logind
says the machine is about to sleep (PrepareForSleep true) it runs the lock command,
waits for it (5 seconds at most), and lets the delay go. On waking it takes the
delay again. It ends with the session's bus. runit has no logind: zzz's own hook
locks there (spark-shell on desktop writes it).
"""
import os
import subprocess
import sys

WAIT = 5


def main(argv):
    if len(argv) < 2:
        sys.stderr.write("sleep_lock.py LOCK-COMMAND...\n")
        return 2
    lock = argv[1:]
    try:
        import dbus
        import dbus.mainloop.glib
        from gi.repository import GLib
    except ImportError:
        sys.stderr.write("sleep_lock.py: python3-dbus and python3-gobject are needed\n")
        return 3
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    try:
        system = dbus.SystemBus()
        manager = dbus.Interface(system.get_object("org.freedesktop.login1", "/org/freedesktop/login1"), "org.freedesktop.login1.Manager")
    except dbus.exceptions.DBusException:
        return 0  # no logind here: nothing to watch
    held = {"fd": None}

    def take():
        if held["fd"] is None:
            try:
                held["fd"] = manager.Inhibit("sleep", "spark-shell", "the desktop locks first", "delay").take()
            except dbus.exceptions.DBusException:
                held["fd"] = None

    def let_go():
        if held["fd"] is not None:
            os.close(held["fd"])
            held["fd"] = None

    def prepare(going):
        if going:
            try:
                subprocess.run(lock, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=WAIT)
            except (OSError, subprocess.TimeoutExpired):
                pass
            let_go()
        else:
            take()

    system.add_signal_receiver(prepare, signal_name="PrepareForSleep", dbus_interface="org.freedesktop.login1.Manager", path="/org/freedesktop/login1")
    take()
    loop = GLib.MainLoop()
    try:
        session = dbus.SessionBus()
        session.call_on_disconnection(lambda *_: loop.quit())
    except dbus.exceptions.DBusException:
        pass
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
