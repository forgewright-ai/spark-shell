"""mozilla_hand_back.py -- what spark-shell wrote in Firefox's and Thunderbird's profiles, taken back while unchanged.

v0.224 to v0.235.2 styled both apps. They made a profile where the app had none, and wrote two stylesheets and some
prefs in a profile whose row was on. Each wrote what it did in $STATE_DIR/default-apps.json, in one shape from v0.224
on: each profile's path; "made" when spark-shell made it; "files", each stylesheet's sha256 as last written; "whole",
each file of a made profile's folder as made; "prefs", each pref's value before (null: no line) and the value written.
That record is all this reads: nothing is taken back that it does not name.

    mozilla_hand_back.py --home=H --config=C --state=S [--root=/]   -> a line a profile: back|open|kept<TAB>PATH

For each profile the record names, under a folder of an installed Firefox or Thunderbird (no link followed):
- one spark-shell made that the app never opened (its folder holds the files made and no other, each as written):
  the app's folder goes whole, as if spark-shell had never made it
- else, while the app has the profile closed (its own lock taken): each stylesheet removed while its sha256 is the one
  written, and chrome/ when that leaves it empty; each pref put back to its value before (its line removed where there
  was none) while it still has the value written. Every other line of prefs.js stays as it is, and its mode
- open now, or the app not installed now: nothing is touched, and the profile stays in the record for a later run
A file or a pref the person changed is theirs and stays. The apps themselves are never touched. The record goes once
no profile is left in it.
"""
import argparse
import errno
from contextlib import contextmanager, suppress
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

RECORD = "default-apps.json"
PROFILE = "spark-shell.default"
PREF = re.compile(r'^user_pref\("((?:[^"\\]|\\.)*)",\s*(.*)\);\s*$')
FOLDERS = {"firefox": (".mozilla/firefox", "mozilla/firefox"), "thunderbird": (".thunderbird", "thunderbird")}
PROGRAMS = {"firefox": ("firefox", "firefox-esr"), "thunderbird": ("thunderbird",)}
FLATPAKS = {"firefox": ("org.mozilla.firefox",),
            "thunderbird": ("org.mozilla.thunderbird_esr", "org.mozilla.thunderbird", "org.mozilla.Thunderbird")}


class Refused(Exception):
    """Nothing was written, and why."""


# --- files, with no link followed

