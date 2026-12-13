#!/usr/bin/env python3
"""The desktop locked around a sleep, under logind (systemd, elogind).

  sleep_lock.py LOCK OWED WAKE     three command lines, each run by sh

logind freezes the session before its sleep hooks run, so the lock has to come
first, from inside the session: this takes a delay lock on sleep, and when logind
says the machine is about to sleep (PrepareForSleep true) it runs LOCK and waits
for it (4 seconds at most). A lock that did not come up is owed: OWED is run (1
second at most), which records it and turns the screens off, and the delay is let
go either way: logind lets a delay stand 5 seconds in all, and the machine sleeps
as asked. On waking it takes the delay again and runs WAKE, which locks first
when no lock is up. It ends with the session's bus. runit has no logind: zzz's
own hooks do the same there (spark-shell on desktop writes them).
"""
import os
import subprocess
import sys

WAIT = 4
OWED = 1
WAKE = 30


def run(command, seconds):
    """COMMAND by sh, SECONDS at most -> whether it ended well in that time."""
    try:
        done = subprocess.run(["sh", "-c", command], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=seconds)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def main(argv):
    if len(argv) != 4:
        sys.stderr.write("sleep_lock.py LOCK OWED WAKE\n")
        return 2
    lock, owed, wake = argv[1:]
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
            if not run(lock, WAIT):
                run(owed, OWED)
            let_go()
        else:
            take()
            run(wake, WAKE)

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
