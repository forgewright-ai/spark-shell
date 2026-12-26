#!/usr/bin/env python3
"""package_file.py -- a downloaded package file read for the package step (src/install.sh, lib/step_root.sh), and the
record of the runs. The security reviewer's terms D, E and H5 (2026-12-25), and "THE CUT OF THE PACKAGE QUESTION".

  meta PM FILE WORDS            as the person: the package's name, version and the endings before any trial, as
                                shell words for the step's window (name= version= title= band= prompt= no= end=)
  question PM FILE WORDS FACTS [OUTER LICENCES]
                                as the person: the trial run, then the question's lines before the yes, wrapped, on
                                stdout; FACTS gets plan= (the trial's sum), sum=, takeout=. Exit 3: an ending, its one
                                line on stdout
  find PM PROGRAM DEST           as the person, within limits: the one package of this system's kind in a zip appended
                                to PROGRAM, written to DEST; its words on stdout (found= entry= licences= outer_sum=),
                                else why= (none, many, wrong, look, notpkg) and exit 3 (H2)
  sum FILE                      FILE's sha256, no link followed
  plan PM FILE                  root's own trial run where the person's could not make one (the reviewer's ruling)
  ask LINK                      root's second yes, read from the window's own terminal
  trial PM FILE                 the trial's sum alone: root's run on its own copy, compared with the person's
  copy FILE DEST                root's own copy, the file opened with the caller's own rights (SUDO_UID), no link
                                followed, a plain file, 1 GiB at most; its sha256 on stdout
  state PM                      what the system has now: services that start with it, software sources, signing keys
  lines                         stdin's lines cleaned: a program's own output, as the window shows it
  record add|set|list|page ...  the record of the runs, the last 50, this account's alone

PM is apt (a .deb: Debian, Ubuntu), dnf or zypper (an .rpm: Fedora, openSUSE). Every word shown comes from WORDS, a
JSON file of the person's language the provider wrote; a word from the package (its name, version, a service, a
signer, a licence file) is cleaned and cut before it reaches the screen or the record. SPARK_SHELL_ROOT prefixes
/etc and /usr (the tests' stand-ins)."""
import fcntl
import hashlib
import io
import json
import os
import pwd
import re
import secrets
import shlex
import stat
import subprocess
import sys
import tarfile
import time
import unicodedata

ROOT = os.environ.get("SPARK_SHELL_ROOT", "")
DEB_MAGIC = b"!<arch>\ndebian-binary"
RPM_MAGIC = b"\xed\xab\xee\xdb"
PACKAGE_MAX = 1 << 30          # a package, 1 GiB (H2)
WIDTH = 72                     # a line of the window, in letters; every row after a line's first is set in by two
NAME_MAX = 40                  # a name from the package, cut in the middle past this
LIST_MAX = 3                   # a list shows its first three, then "and %d more"
RECORD_MAX = 50                # the record keeps the last 50 runs (E)
TRIAL_SECONDS = 120
VERSION_OK = re.compile(r"^[A-Za-z0-9.+~^:_-]{1,128}$")
NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,127}$")
UNITS = tuple(top + "/systemd/system/" for top in ("lib", "usr/lib", "etc"))   # where a package puts its services


