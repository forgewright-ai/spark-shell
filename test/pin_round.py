#!/usr/bin/env python3
"""pin_round.py -- a change to a Rust part in one round of CI, not two (ci.yml's plan and pins jobs read it).

A part's build is pinned by its sha256 in component/PART/PART.env, and only CI's image builds the bytes a pin
names. Before this, a push with a stale pin stopped the run at the builds: the build job's last step printed the
pin to write, no row ran, and the commit that wrote the pin took the whole run. Now:

  builds   the push with the stale pin. Its build job still fails, at its pin step alone, and prints the pin; the
           rows run all the same, on the binaries that run built. The run ends red, by that build job and green.
  parent   the next push, when it writes pins and nothing else: its parent's run is read. Every job there passed
           but the builds that failed at their pin step alone, so the rows have said their word on this tree's
           every file but the pin lines. The push takes the pin lane: the builds of the parts it pins, which
           build the tree again, twice, and hold the bytes to the new pins.
  landed   main's push of that commit: when its branch's pin lane run passed, and its parent's run ran every job,
           nothing runs twice, as for a commit that passed every job itself.

  pin_round.py parts [REV]      the parts REV (HEAD) pins, a space between, when its change from its one parent is
                                pin lines alone; nothing otherwise
  pin_round.py jobs PART...     ci.yml's build jobs for those parts
  pin_round.py builds           a run's jobs (the API's JSON) on stdin -> "ok", or "stale JOB..." when the only
                                failures are builds at their pin step; exit 1 on any other failure of a build
  pin_round.py parent PARTS [JOB...]
                                the parent's run's jobs on stdin; PARTS the parts the commit pins, in one word
                                ("bar guard"), JOB... what the parent's lane asked for -> "full" when every job
                                ran, "lane" when its lane skipped some; exit 1 when the stale builds are not
                                those parts exactly, when a job that was asked for did not pass or was skipped,
                                or when anything else failed
  pin_round.py landed PART...   the pin lane run's jobs on stdin -> "ok"; exit 1 unless it passed with those builds
  pin_round.py whole            a run's jobs on stdin -> "whole" when it ran and passed every job of the full lane
                                (test/lane.sh's list) and lint, plan, pins and green; exit 1 otherwise. Main skips
                                its own run only for such a run: a lane that asked for fewer jobs proved less
  pin_round.py                  its own cases

A verdict is said only of what the JSON holds: a job still running, cancelled or missing is never a pass.
"""
import json
import os
import re
import subprocess
import sys

BUILDS = {"dialog": "dialog-build", "wallpaper": "wallpaper", "winpad": "winpad", "guard": "guard", "ear": "ear", "bar": "bar"}
PIN_STEP = re.compile(r"^the sha256 component/([a-z]+)/\1\.env pins$")
PIN_FILE = re.compile(r"^component/([a-z]+)/\1\.env$")
PIN_LINE = re.compile(r"^[+-][A-Z]+_SHA256_X86_64_LINUX_GNU=[0-9a-f]{64}$")
ROWS = ("debian", "fedora")   # the two rows every lane asks for: a run without them proved no row


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def parts(rev="HEAD"):
    """The parts REV pins, when REV has one parent and differs from it in pin lines alone."""
    if len(git("rev-list", "--parents", "-n", "1", rev).split()) != 2:
        return []
    named = []
    for path in git("diff", "--no-renames", "--name-only", rev + "^", rev).splitlines():
        found = PIN_FILE.match(path)
        if not found or found.group(1) not in BUILDS:
            return []
        named.append(found.group(1))
    changed = [line for line in git("diff", "--no-renames", "-U0", rev + "^", rev).splitlines()
               if line[:1] in "+-" and not line.startswith(("+++", "---"))]
    if not named or not changed or not all(PIN_LINE.match(line) for line in changed):
        return []
    return sorted(named)


def by_name(run):
    """name -> its jobs, of a run's jobs; nothing when the JSON is not the whole run.

    A job with a matrix is listed once for each of its rows, as "arch (base layout console bar)", and by its bare name
    when it was skipped: the name is the text before " (", and its jobs are all of them."""
    jobs = run.get("jobs")
    if not isinstance(jobs, list) or not jobs or run.get("total_count") != len(jobs):
        return {}
    named = {}
    for job in jobs:
        if not isinstance(job, dict) or not isinstance(job.get("name"), str) or not job["name"]:
            return {}
        named.setdefault(job["name"].split(" (")[0], []).append(job)
    return named


