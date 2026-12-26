#!/usr/bin/env python3
"""The package step (src/install.sh, lib/package_file.py, lib/step_root.sh step_package): a downloaded .deb or .rpm
installed from its row in files after the question, a typed yes and sudo's password. The security reviewer's terms
A, D and E and "THE CUT OF THE PACKAGE QUESTION" (2026-12-25). Every package here is made by the test, every package
tool (dpkg, apt, rpm, dnf, zypper, systemctl) and sudo are stand-ins in a scratch home that keep what they were
asked: nothing reads or changes a real package database and nothing is installed anywhere."""
import csv
import io
import json
import os
import re
from pathlib import Path
import pty
import select
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import tempfile
import termios
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import mcp_client  # noqa: E402
from mcp_client import Provider  # noqa: E402

WORDS = Path("/var/tmp/home-controls/install-step-words.tsv")   # the writer's file, on the machines that have it
ME, MY_UID = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip(), os.getuid()


# --- packages made here: a .deb in its own format (ar: debian-binary, control.tar.gz, data.tar.gz) and an .rpm (the
# lead, a signature header, the header with its name, version, release, epoch and processor, an uncompressed cpio)
def tar_gz(files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


def ar(members):
    out = b"!<arch>\n"
    for name, data in members:
        out += b"%-16s%-12s%-6s%-6s%-8s%-10s`\n" % (name.encode(), b"0", b"0", b"0", b"100644", str(len(data)).encode())
        out += data + (b"\n" if len(data) % 2 else b"")
    return out


def deb(path, name="hello", version="2.0", arch="amd64", depends="", files=None):
    control = "Package: %s\nVersion: %s\nArchitecture: %s\nMaintainer: test\nDescription: test\n" % (name, version, arch)
    if depends:
        control += "Depends: %s\n" % depends
    data = {"./usr/bin/%s" % name: b"#!/bin/sh\n"}
    data.update({"./" + k: v.encode() for k, v in (files or {}).items()})
    path.write_bytes(ar([("debian-binary", b"2.0\n"), ("control.tar.gz", tar_gz({"./control": control.encode()})),
                         ("data.tar.gz", tar_gz(data))]))
    return path


def header(tags):
    """an rpm header: tags of {number: str or int}"""
    index, store = b"", b""
    for tag, value in tags.items():
        if isinstance(value, int):
            store += b"\0" * (-len(store) % 4)
            index += struct.pack(">iiii", tag, 4, len(store), 1)
            store += struct.pack(">i", value)
        else:
            index += struct.pack(">iiii", tag, 6, len(store), 1)
            store += value.encode() + b"\0"
    return b"\x8e\xad\xe8\x01\0\0\0\0" + struct.pack(">ii", len(tags), len(store)) + index + store


def cpio(files):
    out = b""
    for i, (name, data) in enumerate(list(files.items()) + [("TRAILER!!!", b"")]):
        n = name.encode() + b"\0"
        out += b"070701" + b"".join(b"%08X" % v for v in (i, 0o100644, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(n), 0)) + n
        out += b"\0" * (-len(out) % 4) + data + b"\0" * (-len(data) % 4)
    return out


def rpm(path, name="hello", version="2.0", release="1", arch="x86_64", epoch=None, files=None):
    lead = b"\xed\xab\xee\xdb\x03\x00\x00\x00\x00\x01" + name.encode()[:65].ljust(66, b"\0") + b"\x00\x01\x00\x05" + b"\0" * 16
    sig = header({})
    tags = {1000: name, 1001: version, 1002: release, 1022: arch, 1124: "cpio", 1125: "identity"}
    if epoch is not None:
        tags[1003] = epoch
    payload = {"./usr/bin/%s" % name: b"#!/bin/sh\n"}
    payload.update({"./" + k: v.encode() for k, v in (files or {}).items()})
    path.write_bytes(lead + sig + b"\0" * (-len(sig) % 8) + header(tags) + cpio(payload))
    return path


# --- the package tools, one stand-in under every name: what it is asked goes to pkg/log, what it answers comes from
# the files of pkg/ (arch, installed, available, sources, signer, enabled, fail, audit, trial-extra, slow)
TOOL = r'''#!/usr/bin/env python3
import io, os, re, struct, sys, tarfile, time
from pathlib import Path
me, args = Path(sys.argv[0]).name, sys.argv[1:]
pkg = Path(os.environ["PKG_STATE"])
with (pkg / "log").open("a") as f:
    f.write(" ".join([me] + args) + "\n")
def has(n): return (pkg / n).exists()
def read(n, d=""): return (pkg / n).read_text() if has(n) else d
def lines(n): return [l for l in read(n).splitlines() if l.strip()]
def ver(v): return [int(x) if x.isdigit() else x for x in re.split(r"[^0-9A-Za-z]+", v.split(":")[-1]) if x]
def cmp(a, b): a, b = ver(a), ver(b); return (a > b) - (a < b)
def members(path):
    b = Path(path).read_bytes(); at, out = 8, {}
    while at + 60 <= len(b):
        name, size = b[at:at + 16].decode().strip(), int(b[at + 48:at + 58])
        out[name] = b[at + 60:at + 60 + size]; at += 60 + size + size % 2
    return out
def deb_fields(path):
    with tarfile.open(fileobj=io.BytesIO(members(path)["control.tar.gz"])) as t:
        text = t.extractfile("./control").read().decode()
    return dict(l.split(": ", 1) for l in text.splitlines() if ": " in l)
def rpm_tags(path):
    b = Path(path).read_bytes(); at = 96
    n, size = struct.unpack(">ii", b[at + 8:at + 16]); at += 16 + 16 * n + size; at += -at % 8
    n, size = struct.unpack(">ii", b[at + 8:at + 16]); idx, store = b[at + 16:at + 16 + 16 * n], b[at + 16 + 16 * n:at + 16 + 16 * n + size]
    tags = {}
    for i in range(n):
        tag, typ, off, _ = struct.unpack(">iiii", idx[16 * i:16 * i + 16])
        tags[tag] = struct.unpack(">i", store[off:off + 4])[0] if typ == 4 else store[off:store.index(b"\0", off)].decode()
    return tags, b[at + 16 + 16 * n + size:]
def installed(name):
    for l in lines("installed"):
        n, v = l.split()
        if n == name: return v
    return ""
def plan(name, version, path):
    if has("slow"): time.sleep(float(read("slow")))
    depends = deb_fields(path).get("Depends", "") if path.endswith(".deb") else read("rpm-depends").strip()
    deps = [d.strip().split()[0] for d in depends.split(",") if d.strip()]
    missing = [d for d in deps if d not in lines("available")]
    return deps, missing
def apt(args):
    path = args[-1]
    f = deb_fields(path); deps, missing = plan(f["Package"], f["Version"], path)
    if "-s" in args:
        if missing:
            print("The following packages have unmet dependencies:")
            for d in missing: print(" %s : Depends: %s but it is not installable" % (f["Package"], d))
            sys.exit(100)
        for d in deps: print("Inst %s (1.0 fixture [amd64])" % d)
        old = installed(f["Package"])
        print("Inst %s %s(%s local-deb [%s])" % (f["Package"], "[%s] " % old if old else "", f["Version"], f["Architecture"]))
        for l in lines("trial-extra"): print(l)
        sys.exit(0)
    install(f["Package"], path)
def install(name, path):
    if has("check-lock"):
        try:
            held = os.path.samefile(8, Path(os.environ["SPARK_SHELL_ROOT"]) / "var/lib/spark-shell/install.lock")
        except OSError:
            held = False
        (pkg / "tool-lock").write_text("held" if held else "clear")
    if has("tool-slow"): time.sleep(float(read("tool-slow")))
    print(read("tool-says", "Setting up %s" % name))
    with (pkg / "installed-files").open("a") as f: f.write(path + "\n")
    for l in lines("adds"):
        with (pkg / "enabled").open("a") as f: f.write(l + "\n")
    if has("tool-slow"): (pkg / "tool-ended").write_text("yes")
    sys.exit(100 if has("fail") else 0)
if me == "dpkg-deb":
    path = args[-1] if args[0] == "--fsys-tarfile" else args[1]
    if not has("broken") and path.endswith((".deb",)) or (Path(path).read_bytes()[:8] == b"!<arch>\n"):
        try: m = members(path)
        except Exception: sys.exit(2)
        if args[0] == "--fsys-tarfile":
            with tarfile.open(fileobj=io.BytesIO(m["data.tar.gz"])) as t:
                raw = io.BytesIO()
                with tarfile.open(fileobj=raw, mode="w") as o:
                    for e in t: o.addfile(e, t.extractfile(e) if e.isfile() else None)
            sys.stdout.buffer.write(raw.getvalue()); sys.exit(0)
        f = deb_fields(path)
        for k in args[2:]:
            if k in f: print("%s: %s" % (k, f[k]))
        sys.exit(0)
    sys.exit(2)
if me == "dpkg":
    if args == ["--print-architecture"]: print(read("arch", "amd64").strip()); sys.exit(0)
    if args[0] == "--compare-versions":
        c = cmp(args[1], args[3]); sys.exit(0 if {"lt": c < 0, "eq": c == 0, "gt": c > 0}[args[2]] else 1)
    if args == ["--audit"]: print(read("audit"), end=""); sys.exit(0)
    sys.exit(2)
if me == "dpkg-query":
    v = installed(args[-1])
    if v: print("install ok installed\t%s" % v); sys.exit(0)
    sys.exit(1)
if me == "apt-get": apt(args)
if me == "apt-cache":
    if args[-1] in lines("sources"): print("%s | 9.9 | http://deb.example.org stable/main amd64 Packages" % args[-1])
    sys.exit(0)
if me == "debsig-verify":
    if has("signer"): print("debsig: Verified package from '%s' (test)" % read("signer").strip()); sys.exit(0)
    sys.exit(13)
if me == "systemctl":
    for l in lines("enabled"): print("%s enabled enabled" % l)
    sys.exit(0)
if me == "rpm":
    if args[:1] == ["--eval"]:
        if "vercmp" in args[1]:
            a, b = re.findall(r"'([^']*)'", args[1]); print(cmp(a, b)); sys.exit(0)
        print(read("arch", "x86_64").strip()); sys.exit(0)
    if args[:1] == ["-qp"]:
        try: t, _ = rpm_tags(args[-1])
        except Exception: sys.exit(1)
        if "-l" in args[0] or args[0] == "-qlp": pass
        print("%s\t%s\t%s\t%s\t%s" % (t[1000], t.get(1003, "(none)"), t[1001], t[1002], t[1022])); sys.exit(0)
    if args[:1] == ["-qlp"]:
        _, payload = rpm_tags(args[-1]); names = re.findall(rb"\./([^\0]+)\0", payload)
        for n in names: print("/" + n.decode())
        sys.exit(0)
    if args[:2] == ["-q", "gpg-pubkey"]: sys.exit(1)
    if args[0] == "-q":
        v = installed(args[-1])
        if v: e, _, rest = v.rpartition(":"); vv, _, r = rest.partition("-"); print("%s\t%s\t%s" % (e or "(none)", vv, r)); sys.exit(0)
        sys.exit(1)
    sys.exit(2)
if me == "rpm2cpio":
    _, payload = rpm_tags(args[-1]); sys.stdout.buffer.write(payload); sys.exit(0)
if me == "rpmkeys": print("%s: digests SIGNATURES NOT OK" % args[-1]); sys.exit(1)
if me in ("dnf", "zypper"):
    path = args[-1]
    if "repoquery" in args or "search" in args:
        if args[-1] in lines("sources"):
            print(args[-1] if me == "dnf" else '<solvable status="not-installed" name="%s" kind="package" edition="9.9" repository="main"/>' % args[-1])
        sys.exit(0)
    t, _ = rpm_tags(path); name, v = t[1000], "%s-%s" % (t[1001], t[1002])
    if ("--assumeno" in args or "--dry-run" in args) and has("root-only") and not os.environ.get("SUDO_USER"):
        print("Root privileges are required to run this command." if me == "zypper" else
              "Error: This command has to be run with superuser privileges (under the root user on most systems).")
        sys.exit(5 if me == "zypper" else 1)
    if ("--assumeno" in args or "--dry-run" in args) and has("root-deps") and os.environ.get("SUDO_USER"):
        (pkg / "rpm-depends").write_text(read("root-deps"))
    deps, missing = plan(name, v, path)
    if "--assumeno" in args or "--dry-run" in args:
        if missing:
            print("Problem: conflicting requests\n  - nothing provides %s needed by %s" % (missing[0], name)); sys.exit(1)
        old = installed(name)
        if me == "dnf":
            print("Dependencies resolved.\n=====\n Package Arch Version Repository Size\n=====")
            print("Upgrading:" if old else "Installing:"); print(" %s x86_64 %s @commandline 10 k" % (name, v))
            if deps: print("Installing dependencies:")
            for d in deps: print(" %s x86_64 1.0-1 fedora 5 k" % d)
            for l in lines("trial-extra"): print(l)
            print("\nTransaction Summary\nOperation aborted."); sys.exit(1)
        print('<stream><install-summary>')
        print('<to-upgrade>' if old else '<to-install>')
        print('<solvable type="package" name="%s" edition="%s" arch="x86_64"/>' % (name, v))
        print('</to-upgrade>' if old else '</to-install>')
        if deps: print('<to-install>' + "".join('<solvable type="package" name="%s" edition="1.0-1" arch="x86_64"/>' % d for d in deps) + '</to-install>')
        for l in lines("trial-extra"): print(l)
        print('</install-summary></stream>'); sys.exit(0)
    install(name, path)
sys.exit(2)
'''
TOOLS = ("dpkg-deb", "dpkg", "dpkg-query", "apt-get", "apt-cache", "debsig-verify", "systemctl", "rpm", "rpm2cpio", "rpmkeys",
         "dnf", "zypper")
# sudo: -v asks, refused when the case says so; -n runs what it is given, as sudo says who ran it
SUDO = '''#!/bin/sh
if [ "$1" = -v ]; then echo '[sudo] password:'; [ ! -e "$HOME/refuse" ] || exit 1; exit 0; fi
[ "$1" = -n ] && shift
SUDO_USER=${SUDO_USER-%s}; SUDO_UID=${SUDO_UID-%d}; export SUDO_USER SUDO_UID
echo "$*" >> "$HOME/sudo.log"
exec "$@"
''' % (ME, MY_UID)
# the provider's half alone (src/install.sh): the window it would open is a file the case runs itself
HALF = '''REPO=$1; shift
. "$REPO/src/core.sh"; . "$REPO/src/lang.sh"; . "$REPO/src/panel.sh"; . "$REPO/src/rows.sh"; . "$REPO/src/files.sh"; . "$REPO/src/preview.sh"; . "$REPO/src/system.sh"; . "$REPO/src/accounts.sh"; . "$REPO/src/install.sh"
lang_init
OS=Linux; PM=$1; shift
wm_up() { :; }
term_run_bare() { printf 'foot %s' "$1"; }
win_exec() { printf '%s\\n' "${1##* }" > "$HOME/window"; printf '%s\\n' "$1" > "$HOME/window.line"; }
"$@"
'''
FAMILIES = {"apt": "ID=debian\nNAME=Debian\n", "dnf": "ID=fedora\nNAME=Fedora\n", "zypper": "ID=opensuse-tumbleweed\nNAME=openSUSE\n"}


def stub(folder, name, text):
    (folder / name).write_text(text)
    (folder / name).chmod(0o755)


def catalog(lang, message):
    """MESSAGE in LANG from lang/LANG.po: the shared words the step uses (its prompt, the closing line)"""
    sys.path.insert(0, str(REPO / "lib"))
    import spark_lang
    if lang == "en":
        return message
    return spark_lang.parse((REPO / "lang" / ("%s.po" % lang)).read_text(encoding="utf-8"))[0].get(message, [message])[0]


# the writer's words the cases read, in English; each language's from its catalog. Where the writer's file is on this
# machine, test_the_catalogs_hold_the_writer_s_words reads every row of it against the catalogs
EN = {"pkg-title": "install %s", "pkg-also": "also installs %s", "pkg-signed": "signed by %s",
      "pkg-unsigned": "nobody this system knows signed it",
      "pkg-origin": "home does not know where this file came from: go on only if you got it yourself from the maker's own site",
      "pkg-service": "this adds a service that runs all the time, with full control of this computer, and starts with it: %s",
      "pkg-scripts": "its scripts run as root and can change anything on this computer",
      "pkg-no-yes": "%s is not installed without a typed yes", "pkg-take-out": "to take it out: %s", "record-installed": "installed"}


def words(lang):
    """key -> the line in LANG (en, pt_BR, es)"""
    return {k: catalog(lang, v) for k, v in EN.items()}


class Window:
    """the step's window as foot runs it: the script on a terminal of its own, what it writes read as it comes"""

    def __init__(self, script, env):
        self.m, slave = pty.openpty()
        attrs = termios.tcgetattr(slave)
        attrs[3] &= ~termios.ECHO
        termios.tcsetattr(slave, termios.TCSANOW, attrs)
        self.tty = os.ttyname(slave)
        self.p = subprocess.Popen(["sh", str(REPO / "lib/install_window.sh"), script], env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        self.out = b""

    def text(self):
        return self.out.decode("utf-8", "replace")

    def pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self.m], [], [], 0.1)
            if r:
                try:
                    got = os.read(self.m, 65536)
                except OSError:
                    return False
                if not got:
                    return False
                self.out += got
            elif self.p.poll() is not None:
                return False
        return True

    def until(self, text, seconds=30):
        end = time.time() + seconds
        while text not in self.text():
            if time.time() > end or not self.pump(0.2) and text not in self.text():
                raise AssertionError("never said %r:\n%s" % (text, self.text()))
        return self.text()

    def closing(self, after, seconds=30):
        """until the window asks for Enter after AFTER: the line after it, in any language"""
        end = time.time() + seconds
        self.until(after, seconds)
        while self.text().split(after)[-1].count("\n") < 3:
            if time.time() > end or not self.pump(0.2):
                break
        return self.text()

    def send(self, keys):
        os.write(self.m, keys.encode())

    def end(self, seconds=60):
        """-> (status, all it wrote)"""
        end = time.time() + seconds
        while self.p.poll() is None and time.time() < end:
            self.pump(0.2)
        self.pump(0.3)
        os.close(self.m)
        return self.p.wait(timeout=5), self.text()

    def hang_up(self):
        os.killpg(self.p.pid, signal.SIGHUP)
        self.pump(0.5)
        os.close(self.m)
        return self.p.wait(timeout=10)


