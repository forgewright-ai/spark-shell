#!/usr/bin/env python3
"""The default apps' profiles (lib/default_apps.py, #a5-browser-mail): where one is made, what is never written, what
is taken back. No browser runs: the folders are made as Firefox 162 and Thunderbird 162 make them."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import default_apps as apps  # noqa: E402

HOLDER = "import fcntl,sys,time; f=open(sys.argv[1],'a+b'); fcntl.lockf(f,fcntl.LOCK_EX); print('held',flush=True); time.sleep(60)"
DARK = ("#101418", "#E0E4E8", "#88C0D0")
LIGHT = ("#FAFAF7", "#20242A", "#1F6F8B")


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(os.path.realpath(self.temp.name))
        self.home, self.state, self.root = self.top / "home", self.top / "state", self.top / "root"
        self.config = self.home / ".config"
        for path in (self.config, self.state, self.root):
            path.mkdir(parents=True)

    def install(self, *paths):
        for path in paths:
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).touch()

    def native(self):
        self.install("usr/lib/firefox/application.ini", "usr/lib/thunderbird/application.ini")

    def run_verb(self, verb, app="firefox", *more, colors=DARK, config=None, mono="Monaspace Neon", lang=None):
        done = subprocess.run(
            [sys.executable, "-I", str(REPO / "lib/default_apps.py"), verb, app, *more, f"--home={self.home}",
             f"--config={config or self.config}", f"--state={self.state}", f"--data={REPO / 'template/default-apps'}",
             f"--root={self.root}", f"--bg={colors[0]}", f"--fg={colors[1]}", f"--accent={colors[2]}",
             f"--mono={mono}", *([f"--lang={lang}"] if lang else [])], capture_output=True, text=True)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def kept(self, app="firefox"):
        return json.loads((self.state / "default-apps.json").read_text())[app]

    def theirs(self, root=".config/mozilla/firefox", name="abcd1234.default-release", prefs='user_pref("a.b", 1);\n'):
        """A person's profile, as the app's own first start leaves it."""
        profile = self.home / root / name
        profile.mkdir(parents=True)
        (profile / "prefs.js").write_text("// Mozilla User Preferences\n" + prefs)
        (self.home / root / "profiles.ini").write_text(
            f"[Install4F96D1932A9F858E]\nDefault={name}\nLocked=1\n\n[Profile1]\nName=default\nIsRelative=1\n"
            f"Path=other.default\nDefault=1\n\n[Profile0]\nName=default-release\nIsRelative=1\nPath={name}\n")
        return profile

    def picture(self, *but):
        """Every path under the home with its mode, its link and its bytes."""
        return {str(p.relative_to(self.home)): (stat.S_IMODE(p.lstat().st_mode), os.readlink(p) if p.is_symlink() else
                p.read_bytes() if p.is_file() else None) for p in self.home.rglob("*") if p.name not in but}


class Made(Case):
    def test_made_before_the_first_start_with_the_seed_and_the_look(self):
        self.native()
        self.assertEqual(self.run_verb("make")["did"], "made")
        root = self.home / ".mozilla/firefox"
        profile = root / apps.PROFILE
        self.assertIn(f"Path={apps.PROFILE}\nDefault=1", (root / "profiles.ini").read_text())
        self.assertEqual((profile / "compatibility.ini").read_text(), "[Compatibility]\n")
        prefs = apps.prefs_of((profile / "prefs.js").read_text())
        self.assertEqual(prefs[apps.STYLESHEETS], "true")
        self.assertEqual(prefs["toolkit.telemetry.enabled"], "false")
        self.assertEqual(prefs["font.name.monospace.x-western"], '"Monaspace Neon"')
        look = (profile / "chrome/userChrome.css").read_text()
        self.assertTrue(look.startswith(apps.MARK))
        self.assertIn("--sp-bg: #101418; --sp-fg: #E0E4E8; --sp-acc: #88C0D0;", look)
        self.assertNotRegex(look, "@[A-Z]+@")

    def test_the_font_is_in_the_apps_own_parts_alone(self):
        self.native()
        for app, root in (("firefox", ".mozilla/firefox"), ("thunderbird", ".thunderbird")):
            self.run_verb("make", app)
            chrome = self.home / root / apps.PROFILE / "chrome"
            self.assertIn('font-family: "Monaspace Neon", system-ui', (chrome / "userChrome.css").read_text())
            self.assertNotIn("Monaspace", (chrome / "userContent.css").read_text())
            self.assertEqual(self.run_verb("wear", app, mono="Fira Code")["did"], "worn")
            self.assertIn('font-family: "Fira Code", system-ui', (chrome / "userChrome.css").read_text())

    def test_a_font_that_is_not_a_plain_name_or_not_there_writes_none(self):
        self.native()
        self.run_verb("make")
        look = self.home / ".mozilla/firefox" / apps.PROFILE / "chrome/userChrome.css"
        for mono in ("", 'a"; } * { color: red', "a\nb", "a\\b"):
            self.run_verb("wear", mono=mono)
            self.assertNotIn("font-family", look.read_text(), mono)

    def test_folders_0700_files_0600_whatever_the_umask(self):
        self.native()
        old = os.umask(0)
        try:
            for app in ("firefox", "thunderbird"):
                self.run_verb("make", app)
        finally:
            os.umask(old)
        for top in (".mozilla", ".thunderbird"):
            for path in [self.home / top, *(self.home / top).rglob("*")]:
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600, path)
        self.assertEqual(stat.S_IMODE((self.state / "default-apps.json").stat().st_mode), 0o600)

    def listed(self):
        done = subprocess.run([sys.executable, "-I", str(REPO / "lib/default_apps.py"), "list", f"--home={self.home}",
                               f"--state={self.state}", f"--root={self.root}"], capture_output=True, text=True)
        return done.stdout

    def test_list_is_a_line_for_each_app(self):
        self.install("usr/lib/firefox/application.ini")
        self.run_verb("make")
        self.assertEqual(self.listed(), "firefox\ttrue\ttrue\t\nthunderbird\tfalse\tfalse\tnot-installed\n")

    def test_list_before_any_state_says_so_and_makes_nothing(self):
        self.install("usr/lib/firefox/application.ini")
        self.state.rmdir()
        self.assertEqual(self.listed(), "firefox\tfalse\tfalse\tno-profile\nthunderbird\tfalse\tfalse\tnot-installed\n")
        self.assertFalse(self.state.exists())

    def test_no_temporary_is_left(self):
        self.native()
        self.run_verb("make", "thunderbird")
        self.assertEqual({p.name for p in self.home.iterdir()}, {".config", ".thunderbird"})

    def test_again_changes_nothing(self):
        self.native()
        self.run_verb("make")
        before = self.picture()
        self.assertEqual(self.run_verb("make")["did"], "kept")
        self.assertEqual(self.picture(), before)

    def test_each_build_gets_its_own_folder(self):
        for app, mark, root in (
                ("firefox", "snap/firefox/current", "snap/firefox/common/.mozilla/firefox"),
                ("thunderbird", "var/lib/snapd/snap/thunderbird/current", "snap/thunderbird/common/.thunderbird"),
                ("firefox", "var/lib/flatpak/app/org.mozilla.firefox/current", ".var/app/org.mozilla.firefox/.mozilla/firefox")):
            with self.subTest(root=root):
                self.setUp()
                self.install(mark)
                self.assertEqual(self.run_verb("make", app)["profile"], str(self.home / root / apps.PROFILE))

    def test_not_installed_writes_nothing(self):
        self.assertEqual(self.run_verb("make")["why"], "not-installed")
        self.assertEqual(list(self.home.rglob("*")), [self.config])


class TheirsStays(Case):
    """Condition 2: made only where the app has no profile in any folder that build reads."""

    def refuses(self, app="firefox", **more):
        before = self.picture()
        said = self.run_verb("make", app, **more)
        self.assertEqual(said["did"], "none", said)
        self.assertEqual(self.picture(), before)   # byte for byte, and no ~/.mozilla that would hide it
        self.assertEqual(self.kept(app)["why"], "taken")
        self.assertEqual(self.kept(app)["profiles"], {})

    def test_a_profile_in_the_newer_folder(self):
        self.native()
        self.theirs()
        self.refuses()

    def test_a_profile_in_the_older_folder(self):
        self.native()
        self.theirs(".mozilla/firefox")
        self.refuses()

    def test_thunderbird_in_the_newer_folder(self):
        self.native()
        self.theirs(".config/thunderbird")
        self.refuses("thunderbird")

    def test_a_profile_folder_with_no_profiles_ini(self):
        self.native()
        (self.config / "mozilla/firefox/x.default").mkdir(parents=True)
        self.refuses()

    def test_where_xdg_config_home_says(self):
        self.native()
        other = self.home / "elsewhere"
        self.theirs("elsewhere/mozilla/firefox")
        self.refuses(config=other)

    def test_the_snap_s_folder_for_its_revision(self):
        self.install("snap/thunderbird/current")
        self.theirs("snap/thunderbird/1359/.config/thunderbird")
        (self.home / "snap/thunderbird/current").symlink_to("1359")
        self.refuses("thunderbird")

    def test_the_flatpak_s_newer_folder(self):
        self.install("var/lib/flatpak/app/org.mozilla.firefox/current")
        self.theirs(".var/app/org.mozilla.firefox/config/mozilla/firefox")
        self.refuses()

    def test_one_that_appears_while_ours_is_written(self):
        self.native()
        app = apps.App("firefox", self.home, self.config, self.root)
        record = apps.Record(self.state, "firefox")
        colors = dict(zip(("bg", "fg", "accent"), DARK))
        keeper = apps.Keeper(app, record, lambda: apps.Dress("firefox", REPO / "template/default-apps", colors, ""))
        real, calls = app.used, []

        def used():
            calls.append(1)
            if len(calls) == 2:
                self.theirs()
            return real()
        app.used = used
        self.assertEqual(keeper.make()["why"], "taken")
        self.assertFalse((self.home / ".mozilla").exists())

    def test_the_app_s_folder_filled_at_the_last_step(self):
        self.native()
        app = apps.App("firefox", self.home, self.config, self.root)
        record = apps.Record(self.state, "firefox")
        colors = dict(zip(("bg", "fg", "accent"), DARK))
        keeper = apps.Keeper(app, record, lambda: apps.Dress("firefox", REPO / "template/default-apps", colors, ""))
        app.used = lambda: None   # the check passes, and the app makes its own before the move
        profile = self.theirs(".mozilla/firefox")
        before = self.picture()
        self.assertEqual(keeper.make()["why"], "taken")
        self.assertEqual(self.picture(), before)
        self.assertTrue(profile.is_dir())


class Links(Case):
    """Condition 1, and no link followed anywhere else."""

    def test_the_snap_s_revision_is_digits_and_a_real_folder(self):
        self.install("snap/thunderbird/current")
        snap = self.home / "snap/thunderbird"
        (snap / "1359").mkdir(parents=True)
        (snap / "x1").mkdir()
        (snap / "77").symlink_to("1359")
        for target, taken in (("1359", True), ("x1", False), ("77", False), ("88", False), ("../thunderbird/1359", False),
                              (str(snap / "1359"), False)):
            with self.subTest(target=target):
                (snap / "current").unlink(missing_ok=True)
                (snap / "current").symlink_to(target)
                folders = [p for _, p in apps.App("thunderbird", self.home, self.config, self.root).folders]
                self.assertEqual("snap/thunderbird/1359/.thunderbird" in folders, taken)
                self.assertEqual(len(folders), 4 if taken else 2)

    def test_a_link_on_the_way_is_refused(self):
        self.native()
        away = self.top / "away"
        away.mkdir()
        (self.home / ".mozilla").symlink_to(away)
        self.assertEqual(self.run_verb("make")["did"], "none")
        self.assertEqual(list(away.iterdir()), [])

    def test_a_link_for_the_profile_chrome_or_a_file_is_refused(self):
        self.native()
        for which in ("profile", "chrome", "chrome/userChrome.css", "prefs.js"):
            with self.subTest(which=which):
                profile = self.theirs(f".config{len(which)}/mozilla/firefox")
                config = profile.parents[2]
                away = self.top / f"away{len(which)}"
                away.mkdir()
                if which == "profile":
                    profile.rename(away / "p")
                    profile.symlink_to(away / "p")
                elif which == "chrome":
                    (profile / "chrome").symlink_to(away)
                else:
                    (profile / which).parent.mkdir(exist_ok=True)
                    (profile / which).unlink(missing_ok=True)
                    (away / "f").write_text("theirs")
                    (profile / which).symlink_to(away / "f")
                before = self.picture(".parentlock")
                self.assertEqual(self.run_verb("follow", "firefox", "on", config=config)["did"], "refused")
                after = {k: v for k, v in self.picture(".parentlock").items() if k.rpartition("/")[2] != "chrome" or v[1]}
                self.assertEqual(after, {k: v for k, v in before.items() if k in after})
                self.assertFalse(any(p.name.startswith("user") for p in away.rglob("*")))

    def test_a_profile_outside_the_app_s_folder(self):
        self.native()
        profile = self.theirs()
        ini = profile.parent / "profiles.ini"
        for path in ("../../../elsewhere", str(self.top / "elsewhere")):
            with self.subTest(path=path):
                ini.write_text(f"[Profile0]\nName=a\nIsRelative=0\nPath={path}\nDefault=1\n")
                self.assertEqual(self.run_verb("follow", "firefox", "on")["why"], "outside")


class Theirs(Case):
    """A person's own profile: only by its row, only closed, and all of it taken back."""

    def setUp(self):
        super().setUp()
        self.native()
        self.profile = self.theirs()

    def test_never_written_until_its_row(self):
        before = self.picture()
        for verb in ("make", "wear", "status", "off"):
            self.run_verb(verb)
        self.assertEqual(self.picture(), before)

    def test_on_then_off_is_byte_for_byte_the_same(self):
        before = self.picture(".parentlock")
        self.assertEqual(self.run_verb("follow", "firefox", "on")["did"], "on")
        self.assertTrue(self.run_verb("status")["follows"])
        self.assertEqual(apps.prefs_of((self.profile / "prefs.js").read_text()),
                         {"a.b": "1", apps.STYLESHEETS: "true", apps.LOCALE: '""', "intl.regional_prefs.use_os_locales": "true"})
        self.assertEqual(self.run_verb("follow", "firefox", "off")["did"], "off")
        after = self.picture(".parentlock")
        self.assertEqual({k: v[1] for k, v in after.items()}, {k: v[1] for k, v in before.items()})
        self.assertEqual(self.kept()["profiles"], {})

    def test_the_pref_s_own_value_comes_back(self):
        prefs = self.profile / "prefs.js"
        prefs.write_text(f'user_pref("{apps.STYLESHEETS}", false);\n')
        self.run_verb("follow", "firefox", "on")
        self.run_verb("follow", "firefox", "off")
        self.assertEqual(apps.prefs_of(prefs.read_text()), {apps.STYLESHEETS: "false"})

    def test_a_pref_changed_since_is_left(self):
        self.run_verb("follow", "firefox", "on")
        prefs = self.profile / "prefs.js"
        prefs.write_text(prefs.read_text().replace(f'"{apps.STYLESHEETS}", true', f'"{apps.STYLESHEETS}", false'))
        self.run_verb("follow", "firefox", "off")
        self.assertEqual(apps.prefs_of(prefs.read_text())[apps.STYLESHEETS], "false")

    def test_their_own_chrome_files_are_never_replaced(self):
        (self.profile / "chrome").mkdir()
        for name in ("userChrome.css", "userContent.css"):
            with self.subTest(name=name):
                file = self.profile / "chrome" / name
                file.write_text("/* mine */")
                before = self.picture(".parentlock")
                self.assertEqual(self.run_verb("follow", "firefox", "on")["why"], "yours")
                self.assertEqual(self.picture(".parentlock"), before)
                file.unlink()

    def test_refused_while_the_app_runs(self):
        before = (self.profile / "prefs.js").read_bytes()
        with subprocess.Popen([sys.executable, "-Ic", HOLDER, str(self.profile / ".parentlock")],
                              stdout=subprocess.PIPE) as holder:
            holder.stdout.readline()
            self.assertEqual(self.run_verb("follow", "firefox", "on")["why"], "open")
            holder.kill()
        self.assertEqual((self.profile / "prefs.js").read_bytes(), before)
        self.assertFalse((self.profile / "chrome").exists())
        self.assertEqual(self.run_verb("follow", "firefox", "on")["did"], "on")

    def test_the_lock_link(self):
        lock = self.profile / "lock"
        for said, did in ((f"127.0.0.1:{os.getpid()}", "refused"), ("127.0.0.1:+" + str(os.getpid()), "on")):
            with self.subTest(said=said):
                lock.unlink(missing_ok=True)
                lock.symlink_to(said)
                self.assertEqual(self.run_verb("follow", "firefox", "on")["did"], did)