def stale(group):
    """A build that failed at its pin step and at nothing else."""
    if len(group) != 1 or group[0].get("status") != "completed" or group[0].get("conclusion") != "failure":
        return False
    failed = [step for step in group[0].get("steps") or [] if step.get("conclusion") not in ("success", "skipped")]
    return len(failed) == 1 and bool(PIN_STEP.match(failed[0].get("name") or ""))


def passed(group):
    return bool(group) and all(job.get("status") == "completed" and job.get("conclusion") == "success" for job in group)


def skipped(group):
    return bool(group) and all(job.get("status") == "completed" and job.get("conclusion") == "skipped" for job in group)


def builds(run):
    """("ok" | "stale JOB...", True) when every build passed, was skipped, or is stale; (why, False) otherwise."""
    jobs = by_name(run)
    if not jobs:
        return "the run's jobs could not be read whole", False
    old = []
    for name in BUILDS.values():
        group = jobs.get(name)
        if group is None:
            return "no job %s in the run" % name, False
        if stale(group):
            old.append(name)
        elif not (passed(group) or skipped(group)):
            return "%s did not pass, and not by its pin alone" % name, False
    return ("stale " + " ".join(old)) if old else "ok", True


def parent(run, named, asked=()):
    """("full" | "lane", True) when nothing failed but stale builds and green, and every job that was asked for ran.

    NAMED is the parts the commit pins: they must be the stale builds, all of them and no other. A stale pin the
    commit does not write stays stale, and a part it pins whose build held was not proven by these rows' binary.
    ASKED is what the parent's lane asked for. A skipped job is a pass only when the lane did not ask for it: a job
    skipped because one it needs failed proved nothing. With no ASKED, only a run that skipped nothing passes. A
    job with a matrix passed when every row of it did."""
    jobs = by_name(run)
    if not jobs:
        return "the parent's run could not be read whole", False
    old = [name for name in BUILDS.values() if name in jobs and stale(jobs[name])]
    if not old:
        return "the parent's run had no stale pin", False
    if not named or any(part not in BUILDS for part in named) or {BUILDS[part] for part in named} != set(old):
        return "the commit pins %s, and the parent's stale builds are %s" % (" ".join(named) or "nothing", " ".join(old)), False
    for name in tuple(ROWS) + ("lint", "plan", "pins") + tuple(asked):
        if name not in jobs or not (passed(jobs[name]) or name in old):
            return "the parent's run did not pass %s" % name, False
    full = True
    for name, group in jobs.items():
        if name in old or name == "green":
            continue
        if skipped(group):
            if not asked or name in asked:
                return "the parent's run skipped %s" % name, False
            full = False
        elif not passed(group):
            return "the parent's run did not pass %s" % name, False
    green = jobs.get("green")
    if green is None or len(green) != 1 or green[0].get("status") != "completed":
        return "the parent's run is not over", False
    return "full" if full else "lane", True


def landed(run, named):
    """("ok", True) when a pin lane run passed: the named parts' builds, lint, plan, pins and green, nothing failed."""
    jobs = by_name(run)
    if not jobs:
        return "the pin lane's run could not be read whole", False
    if not named or any(part not in BUILDS for part in named):
        return "no part named", False
    must = [BUILDS[part] for part in named] + ["lint", "plan", "pins", "green"]
    for name in must:
        if name not in jobs or not passed(jobs[name]):
            return "the pin lane's run did not pass %s" % name, False
    for name, group in jobs.items():
        if not (passed(group) or skipped(group)):
            return "the pin lane's run did not pass %s" % name, False
    return "ok", True


def whole(run):
    """("whole", True) when the run ran and passed every job of the full lane, every row of each, and lint, plan, pins
    and green. A narrowed lane's green run skips or leaves out jobs, so it never lets main skip its own (red, 2026-12-19)."""
    jobs = by_name(run)
    if not jobs:
        return "the run's jobs could not be read whole", False
    asked = full_jobs()
    if not asked:
        return "no full lane to hold the run to", False
    for name in ["lint", "plan", "pins"] + asked + ["green"]:
        if name not in jobs:
            return "the run has no job %s" % name, False
        if not passed(jobs[name]):
            return "the run did not run and pass %s" % name, False
    return "whole", True


