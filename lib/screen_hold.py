#!/usr/bin/env python3
"""screen_hold.py STATE HELPER... -- the session's org.freedesktop.ScreenSaver: a program that plays a video asks it to
hold the screen (Inhibit), and lets go when the video stops (UnInhibit).

While any hold stands, HELPER runs: it holds the compositor's own idle inhibitor for as long as its input stays open,
so the idle screen's timer and the lock's do not fire, and both start again from zero when the last hold goes. This
program decides nothing about idle itself. If it ends, the helper's input closes with it and the timers run again:
a hold never outlives what keeps it.

A hold ends at UnInhibit by the connection that took it, when that connection leaves the bus, or after MOST_SECONDS,
whichever comes first. The limit is counted on the clock since boot: setting the time back does not stretch a hold, and
the hours a machine sleeps count, so a hold never waits out a night asleep; a connection holds MOST_EACH at most. Who holds is the caller's own program, read from its
process, never the name it sends. The reason a caller sends is read and dropped: it is kept nowhere.

STATE is written whole at each change, for `spark-shell desktop hold` and check to read: who holds and since when,
and whether the helper is up."""
import json
import os
import secrets
import subprocess
import sys
import time

NAME = "org.freedesktop.ScreenSaver"
PATHS = ("/ScreenSaver", "/org/freedesktop/ScreenSaver")   # browsers ask the first, the specification names the second
PROCESS_NAME = b"spark-hold"
MOST_SECONDS = 12 * 3600
MOST_EACH = 16


def since_boot():
    """-> seconds since the machine started, the time asleep counted: a clock nobody can set (where the system has none
    that counts sleep, the one that only runs awake)"""
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


class TooMany(Exception):
    """A connection that holds MOST_EACH already."""


class Holds:
    """The holds that stand: each by its cookie, with the connection that took it, its program, when it began by the
    clock since boot (the limit's) and by the wall's clock (what a person is told)."""

    def __init__(self):
        self.by_cookie = {}

    def take(self, owner, program, now, wall=None):
        """NOW: by the clock since boot. WALL: the time of day it began, for the person; NOW where none is given"""
        if sum(1 for held in self.by_cookie.values() if held["owner"] == owner) >= MOST_EACH:
            raise TooMany()
        cookie = 0
        while cookie == 0 or cookie in self.by_cookie:
            cookie = secrets.randbits(32)
        self.by_cookie[cookie] = {"owner": owner, "program": program, "born": now, "since": now if wall is None else wall}
        return cookie

    def let_go(self, owner, cookie):
        """-> whether OWNER held COOKIE: another connection's cookie is not its to let go"""
        held = self.by_cookie.get(cookie)
        if held is None or held["owner"] != owner:
            return False
        del self.by_cookie[cookie]
        return True

    def gone(self, owner):
        """-> how many holds went with the connection OWNER"""
        mine = [cookie for cookie, held in self.by_cookie.items() if held["owner"] == owner]
        for cookie in mine:
            del self.by_cookie[cookie]
        return len(mine)

    def expire(self, now):   # NOW by the clock since boot
        """-> how many holds reached MOST_SECONDS and went"""
        old = [cookie for cookie, held in self.by_cookie.items() if now - held["born"] >= MOST_SECONDS]
        for cookie in old:
            del self.by_cookie[cookie]
        return len(old)

    def said(self):
        """-> who holds, the oldest first: [{"program": NAME, "since": SECONDS}], one line a program"""
        first = {}
        for held in self.by_cookie.values():
            if held["program"] not in first or held["since"] < first[held["program"]]:
                first[held["program"]] = held["since"]
        return [{"program": program, "since": int(since)} for program, since in sorted(first.items(), key=lambda item: item[1])]