def plain(text):
    """the window's lines as a person reads them: no colour, no clearing"""
    import re
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text.replace("\r", ""))
    return [l for l in text.split("\n")]


class Home:
    """a scratch home: a downloads folder, the stand-ins first on PATH, a scratch root with the switch's list"""

    def __init__(self, case, pm="apt", on=True):
        self.root = Path(tempfile.mkdtemp(prefix="package-step.")).resolve()   # the path as files names it
        case.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.case, self.pm = case, pm
        self.bins, self.pkg, self.native = self.root / "bin", self.root / "pkg", self.root / "native"
        for d in (self.bins, self.pkg, self.native, self.root / "downloads"):
            d.mkdir()
        self.downloads = self.root / "downloads"
        self.tool = self.root / "tool.py"
        self.tool.write_text(TOOL)
        self.tool.chmod(0o755)
        for name in TOOLS:
            (self.bins / name).symlink_to(self.tool)
        stub(self.bins, "sudo", SUDO)
        stub(self.bins, "uname", "#!/bin/sh\necho Linux\n")
        stub(self.bins, "swaymsg", '#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/sway.log"\n')
        stub(self.bins, "getent", '#!/bin/sh\n[ "$1" = passwd ] && [ "$2" = "%s" ] && echo "%s:x:%d:%d::/home/%s:/bin/sh"\n'
             % (ME, ME, MY_UID, os.getgid(), ME))
        (self.root / "os-release").write_text(FAMILIES[pm])
        self.env = {**os.environ, "PATH": "%s:%s" % (self.bins, os.environ["PATH"]), "HOME": str(self.root),
                    "XDG_STATE_HOME": str(self.root / "state"), "XDG_CONFIG_HOME": str(self.root / "config"),
                    "XDG_RUNTIME_DIR": str(self.root / "run"), "SPARK_OS_RELEASE": str(self.root / "os-release"),
                    "SPARK_SHELL_ROOT": str(self.native), "SPARK_LANG": "en", "SPARK_SHELL_NO_APPLY": "1",
                    "PKG_STATE": str(self.pkg), "LC_ALL": "C.UTF-8"}
        (self.root / "run").mkdir(mode=0o700)
        for name in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY", "SUDO_USER", "SUDO_UID", "SUDO_GID"):
            self.env.pop(name, None)
        if on:
            self.switch(True)

    def switch(self, on, line=None):
        lst = self.native / "var/lib/spark-shell-accounts/downloads"
        lst.parent.mkdir(parents=True, exist_ok=True)
        lst.parent.chmod(0o755)
        lst.write_text((line if line is not None else "%s:%d\n" % (ME, MY_UID)) if on else "")
        lst.chmod(0o644)

    def set(self, name, text):
        (self.pkg / name).write_text(text)

    def bands(self):
        p = self.root / "sway.log"
        return re.findall(r'title_format "([^"]*)"', p.read_text()) if p.exists() else []

    def log(self):
        p = self.pkg / "log"
        return p.read_text().splitlines() if p.exists() else []

    def installs(self):
        """the real runs of the package tool: never a trial"""
        return [l for l in self.log() if l.startswith(("apt-get install", "dnf install -y", "zypper --non-interactive --no-refresh install"))]

    def package(self, name="hello", **kw):
        if self.pm == "apt":
            return deb(self.downloads / ("%s_%s.deb" % (name, kw.get("version", "2.0"))), name, **kw)
        return rpm(self.downloads / ("%s-%s.rpm" % (name, kw.get("version", "2.0"))), name, **kw)

    def half(self, *args, lang="en"):
        return subprocess.run(["sh", "-c", HALF, "half", str(REPO), self.pm, *args], env={**self.env, "SPARK_LANG": lang},
                              capture_output=True, text=True, timeout=60)

    def open(self, path, lang="en"):
        """install_window PATH -> its line; the window's script is kept for the case to run"""
        got = self.half("install_window", str(path), lang=lang)
        self.case.assertEqual(got.returncode, 0, got.stderr)
        return got.stdout.strip()

    def window(self, lang="en"):
        return Window((self.root / "window").read_text().strip(), {**self.env, "SPARK_LANG": lang})

    def record(self):
        got = subprocess.run([sys.executable, "-I", str(REPO / "lib/package_file.py"), "record", "list"], env=self.env,
                             capture_output=True, text=True, timeout=30)
        return json.loads(got.stdout)

    def root_half(self, *args, env=None):
        """step_root.sh package ARGS as sudo runs it: its keys, its status"""
        e = {**self.env, "SUDO_USER": ME, "SUDO_UID": str(MY_UID), **(env or {})}
        e = {k: v for k, v in e.items() if v is not None}
        got = subprocess.run(["sh", str(REPO / "lib/step_root.sh"), "package", *args], env=e, capture_output=True, text=True, timeout=60)
        return got.returncode, got.stdout

    def sums(self, path):
        """what the person's side read: the file's sum and the trial's"""
        trial = subprocess.run([sys.executable, "-I", str(REPO / "lib/package_file.py"), "trial", self.pm, str(path)], env=self.env,
                               capture_output=True, text=True, timeout=30).stdout.strip()
        import hashlib
        return hashlib.sha256(path.read_bytes()).hexdigest(), trial


