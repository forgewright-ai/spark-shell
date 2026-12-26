#!/usr/bin/env python3
"""Prove on a headless sway of its own that a program in the package step's window cannot change the window's band:
python3 test/band_desktop_proof.py. A throwaway HOME and runtime folder, sway with no input devices, a real foot and
spark-winpad. Two foots write their terminal's title again and again (OSC 0): the step's, named through the desktop
as lib/install_window.sh names it (its app id's mark _spark-shell.band.APP:TEXT and its title_format), and a plain
one. What spark-winpad tells sway passes through a socket of the proof's that keeps every command, so the band each
window wears is read as it is set: the step's says the text the desktop gave it and never the program's title, the
plain one's follows its program. spark-winpad is SPARK_SHELL_WINPAD, else component/target's release build. Needs
sway, swaymsg, foot and python3."""
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

REPO = Path(__file__).resolve().parents[1]
MAGIC = b"i3-ipc"
APP = "spark-shell-step-proof"
SAID = "title from the program"
failed = []


def ok(cond, what, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond else "   %s" % detail), flush=True)
    if not cond:
        failed.append(what)


def wait_for(read, what, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        got = read()
        if got:
            return got
        time.sleep(0.2)
    raise SystemExit("band proof: never %s" % what)


class Keeper:
    """a socket between spark-winpad and sway: every command it sends, kept"""

    def __init__(self, path, sway):
        self.path, self.sway, self.commands, self.lock = path, sway, [], threading.Lock()
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(str(path))
        self.server.listen(16)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            upstream = socket.socket(socket.AF_UNIX)
            upstream.connect(str(self.sway))
            threading.Thread(target=self.up, args=(client, upstream), daemon=True).start()
            threading.Thread(target=self.pipe, args=(upstream, client), daemon=True).start()

    def up(self, src, dst):
        buf = b""
        while True:
            try:
                got = src.recv(65536)
            except OSError:
                got = b""
            if not got:
                dst.close()
                return
            buf += got
            while len(buf) >= 14 and buf.startswith(MAGIC):
                size, kind = struct.unpack("=II", buf[6:14])
                if len(buf) < 14 + size:
                    break
                if kind == 0:
                    with self.lock:
                        self.commands.append(buf[14:14 + size].decode("utf-8", "replace"))
                buf = buf[14 + size:]
            dst.sendall(got)

    @staticmethod
    def pipe(src, dst):
        while True:
            try:
                got = src.recv(65536)
            except OSError:
                got = b""
            if not got:
                dst.close()
                return
            dst.sendall(got)

    def titles(self, con):
        with self.lock:
            return [c for c in self.commands if c.startswith("[con_id=%d] title_format" % con)]


def main():
    pad = os.environ.get("SPARK_SHELL_WINPAD") or str(REPO / "component/target/release/spark-winpad")
    for tool in ("sway", "swaymsg", "foot"):
        if not shutil.which(tool):
            raise SystemExit("band proof: needs %s" % tool)
    if not os.access(pad, os.X_OK):
        raise SystemExit("band proof: no spark-winpad at %s (SPARK_SHELL_WINPAD)" % pad)
    root = Path(tempfile.mkdtemp(prefix="band-proof."))
    run = root / "run"
    run.mkdir(mode=0o700)
    (root / "sway.conf").write_text('font pango:monospace 10\ndefault_border normal 2\noutput * resolution 1280x720\n')
    env = {k: v for k, v in os.environ.items() if k not in ("SWAYSOCK", "I3SOCK", "WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
    env.update(HOME=str(root), XDG_RUNTIME_DIR=str(run), XDG_CONFIG_HOME=str(root / ".config"), XDG_STATE_HOME=str(root / ".state"),
               WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1")
    procs = []

    def start(argv, extra=None, **kw):
        p = subprocess.Popen(argv, env={**env, **(extra or {})}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=open(root / ("%s.log" % Path(argv[0]).name), "ab"), start_new_session=True, **kw)
        procs.append(p)
        return p

    try:
        start(["sway", "-c", str(root / "sway.conf")])
        sock = wait_for(lambda: next(iter(run.glob("sway-ipc.*.sock")), None), "a sway socket")
        wayland = wait_for(lambda: next((p.name for p in run.glob("wayland-*") if not p.name.endswith(".lock")), None), "a wayland socket")
        env.update(SWAYSOCK=str(sock), WAYLAND_DISPLAY=wayland)

        def msg(*args):
            return subprocess.run(["swaymsg", *args], env=env, capture_output=True, text=True, timeout=10).stdout

        def window(app):
            def find(n):
                if n.get("app_id") == app:
                    return n
                for k in n.get("nodes", []) + n.get("floating_nodes", []):
                    f = find(k)
                    if f:
                        return f
            return find(json.loads(msg("-t", "get_tree")))

        keeper = Keeper(root / "keeper.sock", sock)
        start([pad], {"SWAYSOCK": str(root / "keeper.sock"), "WINPAD_LOCK": str(root / "winpad.lock"), "WINPAD_STATE": str(root / "winpad.state")})
        program = 'i=0; while :; do printf "\\033]0;%s %%d\\007" "$i"; i=$((i + 1)); sleep 0.2; done' % SAID
        start(["foot", "--app-id", APP, "sh", "-c", program])
        start(["foot", "--app-id", "plain-proof", "sh", "-c", program])
        step = wait_for(lambda: window(APP), "the step's window")
        plain = wait_for(lambda: window("plain-proof"), "the plain window")
        # the step names its band as lib/install_window.sh does
        msg('[app_id="%s"] mark --add "_spark-shell.band.%s:install hello", title_format "install hello"' % (APP, APP))
        wait_for(lambda: SAID in (window(APP).get("name") or ""), "the program's title in sway's name")
        time.sleep(3)   # the program writes its title fifteen times more
        named = window(APP)
        ok(SAID in (named.get("name") or ""), "the program wrote its title: sway's name for the window is %r" % named.get("name"))
        mine = keeper.titles(step["id"])
        after = mine[next((i for i, c in enumerate(mine) if "install hello" in c), len(mine)):]
        ok(bool(after) and all("install hello" in c and SAID not in c for c in after),
           "the step's band, as spark-winpad tells sway, says install hello and never the program's title", mine[-3:])
        others = keeper.titles(plain["id"])
        ok(any(SAID in c for c in others), "a plain window's band follows its program's title (the keeper sees spark-winpad)", others[-2:])
    finally:
        for p in reversed(procs):
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
        shutil.rmtree(root, ignore_errors=True)
    print("band proof: %s" % ("FAILED: " + "; ".join(failed) if failed else "ok"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
