#!/usr/bin/env python3
"""default_apps_proof.py -- which way gets a seed into the profile Firefox and Thunderbird really use.

  python3 -I test/default_apps_proof.py native|snap|flatpak firefox|thunderbird

A proof for the default apps' step 2a, never merged and never run on a person's own session: it removes the app's
profiles between its cases. Each case starts the app headless from nothing and reads what it did:

  B        the app makes its profile at a plain first start; the seed goes in with the app closed
  A        the profile made before the first start, in the root the spec names, with the install hash
  A-claim  as A, without installs.ini and without the hash: the default profile, and a compatibility.ini that
           names no folder, which the app's own code then takes as its own
  A-root   as A, in the root case B saw: only where the spec's root is not that one
  A-old    native Firefox alone: as A-claim, in ~/.mozilla/firefox whatever the version

Two starts each. The first is plain; a profile that was opened holds .parentlock. The second is driven over
Marionette, and the app itself says its profile, the seeded pref and whether userChrome.css reached its window.
"""
import configparser
import fcntl
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

PORT = 2828
SEED_PREF = "sparkshell.proof.seed"
SEED = ('user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n'
        f'user_pref("{SEED_PREF}", "here");\n')
CHROME = ":root { --sparkshell-proof: seeded; }\n"
FLATPAKS = {"firefox": ["org.mozilla.firefox"],
            "thunderbird": ["org.mozilla.thunderbird_esr", "org.mozilla.thunderbird"]}
M64 = (1 << 64) - 1
K0, K1, K2, K3 = 0xc3a5c85c97cb3127, 0xb492b66fbe98f273, 0x9ae16a3b2f90404f, 0xc949d7c7509e6557


# --- the install hash: CityHash64 (v1.0, the copy in Mozilla's tree) of the folder's path in UTF-16

def rot(v, n):
    return ((v >> n) | (v << (64 - n))) & M64 if n else v


def mix(v):
    return v ^ (v >> 47)


def len16(u, v):
    mul = 0x9ddfea08eb382d69
    a = mix(((u ^ v) * mul) & M64)
    return (mix(((v ^ a) * mul) & M64) * mul) & M64


def city64(s):
    n = len(s)

    def at(i, size=8):
        return int.from_bytes(s[i:i + size], "little")
    if n > 64:
        raise ValueError("a path over 32 characters: not needed by any family here")
    if n > 32:
        z = at(24)
        a = (at(0) + (n + at(n - 16)) * K0) & M64
        b, c = rot((a + z) & M64, 52), rot(a, 37)
        a = (a + at(8)) & M64
        c = (c + rot(a, 7)) & M64
        a = (a + at(16)) & M64
        vf, vs = (a + z) & M64, (b + rot(a, 31) + c) & M64
        a, z = (at(16) + at(n - 32)) & M64, at(n - 8)
        b, c = rot((a + z) & M64, 52), rot(a, 37)
        a = (a + at(n - 24)) & M64
        c = (c + rot(a, 7)) & M64
        a = (a + at(n - 16)) & M64
        wf, ws = (a + z) & M64, (b + rot(a, 31) + c) & M64
        r = mix(((vf + ws) * K2 + (wf + vs) * K0) & M64)
        return (mix((r * K0 + vs) & M64) * K2) & M64
    if n > 16:
        a, b = (at(0) * K1) & M64, at(8)
        c, d = (at(n - 8) * K2) & M64, (at(n - 16) * K0) & M64
        return len16((rot((a - b) & M64, 43) + rot(c, 30) + d) & M64,
                     (a + rot(b ^ K3, 20) - c + n) & M64)
    if n > 8:
        a, b = at(0), at(n - 8)
        return len16(a, rot((b + n) & M64, n)) ^ b
    raise ValueError("a path under 5 characters")


def install_hash(folder):
    return "%X" % city64(str(folder).encode("utf-16-le"))


# --- the three kinds of build

