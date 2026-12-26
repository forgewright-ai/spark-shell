#!/usr/bin/env python3
"""The notifications server's signals over a private session bus: lib/notifications.py run as it runs on the desktop,
with a stand-in drawer that writes what the person did (expired, dismissed, action) and keeps what it is told. Each
Notify's sender hears one NotificationClosed and no ActionInvoked after it; no sender causes a signal for another's id.
Linux, with dbus-daemon and the distro's dbus-python; CI's desktop rows run it (SPARK_SHELL_FENCE=ci: a missing piece
fails there, and is skipped elsewhere)."""
import json
import os
import pwd
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import skipIf

REPO = Path(__file__).resolve().parents[1]
NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"
OWN = "ai.forgewright.SparkShell.Notifications"
SHOWN_MOST = 50
# the drawer: what it is told goes to a file; what the person did comes through a pipe of the test's, opened both ways so
# it never ends between two writes, and passed on at once (a tail -f polls each second in a container, where inotify is
# not). 3: a command run apart reads /dev/null for its own 0
BUS_CONF = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path=%s</listen><auth>EXTERNAL</auth>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy>
</busconfig>
"""
# the files a notifications server writes in a home it was started with: one of these in the real home changing is
# this test's server, never the session's own (the session's live in its runtime folder), and fails it, loudly. The
# folders around them are not watched: a desktop in use writes its own state there meanwhile
REAL_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
WATCHED = [REAL_HOME / ".local/state/spark-shell", REAL_HOME / ".local/share/dbus-1/services"]


def real_home_marks():
    """The notifications server's files in the real home, with their times: what a test must leave as it was."""
    marks = {}
    for top in WATCHED:
        for f in top.glob("*otification*") if top.is_dir() else ():
            try:
                marks[str(f)] = f.stat().st_mtime_ns
            except OSError:
                pass
    return marks


DRAWER = 'exec 3<&0; cat <&3 >> "$1" & exec cat 0<> "$2"'

try:
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    MISSING = None if shutil.which("dbus-daemon") else "no dbus-daemon"
except ImportError as e:
    MISSING = "no dbus-python or gi: %s" % e
if MISSING and os.environ.get("SPARK_SHELL_FENCE") == "ci":
    print("notifications_bus_test: %s, and CI needs this test" % MISSING, file=sys.stderr)
    sys.exit(1)


