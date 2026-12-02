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
    def test_scan_selection_preserves_case_and_refuses_a_case_only_guess(self):
        script = '''. "$WIFI_REPO/src/devices.sh"
. "$WIFI_REPO/src/undo.sh"
panel_section_ok() { :; }
wifi_scan() { printf 'Cafe\t4\t0\ncafe\t4\t1\n'; }
panel_lower() { printf %s "$1" | tr A-Z a-z; }
panel_rows() { printf '-\tCafe\tconnect Cafe\n-\tcafe\tconnect cafe\n'; }
panel_gate wifi connect "$1"
'''
        for name, expected in (("Cafe", 0), ("cafe", 0), ("CAFE", 1)):
            out = subprocess.run(["sh", "-c", script, "test", name], env={**os.environ, "WIFI_REPO": str(REPO)},
                                 capture_output=True, text=True, timeout=5)
            self.assertEqual(out.returncode, expected, out.stderr + out.stdout)
            if expected == 0:
                self.assertEqual(out.stdout.strip(), name)

    def test_ssid_connection_never_resolves_a_saved_profile_display_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = root / "nmcli"
            native.write_text("#!" + sys.executable + "\n" + '''import os,sys
from pathlib import Path
r=Path(os.environ["WIFI_FIXTURE"]); a=sys.argv[1:]
if a == ["dev","wifi","connect","cafe","ifname","wlan0","hidden","no"]:
    (r/"joined").touch()
elif a == ["-t","-e","yes","-f","IN-USE,SSID","dev","wifi","list"]:
    print("*:Office" if (r/"changed").exists() else "*:cafe")
else:
    (r/"unexpected").write_text(str(a)); raise SystemExit(1)
''')
            native.chmod(0o700)
            env = dict(os.environ, PATH=temp+":"+os.environ["PATH"], WIFI_FIXTURE=temp, WIFI_REPO=str(REPO))
            script = '''. "$WIFI_REPO/src/devices.sh"
wifi_tool() { echo nmcli; }
wifi_if() { echo wlan0; }
scrub_text() { cat; }
panel_forget() { :; }
wifi_connect cafe
'''
            def call():
                return subprocess.run(["sh", "-c", script], env=env, text=True, capture_output=True, timeout=5)
            success = call()
            self.assertEqual(success.returncode, 0, success.stderr+success.stdout)
            self.assertTrue((root/"joined").exists())
            self.assertFalse((root/"unexpected").exists())
            (root/"changed").touch()
            unconfirmed = call()
            self.assertNotEqual(unconfirmed.returncode, 0)
            self.assertIn("could not be confirmed", unconfirmed.stdout)


if __name__ == "__main__":
    unittest.main()
