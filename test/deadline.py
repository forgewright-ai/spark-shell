#!/usr/bin/env python3
"""deadline.py SECONDS < COMMANDS -- run each line of COMMANDS in turn, all of
them inside SECONDS, and say which one was cut.

CI's macOS row runs its whole suite step under it: macOS has no timeout(1), and
a job that GitHub ends at its limit keeps no log, so a hang there names nothing
(v0.210's car: 55 minutes, cancelled, the log gone).

A line is one command, its words split as a shell splits them, started with no
shell around it, at the head of a process group of its own, standard input
empty. The first that fails ends the run with its status, the lines after it
not run, as a step's own lines are. An empty line or one that starts with # is
skipped.

At the deadline, the command then running is named ("deadline: cut after N s:
COMMAND"), what runs is listed (ps), and TERM goes to the command alone, as
`timeout --foreground` sends it: the suite's own TERM handler then prints each
part's last lines. A command still there GRACE seconds later (60; the
DEADLINE_GRACE environment variable names another) has its whole group ended
with KILL. The status is 124 either way.

A HUP or a TERM to the deadline itself is said the same way ("deadline: got
SIGHUP after N s, while running: COMMAND"), with the list of what runs; the
command is told to stop as at the deadline, and the status is 128 plus the
signal's number. A command that a signal ended is named with that signal. The
macOS row once ended with status 129 after 2 min 47 s and not one line of the
suite, whose parts print at their end (2026-12-12, #192's car).

Alone, it runs its own cases."""
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time


