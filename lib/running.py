#!/usr/bin/env python3
"""running.py -- the programs running, for the system place's running page (v0.129).

  running.py list PROC STATE [WINDOWS]   a TSV line a program, the busiest first:
      NAME CPU PRIVATE RESIDENT COUNT UIDS STARTED PIDS COMMAND WINDOW
  running.py tree PROC PID                PID and every process under it, a pid a line
  running.py name PROC PID                the program PID runs, by the name its line of the list has; nothing for none
  running.py plan PROC NAME UID KEPT SPARED   what ending the program NAME would end: UID's processes of that name
      and everything they started, a line each, PID<tab>START<tab>NAME. KEPT is a file of names never ended, SPARED
      a file of pids left out (the dialog's own). It ends 1 with one line where nothing is to be ended:
      none | spared | init | other<tab>UID | kept<tab>NAME
  running.py signal PROC TERM|KILL UID    the signal to each line of a plan on stdin that is still the process
      planned: the same start time, name and UID, read again once the process is held (a pidfd; kill where the
      system has none); -> SENT<tab>SKIPPED<tab>pidfd|kill. Only on this machine's /proc
  running.py left PROC                    the lines of a plan on stdin that still run
  running.py strays PROC NAME UID         how many of UID's processes named NAME run that a plan on stdin does not hold

A program is the name of its command's first word (an interpreter's script by the script's
name), so a program's processes are one line; a kernel thread, which has no command, is not
listed, nor is this reader. CPU is the program's share of the whole processor, in percent, since the sample kept
in STATE; with no sample younger than 30 seconds, two are taken half a second apart. PRIVATE
is what its processes hold alone, resident less shared, in bytes, summed: a floor, never a
double count. STARTED is when its oldest process started, in seconds since the epoch.
WINDOWS is a file of PID<tab>CON lines, sway's windows: a program's WINDOW is its newest
window's con id, or empty.
"""
import json
import os
import signal
import sys
import time

INTERPRETERS = {"sh", "bash", "dash", "zsh", "ksh", "python", "python3", "perl", "node", "ruby", "lua", "env"}


def read(path, mode="r"):
    try:
        with open(path, mode) as f:
            return f.read()
    except OSError:
        return None


def name_of(argv):
    words = [w.decode("utf-8", "replace") for w in argv if w]
    if not words:
        return ""
    first = os.path.basename(words[0].split(" ")[0].split(":")[0])
    if first in INTERPRETERS:
        for w in words[1:]:
            if w in ("-c", "-m", "-e"):
                break
            if not w.startswith("-"):
                return os.path.basename(w)
    return first


def sample(proc):
    """-> (total jiffies, {pid: fields}) of every process with a command."""
    head = (read(os.path.join(proc, "stat")) or "").split("\n", 1)[0].split()
    total = sum(int(x) for x in head[1:]) if head[:1] == ["cpu"] else 0
    procs = {}
    try:
        pids = [d for d in os.listdir(proc) if d.isdigit()]
    except OSError:
        pids = []
    me = str(os.getpid())
    for pid in pids:
        if pid == me:
            continue
        base = os.path.join(proc, pid)
        stat = read(os.path.join(base, "stat"))
        cmd = read(os.path.join(base, "cmdline"), "rb")
        if not stat or not cmd:
            continue
        fields = stat[stat.rfind(")") + 2:].split()
        if len(fields) < 20:
            continue
        statm = (read(os.path.join(base, "statm")) or "0 0 0").split()
        uid = ""
        for line in (read(os.path.join(base, "status")) or "").splitlines():
            if line.startswith("Uid:"):
                uid = line.split()[1]
                break
        argv = cmd.split(b"\0")
        procs[pid] = {
            "ppid": fields[1],
            "jiffies": int(fields[11]) + int(fields[12]),
            "start": int(fields[19]),
            "resident": int(statm[1]) if len(statm) > 1 else 0,
            "shared": int(statm[2]) if len(statm) > 2 else 0,
            "uid": uid,
            "name": name_of(argv),
            "command": argv[0].decode("utf-8", "replace") if argv else "",
        }
    return total, procs


def boot_time(proc):
    for line in (read(os.path.join(proc, "stat")) or "").splitlines():
        if line.startswith("btime "):
            return int(line.split()[1])
    return 0