class Build:
    """One app as one kind of package brings it: how it starts, where it is, where its profiles go."""

    def __init__(self, kind, app):
        self.kind, self.app, self.home = kind, app, Path.home()
        getattr(self, "_" + kind)()
        ini = read_ini(self.files / "application.ini")
        self.version, self.build_id = ini["App"]["Version"], ini["App"]["BuildID"]

    def _native(self):
        self.home = Path("/tmp/default-apps-proof") / self.app
        names = [self.app] if self.app == "thunderbird" else ["firefox", "firefox-esr"]
        self.command = [next(p for p in map(shutil.which, names) if p)]
        self.files = next(p.parent for lib in ("/usr/lib64", "/usr/lib") for n in names
                          for p in [Path(lib, n, "application.ini")] if p.exists())
        self.folder = self.files.resolve()   # as the app itself sees it: /usr/lib64 is a link on Arch and Void
        self.data = self.home

    def _snap(self):
        self.command = [f"/snap/bin/{self.app}"]
        self.files = Path(f"/snap/{self.app}/current/usr/lib/{self.app}")
        self.folder = self.files.resolve()
        self.data = self.home / "snap" / self.app

    def _flatpak(self):
        for name in FLATPAKS[self.app]:
            got = subprocess.run(["flatpak", "info", "--show-location", name], capture_output=True, text=True)
            if got.returncode == 0:
                break
        self.command = ["flatpak", "run", "--env=MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1", name]
        where = subprocess.run(["flatpak", "run", "--command=sh", name, "-c",
                                f"find -L /app -name application.ini -path '*{self.app}*' 2>/dev/null | head -1"],
                               capture_output=True, text=True).stdout.strip()
        self.folder = Path(where).parent
        self.files = Path(got.stdout.strip(), "files") / self.folder.relative_to("/app")
        self.data = self.home / ".var/app" / name

    def spec_root(self):
        """The root the spec names for this build."""
        base = {"native": self.home, "snap": self.data / "common", "flatpak": self.data}[self.kind]
        if self.app == "thunderbird":
            return base / ".thunderbird"
        if self.kind == "native" and int(self.version.split(".")[0]) >= 147:
            return base / ".config/mozilla/firefox"
        return base / ".mozilla/firefox"

    def wipe(self):
        shutil.rmtree(self.data, ignore_errors=True)
        if self.kind == "native":
            self.home.mkdir(parents=True)

    def start(self, *args):
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        env["HOME"] = str(self.home)
        env["MOZ_REMOTE_ALLOW_SYSTEM_ACCESS"] = "1"   # for the asked start: read only where --marionette is given
        for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
            env.pop(name, None)
        log = open(f"/tmp/default-apps-{self.kind}-{self.app}.log", "ab")
        return subprocess.Popen([*self.command, "--headless", *args], env=env, stdout=log, stderr=log,
                                stdin=subprocess.DEVNULL, start_new_session=True)

    def roots(self):
        return sorted({p.parent for p in self.data.glob("**/profiles.ini")})

    def opened(self):
        return sorted({p.parent for p in self.data.glob("**/.parentlock")})


# --- the files

def read_ini(path):
    ini = configparser.ConfigParser(interpolation=None, strict=False)   # Fedora's application.ini says a key twice
    ini.optionxform = str
    ini.read(path)
    return ini


def installs(root):
    ini = read_ini(root / "profiles.ini")
    return {s[len("Install"):]: ini[s].get("Default", "") for s in ini.sections() if s.startswith("Install")}


def seed(profile):
    (profile / "chrome").mkdir(exist_ok=True)
    (profile / "chrome/userChrome.css").write_text(CHROME)
    prefs = profile / "prefs.js"
    old = prefs.read_text() if prefs.exists() else ""
    prefs.write_text(old + SEED)
    prefs.chmod(0o600)


