#!/usr/bin/env python3
"""The lock before a sleep under logind: lib/sleep_lock.py run as the desktop runs it, against a stand-in for logind's
manager on a private bus (a dbus-daemon of the test's own, given as the system bus). The stand-in hands out the delay
as logind does, a descriptor the holder closes to let the sleep go, and says when each one is let go.
Linux, with dbus-daemon and the distro's dbus-python; CI's desktop rows run it (SPARK_SHELL_FENCE=ci: a missing piece
fails there, and is skipped elsewhere)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import skipIf

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import sleep_lock  # noqa: E402   the wait it gives a lock, read from the program itself

LOGIND = "org.freedesktop.login1"
MANAGER = r'''
import os, sys, threading
import dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True)
log = open(sys.argv[1], "a", buffering=1)
def let_go(end):
    os.read(end, 1)   # the holder closed its end: the sleep may go
    log.write("let go\n")
class Manager(dbus.service.Object):
    @dbus.service.method("org.freedesktop.login1.Manager", in_signature="ssss", out_signature="h")
    def Inhibit(self, what, who, why, mode):
        ours, theirs = os.pipe()
        log.write("delay taken: %s %s\n" % (what, mode))
        threading.Thread(target=let_go, args=(ours,), daemon=True).start()
        handed = dbus.types.UnixFd(theirs)
        os.close(theirs)
        return handed
    @dbus.service.signal("org.freedesktop.login1.Manager", signature="b")
    def PrepareForSleep(self, going):
        log.write("sleep %d\n" % going)
    @dbus.service.method("org.freedesktop.login1.Manager", in_signature="b")
    def Say(self, going):
        self.PrepareForSleep(going)
bus = dbus.SessionBus()
name = dbus.service.BusName("org.freedesktop.login1", bus)
Manager(bus, "/org/freedesktop/login1")
GLib.MainLoop().run()
'''

try:
    import dbus
    MISSING = None if shutil.which("dbus-daemon") else "no dbus-daemon"
    if not MISSING:
        import gi.repository.GLib  # noqa: F401   sleep_lock.py and the stand-in need it
except ImportError as e:
    MISSING = "no dbus-python or gi: %s" % e
if MISSING and os.environ.get("SPARK_SHELL_FENCE") == "ci":
    print("sleep_lock_test: %s, and CI needs this test" % MISSING, file=sys.stderr)
    sys.exit(1)


@skipIf(MISSING, MISSING or "")
class LockBeforeSleep(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="sleep-lock."))
        self.log, self.locked, self.pid = self.dir / "log", self.dir / "locked", self.dir / "lock.pid"
        self.daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1",
                                        "--address=unix:path=%s" % (self.dir / "bus")], stdout=subprocess.PIPE, text=True)
        address = self.daemon.stdout.readline().strip()
        self.env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "SWAYSOCK", "DISPLAY")}
        self.env.update(DBUS_SESSION_BUS_ADDRESS=address, DBUS_SYSTEM_BUS_ADDRESS=address)
        self.manager = subprocess.Popen([sys.executable, "-I", "-c", MANAGER, str(self.log)], env=self.env)
        self.bus = dbus.bus.BusConnection(address)
        self.until(lambda: self.bus.name_has_owner(LOGIND), "the stand-in manager on the bus")
        self.say = dbus.Interface(self.bus.get_object(LOGIND, "/org/freedesktop/login1"), LOGIND + ".Manager").Say
        self.watcher = None

    def tearDown(self):
        for p in (self.watcher, self.manager, self.daemon):
            if p is not None:
                p.kill()
                p.wait()
        self.daemon.stdout.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def until(self, read, what, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if read():
                return
            time.sleep(0.05)
        self.fail("waited %d s for %s; the manager's log: %s" % (seconds, what, self.lines()))

    def lines(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def watch(self, lock):
        """lib/sleep_lock.py with LOCK as its lock command, once it holds its delay. Its two other commands say their word in the steps file."""
        self.steps = self.dir / "steps"
        said = 'echo %%s >> "%s"' % self.steps
        self.watcher = subprocess.Popen([sys.executable, "-I", str(REPO / "lib" / "sleep_lock.py"), lock, said % "owed", said % "wake"],
                                        env=self.env, stdin=subprocess.DEVNULL)
        self.until(lambda: self.lines() == ["delay taken: sleep delay"], "the delay taken at its start")

    def stepped(self):
        return self.steps.read_text().split() if self.steps.exists() else []

    def test_the_lock_runs_before_the_delay_is_let_go_and_on_waking_the_delay_is_taken_again_and_the_wake_step_runs(self):
        self.watch('echo locked > "%s"' % self.locked)
        self.say(True)
        self.until(lambda: "let go" in self.lines(), "the delay let go")
        self.assertTrue(self.locked.exists(), "the delay went before the lock ran")
        self.assertEqual(self.lines(), ["delay taken: sleep delay", "sleep 1", "let go"])
        self.assertEqual(self.stepped(), [], "a lock that came up owes nothing")
        self.say(False)
        self.until(lambda: self.stepped() == ["wake"], "the wake step")
        self.assertEqual(self.lines().count("delay taken: sleep delay"), 2, "the delay is taken again before the wake step ends")

    def test_a_lock_that_fails_is_owed_before_the_delay_is_let_go(self):
        self.watch("exit 1")
        self.say(True)
        self.until(lambda: "let go" in self.lines(), "the delay let go")
        self.assertEqual(self.stepped(), ["owed"], "the delay went before the lock was said to be owed")
        self.say(False)
        self.until(lambda: self.stepped() == ["owed", "wake"], "the wake step after a lock that was owed")

    def test_a_lock_that_hangs_is_cut_at_its_wait_ended_and_owed_inside_logind_s_five_seconds(self):
        self.watch('echo $$ > "%s"; exec sleep 60' % self.pid)
        began = time.monotonic()
        self.say(True)
        self.until(lambda: "let go" in self.lines(), "the delay let go", sleep_lock.WAIT + 10)
        took = time.monotonic() - began
        self.assertGreaterEqual(took, sleep_lock.WAIT - 0.5, "the delay went before the lock had its wait")
        self.assertLess(took, 5 + 1, "the lock and its owed word held the sleep past the five seconds logind gives a delay")
        self.assertLessEqual(sleep_lock.WAIT + sleep_lock.OWED, 5)
        self.assertEqual(self.stepped(), ["owed"])
        hung = int(self.pid.read_text())
        self.until(lambda: not Path("/proc/%d" % hung).exists(), "the lock that hung ended")

    def test_no_delay_is_let_go_while_the_machine_stays_awake(self):
        self.watch('echo locked > "%s"' % self.locked)
        time.sleep(1)
        self.assertEqual(self.lines(), ["delay taken: sleep delay"])
        self.assertFalse(self.locked.exists(), "the lock ran with no sleep said")
        self.assertEqual(self.stepped(), [])


if __name__ == "__main__":
    unittest.main()
