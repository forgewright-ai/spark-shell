"""The default apps' profiles (#a5-browser-mail): Firefox's and Thunderbird's look and first settings.

Two kinds of profile. One spark-shell makes, before the app's first start and only where the app has none in any of
its folders: it gets the seed (template/default-apps/APP.json) once and the look. The person's own: never written
until they turn on its row; then it gets the look and the one pref that lets the app read it, both taken back.

What was written is in $STATE_DIR/default-apps.json (mode 600): the files by their sha256, each pref's value before.
A file that no longer matches is the person's from then on. No link is followed below the person's home but snapd's
own "current"; a pref is written only while this process holds the profile's own lock, so the app is closed.

    default_apps.py make APP      the profile, where the app is installed and has none
    default_apps.py wear APP      the look again, in every profile whose row is on
    default_apps.py follow APP on|off
    default_apps.py speak APP     the language again (--lang), in every profile whose row is on and the app has closed
    default_apps.py off APP       the look gone and the language handed back; a profile the app never opened goes whole
    default_apps.py status APP
    default_apps.py list            every app: its name, can, follows and why not, a line each with tabs between

Each but list prints one JSON line: {"did": WORD, "why": CODE, ...}; 1 when it was refused or failed, with nothing half done.
src/default_apps.sh says each code to the person.
Paths and colors come as options: --home --config --state --data --root --bg --fg --accent --mono, and spark-shell's
language as --lang (auto, en, es, pt_BR): the app asks for it (intl.locale.requested, from its language packs) and
writes dates and numbers as the system does.
"""
import argparse
import configparser
from contextlib import contextmanager, suppress
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys

MARK = "/* rendered by spark-shell: the colors of your theme. Edit it and it is yours */\n"
STYLESHEETS = "toolkit.legacyUserProfileCustomizations.stylesheets"
LOCALE = "intl.locale.requested"
PROFILE = "spark-shell.default"
PROFILES_INI = (f"[Profile0]\nName=default\nIsRelative=1\nPath={PROFILE}\nDefault=1\n\n"
                "[General]\nStartWithLastProfile=1\nVersion=2\n")
COMPATIBILITY = "[Compatibility]\n"   # it names no folder: the app's first start then takes the profile as its own
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
FACE = re.compile(r"[A-Za-z0-9 .+_-]+")   # a font's name that can stand in a stylesheet as it is
FACE_RULE = """
/* the desktop's font in the app's own menus and toolbars; a page keeps its own */
:root, menubar, menupopup, panel, tooltip, button, input, search-textbox { font-family: "%s", system-ui !important; }
"""
PREF = re.compile(r'^user_pref\("((?:[^"\\]|\\.)*)",\s*(.*)\);\s*$')
CHROME, CONTENT = "chrome/userChrome.css", "chrome/userContent.css"
LOOK = {"firefox": (CHROME, CONTENT), "thunderbird": (CHROME, CONTENT)}
FOLDERS = {"firefox": (".mozilla/firefox", "mozilla/firefox"), "thunderbird": (".thunderbird", "thunderbird")}
PROGRAMS = {"firefox": ("firefox", "firefox-esr"), "thunderbird": ("thunderbird",)}
FLATPAKS = {"firefox": ("org.mozilla.firefox",),
            "thunderbird": ("org.mozilla.thunderbird_esr", "org.mozilla.thunderbird", "org.mozilla.Thunderbird")}


class Refused(Exception):
    """Nothing was written, and why."""


# --- files, with no link followed

@contextmanager
def folder(base, parts, make=False):
    """The folder BASE/PARTS as a descriptor, each step opened with no link followed; made 0700 where MAKE says."""
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in parts:
            if part in ("", ".", ".."):
                raise Refused("outside")
            if make:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            try:
                below = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            except NotADirectoryError:
                raise Refused("link") from None
            os.close(fd)
            fd = below
        yield fd
    finally:
        os.close(fd)


def read_at(fd, name):
    """NAME's text in the folder FD; None where there is none. A link or anything but a file is refused."""
    try:
        got = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
    except FileNotFoundError:
        return None
    except OSError:
        raise Refused("link") from None
    with os.fdopen(got, "rb") as file:
        if not stat.S_ISREG(os.fstat(got).st_mode):
            raise Refused("link")
        return file.read().decode("utf-8", "surrogateescape")


