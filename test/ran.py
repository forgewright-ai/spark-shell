#!/usr/bin/env python3
"""ran.py SHA -- what CI ran on a commit, read from CI itself: the lines for a
pull request's "what was run, and where". Each row's result comes from the run's
jobs and each suite's count from that job's own log, so a typed claim cannot
stand in for a run. SHA is any name of a commit, HEAD too. Only a run of a
push is read: a fork's pull request has none here, and says "no ci run".

It ends 1 when the run is not there, not over or not green, and when no Linux
row ran the suite on that commit: a row on macOS skips what only /proc can say
(the suite counts them, "skipped: no /proc"), so it is not evidence alone.

ran.py alone runs its own cases, as the gate and CI's lint do. A commit's lines need gh, signed in."""
import json
import re
import subprocess
import sys

LINUX = ("linux", "debian", "ubuntu", "arch", "void", "fedora", "opensuse")
COUNT = re.compile(r"shell_test: (\d+) ok, (\d+) failed\s*$", re.M)
TOTAL = re.compile(r"shell_test: (\d+) ok, (\d+) failed \(\d+ completed parts\)\s*$", re.M)
NOPROC = re.compile(r"shell_test: skipped: no /proc \((\d+) checks?\)\s*$", re.M)
HELD = re.compile(r"held: nothing a provider started held 8, 9 or 12 outside the command's session")   # held.py's own line: it looked, and nothing a provider started did


def suite(log):
    """the suite's last count in a job's log, its /proc skips, and whether it ran held -> (ok, failed, skipped, held) or None"""
    log = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", log).replace("\r", "")
    counts = TOTAL.findall(log) or COUNT.findall(log)   # --parallel prints each part's count, then their sum with the parts counted
    if not counts:
        return None
    ok, failed = (int(n) for n in counts[-1])
    return ok, failed, sum(int(n) for n in NOPROC.findall(log)), bool(HELD.search(log))


def row_of(name):
    """a job's name -> its row: 'arch (first)' is arch's"""
    return name.split(" ", 1)[0].split("(", 1)[0]


def verdict(run, jobs, suites):
    """the lines to show and the status -> (lines, status); suites: a job's id -> suite()'s answer"""
    lines, status = [], 0
    if run is None:
        return ["ran: no ci run of a push for this commit"], 1
    lines.append("ci run %s on %s: %s" % (run["id"], run["head_sha"][:8], run["conclusion"] or run["status"]))
    if run["status"] != "completed" or run["conclusion"] != "success":
        status = 1
    linux = 0
    for j in jobs:
        if j["conclusion"] == "skipped":
            continue
        s = suites.get(j["id"])
        words = ""
        if s:
            words = "  suite %d ok, %d failed" % (s[0], s[1])
            if s[2]:
                words += "; skipped: no /proc (%d)" % s[2]
            if s[3]:
                words += "; held at 8, 9, 12, none kept by a provider's start"
            if row_of(j["name"]) in LINUX and j["conclusion"] == "success" and s[1] == 0:
                linux += 1
        lines.append("  %-22s %s%s" % (j["name"], j["conclusion"] or j["status"], words))
    if not linux:
        lines.append("ran: no Linux row ran the suite on this commit; what it says of the suite is not proven here")
        status = 1
    return lines, status


def gh(*args):
    return subprocess.run(("gh", "api") + args, check=True, capture_output=True, text=True).stdout


def job_log(repo, job):
    """a job's log; a gh that guards the terminal refuses a log with colors in it unless told, and an older one has no such word"""
    try:
        return gh("--allow-escape-sequences", "repos/%s/actions/jobs/%s/logs" % (repo, job))
    except subprocess.CalledProcessError:
        return gh("repos/%s/actions/jobs/%s/logs" % (repo, job))