def question(out):
    """the lines between the title and the prompt, each as the words file has it (a wrapped line joined again)"""
    rows = [l for l in plain(out.split("\x1b[H\x1b[2J")[-1]) if l.strip()]
    lines = []
    for r in rows[1:]:
        if r.startswith("type yes") or r.startswith("digite sim") or r.startswith("escriba") or r.startswith("escribe"):
            break
        if r.startswith("  ") and lines:
            lines[-1] += " " + r.strip()
        else:
            lines.append(r)
    return rows[0], lines


class Question(unittest.TestCase):
    """the lines before the yes, in their order and word for word in each language (the cut)"""

    def ask(self, h, path, lang):
        h.open(path, lang)
        w = h.window(lang)
        w.until("\x1b[H\x1b[2J")
        w.until(catalog(lang, "type yes to %s: ").split("%s")[0], 30)
        w.send("no\n")
        w.closing(words(lang)["pkg-no-yes"].replace("%s", "hello"))
        w.send("\n")
        code, out = w.end(10)
        return out

    def test_the_lines_of_the_cut_in_their_order_in_three_languages(self):
        for lang in ("en", "pt_BR", "es"):
            with self.subTest(lang=lang):
                h = Home(self)
                h.set("available", "libgreet\n")
                path = h.package(depends="libgreet")
                out = self.ask(h, path, lang)
                W = words(lang)
                title, lines = question(out)
                self.assertEqual(title, W["pkg-title"].replace("%s", "hello 2.0"), out)
                self.assertEqual(lines, [W["pkg-also"].replace("%s", "libgreet"), W["pkg-unsigned"], W["pkg-origin"], W["pkg-scripts"]], out)
                self.assertIn(W["pkg-no-yes"].replace("%s", "hello"), out)
                self.assertEqual(h.installs(), [], "no yes, nothing installed")
                for row in plain(out):
                    self.assertLessEqual(len(row), 72, row)

    def test_a_root_service_takes_the_scripts_line_s_place_and_another_account_s_keeps_it(self):
        for lang in ("en", "pt_BR", "es"):
            with self.subTest(lang=lang):
                h = Home(self)
                h.set("signer", "Hello Makers")
                path = h.package(files={"usr/lib/systemd/system/hellod.service": "[Service]\nExecStart=/usr/bin/hello\n",
                                        "usr/lib/systemd/system/greeter.service": "[Service]\nExecStart=/usr/bin/hello\n"})
                W = words(lang)
                _, lines = question(self.ask(h, path, lang))
                self.assertEqual(lines, [W["pkg-signed"].replace("%s", "Hello Makers"), W["pkg-origin"],
                                         W["pkg-service"].replace("%s", "greeter.service, hellod.service")])
        h = Home(self)
        path = h.package(files={"usr/lib/systemd/system/hellod.service": "[Service]\nUser=hello\nExecStart=/usr/bin/hello\n"})
        _, lines = question(self.ask(h, path, "en"))
        self.assertEqual(lines[-1], words("en")["pkg-scripts"], "a service under its own account: the scripts line stays")

    def test_the_service_line_breaks_after_each_comma(self):
        h = Home(self)
        path = h.package(files={"usr/lib/systemd/system/hellod.service": "[Service]\nExecStart=/x\n"})
        out = self.ask(h, path, "en")
        rows = [l for l in plain(out) if l.strip()]
        at = rows.index("this adds a service that runs all the time,")
        self.assertEqual(rows[at:at + 3], ["this adds a service that runs all the time,", "  with full control of this computer,",
                                            "  and starts with it: hellod.service"])

    def test_update_already_and_newer_read_from_the_system_s_tool(self):
        h = Home(self)
        h.set("installed", "hello 1.0\n")
        path = h.package(version="2.0")
        out = self.ask(h, path, "en")
        title, _ = question(out)
        self.assertEqual(title, "update hello from 1.0 to 2.0")
        self.assertIn("type yes to update hello from 1.0 to 2.0: ", out)
        for have, said in (("2.0", "hello 2.0 is already installed"), ("3.0", "a newer hello is installed")):
            h = Home(self)
            h.set("installed", "hello %s\n" % have)
            # the file's name says 9.9: the version is read from the package and the system, never the name
            path = deb(h.downloads / "hello_9.9.deb", "hello", "2.0")
            h.open(path)
            w = h.window()
            w.closing(said)
            w.send("\n")
            code, out = w.end()
            self.assertNotIn("type yes", out)
            self.assertEqual(h.installs(), [])
            self.assertFalse(any("apt-get -s" in l for l in h.log()), "an ending before the trial")

    def check_plan_rows(self, pm, row, message):
        h = Home(self, pm)
        h.set("trial-extra", row + "\n")
        h.open(h.package())
        w = h.window()
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        self.assertNotEqual(code, 0)
        self.assertIn(message, out)
        self.assertNotIn("type yes", out)
        self.assertFalse((h.root / "sudo.log").exists())
        self.assertEqual(h.installs(), [])

    def test_the_rows_of_a_dnf_plan(self):
        self.check_plan_rows("dnf", "     replacing  sunrise.noarch 1.0-1",
                             "this package would remove or replace software on this computer")

    def test_the_rows_of_a_zypper_plan(self):
        self.check_plan_rows("zypper", '<to-other><solvable name="sunrise" edition="1.0-1"/></to-other>',
                             "home could not look inside this file")

    def test_each_refusal_before_the_yes(self):
        cases = [
            ("other processor", lambda h: h.package(arch="arm64"), "this package is for another kind of computer"),
            ("a removal", lambda h: (h.set("trial-extra", "Remv oldthing [1.0]\n"), h.package())[1], "this package would remove or replace software on this computer"),
            ("the sources have it", lambda h: (h.set("sources", "hello\n"), h.package())[1], "hello is in this system's software sources -- install it from there"),
            ("a need nothing gives", lambda h: h.package(depends="libnowhere"), "this package needs libnowhere, which this system cannot get"),
            ("a .deb by name, other bytes", lambda h: (h.downloads / "hello_2.0.deb").write_bytes(b"MZ not a package") and h.downloads / "hello_2.0.deb", "home does not install this file"),
            ("a name with an escape", lambda h: h.package(name="he\x1b[2Jllo"), "home does not install this file"),
        ]
        for what, make, said in cases:
            with self.subTest(what):
                h = Home(self)
                path = make(h)
                h.open(path)
                w = h.window()
                w.closing(said)
                w.send("\n")
                code, out = w.end()
                self.assertNotIn("type yes", out)
                self.assertEqual(h.installs(), [])
                self.assertFalse((h.root / "sudo.log").exists(), "sudo never asked")


class Words(unittest.TestCase):
    @unittest.skipUnless(WORDS.exists(), "the writer's file is not on this machine")
    def test_the_catalogs_hold_the_writer_s_words(self):
        with WORDS.open(encoding="utf-8") as f:
            rows = list(csv.reader(f, delimiter="\t"))
        for row in rows[1:]:
            key, en = row[0], row[1]
            if key.startswith(("run-", "c5-", "nonadmin-")) or key in ("reply-many-packages", "reply-wrong-package", "record-finished",
                                                                         "pkg-update-prompt", "list-more", "record-stopped", "record-not-installed"):
                continue   # the program step's, the package found inside a program's, or a shared message of another shape
            for lang, col in (("pt_BR", 2), ("es", 3)):
                self.assertEqual(catalog(lang, en), row[col], (key, lang))
        for k, v in EN.items():
            self.assertIn([k, v], [r[:2] for r in rows])