def clean(text, most=NAME_MAX):
    """TEXT as one line a person reads: control and format characters out (a bidi turn, a zero width, an escape),
    spaces as one; past MOST letters cut in the middle."""
    kept = "".join(" " if c.isspace() else c for c in str(text)
                   if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn") or c in "\t\n")
    kept = " ".join(kept.split())
    if len(kept) > most:
        half = (most - 1) // 2
        kept = kept[:half].rstrip() + "\u2026" + kept[-(most - 1 - half):].lstrip()
    return kept


def wrap(line, key=""):
    """LINE in rows of WIDTH letters: where the words file breaks it (after each comma of the service line, after the
    first comma or the colon, before a joining word), then at a word; every row after the first set in by two."""
    if len(line) <= WIDTH and key != "service":
        return [line]
    if key == "service":   # three rows in every language: one break after each comma
        parts, rest = [], line
        while ", " in rest:
            head, rest = rest.split(", ", 1)
            parts.append(head + ",")
        parts.append(rest)
        rows = []
        for i, p in enumerate(parts):
            rows += wrap_plain(p, i > 0)
        return rows
    for mark in (", ", ": "):
        at = line.find(mark)
        if 0 < at < WIDTH:
            return [line[:at + 1]] + wrap_plain(line[at + 2:], True)
    for joint in (" and ", " e ", " y "):
        at = line.rfind(joint, 0, WIDTH)
        if at > 0:
            return [line[:at]] + wrap_plain(line[at + 1:], True)
    return wrap_plain(line, False)


def wrap_plain(text, inner):
    room, rows, row = WIDTH - (2 if inner else 0), [], ""
    for word in text.split(" "):
        if row and len(row) + 1 + len(word) > room:
            rows.append(("  " if inner or rows else "") + row)
            row, room = word, WIDTH - 2
        else:
            row = (row + " " + word) if row else word
    rows.append(("  " if inner or rows else "") + row)
    return rows


def say(words, key, *values):
    fmt = words.get(key, key)
    out, vals = "", list(values)
    for part in re.split(r"(%[sd])", fmt):
        out += str(vals.pop(0)) if part in ("%s", "%d") and vals else part
    return out


def listed(words, names):
    names = [clean(n) for n in names]
    if len(names) <= LIST_MAX:
        return ", ".join(names)
    more = len(names) - LIST_MAX
    return ", ".join(names[:LIST_MAX]) + " " + say(words, "more", more)


def run(argv, seconds=TRIAL_SECONDS, data=None):
    """(status, stdout) of ARGV in the C locale, nothing of the person's terminal; 127 when it is missing."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("SPARK_SHELL_AUTH")}
    env.update(LC_ALL="C", LANG="C", DEBIAN_FRONTEND="noninteractive")
    try:
        done = subprocess.run(argv, input=data, stdin=None if data is not None else subprocess.DEVNULL,
                              capture_output=True, timeout=seconds, env=env)
    except FileNotFoundError:
        return 127, b""
    except (OSError, subprocess.SubprocessError):
        return 1, b""
    return done.returncode, done.stdout + b"\n" + done.stderr


def text(b):
    return b.decode("utf-8", "replace")


def magic(path):
    try:
        with open(path, "rb") as f:
            head = f.read(len(DEB_MAGIC))
    except OSError:
        return ""
    if head.startswith(DEB_MAGIC):
        return "deb"
    if head.startswith(RPM_MAGIC):
        return "rpm"
    return ""


def family(pm):
    return {"apt": "deb", "dnf": "rpm", "zypper": "rpm"}.get(pm, "")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# --- what the package says about itself, and what this system has of it
def read_meta(pm, path):
    """{name, version, shown, arch} of the package at PATH, or None when the system's own tool cannot read it."""
    if family(pm) == "deb":
        rc, out = run(["dpkg-deb", "-f", path, "Package", "Version", "Architecture"], 30)
        f = dict(line.split(": ", 1) for line in text(out).splitlines() if ": " in line)
        meta = {"name": f.get("Package", ""), "version": f.get("Version", ""), "arch": f.get("Architecture", "")}
        meta["shown"] = meta["version"]
    else:
        rc, out = run(["rpm", "-qp", "--nosignature", "--nodigest", "--qf",
                       "%{NAME}\\t%{EPOCH}\\t%{VERSION}\\t%{RELEASE}\\t%{ARCH}\\n", path], 30)
        line = next((l for l in text(out).splitlines() if l.count("\t") == 4), "")
        if not line:
            return None
        name, epoch, ver, rel, arch = line.split("\t")
        epoch = "" if epoch in ("(none)", "") else epoch + ":"
        meta = {"name": name, "version": "%s%s-%s" % (epoch, ver, rel), "shown": "%s-%s" % (ver, rel), "arch": arch}
    if rc != 0 or not NAME_OK.match(meta["name"]) or not VERSION_OK.match(meta["version"]):
        return None
    return meta


def arch_ok(pm, arch):
    if family(pm) == "deb":
        rc, out = run(["dpkg", "--print-architecture"], 10)
        here = text(out).split()[0] if rc == 0 and text(out).split() else ""
        return arch in ("all", here) and arch != ""
    rc, out = run(["rpm", "--eval", "%{_arch}"], 10)
    here = text(out).split()[0] if rc == 0 and text(out).split() else os.uname().machine
    return arch in ("noarch", here)


def installed(pm, name):
    """The version of NAME installed now, read from the system's package tool, or ""."""
    if family(pm) == "deb":
        rc, out = run(["dpkg-query", "-W", "-f", "${Status}\\t${Version}\\n", name], 30)
        for line in text(out).splitlines():
            st, _, ver = line.partition("\t")
            if rc == 0 and st.endswith(" installed") and VERSION_OK.match(ver):
                return ver
        return ""
    rc, out = run(["rpm", "-q", "--qf", "%{EPOCH}\\t%{VERSION}\\t%{RELEASE}\\n", name], 30)
    for line in text(out).splitlines():
        if rc == 0 and line.count("\t") == 2:
            epoch, ver, rel = line.split("\t")
            v = ("" if epoch in ("(none)", "") else epoch + ":") + "%s-%s" % (ver, rel)
            if VERSION_OK.match(v):
                return v
    return ""


def compare(pm, a, b):
    """-1, 0 or 1 as version A stands to B, by the system's own rule; None when it cannot say."""
    if family(pm) == "deb":
        for result, op in ((-1, "lt"), (0, "eq"), (1, "gt")):
            if run(["dpkg", "--compare-versions", a, op, b], 10)[0] == 0:
                return result
        return None
    rc, out = run(["rpm", "--eval", "%%{lua: print(rpm.vercmp('%s', '%s'))}" % (a, b)], 10)
    try:
        return max(-1, min(1, int(text(out).split()[0]))) if rc == 0 else None
    except (ValueError, IndexError):
        return None


def from_sources(pm, name):
    """True when the system's own sources offer a package of NAME: a file of that name is refused."""
    if pm == "apt":
        rc, out = run(["apt-cache", "madison", name], 30)
        return rc == 0 and any(l.split("|")[0].strip() == name for l in text(out).splitlines() if "|" in l)
    if pm == "dnf":
        rc, out = run(["dnf", "-q", "repoquery", "--qf", "%{name}\\n", name], TRIAL_SECONDS)
        return rc == 0 and name in text(out).split()
    rc, out = run(["zypper", "-x", "--no-refresh", "search", "-s", "--match-exact", "-t", "package", name], TRIAL_SECONDS)
    for m in re.finditer(r"<solvable [^>]*>", text(out)):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(0)))
        if attrs.get("name") == name and attrs.get("repository", "") not in ("", "@System", "(System Packages)"):
            return True
    return False


