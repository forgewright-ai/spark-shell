#!/usr/bin/env python3
"""The keepers of the bar, the pad and the clipboard: when a kept program ends, is the session over?

Over means nobody listens on the compositor's socket: the file is gone, or a connection to it is refused (a compositor
that crashed or was killed leaves the file). Then the keeper stops, starting nothing again. A compositor that is there
counts as alive however slow, and its program is started again: a bar a keeper gave up on stays gone until the next login.
"""
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
KEEPERS = {   # name: (the module that holds it, its variable, whether the program is the keeper's $0 or its words)
    "bar": ("sparkbar.sh", "SPARKBAR_KEEP", True),
    "pad": ("winpad.sh", "WINPAD_KEEP", True),
    "clipboard": ("clipboard.sh", "CLIPBOARD_KEEP", False),
}


class Keeper(unittest.TestCase):
    def session(self, root, state):
        """the compositor's socket in STATE: live (it listens), slow (it listens and takes no connection), dead (its file
        left behind, nobody listening), gone (no file). -> what must stay open while the keeper runs"""
        path = str(root / "wayland-fixture")
        if state == "gone":
            return None
        display = socket.socket(socket.AF_UNIX)
        display.bind(path)
        if state == "dead":
            display.close()   # the file stays, as after a crash
            return None
        display.listen(64)    # live and slow alike: it listens; nothing here ever takes a connection. A queue with room, as a
                              # compositor's has: BSD refuses a connection to a full one, where Linux lets it wait
        return display

    def exercise(self, name, state, remove_at_backoff=False):
        """-> (the program's starts and the bar's fallback, in order; whether the keeper reached its backoff)"""
        module, variable, as_program = KEEPERS[name]
        with tempfile.TemporaryDirectory(prefix="spark-keeper-") as directory:
            root = Path(directory)
            display = self.session(root, state)
            program = root / "program"
            program.write_text('#!/bin/sh\nprintf "start\\n" >> "$FIXTURE/count"\n'
                               '[ "$(wc -l < "$FIXTURE/count")" -gt 1 ] && exit 0\nexit 1\n')
            sleep = root / "sleep"
            sleep.write_text('#!/bin/sh\nprintf "backoff\\n"\nread -r go\n')
            fallback = root / "fallback"
            fallback.write_text('#!/bin/sh\nprintf "fallback\\n" >> "$FIXTURE/count"\n')
            for script in (program, sleep, fallback):
                script.chmod(0o700)
            env = {**os.environ, "FIXTURE": str(root), "PATH": str(root) + ":" + os.environ.get("PATH", os.defpath),
                   "XDG_RUNTIME_DIR": str(root), "WAYLAND_DISPLAY": "wayland-fixture", "SPARK_SHELL": str(fallback)}
            start = 'exec sh -c "$%s" "$3"' % variable if as_program else 'exec sh -c "$%s" keeper "$3"' % variable
            keeper = subprocess.Popen(["sh", "-c", '. "$1" 2>/dev/null; . "$2" 2>/dev/null; ' + start, "fixture",
                                       str(REPO / "src/compositor.sh"), str(REPO / "src" / module), str(program)], env=env,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
            backoff = False
            try:
                if select.select([keeper.stdout], [], [], 8)[0] and keeper.stdout.readline() == "backoff\n":
                    backoff = True
                    if remove_at_backoff:
                        (root / "wayland-fixture").unlink()
                    keeper.stdin.write("continue\n")
                    keeper.stdin.flush()
                    for _ in range(80):   # the second start, where the session lives
                        if remove_at_backoff or len(self.starts(root)) > 1 or keeper.poll() is not None:
                            break
                        time.sleep(0.1)
                    if not as_program and keeper.poll() is None:   # the clipboard's keeper never reads its program's status: ended here
                        time.sleep(0.5 if remove_at_backoff else 0)
                        os.killpg(keeper.pid, signal.SIGKILL)
                keeper.wait(timeout=8)
                return self.starts(root), backoff
            finally:
                if keeper.poll() is None:
                    os.killpg(keeper.pid, signal.SIGKILL)
                keeper.wait()
                for stream in (keeper.stdin, keeper.stdout, keeper.stderr):
                    stream.close()
                if display is not None:
                    display.close()

    @staticmethod
    def starts(root):
        count = root / "count"
        return count.read_text().splitlines() if count.exists() else []

    def test_a_live_session_gets_its_program_back(self):
        for name in KEEPERS:
            with self.subTest(keeper=name):
                starts, backoff = self.exercise(name, "live")
                self.assertTrue(backoff, "the keeper never reached its backoff")
                self.assertEqual(starts[:2], ["start", "start"])

    def test_a_compositor_that_is_there_and_takes_no_connection_still_gets_its_program_back(self):
        for name in KEEPERS:
            with self.subTest(keeper=name):
                starts, backoff = self.exercise(name, "slow")
                self.assertTrue(backoff, "a compositor that is there was taken for gone")
                self.assertEqual(starts[:2], ["start", "start"])

    def test_a_socket_file_a_dead_compositor_left_ends_the_keeper_with_nothing_started_again(self):
        for name in KEEPERS:
            with self.subTest(keeper=name):
                starts, backoff = self.exercise(name, "dead")
                self.assertFalse(backoff, "the keeper waited to start its program again with nobody listening")
                self.assertEqual(starts, ["start"], "no second start, and no fallback for the bar")

    def test_no_socket_file_ends_the_keeper_with_nothing_started_again(self):
        for name in KEEPERS:
            with self.subTest(keeper=name):
                starts, backoff = self.exercise(name, "gone")
                self.assertFalse(backoff)
                self.assertEqual(starts, ["start"])

    def test_the_bars_session_ending_during_its_backoff_never_launches_again(self):
        starts, backoff = self.exercise("bar", "live", remove_at_backoff=True)
        self.assertTrue(backoff)
        self.assertEqual(starts, ["start"])


if __name__ == "__main__":
    unittest.main()