class Run(unittest.TestCase):
    """from the yes to the closing lines"""

    def test_the_window_shortens_only_the_display_of_a_long_package_name(self):
        h = Home(self)
        name = "example-editor-extra-language-support-dictionaries"
        shown = name[:19] + "\u2026" + name[-20:]
        h.open(h.package(name=name))
        w = h.window()
        w.until("type yes to install " + shown + ": ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        self.assertEqual((h.root / "sudo.log").read_text().split()[-1], name)
        self.assertEqual(code, 0, out)
        self.assertIn(shown + " 2.0 is installed", plain(out))
        self.assertIn("to take it out: sudo apt remove " + name, plain(out))
        self.assertEqual(len(h.installs()), 1)

    def test_a_yes_installs_root_s_own_copy_and_says_what_is_new(self):
        h = Home(self)
        h.set("adds", "hello-updater.service\n")
        path = h.package()
        self.assertEqual(h.open(path), "opened a terminal: install hello_2.0.deb")
        self.assertIn("--app-id spark-shell-step-", (h.root / "window.line").read_text())
        w = h.window()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        rows = [l for l in plain(out) if l.strip()]
        self.assertIn("hello 2.0 is installed", rows)
        self.assertIn("it added a service that starts with the computer: hello-updater", rows)
        self.assertIn("to take it out: sudo apt remove hello", rows)
        self.assertLess(rows.index("hello 2.0 is installed"), rows.index("to take it out: sudo apt remove hello"))
        self.assertNotIn("if it does not work, the installer's own steps may be needed", rows, "a package file on its own")
        # the real run took root's copy, the same file the trial read again, never the person's
        inst = h.installs()
        self.assertEqual(len(inst), 1, h.log())
        copy = inst[0].split()[-1]
        self.assertTrue(copy.startswith(str(h.native / "var/lib/spark-shell/install.")), copy)
        self.assertIn("apt-get -s -q --no-install-recommends install " + copy, h.log())
        self.assertIn("--no-remove", inst[0])
        self.assertEqual([p.name for p in (h.native / "var/lib/spark-shell").iterdir() if p.name.startswith("install.") and p.is_dir()], [], "the copy's folder goes")
        sudo = (h.root / "sudo.log").read_text().split()
        self.assertEqual(sudo[:4], ["sh", str(REPO / "lib/step_root.sh"), "package", "apt"])
        self.assertEqual(sudo[5], str(path))
        # the band: set through the desktop, for this window's app id alone
        sway = (h.root / "sway.log").read_text()
        self.assertIn('mark --add "_spark-shell.band.spark-shell-step-', sway)
        self.assertIn(':install hello"', sway)
        self.assertIn(':hello 2.0 is installed"', sway)
        # the record: the day, the name, the folder, the sum, how it ended
        rec = h.record()
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]["name"], rec[0]["ended"], rec[0]["folder"]), ("hello 2.0", "installed", "~/downloads"))
        self.assertEqual(rec[0]["sum"], h.sums(path)[0])

    def test_keys_typed_before_the_question_are_thrown_away(self):
        h = Home(self)
        h.set("slow", "1.5")   # the trial takes a moment: a yes typed while it runs answers nothing
        path = h.package()
        h.open(path)
        w = h.window()
        w.send("yes\n")
        w.until("type yes to install hello: ")
        w.send("no\n")
        w.until("press Enter to close")
        w.send("yes\n")
        code, out = w.end()
        self.assertIn("hello is not installed without a typed yes", out)
        self.assertEqual(h.installs(), [])
        self.assertEqual(h.record(), [], "no yes, no run in the record")

    def test_sudo_refused_changes_nothing_and_the_record_says_stopped(self):
        h = Home(self)
        (h.root / "refuse").touch()
        path = h.package()
        h.open(path)
        w = h.window()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        self.assertIn("sudo refused: nothing was changed", out)
        self.assertEqual(h.installs(), [])
        self.assertEqual([r["ended"] for r in h.record()], ["stopped"])

    def test_closed_at_the_question_stops_everything(self):
        h = Home(self)
        h.open(h.package())
        w = h.window()
        w.until("type yes to install hello: ")
        w.hang_up()
        time.sleep(0.5)
        self.assertFalse((h.root / "sudo.log").exists())
        self.assertEqual(h.installs(), [])

    def test_once_the_tool_started_closing_the_window_cuts_nothing(self):
        h = Home(self)
        h.set("tool-slow", "2")
        h.open(h.package())
        w = h.window()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("installing hello")
        deadline = time.time() + 10
        while not h.installs() and time.time() < deadline:
            time.sleep(0.1)
        w.hang_up()
        deadline = time.time() + 15
        while not (h.pkg / "tool-ended").exists() and time.time() < deadline:
            time.sleep(0.2)
        self.assertTrue((h.pkg / "tool-ended").exists(), "the package tool ran to its end")
        time.sleep(1)
        self.assertEqual([r["ended"] for r in h.record()], ["installed"], "the ending from the root part")

    def test_a_failed_install_names_what_it_added_and_the_system_s_repair(self):
        h = Home(self)
        h.set("fail", "")
        h.set("adds", "hello-updater.service\n")
        h.set("audit", "The following packages are only half configured\n hello\n")
        h.open(h.package())
        w = h.window()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        rows = [l for l in plain(out) if l.strip()]
        self.assertIn("the step stopped: earlier changes stay", rows)
        self.assertIn("it added a service that starts with the computer: hello-updater", rows)
        self.assertIn("the package tool was left unfinished -- run sudo dpkg --configure -a", rows)
        self.assertNotIn("to take it out: sudo apt remove hello", rows)
        self.assertFalse(any("--configure" in l for l in h.log()), "home repairs nothing itself")
        self.assertEqual([r["ended"] for r in h.record()], ["stopped"])

    def test_package_text_is_cleaned_before_the_screen_and_the_record(self):
        h = Home(self)
        h.set("tool-says", "\x1b]0;a title from the package\x07Setting up hello \u202eexe.txt")
        h.set("signer", "Mak\x1b[31mers\u200b")
        h.open(h.package(files={"usr/lib/systemd/system/he\u202ello.service": "[Service]\nExecStart=/x\n"}))
        w = h.window()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        self.assertNotIn("\x1b]0;", out)
        self.assertNotIn("\u202e", out)
        self.assertNotIn("\u200b", out)
        self.assertIn("signed by Mak[31mers", plain(out)[0:0] or out.replace("\x1b", ""))
        self.assertNotIn("a title from the package", (h.root / "sway.log").read_text())
        self.assertNotIn("\u202e", json.dumps(h.record(), ensure_ascii=False))

    def test_the_rpm_families(self):
        for pm, takeout in (("dnf", "sudo dnf remove hello"), ("zypper", "sudo zypper remove hello")):
            with self.subTest(pm):
                h = Home(self, pm)
                h.set("installed", "hello 1.0-1\n")
                h.set("available", "libgreet\n")
                h.set("rpm-depends", "libgreet")
                path = h.package(files={"usr/lib/systemd/system/hellod.service": "[Service]\nExecStart=/x\n"})
                h.open(path)
                w = h.window()
                out = w.until("type yes to update hello from 1.0-1 to 2.0-1: ")
                title, lines = question(out + "type yes")
                self.assertEqual(title, "update hello from 1.0-1 to 2.0-1")
                self.assertEqual(lines, ["also installs libgreet", "nobody this system knows signed it", words("en")["pkg-origin"],
                                         words("en")["pkg-service"].replace("%s", "hellod.service")])
                w.send("yes\n")
                w.until("press Enter to close")
                w.send("\n")
                code, out = w.end()
                rows = [l for l in plain(out) if l.strip()]
                self.assertIn("hello 2.0-1 is updated", rows)
                self.assertIn("to take it out: " + takeout, rows)
                self.assertEqual(len(h.installs()), 1, h.log())


class Root(unittest.TestCase):
    """step_root.sh package: its fixed action and what it takes"""

    def setUp(self):
        self.h = Home(self)
        self.path = self.h.package()
        self.sum, self.plan = self.h.sums(self.path)
        self.win = subprocess.Popen(["sleep", "60"])
        self.addCleanup(self.win.kill)

    def args(self, **kw):
        a = {"pm": "apt", "win": str(self.win.pid), "file": str(self.path), "sum": self.sum, "plan": self.plan, "name": "hello"}
        a.update(kw)
        return [a["pm"], a["win"], a["file"], a["sum"], a["plan"], a["name"]]

    def test_the_package_tool_does_not_inherit_the_install_lock(self):
        for pm in FAMILIES:
            with self.subTest(pm):
                h = Home(self, pm)
                h.set("check-lock", "yes")
                path = h.package()
                digest, plan = h.sums(path)
                code, out = h.root_half(*self.args(pm=pm, file=str(path), sum=digest, plan=plan))
                self.assertEqual(code, 0, out)
                self.assertEqual((h.pkg / "tool-lock").read_text(), "clear")

    def test_it_installs_with_the_right_word_and_nothing_else(self):
        code, out = self.h.root_half(*self.args())
        self.assertEqual(code, 0, out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("@")], ["@installing hello", "@installed", "@ended installed"])

    def test_who_asked(self):
        for what, env in (("no sudo user", {"SUDO_USER": None}), ("an empty one", {"SUDO_USER": ""}), ("root", {"SUDO_USER": "root"}),
                          ("another number", {"SUDO_UID": str(MY_UID + 1)})):
            with self.subTest(what):
                code, out = self.h.root_half(*self.args(), env=env)
                self.assertEqual((code, out.strip()), (2, "@not-allowed"))
        for what, line in (("not on the list", ""), ("the name with another number", "%s:%d\n" % (ME, MY_UID + 1))):
            with self.subTest(what):
                self.h.switch(True, line)
                code, out = self.h.root_half(*self.args())
                self.assertEqual((code, out.strip()), (2, "@not-allowed"))
        self.assertEqual(self.h.installs(), [])

    def test_what_it_takes(self):
        bad = [{"pm": "pacman"}, {"pm": "-y"}, {"win": "1x"}, {"file": "hello_2.0.deb"}, {"file": str(self.path) + "\n"},
               {"sum": self.sum[:-1]}, {"sum": self.sum.upper()}, {"plan": "x" * 64}, {"name": "-hello"}, {"name": "he llo"}]
        for kw in bad:
            with self.subTest(**kw):
                code, out = self.h.root_half(*self.args(**kw))
                self.assertEqual((code, out.strip()), (2, "@bad-argument"))
        code, out = self.h.root_half(*self.args()[:5])
        self.assertEqual((code, out.strip()), (2, "@bad-argument"))
        self.assertEqual(self.h.installs(), [])

    def test_a_file_changed_after_the_question_or_a_link_stops_it(self):
        other = deb(self.h.root / "other.deb", "hello", "2.1")
        link = self.h.downloads / "link.deb"
        link.symlink_to(other)
        for what, file in (("changed", None), ("a link", link)):
            with self.subTest(what):
                if file is None:
                    deb(self.path, "hello", "2.1")
                code, out = self.h.root_half(*self.args(file=str(file or self.path)))
                self.assertEqual(code, 1)
                self.assertEqual([l for l in out.splitlines() if l.startswith("@")], ["@changed", "@ended stopped"])
        self.assertEqual(self.h.installs(), [])

    def test_a_trial_that_differs_on_root_s_copy_stops_it(self):
        self.h.set("trial-extra", "Inst libsurprise (1.0 fixture [amd64])\n")
        code, out = self.h.root_half(*self.args())
        self.assertEqual([l for l in out.splitlines() if l.startswith("@")], ["@trial-changed", "@ended stopped"])
        self.assertEqual(self.h.installs(), [])

    def test_a_window_closed_before_the_tool_stops_it(self):
        self.win.kill()
        self.win.wait()
        code, out = self.h.root_half(*self.args())
        self.assertEqual([l for l in out.splitlines() if l.startswith("@")], ["@ended stopped"])
        self.assertEqual(self.h.installs(), [])

    def test_a_folder_left_by_a_cut_off_run_goes_with_the_next(self):
        left = self.h.native / "var/lib/spark-shell/install.cutoff"
        left.mkdir(parents=True)
        (left / "package.deb").write_bytes(b"x")
        self.h.root_half(*self.args())
        self.assertFalse(left.exists())


