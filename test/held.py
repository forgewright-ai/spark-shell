#!/usr/bin/env python3
"""held.py CMD... -- run CMD beside a pipe held open at descriptors 8, 9 and 12,
where a dialog host keeps its three, and look at who holds that pipe. CI's
linux row runs the whole suite under it, so every start the suite makes is
made beside descriptors a starter must not hand on (#135).

Where /proc is, every 0.2 s while CMD runs: a process that holds the pipe and
has left CMD's session, or is init's child now, in two looks running, is a
start that handed it on. So is any process that still holds it once CMD ended.
Either one ends this script with 1 and a line for each, its command line cut
at 60. With none: "held: nothing outside the command's session held 8, 9 or
12", the line test/ran.py reads. With no /proc: "held: not checked (no /proc)"
and CMD's status alone.

The three names are not set: SPARK_SHELL_AUTH_FD and its two are a protocol,
not labels, and a host that never answers is not what the suite's providers
are written for. The named case is the suite's own apart test.

Alone, it runs its own cases."""
import os
import subprocess
import sys
import threading
import time

FDS = (8, 9, 12)
CLEAN = "held: nothing outside the command's session held 8, 9 or 12"


def holders(pipe):
    """every process but this one that holds the pipe -> {pid: (session, parent, command line)}"""
    found = {}
    me = os.getpid()
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == me:
            continue
        try:
            if not any(same(os.stat("/proc/%s/fd/%s" % (name, fd)), pipe) for fd in os.listdir("/proc/%s/fd" % name)):
                continue
            with open("/proc/%s/stat" % name) as f:
                after = f.read().rsplit(") ", 1)[1].split()   # state, parent, group, session
            with open("/proc/%s/cmdline" % name, "rb") as f:
                words = f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            found[int(name)] = (int(after[3]), int(after[1]), words[:60])
        except (OSError, IndexError, ValueError):
            continue   # gone between two reads, or another user's
    return found


def same(st, pipe):
    return (st.st_dev, st.st_ino) == pipe


def run(argv, checked):
    """CMD beside the pipe -> (CMD's status, the lines of what leaked, the looks taken)"""
    r, w = os.pipe()
    for fd in FDS:
        os.dup2(r, fd)
    st = os.fstat(r)
    pipe = (st.st_dev, st.st_ino)
    try:
        child = subprocess.Popen(argv, pass_fds=FDS)
    except OSError as e:
        sys.stderr.write("held.py: %s: %s\n" % (argv[0], e.strerror))
        return 127, [], 0
    leaked, looks = {}, [0]
    if checked:
        session = os.getsid(0)   # CMD is started in this script's session
        done = threading.Event()

        def watch():
            before = set()
            while not done.wait(0.2):
                now = set()
                for pid, (sid, parent, words) in holders(pipe).items():
                    if sid != session or parent == 1:
                        now.add(pid)
                        if pid in before:   # two looks running: a start that is still closing its own is not one
                            leaked[pid] = "%d %s: holds the pipe %s" % (pid, words, "in a session of its own" if sid != session else "as init's child")
                before = now
                looks[0] += 1

        t = threading.Thread(target=watch, daemon=True)
        t.start()
    status = child.wait()
    if checked:
        done.set()
        t.join()
        for pid, (sid, parent, words) in holders(pipe).items():
            leaked.setdefault(pid, "%d %s: still holds the pipe after the command ended" % (pid, words))
    return status, [leaked[p] for p in sorted(leaked)], looks[0]


def main(argv):
    checked = os.path.isdir("/proc/self/fd")
    if not argv:
        return self_test(checked)
    status, leaked, looks = run(argv, checked)
    sys.stdout.flush()
    if not checked:
        print("held: not checked (no /proc)")
        return status
    for line in leaked:
        print("  FAIL held: " + line)
    if leaked:
        return 1
    print("%s (%d looks)" % (CLEAN, looks))
    return status


def self_test(checked):
    bad = []
    py = [sys.executable, "-I", "-c"]
    status, leaked, _ = run(py + ["import os, stat, sys; sys.exit(0 if all(stat.S_ISFIFO(os.fstat(f).st_mode) for f in (8, 9, 12)) else 1)"], checked)
    if status != 0 or leaked:
        bad.append("a command finds a pipe at 8, 9 and 12: status %s %s" % (status, leaked))
    cases = 1
    if checked:
        start = "import subprocess, time; subprocess.Popen(['sleep', '3'], start_new_session=True, %s); time.sleep(1)"
        status, leaked, _ = run(py + [start % "pass_fds=(8, 9, 12)"], True)
        if status != 0 or len(leaked) != 1 or "sleep 3" not in leaked[0]:
            bad.append("a start in a session of its own that keeps the three is caught: status %s %s" % (status, leaked))
        status, leaked, _ = run(py + [start % "close_fds=True"], True)
        if status != 0 or leaked:
            bad.append("the same start with the three closed passes: status %s %s" % (status, leaked))
        status, leaked, _ = run(py + ["import subprocess; subprocess.Popen(['sleep', '3'], pass_fds=(8, 9, 12))"], True)
        if status != 0 or len(leaked) != 1 or "sleep 3" not in leaked[0]:
            bad.append("a holder left after the command ended is caught: status %s %s" % (status, leaked))
        cases = 4
    for b in bad:
        print("  FAIL held: " + b)
    print("held: %d cases, %d failed%s" % (cases, len(bad), "" if checked else "; who holds the pipe is not checked (no /proc)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
