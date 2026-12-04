#!/usr/bin/env python3
"""The shell keeper must revalidate a session after asynchronous backoff."""
import os
from pathlib import Path
import socket
import signal
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]


class Keeper(unittest.TestCase):
    def exercise(self, remove):
        with tempfile.TemporaryDirectory(prefix='spark-bar-keeper-') as directory:
            root = Path(directory)
            with socket.socket(socket.AF_UNIX) as display:
                display.bind(str(root/'wayland-fixture'))
                bar = root/'bar'
                bar.write_text('#!/bin/sh\nprintf "start\\n" >> "$FIXTURE/count"\n'
                    '[ "$(wc -l < "$FIXTURE/count")" -gt 1 ] && exit 0\nexit 1\n')
                bar.chmod(0o700)
                sleep = root/'sleep'
                sleep.write_text('#!/bin/sh\nprintf "backoff\\n"\nread -r go\n')
                sleep.chmod(0o700)
                fallback = root/'fallback'
                fallback.write_text('#!/bin/sh\nprintf "fallback\\n" >> "$FIXTURE/count"\n')
                fallback.chmod(0o700)
                env = {**os.environ, 'FIXTURE': str(root), 'PATH': str(root) + ':' + os.defpath,
                       'XDG_RUNTIME_DIR': str(root), 'WAYLAND_DISPLAY': 'wayland-fixture', 'SPARK_SHELL': str(fallback)}
                keeper = subprocess.Popen(['sh', '-c', '. "$1"; exec sh -c "$SPARKBAR_KEEP" "$2"',
                    'fixture', str(REPO/'src/sparkbar.sh'), str(bar)], env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
                try:
                    import select
                    self.assertTrue(select.select([keeper.stdout], [], [], 5)[0], 'keeper never reached backoff')
                    self.assertEqual(keeper.stdout.readline(), 'backoff\n')
                    if remove:
                        (root/'wayland-fixture').unlink()
                    output, errors = keeper.communicate('continue\n', timeout=5)
                    self.assertEqual(keeper.returncode, 0, errors)
                    self.assertEqual(output, '')
                    self.assertEqual((root/'count').read_text().splitlines(), ['start'] if remove else ['start', 'start'])
                finally:
                    if keeper.poll() is None:
                        os.killpg(keeper.pid, signal.SIGKILL)
                    keeper.wait()
                    for stream in (keeper.stdin, keeper.stdout, keeper.stderr):
                        stream.close()

    def test_session_ending_during_backoff_never_launches_again(self):
        self.exercise(remove=True)

    def test_live_session_still_restarts_a_crashed_bar(self):
        self.exercise(remove=False)


if __name__ == '__main__':
    unittest.main()
