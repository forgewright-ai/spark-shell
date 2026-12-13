#!/usr/bin/env python3
"""The memory guard's keeper (src/memory.sh, MEMORY_KEEP), run as memory_run runs it, with a stand-in guard: a guard
that ends by itself is started again, its pid in the pid file; a stop on purpose (the pid file gone first) and an end
the guard chose stay ends; five ends within a minute of a start are given up, and the keeper says so."""
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
# the stand-in: each start is counted; what it does then is the line of $FIXTURE/plan for that start, the last line again after it
GUARD = '''#!/bin/sh
echo start >> "$FIXTURE/starts"
n=$(wc -l < "$FIXTURE/starts"); act=$(sed -n "${n}p" "$FIXTURE/plan"); [ -n "$act" ] || act=$(tail -n 1 "$FIXTURE/plan")
case $act in
    crash) kill -9 $$ ;;
    stay) exec sleep 60 ;;
    *) exit "$act" ;;
esac
'''


class Keeper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="spark-guard-keeper-")
        self.root = Path(self.tmp.name)
        self.pid, self.starts = self.root / "guard.pid", self.root / "starts"
        guard = self.root / "spark-guard"
        guard.write_text(GUARD)
        guard.chmod(0o700)
        nap = self.root / "sleep"   # the keeper's second between two starts, not waited out here; the guard's own sleep is the system's
        nap.write_text('#!/bin/sh\n[ "$1" = 1 ] || exec /bin/sleep "$@"\n')
        nap.chmod(0o700)
        self.keeper = None

    def tearDown(self):
        if self.keeper is not None and self.keeper.poll() is None:
            os.killpg(self.keeper.pid, signal.SIGKILL)
        if self.keeper is not None:
            self.keeper.wait()
            for stream in (self.keeper.stdout, self.keeper.stderr):
                stream.close()
        self.tmp.cleanup()

    def keep(self, *plan):
        (self.root / "plan").write_text("\n".join(plan) + "\n")
        env = {**os.environ, "FIXTURE": str(self.root), "PATH": str(self.root) + ":" + os.defpath, "XDG_STATE_HOME": str(self.root / "state")}
        self.keeper = subprocess.Popen(["sh", "-c", '. "$1"; exec sh -c "$MEMORY_KEEP" "$2" "$3"', "fixture", str(REPO / "src/memory.sh"),
                                        str(self.pid), str(self.root / "spark-guard")], env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)

    def started(self):
        return len(self.starts.read_text().splitlines()) if self.starts.exists() else 0

    def until(self, read, what, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if read():
                return
            time.sleep(0.05)
        self.fail("waited %d s for %s (%d starts)" % (seconds, what, self.started()))

    def guard(self):
        """The pid the pid file names, when that process lives."""
        try:
            pid = int(self.pid.read_text())
            os.kill(pid, 0)
            return pid
        except (OSError, ValueError):
            return None

    def test_a_guard_that_crashes_is_started_again_and_the_pid_file_names_the_new_one(self):
        self.keep("crash", "stay")
        self.until(lambda: self.started() == 2 and self.guard(), "the second guard, named by the pid file")
        self.assertIsNone(self.keeper.poll(), "the keeper ended with a guard running")

    def test_a_stop_on_purpose_is_not_started_again(self):
        self.keep("stay")
        self.until(lambda: self.started() == 1 and self.guard(), "the guard, named by the pid file")
        pid = self.guard()
        self.pid.unlink()   # memory_stop: the file first, then the guard
        os.kill(pid, signal.SIGTERM)
        self.assertEqual(self.keeper.wait(timeout=10), 0)
        self.assertEqual(self.started(), 1)
        self.assertEqual(self.keeper.stdout.read(), "")

    def test_an_end_the_guard_chose_is_not_a_crash(self):
        for code in ("0", "2"):
            with self.subTest(code=code):
                self.setUp()
                self.keep(code)
                self.keeper.wait(timeout=10)
                self.assertEqual(self.started(), 1)
                self.assertEqual(self.keeper.stdout.read(), "")
                self.tearDown()

    def test_five_ends_within_a_minute_are_given_up_and_said(self):
        self.keep("crash")
        self.assertEqual(self.keeper.wait(timeout=20), 0)
        self.assertEqual(self.started(), 5)
        self.assertEqual(self.keeper.stdout.read(), "gone\n")
        self.assertFalse(self.pid.exists(), "a pid file left names a guard that does not run")
        self.assertEqual(self.keeper.stderr.read().count("started again"), 4)


if __name__ == "__main__":
    unittest.main()