class Record(unittest.TestCase):
    """the record (E): the last 50 runs, this account's alone, never a model's"""

    def rec(self, h, *args):
        got = subprocess.run([sys.executable, "-I", str(REPO / "lib/package_file.py"), "record", *args], env=h.env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)
        return got.stdout.strip()

    def test_the_last_fifty_readable_by_this_account_alone(self):
        h = Home(self)
        for i in range(55):
            rid = self.rec(h, "add", "pkg%d 1.0" % i, "~/downloads", "a" * 64, "sudo apt remove pkg%d" % i, "1")
            self.rec(h, "set", rid, "ended", "installed")
        runs = h.record()
        self.assertEqual(len(runs), 50)
        self.assertEqual((runs[0]["name"], runs[-1]["name"]), ("pkg54 1.0", "pkg5 1.0"), "newest first")
        f = h.root / "state/spark-shell/system/downloads.record"
        self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600")
        self.assertEqual(oct(f.parent.stat().st_mode & 0o777), "0o700")

    def test_a_run_whose_window_closed_takes_its_ending_from_the_root_part(self):
        h = Home(self)
        log = h.root / "install.log"
        log.write_text("@installing hello\n@installed\n")
        rid = self.rec(h, "add", "hello 2.0", "~/downloads", "a" * 64, "sudo apt remove hello", str(os.getpid()))   # its window open
        self.rec(h, "set", rid, "log", str(log))
        self.assertEqual(h.record()[0]["ended"], "pending", "the root part has not said its last word")
        with log.open("a") as f:
            f.write("@ended installed\n")
        self.assertEqual(h.record()[0]["ended"], "installed")
        self.assertFalse(log.exists())
        # a window gone with no word from a root part: stopped
        self.rec(h, "add", "gone 1.0", "~/downloads", "a" * 64, "sudo apt remove gone", "999999")
        self.assertEqual(h.record()[0]["ended"], "stopped")

    def test_the_list_and_a_run_s_page_are_the_person_s(self):
        h = Home(self)
        rid = self.rec(h, "add", "hello 2.0", "~/downloads", "b" * 64, "sudo apt remove hello", "1")
        self.rec(h, "set", rid, "ended", "installed")
        for person, lang in (("", "en"), ("1", "en"), ("1", "pt_BR")):
            with self.subTest(person=person, lang=lang):
                env = {**h.env, "PROVIDE_PERSON": person, "SPARK_LANG": lang}
                rows = subprocess.run(["sh", "-c", HALF.replace('"$@"\n', 'provide_person_ok() { [ "$PERSON" = 1 ]; }\n'
                                                                 'install_record_count; install_record_rows; install_record_page "$RID"\n'), "half", str(REPO), "apt"],
                                      env={**env, "PERSON": person, "RID": rid}, capture_output=True, text=True, timeout=60)
                if not person:
                    self.assertEqual(rows.stdout.strip(), "0", "a model sees no count, no list, no page")
                    continue
                out, text, at = [], rows.stdout, 0
                while text[at:].strip():   # the count, the list, the page: one JSON value each
                    value, at = json.JSONDecoder().raw_decode(text, len(text) - len(text[at:].lstrip()))
                    out.append(value)
                self.assertEqual(out[0], 1)
                listed = out[1]["rows"]
                self.assertEqual([(r["text"], r["columns"][0]) for r in listed], [("hello 2.0", words(lang)["record-installed"])])
                page = out[2]
                text = "\n".join(page["lines"])
                self.assertIn("b" * 64, text)
                self.assertIn("~/downloads", text)
                self.assertIn(words(lang)["pkg-take-out"].replace("%s", "sudo apt remove hello"), text)


# --- a package found inside a program file (H): a wrapper whose script and program leave a marker if they ever run
WRAPPER = b'#!/bin/sh\ntouch "$HOME/wrapper-ran"\nexit 0\n'


def program(path, members, comment=b""):
    """a program file: the wrapper's script, then a zip appended to it; MEMBERS: (name, bytes) or ZipInfo pairs"""
    import zipfile
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members:
            z.writestr(name, data)
    path.write_bytes(WRAPPER + raw.getvalue())
    path.chmod(0o755)
    return path


def inside(h, **kw):
    """the members of a usual wrapper: its own installer (a marker if it runs), a licence, and the package"""
    deb(h.root / "inner.deb", **kw)
    return [("installer/setup.sh", b'#!/bin/sh\ntouch "$HOME/wrapper-ran"\n'), ("LICENSE.txt", b"terms"),
            ("packages/hello_2.0_amd64.deb", (h.root / "inner.deb").read_bytes())]


FOUND = HALF.replace('"$@"\n', '''provide_refuse() { printf 'refused %s\\n' "$2"; }
install_opened() { printf 'opened %s\\n' "$2"; }
step_admin() { [ ! -e "$HOME/plain" ]; }
install_found x "$@"
''')


