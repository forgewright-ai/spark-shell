#!/usr/bin/env python3
"""held.py CMD... -- run CMD beside three pipes held open, one each at descriptors
8, 9 and 12, where a dialog host keeps its three, and look at who holds them.
CI's linux row runs the whole suite under it, so every start the suite makes
is made beside descriptors a starter must not hand on (#135).

In the product only what a provider starts (`spark-shell provide ...`) ever has
the three: the compositor starts the bar and the desktop with none. So, where
/proc is, every 0.2 s while CMD runs, every process is noted with its parent,
and a process counts as a leak when all of these hold:
  - it holds one of the pipes;
  - a provider is among its ancestors, those that ended included;
  - it has left CMD's session or is init's child now, in two looks running,
    or it still holds one once CMD ended.
A leak ends this script with 1 and a line: which of the three it has, its
command line cut at 160, how long it was seen, and its ancestors up to the
provider. A holder with no provider above it is the suite's own start, made
beside the pipes only because the whole suite runs here: it is listed ("held
outside a provider") and fails nothing. With no leak: "held: nothing a
provider started held 8, 9 or 12 outside the command's session", the line
test/ran.py reads. With no /proc: "held: not checked (no /proc)" and CMD's
status alone.

The three names are not set: SPARK_SHELL_AUTH_FD and its two are a protocol,
not labels, and a host that never answers is not what the suite's providers
are written for. The named case is the suite's own apart test.

Alone, it runs its own cases."""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

FDS = (8, 9, 12)
CUT = 160   # of a command line: CI's checkout path alone is 50
CLEAN = "held: nothing a provider started held 8, 9 or 12 outside the command's session"
PROVIDER = re.compile(r"(^|[ /])spark-shell provide( |$)")


def look(pipes):
    """every process but this one -> {(pid, start tick): (parent pid, session, command line, which of the three it holds)}

    pipes: a pipe's (device, inode) -> the descriptor it was held at. The tick tells a pid used again apart."""
    found = {}
    me = os.getpid()
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == me:
            continue
        try:
            with open("/proc/%s/stat" % name) as f:
                after = f.read().rsplit(") ", 1)[1].split()   # state, parent, group, session ... the start tick is the 20th
            with open("/proc/%s/cmdline" % name, "rb") as f:
                words = f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            has = set()
            try:
                for fd in os.listdir("/proc/%s/fd" % name):
                    st = os.stat("/proc/%s/fd/%s" % (name, fd))
                    if (st.st_dev, st.st_ino) in pipes:
                        has.add(pipes[(st.st_dev, st.st_ino)])
            except OSError:
                pass   # another user's, or gone: its place in the tree still counts
            found[(int(name), int(after[19]))] = (int(after[1]), int(after[3]), words[:CUT], tuple(sorted(has)))
        except (OSError, IndexError, ValueError):
            continue   # gone between two reads
    return found


class Tree:
    """what every look saw: a process's first parent and every command line it had, kept after it ended"""

    def __init__(self):
        self.parent = {}   # key -> its parent's key when first seen, or None
        self.words = {}    # key -> the command lines it had, in order: a shell that became its command is still what it was
        self.first = {}    # key -> when it was first seen

    def note(self, found):
        by_pid = {key[0]: key for key in found}
        for key, (parent, _sid, words, _has) in found.items():
            if key not in self.parent:
                self.parent[key] = by_pid.get(parent)
                self.words[key] = []
                self.first[key] = time.time()
            if words and words not in self.words[key]:
                self.words[key].append(words)

    def chain(self, key):
        """its ancestors, nearest first, up to and with the provider -> the list, or None with no provider above it"""
        up, at, seen = [], self.parent.get(key), set()
        while at is not None and at not in seen:
            seen.add(at)
            lines = self.words.get(at) or ["?"]
            up.append(lines[0])
            if any(PROVIDER.search(line) for line in lines):
                return up
            at = self.parent.get(at)
        return None


