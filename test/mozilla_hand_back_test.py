#!/usr/bin/env python3
"""lib/mozilla_hand_back.py from what released spark-shell wrote: v0.235.2's own writer (its default_apps.py and its
templates) run for a dark and a light theme, in a profile it made and in a person's own. Kept in
test/mozilla_hand_back_v0235.json.xz; where git has the tags, the state is made again from v0.235, v0.235.1 and
v0.235.2 themselves, and the file is checked against it.

    python3 -I test/mozilla_hand_back_test.py            the cases
    python3 -I test/mozilla_hand_back_test.py --write    the fixture again, from v0.235.2 (git's tag)
    python3 -I test/mozilla_hand_back_test.py --lay KEY HOME STATE   a fixture's state laid out, for the suite
"""
import argparse
import errno
import importlib.util
import io
import json
import lzma
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "lib"))
import mozilla_hand_back as back  # noqa: E402

FIXTURE = REPO / "test/mozilla_hand_back_v0235.json.xz"
TAGS = ("v0.235", "v0.235.1", "v0.235.2")
THEMES = {"dark": {"bg": "#282a36", "fg": "#f8f8f2", "accent": "#bd93f9"},
          "light": {"bg": "#fafafa", "fg": "#383a42", "accent": "#4078f2"}}
APPS = ("firefox", "thunderbird")
OWN = "x1y2z3.default-release"   # a person's own profile, as the app names one
OWN_PREFS = ('// Mozilla User Preferences\n\n'
             'user_pref("browser.startup.page", 3);\n'
             'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", false);\n'
             'user_pref("browser.download.dir", "~/Downloads");\n')


# --- the state a release left, made by its own code

def scratch():
    """A scratch folder in the system's temporary folder (TMPDIR), never below a dot-led folder: the hand-back takes
    no profile whose path has one but the app's own. /var/tmp only where TMPDIR is below one."""
    base = Path(tempfile.gettempdir())
    if any(part.startswith(".") for part in base.parts):
        base = Path("/var/tmp")
    return Path(tempfile.mkdtemp(prefix="hand-back.", dir=base))


def installed(root):
    for app in APPS:
        (root / "usr/lib" / app).mkdir(parents=True, exist_ok=True)
        (root / "usr/lib" / app / "application.ini").write_text("[App]\n")


OLD_WRITER, OLD_TEMPLATES = "default_apps.py", "default-apps"   # in the releases that wrote the styling


