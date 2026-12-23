#!/usr/bin/env python3
"""The login screen's card, for real: the dialog started as the login screen starts it (spark-dialog login --window, the
palette in its environment), in a window of a headless sway (test/desk.py's Desktop), speaking greetd's protocol to a
stand-in for greetd. It draws; a user name and a wrong password are refused in words and the card stays; the right
password signs in: the card asks greetd to start the user's login shell, leaves its mark, keeps the name, and ends.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_DIALOG=PATH python3 -I test/login_card_proof.py [EVIDENCE]

What this proves is the card and the protocol. It does not prove PAM, a seat or a session: the stand-in answers in
greetd's place and starts nothing. A real sign-in through greetd is the Debian VM proof's.

The stand-in's socket is in the proof's own folder, and the proof stops before it starts anything where GREETD_SOCK is
already set: it never speaks to a real greetd. Both passwords are words of the proof's own. While the card is up after
the wrong one, neither is in the card's arguments or its environment; afterwards neither is in a file of the run."""

import json
import os
from pathlib import Path
import pwd
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402

USER = "ada"
CANARY = "login-card-canary-7f3a"   # the right password: a word nobody's account has
WRONG = "login-card-wrong-2b9e"     # the wrong one, a canary too: the card holds it while it stays up
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + repr(detail)), flush=True)
    if not cond:
        failed += 1


class Greetd(threading.Thread):
    """greetd's side of its protocol, on a socket of the proof's own: a frame is a length in the machine's byte order,
    then JSON. The first two connections never answer. The rest ask one secret, take CANARY for it,
    and record what was asked, never the answer itself."""

    def __init__(self, path):
        super().__init__(daemon=True)
        self.heard = []          # (type, what of it is no secret)
        self.listening = socket.socket(socket.AF_UNIX)
        self.listening.bind(str(path))
        self.listening.listen(8)

    @staticmethod
    def frame(conn):
        head = b""
        while len(head) < 4:
            more = conn.recv(4 - len(head))
            if not more:
                return None
            head += more
        size = struct.unpack("=I", head)[0]
        body = b""
        while len(body) < size:
            more = conn.recv(size - len(body))
            if not more:
                return None
            body += more
        return json.loads(body)

    @staticmethod
    def say(conn, **message):
        body = json.dumps(message).encode()
        conn.sendall(struct.pack("=I", len(body)) + body)

    def talk(self, conn):
        while True:
            asked = self.frame(conn)
            if asked is None:
                return
            kind = asked.get("type")
            if kind == "create_session":
                if len(self.said("stall")) < 2:
                    # A silent PAM module. Esc and Tab must each close the socket without an answer.
                    self.heard.append(("stall", time.monotonic()))
                    self.heard.append(("disconnected", conn.recv(1) == b""))
                    return
                self.heard.append((kind, asked.get("username")))
                self.say(conn, type="auth_message", auth_message_type="secret", auth_message="Password:")
            elif kind == "post_auth_message_response":
                right = asked.get("response") == CANARY
                self.heard.append((kind, "right" if right else "wrong"))
                if right:
                    self.say(conn, type="success")
                else:
                    self.say(conn, type="error", error_type="auth_error", description="pam_authenticate: AUTH_ERR")
            elif kind == "start_session":
                self.heard.append((kind, (asked.get("cmd"), asked.get("env"))))
                self.say(conn, type="success")
            elif kind == "cancel_session":
                self.heard.append((kind, None))
                self.say(conn, type="success")
            else:
                self.heard.append(("other", kind))
                self.say(conn, type="error", error_type="error", description="not a request greetd takes")

    def run(self):
        while True:
            try:
                conn, _ = self.listening.accept()
            except OSError:
                return
            with conn:
                try:
                    self.talk(conn)
                except (OSError, ValueError):
                    pass

    def said(self, kind):
        return [what for k, what in self.heard if k == kind]


