#!/usr/bin/env python3
"""Native Apps adapter contracts; GIO fixtures run on Linux, portable checks everywhere."""
import ctypes.util
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ADAPTER = Path(__file__).resolve().parents[1] / "lib/apps.py"
sys.path.insert(0, str(ADAPTER.parent))   # the helpers import each other by name
spec = importlib.util.spec_from_file_location("native_apps", ADAPTER)
apps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apps)


class Contracts(unittest.TestCase):
    def test_software_actions_need_a_unique_current_export_and_confirmation(self):
        from unittest.mock import patch, Mock
        app = "org.example.Writer"
        ident = app + ".desktop"
        ref = "app/" + app + "/x86_64/stable"
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, XDG_DATA_HOME=d), \
                patch.object(apps.shutil, "which", return_value="/mock"), patch.object(apps, "run") as run:
            root = Path(d) / "flatpak"
            deployment = root / ref / "commit"
            launcher = root / "exports/share/applications" / ident
            file = deployment / "export/share/applications" / ident
            file.parent.mkdir(parents=True)
            file.touch()
            launcher.parent.mkdir(parents=True)
            launcher.symlink_to(file)
            self.assertIsNone(apps.managed_flatpak(str(file), ident, app))
            run.return_value = (ref + "\torigin\n") * 2
            self.assertIsNone(apps.managed_flatpak(str(launcher), ident, app))
            run.side_effect = [ref + "\torigin", str(deployment)]
            target = apps.managed_flatpak(str(launcher), ident, app)
            self.assertEqual(target, {"ref": ref, "origin": "origin", "deployment": "commit"})
            desktop = Mock()
            data = {"id": ident, "action": "uninstall", "target": target}
            with patch.object(apps, "Desktop", return_value=desktop), patch("builtins.input") as answer, \
                    patch.object(apps.subprocess, "run") as command:
                desktop.details.return_value = {"manage": target}
                answer.return_value = ""
                apps.manage(data)
                command.assert_not_called()
                answer.return_value = app
                desktop.details.side_effect = [{"manage": target}, {"manage": None}]
                with self.assertRaises(ValueError):
                    apps.manage(data)
                command.assert_not_called()
                desktop.details.side_effect = None
                for action, verb in [("uninstall", "uninstall"), ("upgrade", "update")]:
                    apps.manage(dict(data, action=action))
                    command.assert_called_once_with(["flatpak", verb, "--user", ref], check=True)
                    command.reset_mock()

    def test_browser_and_mail_have_stable_names_and_network_first(self):
        for launcher, name, product in [
            ("firefox-esr", "Firefox ESR", "Firefox"),
            ("firefox", "Navegador Firefox", "Firefox"),
            ("firefox_firefox", "Firefox Web Browser", "Firefox"),
            ("org.mozilla.firefox", "Mozilla Firefox", "Firefox"),
            ("MozillaFirefox", "Firefox Web Browser", "Firefox"),
            ("thunderbird", "Cliente de e-mail Thunderbird", "Thunderbird"),
            ("org.mozilla.Thunderbird", "Mozilla Thunderbird", "Thunderbird"),
            ("net.thunderbird.Thunderbird", "Thunderbird Mail", "Thunderbird"),
            ("MozillaThunderbird", "Thunderbird E-Mail", "Thunderbird"),
            ("thunderbird_thunderbird", "Correio", "Thunderbird"),
        ]:
            with self.subTest(launcher=launcher):
                self.assertEqual(apps.menu_entry(launcher + ".desktop", name, ["Office", "Network", "Email"]),
                                 (product.lower(), ["Network", "Office", "Email"]))
                self.assertEqual(apps.menu_entry(launcher + ".desktop", name, []), (product.lower(), ["Network"]))
        for launcher in ("firefox-nightly", "thunderbird-helper", "my-firefox", "other"):
            self.assertEqual(apps.menu_entry(launcher + ".desktop", "Firefox ESR", ["Utility"]),
                             ("Firefox ESR", ["Utility"]))

    def test_first_pins_and_utilities(self):
        entries = [{"id": name + ".desktop"} for name in
                   ("org.xfce.mousepad", "mpv", "foot", "firefox-esr", "net.thunderbird.Thunderbird", "footclient")]
        self.assertEqual(apps.first_pins(entries, True, True),
                         ["firefox-esr", "net.thunderbird.Thunderbird", "foot", "org.xfce.mousepad", "mpv"])
        self.assertEqual(apps.first_pins(entries, False, False), ["foot", "org.xfce.mousepad", "mpv"])
        for name in ("foot", "mpv"):
            self.assertEqual(apps.menu_entry(name + ".desktop", "Localized", ["System"]), (name, ["Utility", "System"]))
        for launcher in ("org.xfce.mousepad", "mousepad"):
            self.assertEqual(apps.menu_entry(launcher + ".desktop", "Mousepad", ["System"]), ("mousepad", ["Utility", "System"]))
        self.assertNotIn("micro", apps.FIRST_APPS)

    def test_invalid_requests_are_data_errors(self):
        for data in ([], "text", 3, None):
            with self.assertRaises(ValueError):
                apps.request(data)

    def test_the_apps_hidden_by_default_are_the_trees_list(self):
        # purple line 94: distro/apps-hidden, an id and its reason a line; the adapter marks them for home
        self.assertEqual(apps.hidden_by_default(), {"footclient.desktop", "foot-server.desktop", "qv4l2.desktop", "qvidcap.desktop"})
        for line in apps.HIDDEN_LIST.read_text().splitlines():
            if line and not line.startswith("#"):
                self.assertTrue(len(line.split("\t")) == 2 and line.split("\t")[1].strip(), "each with its reason: %r" % line)
        self.assertEqual(apps.hidden_by_default(Path("/nonexistent")), set(), "no list: none hidden by it")

    def test_exact_window_identity_and_compositor_focus_order(self):
        one = {"id": 1, "app_id": "org.example.Editor", "name": "one"}
        two = {"id": 2, "app_id": "org.example.Editor", "name": "two"}
        wrong = {"id": 3, "app_id": "unrelated", "name": "org.example.Editor"}
        tree = {"nodes": [one, wrong], "floating_nodes": [two], "focus": [2, 3, 1]}
        record = {"id": "org.example.Editor.desktop", "wm_class": "Editor"}
        self.assertEqual([w["id"] for w in apps.matching(record, tree)], [2, 1])
        tree["focus"] = [1, 3, 2]
        self.assertEqual([w["id"] for w in apps.matching(record, tree)], [1, 2])
        tree["nodes"].append({"id": 4, "window_properties": {"class": "Editor"}})
        self.assertEqual(apps.matching(record, tree)[-1]["id"], 4)

    def test_home_on_top_of_the_workspace_orders_nothing(self):
        # Home is focused whenever it asks: with the app on two workspaces its
        # own window must not read as a third group's newest window.
        record = {"id":"org.example.Editor.desktop", "wm_class":""}
        here = {"id":2,"app_id":"org.example.Editor"}
        home = {"id":3,"app_id":"spark-dialog"}
        there = {"id":4,"app_id":"org.example.Editor"}
        tree = {"id":0,"focus":[10,11],"nodes":[
            {"id":10,"focus":[3,2],"nodes":[here],"floating_nodes":[home]},
            {"id":11,"focus":[4],"nodes":[there],"floating_nodes":[]}]}
        self.assertEqual(apps.most_recent(record, tree)["id"], 2)

    def test_a_large_compositor_tree_is_parsed_whole(self):
        tree = {"nodes": [{"id": n, "app_id": "x", "name": "w" * 400} for n in range(1000)]}
        text = json.dumps(tree)
        self.assertGreater(len(text), 131072)
        real_run, real_which = apps.subprocess.run, apps.shutil.which
        apps.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, text, "")
        apps.shutil.which = lambda name: "/bin/" + name
        os.environ["SWAYSOCK"] = "fixture"
        try:
            self.assertEqual(len(apps.window_tree()["nodes"]), 1000)
        finally:
            apps.subprocess.run, apps.shutil.which = real_run, real_which
            del os.environ["SWAYSOCK"]

    def test_ambiguous_cross_group_focus_is_never_guessed(self):
        record = {"id":"org.example.Editor.desktop", "wm_class":""}
        editor = {"id":1,"app_id":"org.example.Editor"}
        newer = {"id":2,"app_id":"org.example.Editor"}
        other = {"id":3,"app_id":"different"}
        tree = {"nodes":[{"id":10,"focus":[3,1],"nodes":[editor,other]}, newer],"focus":[10,2]}
        with self.assertRaisesRegex(RuntimeError, "cannot reliably order"):
            apps.most_recent(record, tree)
        tree["nodes"][0]["focus"] = [1,3]
        self.assertEqual(apps.most_recent(record,tree)["id"],1)