class Helper:
    """HELPER while holds stand: started at the first, its input closed at the last. It ends when its input closes."""

    def __init__(self, command):
        self.command, self.running, self.ended = command, None, 0   # ended: how often it ended while holds stood

    def up(self):
        return self.running is not None and self.running.poll() is None

    def want(self, held):
        """HELD: whether any hold stands. -> whether what is wanted is so"""
        if not held:
            if self.running is not None:
                try:
                    self.running.stdin.close()
                except OSError:
                    pass
                try:
                    self.running.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.running.kill()
                    self.running.wait()
                self.running = None
            return True
        if self.up():
            return True
        if self.running is not None:   # it ended while holds stood: counted and said, and started again
            self.ended += 1
            self.running = None
        try:
            self.running = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)   # its last words go where this service's do: the log check reads
        except OSError:
            self.ended += 1
            return False
        return True


def write_state(path, holds, helper):
    """STATE, whole: {"pid": this process, "holds": [...], "helper": "none" | "up" | "down", "ended": how often the helper
    ended while holds stood}; private to the person"""
    how = "none" if not holds.by_cookie else ("up" if helper.up() else "down")
    text = json.dumps({"pid": os.getpid(), "holds": holds.said(), "helper": how, "ended": helper.ended}) + "\n"
    new = path + ".new"
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
        out.write(text)
    os.replace(new, path)


def program_of(pid):
    """-> the name of the program process PID runs, from the kernel's own word; "a program" where that cannot be read"""
    try:
        return os.path.basename(os.readlink("/proc/%d/exe" % pid)).replace(" (deleted)", "") or "a program"
    except (OSError, ValueError):
        return "a program"


def name_process():
    try:
        import ctypes
        ctypes.CDLL(None, use_errno=True).prctl(15, PROCESS_NAME, 0, 0, 0)   # PR_SET_NAME
    except (OSError, AttributeError):
        pass


def serve(state_path, helper_command):
    import dbus
    import dbus.service
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    try:
        name = dbus.service.BusName(NAME, bus, do_not_queue=True)
    except dbus.exceptions.NameExistsException:
        print("screen hold: another program holds %s and answers it" % NAME, file=sys.stderr)
        return 0
    daemon = dbus.Interface(bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"), "org.freedesktop.DBus")
    holds, helper, loop = Holds(), Helper(helper_command), GLib.MainLoop()

    def changed():
        helper.want(bool(holds.by_cookie))
        write_state(state_path, holds, helper)

    class Saver(dbus.service.Object):
        @dbus.service.method(NAME, in_signature="ss", out_signature="u", sender_keyword="sender")
        def Inhibit(self, application, reason, sender=None):   # both read and dropped: who holds is the caller's own process
            try:
                program = program_of(int(daemon.GetConnectionUnixProcessID(sender)))
            except dbus.exceptions.DBusException:
                program = "a program"
            try:
                cookie = holds.take(str(sender), program, since_boot(), time.time())
            except TooMany:
                raise dbus.exceptions.DBusException("this connection holds %d already" % MOST_EACH, name=NAME + ".Error.TooMany")
            changed()
            return dbus.UInt32(cookie)

        @dbus.service.method(NAME, in_signature="u", out_signature="", sender_keyword="sender")
        def UnInhibit(self, cookie, sender=None):
            if holds.let_go(str(sender), int(cookie)):
                changed()

    served = [Saver(bus, path) for path in PATHS]

    def owner_changed(changed_name, old, new):
        if new == "" and str(changed_name).startswith(":") and holds.gone(str(changed_name)):
            changed()

    def tick():
        expired = holds.expire(since_boot())
        if expired or (holds.by_cookie and not helper.up()):
            changed()
        return True

    bus.add_signal_receiver(owner_changed, signal_name="NameOwnerChanged", dbus_interface="org.freedesktop.DBus", path="/org/freedesktop/DBus")
    GLib.timeout_add_seconds(5, tick)
    for stop in (15, 2, 1):   # TERM, INT, HUP: the loop ends, so the helper's input closes and the state file goes
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, stop, lambda: loop.quit() or False)
    write_state(state_path, holds, helper)
    try:
        loop.run()
    finally:
        helper.want(False)
        try:
            os.remove(state_path)
        except OSError:
            pass
        del served, name
    return 0


def main(argv):
    if len(argv) < 3:
        print("usage: screen_hold.py STATE HELPER...", file=sys.stderr)
        return 2
    name_process()
    return serve(argv[1], argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