@contextmanager
def folder(base, parts):
    """The folder BASE/PARTS as a descriptor, each step opened with no link followed."""
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in parts:
            if part in ("", ".", ".."):
                raise Refused("outside")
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
    """NAME's text in the folder FD, its bytes kept; None where there is none. A link or anything but a file is refused."""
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
    """NAME in the folder FD with its own mode (0600 for a new one), by a temporary file made 0600 and a rename."""
    try:
        mode = stat.S_IMODE(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode)
    except FileNotFoundError:
        mode = 0o600
    temp = f".{name}.{os.urandom(6).hex()}"
    out = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
    try:
        with os.fdopen(out, "wb") as file:
            os.fchmod(file.fileno(), mode)
            file.write(text.encode("utf-8", "surrogateescape"))
            file.flush()
            os.fsync(file.fileno())
        os.rename(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
    except BaseException:
        os.unlink(temp, dir_fd=fd)
        raise


def digest(text):
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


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


# --- where an installed app keeps its profiles (the folders v0.224 to v0.235.2 wrote in)

def app_folders(name, home, config, root):
    """[(base, path)]: the folders the installed build of NAME reads; none where it is not installed."""
    home, config, root = Path(os.path.realpath(home)), Path(config), Path(root)
    old, new = FOLDERS[name]
    if any((root / lib / program / "application.ini").is_file()
           for lib in ("usr/lib64", "usr/lib") for program in PROGRAMS[name]):
        return [(home, old), (config, new)]
    if any((root / at / name / "current").exists() for at in ("snap", "var/lib/snapd/snap")):
        homes = [f"snap/{name}/common"] + snap_revision(name, home)
        return [(home, f"{at}/{path}") for at in homes for path in (old, ".config/" + new)]
    for flatpak in FLATPAKS[name]:
        if any((at / "app" / flatpak / "current").exists()
               for at in (root / "var/lib/flatpak", home / ".local/share/flatpak")):
            return [(home, f".var/app/{flatpak}/{path}") for path in (old, "config/" + new)]
    return []


def snap_revision(name, home):
    """The snap's home for its revision: snapd's "current" read once, the only link followed; all digits."""
    try:
        with folder(home, ["snap", name]) as fd:
            revision = os.readlink("current", dir_fd=fd)
            real = stat.S_ISDIR(os.stat(revision, dir_fd=fd, follow_symlinks=False).st_mode)
    except (OSError, Refused):
        return []
    return [f"snap/{name}/{revision}"] if re.fullmatch(r"[0-9]+", revision) and real else []


def place(where, folders):
    """(base, app folder, profile folder below it) of the recorded profile WHERE; refused outside the app's folders."""
    for base, path in folders:
        root = f"{base / path}/"
        if where.startswith(root) and where[len(root):]:
            return base, path, where[len(root):]
    raise Refused("outside")


# --- the profile's lock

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


# --- what is taken back

def prefs_back(text, prefs):
    """prefs.js TEXT with each recorded pref that still has the value written put back to its value before (no line
    where there was none) -> the new text, or None when nothing changes. Every other line stays byte for byte."""
    out, changed = [], False
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        m = PREF.match(body)
        was = prefs.get(m.group(1)) if m else None
        if not isinstance(was, dict) or m.group(2) != was.get("wrote"):
            out.append(line)
            continue
        changed = True
        if was.get("before") is not None:
            out.append(f'user_pref("{m.group(1)}", {was["before"]});' + line[len(body):])
    return "".join(out) if changed else None


def stylesheets_back(fd, files):
    """Each stylesheet removed while it is as written; chrome/ too when that leaves it empty."""
    try:
        chrome = os.open("chrome", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
    except OSError:
        return   # none, or a link: nothing of ours to take
    try:
        for path, was in files.items():
            name = Path(path).name
            text = read_at(chrome, name)
            if text is not None and digest(text) == was:
                os.unlink(name, dir_fd=chrome)
    finally:
        os.close(chrome)
    try:
        os.rmdir("chrome", dir_fd=fd)
    except OSError:
        pass   # something of the person's is in it


def as_made(base, path, kept):
    """Whether the app's folder PATH holds the files made and no other, each as written; the lock just taken aside."""
    root = base / path
    found = {str(f.relative_to(root)) for f in root.rglob("*") if f.is_symlink() or not f.is_dir()}
    whole = kept.get("whole") or {}
    found -= {f"{PROFILE}/.parentlock"}
    looks = {file for file in whole if file.startswith(f"{PROFILE}/chrome/")}   # an off before took these already
    if not whole or not set(whole) - looks <= found <= set(whole):
        return False
    for file, was in whole.items():
        if file not in found:
            continue
        *folders, name = file.split("/")
        with folder(base, [*path.split("/"), *folders]) as fd:
            text = read_at(fd, name)
        if text is None or digest(text) not in (was, (kept.get("files") or {}).get(file.partition("/")[2])):
            return False
    return True


def hand_back(where, kept, folders):
    """One recorded profile taken back, while the app has it closed; refused "open" while it has it open."""
    base, path, below = place(where, folders)
    with folder(base, [*path.split("/"), *below.split("/")]) as fd, closed(fd):
        if kept.get("made") and below == PROFILE and as_made(base, path, kept):
            *above, last = path.split("/")
            with folder(base, above) as up:
                remove_tree(up, last)
            if above and above[-1] in (".mozilla", "mozilla"):   # Firefox's folder above its own, when nothing else is in it
                with folder(base, above[:-1]) as up, suppress(OSError):
                    os.rmdir(above[-1], dir_fd=up)
            return
        stylesheets_back(fd, kept.get("files") or {})
        text = read_at(fd, "prefs.js")
        new = None if text is None else prefs_back(text, kept.get("prefs") or {})
        if new is not None:
            write_at(fd, "prefs.js", new)


def main(argv=None):
    take = argparse.ArgumentParser()
    for name in ("home", "config", "state", "root"):
        take.add_argument("--" + name, default="")
    given = take.parse_args(argv)
    os.umask(0o077)
    try:
        with folder(given.state, []) as fd:
            text = read_at(fd, RECORD)
    except (FileNotFoundError, Refused):
        return 0
    try:
        record = json.loads(text) if text else None
    except ValueError:
        record = None
    if not isinstance(record, dict):
        return 0   # no record, or not the shape any release wrote: nothing is taken back
    left = {}
    for app in FOLDERS:
        mine = record.get(app)
        profiles = mine.get("profiles") if isinstance(mine, dict) else None
        folders = app_folders(app, given.home, given.config or Path(given.home, ".config"), given.root or "/")
        for where, kept in (profiles.items() if isinstance(profiles, dict) else ()):
            try:
                hand_back(where, kept, folders)
                print(f"back\t{where}")
            except Refused as refused:
                # open now, or the app not installed now (its folders unknown): kept for a later run
                if str(refused) == "open" or not folders:
                    print(f"{'open' if folders else 'kept'}\t{where}")
                    left.setdefault(app, {"why": "", "profiles": {}})["profiles"][where] = kept
            except (FileNotFoundError, NotADirectoryError, ValueError, KeyError, AttributeError, TypeError):
                pass   # gone, or not a profile any more: nothing of it to take back
            except OSError as failed:
                if failed.errno == errno.ELOOP:
                    continue   # a link where the profile was: not the profile that was written
                # a full disk, a folder that cannot be written: the colors are still there, so the record keeps it
                print(f"failed\t{where}")
                left.setdefault(app, {"why": "", "profiles": {}})["profiles"][where] = kept
    with folder(given.state, []) as fd:
        if left:
            write_at(fd, RECORD, json.dumps(left, indent=1, sort_keys=True) + "\n")
        else:
            os.unlink(RECORD, dir_fd=fd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