def real(name, **change):
    """A run GitHub answered with, kept beside this file (the name, status, conclusion and steps of each job), changed:
    JOB=conclusion sets every row of that job, JOB=(conclusion, step) fails that step of it too, ROW=n=conclusion
    sets the n-th row of a matrix alone."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), encoding="utf-8") as f:
        run = json.load(f)
    for key, said in change.items():
        key = key.replace("_", "-")
        row = None
        if isinstance(said, str) and "=" in said:
            row, said = said.split("=")
        rows = [job for job in run["jobs"] if job["name"].split(" (")[0] == key]
        assert rows, key
        for n, job in enumerate(rows):
            if row is not None and n != int(row):
                continue
            job["conclusion"] = said if isinstance(said, str) else said[0]
            if not isinstance(said, str):
                steps = [step for step in job["steps"] if step["name"] == said[1]]
                assert len(steps) == 1, said[1]
                steps[0]["conclusion"] = "failure"
    return run


def full_jobs():
    """What test/lane.sh's full lane asks for: the names ci.yml's jobs carry."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lane.sh"), encoding="utf-8") as f:
        found = re.search(r"^FULL_JOBS='([^']*)'$", f.read(), re.M)
    return found.group(1).split() if found else []


def run_of(**jobs):
    """A run's JSON from name=conclusion, or name=(conclusion, failed step...); "running" is a job not over."""
    out = []
    for name, said in jobs.items():
        name = name.replace("_", "-")
        conclusion, failed = (said, ()) if isinstance(said, str) else (said[0], said[1:])
        steps = [{"name": "the build", "conclusion": "success"}] + [{"name": step, "conclusion": "failure"} for step in failed]
        if conclusion == "running":
            out.append({"name": name, "status": "in_progress", "conclusion": None, "steps": steps})
        else:
            out.append({"name": name, "status": "completed", "conclusion": conclusion, "steps": steps})
    return {"total_count": len(out), "jobs": out}