def make_profile(build, root, hashed):
    """Way A: everything the app's first start looks for, before that start."""
    name = "sparkshell.default"
    profile = root / name
    profile.mkdir(parents=True, mode=0o700)
    ini = f"[Profile0]\nName=default\nIsRelative=1\nPath={name}\nDefault=1\n\n[General]\nStartWithLastProfile=1\nVersion=2\n"
    compat = "[Compatibility]\n"
    if hashed:
        code = install_hash(build.folder)
        ini = f"[Install{code}]\nDefault={name}\nLocked=1\n\n" + ini
        (root / "installs.ini").write_text(f"[{code}]\nDefault={name}\nLocked=1\n")
        compat += (f"LastVersion={build.version}_{build.build_id}/{build.build_id}\n"
                   f"LastPlatformDir={build.folder}\n")
    (root / "profiles.ini").write_text(ini)
    (profile / "compatibility.ini").write_text(compat)
    seed(profile)
    return profile


def closed(profile):
    """The profile's lock is free: the app holds it with fcntl for as long as it runs."""
    try:
        with open(profile / ".parentlock", "r+b") as lock:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def wait(what, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.5)
    return None


# --- the two starts

def stop(build, proc):
    if build.kind == "flatpak":
        subprocess.run(["flatpak", "kill", build.command[-1]], capture_output=True)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            pass
        if wait(lambda: proc.poll() is not None and all(map(closed, build.opened())), 20):
            return


def plain_start(build):
    """A first start as a person's: no driver. It ends once a profile is open and its prefs are written."""
    proc = build.start()
    ready = wait(lambda: [p for p in build.opened() if (p / "prefs.js").exists() and (p / "times.json").exists()], 90)
    time.sleep(12)
    stop(build, proc)
    return bool(ready)


class Marionette:
    def __init__(self):
        self.sock = wait(self._connect, 90)
        if not self.sock:
            raise OSError("Marionette did not answer")
        self.sock.settimeout(240)   # a portal that does not answer holds a Flatpak for two minutes
        self.count = 0
        self._read()

    @staticmethod
    def _connect():
        try:
            return socket.create_connection(("127.0.0.1", PORT), 2)
        except OSError:
            return None

    def _read(self):
        size = b""
        while not size.endswith(b":"):
            got = self.sock.recv(1)
            if not got:
                raise OSError("Marionette closed the line")
            size += got
        left, data = int(size[:-1]), b""
        while len(data) < left:
            data += self.sock.recv(left - len(data))
        return json.loads(data)

    def ask(self, name, **params):
        self.count += 1
        text = json.dumps([0, self.count, name, params]).encode()
        self.sock.sendall(b"%d:%s" % (len(text), text))
        _, _, error, result = self._read()
        if error:
            raise OSError(f"{name}: {error.get('message', error)}")
        return result


SAYS = """
return {
  profile: Services.dirsvc.get("ProfD", Ci.nsIFile).path,
  pref: Services.prefs.getStringPref("%s", ""),
  look: getComputedStyle(document.documentElement).getPropertyValue("--sparkshell-proof").trim(),
  managed: Services.policies ? Services.policies.status : null,
};""" % SEED_PREF


SETTINGS = """
const done = arguments[arguments.length - 1];
(async () => {
  window.openPreferencesTab();
  for (let i = 0; i < 60; i++) {
    await new Promise(r => setTimeout(r, 500));
    const tab = [...document.querySelectorAll("browser")].find(b => b.currentURI?.spec.startsWith("about:preferences"));
    const notice = tab?.contentDocument?.getElementById("policies-container");
    if (notice && i > 10) {
      done({shown: !notice.hidden && notice.getBoundingClientRect().height > 0, text: notice.textContent.trim(),
            policies: JSON.stringify(Services.policies.getActivePolicies())});
      return;
    }
  }
  done({shown: null});
})();"""


