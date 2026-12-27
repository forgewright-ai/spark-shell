#!/usr/bin/env python3
"""Named desktop bindings and concurrent open-or-focus, without a desktop."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))   # the helpers import each other by name
SPEC = importlib.util.spec_from_file_location("home", REPO / "lib/home.py")
home = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(home)


class HomeTest(unittest.TestCase):
    def test_default_and_configured_bindings_and_conflicts(self):
        template = (REPO / "template/.config/sway/config").read_text()
        rendered, pairs = home.bindings(template, {})
        keys = dict(pairs)
        self.assertEqual(keys["home.open"], "Super+space")
        self.assertEqual(keys["window.focus-mode"], "Super+Alt+space")
        self.assertNotIn("dialog chat", rendered)
        self.assertIn("desktop voice press", rendered)
        rendered, pairs = home.bindings(template, {"home.open": "Super+F3"})
        self.assertEqual(dict(pairs)["home.open"], "Super+F3")
        self.assertEqual(len([k for k, _ in pairs if k == "home.open"]), 1)   # the release binding is the same action, listed once
        self.assertIn("bindsym --no-repeat Mod4+F3 exec", rendered)
        self.assertIn("bindsym --release Mod4+F3 exec", rendered)   # a key the person chose moves both halves
        for config in ({"home.open": "Super+F3", "terminal.open": "Super+F3"}, {"missing": "F1"}, {"home.open": "F1;exec bad"}):
            with self.assertRaises(ValueError):
                home.bindings(template, config)
        self.assertEqual(home.chord("Super+Alt+Space"), home.chord("Alt+Mod4+space"))

    def test_a_key_of_yours_takes_it_from_a_default(self):
        # v0.176: a key your desktop-keys.json gives an action wins; the default on it yields, unbound and not in help
        template = (REPO / "template/.config/sway/config").read_text()
        rendered, pairs = home.bindings(template, {"desktop.desktop-pad-keys": "Super+Shift+f", "home.open": "Super+Return"})
        keys = dict(pairs)
        self.assertEqual(keys["desktop.desktop-pad-keys"], "Super+Shift+f")
        self.assertEqual(keys["home.open"], "Super+Return")
        self.assertNotIn("desktop.desktop-window-max", keys)
        self.assertNotIn("terminal.open", keys)
        binds = [line.strip() for line in rendered.splitlines() if line.strip().startswith("bindsym ")]
        self.assertIn("bindsym Mod4+Shift+f exec @REPO@/spark-shell desktop pad keys", binds)
        self.assertFalse([b for b in binds if b.endswith("desktop window toggle") or b == "bindsym Mod4+Return exec $term"])
        with tempfile.TemporaryDirectory() as d:   # help, from the template with your desktop-keys.json
            Path(d, "spark-shell").mkdir()
            Path(d, "spark-shell", "desktop-keys.json").write_text('{"desktop.desktop-pad-keys": "Super+Shift+f"}')
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}), mock.patch.object(home.compositor, "config_loaded", return_value=None):
                said = home.configured(str(REPO / "template/.config/sway/config"), str(Path(d, "no-sway-config")))
        self.assertEqual(said["desktop.desktop-pad-keys"], "Super+Shift+f")
        self.assertNotIn("desktop.desktop-window-max", said)

    def test_help_reads_the_keys_as_sway_binds_them_with_its_includes(self):
        # v0.176: help says what each action is bound to now; sway reads an include where it stands, the newest
        # binding of a key wins, unbindsym frees it, and a mode's keys are not the desktop's
        with tempfile.TemporaryDirectory() as d:
            main = Path(d, "config")
            Path(d, "config.d").mkdir()
            Path(d, "more").mkdir()
            main.write_text("set $mod Mod4\nset $term foot\n"
                            "# action: terminal.open\nbindsym $mod+Return exec $term\n"
                            "# action: window.close\nbindsym $mod+q kill\n"
                            "# action: default.workspace-prev\nbindsym --no-repeat $mod+Prior workspace prev\n"
                            "# action: default.workspace-next\nbindsym $mod+Next workspace next\n"
                            "# action: home.open\nbindsym $mod+space exec home\nbindsym --release $mod+space exec home up\n"
                            "include config.d/*\n"
                            "# action: layout.tabs\nbindsym $mod+w layout tabbed\n"
                            'mode "resize" {\n    # action: resize.finish\n    bindsym Return mode "default"\n}\n')
            Path(d, "config.d", "a").write_text("unbindsym Mod4+Return\nbindsym {\n    $mod+Alt+t exec   $term\n}\ninclude ../more/*\n")
            Path(d, "config.d", "b").write_text("bindsym Mod4+q exec firefox\nunbindsym --release $mod+space\n")
            Path(d, "more", "c").write_text("bindsym $mod+Page_Down exec mine\\\n  next\n")
            keys = home.bound(main.read_text(), str(main))
            self.assertEqual(keys["terminal.open"], "Super+Alt+t")   # rebound in config.d: found by its command
            self.assertNotIn("window.close", keys)                   # its key taken by another command
            self.assertEqual(keys["default.workspace-prev"], "Super+PageUp")
            self.assertNotIn("default.workspace-next", keys)         # Page_Down is Next to sway
            self.assertEqual(keys["home.open"], "Super+Space")       # a release unbound leaves the press
            self.assertEqual(keys["layout.tabs"], "Super+w")         # a line after the include
            self.assertNotIn("resize.finish", keys)
            rows = ["windows\topen a terminal\tterminal.open", "windows\tclose the window\twindow.close",
                    "workspaces\tprevious or next workspace\tdefault.workspace-prev default.workspace-next",
                    "windows\tsend the window\ta b c d\ttwice"]
            self.assertEqual(list(home.help_rows(rows, dict(keys, a="Super+Ctrl+Left", b="Super+Ctrl+Right", c="Super+Ctrl+Up", d="Super+Ctrl+Down"))),
                             ["windows\topen a terminal\tSuper+Alt+t", "windows\tclose the window\t",   # unbound: no key, help says so
                              "workspaces\tprevious or next workspace\tSuper+PageUp",
                              "windows\tsend the window\tSuper+Ctrl+arrow twice"])
        self.assertEqual(home.chips(["Super+Alt+Left", "Super+Right", "Super+Up", "Super+Down"]), ["Super+Alt+Left", "Super+Right Up Down"])
        # a run longer than the dialog's chip: a chip a key, each a row of its own
        self.assertEqual(home.chips(["Super+Shift+Right", "Super+Shift+Up", "Super+Shift+Down"]), ["Super+Shift+Right", "Super+Shift+Up", "Super+Shift+Down"])
        self.assertEqual(home.chips(["Super+%d" % (n % 10) for n in range(1, 11)]), ["Super+1..0"])

    def test_home_stays_inside_the_space_under_the_bar(self):
        # #234: sway holds a floating window to the screen, not to the area the bar leaves; home is brought inside
        def tree(win, area):
            return {"type": "root", "nodes": [{"type": "output", "nodes": [{"type": "workspace", "rect": area,
                    "floating_nodes": [{"id": 42, "app_id": "spark-dialog", "rect": win}]}]}]}
        rect = lambda x, y, w, h: {"x": x, "y": y, "width": w, "height": h}
        # 1280x720 with a 28 px bar: 720 rows asked, 692 there; centred, it covered the bar by 14 and ran 14 past
        self.assertEqual(home.fit(tree(rect(340, 14, 600, 720), rect(0, 28, 1280, 692)), 42),
                         "[con_id=42] resize set width 600 px height 692 px, move position center")
        # a narrow screen too
        self.assertEqual(home.fit(tree(rect(0, 28, 600, 600), rect(0, 28, 500, 900)), 42),
                         "[con_id=42] resize set width 500 px height 600 px, move position center")
        # it fits, inside: nothing; it fits but sits over the bar: moved, not resized
        self.assertIsNone(home.fit(tree(rect(660, 174, 600, 760), rect(0, 28, 1920, 1052)), 42))
        self.assertEqual(home.fit(tree(rect(660, 0, 600, 760), rect(0, 28, 1920, 1052)), 42),
                         "[con_id=42] resize set width 600 px height 760 px, move position center")
        # a title band: sway's rect stands under it, and the height it takes has it in, so home keeps its own (v0.168.1)
        banded = tree(rect(660, 0, 600, 731), rect(0, 28, 1920, 1052))
        banded["nodes"][0]["nodes"][0]["floating_nodes"][0]["deco_rect"] = rect(0, 0, 600, 29)
        self.assertEqual(home.fit(banded, 42), "[con_id=42] resize set width 600 px height 760 px, move position center")
        # nothing known, nothing done: no workspace, no rect, another window
        self.assertIsNone(home.fit({"nodes": [{"id": 42, "app_id": "spark-dialog"}]}, 42))
        self.assertIsNone(home.fit(tree(rect(0, 0, 600, 720), {}), 42))
        self.assertIsNone(home.fit(tree(rect(0, 0, 600, 720), rect(0, 28, 1280, 692)), 7))

    def test_parallel_launches_focus_one_existing_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {**os.environ, "HOME": tmp, "XDG_RUNTIME_DIR": tmp, "PATH": tmp + os.pathsep + os.environ["PATH"]}
            for name, body in {
                "swaymsg": '''import json, os, sys
from pathlib import Path
p = Path(os.environ["HOME"])
if "get_tree" in sys.argv:
    print((p / "tree").read_text() if (p / "tree").exists() else '{"nodes":[]}')
else:
    with (p / "focus").open("a") as f: f.write("focused\\n")
    print('[{"success":true}]')
''',
                "shell": '''import json, os, sys, time
from pathlib import Path
p = Path(os.environ["HOME"])
with (p / "launches").open("a") as f: f.write("started %s %s\\n" % (" ".join(sys.argv[1:]), os.environ.get("SPARK_DIALOG_WINDOW")))
time.sleep(.15)
(p / "draft").write_text("preserve this draft")
(p / "next-tree").write_text(json.dumps({"nodes":[{"app_id":"spark-dialog","id":42}]}))
(p / "next-tree").replace(p / "tree")
time.sleep(.2)
''',
            }.items():
                file = root / name
                file.write_text("#!" + sys.executable + "\n" + body)
                file.chmod(0o700)
            argv = [sys.executable, str(REPO / "lib/home.py"), "open", str(root / "shell")]
            children = [subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(4)]
            for child in children:
                _, error = child.communicate(timeout=10)
                self.assertEqual(child.returncode, 0, error.decode())
            # one launch, the shell's dialog asked for a window of its own, no terminal started
            self.assertEqual((root / "launches").read_text().splitlines(), ["started dialog own"])
            self.assertEqual((root / "draft").read_text(), "preserve this draft")
            self.assertGreaterEqual(len((root / "focus").read_text().splitlines()), 4)

    def test_a_dialog_that_opens_no_window_of_its_own_falls_back_to_the_terminal(self):
        # the dialog's own window first; where it cannot open one (the shell's dialog ends with a failure and no
        # window), the terminal's window holds home, with the same section; a dialog that ended well is no failure
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {**os.environ, "HOME": tmp, "XDG_RUNTIME_DIR": tmp, "PATH": tmp + os.pathsep + os.environ["PATH"]}
            for name, body in {
                "swaymsg": '''import os, sys
from pathlib import Path
p = Path(os.environ["HOME"])
if "get_tree" in sys.argv:
    print((p / "tree").read_text() if (p / "tree").exists() else '{"nodes":[]}')
else:
    print('[{"success":true}]')
''',
                "shell": '''import os, sys
from pathlib import Path
p = Path(os.environ["HOME"])
with (p / "launches").open("a") as f: f.write("own: %s %s\\n" % (" ".join(sys.argv[1:]), os.environ.get("SPARK_DIALOG_WINDOW")))
sys.exit(int((p / "own-exit").read_text()))
''',
                "foot": '''import json, os, sys, time
from pathlib import Path
p = Path(os.environ["HOME"])
with (p / "launches").open("a") as f: f.write("terminal: %s %s\\n" % (" ".join(sys.argv[1:]), os.environ.get("SPARK_DIALOG_WINDOW")))
(p / "next-tree").write_text(json.dumps({"nodes":[{"app_id":"spark-dialog","id":42}]}))   # whole: home.py polls it
(p / "next-tree").replace(p / "tree")
time.sleep(.5)
''',
            }.items():
                file = root / name
                file.write_text("#!" + sys.executable + "\n" + body)
                file.chmod(0o700)
            shell = str(root / "shell")
            argv = [sys.executable, str(REPO / "lib/home.py"), "open", shell]
            (root / "own-exit").write_text("1")
            done = subprocess.run(argv + ["clock"], env=env, capture_output=True, timeout=15)
            self.assertEqual(done.returncode, 0, done.stderr.decode())
            self.assertEqual((root / "launches").read_text().splitlines(),
                             ["own: dialog clock own",
                              "terminal: --config %s/.config/foot/dialog.ini --app-id spark-dialog -e %s dialog clock None" % (tmp, shell)])
            # it ended well with no window seen (opened and closed at once): no terminal after it
            (root / "launches").unlink()
            (root / "tree").unlink()
            (root / "own-exit").write_text("0")
            done = subprocess.run(argv, env=env, capture_output=True, timeout=15)
            self.assertEqual(done.returncode, 0, done.stderr.decode())
            self.assertEqual((root / "launches").read_text().splitlines(), ["own: dialog own"])

    def test_a_launch_that_never_maps_leaves_nothing_running(self):
        # the shell that runs the dialog ended alone left the dialog, and a window nobody opened
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {**os.environ, "HOME": tmp, "XDG_RUNTIME_DIR": tmp, "PATH": tmp + os.pathsep + os.environ["PATH"]}
            for name, body in {
                "swaymsg": "#!/bin/sh\necho '{\"nodes\":[]}'\n",
                "shell": "#!/bin/sh\nsleep 60 &\necho $! > \"$HOME/dialog\"\nwait\n",
            }.items():
                (root / name).write_text(body)
                (root / name).chmod(0o700)
            # ten seconds of its clock in a moment, once the dialog runs
            code = ("import sys, time, types, pathlib; sys.path.insert(0, %r); import home; began = time.monotonic(); up = pathlib.Path(%r)\n"
                    "home.time = types.SimpleNamespace(sleep=time.sleep, monotonic=lambda: time.monotonic() + (100 if up.exists() else 0))\n"
                    "home.main(['open', %r])\n" % (str(REPO / "lib"), str(root / "dialog"), str(root / "shell")))
            done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, timeout=30)
            self.assertIn("home did not map", done.stderr.decode())
            state = subprocess.run(["ps", "-o", "stat=", "-p", (root / "dialog").read_text().strip()], capture_output=True, text=True, errors="replace").stdout.strip()   # what ps says beside it is not read: once in 47 runs on a loaded Mac it was not text
            self.assertIn(state[:1], ("", "Z"))   # gone, or a husk nothing reaped

    @unittest.skipUnless(os.path.exists("/proc/self/cmdline"), "its program's words are read from /proc")
    def test_another_programs_window_under_homes_app_id_is_not_home(self):
        # a terminal's program, or a host it is on, takes any app id (foot's OSC 176)
        tree = lambda **window: {"type": "root", "nodes": [{"nodes": [{"id": 42, "app_id": "spark-dialog", **window}]}]}
        sleeper = subprocess.Popen(["sleep", "30"])
        own = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "--app-id", "spark-dialog"])
        try:
            # a child's words are still its parent's until its own program has started: on a busy machine that is
            # after Popen is back, and the words read then were this test's own (it failed 5 runs in 12 on a loaded VM)
            for child, word in ((sleeper, b"sleep\x0030"), (own, b"--app-id")):
                deadline = time.monotonic() + 10
                while word not in Path("/proc/%d/cmdline" % child.pid).read_bytes() and time.monotonic() < deadline:
                    time.sleep(.01)
            self.assertIsNone(home.home_id(tree(pid=sleeper.pid)))
            self.assertEqual(home.home_id(tree(pid=own.pid)), 42)
            self.assertEqual(home.home_id(tree()), 42)   # no pid said, as from a stand-in
            self.assertEqual(home.home_id(tree(pid=2 ** 30)), 42)   # its words cannot be read
        finally:
            for child in (sleeper, own):
                child.kill()
                child.wait()

    def test_home_back_from_the_pad_leaves_the_pad(self):
        tree = {"type": "root", "nodes": [{"type": "output", "nodes": [{"type": "workspace", "name": "__i3_scratch", "nodes": [], "floating_nodes": [
            {"type": "floating_con", "app_id": "spark-dialog", "id": 42, "marks": ["_spark-shell.min.float.42", "keep"],
             "rect": {"x": 0, "y": 0, "width": 10, "height": 10}}]}]}]}
        said = []

        def sway(*args):
            if args == ("-t", "get_tree"):
                return tree
            said.append(args[0])
            return [{"success": True}]

        kept = home.wm
        home.wm = sway
        try:
            self.assertTrue(home.focus_existing())
        finally:
            home.wm = kept
        self.assertEqual(said[0], "[con_id=42] unmark _spark-shell.min.float.42, focus")

    def test_a_section_asked_of_an_open_home_is_a_request_it_takes(self):
        # a bar block clicked while home is open: the section written for home to go to, the window focused,
        # no second launch; with no home open, the launch names the section and no request is left behind
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {**os.environ, "HOME": tmp, "XDG_RUNTIME_DIR": tmp, "PATH": tmp + os.pathsep + os.environ["PATH"]}
            for name, body in {
                "swaymsg": '''import os, sys
from pathlib import Path
p = Path(os.environ["HOME"])
if "get_tree" in sys.argv:
    print((p / "tree").read_text() if (p / "tree").exists() else '{"nodes":[]}')
else:
    with (p / "focus").open("a") as f: f.write("focused\\n")
    print('[{"success":true}]')
''',
                "shell": '''import json, os, sys, time
from pathlib import Path
p = Path(os.environ["HOME"])
with (p / "launches").open("a") as f: f.write(" ".join(sys.argv[1:]) + "\\n")
(p / "next-tree").write_text(json.dumps({"nodes":[{"app_id":"spark-dialog","id":42}]}))   # whole: home.py polls it
(p / "next-tree").replace(p / "tree")
time.sleep(.5)   # the dialog runs while its window is up: home.py reads the window before the exit
''',
            }.items():
                file = root / name
                file.write_text("#!" + sys.executable + "\n" + body)
                file.chmod(0o700)
            argv = [sys.executable, str(REPO / "lib/home.py"), "open", str(root / "shell")]
            goto = root / "spark-home.goto"
            done = subprocess.run(argv + ["notifications"], env=env, capture_output=True, timeout=10)
            self.assertEqual(done.returncode, 0, done.stderr.decode())
            self.assertTrue((root / "launches").read_text().rstrip().endswith("dialog notifications"))
            self.assertFalse(goto.exists(), "a new home takes its section from its argument")
            # an open home takes the request on its tick: 0. One that does not take it (A6's force quit proof): the
            # verb says so and fails, and leaves no request behind
            seen = []

            def take():
                for _ in range(100):
                    if goto.exists():
                        seen.append((goto.read_text(), goto.stat().st_mode & 0o777))
                        goto.unlink()
                        return
                    time.sleep(0.02)

            taker = threading.Thread(target=take)
            taker.start()
            done = subprocess.run(argv + ["bluetooth"], env=env, capture_output=True, timeout=10)
            taker.join()
            self.assertEqual(done.returncode, 0, done.stderr.decode())
            self.assertEqual(len((root / "launches").read_text().splitlines()), 1, "home open: no second launch")
            self.assertEqual(seen, [("bluetooth\n", 0o600)])
            done = subprocess.run(argv + ["bluetooth"], env=env, capture_output=True, timeout=10)
            self.assertNotEqual(done.returncode, 0, "a request home did not take is no success")
            self.assertIn(b"did not take the page asked for (bluetooth)", done.stderr)
            self.assertFalse(goto.exists(), "and it is not left for a later home")
            goto.write_text("bluetooth\n")
            for none in ([], [""]):   # Super+Space and the bar's sign ask for no section, an empty word among them
                done = subprocess.run(argv + none, env=env, capture_output=True, timeout=10)
                self.assertEqual(done.returncode, 0, done.stderr.decode())
                self.assertEqual(goto.read_text(), "bluetooth\n", "no section asked: no request written")
            for bad in ["../x", "Bt", "a b"]:
                done = subprocess.run(argv + [bad], env=env, capture_output=True, timeout=10)
                self.assertNotEqual(done.returncode, 0, bad)
            # a file handed to home (xdg-open on a picture): the open home is asked to view it, no second launch
            done = subprocess.run(argv + ["--file", "/srv/pictures/a b.png"], env=env, capture_output=True, timeout=10)
            self.assertEqual(done.returncode, 0, done.stderr.decode())
            self.assertEqual(len((root / "launches").read_text().splitlines()), 1, "home open: no second launch")
            self.assertEqual(goto.read_text(), "/srv/pictures/a b.png\n")
            for bad in ["pictures/a.png", "/a\nb.png", "/a\x1b.png", "/" + "x" * 4096]:
                done = subprocess.run(argv + ["--file", bad], env=env, capture_output=True, timeout=10)
                self.assertNotEqual(done.returncode, 0, repr(bad))
                self.assertEqual(goto.read_text(), "/srv/pictures/a b.png\n", "a bad path writes no request")
            # no home open: a new one starts on no section and takes the file from the request on its tick
            (root / "tree").unlink()
            done = subprocess.run(argv + ["--file", "/srv/c.png"], env=env, capture_output=True, timeout=10)
            self.assertEqual(done.returncode, 0, done.stderr.decode())
            self.assertTrue((root / "launches").read_text().splitlines()[-1].endswith("dialog"))
            self.assertEqual(goto.read_text(), "/srv/c.png\n")


if __name__ == "__main__":
    unittest.main()