def release_writer(tag, into):
    """TAG's writer and its templates (gone from the tree since), from git, in INTO; the module loaded. None without git's tag."""
    try:
        names = subprocess.run(["git", "-C", str(REPO), "ls-tree", "--name-only", tag, f"template/{OLD_TEMPLATES}/"],
                               capture_output=True, text=True, check=True).stdout.split()
        source = subprocess.run(["git", "-C", str(REPO), "show", f"{tag}:lib/{OLD_WRITER}"],
                                capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    (into / "data").mkdir(parents=True)
    for name in names:
        (into / "data" / Path(name).name).write_bytes(subprocess.run(
            ["git", "-C", str(REPO), "show", f"{tag}:{name}"], capture_output=True, check=True).stdout)
    (into / "writer.py").write_text(source)
    spec = importlib.util.spec_from_file_location(f"writer_{tag.replace('.', '_')}", into / "writer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def written(writer, data, theme, kind, at):
    """What WRITER did for THEME: KIND made (no profile before, each app's own made) or own (a person's profile, its
    row turned on). -> {"files": {path under home: [mode, text]}, "record": text}, the home as @HOME@."""
    home, root = at / "home", at / "root"
    home.mkdir()
    installed(root)
    if kind == "own":
        for app in APPS:
            old = back.FOLDERS[app][0]
            (home / old / OWN).mkdir(parents=True)
            (home / old / "profiles.ini").write_text(f"[Profile0]\nName=default-release\nIsRelative=1\nPath={OWN}\nDefault=1\n")
            os.chmod(home / old / "profiles.ini", 0o644)
            (home / old / OWN / "prefs.js").write_text(OWN_PREFS)
            os.chmod(home / old / OWN / "prefs.js", 0o644)
    given = argparse.Namespace(home=str(home), config=str(home / ".config"), state=str(at / "state"), data=str(data),
                               root=str(root), mono="", lang="", state_word="on", **THEMES[theme])
    (at / "state").mkdir()
    for app in APPS:
        said = writer.act("make" if kind == "made" else "follow", given, app)
        assert said["did"] in ("made", "on"), said
    return snapshot(home, at / "state")


def snapshot(home, state):
    real = os.path.realpath(home)
    files = {}
    for path in sorted(Path(home).rglob("*")):
        if path.is_symlink():
            files[str(path.relative_to(home))] = ["link", os.readlink(path)]
        elif not path.is_dir():
            files[str(path.relative_to(home))] = [stat.S_IMODE(path.lstat().st_mode),
                                                   path.read_bytes().decode("utf-8", "surrogateescape")]
    record = (state / back.RECORD).read_text() if (state / back.RECORD).exists() else None
    return {"files": files, "record": record.replace(real, "@HOME@") if record else None}


def fixture_from(writer, data):
    out = {}
    for theme in THEMES:
        for kind in ("made", "own"):
            at = scratch()
            try:
                out[f"{theme}:{kind}"] = written(writer, data, theme, kind, at)
            finally:
                shutil.rmtree(at)
    return out


def fixture():
    return json.loads(lzma.decompress(FIXTURE.read_bytes()))


def lay(state, at):
    """STATE laid out again under AT: the home, the apps installed, the record. -> (home, root, state folder)."""
    home, root, kept = at / "home", at / "root", at / "state"
    home.mkdir()
    kept.mkdir()
    installed(root)
    for name, (mode, text) in state["files"].items():
        path = home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8", "surrogateescape"))
        os.chmod(path, mode)
    if state["record"]:
        (kept / back.RECORD).write_text(state["record"].replace("@HOME@", os.path.realpath(home)))
        os.chmod(kept / back.RECORD, 0o600)
    return home, root, kept


# --- the cases

class HandBack(unittest.TestCase):
    def setUp(self):
        self.at = scratch()
        self.addCleanup(shutil.rmtree, self.at)

    def run_back(self, home, root, state):
        said, mask = io.StringIO(), os.umask(0o022)
        try:
            with redirect_stdout(said):
                self.assertEqual(back.main([f"--home={home}", f"--config={home}/.config", f"--state={state}", f"--root={root}"]), 0)
        finally:
            os.umask(mask)
        return said.getvalue()

    def state(self, key):
        return fixture()[key]

    def test_a_made_profile_never_opened_goes_whole(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                at = self.at / theme
                at.mkdir()
                home, root, state = lay(self.state(f"{theme}:made"), at)
                said = self.run_back(home, root, state)
                self.assertEqual(said.count("back\t"), 2, said)
                self.assertEqual(list(home.iterdir()), [], "a home as it was before: no folder of either app")
                self.assertFalse((state / back.RECORD).exists())

    def test_a_made_profile_the_app_opened_keeps_what_the_app_wrote(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                at = self.at / theme
                at.mkdir()
                home, root, state = lay(self.state(f"{theme}:made"), at)
                for app in APPS:
                    profile = home / back.FOLDERS[app][0] / back.PROFILE
                    (profile / "times.json").write_text('{"created":1}\n')   # the app's first start
                    with open(profile / "prefs.js", "a") as prefs:
                        prefs.write('user_pref("app.normandy.first_run", false);\n')
                self.run_back(home, root, state)
                for app in APPS:
                    profile = home / back.FOLDERS[app][0] / back.PROFILE
                    self.assertFalse((profile / "chrome").exists(), "the stylesheets go")
                    self.assertEqual((profile / "prefs.js").read_text(), 'user_pref("app.normandy.first_run", false);\n',
                                     "every pref spark-shell seeded goes; the app's own stays")
                    self.assertEqual(stat.S_IMODE((profile / "prefs.js").stat().st_mode), 0o600)
                    self.assertTrue((profile / "times.json").exists() and (home / back.FOLDERS[app][0] / "profiles.ini").exists())
                self.assertFalse((state / back.RECORD).exists())

    def test_a_persons_own_profile_is_as_before(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                at = self.at / theme
                at.mkdir()
                state = self.state(f"{theme}:own")
                for app in APPS:
                    self.assertIn(f"{back.FOLDERS[app][0]}/{OWN}/chrome/userChrome.css", state["files"])
                home, root, kept = lay(state, at)
                os.chmod(home / back.FOLDERS["firefox"][0] / OWN / "prefs.js", 0o640)
                self.run_back(home, root, kept)
                for app in APPS:
                    profile = home / back.FOLDERS[app][0] / OWN
                    self.assertEqual(sorted(p.name for p in profile.iterdir()), [".parentlock", "prefs.js"])
                    text = (profile / "prefs.js").read_text()
                    self.assertEqual(back.PREF.match(text.splitlines()[-1]).group(2), "false", "the value before")
                    self.assertEqual(sorted(text.splitlines()), sorted(OWN_PREFS.splitlines()), "every line of the person's")
                self.assertEqual(stat.S_IMODE((home / back.FOLDERS["firefox"][0] / OWN / "prefs.js").stat().st_mode), 0o640)
                self.assertFalse((kept / back.RECORD).exists())

    def test_what_the_person_changed_stays(self):
        (self.at / "own").mkdir()
        home, root, state = lay(self.state("dark:own"), self.at / "own")
        profile = home / back.FOLDERS["firefox"][0] / OWN
        mine = "/* mine now */\n" + (profile / "chrome/userChrome.css").read_text()
        (profile / "chrome/userChrome.css").write_text(mine)
        prefs = (profile / "prefs.js").read_text().replace(
            'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);', 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", 1);')
        (profile / "prefs.js").write_text(prefs)
        (self.at / "made").mkdir()
        made_home, made_root, made_state = lay(self.state("light:made"), self.at / "made")
        made = made_home / back.FOLDERS["thunderbird"][0] / back.PROFILE
        seeded = (made / "prefs.js").read_text()
        name, raw = back.PREF.match(seeded.splitlines()[0]).groups()
        (made / "prefs.js").write_text(seeded.replace(f'user_pref("{name}", {raw});', f'user_pref("{name}", 12345);'))
        self.run_back(home, root, state)
        self.run_back(made_home, made_root, made_state)
        self.assertEqual((profile / "chrome/userChrome.css").read_text(), mine, "a stylesheet the person edited")
        self.assertFalse((profile / "chrome/userContent.css").exists())
        self.assertEqual((profile / "prefs.js").read_text(), prefs, "a pref the person set")
        self.assertEqual((made / "prefs.js").read_text(), f'user_pref("{name}", 12345);\n', "the one pref changed stays alone")

    def test_lines_and_bytes_kept(self):
        home, root, state = lay(self.state("dark:own"), self.at)
        profile = home / back.FOLDERS["firefox"][0] / OWN
        text = (profile / "prefs.js").read_bytes()
        odd = b'user_pref("a.crlf", 1);\r\nuser_pref("a.latin1", "caf\xe9");\n'
        (profile / "prefs.js").write_bytes(odd + text)
        self.run_back(home, root, state)
        after = (profile / "prefs.js").read_bytes()
        self.assertTrue(after.startswith(odd), after[:80])
        self.assertTrue(after.endswith(b'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", false);\n'))

    def test_an_open_app_is_left_and_kept_for_later(self):
        home, root, state = lay(self.state("dark:own"), self.at)
        profile = home / back.FOLDERS["firefox"][0] / OWN
        os.symlink(f"127.0.0.1:{os.getpid()}", profile / "lock")   # the app's own lock: a process that runs
        before = snapshot(home, state)["files"]
        said = self.run_back(home, root, state)
        self.assertIn(f"open\t{os.path.realpath(home)}/{back.FOLDERS['firefox'][0]}/{OWN}", said)
        after = snapshot(home, state)["files"]
        self.assertEqual({k: v for k, v in after.items() if "firefox" in k}, {k: v for k, v in before.items() if "firefox" in k})
        left = json.loads((state / back.RECORD).read_text())
        self.assertEqual(list(left), ["firefox"])
        self.assertEqual(stat.S_IMODE((state / back.RECORD).stat().st_mode), 0o600)
        (profile / "lock").unlink()
        self.run_back(home, root, state)
        self.assertFalse((profile / "chrome").exists() or (state / back.RECORD).exists(), "the next run takes it")

    def test_an_app_not_installed_now_is_left_and_kept(self):
        home, root, state = lay(self.state("dark:made"), self.at)
        shutil.rmtree(root / "usr/lib/firefox")
        before = snapshot(home, state)["files"]
        self.run_back(home, root, state)
        self.assertEqual({k: v for k, v in snapshot(home, state)["files"].items()}, {k: v for k, v in before.items() if "firefox" in k})
        self.assertEqual(list(json.loads((state / back.RECORD).read_text())), ["firefox"])

    def test_a_profile_gone_or_out_of_place(self):
        home, root, state = lay(self.state("dark:own"), self.at)
        shutil.rmtree(home / back.FOLDERS["firefox"][0] / OWN)
        tb = home / back.FOLDERS["thunderbird"][0]
        elsewhere = self.at / "elsewhere"
        shutil.move(str(tb / OWN), str(elsewhere))
        os.symlink(elsewhere, tb / OWN)   # a link where the profile was: never followed
        kept = (elsewhere / "prefs.js").read_text()
        self.run_back(home, root, state)
        self.assertTrue((elsewhere / "chrome/userChrome.css").exists())
        self.assertEqual((elsewhere / "prefs.js").read_text(), kept)
        self.assertFalse((state / back.RECORD).exists())

    def test_a_profile_that_cannot_be_written_is_kept_for_later(self):
        # a read-only profile folder, and a disk with no room: the colors stay, so the record keeps the profile and says so
        def readonly(path, *args, **kwargs):
            raise OSError(errno.EROFS, os.strerror(errno.EROFS), path)
        real_write = back.write_at
        def full(fd, name, text):
            if name == "prefs.js":
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), name)
            return real_write(fd, name, text)
        for case in ("read-only", "full"):
            with self.subTest(case=case):
                at = self.at / case
                at.mkdir()
                home, root, state = lay(self.state("dark:own"), at)
                before = snapshot(home, state)["files"]
                if case == "read-only":
                    with mock.patch.object(back.os, "unlink", readonly), mock.patch.object(back.os, "rmdir", readonly):
                        said = self.run_back(home, root, state)
                    self.assertEqual(snapshot(home, state)["files"], before, "nothing of the profile changed")
                else:
                    with mock.patch.object(back, "write_at", full):
                        said = self.run_back(home, root, state)
                self.assertEqual(said.count("failed\t"), 2, said)
                left = json.loads((state / back.RECORD).read_text())
                self.assertEqual(sorted(left), list(APPS))
                self.assertEqual(stat.S_IMODE((state / back.RECORD).stat().st_mode), 0o600)
                said = self.run_back(home, root, state)   # room again: the next run takes it back
                self.assertEqual(said.count("back\t"), 2, said)
                self.assertFalse((state / back.RECORD).exists())

    def test_a_record_names_nothing_outside_the_apps_folders(self):
        home, root, state = lay(self.state("dark:own"), self.at)
        record = json.loads((state / back.RECORD).read_text())
        other = self.at / "other"
        (other / "chrome").mkdir(parents=True)
        (other / "chrome/userChrome.css").write_text("x")
        record["firefox"]["profiles"] = {str(other): {"made": False, "files": {"chrome/userChrome.css": back.digest("x")},
                                                       "prefs": {}}}
        (state / back.RECORD).write_text(json.dumps(record))
        self.run_back(home, root, state)
        self.assertTrue((other / "chrome/userChrome.css").exists())

    def test_no_record_or_not_one(self):
        home, root, state = lay({"files": {}, "record": None}, self.at)
        self.assertEqual(self.run_back(home, root, state), "")
        (state / back.RECORD).write_text("not json")
        self.run_back(home, root, state)
        self.assertEqual((state / back.RECORD).read_text(), "not json")

    def test_the_releases_wrote_what_the_fixture_holds(self):
        """v0.235.2's writer, run again, gives the fixture; v0.235 and v0.235.1, whose Thunderbird stylesheets differ,
        are handed back the same way."""
        for tag in TAGS:
            with self.subTest(tag=tag):
                at = self.at / tag
                writer = release_writer(tag, at / "writer")
                if writer is None:
                    if os.environ.get("SPARK_SHELL_RELEASE_TAGS"):   # CI's savers job fetched them: a skip there would hide the check
                        self.fail(f"git has no {tag} here, and SPARK_SHELL_RELEASE_TAGS says it should")
                    self.skipTest(f"git has no {tag} here")
                made = fixture_from(writer, at / "writer/data")
                if tag == "v0.235.2":
                    self.assertEqual(made, fixture())
                for key, state in made.items():
                    place = at / key.replace(":", "-")
                    place.mkdir()
                    home, root, kept = lay(state, place)
                    self.run_back(home, root, kept)
                    self.assertFalse((kept / back.RECORD).exists(), key)
                    left = [str(p.relative_to(home)) for p in home.rglob("*") if p.is_file()]
                    self.assertEqual(sorted(left), [] if key.endswith("made") else
                                     sorted(f"{back.FOLDERS[a][0]}/{n}" for a in APPS for n in ("profiles.ini", f"{OWN}/prefs.js", f"{OWN}/.parentlock")), key)


def lay_into(key, home, state):
    """The fixture's KEY (dark:own ...) written into HOME and the record into STATE, for the suite's case."""
    at = scratch()
    try:
        laid, _, kept = lay(fixture()[key], at)
        shutil.copytree(laid, home, symlinks=True, dirs_exist_ok=True)
        Path(state).mkdir(parents=True, exist_ok=True)
        record = (kept / back.RECORD).read_text().replace(os.path.realpath(laid), os.path.realpath(home))
        (Path(state) / back.RECORD).write_text(record)
        os.chmod(Path(state) / back.RECORD, 0o600)
    finally:
        shutil.rmtree(at)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--lay"] and len(sys.argv) == 5:   # --lay KEY HOME STATE
        lay_into(*sys.argv[2:])
        sys.exit(0)
    if sys.argv[1:] == ["--write"]:
        at = scratch()
        try:
            writer = release_writer("v0.235.2", at / "writer")
            FIXTURE.write_bytes(lzma.compress(json.dumps(fixture_from(writer, at / "writer/data"), sort_keys=True).encode()))
        finally:
            shutil.rmtree(at)
        sys.exit(0)
    unittest.main()