def cards():
    """-> the pids of the dialog in its login mode"""
    found = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            words = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if len(words) > 1 and words[0].endswith(b"spark-dialog") and words[1] == b"login":
            found.append(int(proc.name))
    return found


def card_holds_a_word():
    """-> where a password shows in the running card: its arguments or its environment, as any program of the person can read them"""
    found = []
    for pid in cards():
        for part in ("cmdline", "environ"):
            try:
                held = (Path("/proc") / str(pid) / part).read_bytes()
            except OSError:
                continue
            found += ["%s of the card (%d): %s" % (part, pid, name) for name, word in (("the wrong password", WRONG), ("the right password", CANARY)) if word.encode() in held]
    return found


def holds_the_word(out):
    """-> the files under OUT that hold either password after the run"""
    found = []
    for path in out.rglob("*"):
        if path.is_file() and not path.is_symlink():
            try:
                held = path.read_bytes()
            except OSError:
                continue
            if CANARY.encode() in held or WRONG.encode() in held:
                found.append(str(path))
    return found


def main():
    desk.fenced()
    if os.environ.get("GREETD_SOCK"):
        raise SystemExit("login card proof: GREETD_SOCK is set here: this is a real greeter's place, and the proof speaks to no real greetd")
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="login-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    sock, mark, last, log = out / "greetd.sock", out / "signed-in", out / "last", out / "login.log"
    for stale in (sock, mark, last, log):
        if stale.exists() or stale.is_symlink():
            stale.unlink()
    greetd = Greetd(sock)
    greetd.start()
    # the card as template/login/run starts it: the palette in its environment, then spark-dialog login and its words
    power = shutil.which("true") or "/bin/true"   # the card takes its power commands as absolute paths: one that does nothing
    card = out / "card.sh"
    card.write_text("#!/bin/sh\n"
                    "export HEX_BG=101418 HEX_FG=d0d4d8 HEX_ACCENT=7aa2f7 HEX_MUTED=6b7280 HEX_ANSI_1=f7768e HEX_ANSI_2=9ece6a\n"
                    "export PANEL_BG=101418 PANEL_HI=1f2933 PANEL_MUTED=6b7280\n"
                    "export GREETD_SOCK='%s'\n"
                    "'%s' login --window --signed-in '%s' --last '%s' --font 'DejaVu Sans Mono 12' --desktop on --restart '%s' --shutdown '%s' 2>>'%s'\n"
                    "echo \"the card ended with status $?\" >> '%s'\n"
                    % (sock, dialog, mark, last, power, power, log, log))
    card.chmod(0o755)
    d = desk.Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1920, 1080, "normal"),), config=(("WALLPAPER", "none"),))

    def window():
        return [w for w in d.windows() if w.get("app_id") == "spark-login"]

    def type_line(word):
        d.key(word)
        d.key("-k", "Return")

    def heard(kind, count, what):
        try:
            d.until(lambda: len(greetd.said(kind)) >= count, what, 15)
        except desk.NotRun:
            pass

    try:
        d.start()
        last.write_text("prior\n")
        d.sway("exec %s" % card)
        d.until(lambda: greetd.said("stall"), "the saved account to start a talk", 30)
        try:
            d.until(lambda: any(w.get("focused") for w in window()), "the waiting card to map without a reply", 5)
        except desk.NotRun:
            print("  the card's own words (%s):\n%s" % (log, log.read_text() if log.exists() else "none: it was never started"), flush=True)
            print("  the windows: %r" % [(w.get("app_id"), w.get("name")) for w in d.windows()], flush=True)
            print("  the card's processes: %r" % cards(), flush=True)
            swaylog = d.out / "sway.log"
            print("  sway's last words:\n%s" % ("\n".join(swaylog.read_text(errors="replace").splitlines()[-25:]) if swaylog.exists() else "none"), flush=True)
            raise
        elapsed = time.monotonic() - greetd.said("stall")[0]
        ok(elapsed < 5 and not mark.exists(), "a silent greetd cannot keep the saved account hidden (%.2f s)" % elapsed)
        d.sh("grim", str(out / "waiting.png"))
        for key in ("F11", "F12"):
            d.key("-k", key)
            d.sh("grim", str(out / (key + ".png")))
            d.key("-k", "Escape")  # back from confirmation, never agree to a power action
        type_line("x")  # never a response before a real question
        d.key("-k", "Escape")
        heard("disconnected", 1, "Esc to close the silent talk")
        d.key("-k", "Return")
        heard("stall", 2, "Enter to retry")
        d.key("-k", "Tab")
        heard("disconnected", 2, "Tab to choose a different account")
        ok(greetd.said("disconnected") == [True, True] and not greetd.said("start_session") and not mark.exists()
           and last.read_text().strip() == "prior",
           "Esc and Tab each cancel a silent talk without an answer or a session", greetd.heard)
        d.quiet()
        d.sh("grim", str(out / "card.png"))
        ok(len(window()) == 1 and not mark.exists(), "the card draws in a window of its own (spark-login), nobody signed in", (window(), mark.exists()))

        type_line(USER)
        heard("create_session", 1, "the card to ask greetd for a session")
        ok(greetd.said("create_session")[:1] == [USER], "a user name typed: the card asks greetd for that user's session", greetd.heard)

        d.quiet()   # the card has drawn its question
        type_line(WRONG)
        heard("post_auth_message_response", 1, "the card to answer greetd's question")
        heard("cancel_session", 1, "the card to cancel the refused session")
        d.quiet()
        d.sh("grim", str(out / "wrong.png"))
        ok(greetd.said("post_auth_message_response")[:1] == ["wrong"] and len(greetd.said("cancel_session")) >= 1,
           "a wrong password: greetd refuses it and the card cancels that session", greetd.heard)
        ok(len(window()) == 1 and not mark.exists() and not greetd.said("start_session"),
           "after the wrong password the card stays: no mark, no session asked for", (window(), mark.exists(), greetd.heard))
        # the card is up and has just handled a password: what any program of the person can read of it holds none (wtype,
        # which carried the word in its own arguments, has ended: d.key waits for it)
        shows = card_holds_a_word()
        ok(len(cards()) == 1 and not shows, "while the card is up after a password, none is in its arguments or its environment", (cards(), shows))

        heard("create_session", 2, "the card to begin again for the same user")
        ok(greetd.said("create_session")[1:2] == [USER], "the card begins again for the same user, on a new connection", greetd.heard)
        d.quiet()
        type_line(CANARY)
        heard("start_session", 1, "the card to ask for the session's start")
        try:
            d.until(lambda: not window(), "the card to end once signed in", 15)
        except desk.NotRun:
            pass
        try:
            shell = pwd.getpwnam(USER).pw_shell or "/bin/sh"
        except KeyError:
            shell = "/bin/sh"
        ok(greetd.said("post_auth_message_response")[1:2] == ["right"], "the right password: greetd takes it", greetd.heard)
        ok(greetd.said("start_session")[:1] == [([shell, "-l"], [])],
           "signed in: the card asks greetd to start the user's login shell, the desktop's session (%s -l, no word in its environment)" % shell, greetd.said("start_session"))
        ok(not window() and mark.is_file() and mark.read_bytes() == b"" and last.is_file() and last.read_text().strip() == USER,
           "the card ends, its mark left empty and the user's name kept for the next time", (window(), mark.exists(), last.read_text() if last.exists() else None))
        ok(not greetd.said("other"), "nothing but greetd's own requests was sent", greetd.said("other"))
    finally:
        d.stop()
        greetd.listening.close()
    (out / "heard.txt").write_text("".join("%s %r\n" % (kind, what) for kind, what in greetd.heard))
    where = holds_the_word(out)
    ok(not where, "neither password is in a file of the run afterwards", where)
    print("login card proof: %s; the screens are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, out), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
