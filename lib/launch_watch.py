#!/usr/bin/env python3
"""A launch from home, watched until its first window (the card "A program that starts slowly shows nothing until its
first window", purple's spec of 2026-12-13).

  python3 -I lib/launch_watch.py ID MODE

lib/apps.py starts it for a launch. It starts the entry itself, so the program is its child and its exit is known,
and it is the subreaper of what the program starts, so a launcher that hands off and exits leaves its children here.
It says {"pid": N} (0 where GIO says no pid: a New window action, a D-Bus activated app) or {"error": WORDS} on its
stdout, then reads apps.py's word on its stdin: "confirmed" when apps.py saw the window, else it watches.

Watching: one card on the session's notifications, "starting NAME", replaced in place, transient (never in the
history or a file), no sound, shown under do not disturb (the server lets this file's card through: it answers the
person's own action). It ends at the first window of the launch (the entry's app id or X11 class, or a window whose
process descends from this one), when the program fails before any window, at two minutes with no process of the
launch alive, or at ten minutes; at two minutes with one alive the card says it is still starting. One watcher an app
id: a second launch of the same app leaves the card to the first. The session's end ends it. Nothing is left in the
runtime folder.
"""
import ctypes as C
import fcntl
import hashlib
import json
import os
import select
import signal
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python3 -I has no lib on its path
import compositor  # noqa: E402
from spark_lang import session_env, tr  # noqa: E402

NONE_AFTER = 120      # seconds: with no process of the launch alive by then, no window is coming
MOST = 600            # seconds: the card's longest stay, a process alive or not
TICK = 1.0            # seconds between looks at the processes and the session
PR_SET_CHILD_SUBREAPER = 36
G_SPAWN_DO_NOT_REAP_CHILD, G_SPAWN_SEARCH_PATH = 2, 4


def session_over():
    """Over when nobody listens on the compositor's socket: its file is gone, or a connection is refused (#252's
    question). One that is there counts as alive however slow."""
    name = os.environ.get("WAYLAND_DISPLAY", "")
    if not name:
        return True
    path = name if os.path.isabs(name) else os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), name)
    if not os.path.exists(path):
        return True
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(2)
    try:
        s.connect(path)
    except ConnectionRefusedError:
        return True
    except OSError:
        return False
    finally:
        s.close()
    return False


def ancestors(pid, most=64):
    """-> the pids above PID, nearest first, read from /proc."""
    out = []
    while pid > 1 and len(out) < most:
        try:
            with open("/proc/%d/stat" % pid) as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
        out.append(pid)
    return out