class Found(unittest.TestCase):
    """H: one package of this system's kind in a zip appended to a program file, and nothing of the program runs"""

    def find(self, h, path, lang="en"):
        got = subprocess.run(["sh", "-c", FOUND, "half", str(REPO), h.pm, str(path)], env={**h.env, "SPARK_LANG": lang},
                             capture_output=True, text=True, timeout=120)
        return got.stdout.strip()

    def tearDown(self):
        for h in getattr(self, "homes", []):
            self.assertFalse((h.root / "wrapper-ran").exists(), "nothing of the wrapper ran")

    def home(self, **kw):
        h = Home(self, **kw)
        self.homes = getattr(self, "homes", []) + [h]
        return h

    def test_one_package_found_is_the_package_step_with_the_wrapper_s_three_lines(self):
        for lang in ("en", "pt_BR", "es"):
            with self.subTest(lang=lang):
                h = self.home()
                outer = program(h.downloads / "setup.run", inside(h))
                self.assertEqual(self.find(h, outer, lang), "opened " + catalog(lang, "opened a terminal: %s").replace("%s", catalog(lang, "install %s").replace("%s", "setup.run")))
                w = h.window(lang)
                w.until(catalog(lang, "type yes to %s: ").split("%s")[0])
                out = w.text()
                title, lines = question(out + "type yes")
                W = {k: catalog(lang, v) for k, v in EN.items()}
                self.assertEqual(title, W["pkg-title"].replace("%s", "hello 2.0"))
                self.assertEqual(lines, [catalog(lang, "home found one package inside %s").replace("%s", "setup.run"),
                                         catalog(lang, "home installs that package only: the installer's own steps are skipped"),
                                         catalog(lang, "the maker's license was not shown, and installing may mean you accept it: %s").replace("%s", "LICENSE.txt"),
                                         W["pkg-unsigned"], W["pkg-origin"], W["pkg-scripts"]], out)
                w.send("no\n")
                w.closing(W["pkg-no-yes"].replace("%s", "hello"))
                w.send("\n")
                w.end(10)
                self.assertEqual(h.installs(), [])
                self.assertEqual(list((h.root / "state/spark-shell/system").glob("found.*")), [], "its folder goes at every ending")

    def test_installed_from_the_found_package_the_record_has_both_names_and_sums(self):
        h = self.home()
        outer = program(h.downloads / "setup.run", inside(h))
        self.assertTrue(self.find(h, outer).startswith("opened "))
        w = h.window()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        rows = [l for l in plain(out) if l.strip()]
        at = rows.index("hello 2.0 is installed")
        self.assertEqual(rows[at + 1:at + 3], ["if it does not work, the installer's own steps may be needed", "to take it out: sudo apt remove hello"])
        rec = h.record()[0]
        import hashlib
        self.assertEqual((rec["name"], rec["file"], rec["ended"]), ("hello 2.0", "setup.run", "installed"))
        self.assertEqual(rec["file_sum"], hashlib.sha256(outer.read_bytes()).hexdigest())
        self.assertEqual(rec["sum"], hashlib.sha256((h.root / "inner.deb").read_bytes()).hexdigest())
        self.assertEqual(list((h.root / "state/spark-shell/system").glob("found.*")), [])

    def test_the_program_file_changed_between_the_look_and_the_yes(self):
        h = self.home()
        outer = program(h.downloads / "setup.run", inside(h))
        self.find(h, outer)
        w = h.window()
        w.until("type yes to install hello: ")
        with outer.open("ab") as f:
            f.write(b"\0")
        w.send("yes\n")
        w.closing("the file changed after the question: nothing was changed")
        w.send("\n")
        w.end(10)
        self.assertEqual(h.installs(), [])
        self.assertFalse((h.root / "sudo.log").exists())

    def test_each_shape_home_refuses_to_read(self):
        import zipfile
        h0 = self.home()
        cases = {
            "two packages": (lambda h: inside(h) + [("more/other.deb", (h.root / "inner.deb").read_bytes())], "this file holds more than one package"),
            "none": (lambda h: [("installer/setup.sh", b"x"), ("LICENSE.txt", b"terms")], "home cannot install from this program yet"),
            "the other kind": (lambda h: [("pkg/hello.rpm", b"\xed\xab\xee\xdb" + bytes(100))], "the package in this file is for another system"),
            "a zip inside the zip": (lambda h: inside(h) + [("extra/more.zip", b"PK\x05\x06" + bytes(18))], "home could not look inside this file"),
            "a .deb by name with other bytes": (lambda h: [("hello.deb", b"MZ not a package")], "home does not install this file"),
        }
        for what, (members, said) in cases.items():
            with self.subTest(what):
                h = self.home()
                outer = program(h.downloads / "setup.run", members(h))
                self.assertEqual(self.find(h, outer), "refused " + said)
                self.assertFalse((h.root / "window").exists())
                self.assertEqual(list((h.root / "state/spark-shell/system").glob("found.*")), [])

    def test_names_links_passwords_sizes_and_a_cut_off_file(self):
        import zipfile
        # a name with ../ and one with a line break: they only pick the entry, which is written under home's own name
        for name in ("../../../escaped.deb", "pkg/he\nllo.deb"):
            with self.subTest(name=name):
                h = self.home()
                deb(h.root / "inner.deb")
                outer = program(h.downloads / "setup.run", [(name, (h.root / "inner.deb").read_bytes())])
                self.assertTrue(self.find(h, outer).startswith("opened "))
                self.assertFalse((h.downloads.parent / "escaped.deb").exists())
                found = list((h.root / "state/spark-shell/system").glob("found.*/package.deb"))
                self.assertEqual(len(found), 1)
                got = subprocess.run([sys.executable, "-I", str(REPO / "lib/package_file.py"), "find", "apt", str(outer), str(h.root / "again.deb")],
                                     env=h.env, capture_output=True, text=True, timeout=60).stdout
                self.assertNotIn("\n", dict(l.split("=", 1) for l in got.splitlines())["entry"].strip("'"))
        h = self.home()
        deb(h.root / "inner.deb")
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as z:
            link = zipfile.ZipInfo("hello.deb")
            link.external_attr = (0o120777) << 16   # a link entry
            z.writestr(link, "/etc/passwd")
        (h.downloads / "link.run").write_bytes(WRAPPER + raw.getvalue())
        self.assertEqual(self.find(h, h.downloads / "link.run"), "refused home could not look inside this file")
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as z:
            z.writestr("hello.deb", (h.root / "inner.deb").read_bytes())
        locked = bytearray(raw.getvalue())   # a password-protected entry: the flag's first bit, in both its headers
        locked[6] |= 1
        locked[locked.rfind(b"PK\x01\x02") + 8] |= 1
        (h.downloads / "locked.run").write_bytes(WRAPPER + bytes(locked))
        self.assertEqual(self.find(h, h.downloads / "locked.run"), "refused home could not look inside this file")
        # a stated size that is false: the bytes as they come out decide, and they do not match it
        good = program(h.root / "good.run", inside(h))
        data = bytearray(good.read_bytes())
        at = data.rfind(b"PK\x01\x02")
        while at > 0 and not data[at + 46:].startswith(b"packages/"):
            at = data.rfind(b"PK\x01\x02", 0, at)
        struct.pack_into("<I", data, at + 24, 10)   # the central directory's uncompressed size
        (h.downloads / "lies.run").write_bytes(bytes(data))
        self.assertEqual(self.find(h, h.downloads / "lies.run"), "refused home could not look inside this file")
        # a cut-off file: its end, with the zip's directory, never came
        (h.downloads / "cut.run").write_bytes(good.read_bytes()[:-200])
        self.assertEqual(self.find(h, h.downloads / "cut.run"), "refused home cannot install from this program yet")
        self.assertEqual(list((h.root / "state/spark-shell/system").glob("found.*")), [])

    def test_a_zip_that_grows_without_end_stops_at_a_gibibyte(self):
        import zlib
        h = self.home()
        squeeze = zlib.compressobj(9, zlib.DEFLATED, -15)
        body, block = b"", bytes(1 << 24)
        for _ in range(68):   # 1.06 GiB of zeros
            body += squeeze.compress(block)
        body += squeeze.flush()
        size = 68 << 24
        crc = 0
        for _ in range(68):
            crc = zlib.crc32(block, crc)
        name = b"hello.deb"
        local = struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, 0, 8, 0, 0, crc, len(body), size & 0xFFFFFFFF, len(name), 0) + name
        central = struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 20, 0, 8, 0, 0, crc, len(body), size & 0xFFFFFFFF, len(name), 0, 0, 0, 0, 0o100644 << 16, 0) + name
        end = struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, 1, 1, len(central), len(local) + len(body), 0)
        (h.downloads / "bomb.run").write_bytes(WRAPPER + local + body + central + end)
        self.assertEqual(self.find(h, h.downloads / "bomb.run"), "refused home could not look inside this file")
        self.assertEqual(list((h.root / "state/spark-shell/system").glob("found.*")), [])

    def test_no_switch_and_a_plain_account(self):
        h = self.home(on=False)
        outer = program(h.downloads / "setup.run", inside(h))
        got = Provide.enter(Provide(), h, outer)
        self.assertIn("home does not run program files", json.dumps(got))
        self.assertEqual(list((h.root / "state/spark-shell/system").glob("found.*")), [], "nothing inside was read")
        h = self.home()
        (h.root / "plain").touch()
        outer = program(h.downloads / "setup.run", inside(h))
        self.assertEqual(self.find(h, outer), "refused needs an administrator")