# --- the trial run: what the package tool would do, from the sources the system already has
ROOT_ONLY = re.compile(r"root privileges|superuser privileges|(must|has to) be run as root|run (it )?as root|requires? root", re.I)
DEFERRED = "0" * 64   # the plan's sum where the tool makes no trial run without root: root's half makes it (the ruling)
SOURCE_LIKE = re.compile(r"^(gpg-pubkey|.*-(release|repos?|keyring|archive-keyring|release-notes-repo))$")


def trial(pm, path):
    """The person's trial run, made once a window: the window names a file for it in SPARK_SHELL_TRIAL (never root's)"""
    keep = os.environ.get("SPARK_SHELL_TRIAL", "") if os.geteuid() != 0 else ""
    key = os.path.realpath(path) + "\t" + sha256(path) if keep else ""
    if keep:
        try:
            with open(keep, encoding="utf-8") as f:
                was = json.load(f)
            if was.get("sum") == key:
                return was["plan"], was["missing"]
        except (OSError, ValueError, KeyError):
            pass
    plan, missing = trial_run(pm, path)
    if keep:
        try:
            fd = os.open(keep, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"sum": key, "plan": plan, "missing": missing}, f)
        except OSError:
            pass
    return plan, missing


def trial_run(pm, path):
    """(plan, missing): plan the sorted lines install NAME NEW / upgrade NAME OLD NEW / downgrade NAME OLD NEW /
    remove NAME, missing what nothing here can give; plan None when the tool gave no answer, "root" when the tool
    makes no trial run without root (zypper; dnf on some systems), found from what it says at run time."""
    plan, missing = [], []
    if pm == "apt":
        rc, out = run(["apt-get", "-s", "-q", "--no-install-recommends", "install", path])
        for line in text(out).splitlines():
            m = re.match(r"^Inst (\S+) (?:\[(\S+)\] )?\((\S+)", line)
            if m:
                plan.append(("upgrade %s %s %s" % m.groups()) if m.group(2) else "install %s %s" % (m.group(1), m.group(3)))
            m = re.match(r"^Remv (\S+)", line)
            if m:
                plan.append("remove " + m.group(1))
            m = re.match(r"^\s*(?:\S+ :)?\s*(?:Pre)?Depends: (\S+)", line)
            if m and rc != 0:
                missing.append(m.group(1))
        if rc != 0 and not missing:
            return None, []
    elif pm == "dnf":
        rc, out = run(["dnf", "install", "--assumeno", "--setopt=install_weak_deps=False", path])
        if rc != 0 and ROOT_ONLY.search(text(out)):
            return "root", []
        section, above = "", ""
        for line in text(out).splitlines():
            head = line.strip().rstrip(":").lower()
            if head.startswith("transaction summary"):   # with a colon (dnf5) or none: the table ends here
                break
            if line and not line[0].isspace() and line.rstrip().endswith(":"):
                section, above = head, ""
                continue
            if not line.strip() or not line[0].isspace():
                continue
            words = line.split()
            if section and len(words) >= 2 and words[0] == "replacing" and (len(words) <= 3 or line.startswith("  ")):
                if not (section.split()[0] == "upgrading" and words[1] == above):   # an upgrade's own old version
                    plan.append("remove " + words[1])
                continue
            if len(words) >= 3 and section:
                name, ver, first = words[0], words[2], section.split()[0]
                above = name
                word = {"installing": "install", "upgrading": "upgrade", "reinstalling": "upgrade", "downgrading": "downgrade"}.get(first, "remove")
                plan.append("install %s %s" % (name, ver) if word == "install" else "remove " + name if word == "remove" else "%s %s - %s" % (word, name, ver))
        missing = re.findall(r"nothing provides (\S+)", text(out))
        if not plan and not missing:
            return None, []
    else:
        rc, out = run(["zypper", "-x", "--non-interactive", "--no-refresh", "install", "--dry-run", "--no-recommends", path])
        body = text(out)
        if rc != 0 and ROOT_ONLY.search(body):
            return "root", []
        kinds = {"to-install": "install", "to-upgrade": "upgrade", "to-downgrade": "downgrade",
                 "to-reinstall": "upgrade", "to-remove": "remove"}
        if any(kind not in kinds for kind in re.findall(r"<(to-[^\s/>]*)", body)):
            return None, []
        for kind, word in kinds.items():
            for block in re.findall(r"<%s(?:\s[^>]*)?>(.*?)</%s>" % (kind, kind), body, re.S):
                for m in re.finditer(r"<solvable [^>]*>", block):
                    a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(0)))
                    plan.append("remove %s" % a.get("name", "") if word == "remove" else
                                "install %s %s" % (a.get("name", ""), a.get("edition", "")) if word == "install" else
                                "%s %s - %s" % (word, a.get("name", ""), a.get("edition", "")))
        missing = re.findall(r"nothing provides '?([^'\s]+)'?", body)
        if not plan and not missing:
            return None, []
    return sorted(set(plan)), missing