def self_test():
    ok = "success"
    pin = ("failure", "the sha256 component/bar/bar.env pins")
    base = dict(plan=ok, lint=ok, dialog_build=ok, wallpaper=ok, winpad=ok, guard=ok, ear=ok, bar=ok, pins=ok)
    rows = dict(linux=ok, debian=ok, ubuntu=ok, arch=ok, void=ok, fedora=ok, opensuse=ok, desktop=ok, macos=ok, dialog=ok)
    fast = dict(rows, linux="skipped", ubuntu="skipped", arch="skipped", void="skipped", opensuse="skipped", desktop="skipped", macos="skipped", dialog="skipped")
    none = {name: "skipped" for name in rows}
    other = "component/bar/" + "ear.env"   # a part's folder with another's file: no pin file, written in two so no check reads it as a path of the tree
    cases = [
        ("builds: all passed", builds(run_of(**base)), ("ok", True)),
        ("builds: one stale", builds(run_of(**dict(base, bar=pin))), ("stale bar", True)),
        ("builds: a lane's skipped builds pass", builds(run_of(**dict(base, ear="skipped", bar=pin))), ("stale bar", True)),
        ("builds: a test failed, not the pin", builds(run_of(**dict(base, bar=("failure", "the format, clippy and the tests"))))[1], False),
        ("builds: the pin and another step", builds(run_of(**dict(base, bar=pin + ("the release build, twice, the same bytes",))))[1], False),
        ("builds: another part's pin step name is no pin step", builds(run_of(**dict(base, bar=("failure", "the sha256 %s pins" % other))))[1], False),
        ("builds: cancelled", builds(run_of(**dict(base, bar="cancelled")))[1], False),
        ("builds: still running", builds(run_of(**dict(base, bar="running")))[1], False),
        ("builds: a build missing", builds(run_of(**{k: v for k, v in base.items() if k != "guard"}))[1], False),
        ("builds: a page of the jobs, not the whole", builds(dict(run_of(**base), total_count=40))[1], False),
        ("builds: no JSON of a run", builds({})[1], False),
        ("parent: every row passed", parent(run_of(**dict(base, bar=pin, green="failure"), **rows), ["bar"]), ("full", True)),
        ("parent: the fast lane's rows passed", parent(run_of(**dict(base, bar=pin, green="failure"), **fast), ["bar"], ["debian", "fedora", "bar"]), ("lane", True)),
        ("parent: a skipped job and no word of what was asked", parent(run_of(**dict(base, bar=pin, green="failure"), **fast), ["bar"])[1], False),
        ("parent: a job that was asked for was skipped", parent(run_of(**dict(base, bar=pin, green="failure"), **fast), ["bar"], ["debian", "fedora", "bar", "dialog"])[1], False),
        ("parent: a job that was asked for is not in the run", parent(run_of(**dict(base, bar=pin, green="failure"), **rows), ["bar"], ["debian", "nonesuch"])[1], False),
        ("parent: no stale pin", parent(run_of(**dict(base, green=ok), **rows), ["bar"])[1], False),
        ("parent: a row failed", parent(run_of(**dict(base, bar=pin, green="failure"), **dict(rows, void="failure")), ["bar"])[1], False),
        ("parent: a row cancelled", parent(run_of(**dict(base, bar=pin, green="failure"), **dict(rows, macos="cancelled")), ["bar"])[1], False),
        ("parent: a row still running", parent(run_of(**dict(base, bar=pin, green="failure"), **dict(rows, desktop="running")), ["bar"])[1], False),
        ("parent: no row ran (the old stop, or a pin lane)", parent(run_of(**dict(base, bar=pin, green="failure"), **none), ["bar"], ["bar"])[1], False),
        ("parent: lint failed", parent(run_of(**dict(base, lint="failure", bar=pin, green="failure"), **rows), ["bar"])[1], False),
        ("parent: green not over", parent(run_of(**dict(base, bar=pin, green="running"), **rows), ["bar"])[1], False),
        ("parent: a build failed in its tests", parent(run_of(**dict(base, bar=pin, ear=("failure", "the format, clippy and the tests"), green="failure"), **rows), ["bar"])[1], False),
        ("parent: two stale, one pinned", parent(run_of(**dict(base, bar=pin, guard=("failure", "the sha256 component/guard/guard.env pins"), green="failure"), **rows), ["guard"])[1], False),
        ("parent: two stale, both pinned", parent(run_of(**dict(base, bar=pin, guard=("failure", "the sha256 component/guard/guard.env pins"), green="failure"), **rows), ["bar", "guard"]), ("full", True)),
        ("parent: a pinned part whose build held", parent(run_of(**dict(base, bar=pin, green="failure"), **rows), ["bar", "ear"])[1], False),
        ("parent: another part pinned than the stale one", parent(run_of(**dict(base, bar=pin, green="failure"), **rows), ["ear"])[1], False),
        ("parent: no part named", parent(run_of(**dict(base, bar=pin, green="failure"), **rows), [])[1], False),
        ("parent: a part that is none", parent(run_of(**dict(base, bar=pin, green="failure"), **rows), ["nonesuch"])[1], False),
        ("landed: the pin lane passed", landed(run_of(plan=ok, lint=ok, bar=ok, pins=ok, green=ok, **dict(none, ear="skipped")), ["bar"]), ("ok", True)),
        ("landed: its build failed", landed(run_of(plan=ok, lint=ok, bar=pin, pins=ok, green="failure", **none), ["bar"])[1], False),
        ("landed: the build was skipped", landed(run_of(plan=ok, lint=ok, bar="skipped", pins=ok, green=ok, **none), ["bar"])[1], False),
        ("landed: another part's build only", landed(run_of(plan=ok, lint=ok, ear=ok, pins=ok, green=ok, **none), ["bar"])[1], False),
        ("landed: no part", landed(run_of(plan=ok, lint=ok, bar=ok, pins=ok, green=ok), [])[1], False),
        ("pin line: a pin", bool(PIN_LINE.match("+BAR_SHA256_X86_64_LINUX_GNU=" + "a" * 64)), True),
        ("pin line: another key", bool(PIN_LINE.match("+BAR_URL=https://example.org/" + "a" * 64)), False),
        ("pin line: a short sha", bool(PIN_LINE.match("+BAR_SHA256_X86_64_LINUX_GNU=" + "a" * 63)), False),
        ("pin file: a part's own", bool(PIN_FILE.match("component/bar/bar.env")), True),
        ("pin file: a distro's list", bool(PIN_FILE.match("distro/void.env")), False),
        ("pin file: another's name", bool(PIN_FILE.match(other)), False),
    ]
    # the same verdicts on what GitHub answers: a run of every job (48055546353), where a job with a matrix is a job a
    # row, each under its own name; and a run the old pins job stopped (48031063867), its rows skipped under bare names
    bar_pin = ("failure", "the sha256 component/bar/bar.env pins")
    asked = full_jobs()
    cases += [
        ("real: the full lane's names", len(asked) >= 20 and "arch" in asked and "desktop" in asked, True),
        ("real: every job the full lane asks for is in a full run", [name for name in asked if name not in by_name(real("pin_round_full.json"))], []),
        ("real: a matrix is a job a row", tuple(len(by_name(real("pin_round_full.json"))[name]) for name in ("arch", "desktop", "desktop-more")), (2, 2, 5)),
        ("real: a green run's builds", builds(real("pin_round_full.json")), ("ok", True)),
        ("real: a green run is no parent", parent(real("pin_round_full.json"), ["bar"], asked)[1], False),
        ("real: every row ran on a stale bar", parent(real("pin_round_full.json", bar=bar_pin, green="failure"), ["bar"], asked), ("full", True)),
        ("real: the same on main, with no word of what was asked", parent(real("pin_round_full.json", bar=bar_pin, green="failure"), ["bar"]), ("full", True)),
        ("real: its builds", builds(real("pin_round_full.json", bar=bar_pin, green="failure")), ("stale bar", True)),
        ("real: one row of the desktop's other five failed", parent(real("pin_round_full.json", bar=bar_pin, green="failure", desktop_more="3=failure"), ["bar"], asked)[1], False),
        ("real: one row of arch's two cancelled", parent(real("pin_round_full.json", bar=bar_pin, green="failure", arch="1=cancelled"), ["bar"], asked)[1], False),
        ("real: one row of the desktop's two skipped", parent(real("pin_round_full.json", bar=bar_pin, green="failure", desktop="0=skipped"), ["bar"], asked)[1], False),
        ("real: the desktop skipped whole", parent(real("pin_round_full.json", bar=bar_pin, green="failure", desktop="skipped"), ["bar"], asked)[1], False),
        ("real: the dialog's tests skipped, their build stale", parent(real("pin_round_full.json", dialog_build=("failure", "the sha256 component/dialog/dialog.env pins"), dialog="skipped", green="failure"), ["dialog"], asked)[1], False),
        ("real: bar failed in its tests", builds(real("pin_round_full.json", bar=("failure", "the format, clippy and the tests")))[1], False),
        ("real: the run the old pins job stopped, its builds", builds(real("pin_round_stopped.json")), ("stale bar", True)),
        ("real: the run the old pins job stopped is no parent", parent(real("pin_round_stopped.json"), ["bar"], asked)[1], False),
        ("real: nor with no word of what was asked", parent(real("pin_round_stopped.json"), ["bar"])[1], False),
        ("real: a full run is no pin lane's", landed(real("pin_round_full.json"), ["bar"]), ("ok", True)),
        ("real: a pin lane's run with a row of the desktop failed", landed(real("pin_round_full.json", desktop_more="4=failure"), ["bar"])[1], False),
        ("whole: a full run that passed", whole(real("pin_round_full.json")), ("whole", True)),
        ("whole: a narrowed lane's green run, the suites skipped", whole(real("pin_round_full.json", linux="skipped", debian="skipped", macos="skipped"))[1], False),
        ("whole: one row of the desktop's other five skipped", whole(real("pin_round_full.json", desktop_more="2=skipped"))[1], False),
        ("whole: a standard change's run on a branch, green, the other families skipped", whole(real("pin_round_full.json", linux="skipped", ubuntu="skipped", arch="skipped", void="skipped", opensuse="skipped", macos="skipped", desktop_more="skipped"))[1], False),
        ("whole: the desktop's other five skipped alone", whole(real("pin_round_full.json", desktop_more="skipped"))[1], False),
        ("whole: green failed", whole(real("pin_round_full.json", green="failure"))[1], False),
        ("whole: a narrowed run that lists only its own jobs", whole(run_of(lint=ok, plan=ok, pins=ok, bar=ok, desktop=ok, green=ok))[1], False),
        ("whole: no JSON of a run", whole({})[1], False),
    ]
    bad = 0
    for name, got, want in cases:
        if got != want:
            print("FAIL pin_round %s: wanted %r, got %r" % (name, want, got))
            bad += 1
    if bad:
        return 1
    print("ok pin_round: %d cases" % len(cases))
    return 0


def main(argv):
    if not argv:
        return self_test()
    verb, rest = argv[0], argv[1:]
    if verb == "parts" and len(rest) <= 1:
        try:
            print(" ".join(parts(*rest)))
        except (subprocess.CalledProcessError, OSError):
            print("")
        return 0
    if verb == "jobs" and rest and all(part in BUILDS for part in rest):
        print(" ".join(BUILDS[part] for part in rest))
        return 0
    if verb in ("builds", "parent", "landed", "whole") and (verb not in ("builds", "whole") or not rest) and (verb != "parent" or rest):
        try:
            run = json.load(sys.stdin)
        except ValueError:
            run = {}
        if not isinstance(run, dict):
            run = {}
        said, good = builds(run) if verb == "builds" else whole(run) if verb == "whole" else parent(run, rest[0].split(), rest[1:]) if verb == "parent" else landed(run, rest)
        print(said)
        return 0 if good else 1
    print(__doc__.strip().splitlines()[0], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
