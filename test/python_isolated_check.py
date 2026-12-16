#!/usr/bin/env python3
"""python_isolated_check.py -- the shell starts Python isolated, every time, and each script it starts still runs so.

`python3 -I` ignores PYTHONPATH and the other PYTHON* variables, leaves the person's own site-packages off the path,
and does not put the script's folder or the current one first on it. So a file dropped in ~/.local or named in
PYTHONPATH cannot run inside spark-shell's own code, which handles Wi-Fi keys, VPN profiles and root steps.

Three things are checked:
  1. every start of Python in spark-shell and src/*.sh carries -I, whatever names the interpreter (python3, or a
     variable that holds one) and whatever names the script (a path, a variable, a name built from one, -c, stdin);
  2. every lib/*.py the shell starts loads under -I from another folder, with a trap on PYTHONPATH and one in a
     scratch user site: its neighbors in lib/ are found, and neither trap runs;
  3. no lib/*.py can be run by its own path, which would skip -I: none is executable, and the shell names none as a
     command.
A module of the distribution a machine lacks (dbus, gi, numpy on a Mac) is no failure here: the family's lists bring it.
"""
import glob
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = re.compile(r"(?<![A-Za-z0-9_./-])(?:python3|\"\$[A-Za-z_]*python[A-Za-z_]*\")((?: -[A-Za-z]+)*) (\"?\$REPO/lib/([a-z_]+)\.py|-c\b|- )")
# any start at all, for the -I rule: the interpreter, its flags, then a word that begins a script's name or an option (a
# quote, a $, a < or a -). "python3 is not installed" in a row's words is followed by a letter, and is no start
ANY_START = re.compile(r"(?<![A-Za-z0-9_./-])(?:python3|\"\$[A-Za-z_]*python[A-Za-z_]*\")((?: -[A-Za-z]+)*) (?=[\"'$<-])")
BY_PATH = re.compile(r"(?:^|[;&|(]|\bexec|\$\()\s*\"?\$REPO/lib/[a-z_]+\.py")   # a lib script as a command word
LOAD = ("import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('started', sys.argv[1])\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(module)\n")
TRAP = "import os\nopen(os.environ['TRAP_MARK'], 'a').write('%s\\n')\n"


def unisolated(line):
    """-> how many starts of Python on LINE lack -I, and how many starts it holds"""
    found = [match.group(1).split() for match in ANY_START.finditer(line)]
    return sum(1 for flags in found if "-I" not in flags), len(found)


def rule():
    """-> (problems, count) of the -I rule over the shell: every start, by any name"""
    problems, count = [], 0
    for path in [os.path.join(REPO, "spark-shell")] + sorted(glob.glob(os.path.join(REPO, "src", "*.sh"))):
        for number, line in enumerate(open(path, encoding="utf-8"), 1):
            if line.lstrip().startswith("#"):
                continue
            bare, here = unisolated(line)
            count += here
            if bare:
                problems.append("%s:%d starts python3 without -I" % (os.path.relpath(path, REPO), number))
    return problems, count


def rule_holds():
    """-> whether the rule sees what it must: a start by a variable, by a built name, by a path, inline; and no start in a row's words"""
    flagged = ['python3 "$VAULT_PY" x', 'python3 -B "$REPO/lib/motion_$1.py"', "python3 -c 'import dbus'", 'exec "$_tick_python" -S "$REPO/lib/mcp_input.py"', 'python3 - <<EOF']
    passed = ['python3 -I "$VAULT_PY" x', 'python3 -B -I "$REPO/lib/apps.py"', 'row todo x "python3 is not installed"', 'command -v python3 >/dev/null']
    return all(unisolated(line)[0] == 1 for line in flagged) and all(unisolated(line)[0] == 0 for line in passed)


def starts():
    """-> (file, line number, flags, script name or '') for each start of a named lib script, for the load test"""
    found = []
    for path in [os.path.join(REPO, "spark-shell")] + sorted(glob.glob(os.path.join(REPO, "src", "*.sh"))):
        for number, line in enumerate(open(path, encoding="utf-8"), 1):
            if line.lstrip().startswith("#"):
                continue
            for match in START.finditer(line):
                found.append((os.path.relpath(path, REPO), number, match.group(1).split(), match.group(3) or ""))
    return found