def judge(plan, target):
    """("ok", the others it installs) | ("removes",) | ("source",) | ("unread",): a plan that does not name the package
    itself is no plain answer, whatever the tool's exit code said"""
    others, seen = [], False
    for line in plan:
        parts = line.split()
        if len(parts) < 2:
            return ("unread",)
        word, name = parts[:2]
        if name == target:
            if word not in ("install", "upgrade"):
                return ("removes",)
            seen = True
            continue
        if word != "install":   # anything of this computer's removed, replaced, moved up or down
            return ("removes",)
        if SOURCE_LIKE.match(name):   # a package that brings a software source or a signing key
            return ("source",)
        others.append(name)
    return ("ok", others) if seen else ("unread",)


def plan_sum(plan):
    return hashlib.sha256("\n".join(plan).encode()).hexdigest()


# --- what the package adds, read from the package before the yes
def units(pm, path):
    """[(name, as_root)] of each systemd service the package holds; a unit that cannot be read counts as root's."""
    found = []
    if family(pm) == "deb":
        try:
            p = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL)
            with tarfile.open(fileobj=p.stdout, mode="r|*") as tar:
                for m in tar:
                    n = m.name.lstrip("./")
                    if any(n.startswith(u) for u in UNITS) and n.endswith(".service") and "/" not in n[len(next(u for u in UNITS if n.startswith(u))):]:
                        body = tar.extractfile(m).read(65536).decode("utf-8", "replace") if m.isfile() else ""
                        found.append((os.path.basename(n), runs_as_root(body) if m.isfile() else True))
            p.wait(timeout=30)
        except (OSError, tarfile.TarError, subprocess.SubprocessError):
            pass
    else:
        rc, out = run(["rpm", "-qlp", "--nosignature", "--nodigest", path], 30)
        names = [l.strip() for l in text(out).splitlines() if l.strip().endswith(".service")
                 and any(l.strip().lstrip("/").startswith(u) for u in UNITS)]
        bodies = cpio_files(path, names)
        for n in names:
            found.append((os.path.basename(n), runs_as_root(bodies[n]) if n in bodies else True))
    return sorted(set(found))


def runs_as_root(unit):
    section, user, dynamic = "", "", False
    for line in unit.splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line
        elif section == "[Service]" and "=" in line:
            k, v = (s.strip() for s in line.split("=", 1))
            if k == "User":
                user = v
            elif k == "DynamicUser":
                dynamic = v.lower() in ("yes", "true", "1", "on")
    return not dynamic and user in ("", "root", "0")


def cpio_files(path, names):
    """{name: text} of NAMES in an rpm's payload, through rpm2cpio (the new ASCII cpio format)."""
    want, got = {n.lstrip("/") for n in names}, {}
    rc, data = run(["rpm2cpio", path], 60)
    data = data if rc == 0 else b""
    at = 0
    while at + 110 <= len(data) and data[at:at + 6] in (b"070701", b"070702"):
        try:
            size, nlen = int(data[at + 54:at + 62], 16), int(data[at + 94:at + 102], 16)
        except ValueError:
            break
        name = data[at + 110:at + 110 + nlen - 1].decode("utf-8", "replace").lstrip("./")
        start = (at + 110 + nlen + 3) & ~3
        if name == "TRAILER!!!":
            break
        if name in want:
            got["/" + name] = data[start:start + min(size, 65536)].decode("utf-8", "replace")
        at = (start + size + 3) & ~3
    return got