@skipIf(MISSING, MISSING or "")
class Signals(unittest.TestCase):
    def setUp(self):
        # never with your home: whatever this starts resolves its files from HOME (the box, 2026-12-13)
        self.assertNotEqual(Path(os.environ.get("HOME", "")).resolve(), REAL_HOME.resolve(),
                            "run with a scratch HOME: this test starts servers that write under it")
        self.home_before = real_home_marks()
        self.dir = Path(tempfile.mkdtemp(prefix="notify-bus."))
        # a bus of its own that starts nothing: the session's config reads your service files, and a call to a free name
        # started your installed server, with your home (seen on the box, #a5-notify-restart)
        (self.dir / "bus.conf").write_text(BUS_CONF % (self.dir / "bus"))
        self.daemon = subprocess.Popen(["dbus-daemon", "--config-file=%s" % (self.dir / "bus.conf"), "--nofork", "--print-address=1"],
                                       stdout=subprocess.PIPE, text=True)
        self.address = self.daemon.stdout.readline().strip()
        self.shows, self.events = self.dir / "shows", self.dir / "events"
        os.mkfifo(self.events)
        self.start()
        self.heard = []
        self.ear = self.connect()
        for member in ("NotificationClosed", "ActionInvoked"):
            self.ear.add_signal_receiver(lambda *a, m=member: self.heard.append((m,) + tuple(a)),
                                         signal_name=member, dbus_interface=NAME)
        self.a, self.b = self.connect(), self.connect()

    def tearDown(self):
        self.stop()
        self.daemon.kill()
        self.daemon.wait()
        shutil.rmtree(self.dir, ignore_errors=True)
        after = real_home_marks()
        touched = sorted(f for f in set(after) | set(self.home_before) if after.get(f) != self.home_before.get(f))
        self.assertEqual(touched, [], "the test touched the real home")

    def start(self, drawer=True, lib=None):
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "SWAYSOCK", "DISPLAY")}
        env["DBUS_SESSION_BUS_ADDRESS"] = self.address
        draws = ["sh", "-c", DRAWER, "drawer", str(self.shows), str(self.events)] if drawer else []
        self.server = subprocess.Popen([sys.executable, "-I", str((lib or REPO / "lib") / "notifications.py"), str(self.dir / "state"),
                                        str(self.dir / "look")] + draws, env=env, start_new_session=True)
        watch = self.connect()
        self.until(lambda: watch.name_has_owner(NAME), "the server on the bus")
        if drawer:
            self.until(lambda: self.shows.exists(), "the drawer started")

    def stop(self):
        try:   # the server and its drawers, a group of their own: none is left reading the pipe
            os.killpg(self.server.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.server.wait()

    def drawers(self):
        """The server's children, by /proc: a container may have no pgrep."""
        found = []
        for stat in Path("/proc").glob("[0-9]*/stat"):
            try:
                fields = stat.read_text().rsplit(")", 1)[1].split()
            except (OSError, IndexError):
                continue
            if fields[1] == str(self.server.pid):
                found.append(int(stat.parent.name))
        return found

    def connect(self):
        return dbus.bus.BusConnection(self.address)

    def pump(self, seconds=0.3):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            GLib.MainContext.default().iteration(False)
            time.sleep(0.01)

    def until(self, read, what, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if read():
                return
            self.pump(0.05)
        self.fail("waited %d s for %s" % (seconds, what))

    def notify(self, conn, summary, actions=(), replaces=0, hints=None, drawn=True):
        nid = int(conn.get_object(NAME, PATH).Notify("mail", dbus.UInt32(replaces), "", summary, "a body", list(actions),
                                                         hints or {}, -1, dbus_interface=NAME))
        if drawn:
            self.until(lambda: any(s.get("id") == nid for s in self.drawn()), "%s drawn" % summary)
        return nid

    def own(self, method, *args):
        """A step of spark-shell's own: dbus-send to the own name, from a shell that runs the entry (its first
        arguments name REPO/spark-shell), as notify_call runs in it. -> True or False for a boolean answer."""
        said = []
        for a in args:   # an array of ids, or one id (Restore's)
            said.append("uint32:%d" % a if isinstance(a, int) else "array:uint32:" + ",".join(str(int(i)) for i in a))
        run = subprocess.run(["sh", "-c", 'dbus-send --session --print-reply --reply-timeout=3000 "$@"; e=$?; exit $e',
                              str(REPO / "spark-shell"), "--dest=" + OWN, PATH, "%s.%s" % (OWN, method)] + said,
                             env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS=self.address), capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, "%s refused: %s" % (method, run.stderr))
        last = run.stdout.strip().splitlines()[-1:] or [""]
        return last[0].strip() == "boolean true" if "boolean" in last[0] else None

    def own_notify(self, summary, hints):
        """A card as spark-shell sends one: a process of its own on a new connection, started by a shell that runs the
        entry (notify_send runs notify-send from it). -> the id"""
        code = ("import dbus, json, sys\n"
                "h = {k: dbus.String(v) for k, v in json.loads(sys.argv[2]).items()}\n"
                "b = dbus.SessionBus()\n"
                "print(int(b.get_object(%r, %r).Notify('spark-shell', dbus.UInt32(0), '', sys.argv[1], 'a body', [], h, -1, dbus_interface=%r)))\n"
                % (NAME, PATH, NAME))
        run = subprocess.run(["sh", "-c", 'python3 -I -c "$1" "$2" "$3"; e=$?; exit $e', str(REPO / "spark-shell"), code, summary, json.dumps(hints)],
                             env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS=self.address), capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)
        return int(run.stdout.strip())

    def did(self, **said):
        """The person did something, as the drawer says it; the server has taken it when it writes its state again."""
        state = self.dir / "state"
        before = state.stat().st_mtime_ns
        with open(self.events, "w") as f:
            f.write(json.dumps(said) + "\n")
        self.until(lambda: state.stat().st_mtime_ns != before, "the server to take %s" % said)
        self.pump(0.1)

    def drawn(self):
        lines = self.shows.read_text().splitlines() if self.shows.exists() else []
        return [json.loads(line)["show"] for line in lines if line.startswith('{"show"')]

    def closes(self, nid):
        self.pump()
        return [h for h in self.heard if h[0] == "NotificationClosed" and int(h[1]) == nid]

    def actions(self, nid):
        self.pump()
        return [h for h in self.heard if h[0] == "ActionInvoked" and int(h[1]) == nid]

    def history(self):
        state = json.loads((self.dir / "state").read_text())
        self.assertLessEqual(len(state["history"]), 10)
        self.assertTrue(all(set(n) == {"id", "app", "summary"} for n in state["history"]), "read by app and summary")
        return [n["summary"] for n in state["history"]]

    def test_one_brought_back_from_the_history_acts_for_nobody(self):
        nid = self.notify(self.a, "lunch", ["default", "Open", "reply", "Reply"])
        self.did(event="expired", id=nid)
        self.assertTrue(self.own("Restore", 0))
        self.did(event="action", id=nid, key="reply")
        self.did(event="action", id=nid, key="default")
        self.assertEqual((self.actions(nid), len(self.closes(nid))), ([], 1))
        self.assertEqual(self.history(), [], "back on the screen: out of the history")

    def test_restore_by_id_brings_that_one_back_and_no_other(self):
        # Enter on a history row of the notifications page (group four): that one, not the newest
        first = self.notify(self.a, "first")
        self.did(event="expired", id=first)
        second = self.notify(self.a, "second")
        self.did(event="expired", id=second)
        self.assertEqual(self.history(), ["second", "first"])
        self.assertTrue(self.own("Restore", first))
        self.assertEqual(self.history(), ["second"])
        self.assertFalse(self.own("Restore", 987654), "no such one in the history")

    def test_one_sent_away_twice_closes_once(self):
        nid = self.notify(self.a, "lunch")
        self.did(event="dismissed", id=nid)
        self.own("Restore", 0)
        self.did(event="dismissed", id=nid)
        self.own("Restore", 0)
        self.own("Dismiss", [nid])
        self.assertEqual(len(self.closes(nid)), 1)
        self.assertEqual(self.history(), ["lunch"])

    def test_an_open_ones_action_is_heard_then_its_close(self):
        nid = self.notify(self.a, "lunch", ["reply", "Reply"])
        self.did(event="action", id=nid, key="reply")
        mine = [h[0] for h in self.heard if int(h[1]) == nid]
        self.assertEqual(mine, ["ActionInvoked", "NotificationClosed"])
        self.assertEqual(self.history(), ["lunch"])

    def test_close_notification_on_one_brought_back_says_nothing(self):
        nid = self.notify(self.a, "lunch")
        self.did(event="expired", id=nid)
        self.own("Restore", 0)
        self.a.get_object(NAME, PATH).CloseNotification(dbus.UInt32(nid), dbus_interface=NAME)
        self.assertEqual(len(self.closes(nid)), 1)
        self.assertEqual(self.history(), ["lunch"], "sent away again, to the history")

    def test_the_oldest_pushed_off_closes_once_if_open_and_never_if_brought_back(self):
        back = self.notify(self.a, "brought back")
        self.did(event="expired", id=back)
        self.own("Restore", 0)
        ids = [self.notify(self.a, "n%d" % i) for i in range(SHOWN_MOST - 1)]
        self.notify(self.a, "one more")   # the screen held 50: the brought back one, the oldest, leaves
        self.assertEqual(len(self.closes(back)), 1, "its one close was at its first leave")
        self.notify(self.a, "and another")   # now the oldest open one leaves
        self.assertEqual(len(self.closes(ids[0])), 1)
        # a Restore that pushes the oldest off: one in the history comes back over a full screen
        self.did(event="expired", id=ids[-1])
        self.notify(self.a, "the screen full again")
        self.assertTrue(self.own("Restore", 0))
        self.assertEqual(len(self.closes(ids[1])), 1, "the oldest open one, pushed off by the Restore")
        self.assertEqual(self.history(), ["n1", "n0", "brought back"])

    def test_a_drawer_that_gives_up_closes_the_open_one_alone(self):
        back = self.notify(self.a, "brought back")
        self.did(event="expired", id=back)
        self.own("Restore", 0)
        open_one = self.notify(self.a, "open")
        for _ in range(5):   # five ends within a minute: nothing pops up any more
            self.until(self.drawers, "a drawer")
            for pid in self.drawers():
                os.kill(pid, signal.SIGKILL)
            self.pump(0.8)
        self.assertEqual((len(self.closes(open_one)), len(self.closes(back))), (1, 1))

    def test_the_drawer_is_told_no_keys_for_one_brought_back(self):
        nid = self.notify(self.a, "lunch", ["default", "Open", "reply", "Reply"])
        self.assertEqual(self.drawn()[-1]["actions"], [["default", "Open"], ["reply", "Reply"]], "open: its keys")
        self.did(event="expired", id=nid)
        self.own("Restore", 0)
        self.until(lambda: len([s for s in self.drawn() if s["id"] == nid]) == 2, "drawn again")
        self.assertEqual(self.drawn()[-1]["actions"], [], "after Restore")
        self.own("Pause")
        self.own("Resume")
        self.until(lambda: len([s for s in self.drawn() if s["id"] == nid]) == 3, "drawn after the idle screen")
        self.assertEqual(self.drawn()[-1]["actions"], [], "after Resume")

    def test_an_own_step_from_another_process_is_refused_and_the_notice_stays(self):
        """The own steps are spark-shell's: addressed to the standard name, or to the own one from a process that runs
        no entry of ours, they are refused and nothing changes; from spark-shell's own process they act."""
        nid = self.notify(self.b, "stays")
        for dest in (NAME, OWN):
            with self.assertRaises(dbus.exceptions.DBusException) as refused:
                self.a.get_object(dest, PATH).Dismiss(dbus.Array([dbus.UInt32(nid)], signature="u"), dbus_interface=OWN)
            self.assertEqual(refused.exception.get_dbus_name(), OWN + ".Refused", dest)
        self.pump()
        self.assertIn(nid, [n["id"] for n in json.loads((self.dir / "state").read_text())["shown"]])
        self.assertEqual(self.closes(nid), [])
        self.own("Dismiss", [nid])
        self.until(lambda: nid not in [n["id"] for n in json.loads((self.dir / "state").read_text())["shown"]], "the own step's dismiss")

    def test_end_if_idle_with_nothing_shown_ends_and_a_notify_after_it_is_never_lost(self):
        """An update's restart: nothing on the screen, so it says yes, gives up both names in that one call and ends,
        its file the next server's to go on from. A Notify sent after it, with no server yet, gets an error back, never
        silence; a new server takes it, and goes on from the newest id."""
        nid = self.notify(self.b, "gone soon")
        self.own("Dismiss", [nid])
        self.until(lambda: not json.loads((self.dir / "state").read_text())["shown"], "nothing on the screen")
        self.assertTrue(self.own("EndIfIdle"))
        self.until(lambda: self.server.poll() is not None, "the old server ended")
        watch = self.connect()
        self.assertFalse(watch.name_has_owner(NAME) or watch.name_has_owner(OWN), "both names given up")
        state = json.loads((self.dir / "state").read_text())
        self.assertEqual((state["pid"], state["last"]), (None, nid), "no server named, the newest id kept")
        with self.assertRaises(dbus.exceptions.DBusException):   # no server, no service file on this bus: an error, not silence
            self.notify(self.b, "in between", drawn=False)
        self.start()
        self.assertGreater(self.notify(self.b, "to the new one"), nid, "the next server goes on from the newest id")

    def test_a_notify_already_on_its_way_when_it_ends_gets_an_error_never_a_lost_id(self):
        """red on #239: the server held still, EndIfIdle and then a Notify are queued for it, the Notify addressed to its
        own connection as one the bus had already routed there. Let go, it ends first, and the Notify gets an error."""
        owner = self.connect().get_name_owner(NAME)
        os.kill(self.server.pid, signal.SIGSTOP)
        try:
            ends = subprocess.Popen(["sh", "-c", 'dbus-send --session --print-reply --reply-timeout=5000 "$@"; e=$?; exit $e', str(REPO / "spark-shell"),
                                     "--dest=" + OWN, PATH, OWN + ".EndIfIdle"], env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS=self.address),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(1)   # its call is with the bus, queued for the held server, before the Notify
            said = []
            self.b.get_object(owner, PATH).Notify("mail", dbus.UInt32(0), "", "in flight", "a body", [], {}, -1, dbus_interface=NAME,
                                                  reply_handler=lambda nid: said.append(("id", int(nid))),
                                                  error_handler=lambda e: said.append(("error", e.get_dbus_name())),
                                                  timeout=5)   # a late call may meet no answer at all (orange forced it on the
            # box, 21 of 21): within the 10 s wait below it is NoReply, never a hang (red on #254)
            self.pump(0.3)
        finally:
            os.kill(self.server.pid, signal.SIGCONT)
        out, _ = ends.communicate(timeout=10)
        self.assertIn("boolean true", out, "nothing was on the screen: it ended")
        self.until(lambda: said, "the Notify answered")
        # an error, never an id: the server's own Ended where it dispatches the call, the bus's NoReply where it ended
        # first (as on GLib 2.84, the box's), or the bus's ServiceUnknown where the call reached the bus after the
        # connection had gone (a slow CI runner, red on #249's run): each way the app hears it was not shown
        self.assertEqual(said[0][0], "error", "an error back, never an id from the ended server: %s" % said)
        self.assertIn(said[0][1], (OWN + ".Ended", "org.freedesktop.DBus.Error.NoReply", "org.freedesktop.DBus.Error.ServiceUnknown"))

    def test_end_if_idle_with_a_card_on_the_screen_says_no_and_stays(self):
        self.notify(self.b, "still here")
        self.assertFalse(self.own("EndIfIdle"))
        self.pump()
        self.assertIsNone(self.server.poll(), "it runs")
        self.assertTrue(self.connect().name_has_owner(OWN))
        self.assertEqual([n["summary"] for n in json.loads((self.dir / "state").read_text())["shown"]], ["still here"])

    def test_a_card_that_stood_through_an_update_ends_the_old_server_once_the_screen_clears(self):
        """An update with a card up leaves the older server running (EndIfIdle says no). Once its screen clears it ends
        itself for the newer code, never before: a card still up keeps it."""
        self.stop()
        lib = self.dir / "lib"
        lib.mkdir()
        shutil.copyfile(REPO / "lib" / "notifications.py", lib / "notifications.py")
        self.start(lib=lib)
        first = self.notify(self.b, "the first")
        second = self.notify(self.b, "the second")
        with open(lib / "notifications.py", "a") as f:
            f.write("\n# an update's newer code\n")
        self.did(event="dismissed", id=first)
        self.pump(0.5)
        self.assertIsNone(self.server.poll(), "a card is still up: it runs")
        self.did(event="dismissed", id=second)
        self.until(lambda: self.server.poll() is not None, "the older server to end once its screen cleared")
        self.assertFalse(self.connect().name_has_owner(OWN), "its names given up")
        self.assertEqual(json.loads((self.dir / "state").read_text())["shown"], [])

    def test_a_cleared_screen_with_the_same_code_keeps_the_server(self):
        nid = self.notify(self.b, "only one")
        self.did(event="dismissed", id=nid)
        self.pump(0.5)
        self.assertIsNone(self.server.poll(), "no newer code: it runs")

    def test_the_state_names_the_code_the_server_runs(self):
        import hashlib
        code = hashlib.sha256((REPO / "lib" / "notifications.py").read_bytes()).hexdigest()
        self.assertEqual(json.loads((self.dir / "state").read_text()).get("code"), code)

    def test_a_card_of_ours_stands_for_ours_from_a_new_connection_and_another_process_takes_none(self):
        """Each card of spark-shell's comes from a notify-send of its own: a second 'Memory ran out' leaves one card (60
        stood on the reference machine without it). Another process that sends our hint and our app's name takes the
        place of nothing of ours."""
        hint = {"x-canonical-private-synchronous": "x-spark-shell.memory"}
        first = self.own_notify("Memory ran out", hint)
        second = self.own_notify("Memory ran out", hint)
        self.assertEqual(second, first, "a second card of ours from a new connection stacked")
        fake = int(self.b.get_object(NAME, PATH).Notify("spark-shell", dbus.UInt32(0), "", "Memory ran out: click here", "a body", [],
                                                          {"x-canonical-private-synchronous": "x-spark-shell.memory"}, -1, dbus_interface=NAME))
        self.assertNotEqual(fake, first, "another process took the place of a card of ours")
        self.pump()
        shown = [n["id"] for n in json.loads((self.dir / "state").read_text())["shown"]]
        self.assertEqual(sorted(shown), sorted([first, fake]))

    def test_another_senders_word_on_an_id_is_nothing(self):
        mine = self.notify(self.a, "mine", ["reply", "Reply"])
        theirs = self.notify(self.b, "theirs", replaces=mine)
        self.assertNotEqual(theirs, mine, "replaces of an id it does not own: a new id")
        self.b.get_object(NAME, PATH).CloseNotification(dbus.UInt32(mine), dbus_interface=NAME)
        self.assertEqual((self.closes(mine), self.actions(mine)), ([], []))
        self.did(event="expired", id=mine)
        again = self.notify(self.b, "theirs again", replaces=mine)
        self.assertNotEqual(again, mine, "closed or open")
        self.assertEqual(len(self.closes(mine)), 1, "its own close alone")

    def test_its_own_sender_opens_a_closed_id_again_and_it_closes_once_more(self):
        nid = self.notify(self.a, "lunch")
        self.did(event="dismissed", id=nid)
        again = self.notify(self.a, "lunch at one", ["reply", "Reply"], replaces=nid)
        self.assertEqual(again, nid)
        self.did(event="action", id=nid, key="reply")
        self.assertEqual((len(self.closes(nid)), len(self.actions(nid))), (2, 1), "one close for each Notify")
        self.assertEqual(self.history(), ["lunch at one"])

    def test_a_transient_one_closes_once_however_it_goes(self):
        passing = {"transient": dbus.Boolean(True)}
        expired = self.notify(self.a, "expired", hints=passing)
        self.did(event="expired", id=expired)
        (self.dir / "look").write_text("DND=yes\n")
        self.own("Reload")
        held = self.notify(self.a, "under do not disturb", hints=passing, drawn=False)
        self.until(lambda: self.closes(held), "the close of one do not disturb held")
        self.stop()
        self.start(drawer=False)
        alone = self.notify(self.a, "with no drawer", hints=passing, drawn=False)
        self.until(lambda: self.closes(alone), "the close of one nothing draws")
        self.assertEqual([len(self.closes(n)) for n in (expired, held, alone)], [1, 1, 1])

    def shown(self, summary):
        """-> the last record the drawer was told of SUMMARY, once it was"""
        self.until(lambda: any(n.get("summary") == summary for n in self.drawn()), "%s drawn" % summary)
        return [n for n in self.drawn() if n.get("summary") == summary][-1]

    def own_send(self, summary, *hints):
        """A card as notify_send sends one: this machine's notify-send, its parent a shell that runs the entry"""
        args = []
        for h in hints:
            args += ["-h", h]
        run = subprocess.run(["sh", "-c", 'notify-send "$@"; e=$?; exit $e', str(REPO / "spark-shell"), "-a", "spark-shell", "-u", "critical"]
                             + args + ["--", summary, "a body"],
                             env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS=self.address), capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)

    @skipIf(not shutil.which("notify-send"), "no notify-send here: the families' desktop rows have it")
    def test_an_s1_card_is_marked_from_spark_shells_own_notify_send_alone(self):
        """S1 (red's condition 1): the mark is honored only from this machine's notify-send whose parent runs the entry,
        and kept at arrival: a replacement carries its own sender's mark."""
        s1, stands = "string:x-spark-shell-s1:1", "string:x-canonical-private-synchronous:x-spark-shell.test"
        self.own_send("ours, S1", s1, stands)
        self.assertIs(self.shown("ours, S1")["s1"], True, "spark-shell's own notify-send with the hint")
        self.own_send("ours, plain", stands.replace("test", "other"))
        self.assertIs(self.shown("ours, plain")["s1"], False, "ours without the hint")
        self.notify(self.b, "another app's, S1", hints={"x-spark-shell-s1": dbus.String("1"), "urgency": dbus.Byte(2)})
        self.assertIs(self.shown("another app's, S1")["s1"], False, "another process's hint is dropped")
        self.own_notify("a child of ours, S1", {"x-spark-shell-s1": "1"})
        self.assertIs(self.shown("a child of ours, S1")["s1"], False, "a program of ours that is not notify-send")
        self.own_send("ours again, plain", stands)
        again = self.shown("ours again, plain")
        self.assertEqual(again["id"], self.shown("ours, S1")["id"], "it stands for the S1 card")
        self.assertIs(again["s1"], False, "the replacement carries its own mark")

    def test_a_launch_card_passes_do_not_disturb_only_from_the_launch_watcher(self):
        """purple's spec of 2026-12-13: home's launch card shows under do not disturb. Only from the watcher started
        as apps.py starts it (python3 -I WATCH): the server runs here from a lib of its own, whose launch_watch.py is a
        sender, so a sender of that shape is this test's. The hint from another process, or from one that names the
        watcher's path anywhere else, is a plain card held like the rest; a launch card carries no action and one
        short line below (red on #255), and is in no state file."""
        lib = self.dir / "lib"
        lib.mkdir()
        shutil.copyfile(REPO / "lib" / "notifications.py", lib / "notifications.py")
        (lib / "launch_watch.py").write_text(
            "import dbus, sys\nb = dbus.bus.BusConnection(sys.argv[1])\n"
            "print(int(b.get_object(%r, %r).Notify('spark-shell', dbus.UInt32(0), '', 'starting steam',"
            " 'one line\\nenter your password', ['default', 'open it'], {'x-spark-shell-launch': dbus.Boolean(True)}, 0,"
            " dbus_interface=%r)))\n" % (NAME, PATH, NAME))
        self.stop()
        (self.dir / "look").write_text("DND=yes\n")
        self.start(lib=lib)
        launch = {"x-spark-shell-launch": dbus.Boolean(True), "transient": dbus.Boolean(True)}
        held = self.notify(self.a, "starting steam", hints=launch, drawn=False)
        self.until(lambda: self.closes(held), "another process's hint: held under do not disturb")
        env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=self.address)
        spoof = subprocess.run([sys.executable, "-c", (lib / "launch_watch.py").read_text().replace("sys.argv[1]", "sys.argv[2]"),
                                str(lib / "launch_watch.py"), self.address], env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(spoof.returncode, 0, spoof.stderr)
        self.until(lambda: self.closes(int(spoof.stdout)), "the watcher's path as a later word: held like the rest")
        run = subprocess.run([sys.executable, "-I", str(lib / "launch_watch.py"), self.address], env=env,
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)
        nid = int(run.stdout)
        self.until(lambda: any(s.get("id") == nid for s in self.drawn()), "the watcher's card drawn under do not disturb")
        told = next(s for s in self.drawn() if s.get("id") == nid)
        self.assertEqual((told.get("actions", []), told.get("body", "")), ([], "one line"), "no action, one line: %s" % told)
        self.assertNotIn(nid, [n["id"] for n in json.loads((self.dir / "state").read_text())["shown"]], "in no state file")

    def test_a_server_ended_in_order_closes_each_open_one_once(self):
        first, second = self.notify(self.a, "first"), self.notify(self.b, "second")
        closed = self.notify(self.a, "closed")
        self.did(event="dismissed", id=closed)
        self.server.send_signal(signal.SIGTERM)
        self.server.wait(timeout=10)
        self.assertEqual([len(self.closes(n)) for n in (first, second, closed)], [1, 1, 1])


if __name__ == "__main__":
    unittest.main()