def windows_of(path):
    pids = {}
    for line in (read(path) or "").splitlines() if path else []:
        parts = line.split("\t")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            pids[parts[0]] = max(pids.get(parts[0], 0), int(parts[1]))
    return pids


def listing(proc, state, windows):
    before = None
    kept = read(state)
    if kept:
        try:
            before = json.loads(kept)
            if time.time() - before.get("at", 0) > 30:
                before = None
        except ValueError:
            before = None
    if before is None:
        total0, procs0 = sample(proc)
        time.sleep(0.5)
        before = {"total": total0, "procs": {p: v["jiffies"] for p, v in procs0.items()}}
    total, procs = sample(proc)
    try:
        with open(state + ".new", "w") as f:
            json.dump({"at": time.time(), "total": total, "procs": {p: v["jiffies"] for p, v in procs.items()}}, f)
        os.replace(state + ".new", state)
    except OSError:
        pass
    span = max(total - before.get("total", 0), 1)
    page = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
    tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    btime = boot_time(proc)
    win = windows_of(windows)
    groups = {}
    for pid, p in procs.items():
        if not p["name"]:
            continue
        g = groups.setdefault(p["name"], {"cpu": 0, "private": 0, "resident": 0, "pids": [], "uids": set(), "start": None, "command": "", "window": 0})
        g["cpu"] += max(p["jiffies"] - before.get("procs", {}).get(pid, p["jiffies"]), 0)
        g["private"] += max(p["resident"] - p["shared"], 0) * page
        g["resident"] += p["resident"] * page
        g["pids"].append(int(pid))
        g["uids"].add(p["uid"])
        if g["start"] is None or p["start"] < g["start"]:
            g["start"] = p["start"]
            g["command"] = p["command"]
        g["window"] = max(g["window"], win.get(pid, 0))
    rows = sorted(groups.items(), key=lambda kv: (-kv[1]["cpu"], -kv[1]["private"], kv[0]))
    for name, g in rows:
        cpu = round(100.0 * g["cpu"] / span)
        started = btime + (g["start"] or 0) // tick
        fields = [name, str(cpu), str(g["private"]), str(g["resident"]), str(len(g["pids"])), ",".join(sorted(g["uids"])), str(started),
                  " ".join(str(p) for p in sorted(g["pids"])), g["command"], str(g["window"] or "")]
        print("\t".join(f.replace("\t", " ").replace("\n", " ") for f in fields))


def tree(proc, root):
    _, procs = sample(proc)
    kids = {}
    for pid, p in procs.items():
        kids.setdefault(p["ppid"], []).append(pid)
    out, todo = [], [root]
    while todo:
        pid = todo.pop()
        out.append(pid)
        todo.extend(kids.get(pid, []))
    print("\n".join(out))


def lines_of(path):
    return set((read(path) or "").split()) if path else set()


def plan(proc, name, uid, kept, spared):
    """-> (lines, None), or (None, why): what ending NAME would end. Every process of the name is a tree's root or under
    one, so the trees are UID's processes of that name and all they started; one process in them that is another
    person's, or one of the kept names, refuses the whole."""
    _, procs = sample(proc)
    kept, spared = lines_of(kept), lines_of(spared)
    named = [pid for pid, p in procs.items() if p["name"] == name and p["uid"] == uid]
    if not named:
        return None, "none"
    todo = [pid for pid in named if pid not in spared]
    if not todo:
        return None, "spared"
    kids = {}
    for pid, p in procs.items():
        kids.setdefault(p["ppid"], []).append(pid)
    seen = []
    while todo:
        pid = todo.pop()
        if pid in seen or pid in spared:
            continue
        seen.append(pid)
        todo.extend(kids.get(pid, []))
    for pid in seen:
        if pid == "1" or procs[pid]["ppid"] in ("0", "2"):   # init, or the kernel's own: never, whoever asks (root's end of init brings the machine down)
            return None, "init"
        if procs[pid]["uid"] != uid:
            return None, "other\t" + procs[pid]["uid"]
        if procs[pid]["name"] in kept:
            return None, "kept\t" + procs[pid]["name"]
    return ["%s\t%d\t%s" % (pid, procs[pid]["start"], procs[pid]["name"]) for pid in sorted(seen, key=int)], None