def main(argv):
    if not argv:
        return self_test()
    sha = argv[0]
    sha = subprocess.run(["git", "rev-parse", "--verify", "-q", sha + "^{commit}"], capture_output=True, text=True).stdout.strip()
    if not sha:
        sys.stderr.write("ran.py: no such commit\n")
        return 2
    url = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not m:
        sys.stderr.write("ran.py: origin is not on GitHub\n")
        return 2
    repo = m.group(1)
    try:
        runs = json.loads(gh("repos/%s/actions/runs?head_sha=%s&event=push" % (repo, sha)))["workflow_runs"]
        runs = sorted((r for r in runs if r["name"] == "ci"), key=lambda r: r["run_number"])
        # a commit can have two runs: its branch's, with every row, and main's, which finds them done ("already")
        best = (["ran: no ci run of a push for this commit"], 1)
        for run in reversed(runs):
            jobs, suites, page = [], {}, 1
            while True:
                got = json.loads(gh("repos/%s/actions/runs/%s/jobs?per_page=100&page=%d" % (repo, run["id"], page)))["jobs"]
                jobs += got
                if len(got) < 100:
                    break
                page += 1
            for j in jobs:
                if j["conclusion"] in ("success", "failure"):
                    try:
                        suites[j["id"]] = suite(job_log(repo, j["id"]))
                    except subprocess.CalledProcessError:
                        pass   # a log GitHub no longer keeps: the row's result still shows
            got = verdict(run, jobs, suites)
            if got[1] == 0 or best[1] != 0 and run is runs[-1]:
                best = got
            if got[1] == 0:
                break
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
        sys.stderr.write("ran.py: GitHub could not be read: %s\n" % e)
        return 2
    print("\n".join(best[0]))
    return best[1]


def self_test():
    bad = []

    def check(what, got, want):
        if got != want:
            bad.append("%s: %r, not %r" % (what, got, want))

    stamp = "2026-12-09T04:00:00.0000000Z "
    log = "".join(stamp + line + "\n" for line in (
        "shell_test: 700 ok, 0 failed",
        "shell_test: skipped: no /proc (4 checks)", "shell_test: 625 ok, 0 failed", "shell_test: 1325 ok, 0 failed (2 completed parts)", "held: nothing a provider started held 8, 9 or 12 outside the command's session (5200 looks, 61 holders outside a provider)", "bluetooth_test: 9 ok, 0 failed"))
    check("held with nobody looking is not held", suite(stamp + "shell_test: 9 ok, 0 failed\n" + stamp + "held: not checked (no /proc)\n"), (9, 0, 0, False))
    check("one part alone", suite(stamp + "shell_test: 700 ok, 0 failed\n"), (700, 0, 0, False))
    check("a log's last count, its skips, held", suite(log), (1325, 0, 4, True))
    check("a log with no suite", suite(stamp + "cargo deny check\n"), None)
    check("a matrix row's name", row_of("arch (first, more)"), "arch")
    run = {"id": 7, "head_sha": "a" * 40, "status": "completed", "conclusion": "success"}
    jobs = [{"id": 1, "name": "linux", "conclusion": "success", "status": "completed"},
            {"id": 2, "name": "macos", "conclusion": "success", "status": "completed"},
            {"id": 3, "name": "bar", "conclusion": "skipped", "status": "completed"}]
    lines, status = verdict(run, jobs, {1: (2100, 0, 0, True), 2: (1325, 0, 4, False)})
    check("a green run with a Linux suite", status, 0)
    check("its rows, the skipped one left out", len(lines), 3)
    check("the held row says so", "held at 8, 9, 12, none kept by a provider's start" in lines[1], True)
    check("the macOS row counts its skips", "skipped: no /proc (4)" in lines[2], True)
    check("macOS alone is refused", verdict(run, jobs[1:], {2: (1325, 0, 4, False)})[1], 1)
    check("a Linux row that failed a test is no stamp", verdict(run, jobs, {1: (2099, 1, 0, True)})[1], 1)
    check("a red run", verdict(dict(run, conclusion="failure"), jobs, {1: (2100, 0, 0, True)})[1], 1)
    check("a run still going", verdict(dict(run, status="in_progress", conclusion=None), jobs, {1: (2100, 0, 0, True)})[1], 1)
    check("no run", verdict(None, [], {}), (["ran: no ci run of a push for this commit"], 1))
    for b in bad:
        print("  FAIL " + b)
    print("ran: %d cases, %d failed" % (14, len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
