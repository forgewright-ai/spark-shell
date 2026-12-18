#!/usr/bin/env python3
"""The screen's hold (lib/screen_hold.py): the session's org.freedesktop.ScreenSaver.

The holds themselves, on any machine: a cookie for each, let go only by the connection that took it, gone with that
connection, sixteen a connection at most, twelve hours at most. Then the service on a session bus of the test's own
(where this machine has dbus-daemon and Python's D-Bus bindings): a caller's Inhibit starts the helper and names the
caller's own program in the state file, never the name or the reason it sent; UnInhibit by another connection is
refused; the caller leaving the bus lets go; a helper that dies while a hold stands is counted and started again; and
the service ending closes the helper's input."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import skipUnless   # by its bare name: the pre-commit hook reads a dotted decorator as an e-mail address

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("screen_hold", REPO / "lib/screen_hold.py")
screen_hold = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen_hold)

REASON = "canary-reason-4c1d"       # what a caller sends as its reason: found nowhere afterwards
APPLICATION = "canary-app-9e2b"     # and as its own name: never believed


def children_of(parent):
    """-> the pids whose parent is PARENT"""
    found = []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            if int(stat.read_text().rsplit(") ", 1)[1].split()[1]) == parent:
                found.append(int(stat.parent.name))
        except (OSError, IndexError, ValueError):
            continue
    return found


class HoldsStand(unittest.TestCase):
    def test_a_hold_is_let_go_by_its_own_connection_alone(self):
        holds = screen_hold.Holds()
        cookie = holds.take(":1.5", "firefox", 100)
        self.assertNotEqual(cookie, 0)
        self.assertFalse(holds.let_go(":1.9", cookie), "another connection let it go")
        self.assertEqual(len(holds.by_cookie), 1)
        self.assertTrue(holds.let_go(":1.5", cookie))
        self.assertFalse(holds.let_go(":1.5", cookie), "let go twice")
        self.assertEqual(holds.by_cookie, {})

    def test_a_connection_that_leaves_takes_its_holds_with_it_and_no_others(self):
        holds = screen_hold.Holds()
        holds.take(":1.5", "firefox", 100)
        holds.take(":1.5", "firefox", 101)
        kept = holds.take(":1.7", "mpv", 102)
        self.assertEqual(holds.gone(":1.5"), 2)
        self.assertEqual(list(holds.by_cookie), [kept])
        self.assertEqual(holds.gone(":1.5"), 0)

    def test_a_connection_holds_sixteen_at_most(self):
        holds = screen_hold.Holds()
        for _ in range(screen_hold.MOST_EACH):
            holds.take(":1.5", "firefox", 100)
        with self.assertRaises(screen_hold.TooMany):
            holds.take(":1.5", "firefox", 100)
        holds.take(":1.6", "mpv", 100)   # another connection is not counted with it

    def test_a_hold_ends_at_twelve_hours_whatever_its_caller_does(self):
        holds = screen_hold.Holds()
        holds.take(":1.5", "firefox", 1000)
        young = holds.take(":1.5", "firefox", 1000 + 3600)
        self.assertEqual(holds.expire(1000 + screen_hold.MOST_SECONDS - 1), 0)
        self.assertEqual(holds.expire(1000 + screen_hold.MOST_SECONDS), 1)
        self.assertEqual(list(holds.by_cookie), [young])

    def test_the_limit_is_counted_since_boot_and_the_time_told_is_the_walls(self):
        holds = screen_hold.Holds()
        holds.take(":1.5", "firefox", 500, wall=1_800_000_000)
        self.assertEqual(holds.said(), [{"program": "firefox", "since": 1_800_000_000}])
        self.assertEqual(holds.expire(500 + screen_hold.MOST_SECONDS - 1), 0, "the wall's clock was taken for the limit")
        self.assertEqual(holds.expire(500 + screen_hold.MOST_SECONDS), 1)
        first, second = screen_hold.since_boot(), screen_hold.since_boot()
        self.assertGreaterEqual(second, first)

    def test_who_holds_is_one_line_a_program_the_oldest_first(self):
        holds = screen_hold.Holds()
        holds.take(":1.5", "firefox", 300)
        holds.take(":1.5", "firefox", 200)
        holds.take(":1.7", "mpv", 250)
        self.assertEqual(holds.said(), [{"program": "firefox", "since": 200}, {"program": "mpv", "since": 250}])

    def test_the_helper_runs_while_a_hold_stands_and_ends_when_its_input_closes(self):
        with tempfile.TemporaryDirectory() as folder:
            started = Path(folder) / "started"
            helper = screen_hold.Helper(["sh", "-c", 'echo up >> "$0"; cat >/dev/null; echo down >> "$0"', str(started)])
            self.assertTrue(helper.want(False))
            self.assertFalse(started.exists(), "started with nothing held")
            self.assertTrue(helper.want(True))
            self.assertTrue(helper.up())
            self.assertTrue(helper.want(True))
            for _ in range(50):
                if started.exists():
                    break
                time.sleep(0.1)
            self.assertEqual(started.read_text(), "up\n", "one helper for the holds that stand")
            helper.want(False)
            self.assertFalse(helper.up())
            self.assertEqual(started.read_text(), "up\ndown\n", "it ended because its input closed")
            self.assertEqual(helper.ended, 0)

    def test_a_helper_that_dies_while_a_hold_stands_is_counted_and_started_again(self):
        helper = screen_hold.Helper(["sh", "-c", "cat >/dev/null"])
        helper.want(True)
        helper.running.kill()
        helper.running.wait()
        self.assertFalse(helper.up())
        self.assertTrue(helper.want(True))
        self.assertTrue(helper.up())
        self.assertEqual(helper.ended, 1)
        helper.want(False)


def bus_tools():
    try:
        import dbus   # noqa: F401
        from gi.repository import GLib   # noqa: F401
    except Exception:
        return False
    return bool(shutil.which("dbus-daemon"))


@skipUnless(sys.platform.startswith("linux") and bus_tools(), "needs Linux, dbus-daemon and Python's D-Bus bindings")
class ServiceOnABus(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.state, self.helped = self.root / "state.json", self.root / "helped"
        address = "unix:path=%s" % (self.root / "bus")
        self.bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--address=" + address], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.end, self.bus)
        self.env = {**os.environ, "DBUS_SESSION_BUS_ADDRESS": address}
        for _ in range(50):
            if (self.root / "bus").exists():
                break
            time.sleep(0.1)
        helper = ["sh", "-c", 'echo up >> "$0"; cat >/dev/null; echo down >> "$0"', str(self.helped)]
        self.log = open(self.root / "service.log", "w")
        self.addCleanup(self.log.close)
        self.service = subprocess.Popen([sys.executable, "-I", str(REPO / "lib/screen_hold.py"), str(self.state)] + helper, env=self.env, stdout=self.log, stderr=self.log)
        self.addCleanup(self.end, self.service)
        self.until(self.state.exists, "the service to write its state")

    @staticmethod
    def end(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def until(self, read, what, seconds=10):
        for _ in range(seconds * 10):
            if read():
                return
            time.sleep(0.1)
        self.fail("waited %d s for %s; the service said: %s" % (seconds, what, (self.root / "service.log").read_text()))

    def said(self):
        return json.loads(self.state.read_text())

    def caller(self, script):
        """a program of its own on the bus: SCRIPT gets `saver` (the service's interface) and prints what it has to say; it
        stays until its input closes, as a browser stays while its video plays"""
        code = ("import dbus, sys\n"
                "bus = dbus.SessionBus()\n"
                "saver = dbus.Interface(bus.get_object('org.freedesktop.ScreenSaver', '/ScreenSaver'), 'org.freedesktop.ScreenSaver')\n"
                + script + "\nsys.stdout.flush()\nsys.stdin.read()\n")
        return subprocess.Popen([sys.executable, "-I", "-c", code], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def test_a_callers_hold_and_what_ends_it(self):
        first = self.caller("print(int(saver.Inhibit(%r, %r)))" % (APPLICATION, REASON))
        self.addCleanup(self.end, first)
        cookie = int(first.stdout.readline())
        self.assertNotEqual(cookie, 0)
        self.until(lambda: self.said()["helper"] == "up", "the helper to be up")
        program = os.path.basename(os.path.realpath(sys.executable))
        self.assertEqual([held["program"] for held in self.said()["holds"]], [program], "who holds is the caller's own program")
        self.until(lambda: self.helped.exists() and self.helped.read_text() == "up\n", "the helper to start, its word whole")   # the file is there a moment before its word

        # another connection cannot let it go
        other = self.caller("saver.UnInhibit(%d); print('asked')" % cookie)
        self.addCleanup(self.end, other)
        self.assertEqual(other.stdout.readline(), "asked\n")
        time.sleep(0.5)
        self.assertEqual(len(self.said()["holds"]), 1, "another connection let the hold go")

        # the helper dies while the hold stands: counted, and up again within the service's look
        helper_pids = children_of(self.service.pid)   # read from /proc: CI's containers have no pgrep
        self.assertEqual(len(helper_pids), 1, "the service has one child, its helper")
        for pid in helper_pids:
            os.kill(pid, signal.SIGKILL)
        self.until(lambda: self.said()["ended"] >= 1 and self.said()["helper"] == "up", "the helper counted as ended and up again", 15)

        # the caller leaves the bus: its hold goes, and the helper's input closes
        first.stdin.close()
        first.wait(timeout=5)
        self.until(lambda: self.said()["holds"] == [] and self.said()["helper"] == "none", "the hold to go with its caller")

        # nothing a caller sent is kept
        for path in self.root.iterdir():
            if path.is_file():
                text = path.read_text(errors="replace")
                self.assertNotIn(REASON, text, "the reason is kept in %s" % path.name)
                self.assertNotIn(APPLICATION, text, "the name a caller sent is kept in %s" % path.name)

    def test_uninhibit_lets_go_and_the_seventeenth_hold_is_refused(self):
        caller = self.caller(
            "cookies = [int(saver.Inhibit('a', 'b')) for _ in range(%d)]\n"
            "try:\n    saver.Inhibit('a', 'b'); print('taken')\n"
            "except dbus.exceptions.DBusException as refused:\n    print(refused.get_dbus_name())\n"
            "for cookie in cookies:\n    saver.UnInhibit(cookie)\nprint('let go')" % screen_hold.MOST_EACH)
        self.addCleanup(self.end, caller)
        self.assertEqual(caller.stdout.readline(), "org.freedesktop.ScreenSaver.Error.TooMany\n")
        self.assertEqual(caller.stdout.readline(), "let go\n")
        self.until(lambda: self.said()["holds"] == [] and self.said()["helper"] == "none", "every hold let go by UnInhibit")

    def test_the_service_ending_closes_the_helpers_input_and_removes_its_state(self):
        caller = self.caller("print(int(saver.Inhibit('a', 'b')))")
        self.addCleanup(self.end, caller)
        caller.stdout.readline()
        self.until(lambda: self.helped.exists() and self.helped.read_text() == "up\n", "the helper to start, its word whole")
        self.service.terminate()
        self.service.wait(timeout=5)
        self.until(lambda: self.helped.read_text() == "up\ndown\n", "the helper to end with the service")
        self.assertFalse(self.state.exists(), "the state file outlived the service")

    def test_a_second_service_leaves_the_name_to_the_first(self):
        second = subprocess.run([sys.executable, "-I", str(REPO / "lib/screen_hold.py"), str(self.root / "second.json"), "true"], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(second.returncode, 0)
        self.assertIn("another program holds org.freedesktop.ScreenSaver", second.stderr)
        self.assertFalse((self.root / "second.json").exists())


if __name__ == "__main__":
    unittest.main()
