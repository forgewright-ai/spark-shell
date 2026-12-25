#!/usr/bin/env python3
"""A root step from its row (src/system.sh system_step, lib/step_root.sh): its terminal window says what it installs
and starts before sudo asks the password, closes by itself when the step ends well and stays open with the error when
not; a refused password and a window closed leave nothing half done and nothing said as done. Every case runs against
stand-ins in a scratch home and a scratch root: no real package, service, network file or sudo."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))

# system_step on its own: the desktop answers, and the window it would open is a file the case runs itself
STEP = '''REPO=$1; shift
. "$REPO/src/core.sh"; . "$REPO/src/lang.sh"; . "$REPO/src/system.sh"
wm_up() { :; }
term_run_bare() { printf 'foot %s' "$1"; }
win_exec() { printf '%s\\n' "${1#foot sh }" > "$HOME/window"; }
system_step "$@"
'''
# sudo: -v asks (the password, as the window shows it), refused when the case says so; -n runs what it is given
SUDO = '''#!/bin/sh
if [ "$1" = -v ]; then echo '[sudo] password:'; [ ! -e "$HOME/refuse" ] || exit 1; exit 0; fi
[ "$1" = -n ] && shift
echo "$*" >> "$HOME/sudo.log"
exec "$@"
'''


def stub(folder, name, text):
    (folder / name).write_text(text)
    (folder / name).chmod(0o755)


class Home:
    """A scratch home with stand-ins first on PATH."""

    def __init__(self, case):
        self.root = Path(tempfile.mkdtemp(prefix="steps."))
        case.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.bins = self.root / "bin"
        self.bins.mkdir()
        (self.root / "native").mkdir()
        stub(self.bins, "sudo", SUDO)
        self.env = {**os.environ, "PATH": f"{self.bins}:{os.environ['PATH']}", "HOME": str(self.root),
                    "XDG_STATE_HOME": str(self.root / "state"), "XDG_CONFIG_HOME": str(self.root / "config"),
                    "SPARK_SHELL_ROOT": str(self.root / "native"), "SPARK_LANG": "en", "SPARK_SHELL_NO_APPLY": "1"}
        for name in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY"):
            self.env.pop(name, None)

    def plan(self, *lines):
        path = self.root / "plan"
        path.write_text("".join(f"{k}\t{v}\n" for k, v in lines))
        return path

    def open(self, step, plan):
        """system_step STEP PLAN -> its line; the window's script is kept to run"""
        run = subprocess.run(["sh", "-c", STEP, "step", str(REPO), step, str(plan)], env=self.env,
                             capture_output=True, text=True, timeout=30)
        return run

    def window(self, stdin="\n", hangup_after=None):
        """the window's script run as foot runs it; HANGUP_AFTER seconds on, the window is closed (a hangup to its group)"""
        script = (self.root / "window").read_text().strip()
        p = subprocess.Popen(["sh", script], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, start_new_session=True)
        if hangup_after is None:
            out, _ = p.communicate(stdin, timeout=60)
            return p.returncode, out
        time.sleep(hangup_after)
        os.killpg(p.pid, signal.SIGHUP)
        out, _ = p.communicate(timeout=10)
        return p.returncode, out

    def failed(self, step):
        return (self.root / "state/spark-shell/system" / f"step.{step}.failed").exists()


class SharedPath(unittest.TestCase):
    def setUp(self):
        self.h = Home(self)
        # the root half, as sudo runs it: a stand-in step_root.sh that says what it was given, then does as the case says
        self.half = self.h.root / "half"
        self.h.env["STEP_HALF"] = str(self.half)
        stub(self.h.bins, "sh", '#!/bin/sh\ncase $1 in */lib/step_root.sh) shift; exec /bin/sh "$STEP_HALF" "$@" ;; esac\nexec /bin/sh "$@"\n')

    def test_words_before_the_password_and_closes_by_itself_on_success(self):
        self.half.write_text('echo "root half $*"\necho @installing network-manager\n')
        run = self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("say", "installs network-manager"),
                                              ("arg", "apt"), ("arg", "network-manager")))
        self.assertEqual((run.returncode, run.stdout.strip()), (0, "opened a terminal: set up wi-fi"), run.stderr)
        code, out = self.h.window(stdin="")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertLess(lines.index("installs network-manager"), lines.index("[sudo] password:"), out)
        self.assertIn("root half wifi apt network-manager", lines)
        self.assertIn("installing network-manager", lines)   # a key said in words, never as @installing
        self.assertNotIn("press Enter to close", out)
        self.assertFalse(self.h.failed("wifi"))

    def test_a_failure_stays_open_with_its_error_and_is_kept_for_the_page(self):
        self.half.write_text('echo "E: unable to locate package"\nexit 100\n')
        self.h.open("printing", self.h.plan(("say", "set up printing"), ("arg", "apt")))
        code, out = self.h.window()
        self.assertNotEqual(code, 0)
        self.assertIn("E: unable to locate package", out)
        self.assertIn("the step stopped there: what it did before stays", out)
        self.assertTrue(out.rstrip().endswith("press Enter to close"), out)
        self.assertTrue(self.h.failed("printing"))

    def test_sudo_refused_changes_nothing_and_says_nothing_done(self):
        (self.h.root / "refuse").touch()
        self.half.write_text('echo ran > "$HOME/ran"\n')
        self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("arg", "apt")))
        code, out = self.h.window()
        self.assertNotEqual(code, 0)
        self.assertIn("sudo refused: nothing was changed", out)
        self.assertFalse((self.h.root / "ran").exists())
        self.assertFalse((self.h.root / "sudo.log").exists())
        self.assertFalse(self.h.failed("wifi"))   # nothing tried: the row stays the step

    def test_a_window_closed_mid_step_cuts_nothing_in_half(self):
        # the root half ignores the hangup, as lib/step_root.sh's first line does, and ends its work
        trap = (REPO / "lib/step_root.sh").read_text().split("\n")
        self.assertIn("trap '' HUP INT QUIT TERM", trap[:12])
        self.half.write_text("trap '' HUP INT QUIT TERM\necho first > \"$HOME/work\"\nsleep 2\necho second >> \"$HOME/work\"\n")
        self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("arg", "apt")))
        self.h.window(hangup_after=1)
        for _ in range(50):
            if (self.h.root / "work").exists() and "second" in (self.h.root / "work").read_text():
                break
            time.sleep(0.1)
        self.assertEqual((self.h.root / "work").read_text().split(), ["first", "second"])
        self.assertFalse(self.h.failed("wifi"))   # nothing said as done or failed: the page reads the machine

    def test_only_literal_steps_and_plain_words_reach_root(self):
        self.half.write_text("echo ran\n")
        run = self.h.open("anything", self.h.plan(("say", "x"), ("arg", "apt")))
        self.assertNotEqual(run.returncode, 0)
        for bad in ("a b", "-x", "a;b", "$(id)", ""):
            run = self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("arg", bad)))
            self.assertEqual((run.returncode, run.stdout.strip()), (1, "could not open a terminal"), bad)
        self.assertFalse((self.h.root / "window").exists())

    def test_the_root_half_refuses_what_it_does_not_take(self):
        for args in (["wifi", "a b"], ["nothing"], []):
            run = subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), *args], env=self.h.env,
                                 capture_output=True, text=True, timeout=10)
            self.assertEqual((run.returncode, run.stdout.strip()), (2, "@bad-argument"), args)


if __name__ == "__main__":
    unittest.main()
