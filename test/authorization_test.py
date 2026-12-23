#!/usr/bin/env python3
"""The terminal consent host refuses malformed callers and requests before any prompt."""
import io
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import authorization
import mcp_input


class NoPrompt(Exception):
    pass


def no_tty(*_args, **_kwargs):
    raise NoPrompt("the terminal prompt opened")


class Requests(unittest.TestCase):
    def test_malformed_requests_never_reach_the_prompt(self):
        for section, request in (("fire wall", {"name": "fire wall_status", "arguments": {}}),
                                 ("firewall", ["firewall_status"]),
                                 ("firewall", {"name": "firewall_status", "arguments": {}, "extra": 1}),
                                 ("firewall", {"name": "vpn_connect", "arguments": {}}),
                                 ("firewall", {"name": "firewall_status", "arguments": ["port"]})):
            with self.subTest(request=request), patch("builtins.open", no_tty), \
                    self.assertRaisesRegex(ValueError, "invalid native request"):
                authorization.human_call(section, request)

    def test_credential_fields_never_reach_the_prompt(self):
        for key in ("Password", "api_token", "privateKey", "client_secret", "credentials"):
            with self.subTest(key=key), patch("builtins.open", no_tty), \
                    self.assertRaisesRegex(ValueError, "use native secure input"):
                authorization.human_call("vpn", {"name": "vpn_import", "arguments": {key: "x"}})
        for arguments in ({"psk": "x"}, {"passphrase": "x"}, {"wps_pin": "1"}, {"Code": "1"},
                          {"options": {"password": "x"}}, {"rules": [{"port": 22}, {"more": [{"auth_token": "x"}]}]}):
            with self.subTest(arguments=arguments), patch("builtins.open", no_tty), \
                    self.assertRaisesRegex(ValueError, "use native secure input"):
                authorization.human_call("wifi", {"name": "wifi_connect", "arguments": arguments})

    def test_plain_nested_arguments_still_reach_the_prompt(self):
        with patch("builtins.open", no_tty), self.assertRaises(NoPrompt):
            authorization.human_call("firewall", {"name": "firewall_apply", "arguments": {
                "inbound": [{"port": 22, "protocol": "tcp", "interface": "eth0"}], "target": "t", "receipt": "a" * 64}})

    def test_oversized_input_is_refused_before_parsing(self):
        request = json.dumps({"name": "firewall_status", "arguments": {}}).encode()
        stdin = type("Stdin", (), {"buffer": io.BytesIO(request + b" " * authorization.LIMIT)})()
        out = io.StringIO()
        with patch.object(sys, "argv", ["authorization.py", "call", "firewall"]), patch.object(sys, "stdin", stdin), \
                patch("signal.signal"), patch("signal.pthread_sigmask"), patch("sys.stdout", out), \
                patch.object(authorization, "human_call", side_effect=AssertionError("parsed oversized input")):
            self.assertEqual(authorization.main(), 1)
        self.assertEqual(json.loads(out.getvalue())["structuredContent"]["status"], "failed")


class Answers(unittest.TestCase):
    def test_only_a_line_typed_after_the_prompt_answers_it(self):
        script = '''import fcntl, json, os, select, sys, termios, tty
sys.path.insert(0, sys.argv[1])
import authorization
terminal = int(sys.argv[2])
os.setsid(); fcntl.ioctl(terminal, termios.TIOCSCTTY, 0)
if sys.argv[3] == "raw":
    tty.setraw(terminal)
authorization._native_call = lambda section, request: {"isError": False}
print("ready", flush=True)
select.select([terminal], [], [], 5)
print(json.dumps(authorization.human_call("storage", {"name": "storage_mount", "arguments": {"name": "fs:exact"}})))
'''
        for mode in ("line", "raw"):
            with self.subTest(mode=mode):
                master, slave = os.openpty()
                child = subprocess.Popen([sys.executable, "-I", "-c", script, str(REPO / "lib"), str(slave), mode],
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         pass_fds=(slave,), text=True)
                os.close(slave)
                try:
                    self.assertEqual(child.stdout.readline(), "ready\n")
                    os.write(master, b"yes\n")   # typed before any prompt
                    shown, deadline = b"", time.monotonic() + 10
                    while child.poll() is None and time.monotonic() < deadline:
                        if select.select([master], [], [], .05)[0]:
                            try:
                                shown += os.read(master, 4096)
                            except OSError:
                                break
                            if b"Type yes: " in shown:
                                shown = b""
                                os.write(master, b"no\n")
                    out, err = child.communicate(timeout=10)
                    self.assertTrue(json.loads(out)["isError"], out + err)
                finally:
                    os.close(master)
                    if child.poll() is None:
                        child.kill()
                        child.wait()


class Lifetime(unittest.TestCase):
    def test_only_a_read_only_pipe_is_a_host_lifetime_channel(self):
        import os
        import tempfile
        with tempfile.TemporaryFile() as stream:
            fd = os.dup2(stream.fileno(), 40)
            self.addCleanup(os.close, fd)
            with patch.dict(os.environ, SPARK_SHELL_LIFETIME_FD=str(fd)), \
                    self.assertRaisesRegex(ValueError, "invalid native host lifetime channel"):
                mcp_input.watch_lifetime()


class Callers(unittest.TestCase):
    def test_malformed_caller_identities_are_refused(self):
        for value in ("12", "12:3:4", "x:5", "١٢:5", "12:-5"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid native caller identity"):
                with authorization.owner_lifetime(value):
                    pass

    def test_unmonitorable_callers_are_refused(self):
        for value in ("1:5", "2147483648:5", "12:" + "1" * 21):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "monitoring is unavailable"):
                with authorization.owner_lifetime(value):
                    pass

    @unittest.skipUnless(sys.platform == "linux", "caller identities are read from Linux procfs")
    def test_init_is_never_recorded_as_a_caller(self):
        done = subprocess.run([sys.executable, str(REPO / "lib/authorization.py"), "owner", "1"],
                              capture_output=True, text=True, timeout=10)
        self.assertEqual((done.returncode, done.stdout), (1, ""))


if __name__ == "__main__":
    unittest.main()