class Later(unittest.TestCase):
    """the reviewer's ruling: where the package tool makes no trial run without root, root's half makes it on its own
    copy and asks the second yes itself, from the window's own terminal, when the plan adds packages"""

    def open(self, pm="zypper", deps="", lang="en", **kw):
        h = Home(self, pm)
        h.set("root-only", "")
        if deps:
            h.set("root-deps", deps)
            h.set("available", deps.replace(",", "\n") + "\n")
        path = h.package(**kw)
        h.open(path, lang)
        w = h.window(lang)
        link = h.native / "proc" / str(w.p.pid) / "fd" / "0"   # the window's own terminal, as /proc names it
        link.parent.mkdir(parents=True)
        link.symlink_to(w.tty)
        return h, w

    def answer(self, w, yes, first="yes"):
        w.until("type yes to install hello: ")
        w.send(first + "\n")
        w.until("type yes to install these too: ")
        w.send(yes)

    def test_the_question_says_it_tells_after_the_password_in_three_languages(self):
        for pm in ("zypper", "dnf"):
            for lang in ("en", "pt_BR", "es"):
                with self.subTest(pm=pm, lang=lang):
                    h, w = self.open(pm, lang=lang)
                    w.until(catalog(lang, "type yes to %s: ").split("%s")[0])
                    rows = [l for l in plain(w.text().split("\x1b[H\x1b[2J")[-1]) if l.strip()]
                    first = catalog(lang, "this system tells what else it needs only after your password,")
                    self.assertIn(first, rows)
                    self.assertEqual(rows[rows.index(first) + 1], "  " + catalog(lang, "and home asks again if it needs more"))
                    self.assertNotIn(catalog(lang, "home could not look inside this file"), w.text())
                    self.assertNotIn(catalog(lang, "checking what it needs"), w.text(), "nothing is checked before the password here")
                    w.send("no\n")
                    w.closing(catalog(lang, "%s is not installed without a typed yes").replace("%s", "hello"))
                    w.send("\n")
                    w.end(10)
                    self.assertEqual(h.installs(), [])

    def test_this_package_alone_goes_on_with_no_second_question(self):
        h, w = self.open()
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        self.assertNotIn("type yes to install these too", out)
        self.assertIn("hello 2.0-1 is installed", out)
        trials = [l for l in h.log() if "--dry-run" in l]
        self.assertEqual(len(trials), 3, "the person's, refused; root's on its copy; root's again before the real run")
        self.assertTrue(all("/var/lib/spark-shell/install." in l for l in trials[1:]), trials)

    def test_a_plan_that_adds_packages_asks_again_and_a_yes_goes_on(self):
        h, w = self.open(deps="libgreet,libwave")
        self.answer(w, "yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        rows = [l for l in plain(out) if l.strip()]
        at = rows.index("this also installs:")
        self.assertEqual(rows[at + 1], "  libgreet, libwave")
        self.assertEqual(rows[at - 1], "install hello 2.0-1", "the second question on a clean window under the step's name")
        self.assertIn("hello 2.0-1 is installed", rows)
        self.assertEqual(len(h.installs()), 1)
        self.assertEqual(len([l for l in h.log() if "--dry-run" in l]), 3, "after the second yes the trial once more")

    def test_a_no_enter_alone_or_a_closed_window_installs_nothing(self):
        for what, keys in (("no", "no\n"), ("Enter alone", "\n"), ("a closed window", None)):
            with self.subTest(what):
                h, w = self.open(deps="libgreet")
                if keys is None:
                    w.until("type yes to install hello: ")
                    w.send("yes\n")
                    w.until("type yes to install these too: ")
                    w.hang_up()
                    deadline = time.time() + 15
                    while time.time() < deadline and not any(r["ended"] == "declined" for r in h.record()):
                        time.sleep(0.3)
                else:
                    self.answer(w, keys)
                    w.until("press Enter to close")
                    self.assertIn("nothing was installed", w.text())
                    w.send("\n")
                    w.end()
                self.assertEqual(h.installs(), [])
                self.assertEqual([r["ended"] for r in h.record()], ["declined"])
                self.assertEqual([p for p in (h.native / "var/lib/spark-shell").iterdir() if p.is_dir()], [], "the copy is gone")

    def test_forty_names_every_one_shown_in_rows_of_72(self):
        names = ["lib%s-tools%d" % ("x" * (i % 7), i) for i in range(38)] + ["libX11-6", "libatk-1_0-0"]
        h, w = self.open(deps=",".join(names))
        w.until("type yes to install hello: ")
        w.send("yes\n")
        out = w.until("type yes to install these too: ")
        rows = [l for l in plain(out.split("\x1b[H\x1b[2J")[-1]) if l.strip()]
        listed = rows[rows.index("this also installs:") + 1:-1]
        self.assertTrue(all(r.startswith("  ") and len(r) <= 72 and r.rstrip().endswith(",") for r in listed[:-1]), listed)
        self.assertEqual(" ".join(r.strip() for r in listed).replace(",", "").split(), sorted(names, key=str.lower))
        self.assertLess(" ".join(listed).index("libatk-1_0-0"), " ".join(listed).index("libX11-6"), "without regard to case")
        self.assertNotIn("more", " ".join(listed))
        w.send("\n")
        w.until("press Enter to close")
        w.send("\n")
        w.end()

    def test_the_band_says_installing_only_when_the_tool_starts(self):
        h, w = self.open(deps="libgreet")
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("type yes to install these too: ")
        self.assertNotIn("installing hello", h.bands())
        self.assertIn("checking what it needs", w.text(), "after the password, on a clean window")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        w.end()
        self.assertIn("installing hello", h.bands())

    def test_keys_typed_before_the_second_question_are_thrown_away(self):
        h, w = self.open(deps="libgreet")
        w.until("type yes to install hello: ")
        w.send("yes\nyes\n")   # a second yes typed ahead, before the question was asked
        w.until("type yes to install these too: ")
        w.send("no\n")
        w.until("press Enter to close")
        w.send("\n")
        w.end()
        self.assertEqual(h.installs(), [])

    def test_root_s_plan_is_refused_never_asked(self):
        for what, extra, deps, said in (
                ("a removal", '<to-remove><solvable type="package" name="oldthing" edition="1"/></to-remove>', "", "this package would remove or replace software on this computer"),
                ("a source", "", "maker-repos", "this package would add a software source or a signing key"),
                ("a need nothing gives", "", "libnowhere", "this package needs libnowhere, which this system cannot get")):
            with self.subTest(what):
                h = Home(self, "zypper")
                h.set("root-only", "")
                if extra:
                    h.set("trial-extra", extra)
                if deps:
                    h.set("root-deps", deps)
                    if deps != "libnowhere":
                        h.set("available", deps + "\n")
                h.open(h.package())
                w = h.window()
                w.until("type yes to install hello: ")
                w.send("yes\n")
                w.until("press Enter to close")
                w.send("\n")
                code, out = w.end()
                rows = [l for l in plain(out.split("\x1b[H\x1b[2J")[-1]) if l.strip()]
                self.assertEqual(rows[:4], ["install hello 2.0-1", said, "nothing was installed", "press Enter to close"])
                self.assertNotIn("type yes to install these too", out)
                self.assertEqual(h.installs(), [])
                self.assertEqual([r["ended"] for r in h.record()], ["declined"])

    def test_a_plan_that_differs_after_the_second_yes_stops(self):
        h, w = self.open(deps="libgreet")
        w.until("type yes to install hello: ")
        w.send("yes\n")
        w.until("type yes to install these too: ")
        h.set("root-deps", "libgreet,libother")
        h.set("available", "libgreet\nlibother\n")
        w.send("yes\n")
        w.until("press Enter to close")
        w.send("\n")
        code, out = w.end()
        self.assertIn("the step was given something it does not take: nothing was changed", out)
        self.assertEqual(h.installs(), [])

    def test_the_answer_comes_from_a_terminal_of_the_caller_s_alone(self):
        h = Home(self)
        for link in ("/dev/null", str(h.root / "nothing")):
            got = subprocess.run([sys.executable, "-I", str(REPO / "lib/package_file.py"), "ask", link],
                                 env={**h.env, "SUDO_UID": str(MY_UID)}, input="yes\n", capture_output=True, text=True, timeout=30)
            self.assertEqual(got.returncode, 1, link)
        self.assertEqual(subprocess.run([sys.executable, "-I", str(REPO / "lib/package_file.py"), "ask", "/dev/tty"],
                                        env={**h.env, "SUDO_UID": str(MY_UID + 1)}, capture_output=True, timeout=30).returncode, 1)

    def test_a_name_the_sources_offer_and_more_than_three_licence_files(self):
        h = Home(self)
        h.set("sources", "hello\n")
        h.open(h.package())
        w = h.window()
        w.closing("hello is in this system's software sources -- install it from there")
        w.send("\n")
        w.end(10)
        h = Home(self)
        deb(h.root / "inner.deb")
        members = [("packages/hello.deb", (h.root / "inner.deb").read_bytes())] + [("LICENSE.%s" % c, b"x") for c in ("de", "en", "es", "fr", "pt")]
        outer = program(h.downloads / "setup.run", members)
        subprocess.run(["sh", "-c", FOUND, "half", str(REPO), "apt", str(outer)], env=h.env, capture_output=True, text=True, timeout=120)
        w = h.window()
        out = w.until("type yes to install hello: ")
        self.assertIn("accept it: LICENSE.de, LICENSE.en, LICENSE.es and 2 more", " ".join(l.strip() for l in plain(out)))
        w.send("no\n")
        w.closing("hello is not installed without a typed yes")
        w.send("\n")
        w.end(10)


class Rooted(Provider):
    """home's provider as the dialog starts it, with ROOT the one folder it may reach"""

    def __init__(self, argv, env, root):
        self.consent = mcp_client.Consent()
        self.p = self.consent.spawn(argv, env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = 0
        self.ask('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {'roots': {}}, 'clientInfo': {'name': 'spark-dialog', 'version': '0'}})
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": root.as_uri()}]}}) + "\n")
        self.p.stdin.flush()


class Provide(unittest.TestCase):
    """the row and Enter, through the provider as home runs it"""

    def files(self, h, *messages):
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "clientInfo": {"name": "test", "version": "0"}, "capabilities": {"roots": {}}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": h.root.as_uri()}]}}]
        msgs += [{"jsonrpc": "2.0", "id": i + 1, **m} for i, m in enumerate(messages)]
        out = subprocess.run([str(REPO / "spark-shell"), "provide", "files"], input="\n".join(map(json.dumps, msgs)) + "\n",
                             text=True, capture_output=True, env=h.env, timeout=60)
        got = {}
        for line in out.stdout.splitlines():
            m = json.loads(line)
            if isinstance(m.get("id"), int) and m["id"] > 0:
                got[m["id"]] = m.get("result", m)
        return [got.get(i + 1) for i in range(len(messages))]

    def folder(self, h):
        import base64
        uri = "spark-shell://files/rows/" + base64.urlsafe_b64encode(str(h.downloads.resolve()).encode()).decode().rstrip("=")
        got = self.files(h, {"method": "resources/read", "params": {"uri": uri}})[0]
        return {r["text"]: r for r in json.loads(got["contents"][0]["text"])["rows"]}

    def test_the_row_says_install_with_the_switch_on_for_this_system_s_packages(self):
        h = Home(self)
        h.package()
        rpm(h.downloads / "hello.rpm")
        (h.downloads / "setup.run").write_bytes(b"\x7fELF")
        (h.downloads / "notes.txt").write_text("x")
        rows = self.folder(h)
        at = lambda name: {"path": str((h.downloads / name).resolve())}
        self.assertEqual(rows["hello_2.0.deb"]["tool"], {"name": "files_install", "arguments": at("hello_2.0.deb"), "said": "install"})
        self.assertEqual(rows["hello.rpm"]["tool"], {"name": "files_install", "arguments": at("hello.rpm"), "said": "open"}, "an .rpm on Debian")
        self.assertEqual(rows["setup.run"]["tool"], {"name": "files_install", "arguments": at("setup.run"), "said": "open"})
        self.assertNotIn("tool", rows["notes.txt"])
        h.switch(False)
        self.assertEqual(self.folder(h)["hello_2.0.deb"]["tool"]["said"], "open", "off: what the file is, nothing more")

    def test_a_model_never_starts_it(self):
        h = Home(self)
        path = h.package()
        got = self.files(h, {"method": "tools/list", "params": {}}, {"method": "tools/call", "params": {"name": "files_install", "arguments": {"path": str(path)}}})
        self.assertNotIn("files_install", [t["name"] for t in got[0]["tools"]])
        self.assertTrue(got[1].get("isError") or "error" in got[1], got[1])
        self.assertFalse((h.root / "window").exists())
        self.assertFalse(any("apt-get" in l or "dpkg" in l for l in h.log()), "nothing inside the file was read")

    def test_search_and_recent_rows_never_install(self):
        h = Home(self)
        h.package()
        got = self.files(h, {"method": "resources/read", "params": {"uri": "spark-shell://files/rows/match/hello"}},
                         {"method": "resources/read", "params": {"uri": "spark-shell://files/rows/recent"}})
        for g in got:
            if g and "contents" in g:
                for r in json.loads(g["contents"][0]["text"])["rows"]:
                    self.assertNotEqual((r.get("tool") or {}).get("name"), "files_install", r)

    def enter(self, h, path, person=True):
        """a person's Enter on the row: the provider with a grant, as the dialog sends it"""
        env = {**h.env, "SWAYSOCK": str(h.root / "sway.sock")}
        stub(h.bins, "foot", '#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/foot.log"\n')
        with Rooted(["sh", str(REPO / "spark-shell"), "provide", "files"], env, h.root) as p:
            mcp_client.PROTECTED.add("files_install")
            try:
                return p.call("files_install", path=str(path))
            finally:
                mcp_client.PROTECTED.discard("files_install")

    def home_enter(self, h, name):
        """the call home makes for Enter on the row NAME, by component/dialog/src/model.rs: the row's own tool as the
        provider gave it, else its kind's tool filled with the row's args. Nothing is added here."""
        import base64
        uri = "spark-shell://files/rows/" + base64.urlsafe_b64encode(str(h.downloads.resolve()).encode()).decode().rstrip("=")
        page = json.loads(self.files(h, {"method": "resources/read", "params": {"uri": uri}})[0]["contents"][0]["text"])
        row = {r["text"]: r for r in page["rows"]}[name]
        if "tool" in row:
            return row["tool"]["name"], row["tool"].get("arguments", {})
        return page["kinds"][row["kind"]]["tool"]["name"], row.get("args", {})

    def test_enter_on_the_row_reaches_the_step_with_its_file(self):
        """the row as home gets it, and Enter's own call built from that row: a package, a program, a plain file"""
        h = Home(self, on=False)
        package = h.package()
        program = h.downloads / "setup.run"
        program.write_bytes(b"\x7fELF\x02\x01\x01" + bytes(60))
        (h.downloads / "notes.txt").write_text("x")
        stub(h.bins, "id", '#!/bin/sh\nif [ "$1" = -nG ]; then echo wheel; exit 0; fi\nexec %s "$@"\n' % shutil.which("id"))
        for name, path, said in ((package.name, package, "home does not install package files"), ("setup.run", program, "home cannot install from this program yet")):
            with self.subTest(name):
                tool, arguments = self.home_enter(h, name)
                self.assertEqual((tool, arguments), ("files_install", {"path": str(path.resolve())}))
                env = {**h.env, "SWAYSOCK": str(h.root / "sway.sock")}
                with Rooted(["sh", str(REPO / "spark-shell"), "provide", "files"], env, h.root) as p:
                    mcp_client.PROTECTED.add("files_install")
                    try:
                        got = p.call(tool, **arguments)
                    finally:
                        mcp_client.PROTECTED.discard("files_install")
                self.assertNotIn("missing path", json.dumps(got))
                self.assertIn(said, json.dumps(got))
        self.assertEqual(self.home_enter(h, "notes.txt"), ("files_open", {"path": str((h.downloads / "notes.txt").resolve())}), "a plain file opens as before")

    def test_enter_with_the_switch_off_reads_nothing_inside(self):
        h = Home(self, on=False)
        path = h.package()
        got = self.enter(h, path)
        self.assertEqual(h.log(), [], "the switch is looked at before the file is read")
        self.assertFalse((h.root / "foot.log").exists())
        self.assertIn("home does not install package files", json.dumps(got), "what the file is, as the fix says it")
        self.assertNotIn("switch", json.dumps(got))
        self.assertNotIn("run downloaded programs", json.dumps(got))

    def test_enter_refusals_on_the_outer_file(self):
        cases = [("another system", lambda h: rpm(h.downloads / "hello.rpm"), "this package is for another system"),
                 ("still downloading", lambda h: ((h.downloads / "hello_2.0.deb.part").write_bytes(b""), h.package())[1], "this file is still downloading"),
                 ("anyone may write it", lambda h: (h.package().chmod(0o666), h.downloads / "hello_2.0.deb")[1], "home does not install this file"),
                 ("a program", lambda h: ((h.downloads / "setup.run").write_bytes(b"\x7fELF\x02\x01\x01" + bytes(60)), h.downloads / "setup.run")[1], "home cannot install from this program yet")]
        for what, make, said in cases:
            with self.subTest(what):
                h = Home(self)
                if what == "a program":   # an administrator's account, whatever account runs the case: home looks inside
                    stub(h.bins, "id", '#!/bin/sh\nif [ "$1" = -nG ]; then echo wheel; exit 0; fi\nexec %s "$@"\n' % shutil.which("id"))
                path = make(h)
                got = self.enter(h, path)
                self.assertTrue(got.get("isError"), got)
                self.assertIn(said, json.dumps(got))
                self.assertFalse((h.root / "foot.log").exists())


    def test_a_standard_account_and_home_run_as_root(self):
        real = shutil.which("id")
        for what, text, said in (("standard", 'if [ "$1" = -nG ]; then echo users; exit 0; fi', "needs an administrator"),
                                 ("root", 'if [ "$1" = -u ] && [ $# -eq 1 ]; then echo 0; exit 0; fi', "home does not install this file")):
            with self.subTest(what):
                h = Home(self)
                stub(h.bins, "id", "#!/bin/sh\n%s\nexec %s \"$@\"\n" % (text, real))
                got = self.enter(h, h.package())
                self.assertTrue(got.get("isError"), got)
                self.assertIn(said, json.dumps(got))
                self.assertFalse((h.root / "foot.log").exists())
                self.assertEqual(h.installs(), [])


# What the tools print, kept word for word from real systems (dnf5 5.4.10.0 on Fedora 45, zypper on openSUSE), each a
# trial run of a small package built there. lib/package_file.py run gives stdout, a newline, then stderr.
DNF5_STDERR = """Updating and loading repositories:
Last metadata expiration check: 0:02:11 ago on 2026-12-26 20:13:30.
Repositories loaded.
Total size of inbound packages is 7 KiB. Need to download 0 B.
After this operation, 7 B extra will be used (install 7 B, remove 0 B).
Operation aborted by the user.
"""
DNF5_PLAIN = """Package Arch   Version Repository        Size
Installing:
 sktiny noarch 0:1.0-1 @commandline   7.0   B

Transaction Summary:
 Installing:         1 package
"""
DNF5_NEEDS = """Package  Arch   Version         Repository        Size
Installing:
 skneeds noarch 0:1.0-1         @commandline   8.0   B
Installing dependencies:
 figlet  x86_64 0:2.2.5-40.fc45 fedora       668.7 KiB

Transaction Summary:
 Installing:         2 packages
"""
DNF5_UPGRADE = """Package             Arch   Version Repository        Size
Upgrading:
 sktiny             noarch 0:2.0-1 @commandline   7.0   B
   replacing sktiny noarch 0:1.0-1 <unknown>      7.0   B

Transaction Summary:
 Upgrading:          1 package
 Replacing:          1 package
"""
DNF5_REPLACING = """Package             Arch   Version Repository        Size
Installing:
 skswap             noarch 0:1.0-1 @commandline   7.0   B
   replacing sktiny noarch 0:1.0-1 <unknown>      7.0   B

Transaction Summary:
 Installing:         1 package
 Replacing:          1 package
"""
ZYPPER_PLAIN = """<?xml version='1.0'?>
<stream>
<install-summary download-size="6768" space-usage-diff="7" space-usage-installed="7" space-usage-removed="0" packages-to-change="1" need-restart="0" need-reboot="0">
<to-install>
<solvable type="package" name="sktiny" edition="1.0-1" arch="noarch" repository="_tmpRPMcache_" summary="test package sktiny">
<description>A test package.</description></solvable>
</to-install>
</install-summary>
</stream>
"""


class TheToolsOwnText(unittest.TestCase):
    """lib/package_file.py trial_run on what the tools really print, never on a layout written from memory"""

    def plan(self, pm, out, err="", rc=1):
        sys.path.insert(0, str(REPO / "lib"))
        try:
            import package_file
        finally:
            sys.path.pop(0)
        real = package_file.run
        package_file.run = lambda argv, *a, **k: (rc, (out + "\n" + err).encode())
        try:
            return package_file.trial_run(pm, "/x.rpm"), package_file
        finally:
            package_file.run = real

    def test_dnf5_a_plain_package(self):
        """ "Transaction Summary:" with its colon ends the table: " Installing: 1 package" under it is no package"""
        (plan, missing), pf = self.plan("dnf", DNF5_PLAIN, DNF5_STDERR)
        self.assertEqual((plan, missing), (["install sktiny 0:1.0-1"], []))
        self.assertEqual(pf.judge(plan, "sktiny"), ("ok", []))

    def test_dnf5_a_package_that_needs_another_names_it(self):
        (plan, missing), pf = self.plan("dnf", DNF5_NEEDS, DNF5_STDERR)
        self.assertEqual(plan, ["install figlet 0:2.2.5-40.fc45", "install skneeds 0:1.0-1"])
        self.assertEqual(pf.judge(plan, "skneeds"), ("ok", ["figlet"]))

    def test_dnf5_an_upgrade_s_own_old_version_is_not_a_removal(self):
        (plan, missing), pf = self.plan("dnf", DNF5_UPGRADE, DNF5_STDERR)
        self.assertEqual(plan, ["upgrade sktiny - 0:2.0-1"])
        self.assertEqual(pf.judge(plan, "sktiny"), ("ok", []))

    def test_dnf5_an_upgrade_that_also_replaces_another_name_is_a_removal(self):
        """the real upgrade with one row added in its own layout: another name under the same package"""
        both = DNF5_UPGRADE.replace("\n\nTransaction", "\n   replacing skold  noarch 0:1.0-1 <unknown>      7.0   B\n\nTransaction")
        (plan, missing), pf = self.plan("dnf", both, DNF5_STDERR)
        self.assertEqual(plan, ["remove skold", "upgrade sktiny - 0:2.0-1"])
        self.assertEqual(pf.judge(plan, "sktiny"), ("removes",))

    def test_dnf5_a_package_that_replaces_another_is_a_removal(self):
        (plan, missing), pf = self.plan("dnf", DNF5_REPLACING, DNF5_STDERR)
        self.assertEqual((plan, missing), (["install skswap 0:1.0-1", "remove sktiny"], []))
        self.assertEqual(pf.judge(plan, "skswap"), ("removes",))

    def test_dnf_the_summary_without_a_colon_still_ends_the_table(self):
        old = ("Dependencies resolved.\n=====\n Package Arch Version Repository Size\n=====\nInstalling:\n hello x86_64 2.0-1 @commandline 10 k\n"
               "Installing dependencies:\n libhello x86_64 1.0-1 fedora 5 k\n\nTransaction Summary\nInstall 2 Packages\n\nOperation aborted.\n")
        (plan, missing), pf = self.plan("dnf", old)
        self.assertEqual(plan, ["install hello 2.0-1", "install libhello 1.0-1"])
        self.assertEqual(pf.judge(plan, "hello"), ("ok", ["libhello"]))

    def test_zypper_a_plain_package_as_root(self):
        (plan, missing), pf = self.plan("zypper", ZYPPER_PLAIN, rc=0)
        self.assertEqual((plan, missing), (["install sktiny 1.0-1"], []))
        self.assertEqual(pf.judge(plan, "sktiny"), ("ok", []))

    def test_zypper_refuses_the_trial_run_without_root(self):
        said = "<?xml version='1.0'?>\n<stream>\n<message type=\"error\">Root privileges are required to run this command.</message>\n</stream>\n"
        (plan, missing), pf = self.plan("zypper", said, rc=5)
        self.assertEqual(plan, "root")


if __name__ == "__main__":
    unittest.main()