def by_path():
    """-> the ways a lib script could run without -I: an executable one, or one the shell names as a command"""
    found = ["lib/%s is executable: its shebang would run it without -I" % os.path.basename(path)
             for path in sorted(glob.glob(os.path.join(REPO, "lib", "*.py"))) if os.access(path, os.X_OK)]
    for path in [os.path.join(REPO, "spark-shell")] + sorted(glob.glob(os.path.join(REPO, "src", "*.sh"))):
        for number, line in enumerate(open(path, encoding="utf-8"), 1):
            if not line.lstrip().startswith("#") and BY_PATH.search(line):
                found.append("%s:%d runs a lib script by its path, without python3 -I" % (os.path.relpath(path, REPO), number))
    return found


def neighbors():
    return {os.path.basename(path)[:-3] for path in glob.glob(os.path.join(REPO, "lib", "*.py"))}


def load_isolated(script, scratch):
    """-> why SCRIPT does not load under -I with the traps set, or '' when it does and no trap ran"""
    mark = os.path.join(scratch, "mark")
    env = dict(os.environ, PYTHONPATH=os.path.join(scratch, "path"), PYTHONUSERBASE=os.path.join(scratch, "user"), TRAP_MARK=mark)
    run = subprocess.run([sys.executable, "-I", "-c", LOAD, os.path.join(REPO, "lib", script + ".py")],
                         cwd=scratch, env=env, capture_output=True, text=True, timeout=60)
    if os.path.exists(mark):
        return "a trap ran: " + open(mark).read().strip()
    missing = re.search(r"No module named '([A-Za-z0-9_]+)'", run.stderr)
    if missing and missing.group(1) in neighbors():
        return "its neighbor %s is not found" % missing.group(1)
    return ""


def traps(scratch):
    """a sitecustomize on PYTHONPATH and a usercustomize in the scratch user site: Python runs each at its start unless isolated"""
    os.makedirs(os.path.join(scratch, "path"))
    open(os.path.join(scratch, "path", "sitecustomize.py"), "w").write(TRAP % "PYTHONPATH")
    site = subprocess.run([sys.executable, "-c", "import site; print(site.getusersitepackages())"],
                          env=dict(os.environ, PYTHONUSERBASE=os.path.join(scratch, "user")), capture_output=True, text=True).stdout.strip()
    if site.startswith(scratch):
        os.makedirs(site)
        open(os.path.join(site, "usercustomize.py"), "w").write(TRAP % "user site")


def traps_fire(scratch):
    """-> whether a Python started without -I runs the traps: the proof that their silence under -I means something"""
    mark = os.path.join(scratch, "mark")
    env = dict(os.environ, PYTHONPATH=os.path.join(scratch, "path"), PYTHONUSERBASE=os.path.join(scratch, "user"), TRAP_MARK=mark)
    subprocess.run([sys.executable, "-c", "pass"], cwd=scratch, env=env, capture_output=True, timeout=60)
    fired = os.path.exists(mark) and "PYTHONPATH" in open(mark).read()
    if os.path.exists(mark):
        os.remove(mark)
    return fired


def main():
    problems, count = rule()
    if not rule_holds():
        problems.append("the -I rule misses a start it must see, or takes a row's words for one: this check would prove nothing")
    found = starts()
    problems += by_path()
    scripts = sorted({script for _, _, _, script in found if script})
    with tempfile.TemporaryDirectory() as scratch:
        traps(scratch)
        if not traps_fire(scratch):
            problems.append("the traps do not run in a Python that is not isolated: this check would prove nothing")
        for script in scripts:
            why = load_isolated(script, scratch)
            if why:
                problems.append("lib/%s.py under -I: %s" % (script, why))
    for problem in problems:
        print("python isolated check: " + problem)
    if problems:
        print("python isolated check: %d problems" % len(problems))
        return 1
    print("python isolated check: %d starts in the shell, each with -I; %d scripts load so, their neighbors found, no trap run; none runs by its own path" % (count, len(scripts)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