def run(argv, checked):
    """CMD beside the pipes -> (CMD's status, the leaks' lines, the lines of holders outside a provider, the looks taken)"""
    pipes, keep = {}, []
    for fd in FDS:
        r, w = os.pipe()
        keep.append(w)   # the writing ends stay here, and only here: a reader never sees an end
        os.dup2(r, fd)
        st = os.fstat(r)
        pipes[(st.st_dev, st.st_ino)] = fd
        if r != fd:
            os.close(r)
    try:
        child = subprocess.Popen(argv, pass_fds=FDS)
    except OSError as e:
        sys.stderr.write("held.py: %s: %s\n" % (argv[0], e.strerror))
        return 127, [], [], 0
    leaked, outside, looks = {}, {}, [0]
    if not checked:
        return child.wait(), [], [], 0
    session = os.getsid(0)   # CMD is started in this script's session
    done = threading.Event()
    tree = Tree()

    def judge(key, words, has, how):
        up = tree.chain(key)
        line = "%d %s: holds %s %s, seen %.1f s" % (key[0], words, ", ".join(str(n) for n in has), how, time.time() - tree.first[key])
        if up is None:
            outside[key] = line
        else:
            leaked[key] = line + "; started by: " + " < ".join(up)

    def watch():
        before = set()
        while not done.wait(0.2):
            found = look(pipes)
            tree.note(found)
            now = set()
            for key, (parent, sid, words, has) in found.items():
                if has and (sid != session or parent == 1):
                    now.add(key)
                    if key in before:   # two looks running: a start that is still closing its own is not one
                        judge(key, words, has, "in a session of its own" if sid != session else "as init's child")
            before = now
            looks[0] += 1

    t = threading.Thread(target=watch, daemon=True)
    t.start()
    status = child.wait()
    done.set()
    t.join()
    found = look(pipes)
    tree.note(found)
    for key, (_parent, _sid, words, has) in found.items():
        if has and key not in leaked and key not in outside:
            judge(key, words, has, "after the command ended")
    return status, [leaked[k] for k in sorted(leaked)], [outside[k] for k in sorted(outside)], looks[0]


def main(argv):
    checked = os.path.isdir("/proc/self/fd")
    if not argv:
        return self_test(checked)
    status, leaked, outside, looks = run(argv, checked)
    sys.stdout.flush()
    if not checked:
        print("held: not checked (no /proc)")
        return status
    for line in outside:
        print("  held outside a provider: " + line)
    for line in leaked:
        print("  FAIL held: " + line)
    if leaked:
        return 1
    print("%s (%d looks, %d holders outside a provider)" % (CLEAN, looks, len(outside)))
    return status


def self_test(checked):
    bad = []
    py = [sys.executable, "-I", "-c"]
    three = "import os, stat, sys; s = [os.fstat(f) for f in (8, 9, 12)]; sys.exit(0 if all(stat.S_ISFIFO(x.st_mode) for x in s) and len({x.st_ino for x in s}) == 3 else 1)"
    status, leaked, outside, _ = run(py + [three], checked)
    if status != 0 or leaked or outside:
        bad.append("a command finds three pipes, one each at 8, 9 and 12: status %s %s %s" % (status, leaked, outside))
    cases = 1
    if checked:
        with tempfile.TemporaryDirectory() as d:
            # a provider's stand-in: a shell under the product's name and verb that runs the start and stays while it does
            with open(os.path.join(d, "spark-shell"), "w") as f:
                f.write('#!/bin/sh\n"$2" -I -c "$3"\n')
            provider = ["sh", os.path.join(d, "spark-shell"), "provide", sys.executable]
            apart = "import subprocess, time; subprocess.Popen(['sleep', '3'], start_new_session=True, %s); time.sleep(1)"
            status, leaked, outside, _ = run(provider + [apart % "pass_fds=(8, 9, 12)"], True)
            if status != 0 or len(leaked) != 1 or "sleep 3: holds 8, 9, 12 in a session" not in leaked[0] or "spark-shell provide" not in leaked[0] or outside:
                bad.append("a provider's start in a session of its own that keeps the three is caught, with its chain: status %s %s %s" % (status, leaked, outside))
            status, leaked, outside, _ = run(provider + [apart % "pass_fds=(12,)"], True)
            if status != 0 or len(leaked) != 1 or "sleep 3: holds 12 in a session" not in leaked[0] or outside:
                bad.append("one that keeps 12 alone is caught and says so: status %s %s %s" % (status, leaked, outside))
            status, leaked, outside, _ = run(provider + [apart % "close_fds=True"], True)
            if status != 0 or leaked or outside:
                bad.append("the same start with the three closed passes: status %s %s %s" % (status, leaked, outside))
            status, leaked, outside, _ = run(py + [apart % "pass_fds=(8, 9, 12)"], True)
            if status != 0 or leaked or len(outside) != 1:
                bad.append("the same start with no provider above it is listed and fails nothing: status %s %s %s" % (status, leaked, outside))
            left = "import subprocess, time; subprocess.Popen(['sleep', '3'], pass_fds=(8, 9, 12)); time.sleep(.6)"
            status, leaked, outside, _ = run(provider + [left], True)
            if status != 0 or len(leaked) != 1 or "sleep 3" not in leaked[0] or outside:
                bad.append("a provider's holder left after the command ended is caught: status %s %s %s" % (status, leaked, outside))
        cases = 6
    for b in bad:
        print("  FAIL held: " + b)
    print("held: %d cases, %d failed%s" % (cases, len(bad), "" if checked else "; who holds the pipes is not checked (no /proc)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