requires_gio = unittest.skipUnless(sys.platform.startswith("linux") and ctypes.util.find_library("gio-2.0"), "native GIO requires Linux")


@requires_gio
class DesktopEntries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="apps-native-test-")
        self.root = Path(self.tmp.name)
        self.user = self.root / "user/applications"
        self.system = self.root / "system/applications"
        self.user.mkdir(parents=True)
        self.system.mkdir(parents=True)
        self.env = {**os.environ, "HOME": str(self.root), "XDG_DATA_HOME": str(self.user.parent),
                    "XDG_DATA_DIRS": str(self.system.parent), "XDG_CONFIG_HOME": str(self.root / "config"),
                    "XDG_STATE_HOME": str(self.root / ".local/state")}
        for key in ("SWAYSOCK", "DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
            self.env.pop(key, None)

    def tearDown(self):
        self.tmp.cleanup()

    def desktop(self, name, body, user=True):
        file = (self.user if user else self.system) / name
        file.write_text("[Desktop Entry]\nType=Application\n" + body)
        return file

    def call(self, **data):
        result = subprocess.run([sys.executable, str(ADAPTER)], input=json.dumps(data), env=self.env,
                                capture_output=True, text=True, timeout=20, check=True)
        return json.loads(result.stdout)

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert draws the icons")
    def test_icons_are_drawn_at_the_size_asked_into_the_state_cache_and_nothing_else_is_read(self):
        # #230: a theme's drawing, a theme's PNG, a path; a name that climbs out of the themes, or names a file
        # that is no icon, gives none; nothing is drawn without a size asked
        hicolor = self.system.parent / "icons/hicolor"
        (hicolor / "scalable/apps").mkdir(parents=True)
        (hicolor / "48x48/apps").mkdir(parents=True)
        (hicolor / "16x16/apps").mkdir(parents=True)
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48"><rect width="48" height="48" fill="#3366cc"/></svg>'
        (hicolor / "scalable/apps/drawn-app.svg").write_text(svg)
        source = self.root / "source.svg"
        source.write_text(svg)
        subprocess.run(["rsvg-convert", "-w", "48", "-h", "48", "-o", str(hicolor / "48x48/apps/png-app.png"), str(source)], check=True)
        subprocess.run(["rsvg-convert", "-w", "16", "-h", "16", "-o", str(hicolor / "16x16/apps/png-app.png"), str(source)], check=True)
        (self.root / "secret.txt").write_text("not an icon")
        for name, icon in [("drawn", "drawn-app"), ("png", "png-app"), ("path", str(hicolor / "48x48/apps/png-app.png")),
                           ("climb", "../../../secret"), ("text", str(self.root / "secret.txt")), ("missing", "no-such-icon"), ("none", "")]:
            self.desktop("org.example.%s.desktop" % name, "Name=%s\nExec=/bin/true\nIcon=%s\n" % (name, icon))
        plain = {a["name"]: a for a in self.call(op="catalog")["apps"]}
        self.assertTrue(all("icon" not in a for a in plain.values()), "no size asked, nothing drawn")
        apps = {a["name"]: a for a in self.call(op="catalog", icon_px=18)["apps"]}
        cache = self.root / ".local/state/spark-shell/icons/18"
        for name in ("drawn", "png", "path"):
            icon = Path(apps[name]["icon"])
            self.assertEqual(icon.parent, cache, name)
            data = icon.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"), name)
            self.assertEqual(struct.unpack(">II", data[16:24]), (18, 18), name)
        for name in ("climb", "text", "missing", "none"):
            self.assertNotIn("icon", apps[name], name)
        self.assertEqual(stat.S_IMODE(cache.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(cache.parent.stat().st_mode), 0o700)
        # drawn once: the same file at the next read, untouched
        before = {n: Path(apps[n]["icon"]).stat().st_mtime_ns for n in ("drawn", "png")}
        again = {a["name"]: a for a in self.call(op="catalog", icon_px=18)["apps"]}
        self.assertEqual({n: Path(again[n]["icon"]).stat().st_mtime_ns for n in before}, before)
        self.assertEqual(sorted(p.name for p in cache.iterdir() if p.name.startswith(".")), [], "no temporary file left")
        for bad in (0, 7, 257, "18", True, 18.5):
            self.assertIn("error", self.call(op="catalog", icon_px=bad), bad)

    def test_precedence_hidden_nodisplay_tryexec_and_supplied_names(self):
        self.desktop("org.example.Editor.desktop", "Name=System Editor\nExec=/bin/true\n", False)
        self.desktop("org.example.Editor.desktop", "Name=User EDITOR\nExec=/bin/true\nCategories=Development;Utility;\n")
        self.desktop("hidden.desktop", "Name=Hidden\nExec=/bin/true\nHidden=true\n")
        self.desktop("nodisplay.desktop", "Name=Internal\nExec=/bin/true\nNoDisplay=true\n")
        self.desktop("missing.desktop", "Name=Missing\nExec=/bin/true\nTryExec=/this-does-not-exist/apps-test\n")
        catalog = self.call(op="catalog")["apps"]
        self.assertEqual([a["name"] for a in catalog], ["User EDITOR"], "the name as the entry writes it")
        self.assertEqual(catalog[0]["id"], "org.example.Editor.desktop")
        self.assertEqual(catalog[0]["categories"], ["Development", "Utility"])
        self.assertFalse(catalog[0]["focus"])

    def test_metadata_is_never_executed_and_paths_keep_spelling(self):
        sentinel = self.root / "not-executed"
        launcher = self.desktop("org.example.Untrusted.desktop", "Name=Untrusted\nComment=$(touch " + str(sentinel) + ")\nExec=/bin/touch " + str(sentinel) + "\n")
        self.call(op="catalog")
        details = self.call(op="details", id=launcher.name)
        self.assertEqual(details["id"], launcher.name)
        fields = dict(details["fields"])
        self.assertEqual(fields["launcher"], str(launcher))
        self.assertTrue(fields["access"].startswith("not declared"))
        self.assertEqual(details["version"], "unavailable")
        self.assertFalse(sentinel.exists())
        self.assertIn("error", self.call(op="details", id=str(launcher)))

    def test_short_roles_are_localized_and_comments_remain_available(self):
        self.desktop("editor.desktop", "Name=Editor\nGenericName=Text Editor\nGenericName[fr]=Editeur de texte\nComment=Write documents and edit source files\nExec=/bin/true\n")
        self.desktop("missing.desktop", "Name=Missing\nComment=A verbose comment without a generic name\nExec=/bin/true\n")
        self.env.update(LANG="C.UTF-8", LC_ALL="C.UTF-8", LANGUAGE="fr")
        entries = {a["id"]: a for a in self.call(op="catalog")["apps"]}
        self.assertEqual(entries["editor.desktop"]["generic_name"], "Editeur de texte")
        self.assertEqual(entries["editor.desktop"]["description"], "Write documents and edit source files")
        self.assertEqual(entries["missing.desktop"]["generic_name"], "")

    def test_web_names_keep_native_identity_and_full_name_for_search(self):
        self.desktop("firefox.desktop", "Name=Firefox\nName[fr]=Firefox court\nX-GNOME-FullName=Mozilla Firefox\nX-GNOME-FullName[fr]=Mozilla Firefox complet\nExec=/bin/true\n")
        self.desktop("thunderbird.desktop", "Name=Cliente de e-mail Thunderbird\nCategories=Office;Email;\nExec=/bin/true\n")
        self.desktop("mpv.desktop", "Name=mpv Media Player\nExec=/bin/true\n")
        self.env.update(LANG="C.UTF-8", LC_ALL="C.UTF-8", LANGUAGE="fr")
        entries = {a["id"]: a for a in self.call(op="catalog")["apps"]}
        self.assertEqual(entries["firefox.desktop"]["name"], "firefox")
        self.assertEqual(entries["firefox.desktop"]["display_name"], "Mozilla Firefox complet")
        self.assertEqual(entries["thunderbird.desktop"]["name"], "thunderbird")
        self.assertEqual(entries["thunderbird.desktop"]["display_name"], "Cliente de e-mail Thunderbird")
        self.assertEqual(entries["thunderbird.desktop"]["categories"], ["Network", "Office", "Email"])
        self.assertEqual(entries["mpv.desktop"]["name"], "mpv")

    def test_default_and_declared_new_window_use_gio_field_codes(self):
        output = self.root / "args.json"
        program = self.root / "record-arguments"
        program.write_text("#!/usr/bin/env python3\nimport json,sys\nfrom pathlib import Path\nPath(" + repr(str(output)) + ").write_text(json.dumps(sys.argv[1:]))\n")
        program.chmod(0o700)
        launcher = self.desktop("org.example.Launch.desktop", 'Name=Mixed CASE\nExec=' + str(program) + ' "literal argument" %c %k\nActions=new-window;\n\n[Desktop Action new-window]\nName=New window\nExec=' + str(program) + ' new-window\n')
        receipt = self.call(op="launch", id=launcher.name, mode="default")
        self.assertFalse(receipt["confirmed"])
        import time
        for _ in range(50):
            if output.exists(): break
            time.sleep(.02)
        self.assertEqual(json.loads(output.read_text()), ["literal argument", "Mixed CASE", str(launcher)])
        output.unlink()
        self.call(op="launch", id=launcher.name, mode="new")
        for _ in range(50):
            if output.exists(): break
            time.sleep(.02)
        self.assertEqual(json.loads(output.read_text()), ["new-window"])

    def test_missing_app_unsupported_mode_and_launch_failures_are_diagnostics(self):
        self.desktop("broken.desktop", "Name=Broken\nExec=/this-does-not-exist/apps-test\n")
        self.assertIn("error", self.call(op="launch", id="broken.desktop", mode="default"))
        self.assertIn("error", self.call(op="launch", id="broken.desktop", mode="new"))
        self.assertIn("error", self.call(op="launch", id="broken.desktop", mode="focus"))
        self.assertIn("error", self.call(op="details", id="gone.desktop"))
        self.assertEqual(self.call(op="catalog")["apps"], [], "GIO excludes an unavailable executable")



WATCHER = ADAPTER.parent / "launch_watch.py"
wspec = importlib.util.spec_from_file_location("launch_watch", WATCHER)
launch_watch = importlib.util.module_from_spec(wspec)
wspec.loader.exec_module(launch_watch)


requires_linux = unittest.skipUnless(sys.platform.startswith("linux"), "the pid tree is read from /proc, the subreaper is Linux's")


@requires_linux
class LaunchWatch(unittest.TestCase):
    """The card of a slow launch (purple's spec of 2026-12-13): each way it ends, with real programs that start
    slowly, fail, hand off or never map, and the window events as a list fed in."""

    @classmethod
    def setUpClass(cls):
        import ctypes
        ctypes.CDLL(None).prctl(launch_watch.PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)   # as the watcher makes itself

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="launch-watch-test-")
        self.root = Path(self.tmp.name)
        self.said, self.closed, self.feed, self.ended_at = [], [], [], None

    def tearDown(self):
        for p in getattr(self, "procs", []):
            try:
                os.killpg(p.pid, 9)
            except OSError:
                pass
        while True:
            try:
                if os.waitpid(-1, os.WNOHANG)[0] == 0:
                    break
            except ChildProcessError:
                break
        self.tmp.cleanup()

    def start(self, script):
        p = subprocess.Popen(["sh", "-c", script], start_new_session=True)
        self.procs = getattr(self, "procs", []) + [p]
        return p.pid

    def events(self, timeout):
        time.sleep(timeout)
        out, self.feed = [e for when, e in self.feed if when <= time.monotonic()], [(w, e) for w, e in self.feed if w > time.monotonic()]
        return out

    def watch(self, pid, ids=("org.example.Slow",), over=lambda: False, none_after=1.5, most=4, apart=()):
        w = launch_watch.Watch("slow", ids, pid, [7], lambda text, stay, body="": self.said.append((text + (" / " + body if body else ""), stay)),
                               lambda: self.closed.append(True), self.events, over, none_after=none_after, most=most, tick=0.1, apart=apart)
        return w.run()

    def window(self, after, **con):
        self.feed.append((time.monotonic() + after, {"change": "new", "container": {"id": 99, **con}}))

    def test_slow_then_its_window_closes_the_card(self):
        pid = self.start("sleep 30")
        self.window(0.5, app_id="org.example.Slow")
        self.assertEqual(self.watch(pid), "window")
        self.assertEqual((self.said, self.closed), ([("starting slow", True)], [True]))

    def test_a_window_already_there_or_of_another_app_is_not_its_window(self):
        pid = self.start("sleep 30")
        self.feed.append((0, {"change": "new", "container": {"id": 7, "app_id": "org.example.Slow"}}))
        self.window(0.2, app_id="org.example.Other")
        self.window(0.4, window_properties={"class": "org.example.Slow"})
        self.assertEqual(self.watch(pid), "window", "the X11 class counts, the window there before and another app do not")

    def test_an_early_failing_exit_says_its_status_and_stays_the_usual_time(self):
        self.assertEqual(self.watch(self.start("sleep 0.3; exit 3")), "failed")
        self.assertEqual(self.said[-1], ("slow ended (status 3) / before a window opened", False))
        self.assertEqual(self.closed, [])

    def test_a_launcher_that_hands_off_waits_for_its_child_s_window(self):
        pidfile = self.root / "child"
        pid = self.start("sleep 30 & echo $! > %s; exit 0" % pidfile)
        for _ in range(50):
            if pidfile.exists() and pidfile.read_text().strip():
                break
            time.sleep(0.02)
        child = int(pidfile.read_text())
        self.window(0.8, app_id="steamwebhelper", pid=child)   # another app id: its process descends from the launch
        self.assertEqual(self.watch(pid), "window")
        self.assertEqual(self.said, [("starting slow", True)], "the launcher's exit 0 said nothing")

    def test_never_maps_with_a_process_alive_says_still_starting_then_ends_at_the_most(self):
        self.assertEqual(self.watch(self.start("sleep 30")), "most")
        self.assertEqual(self.said, [("starting slow", True), ("slow is still starting", True)])
        self.assertEqual(self.closed, [True])

    def test_never_maps_with_nothing_alive_says_no_window_and_goes(self):
        self.assertEqual(self.watch(0), "none")   # no pid known: a New window action, a D-Bus activated app
        self.assertEqual(self.said[-1], ("slow opened no window / in 2 minutes", False))

    def test_a_clean_exit_with_nothing_left_closes_the_card(self):
        self.assertEqual(self.watch(self.start("exit 0")), "done")
        self.assertEqual((self.said, self.closed), ([("starting slow", True)], [True]))

    def test_the_watcher_s_own_event_reader_is_no_process_of_the_launch(self):
        """The real watcher has a child of its own for the whole watch, the compositor's event reader: a clean exit
        with only that one left still closes the card, and a process the launch left still holds it."""
        reader = self.start("sleep 30")
        self.assertEqual(self.watch(self.start("exit 0"), apart=[reader]), "done")
        self.assertEqual((self.said, self.closed), ([("starting slow", True)], [True]))
        self.said, self.closed = [], []
        self.assertEqual(self.watch(self.start("sleep 30 & exit 0"), apart=[reader]), "most")
        self.assertEqual(self.said, [("starting slow", True), ("slow is still starting", True)])

    def test_the_session_ending_ends_the_watch(self):
        ends = time.monotonic() + 0.5
        self.assertEqual(self.watch(self.start("sleep 30"), over=lambda: time.monotonic() > ends), "over")
        self.assertEqual(self.closed, [True])

    def test_one_watcher_an_app_and_nothing_left_in_the_runtime_folder(self):
        run = self.root / "run"
        run.mkdir(mode=0o700)
        old = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = str(run)
        try:
            first = launch_watch.lock_for("org.example.Slow")
            self.assertIsNotNone(first)
            self.assertIsNone(launch_watch.lock_for("org.example.Slow"), "a second launch leaves the card to the first")
            self.assertIsNotNone(launch_watch.lock_for("org.example.Other"))
        finally:
            if old is None:
                del os.environ["XDG_RUNTIME_DIR"]
            else:
                os.environ["XDG_RUNTIME_DIR"] = old
        os.unlink(first[1])
        os.close(first[0])
        self.assertEqual(len(list(run.iterdir())), 1, "its lock gone with it: only the other's is there")

    def test_the_event_stream_is_read_whole_across_its_writes(self):
        fake = self.root / "swaymsg"
        fake.write_text('#!/bin/sh\nprintf \'{"change":"new","container":{"id":1}}\\n{"change":"fo\'\nsleep 0.2\nprintf \'cus","container":{"id":2}}\\n\'\n')
        fake.chmod(0o755)
        events = launch_watch.Events([str(fake)])
        got = []
        for _ in range(20):
            got += events.poll(0.1)
            if events.ended:
                break
        events.close()
        self.assertEqual([e["container"]["id"] for e in got], [1, 2])
        self.assertTrue(events.ended, "the stream's end is seen: the session went")

    def test_the_session_is_over_when_nobody_listens_on_its_socket(self):
        import socket
        run = self.root / "wl"
        run.mkdir()
        env = {"XDG_RUNTIME_DIR": str(run), "WAYLAND_DISPLAY": "wayland-9"}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            self.assertTrue(launch_watch.session_over(), "no socket file")
            s = socket.socket(socket.AF_UNIX)
            s.bind(str(run / "wayland-9"))
            s.listen(4)
            self.assertFalse(launch_watch.session_over(), "one listens")
            s.close()
            self.assertTrue(launch_watch.session_over(), "the file a dead compositor left: refused")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