def write_at(fd, name, text):
    """NAME in the folder FD, 0600, by a temporary file and a rename."""
    read_at(fd, name)   # a link there is refused, not replaced
    temp = f".{name}.{os.urandom(6).hex()}"
    out = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
    try:
        with os.fdopen(out, "wb") as file:
            file.write(text.encode("utf-8", "surrogateescape"))
            file.flush()
            os.fsync(file.fileno())
        os.rename(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
    except BaseException:
        os.unlink(temp, dir_fd=fd)
        raise


def digest(text):
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


# --- where an app keeps its profiles

class App:
    """One default app on this machine: the build that is installed, and the folders that build reads, its own choice
    first (both apps take the older one where it exists)."""

    def __init__(self, name, home, config, root="/"):
        self.name, self.home, self.config, self.root = name, Path(os.path.realpath(home)), Path(config), Path(root)
        self.folders = []
        self.build = next((kind for kind in ("native", "snap", "flatpak") if getattr(self, "_" + kind)()), "")

    def _native(self):
        here = any((self.root / lib / program / "application.ini").is_file()
                   for lib in ("usr/lib64", "usr/lib") for program in PROGRAMS[self.name])
        if here:
            old, new = FOLDERS[self.name]
            self.folders = [(self.home, old), (self.config, new)]
        return here

    def _snap(self):
        here = any((self.root / at / self.name / "current").exists() for at in ("snap", "var/lib/snapd/snap"))
        if here:
            homes = [f"snap/{self.name}/common"] + self._revision()
            old, new = FOLDERS[self.name]
            self.folders = [(self.home, f"{at}/{path}") for at in homes for path in (old, ".config/" + new)]
        return here

    def _revision(self):
        """The snap's home for its revision: snapd's "current" read once, the only link followed. All digits, and a
        real folder beside it."""
        try:
            with folder(self.home, ["snap", self.name]) as fd:
                revision = os.readlink("current", dir_fd=fd)
                real = stat.S_ISDIR(os.stat(revision, dir_fd=fd, follow_symlinks=False).st_mode)
        except (OSError, Refused):
            return []
        return [f"snap/{self.name}/{revision}"] if re.fullmatch(r"[0-9]+", revision) and real else []

    def _flatpak(self):
        for name in FLATPAKS[self.name]:
            if any((at / "app" / name / "current").exists()
                   for at in (self.root / "var/lib/flatpak", self.home / ".local/share/flatpak")):
                old, new = FOLDERS[self.name]
                self.folders = [(self.home, f".var/app/{name}/{path}") for path in (old, "config/" + new)]
                return True
        return False

    def used(self):
        """The first of its folders that holds anything, or None: the app, or the person, was there."""
        for base, path in self.folders:
            try:
                with folder(base, path.split("/")) as fd:
                    if os.listdir(fd):
                        return base / path
            except FileNotFoundError:
                continue
        return None

    def profile(self):
        """The profile the app opens by itself, as (base, path); refused where profiles.ini does not say one."""
        for base, path in self.folders:
            try:
                with folder(base, path.split("/")) as fd:
                    text = read_at(fd, "profiles.ini")
            except FileNotFoundError:
                continue
            if text is not None:
                return base, f"{path}/{default_profile(text, base / path)}"
        raise Refused("no-profile")


def default_profile(text, root):
    """The default profile's folder, relative to ROOT, from profiles.ini."""
    ini = configparser.ConfigParser(interpolation=None, strict=False)
    ini.optionxform = str
    try:
        ini.read_string(text)
    except configparser.Error:
        raise Refused("unreadable") from None
    installs = {ini[s]["Default"] for s in ini.sections() if s.startswith("Install") and ini[s].get("Default")}
    marked = [ini[s]["Path"] for s in ini.sections()
              if s.startswith("Profile") and ini[s].get("Path") and ini[s].get("Default") == "1"]
    if len(installs) > 1:
        raise Refused("several")
    path = next(iter(installs), None) or (marked[0] if marked else None)
    if not path:
        raise Refused("several")
    if os.path.isabs(path):
        if os.path.commonpath([path, root]) != str(root):
            raise Refused("outside")
        path = os.path.relpath(path, root)
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise Refused("outside")
    return path


# --- the profile's lock and its prefs

@contextmanager
def closed(fd):
    """The profile's own lock held, as the app holds it: refused while the app runs."""
    lock = os.open(".parentlock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
    try:
        try:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("open") from None
        if linked_lock(fd):
            raise Refused("open")
        yield
    finally:
        os.close(lock)


PID_MOST = 2 ** 22   # the largest pid Linux gives (pid_max's ceiling); a longer number is not an app's
FLOCK = "qqihh" if sys.platform == "darwin" else "hhqqi4x"   # struct flock: its fields' order is the system's


def running(fd):
    """Whether the app has the profile open now: True, False, or None when the lock cannot be read plainly (a broken or
    odd link, a lock file that is a link or unreadable). Only asked: no lock taken, nothing made, and it never fails
    the step that asks it."""
    try:
        try:
            said = os.readlink("lock", dir_fd=fd)
        except FileNotFoundError:
            said = None
        if said is not None:
            pid = said.rpartition(":")[2]
            if not pid.lstrip("+").isdigit() or len(pid) > 11 or int(pid.lstrip("+")) > PID_MOST:
                return None
            if not pid.startswith("+"):   # the link alone is the lock: ADDRESS:+PID is the lock file's companion
                try:
                    os.kill(int(pid), 0)
                    return True
                except ProcessLookupError:
                    pass
                except PermissionError:
                    return True
        try:
            lock = os.open(".parentlock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        except FileNotFoundError:
            return False
        try:
            if not stat.S_ISREG(os.fstat(lock).st_mode):
                return None
            asked = struct.pack(FLOCK, 0, 0, 0, fcntl.F_WRLCK, 0) if sys.platform == "darwin" else \
                struct.pack(FLOCK, fcntl.F_WRLCK, 0, 0, 0, 0)
            got = struct.unpack(FLOCK, fcntl.fcntl(lock, fcntl.F_GETLK, asked))
            return (got[3] if sys.platform == "darwin" else got[0]) != fcntl.F_UNLCK
        finally:
            os.close(lock)
    except (OSError, ValueError, OverflowError, struct.error):
        return None


def linked_lock(fd):
    """Whether the profile's lock link names a running process. ADDRESS:+PID was made beside the lock just taken, so
    it is left over; without the plus the link alone is the lock."""
    try:
        said = os.readlink("lock", dir_fd=fd)
    except OSError:
        return False
    pid = said.rpartition(":")[2]
    if not pid.isdigit():
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def prefs_of(text):
    return {m.group(1): m.group(2) for m in map(PREF.match, text.splitlines()) if m}


def prefs_with(text, values):
    """prefs.js with each of VALUES (name: raw value, None: no line) in place."""
    lines = [line for line in text.splitlines()
             if not ((m := PREF.match(line)) and m.group(1) in values)]
    lines += [f'user_pref("{name}", {raw});' for name, raw in values.items() if raw is not None]
    return "\n".join(lines) + "\n"


# --- the language

def language_prefs(data, app, lang):
    """The prefs that put APP in spark-shell's language LANG (name: raw value), from its seed: intl.locale.requested
    (empty under auto, which is the system's) and the ones beside it. A language the seed does not name is auto."""
    groups = json.loads((Path(data) / f"{app}.json").read_text(encoding="utf-8"))
    locales = groups["locale_requested"]
    prefs = {name: json.dumps(value) for name, value in groups["language"].items()}
    prefs[LOCALE] = json.dumps(locales.get(lang, locales["auto"]))
    return prefs


def speak_in(text, kept, want):
    """prefs.js TEXT with the language WANT in place -> the new text, or None when nothing changes. Each pref's value
    before the first write is kept in KEPT; one the person changed since spark-shell wrote it is theirs and stays."""
    now, values = prefs_of(text), {}
    for name, raw in want.items():
        was = kept["prefs"].get(name)
        if was is not None and now.get(name) != was["wrote"]:
            continue
        if now.get(name) == raw:
            continue
        if was is None:
            kept["prefs"][name] = {"before": now.get(name), "wrote": raw}
        else:
            was["wrote"] = raw
        values[name] = raw
    return prefs_with(text, values) if values else None


def unspeak_in(text, kept, names):
    """prefs.js TEXT with each of NAMES spark-shell still holds put back as it was -> the new text, or None."""
    now, back = prefs_of(text), {}
    for name in names:
        was = kept["prefs"].pop(name, None)
        if was is not None and now.get(name) == was["wrote"]:
            back[name] = was["before"]
    return prefs_with(text, back) if back else None


# --- the look and the seed

def rgb(color):
    """#RRGGBB -> its three channels, 0 to 1."""
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def luminance(channels):
    """WCAG 2 relative luminance of sRGB channels, 0 to 1."""
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one, other):
    """WCAG 2 contrast ratio of two sRGB colors (channels 0 to 1), 1 to 21."""
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


class Dress:
    """What is put on a profile: the templates with the theme's three colors and the desktop's font, and the seed."""

    def __init__(self, app, data, colors, mono, lang="auto"):
        self.app, self.data, self.mono, self.lang = app, Path(data), mono if FACE.fullmatch(mono or "") else "", lang
        for color in colors.values():
            if not COLOR.fullmatch(color or ""):
                raise Refused("color")
        self.colors = colors

    def files(self):
        texts = {}
        for path in LOOK[self.app]:
            text = (self.data / f"{self.app}.{Path(path).name}").read_text(encoding="ascii")
            for name, color in self.colors.items():
                text = text.replace(f"@{name.upper()}@", color)
            text = text.replace("@SCHEME@", self.scheme())
            texts[path] = MARK + text + (FACE_RULE % self.mono if path == CHROME and self.mono else "")
        return texts

    def scheme(self):
        """The ground's light or dark, for a part of an app that draws its own light or dark pair (Thunderbird's account
        hub): dark where the ground is nearer black than white (its relative luminance under 0.179)."""
        bg = self.colors.get("bg", "")
        if not COLOR.fullmatch(bg):
            return "light dark"
        return "dark" if luminance(rgb(bg)) < 0.179 else "light"

    def seed(self):
        groups = json.loads((self.data / f"{self.app}.json").read_text(encoding="utf-8"))
        prefs = {name: json.dumps(value) for group in ("look", "privacy", "requests_off")
                 for name, value in groups[group].items()}
        if self.mono:
            prefs.update({name: json.dumps(self.mono) for name in groups["mono_font"]})
        prefs.update(language_prefs(self.data, self.app, self.lang))
        return prefs


def put_look(fd, texts, wrote):
    """The look in the profile FD. A file there that is not as spark-shell wrote it (WROTE) is the person's."""
    with folder_at(fd, "chrome") as chrome:
        for path in texts:
            there = read_at(chrome, Path(path).name)
            if there is not None and digest(there) != wrote.get(path):
                raise Refused("yours")
        for path, text in texts.items():
            write_at(chrome, Path(path).name, text)
    return {path: digest(text) for path, text in texts.items()}


def take_look(fd, wrote):
    """The look out of the profile FD, each file only while it is as it was written; -> the ones left as yours."""
    left = []
    try:
        with folder_at(fd, "chrome", make=False) as chrome:
            for path, was in wrote.items():
                name = Path(path).name
                there = read_at(chrome, name)
                if there is None:
                    continue
                if digest(there) == was:
                    os.unlink(name, dir_fd=chrome)
                else:
                    left.append(name)
    except FileNotFoundError:
        return left
    remove_empty(fd, "chrome")
    return left


def remove_empty(fd, name):
    try:
        os.rmdir(name, dir_fd=fd)
    except OSError:
        pass   # something is in it


@contextmanager
def folder_at(fd, name, make=True):
    if make:
        try:
            os.mkdir(name, 0o700, dir_fd=fd)
        except FileExistsError:
            pass
    try:
        below = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
    except NotADirectoryError:
        raise Refused("link") from None
    try:
        yield below
    finally:
        os.close(below)


# --- the state

class Record:
    """default-apps.json: for each app the profiles spark-shell wrote in, by their path, and why it made none."""

    def __init__(self, state, app):
        self.state, self.app = state, app
        text = None
        with suppress(FileNotFoundError), folder(state, []) as fd:   # no state folder yet: nothing was kept, and a look makes none
            text = read_at(fd, "default-apps.json")
        self.whole = json.loads(text) if text else {}
        self.mine = self.whole.setdefault(app, {"why": "", "profiles": {}})
        self.profiles = self.mine["profiles"]

    def keep(self):
        with folder(self.state, []) as fd:
            write_at(fd, "default-apps.json", json.dumps(self.whole, indent=1, sort_keys=True) + "\n")


# --- the verbs

class Keeper:
    def __init__(self, app, record, dress, speech=dict):
        self.app, self.record, self.dress, self.speech = app, record, dress, speech

    def open(self, where):
        """A recorded profile's folder, from the app's own folder down."""
        for base, path in self.app.folders:
            root = f"{base / path}/"
            if where.startswith(root):
                return folder(base, (path + "/" + where[len(root):]).split("/"))
        raise Refused("outside")

    def made(self):
        return [p for p, kept in self.record.profiles.items() if kept["made"]]

    def make(self):
        if not self.app.build:
            return {"did": "none", "why": "not-installed"}
        for where in self.made():
            if os.path.isdir(where):
                return {"did": "kept", "profile": where}
            del self.record.profiles[where]
        dress = self.dress()
        files, seed = dress.files(), dress.seed()
        whole = {"profiles.ini": PROFILES_INI, f"{PROFILE}/compatibility.ini": COMPATIBILITY,
                 f"{PROFILE}/prefs.js": prefs_with("", seed), **{f"{PROFILE}/{p}": t for p, t in files.items()}}
        base, path = self.app.folders[0]
        try:
            why = self._taken() or self._place(base, path.split("/"), whole)
        except Refused as refused:
            why = str(refused)
        self.record.mine["why"] = why
        if not why:
            self.record.profiles[str(base / path / PROFILE)] = {
                "made": True, "follows": True, "files": {p: digest(t) for p, t in files.items()},
                "whole": {p: digest(t) for p, t in whole.items()},
                "prefs": {name: {"before": None, "wrote": raw} for name, raw in seed.items()}}
        self.record.keep()
        return {"did": "none", "why": why} if why else {"did": "made", "profile": str(base / path / PROFILE)}

    def _taken(self):
        return "taken" if self.app.used() else ""

    def _place(self, base, parts, whole):
        """The app's folder made whole beside its place and moved there in one step, which fails where anything is in
        it by then. -> why nothing was made, or nothing. The folders above it go again when nothing was: an empty
        ~/.mozilla alone would turn the app away from a profile in ~/.config."""
        temp = f".{parts[-1].lstrip('.')}.{os.urandom(6).hex()}"
        new = [n for n in range(1, len(parts)) if not os.path.lexists(base.joinpath(*parts[:n]))]
        why = ""
        with folder(base, parts[:-1], make=True) as above:
            os.mkdir(temp, 0o700, dir_fd=above)
            try:
                for path, text in whole.items():
                    *folders, name = path.split("/")
                    with folder(base, [*parts[:-1], temp, *folders], make=True) as fd:
                        write_at(fd, name, text)
                why = self._taken()
                if not why:
                    try:
                        os.rename(temp, parts[-1], src_dir_fd=above, dst_dir_fd=above)
                        new = []
                    except OSError:
                        why = "taken"
            finally:
                remove_tree(above, temp)
                for n in reversed(new):
                    with folder(base, parts[:n - 1]) as fd:
                        remove_empty(fd, parts[n - 1])
        return why

    def wear(self):
        """The look again in each profile that follows; open: one of those changed is in use now, so the app takes the
        new colors on its next start."""
        worn, why, opened = [], "", False
        texts = self.dress().files()
        for where, kept in self.record.profiles.items():
            if not kept["follows"]:
                continue
            try:
                with self.open(where) as fd:
                    before, kept["files"] = kept["files"], put_look(fd, texts, kept["files"])
                    if kept["files"] != before:
                        worn.append(where)
                        opened = opened or running(fd) is True
            except FileNotFoundError:
                why = "gone"
            except Refused as refused:
                why = str(refused)
        self.record.keep()
        return {"did": "worn" if worn else "none", "why": why, "open": opened}

    def speak(self):
        """The language again in each profile whose row is on, written while the app has it closed. open: one is in
        use now, so it is left as it is until the next time this runs (at the next login)."""
        spoken, why, opened = [], "", False
        want = self.speech()
        for where, kept in self.record.profiles.items():
            if not kept["follows"]:
                continue
            try:
                with self.open(where) as fd, closed(fd):
                    text = read_at(fd, "prefs.js") or ""
                    new = speak_in(text, kept, want)
                    if new is not None:
                        write_at(fd, "prefs.js", new)
                        spoken.append(where)
                        self._still_made(kept, text, new)
            except FileNotFoundError:
                why = "gone"
            except Refused as refused:
                opened = opened or str(refused) == "open"
                why = "" if str(refused) == "open" else str(refused)
        self.record.keep()
        return {"did": "spoken" if spoken else "none", "why": why, "open": opened}

    @staticmethod
    def _still_made(kept, text, new):
        """A profile made and never opened stays one that off removes whole: its prefs.js as now written."""
        name = f"{PROFILE}/prefs.js"
        if kept["made"] and kept.get("whole", {}).get(name) == digest(text):
            kept["whole"][name] = digest(new)

    def follow(self, on):
        base, path = self.app.profile()
        where = str(base / path)
        kept = self.record.profiles.get(where) or {"made": False, "follows": False, "files": {}, "prefs": {}}
        if kept["follows"] == on:
            return {"did": "kept", "why": ""}
        with self.open(where) as fd:
            (self._on if on else self._off)(fd, kept)
        kept["follows"] = on
        self.record.profiles[where] = kept
        if not on and not kept["made"]:
            del self.record.profiles[where]
        self.record.keep()
        return {"did": "on" if on else "off", "why": ""}

    def _on(self, fd, kept):
        texts = self.dress().files()
        if kept["made"]:
            kept["files"] = put_look(fd, texts, kept["files"])
            return
        with closed(fd):
            text = read_at(fd, "prefs.js") or ""
            before = prefs_of(text).get(STYLESHEETS)
            kept["files"] = put_look(fd, texts, kept["files"])
            prefs, new = dict(kept["prefs"]), text
            if before != "true":
                new = prefs_with(text, {STYLESHEETS: "true"})
                prefs[STYLESHEETS] = {"before": before, "wrote": "true"}
            spoken = {"prefs": prefs}
            new = speak_in(new, spoken, self.speech()) or new
            if new != text:
                try:
                    write_at(fd, "prefs.js", new)
                except BaseException:
                    take_look(fd, kept["files"])
                    raise
            kept["prefs"] = spoken["prefs"]

    @staticmethod
    def _off(fd, kept):
        if not kept["made"]:
            with closed(fd):
                text = read_at(fd, "prefs.js") or ""
                now = prefs_of(text)
                back = {name: was["before"] for name, was in kept["prefs"].items() if now.get(name) == was["wrote"]}
                if back:
                    write_at(fd, "prefs.js", prefs_with(text, back))
                take_look(fd, kept["files"])
        else:
            take_look(fd, kept["files"])
        kept["files"] = {}

    def off(self):
        """off desktop: the look gone, the profiles, their prefs and the record of ours stay. A profile the app never
        opened holds nothing of anybody's: it goes whole."""
        for where, kept in list(self.record.profiles.items()):
            try:
                if kept["made"] and self._unmake(where, kept):
                    del self.record.profiles[where]
                    continue
                with self.open(where) as fd:
                    take_look(fd, kept["files"])
                    self._unspeak(fd, kept)
            except (FileNotFoundError, Refused):
                pass
            kept["files"] = {}
            if not kept["made"]:
                kept["follows"] = False
        self.record.keep()
        return {"did": "off", "why": ""}

    def _unspeak(self, fd, kept):
        """The language prefs handed back while the app has the profile closed; open, they wait for the next off."""
        ours = set(self.speech())
        names = [name for name in kept["prefs"] if name in ours]
        if not names:
            return
        with closed(fd):
            text = read_at(fd, "prefs.js") or ""
            new = unspeak_in(text, kept, names)
            if new is not None:
                write_at(fd, "prefs.js", new)
                self._still_made(kept, text, new)

    def _unmake(self, where, kept):
        """The app's folder removed while the app is closed and it holds the files made and no other, each as written."""
        root = Path(where).parent
        base, path = next(((b, p) for b, p in self.app.folders if b / p == root), (None, None))
        if base is None:
            return False   # the app is gone, or another build now: its folders are not this one
        try:
            with self.open(where) as profile, closed(profile):
                if not self._as_made(base, path, kept):
                    return False
                *above, last = path.split("/")
                with folder(base, above) as fd:
                    remove_tree(fd, last)
                return True
        except Refused:
            return False

    @staticmethod
    def _as_made(base, path, kept):
        """Whether the folder PATH holds the files made and no other, each as it was written; the lock just taken aside."""
        root = base / path
        found = {str(f.relative_to(root)) for f in root.rglob("*") if f.is_symlink() or not f.is_dir()}
        if found - {f"{PROFILE}/.parentlock"} != set(kept["whole"]):
            return False
        for file, was in kept["whole"].items():
            *folders, name = file.split("/")
            with folder(base, [*path.split("/"), *folders]) as fd:
                text = read_at(fd, name)
            if text is None or digest(text) not in (was, kept["files"].get(file.partition("/")[2])):
                return False
        return True

    def status(self):
        said = {"did": "status", "build": self.app.build, "follows": False, "why": self.record.mine["why"], "can": False}
        if not self.app.build:
            return {**said, "why": "not-installed"}
        try:
            base, path = self.app.profile()
            kept = self.record.profiles.get(str(base / path), {"follows": False, "made": False})
            with folder(base, path.split("/")):
                pass
            return {**said, "can": True, "follows": kept["follows"], "made": kept["made"], "why": ""}
        except (Refused, FileNotFoundError) as refused:
            return {**said, "why": str(refused) if isinstance(refused, Refused) else "gone"}


def remove_tree(above, name):
    """The folder NAME in the folder ABOVE and all in it, no link followed; nothing where there is none."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=above)
    except OSError:
        return
    try:
        for entry in os.listdir(fd):
            if stat.S_ISDIR(os.stat(entry, dir_fd=fd, follow_symlinks=False).st_mode):
                remove_tree(fd, entry)
            else:
                os.unlink(entry, dir_fd=fd)
    finally:
        os.close(fd)
    os.rmdir(name, dir_fd=above)


def act(verb, given, name):
    """What VERB did to the app NAME, refused and failed included."""
    try:
        app = App(name, given.home, given.config or Path(given.home, ".config"), given.root or "/")
        keeper = Keeper(app, Record(given.state, name), lambda: Dress(
            name, given.data, {"bg": given.bg, "fg": given.fg, "accent": given.accent}, given.mono, given.lang),
            lambda: language_prefs(given.data, name, given.lang))
        if verb == "follow":
            return keeper.follow(given.state_word == "on")
        return getattr(keeper, verb)()
    except Refused as refused:
        return {"did": "refused", "why": str(refused)}
    except (OSError, ValueError, KeyError) as error:
        return {"did": "failed", "why": getattr(error, "strerror", None) or str(error)}


def main(argv=None):
    take = argparse.ArgumentParser()
    take.add_argument("verb", choices=("make", "wear", "speak", "follow", "off", "status", "list"))
    take.add_argument("app", nargs="?", choices=sorted(FOLDERS))
    take.add_argument("state_word", nargs="?", choices=("on", "off"))
    for name in ("home", "config", "state", "data", "root", "bg", "fg", "accent", "mono"):
        take.add_argument("--" + name, default="")
    take.add_argument("--lang", default="auto")
    given = take.parse_args(argv)
    if (given.verb == "list") == bool(given.app):
        take.error("list takes no app, every other verb one")
    os.umask(0o077)
    if given.verb == "list":
        for name in FOLDERS:
            said = act("status", given, name)
            print(name, *(str(bool(said.get(key))).lower() for key in ("can", "follows")), " ".join(said["why"].split()), sep="\t")
        return 0
    said = act(given.verb, given, given.app)
    print(json.dumps(said))
    return 1 if said["did"] in ("refused", "failed") else 0


if __name__ == "__main__":
    sys.exit(main())