def asked_start(build, settings=False):
    """A start that says for itself which profile it has, and what of the seed is live in it."""
    proc = build.start("--marionette", "--remote-allow-system-access")
    try:
        line = Marionette()
        line.ask("WebDriver:NewSession")
        line.ask("Marionette:SetContext", value="chrome")
        said = line.ask("WebDriver:ExecuteScript", script=SAYS, args=[])["value"]
        if settings:
            line.ask("WebDriver:SetTimeouts", script=60000)
            said["settings"] = line.ask("WebDriver:ExecuteAsyncScript", script=SETTINGS, args=[])["value"]
        line.ask("Marionette:Quit", flags=["eAttemptQuit"])
        wait(lambda: all(map(closed, build.opened())), 30)
        return said
    except OSError as error:
        return {"error": str(error)}
    finally:
        stop(build, proc)


# --- the cases

def short(build, path):
    return re.sub(r"^/root|^/home/[^/]+", "~", str(path).replace(str(build.home), "~"))


def result(build, case, wanted, first, said):
    root = wanted.parent
    opened = build.opened()
    ok = opened == [wanted] and said.get("pref") == "here" and said.get("look") == "seeded" \
        and Path(said["profile"]).name == wanted.name
    return {"kind": build.kind, "app": build.app, "version": build.version, "case": case, "ok": ok,
            "root": short(build, root), "profile": wanted.name, "first_start": first,
            "opened": [short(build, p) for p in opened], "roots": [short(build, p) for p in build.roots()],
            "installs": installs(root), "hash_computed": install_hash(build.folder) if build.kind != "snap" else "",
            "folder": str(build.folder), "said": said}


def way_b(build):
    build.wipe()
    first = plain_start(build)
    opened = build.opened()
    if len(opened) != 1:
        return None, {"kind": build.kind, "app": build.app, "version": build.version, "case": "B", "ok": False,
                      "first_start": first, "opened": [short(build, p) for p in opened]}
    made = sorted(p.name for p in opened[0].parent.iterdir() if p.is_dir())
    seed(opened[0])
    row = result(build, "B", opened[0], first, asked_start(build))
    row["made"] = made
    return opened[0].parent, row


def way_a(build, case, root, hashed):
    build.wipe()
    wanted = make_profile(build, root, hashed)
    first = plain_start(build)
    return result(build, case, wanted, first, asked_start(build))


def beside(build):
    """A person's own profile in the app's folder, then ours in its older one: which does the app open?"""
    old = build.home / {"firefox": ".mozilla/firefox", "thunderbird": ".thunderbird"}[build.app]
    build.wipe()
    plain_start(build)
    theirs = build.opened()
    if len(theirs) != 1 or theirs[0].parent == old:
        return
    make_profile(build, old, False)
    said = asked_start(build)
    print("BESIDE " + json.dumps({"app": build.app, "version": build.version, "theirs": short(build, theirs[0]),
                                  "opens": short(build, said.get("profile", said))}), flush=True)


def main():
    kind, app = sys.argv[1:3]
    build = Build(kind, app)
    if sys.argv[3:] == ["settings"]:
        build.wipe()
        print("SETTINGS " + json.dumps(asked_start(build, settings=True)), flush=True)
        return
    if sys.argv[3:] == ["beside"]:
        beside(build)
        return
    root, row = way_b(build)
    rows = [row]
    roots = [("A", build.spec_root())]
    if root and root != build.spec_root():
        roots.append(("A-root", root))
    cases = [(name, where, True) for name, where in roots if kind != "snap"]   # a snap reads no install hash
    if (kind, app) == ("native", "firefox"):
        roots.append(("A-old", build.home / ".mozilla/firefox"))
    cases += [(name + "-claim", where, False) for name, where in roots]
    for case, where, hashed in cases:
        rows.append(way_a(build, case, where, hashed))
    for row in rows:
        print("ROW " + json.dumps(row, sort_keys=True), flush=True)
    if not all(r["ok"] for r in rows):
        print(Path(f"/tmp/default-apps-{kind}-{app}.log").read_text(errors="replace")[-3000:])


if __name__ == "__main__":
    main()