def opened(pid):
    """the files a process has open, by number: /proc where there is one, lsof on macOS; nothing when neither says"""
    fds = "/proc/%d/fd" % pid
    if os.path.isdir(fds):
        found = []
        try:
            for n in sorted(os.listdir(fds), key=lambda n: int(n) if n.isdigit() else 0):
                try:
                    found.append("%s %s" % (n, os.readlink(os.path.join(fds, n))))
                except OSError:
                    pass
        except OSError:
            pass
        return found
    try:
        out = subprocess.run(["lsof", "-a", "-p", str(pid), "-d", "0-63", "-Fftn"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found, fd, kind = [], None, ""
    for line in out.splitlines():   # lsof's fields, one a line: f the number, t the type, n the name
        if line.startswith("f"):
            fd, kind = line[1:], ""
        elif line.startswith("t"):
            kind = line[1:]
        elif line.startswith("n") and fd is not None:
            found.append("%s %s%s" % (fd, line[1:] or "?", " (%s)" % kind if kind in ("PIPE", "FIFO") else ""))
            fd = None
    return found


def listing(under=None):
    """what runs, for the log: macOS has no /proc for the suite's own list. With the cut command's pid, what each
    process under it that has no child of its own has open: such a one waits on a pipe, a FIFO or a lock, and the
    list of processes alone cannot say which (a provider sat 37 minutes with no child and its input gone, macOS,
    2026-12-13, run 49118101834, and the cut named nothing it waited on)."""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,etime=,args="], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return
    print("== what runs")
    for line in out.splitlines():
        print(line[:200])
    if under:
        rows = []
        for line in out.splitlines():
            words = line.split(None, 3)
            if len(words) == 4 and words[0].isdigit() and words[1].isdigit():
                rows.append((int(words[0]), int(words[1]), words[3]))
        below, grew = {under}, True
        while grew:
            more = {pid for pid, parent, _ in rows if parent in below} - below
            below, grew = below | more, bool(more)
        parents = {parent for _, parent, _ in rows}
        waiting = [(pid, args) for pid, _, args in rows if pid in below and pid not in parents][:16]
        print("== what the waiting ones have open (under the command, no child of their own)")
        for pid, args in waiting:
            print("%d %s: %s" % (pid, args[:80], "; ".join(opened(pid))[:600] or "nothing said"))
    sys.stdout.flush()


STOPS = (signal.SIGHUP, signal.SIGTERM)


class Told(Exception):
    """a HUP or a TERM reached the deadline itself"""


def told(number, frame):
    for s in STOPS:
        signal.signal(s, signal.SIG_IGN)   # once: the stop below is not cut by a second one
    raise Told(number)


def stop(child, line, grace):
    """TERM to the command alone, then KILL to what is left in its group"""
    child.terminate()
    try:
        child.wait(grace)
    except subprocess.TimeoutExpired:
        print(f"deadline: still there {grace} s after TERM, its group ended with KILL: {line}", flush=True)
    try:
        os.killpg(child.pid, signal.SIGKILL)   # what the command left in its group, the command too if it stayed
    except OSError:
        pass
    child.wait()


def run(seconds, lines, grace):
    start = time.monotonic()
    end = start + seconds
    for s in STOPS:
        signal.signal(s, told)
    try:
        return run_lines(seconds, lines, grace, end, running := [])
    except Told as t:
        child, line = running[-1] if running else (None, "nothing yet")
        print(f"deadline: got {signal.Signals(t.args[0]).name} after {time.monotonic() - start:.0f} s, while running: {line}", flush=True)
        listing(child.pid if child is not None and child.poll() is None else None)
        if child is not None and child.poll() is None:
            stop(child, line, grace)
        return 128 + t.args[0]


def run_lines(seconds, lines, grace, end, running):
    start = end - seconds
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words = shlex.split(line)
        # HUP and TERM are held from the start to the note of what runs: one that landed between the two found the
        # command before, already ended, and this one ran on in its own group. The command starts with both open.
        held = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
        try:
            child = subprocess.Popen(words, stdin=subprocess.DEVNULL, preexec_fn=lambda: (os.setpgrp(), signal.pthread_sigmask(signal.SIG_SETMASK, held)))
        except OSError as e:
            signal.pthread_sigmask(signal.SIG_SETMASK, held)
            print(f"deadline: cannot start: {line}: {e.strerror}", flush=True)
            return 127
        running.append((child, line))
        signal.pthread_sigmask(signal.SIG_SETMASK, held)
        try:
            status = child.wait(max(0.0, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            print(f"deadline: cut after {seconds} s: {line}", flush=True)
            listing(child.pid)
            stop(child, line, grace)
            return 124
        if status < 0:
            print(f"deadline: ended by {signal.Signals(-status).name} after {time.monotonic() - start:.0f} s: {line}", flush=True)
            listing()
            return 128 - status
        if status != 0:
            return status
    return 0


def cases():
    bad = []

    def case(name, lines, seconds, want, said=(), unsaid=(), within=None):
        with tempfile.TemporaryFile("w+") as out:
            t0 = time.monotonic()
            p = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), str(seconds)], input="\n".join(lines) + "\n",
                               stdout=out, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, DEADLINE_GRACE="1"))
            took = time.monotonic() - t0
            out.seek(0)
            text = out.read()
        ok = p.returncode == want and all(s in text for s in said) and not any(s in text for s in unsaid) and (within is None or took < within)
        print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f" (status {p.returncode}, {took:.1f} s): {text[-400:]}"))
        if not ok:
            bad.append(name)

    sh = "/bin/sh"
    # the sleeps are this run's own, to the ten-thousandth: the check after the last cut looks at every process on
    # the machine, and a plain "sleep 30" there was another session's wait loop (the quick gate failed on it)
    tag = f"{os.getpid() % 10000:04d}"
    long, deaf = f"sleep 30.{tag}", f"sleep 31.{tag}"
    case("every line runs in turn and the status is 0", [f"{sh} -c 'echo one'", "# a note", "", f"{sh} -c 'echo two'"], 20, 0, said=("one", "two"))
    case("the first failing line ends the run with its status, the next not run", [f"{sh} -c 'exit 3'", f"{sh} -c 'echo later'"], 20, 3, unsaid=("later",))
    case("a line's words are split as a shell splits them", [f"{sh} -c 'echo \"$1\"' x 'two words'"], 20, 0, said=("two words",))
    case("a command still running at the deadline is named, told to stop and says where it was: 124",
         [f"{sh} -c 'trap \"echo == part, cut short; exit 1\" TERM; {long} & wait $!'", f"{sh} -c 'echo later'"], 1, 124,
         said=("deadline: cut after 1 s: ", "== what runs", "== what the waiting ones have open", f" {long}: 0 ", "== part, cut short"),
         unsaid=("later", "ended with KILL"), within=15)
    case("the deadline is the whole run's: a second line is cut when the first used the time",
         [f"{sh} -c 'sleep 1'", f"{sh} -c '{long}'"], 2, 124, said=(f"deadline: cut after 2 s: /bin/sh -c '{long}'",), within=10)
    case("a command deaf to the stop has its whole group ended with KILL after the grace: 124",
         [f"{sh} -c 'trap \"\" TERM; {deaf} & {long}'"], 1, 124, said=("ended with KILL",), within=10)
    left = subprocess.run(["ps", "-A", "-o", "args="], capture_output=True, text=True).stdout
    ok = not any(a.strip() in (long, deaf) for a in left.splitlines())
    print(("  ok   " if ok else "  FAIL ") + "nothing a cut command started in its group runs on")
    if not ok:
        bad.append("left running")
    case("a command a signal ended is named with the signal: 129", [f"{sh} -c 'kill -HUP $$'", f"{sh} -c 'echo later'"], 20, 129,
         said=("deadline: ended by SIGHUP after ", "== what runs"), unsaid=("later",))
    for name, number in (("HUP", 129), ("TERM", 143)):   # a real signal, from the command to the deadline above it
        case(f"a {name} to the deadline itself names the running command, stops it and says where it was: {number}",
             [f"{sh} -c 'trap \"echo == part, cut short; exit 1\" TERM; kill -{name} $PPID; {long} & wait $!'", f"{sh} -c 'echo later'"], 20, number,
             said=(f"deadline: got SIG{name} after ", f"while running: {sh} -c ", "== what runs", "== what the waiting ones have open", "== part, cut short"), unsaid=("later",), within=15)
    case("a command starts with HUP and TERM open: its own TERM handler runs", [f"{sh} -c 'trap \"echo heard; exit 0\" TERM; kill -TERM $$; sleep 1; echo deaf'"], 20, 0,
         said=("heard",), unsaid=("deaf",))
    left = subprocess.run(["ps", "-A", "-o", "args="], capture_output=True, text=True).stdout
    if any(a.strip() == long for a in left.splitlines()):
        print("  FAIL nothing a command stopped by a HUP or a TERM started runs on")
        bad.append("left running after a signal")
    case("a command that cannot start is said: 127", ["/nonexistent/command here"], 20, 127, said=("deadline: cannot start: ",))
    print(f"deadline: {'FAILED: ' + ', '.join(bad) if bad else 'its cases hold'}")
    return 1 if bad else 0


def main():
    if len(sys.argv) == 1:
        return cases()
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("usage: deadline.py SECONDS < COMMANDS", file=sys.stderr)
        return 2
    grace = os.environ.get("DEADLINE_GRACE", "")
    return run(int(sys.argv[1]), sys.stdin.read().splitlines(), int(grace) if grace.isdigit() else 60)


if __name__ == "__main__":
    sys.exit(main())