class Events:
    """The compositor's window events, from swaymsg's subscribe: JSON objects one after another."""

    def __init__(self, argv=None):
        self.proc = subprocess.Popen(argv or compositor.argv("-t", "subscribe", "-m", '["window"]'),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.buf, self.ended = "", False
        self.dec = json.JSONDecoder()

    def poll(self, timeout):
        """-> the events that came within TIMEOUT seconds; sets ended when the stream did."""
        if self.ended:
            time.sleep(timeout)
            return []
        ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not ready:
            return []
        chunk = os.read(self.proc.stdout.fileno(), 65536)
        if not chunk:
            self.ended = True
            return []
        self.buf += chunk.decode("utf-8", "replace")
        out = []
        while True:
            text = self.buf.lstrip()
            try:
                obj, end = self.dec.raw_decode(text)
            except ValueError:
                self.buf = text
                return out
            self.buf = text[end:]
            if isinstance(obj, dict):
                out.append(obj)

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        except (OSError, subprocess.SubprocessError):
            pass


class Card:
    """The one card, on the session's notifications: replaced in place, closed at the end."""

    def __init__(self, bus=None):
        import dbus
        self.dbus = dbus
        bus = bus or dbus.SessionBus()
        self.iface = dbus.Interface(bus.get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications"),
                                    "org.freedesktop.Notifications")
        self.nid = 0

    def say(self, text, stay=True, body=""):
        hints = {"transient": self.dbus.Boolean(True), "suppress-sound": self.dbus.Boolean(True),
                 "x-spark-shell-launch": self.dbus.Boolean(True), "urgency": self.dbus.Byte(1)}
        self.nid = int(self.iface.Notify("spark-shell", self.dbus.UInt32(self.nid), "", text, body, [], hints,
                                         self.dbus.Int32(0 if stay else -1), timeout=5))

    def close(self):
        if self.nid:
            try:
                self.iface.CloseNotification(self.dbus.UInt32(self.nid), timeout=5)
            except self.dbus.DBusException:
                pass


class Watch:
    """The watch itself: NAME the app's name as home says it, IDS its app id and X11 class, PID the program (0: none
    known), BEFORE the windows that were there. card(text, stay, body) and close() show it (the text short: a card is thirty
    cells wide, so what follows it goes on the line below); events(timeout) brings window
    events; over() says the session ended; clock() the time. APART: the watcher's own children (the event reader), which
    are no process of the launch."""

    def __init__(self, name, ids, pid, before, card, close, events, over, clock=time.monotonic,
                 none_after=NONE_AFTER, most=MOST, tick=TICK, apart=()):
        self.name, self.ids, self.pid, self.before = name, {i for i in ids if i}, pid, set(before)
        self.card, self.close, self.events, self.over, self.clock = card, close, events, over, clock
        self.none_after, self.most, self.tick, self.apart = none_after, most, tick, set(apart)
        self.status = None        # the program's exit, once reaped
        self.alive = pid > 0      # a process of the launch: the program, or one it left to this subreaper
        self.still = False

    def ours(self, con):
        if con.get("id") in self.before:
            return False
        if con.get("app_id") in self.ids or (con.get("window_properties") or {}).get("class") in self.ids:
            return True
        pid = con.get("pid") or 0
        return bool(pid) and (pid == self.pid or os.getpid() in ancestors(pid))

    def reap(self):
        """Every child that ended is reaped; the program's own exit is kept; alive says whether any process is left."""
        if not self.pid:
            return
        while True:
            try:
                pid, st = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                self.alive = False
                return
            if pid == 0:
                self.alive = self.left()
                return
            if pid == self.pid:
                self.status = os.waitstatus_to_exitcode(st)

    def left(self):
        """Whether a child is left that is not one of the watcher's own; yes when /proc cannot say."""
        if not self.apart:
            return True
        me = os.getpid()
        try:
            pids = [int(n) for n in os.listdir("/proc") if n.isdigit()]
        except OSError:
            return True
        for pid in pids:
            if pid in self.apart:
                continue
            try:
                with open("/proc/%d/stat" % pid) as f:
                    if int(f.read().rsplit(")", 1)[1].split()[1]) == me:
                        return True
            except (OSError, ValueError, IndexError):
                continue
        return False

    def run(self):
        """-> how it ended: window, failed, done, none, most or over."""
        start = self.clock()
        self.card(tr("starting %s") % self.name, True)
        while True:
            for e in self.events(self.tick):
                if self.ours(e.get("container") or {}):
                    self.close()
                    return "window"
            if self.events_ended() or self.over():
                self.close()
                return "over"
            self.reap()
            if self.status is not None and self.status != 0:
                code = self.status if self.status > 0 else 128 - self.status
                self.card(tr("%s ended (status %s)") % (self.name, code), False, tr("before a window opened"))
                return "failed"
            if self.status == 0 and not self.alive:
                self.close()
                return "done"
            held = self.clock() - start
            if held >= self.most:
                self.close()
                return "most"
            if held >= self.none_after:
                if not self.alive:
                    self.card(tr("%s opened no window") % self.name, False, tr("in 2 minutes"))
                    return "none"
                if not self.still:
                    self.still = True
                    self.card(tr("%s is still starting") % self.name, True)

    def events_ended(self):
        return getattr(self.events, "ended", False)


def lock_for(app_id):
    """-> the open lock file that makes this the one watcher of APP_ID, or None when another holds it."""
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    if not run or not os.path.isdir(run):
        return None
    path = os.path.join(run, "spark-shell-launch-%s" % hashlib.sha256(app_id.encode()).hexdigest()[:16])
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return (fd, path)


def launch(ident, mode):
    """The entry started here -> (the app's record, the program's pid or 0, the windows there before)."""
    import apps
    session_env()   # the language chosen since the session started, for the program
    d = apps.Desktop()
    pids = []
    cb_type = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_void_p)
    on_pid = cb_type(lambda _info, pid, _data: pids.append(pid))
    d.gio.g_desktop_app_info_launch_uris_as_manager.restype = C.c_int
    d.gio.g_desktop_app_info_launch_uris_as_manager.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.c_int, C.c_void_p,
                                                                C.c_void_p, cb_type, C.c_void_p,
                                                                C.POINTER(C.POINTER(apps.GError))]
    info = d.entry(ident)
    context = None
    try:
        app = d.record(info)
        before = []
        if compositor.session():
            try:
                before = [w["id"] for w in apps.windows(apps.window_tree())]
            except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
                pass
        context = d.gio.g_app_launch_context_new()
        if mode == "new":
            if not app["new_window"]:
                raise RuntimeError(tr("this app does not declare a New window action"))
            d.gio.g_desktop_app_info_launch_action(info, app["new_window"].encode(), context)
        else:
            error = C.POINTER(apps.GError)()
            ok = d.gio.g_desktop_app_info_launch_uris_as_manager(info, None, context, G_SPAWN_SEARCH_PATH | G_SPAWN_DO_NOT_REAP_CHILD,
                                                                 None, None, on_pid, None, C.byref(error))
            if not ok:
                message = d.text(error.contents.message) if error else tr("the desktop launcher refused this request")
                if error:
                    d.glib.g_error_free(error)
                raise RuntimeError(message)
        return app, (pids[0] if pids else 0), before
    finally:
        if context:
            d.gobject.g_object_unref(context)
        d.gobject.g_object_unref(info)


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    ident, mode = argv[1], argv[2]
    try:
        C.CDLL(None).prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)
    except (OSError, AttributeError):
        pass
    # the word with apps.py on the first descriptors; the program gets nothing of them
    said, heard = os.fdopen(os.dup(1), "w"), os.fdopen(os.dup(0), "r")
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    os.close(null)
    try:
        app, pid, before = launch(ident, mode)
    except (ValueError, RuntimeError, OSError) as e:
        said.write(json.dumps({"error": str(e)[:1000]}) + "\n")
        said.close()
        return 1
    said.write(json.dumps({"pid": pid}) + "\n")
    said.close()
    ready, _, _ = select.select([heard], [], [], 10)
    word = heard.readline().strip() if ready else ""
    heard.close()
    if word == "confirmed" or not compositor.session() or session_over():
        return 0
    app_id = app["id"].removesuffix(".desktop")
    held = lock_for(app_id)
    if held is None:
        return 0
    events = card = None
    try:
        card = Card()
        events = Events()
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        Watch(app["name"].lower(), {app_id, app["wm_class"]}, pid, before, card.say, card.close, events.poll,
              session_over, apart={events.proc.pid}).run()
    except SystemExit:
        if card:
            card.close()
    except Exception as e:   # noqa: BLE001 - a watch that cannot go on says nothing and leaves nothing
        print("launch_watch: %s" % e, file=sys.__stderr__)
    finally:
        if events:
            events.close()
        os.unlink(held[1])
        os.close(held[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