def signer(pm, path):
    """The name of a key this system already trusts that proves the package, or "" (D2)."""
    if family(pm) == "deb":
        rc, out = run(["debsig-verify", path], 30)
        m = re.search(r"Verified package from '([^']+)'", text(out))
        return clean(m.group(1)) if rc == 0 and m else ""
    rc, out = run(["rpmkeys", "-Kv", path], 30)
    ids = re.findall(r"key ID ([0-9a-f]+): OK", text(out))
    if rc != 0 or not ids or re.search(r"NOKEY|NOTTRUSTED|BAD", text(out)):
        return ""
    rc, keys = run(["rpm", "-q", "gpg-pubkey", "--qf", "%{VERSION}\\t%{SUMMARY}\\n"], 30)
    for line in text(keys).splitlines():
        ver, _, summary = line.partition("\t")
        if ver.lower() in (i[-8:] for i in ids):
            m = re.match(r"^gpg\((.*)\)$", summary.strip())
            return clean(m.group(1) if m else summary)
    return ""


def takeout(pm, name):
    return {"apt": "sudo apt remove %s", "dnf": "sudo dnf remove %s", "zypper": "sudo zypper remove %s"}[pm] % name


# --- the commands
def words_of(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def cmd_meta(pm, path, words_path):
    """The facts the window needs first, as shell words; end= an ending before any trial (exit 3)."""
    w = words_of(words_path)
    out = {"name": "", "version": "", "title": "", "band": "", "prompt": "", "no": "", "end": "", "update": "", "later": ""}
    kind = magic(path)
    meta = read_meta(pm, path) if kind == family(pm) else None
    if kind != family(pm) or meta is None:
        out["end"] = w["not-package"]
        return emit(out, 3)
    name, shown = clean(meta["name"]), clean(meta["shown"], 24)
    out.update(full_name=meta["name"], name=name, version=shown, title=say(w, "title", "%s %s" % (name, shown)), band=say(w, "title", name),
               prompt=say(w, "prompt", say(w, "title", name)), no=say(w, "no-yes", name))
    if not arch_ok(pm, meta["arch"]):
        out["end"] = w["other-arch"]
        return emit(out, 3)
    have = installed(pm, meta["name"])
    if have:
        c = compare(pm, have, meta["version"])
        if c == 0:
            out["end"] = say(w, "already", "%s %s" % (name, shown))
            return emit(out, 3)
        if c == 1 or c is None:
            out["end"] = say(w, "newer", name)
            return emit(out, 3)
        old = clean(have.split(":", 1)[-1], 24)
        upd = say(w, "update-title", name, old, shown)
        out.update(title=upd, band=upd, prompt=say(w, "prompt", upd), update="yes")
    if pm != "apt" and trial(pm, path)[0] == "root":
        out["later"] = "yes"   # this system tells what else it needs only after the password
    return emit(out, 0)


def emit(values, code):
    for k, v in values.items():
        print("%s=%s" % (k, shlex.quote(v)))
    return code


def cmd_question(pm, path, words_path, facts_path, outer="", licences=""):
    w = words_of(words_path)
    meta = read_meta(pm, path) if magic(path) == family(pm) else None
    if meta is None:
        print(w["not-package"])
        return 3
    if from_sources(pm, meta["name"]):
        print(say(w, "in-sources", clean(meta["name"])))
        return 3
    plan, missing = trial(pm, path)
    if plan is None:
        print(w["cannot-look"])
        return 3
    if missing:
        print(say(w, "needs", listed(w, missing)))
        return 3
    target, needs, later = meta["name"], [], plan == "root"
    if not later:
        verdict = judge(plan, target)
        if verdict[0] != "ok":
            print(w["cannot-look"] if verdict[0] == "unread" else w["adds-source"] if verdict[0] == "source" else w["removes"])
            return 3
        needs = sorted(verdict[1], key=str.lower)
    sum_ = sha256(path)
    with open(facts_path, "w", encoding="utf-8") as f:
        f.write("plan=%s\nsum=%s\ntakeout=%s\n" % (DEFERRED if later else plan_sum(plan), sum_, shlex.quote(takeout(pm, target))))
    lines = []
    if outer:
        lines.append(("", say(w, "found", clean(outer))))
        lines.append(("only", w["only"]))
        names = [clean(n) for n in licences.split("\n") if n] if licences else []
        lines.append(("licence", say(w, "licence-files", listed(w, names)) if names else w["licence"]))
    if later:   # this system tells what else it needs only after the password: two rows, the second set in
        lines.append(("", w["needs-later-1"] + "\n  " + w["needs-later-2"]))
    elif needs:
        lines.append(("", say(w, "also", listed(w, needs))))
    who = signer(pm, path)
    lines.append(("", say(w, "signed", who) if who else w["unsigned"]))
    lines.append(("origin", w["origin"]))
    roots = [n for n, as_root in units(pm, path) if as_root]
    if roots:
        lines.append(("service", say(w, "service", ", ".join(clean(n) for n in roots))))
    else:
        lines.append(("", w["scripts"]))
    for key, line in lines:
        for part in line.split("\n"):
            for row in wrap(part, key) if not part.startswith("  ") else [part]:
                print(row)
    return 0


def cmd_trial(pm, path):
    meta = read_meta(pm, path) if magic(path) == family(pm) else None
    plan, missing = trial(pm, path) if meta else (None, [])
    if plan is None or plan == "root" or missing:
        return 1
    print(plan_sum(plan))
    return 0


def cmd_plan(pm, path):
    """Root's trial run on its own copy, where the person's could not make one: sum PLAN, then also NAME for each other
    package it installs, cleaned (exit 0); needs NAMES (4); removes (3), source (5); no plain answer (1)"""
    meta = read_meta(pm, path) if magic(path) == family(pm) else None
    plan, missing = trial(pm, path) if meta else (None, [])
    if plan is None or plan == "root":
        return 1
    if missing:
        print("needs " + ", ".join(clean(n) for n in missing))
        return 4
    verdict = judge(plan, meta["name"])
    if verdict[0] != "ok":
        return {"removes": 3, "source": 5}.get(verdict[0], 1)
    print("sum " + plan_sum(plan))
    for name in sorted(verdict[1], key=str.lower):   # as a person reads a list: libatk before libX11
        print("also " + clean(name))
    return 0


ASK_SECONDS = 120
ASK_DRAWN = 1.5   # the window reads its log every half second


def cmd_ask(link):
    """The second yes, read by root's half itself from the window's own terminal: LINK names it (the window's
    standard input, /proc/PID/fd/0), a terminal of the caller's. Keys typed before are thrown away, then @second goes
    out for the window to ask; the answer is read once the window has drawn it. Only a typed yes is a yes: Enter alone, a closed window, the end of input, two minutes
    or anything else is a no (exit 1); no terminal of the caller's is a no too."""
    import select
    import termios
    uid = os.environ.get("SUDO_UID", "")
    try:
        fd = os.open(link, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    except OSError:
        return 1
    try:
        st = os.fstat(fd)
        if not stat.S_ISCHR(st.st_mode) or not os.isatty(fd) or not uid.isdigit() or st.st_uid != int(uid):
            return 1
        termios.tcflush(fd, termios.TCIFLUSH)
        print("@second", flush=True)
        time.sleep(ASK_DRAWN)   # the window draws the question from its log and throws away keys typed before it shows
        end, got = time.time() + ASK_SECONDS, b""
        while b"\n" not in got:
            left = end - time.time()
            if left <= 0:
                return 1
            ready, _, _ = select.select([fd], [], [], left)
            if not ready:
                return 1
            try:
                more = os.read(fd, 256)
            except BlockingIOError:
                continue
            except OSError:
                return 1
            if not more:
                return 1
            got += more
            if len(got) > 4096:
                return 1
        said = got.split(b"\n")[0].decode("utf-8", "replace").strip().lower()
        return 0 if said in ("yes", "sim", "si", "s\u00ed") else 1
    finally:
        os.close(fd)


def cmd_copy(src, dest):
    """Root's own copy: SRC opened with the caller's rights (SUDO_UID, SUDO_GID), no link followed, a plain file of 1
    GiB at most, written new at DEST and summed as it is written."""
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    dropped = None
    if os.geteuid() == 0:
        if not (uid.isdigit() and gid.isdigit()) or uid == "0":
            return 2
        try:
            groups = os.getgrouplist(pwd.getpwuid(int(uid)).pw_name, int(gid))
        except (KeyError, OSError):
            return 2
        dropped = os.getgroups()
        os.setgroups(groups)   # the caller's groups too, never root's
        os.setegid(int(gid))
        os.seteuid(int(uid))
    try:
        fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError:
        return 1
    finally:
        if dropped is not None:
            os.seteuid(0)
            os.setegid(0)
            os.setgroups(dropped)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > PACKAGE_MAX:
            return 1
        h, n = hashlib.sha256(), 0
        out = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(out, "wb") as o:
            for block in iter(lambda: f.read(1 << 20), b""):
                n += len(block)
                if n > PACKAGE_MAX:
                    return 1
                h.update(block)
                o.write(block)
    print(h.hexdigest())
    return 0


def cmd_state(pm):
    """service NAME, source NAME and key NAME, a line each, sorted: what the system has now."""
    lines = set()
    rc, out = run(["systemctl", "list-unit-files", "--type=service", "--state=enabled", "--no-legend", "--no-pager"], 30)
    for line in text(out).splitlines():
        if rc == 0 and line.split() and line.split()[0].endswith(".service"):
            lines.add("service " + line.split()[0])
    places = {"apt": [("source", "etc/apt/sources.list.d"), ("key", "etc/apt/trusted.gpg.d"), ("key", "etc/apt/keyrings"),
                      ("key", "usr/share/keyrings")],
              "dnf": [("source", "etc/yum.repos.d")], "zypper": [("source", "etc/zypp/repos.d")]}.get(pm, [])
    for kind, folder in places:
        try:
            for n in os.listdir(os.path.join(ROOT or "/", folder)):
                lines.add("%s %s" % (kind, n))
        except OSError:
            pass
    if family(pm) == "rpm":
        rc, out = run(["rpm", "-q", "gpg-pubkey", "--qf", "%{VERSION}-%{RELEASE}\\n"], 30)
        for line in text(out).splitlines():
            if rc == 0 and re.match(r"^[0-9a-f]+-[0-9a-f]+$", line.strip()):
                lines.add("key gpg-pubkey-" + line.strip())
    for line in sorted(lines):
        print(clean(line, 120))
    return 0


# --- a package found inside a program file (H): an appended zip alone, read as the person, within limits
OUTER_MAX = 2 << 30            # the program file, 2 GiB (H2)
ENTRIES_MAX = 1000
NESTED = (".zip", ".jar", ".tar", ".tgz", ".tbz", ".txz", ".gz", ".bz2", ".xz", ".zst", ".lz", ".lzma", ".7z", ".rar",
          ".cab", ".cpio", ".apk", ".war", ".ear", ".whl", ".squashfs", ".iso", ".img", ".dmg")
LICENCE = re.compile(r"(^|[^a-z])(licen[cs]e|copying|eula)", re.I)


def limits():
    """the reader's own limits: memory, processor time and a wall clock"""
    import resource
    import signal
    for what, most in ((getattr(resource, "RLIMIT_AS", None), 1 << 30), (resource.RLIMIT_CPU, 120)):
        try:
            if what is not None:
                resource.setrlimit(what, (most, most))
        except (ValueError, OSError):
            pass
    signal.signal(signal.SIGALRM, lambda *_: os._exit(4))
    signal.alarm(300)


def cmd_find(pm, outer, dest):
    """Exactly one .deb or .rpm of this system's kind in a zip appended to OUTER, written to DEST (a new file in a
    folder only the person reads). Out: found=, entry=, licences=, outer_sum= as shell words (exit 0); else why= one of
    none, many, wrong, look, notpkg (exit 3)."""
    limits()

    def end(why):
        print("why=" + why)
        return 3
    import zipfile
    try:
        fd = os.open(outer, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError:
        return end("look")
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > OUTER_MAX:
            return end("look")
        outer_sum = hashlib.sha256()
        for block in iter(lambda: f.read(1 << 20), b""):
            outer_sum.update(block)
        f.seek(0)
        try:
            if not zipfile.is_zipfile(f):
                return end("none")
            f.seek(0)
            z = zipfile.ZipFile(f)
            entries = z.infolist()
        except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError, NotImplementedError):
            return end("look")
        if len(entries) > ENTRIES_MAX:
            return end("look")
        packages, licences = [], []
        for e in entries:
            low = e.filename.lower().rstrip("/")
            if e.flag_bits & 0x1:   # a password-protected entry
                return end("look")
            if low.endswith((".deb", ".rpm")):
                packages.append(e)
            elif low.endswith(NESTED):   # never an archive inside the archive
                return end("look")
            elif not e.is_dir() and LICENCE.search(low.rsplit("/", 1)[-1]):
                licences.append(clean(e.filename.rsplit("/", 1)[-1], 60))
        if not packages:
            return end("none")
        if len(packages) > 1:
            return end("many")
        e = packages[0]
        if not e.filename.lower().endswith("." + family(pm)):
            return end("wrong")
        if stat.S_IFMT(e.external_attr >> 16) not in (0, stat.S_IFREG) or e.is_dir():   # a plain file: no link, no device
            return end("look")
        try:
            out = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except OSError:
            return end("look")
        n = 0
        try:
            with z.open(e) as src, os.fdopen(out, "wb") as o:
                for block in iter(lambda: src.read(1 << 20), b""):   # the bytes as they come out, never the stated size
                    n += len(block)
                    if n > PACKAGE_MAX:
                        raise ValueError
                    o.write(block)
        except (zipfile.BadZipFile, OSError, ValueError, EOFError, NotImplementedError, RuntimeError, MemoryError):
            os.unlink(dest)
            return end("look")
    if magic(dest) != family(pm):   # its first bytes are a real package's of this kind
        os.unlink(dest)
        return end("notpkg")
    for k, v in (("found", dest), ("entry", clean(e.filename.rsplit("/", 1)[-1], 60)), ("licences", "\n".join(sorted(set(licences)))),
                 ("outer_sum", outer_sum.hexdigest())):
        print("%s=%s" % (k, shlex.quote(v)))
    return 0


def cmd_sum(path):
    """PATH's sha256, the file opened with no link followed"""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError:
        return 1
    h = hashlib.sha256()
    with os.fdopen(fd, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    print(h.hexdigest())
    return 0


# --- the record (E, H5): the last 50 runs, in the account's own state folder, 0600; never sent, never a model's
def record_path():
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local/state")
    return os.path.join(state, "spark-shell", "system", "downloads.record")


def record_rw(change=None):
    path = record_path()
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        os.fchmod(f.fileno(), 0o600)
        runs = []
        for line in f.read().splitlines():
            try:
                runs.append(json.loads(line))
            except ValueError:
                pass
        changed = resolve(runs)
        if change:
            change(runs)
            changed = True
        runs = runs[-RECORD_MAX:]
        if changed:
            f.seek(0)
            f.truncate()
            f.write("".join(json.dumps(r, sort_keys=True) + "\n" for r in runs))
        return runs


def resolve(runs):
    """A run whose window was closed takes its ending from the root part's last word in its log (@ended); one whose
    window and root part are both gone with no word is stopped."""
    changed = False
    for r in runs:
        if r.get("ended") != "pending":
            continue
        log, said = r.get("log", ""), ""
        try:
            with open(log, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("@ended "):
                        said = line.split()[1]
        except OSError:
            pass
        if said in ("installed", "stopped", "declined"):
            r["ended"] = said
            changed = True
            try:
                os.unlink(log)
            except OSError:
                pass
        elif not alive(r.get("window", 0)) and (not log or not os.path.exists(log) or time.time() - os.path.getmtime(log) > 3600):
            r["ended"] = "stopped"
            changed = True
    return changed


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def cmd_record(args):
    verb = args[0] if args else ""
    if verb == "add":   # add NAME FOLDER SUM TAKEOUT WINDOW [FILE FILE-SUM]: at the typed yes; prints its id
        name, folder, sum_, out, window = args[1:6]
        rid = secrets.token_hex(6)
        entry = {"id": rid, "when": int(time.time()), "name": clean(name, 80), "folder": clean(folder, 200), "sum": sum_,
                 "takeout": clean(out, 120), "window": int(window) if window.isdigit() else 0, "ended": "pending", "log": ""}
        if len(args) >= 8:
            entry.update(file=clean(args[6], 80), file_sum=args[7])
        record_rw(lambda runs: runs.append(entry))
        print(rid)
        return 0
    if verb == "set":   # set ID KEY VALUE: log, ended
        rid, key, value = args[1:4]
        if key not in ("log", "ended") or (key == "ended" and value not in ("installed", "stopped", "declined")):
            return 2

        def change(runs):
            for r in runs:
                if r.get("id") == rid:
                    r[key] = value
        record_rw(change)
        return 0
    if verb == "list":   # newest first, a JSON array
        print(json.dumps(list(reversed(record_rw()))))
        return 0
    return 2


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    verb, args = argv[0], argv[1:]
    if verb == "record":
        return cmd_record(args)
    if verb == "lines" and not args:   # a program's own lines, each cleaned, for the window
        for line in io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace"):
            print(clean(line, 400), flush=True)
        return 0
    if verb == "copy" and len(args) == 2:
        return cmd_copy(*args)
    if verb == "ask" and len(args) == 1:
        return cmd_ask(args[0])
    if verb == "sum" and len(args) == 1:
        return cmd_sum(args[0])
    if verb == "state" and len(args) == 1:
        return cmd_state(args[0])
    if not args or args[0] not in ("apt", "dnf", "zypper"):
        return 2
    if verb == "find" and len(args) == 3:
        return cmd_find(*args)
    if verb == "meta" and len(args) == 3:
        return cmd_meta(*args)
    if verb == "question" and len(args) in (4, 6):
        return cmd_question(*args)
    if verb == "plan" and len(args) == 2:
        return cmd_plan(*args)
    if verb == "trial" and len(args) == 2:
        return cmd_trial(*args)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