class Look(Case):
    def setUp(self):
        super().setUp()
        self.native()
        self.run_verb("make")
        self.chrome = self.home / ".mozilla/firefox" / apps.PROFILE / "chrome"

    def test_a_change_of_theme_reaches_the_files_and_no_pref(self):
        prefs = (self.chrome.parent / "prefs.js").read_bytes()
        self.assertEqual(self.run_verb("wear", colors=LIGHT)["did"], "worn")
        for name in ("userChrome.css", "userContent.css"):
            self.assertIn(LIGHT[0], (self.chrome / name).read_text())
            self.assertNotIn(DARK[0], (self.chrome / name).read_text())
        self.assertEqual((self.chrome.parent / "prefs.js").read_bytes(), prefs)

    def test_open_says_the_app_runs_while_its_colors_change(self):
        lock = self.chrome.parent / ".parentlock"
        self.assertFalse(lock.exists())
        self.assertIs(self.run_verb("wear", colors=LIGHT)["open"], False)
        self.assertFalse(lock.exists(), "the check makes no lock file")
        lock.touch()
        with subprocess.Popen([sys.executable, "-Ic", HOLDER, str(lock)], stdout=subprocess.PIPE) as holder:
            holder.stdout.readline()
            said = self.run_verb("wear", colors=DARK)
            same = self.run_verb("wear", colors=DARK)
            holder.kill()
        self.assertEqual((said["did"], said["open"]), ("worn", True))
        self.assertIn(DARK[0], (self.chrome / "userChrome.css").read_text())
        self.assertEqual((same["did"], same["open"]), ("none", False), "nothing changed: nothing to say")
        (self.chrome.parent / "lock").symlink_to(f"127.0.0.1:{os.getpid()}")
        self.assertIs(self.run_verb("wear", colors=LIGHT)["open"], True)

    def test_open_is_asked_without_taking_the_lock(self):
        profile = self.chrome.parent
        (profile / ".parentlock").touch()
        fd = os.open(profile, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with mock.patch.object(apps.fcntl, "lockf", side_effect=AssertionError("the lock was taken")):
                self.assertIs(apps.running(fd), False)
            os.unlink(profile / ".parentlock")
            self.assertIs(apps.running(fd), False)
            self.assertFalse((profile / ".parentlock").exists(), "nothing made")
        finally:
            os.close(fd)

    def test_an_odd_lock_is_cannot_tell_and_the_step_goes_on(self):
        profile = self.chrome.parent
        odd = {"a huge pid": lambda: (profile / "lock").symlink_to("127.0.0.1:" + "9" * 40),
               "a pid past pid_max": lambda: (profile / "lock").symlink_to("127.0.0.1:99999999"),
               "no pid": lambda: (profile / "lock").symlink_to("127.0.0.1:abc"),
               "a lock that is no link": lambda: (profile / "lock").write_text("x"),
               "a lock file that is a link": lambda: (profile / ".parentlock").symlink_to(self.top / "elsewhere")}
        if os.geteuid() != 0:   # root reads any file
            odd["an unreadable lock file"] = lambda: ((profile / ".parentlock").touch(), (profile / ".parentlock").chmod(0))
        for what, make in odd.items():
            with self.subTest(what=what):
                self.run_verb("wear", colors=DARK)
                make()
                try:
                    said = self.run_verb("wear", colors=LIGHT)
                finally:
                    for path in (profile / "lock", profile / ".parentlock"):
                        if not path.is_symlink() and path.exists():
                            path.chmod(0o600)
                        if path.is_symlink() or path.exists():
                            path.unlink()
                self.assertEqual((said["did"], said["open"], said["why"]), ("worn", False, ""))
                self.assertEqual(self.run_verb("wear", colors=DARK)["why"], "", "the record kept: the look is still ours")

    def test_a_color_that_is_none_changes_nothing(self):
        before = self.picture()
        for bad in ("", "red", "#12345", "#1234567", "#12345g", "#123456;}", "#123456\n"):
            with self.subTest(bad=bad):
                self.assertEqual(self.run_verb("wear", colors=(bad, *DARK[1:]))["did"], "refused")
                self.assertEqual(self.picture(), before)

    def test_a_look_edited_by_hand_is_the_person_s(self):
        (self.chrome / "userChrome.css").write_text(apps.MARK + "/* and mine */")
        before = self.picture()
        self.assertEqual(self.run_verb("wear", colors=LIGHT)["why"], "yours")
        self.assertEqual(self.picture(), before)
        self.run_verb("follow", "firefox", "off")
        self.assertTrue((self.chrome / "userChrome.css").exists())
        self.assertFalse((self.chrome / "userContent.css").exists())

    def test_its_row_off_stays_off_after_a_change_of_theme(self):
        self.run_verb("follow", "firefox", "off")
        self.assertFalse(self.chrome.exists())
        self.run_verb("wear", colors=LIGHT)
        self.assertFalse(self.chrome.exists())
        self.assertEqual(self.run_verb("follow", "firefox", "on")["did"], "on")
        self.assertTrue((self.chrome / "userChrome.css").exists())


class HandedBack(Case):
    """Condition 3: the undo removes the files made, and only while they are as they were made."""

    def setUp(self):
        super().setUp()
        self.native()
        self.run_verb("make")
        self.root_folder = self.home / ".mozilla/firefox"
        self.profile = self.root_folder / apps.PROFILE

    def test_one_the_app_never_opened_goes_whole(self):
        self.run_verb("wear", colors=LIGHT)   # the look changed since: still ours
        self.run_verb("off")
        self.assertFalse(self.root_folder.exists())
        self.assertEqual(self.kept()["profiles"], {})

    def test_one_in_use_keeps_everything_but_the_look_and_is_ours_again(self):
        (self.profile / ".parentlock").touch()
        (self.profile / "places.sqlite").write_text("a bookmark")
        prefs = apps.prefs_of((self.profile / "prefs.js").read_text())
        self.run_verb("off")
        self.assertFalse((self.profile / "chrome").exists())
        self.assertEqual((self.profile / "places.sqlite").read_text(), "a bookmark")
        del prefs[apps.LOCALE], prefs["intl.regional_prefs.use_os_locales"]   # the language handed back, the rest as made
        self.assertEqual(apps.prefs_of((self.profile / "prefs.js").read_text()), prefs)
        self.assertEqual(self.run_verb("make")["did"], "kept")
        self.assertEqual(self.run_verb("wear")["did"], "worn")
        self.assertTrue((self.profile / "chrome/userChrome.css").exists())

    def test_one_file_changed_and_nothing_is_removed_but_the_look(self):
        (self.profile / "prefs.js").write_text('user_pref("mine", 1);\n')
        self.run_verb("off")
        self.assertEqual((self.profile / "prefs.js").read_text(), 'user_pref("mine", 1);\n')
        self.assertTrue((self.root_folder / "profiles.ini").exists())


    def test_while_the_app_runs_nothing_is_removed_but_the_look(self):
        with subprocess.Popen([sys.executable, "-c", HOLDER, str(self.profile / ".parentlock")], stdout=subprocess.PIPE, text=True) as holder:
            holder.stdout.readline()
            self.run_verb("off")
            holder.kill()
        self.assertFalse((self.profile / "chrome").exists())
        self.assertTrue((self.profile / "prefs.js").exists())
        self.assertTrue((self.root_folder / "profiles.ini").exists())

    def test_off_after_the_app_is_removed_keeps_the_record_and_says_off(self):
        (self.root / "usr/lib/firefox/application.ini").unlink()
        self.assertEqual(self.run_verb("off"), {"did": "off", "why": ""})
        self.assertTrue((self.profile / "prefs.js").exists(), "nothing removed where the app's folders are not known")
        self.assertEqual(self.kept()["profiles"][str(self.profile)]["files"], {})

    def test_off_after_another_build_replaced_it_keeps_the_record_and_says_off(self):
        (self.root / "usr/lib/firefox/application.ini").unlink()
        self.install("snap/firefox/current")
        self.assertEqual(self.run_verb("off")["did"], "off")
        self.assertTrue((self.profile / "prefs.js").exists())

    def test_a_file_gone_while_they_are_read(self):
        ours = self.kept()["profiles"][str(self.profile)]
        with mock.patch.object(apps, "read_at", return_value=None):
            self.assertFalse(apps.Keeper._as_made(self.home, ".mozilla/firefox", ours))
        self.assertTrue(apps.Keeper._as_made(self.home, ".mozilla/firefox", ours))


class Language(Case):
    """The app speaks spark-shell's language: asked for in the seed, written again at a change while the app is closed,
    handed back by off."""
    USE_OS = "intl.regional_prefs.use_os_locales"

    def setUp(self):
        super().setUp()
        self.native()

    def prefs(self, profile):
        return apps.prefs_of((profile / "prefs.js").read_text())

    def test_the_seed_asks_for_each_language(self):
        for lang, asked in (("pt_BR", '"pt-BR"'), ("es", '"es-ES"'), ("en", '"en-US"'), ("auto", '""'), ("fr", '""')):
            for app, folder in (("firefox", ".mozilla/firefox"), ("thunderbird", ".thunderbird")):
                with self.subTest(lang=lang, app=app):
                    self.run_verb("make", app, lang=lang)
                    said = self.prefs(self.home / folder / apps.PROFILE)
                    self.assertEqual((said[apps.LOCALE], said[self.USE_OS]), (asked, "true"))
                    self.assertEqual(self.run_verb("off", app)["did"], "off")
                    self.assertFalse((self.home / folder).exists(), "never opened: it goes whole")

    def test_a_change_is_written_and_off_still_takes_a_profile_never_opened_whole(self):
        self.run_verb("make", lang="en")
        profile = self.home / ".mozilla/firefox" / apps.PROFILE
        self.assertEqual(self.run_verb("speak", lang="pt_BR"), {"did": "spoken", "why": "", "open": False})
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"pt-BR"')
        self.assertEqual(self.run_verb("speak", lang="pt_BR")["did"], "none", "the same again writes nothing")
        self.run_verb("off")
        self.assertFalse((self.home / ".mozilla/firefox").exists())

    def test_off_hands_back_the_language_of_one_in_use(self):
        self.run_verb("make", lang="es")
        profile = self.home / ".mozilla/firefox" / apps.PROFILE
        (profile / "places.sqlite").write_text("a bookmark")
        self.run_verb("off")
        said = self.prefs(profile)
        self.assertNotIn(apps.LOCALE, said)
        self.assertNotIn(self.USE_OS, said)
        self.assertIn(apps.STYLESHEETS, said)

    def test_a_profile_of_yours_follows_and_comes_back_byte_for_byte(self):
        profile = self.theirs(prefs='user_pref("a.b", 1);\nuser_pref("intl.locale.requested", "de");\n')
        before = (profile / "prefs.js").read_bytes()
        self.run_verb("speak", lang="pt_BR")
        self.assertEqual((profile / "prefs.js").read_bytes(), before, "never written until its row")
        self.run_verb("follow", "firefox", "on", lang="es")
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"es-ES"')
        self.run_verb("speak", lang="pt_BR")
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"pt-BR"')
        self.run_verb("follow", "firefox", "off")
        self.assertEqual(self.prefs(profile), {"a.b": "1", apps.LOCALE: '"de"'})

    def test_one_you_changed_in_the_app_is_yours(self):
        profile = self.theirs()
        self.run_verb("follow", "firefox", "on", lang="es")
        text = (profile / "prefs.js").read_text().replace('"es-ES"', '"fr"')
        (profile / "prefs.js").write_text(text)
        self.run_verb("speak", lang="pt_BR")
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"fr"')
        self.run_verb("off")
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"fr"')
        self.assertNotIn(self.USE_OS, self.prefs(profile), "the one still as written is handed back")

    def test_while_the_app_runs_nothing_is_written_and_the_next_one_does(self):
        self.run_verb("make", lang="en")
        profile = self.home / ".mozilla/firefox" / apps.PROFILE
        with subprocess.Popen([sys.executable, "-c", HOLDER, str(profile / ".parentlock")], stdout=subprocess.PIPE, text=True) as holder:
            holder.stdout.readline()
            self.assertEqual(self.run_verb("speak", lang="pt_BR"), {"did": "none", "why": "", "open": True})
            holder.kill()
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"en-US"')
        self.assertEqual(self.run_verb("speak", lang="pt_BR")["did"], "spoken")
        self.assertEqual(self.prefs(profile)[apps.LOCALE], '"pt-BR"')


class Data(unittest.TestCase):
    """The seed is data a person can read, and none of our files locks a setting or runs a script."""

    def test_the_seed(self):
        for app in ("firefox", "thunderbird"):
            seed = json.loads((REPO / f"template/default-apps/{app}.json").read_text())
            every = {**seed["look"], **seed["privacy"], **seed["requests_off"]}
            self.assertIs(every[apps.STYLESHEETS], True)
            self.assertIs(every["datareporting.healthreport.uploadEnabled"], False)
            self.assertFalse([p for p in every if "safebrowsing" in p or "OCSP" in p or "captive" in p
                              or p.startswith(("services.settings", "ui.systemUsesDarkTheme", "browser.theme."))])
            self.assertTrue(all(seed["kept"].values()))
            self.assertEqual(any("gmp" in p for p in every), app == "thunderbird")   # the browser's protected video plays

    def test_no_policy_and_no_autoconfig_among_our_files(self):
        listed = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, text=True).stdout.split("\n")
        self.assertFalse([f for f in listed if f.endswith(("policies.json", ".cfg", "autoconfig.js", "user.js"))])
        text = (REPO / "lib/default_apps.py").read_text()
        self.assertNotIn("lockPref", text)
        for file in (REPO / "template/default-apps").glob("*.css"):
            self.assertNotIn("about:blank", file.read_text())
            self.assertNotRegex(file.read_text(), r"@import|url\((?!\")|https?:")

    def test_thunderbird_s_own_pages_take_the_page_and_its_parts(self):
        """Each page Thunderbird draws with the window's tokens also gets the page ground, else a white page holds dark
        fields: account setup, add-ons and import too."""
        text = (REPO / "template/default-apps/thunderbird.userContent.css").read_text(encoding="ascii")
        pages = ("about:preferences", "about:addressbook", "about:accountsettings", "about:accountsetup", "about:addons", "about:import")
        blocks = {}
        for chunk in text.split("@-moz-document ")[1:]:
            head, _, body = chunk.partition("{")
            for page in re.findall(r'url-prefix\("([^"]+)"\)', head):
                blocks.setdefault(page, []).append(body)
        for page in pages:
            with self.subTest(page=page):
                every = "".join(blocks.get(page, []))
                self.assertIn("--in-content-page-background: var(--sp-bg)", every)
                self.assertIn("html, body { background-color: @BG@ !important; color: @FG@ !important; }", every)
                for role in ("--in-content-primary-button-background", "--in-content-primary-button-text-color", "--link-color",
                             "--in-content-accent-color", "--in-content-border-color", "--in-content-deemphasized-text"):
                    self.assertRegex(every, re.escape(role) + r": var\(--sp-(fg|soft|line|hi)\) !important")
        setup = "".join(blocks["about:accountsetup"])
        self.assertIn(".content-blocking-category.selected", setup)
        self.assertNotRegex(setup, r"#45a1ff|rgba\(")

    def test_the_open_apps_card_is_never_cut(self):
        """The card after a theme or language change: its title the names, cut past the card's 29 cells (bar
        notifications Metrics 360 px wide, 10 px a cell, 24 px each side: 31 cells, the title 2 fewer); its body wrapped,
        3 lines shown closed. The longest cases are two apps and one with the rest counted, in each language."""
        def said(code, msgid):
            if code == "en":
                return msgid
            text = (REPO / f"lang/{code}.po").read_text(encoding="utf-8")
            found = re.search(r'^msgid "%s"\nmsgstr "(.*)"$' % re.escape(msgid), text, re.M)
            self.assertIsNotNone(found, f"{code}: {msgid}")
            return found.group(1)
        for code in ("en", "es", "pt_BR"):
            with self.subTest(code=code):
                for title in (said(code, "%s and %s") % ("thunderbird", "mousepad"), said(code, "%s and %s more") % ("thunderbird", "3")):
                    self.assertLessEqual(len(title), 29, title)
                for body in (said(code, "new colors on its next start"), said(code, "new colors on their next start"),
                             said(code, "new language on its next start"), said(code, "new language on their next start")):
                    lines, line = [], ""
                    for word in body.split():
                        if line and len(line) + 1 + len(word) > 31:
                            lines.append(line); line = word
                        else:
                            line = f"{line} {word}".strip()
                    self.assertLessEqual(len(lines + [line]), 3, body)
        script = (REPO / "src/default_apps.sh").read_text()
        self.assertIn("notify_send --replaces x-spark-shell.apps", script)

    def test_the_account_hub_takes_the_palette_through_its_host(self):
        """Thunderbird 153 ESR and later set up an account in the account hub: a shadow tree under account-hub-container,
        which the window's stylesheet reaches only through that host (inherited tokens and color-scheme). Its roles are
        light-dark() pairs of the window's tokens and fixed grays (accountHub.css, accountHubForms.css)."""
        text = (REPO / "template/default-apps/thunderbird.userChrome.css").read_text(encoding="ascii")
        hub = text[text.index("/* 13. the account hub"):]
        rules = hub.split("*/", 1)[1]
        self.assertEqual(re.findall(r"^([^\s{][^{]*)\{", rules, re.M), ["account-hub-container "], "the host alone: no selector inside its tree")
        self.assertIn("color-scheme: @SCHEME@ !important;", rules)
        for token in ("--color-white", "--color-gray-05", "--color-gray-10", "--color-gray-30", "--color-gray-60", "--color-gray-70",
                      "--color-gray-80", "--color-gray-90", "--color-ink-10", "--color-text-base-dark", "--color-primary-pressed-light",
                      "--color-primary-default-dark", "--color-critical-pressed-light"):
            self.assertRegex(rules, re.escape(token) + r": [^;]*var\(--sp-[a-z0-9]+\)[^;]* !important;", token)
        for colors, scheme in ((DARK, "dark"), (LIGHT, "light"), (("#808080", "#000000", "#FFFFFF"), "light"), (("#5A5A5A", "#FFFFFF", "#000000"), "dark")):
            dress = apps.Dress("thunderbird", REPO / "template/default-apps", dict(zip(("bg", "fg", "accent"), colors)), "")
            chrome = next(v for k, v in dress.files().items() if k.endswith("userChrome.css"))
            self.assertIn(f"color-scheme: {scheme} !important;", chrome, colors)
            self.assertNotIn("@SCHEME@", chrome)

    def test_contrast_of_every_pair_on_every_bundled_palette(self):
        """Each text-on-fill pair the Thunderbird rules make, read from the templates, at 4.5:1 or more on every bundled
        palette (gallery/theme, gallery/core), dark and light; the success notice's edge, a line, at 3:1."""
        self.assertAlmostEqual(apps.contrast((0, 0, 0), (1, 1, 1)), 21.0)
        self.assertAlmostEqual(apps.contrast((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)), 1.0)
        steps = {"bg": 0, "surf": 5, "hover": 6, "line": 11, "hi": 12, "hi2": 20, "faint": 32, "dim": 50, "soft": 72, "fg": 100}
        content = (REPO / "template/default-apps/thunderbird.userContent.css").read_text(encoding="ascii")
        chrome = (REPO / "template/default-apps/thunderbird.userChrome.css").read_text(encoding="ascii")
        hub = chrome[chrome.index("account-hub-container {"):]

        def declared(text, token):
            found = re.findall(re.escape(token) + r": ([^;]+?) !important;", text)
            self.assertTrue(found, token)
            return found[-1]

        def share(value, dark):
            """A declared value -> the share of the text color in it, the rest the ground."""
            pair = re.fullmatch(r"light-dark\((.+), (var\(--sp-\w+\)|color-mix\(.+\))\)", value)
            if pair:
                return share(pair.group(2) if dark else pair.group(1), dark)
            step = re.fullmatch(r"var\(--sp-(\w+)\)", value)
            if step:
                return steps[step.group(1)]
            mixed = re.fullmatch(r"color-mix\(in srgb, var\(--sp-fg\) (\d+)%, var\(--sp-bg\)\)", value)
            self.assertIsNotNone(mixed, value)
            return int(mixed.group(1))

        page = [("--in-content-page-color", "--in-content-page-background"), ("--in-content-deemphasized-text", "--in-content-page-background")]
        page += [("--in-content-primary-button-text-color", f) for f in ("--in-content-primary-button-background",
                 "--in-content-primary-button-background-hover", "--in-content-primary-button-background-active")]
        page += [("--in-content-button-text-color", f) for f in ("--in-content-button-background", "--in-content-button-background-hover",
                 "--in-content-button-background-active")]
        page += [("--in-content-item-selected-text", "--in-content-item-selected")]
        # section 6's buttons in both templates: each text on its fill, at rest, under the pointer and pressed
        six = [("--button-text-color", f) for f in ("--button-background-color", "--button-hover-background-color",
               "--button-active-background-color")]
        six += [("--button-primary-text-color", f) for f in ("--button-primary-background-color",
                "--button-primary-hover-background-color", "--button-primary-active-background-color")]
        six += [("--button-text-color-primary", f) for f in ("--button-background-color-primary",
                "--button-background-color-primary-hover", "--button-background-color-primary-active")]
        six += [("--primary-button-color", f) for f in ("--primary-button-background", "--primary-button-background-hover",
                "--primary-button-background-active")]
        buttons = {name: css[css.index("/* 6. buttons"):css.index("/* 7. ")] for name, css in (("userChrome", chrome), ("userContent", content))}
        palettes = sorted(REPO.glob("gallery/theme/*.env")) + sorted(REPO.glob("gallery/core/*/palette.env"))
        self.assertGreaterEqual(len(palettes), 30)
        worst = {}
        for file in palettes:
            text = file.read_text(encoding="utf-8")
            bg, fg = (apps.rgb(re.search(rf"^THEME_{k}=(#[0-9A-Fa-f]{{6}})", text, re.M).group(1)) for k in ("BG", "FG"))
            dark = apps.luminance(bg) < 0.179

            def color(n):
                return tuple(f * n / 100 + b * (1 - n / 100) for f, b in zip(fg, bg))
            pairs = [(t, f, share(declared(content, t), dark), share(declared(content, f), dark), 4.5) for t, f in page]
            text_on = "--color-gray-05" if dark else "--color-gray-90"
            fills = ("--color-gray-90", "--color-gray-70", "--color-gray-80") if dark else ("--color-white", "--color-ink-10", "--color-gray-10")
            pairs += [(text_on, f, share(declared(hub, text_on), dark), share(declared(hub, f), dark), 4.5) for f in fills]
            pairs += [("ground", f, 0, share(declared(hub, f), dark), 4.5) for f in ("--color-primary-default", "--color-primary-hover", "--color-primary-pressed")]
            pairs += [(t, "hover", share(declared(hub, t), dark), steps["hover"], 4.5) for t in ("--color-primary-pressed-light",
                      "--color-primary-default-dark", "--color-critical-pressed-light", "--color-success-pressed-light", "--color-text-base-dark")]
            pairs += [(f"{t} ({name})", f, share(declared(css, t), dark), share(declared(css, f), dark), 4.5)
                      for name, css in buttons.items() for t, f in six]
            pairs += [("--color-success-default-light", "ground", share(declared(hub, "--color-success-default-light"), dark), 0, 3.0)]
            for text_token, fill, on, under, need in pairs:
                ratio = apps.contrast(color(on), color(under))
                key = f"{text_token} on {fill}"
                worst[key] = min(worst.get(key, (99, ""))[0], ratio), file.parent.name if file.name == "palette.env" else file.stem
                self.assertGreaterEqual(ratio, need, f"{key} on {file}: {ratio:.2f}")
        self.assertGreaterEqual(len(worst), 20)

    def test_each_app_s_look_in_a_dark_and_a_light_palette(self):
        for colors in (DARK, LIGHT):
            dress = apps.Dress("thunderbird", REPO / "template/default-apps", dict(zip(("bg", "fg", "accent"), colors)), "")
            texts = dress.files()
            content = texts[next(p for p in texts if p.endswith("userContent.css"))]
            self.assertNotRegex(content, "@[A-Z]+@")
            self.assertIn(f"html, body {{ background-color: {colors[0]} !important; color: {colors[1]} !important; }}", content)
            self.assertIn(f"border-color: {colors[2]} !important", content)


if __name__ == "__main__":
    unittest.main()