def planned(text):
    """-> [(pid, start, line)] of a plan's lines"""
    out = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            out.append((parts[0], int(parts[1]), line))
    return out


def still(proc, text):
    """-> the plan's lines whose process still runs: the same pid with the same start time; one that ended and waits
    for its parent has no command and is not counted"""
    _, procs = sample(proc)
    return [line for pid, start, line in planned(text) if pid in procs and procs[pid]["start"] == start]


def same(proc, pid, start, name, uid):
    """PID is still the process planned: its start time, its program's name and its person, read now. A pid lives on
    through an exec with its start time, so the name is read too."""
    base = os.path.join(proc, pid)
    stat = read(os.path.join(base, "stat"))
    if not stat:
        return None   # it ended already
    fields = stat[stat.rfind(")") + 2:].split()
    if len(fields) < 20 or fields[0] == "Z":
        return None
    if pid == "1" or fields[1] in ("0", "2"):   # init and the kernel's own, whatever a plan read back from disk says
        return False
    owner = ""
    for line in (read(os.path.join(base, "status")) or "").splitlines():
        if line.startswith("Uid:"):
            owner = line.split()[1]
            break
    cmd = read(os.path.join(base, "cmdline"), "rb") or b""
    return int(fields[19]) == start and owner == uid and name_of(cmd.split(b"\0")) == name


def send(proc, word, uid, text):
    """-> (sent, skipped, how). Each process is held first (a pidfd, where the system has them), then read again, then
    signalled through what holds it, so the one signalled is the one read. A pid that is no longer the process planned
    is skipped and counted. HOW: pidfd, or kill where there are none."""
    if os.path.realpath(proc) != "/proc":   # a /proc of a test's own names no process of this machine
        raise SystemExit("running.py signal: only on this machine's /proc")
    sig = {"TERM": signal.SIGTERM, "KILL": signal.SIGKILL}[word]
    held = hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")
    sent = skipped = 0
    for pid, start, line in planned(text):
        fd = None
        if held:
            try:
                fd = os.pidfd_open(int(pid))
            except ProcessLookupError:
                continue   # it ended already
            except OSError:
                held = False   # a kernel without them: kill from here on
        try:
            now = same(proc, pid, start, line.split("\t")[2], uid)
            if now is None:
                continue
            if not now:
                skipped += 1
                continue
            try:
                if fd is not None:
                    signal.pidfd_send_signal(fd, sig)
                else:
                    os.kill(int(pid), sig)
                sent += 1
            except OSError:
                pass
        finally:
            if fd is not None:
                os.close(fd)
    return sent, skipped, "pidfd" if held else "kill"


def main(argv):
    if argv[:1] == ["list"] and len(argv) >= 3:
        listing(argv[1], argv[2], argv[3] if len(argv) > 3 else "")
    elif argv[:1] == ["tree"] and len(argv) == 3:
        tree(argv[1], argv[2])
    elif argv[:1] == ["name"] and len(argv) == 3 and argv[2].isdigit():
        cmd = read(os.path.join(argv[1], argv[2], "cmdline"), "rb") or b""
        print(name_of(cmd.split(b"\0")))
    elif argv[:1] == ["plan"] and len(argv) == 6:
        lines, why = plan(*argv[1:6])
        print(why if lines is None else "\n".join(lines))
        return 1 if lines is None else 0
    elif argv[:1] == ["signal"] and len(argv) == 4 and argv[2] in ("TERM", "KILL"):
        print("%d\t%d\t%s" % send(argv[1], argv[2], argv[3], sys.stdin.read()))
    elif argv[:1] == ["left"] and len(argv) == 2:
        try:   # nothing said for a proc folder that cannot be read: its silence would read as "every pid ended"
            if not any(d.isdigit() for d in os.listdir(argv[1])):
                return 3
        except OSError:
            return 3
        left = still(argv[1], sys.stdin.read())
        if left:
            print("\n".join(left))
    elif argv[:1] == ["strays"] and len(argv) == 4:
        held = set(pid for pid, _, _ in planned(sys.stdin.read()))
        _, procs = sample(argv[1])
        print(sum(1 for pid, p in procs.items() if p["name"] == argv[2] and p["uid"] == argv[3] and pid not in held))
    else:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
