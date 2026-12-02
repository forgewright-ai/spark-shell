#!/usr/bin/env python3
"""The iwd terminal helper keeps native output private and cancels its child."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]


class WifiPrompt(unittest.TestCase):
    def fixture(self, program):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        command = root / "iwctl"
        command.write_text("#!" + sys.executable + "\n" + program)
        command.chmod(0o700)
        env = {**os.environ, "PATH": str(root) + ":" + os.environ["PATH"],
               "WIFI_TEST_ROOT": str(root)}
        return root, env

    def test_native_failure_never_echoes_a_secret(self):
        _, env = self.fixture("print('synthetic-password: rejected'); raise SystemExit(1)\n")
        run = subprocess.run([sys.executable, str(REPO / "lib/wifi.py"), "wlan0", "cafe"],
                             input="synthetic-password\n", text=True, capture_output=True, env=env, timeout=5)
        self.assertEqual(run.returncode, 1)
        self.assertNotIn("synthetic-password", run.stdout + run.stderr)
        self.assertIn("iwd did not confirm", run.stderr)

    def test_cancel_stops_and_reaps_the_prompt_process(self):
        root, env = self.fixture("import os,time\nfrom pathlib import Path\nPath(os.environ['WIFI_TEST_ROOT'], 'pid').write_text(str(os.getpid()))\ntime.sleep(60)\n")
        child = subprocess.Popen([sys.executable, str(REPO / "lib/wifi.py"), "wlan0", "cafe"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        try:
            child.stdin.write(b"synthetic-password\n")
            child.stdin.close()
            for _ in range(100):
                if (root / "pid").exists():
                    break
                time.sleep(0.01)
            native_pid = int((root / "pid").read_text())
            child.send_signal(signal.SIGTERM)
            self.assertEqual(child.wait(timeout=5), 130)
            with self.assertRaises(ProcessLookupError):
                os.kill(native_pid, 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()

    def test_unsupported_password_never_starts_iwctl(self):
        root, env = self.fixture("from pathlib import Path\nimport os\nPath(os.environ['WIFI_TEST_ROOT'], 'started').touch()\n")
        for password in (b"x" * 64, b"first\nsecond\n", b"\n", b"short", b"caf\xc3\xa9-password"):
            run = subprocess.run([sys.executable, str(REPO / "lib/wifi.py"), "wlan0", "cafe"],
                                 input=password, capture_output=True, env=env, timeout=5)
            self.assertEqual(run.returncode, 1)
        self.assertFalse((root / "started").exists())


class WifiProfiles(unittest.TestCase):
    def test_selection_requires_current_native_identity_even_when_names_are_exact(self):
        selected = 'wifi:' + 'a' * 64
        stale = 'wifi:' + 'b' * 64
        script = ''' . "$WIFI_REPO/src/devices.sh"
. "$WIFI_REPO/src/undo.sh"
panel_section_ok() { :; }
wifi_profile_selected() { printf '{"id":"%s","kind":"profile","name":"Cafe"}\\n' "$WIFI_SELECTED"; }
panel_gate wifi connect "$1"
'''
        for name, expected in (("Cafe", 1), ("cafe", 1), ("CAFE", 1), (selected, 0), (stale, 1)):
            out = subprocess.run(["sh", "-c", script, "test", name],
                                 env={**os.environ, "WIFI_REPO": str(REPO), "WIFI_SELECTED": selected},
                                 capture_output=True, text=True, timeout=5)
            self.assertEqual(out.returncode, expected, out.stderr + out.stdout)
            if expected == 0:
                self.assertEqual(out.stdout.strip(), selected)

    def test_connection_keeps_exact_profile_and_access_point_targets(self):
        script = '''. "$WIFI_REPO/src/devices.sh"
wifi_profile_act() { printf '%s\\n' "$@"; }
wifi_connect "$1"
'''
        profile = 'wifi:' + 'a' * 64
        point = 'wifi-ap:' + 'b' * 32 + ':' + 'c' * 64
        for target, operation in ((profile, 'connect'), (point, 'join'), ('Cafe', None), ('cafe', None), ('CAFE', None)):
            out = subprocess.run(['sh', '-c', script, 'test', target],
                                 env={**os.environ, 'WIFI_REPO': str(REPO)},
                                 capture_output=True, text=True, timeout=5)
            if operation:
                self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
                self.assertEqual(out.stdout.splitlines()[:2], [operation, target])
            else:
                self.assertEqual(out.returncode, 1)
                self.assertIn('select an exact native', out.stdout)


if __name__ == "__main__":
    unittest.main()
