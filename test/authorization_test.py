#!/usr/bin/env python3
"""The terminal consent host refuses malformed callers and requests before any prompt."""
import io
import json
from pathlib import Path
import subprocess
import sys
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

    def test_oversized_input_is_refused_before_parsing(self):
        request = json.dumps({"name": "firewall_status", "arguments": {}}).encode()
        stdin = type("Stdin", (), {"buffer": io.BytesIO(request + b" " * authorization.LIMIT)})()
        out = io.StringIO()
        with patch.object(sys, "argv", ["authorization.py", "call", "firewall"]), patch.object(sys, "stdin", stdin), \
                patch("signal.signal"), patch("signal.pthread_sigmask"), patch("sys.stdout", out), \
                patch.object(authorization, "human_call", side_effect=AssertionError("parsed oversized input")):
            self.assertEqual(authorization.main(), 1)
        self.assertEqual(json.loads(out.getvalue())["structuredContent"]["status"], "failed")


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
