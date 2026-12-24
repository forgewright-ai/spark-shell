#!/usr/bin/env python3
"""File and folder opening uses the native host, with roots and real exit status."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]


class OpenPath(unittest.TestCase):
    def test_native_dispatch_and_failure_stay_within_approved_roots(self):
        for platform in ("Darwin", "Linux"):
            with self.subTest(platform=platform), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                allowed = root / "approved"
                allowed.mkdir()
                note = allowed / "notes with spaces.md"
                note.write_text("hello\n")
                folder = allowed / "project files"
                folder.mkdir()
                hidden = allowed / ".hidden"
                hidden.mkdir()
                outside = root / "outside"
                outside.mkdir()
                link = allowed / "linked"
                link.symlink_to(outside)
                bin_dir = root / "bin"
                bin_dir.mkdir()
                (bin_dir / "uname").write_text("#!/bin/sh\necho " + platform + "\n")
                (bin_dir / "xdg-mime").write_text("#!/bin/sh\necho files.desktop\n")
                opener = "#!" + sys.executable + "\n" + '''import json, os, sys
from pathlib import Path
r=Path(os.environ["OPEN_TEST_ROOT"])
with (r/"calls").open("a") as f: f.write(json.dumps([Path(sys.argv[0]).name,*sys.argv[1:]])+"\\n")
sys.exit(1 if (r/"fail").exists() else 0)
'''
                for name in ("open", "xdg-open"):
                    (bin_dir / name).write_text(opener)
                for path in bin_dir.iterdir():
                    path.chmod(0o755)
                (root / "os-release").write_text("ID=fixture\n")
                env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"],
                       "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
                       "SPARK_OS_RELEASE": str(root / "os-release"), "OPEN_TEST_ROOT": str(root),
                       "WAYLAND_DISPLAY": "fixture", "SWAYSOCK": ""}
                def rpc(tool, path):
                    messages = [
                        {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion":"2025-06-18", "clientInfo":{"name":"test","version":"0"}, "capabilities": {"roots": {}}}},
                        {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": allowed.as_uri()}]}},
                        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": tool, "arguments": {"path": str(path)}}},
                    ]
                    out = subprocess.run([str(REPO / "spark-shell"), "provide", "files"],
                                         input="\n".join(map(json.dumps, messages)) + "\n", text=True,
                                         capture_output=True, env=env, timeout=15)
                    self.assertEqual(out.returncode, 0, out.stderr)
                    return next(json.loads(line)["result"] for line in out.stdout.splitlines() if json.loads(line).get("id") == 7)
                for tool, path in [("files_open", note), ("files_browse", folder)]:
                    result = rpc(tool, path)
                    self.assertFalse(result.get("isError"), result)
                    self.assertEqual(result["structuredContent"]["receipt"], "opening requested for " + path.name)
                calls = [json.loads(line) for line in (root / "calls").read_text().splitlines()]
                self.assertEqual(calls, [["open" if platform == "Darwin" else "xdg-open", str(p)] for p in (note, folder)])
                (root / "fail").touch()
                result = rpc("files_open", note)
                self.assertTrue(result["isError"])
                self.assertIn("nothing on this machine opens that kind of file", result["content"][0]["text"])
                before = (root / "calls").read_text()
                for path in (outside, hidden, link):
                    result = rpc("files_browse", path)
                    self.assertTrue(result["isError"], result)
                self.assertEqual((root / "calls").read_text(), before)


class OpenLink(unittest.TestCase):
    def run_url(self, bin_dir, platform="Linux"):
        env = {**os.environ, "PATH": str(bin_dir), "XDG_RUNTIME_DIR": str(bin_dir.parent)}
        return subprocess.run([sys.executable, "-I", str(REPO / "lib/launch.py"), platform, "--url", "https://example.org/a?b=c"],
                              capture_output=True, text=True, env=env, timeout=15)

    def test_a_link_nothing_opens_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            got = self.run_url(bin_dir)   # no xdg-open at all
            self.assertEqual((got.returncode, got.stderr.strip()), (1, "nothing on this machine opens links"))
            opener = bin_dir / "xdg-open"
            opener.write_text("#!/bin/sh\nexit 3\n")   # xdg-open's own word for no app that takes it
            opener.chmod(0o755)
            got = self.run_url(bin_dir)
            self.assertEqual((got.returncode, got.stderr.strip()), (1, "nothing on this machine opens links"))

    def test_a_link_opened_is_one_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            for name in ("xdg-open", "open"):
                (bin_dir / name).write_text('#!/bin/sh\nprintf "%s|%s\\n" "$0" "$*" >> "${0%/*}/calls"\n')
                (bin_dir / name).chmod(0o755)
            for platform in ("Linux", "Darwin"):
                got = self.run_url(bin_dir, platform)
                self.assertEqual((got.returncode, got.stderr), (0, ""))
            calls = (bin_dir / "calls").read_text().splitlines()
            self.assertEqual([c.split("|")[0].rsplit("/", 1)[1] for c in calls], ["xdg-open", "open"])
            self.assertTrue(all(c.endswith("|https://example.org/a?b=c") for c in calls), calls)


class OpenerThatStays(unittest.TestCase):
    """On sway xdg-open lives as long as the app it started: with a default app that is taken as opened quickly."""

    def bin_dir(self, tmp, mime):
        bin_dir = Path(tmp) / "bin"
        bin_dir.mkdir()
        (bin_dir / "xdg-open").write_text('#!/bin/sh\necho $$ > "${0%/*}/pid"\nexec /bin/sleep 20\n')
        if mime is not None:
            (bin_dir / "xdg-mime").write_text("#!/bin/sh\n" + mime)
        for path in bin_dir.iterdir():
            path.chmod(0o755)
        return bin_dir

    def launch(self, bin_dir, *args):
        env = {**os.environ, "PATH": str(bin_dir), "XDG_RUNTIME_DIR": str(bin_dir.parent)}
        try:
            return subprocess.run([sys.executable, "-I", str(REPO / "lib/launch.py"), "Linux", *args],
                                  capture_output=True, text=True, env=env, timeout=15)
        finally:
            pid = bin_dir / "pid"
            if pid.exists():
                try:
                    os.kill(int(pid.read_text()), 9)
                except (ProcessLookupError, ValueError):
                    pass

    def timed(self, bin_dir, *args):
        start = time.monotonic()
        got = self.launch(bin_dir, *args)
        return got, time.monotonic() - start

    def test_a_link_with_a_default_app_is_opened_in_half_a_second(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = self.bin_dir(tmp, '[ "$1 $2 $3" = "query default x-scheme-handler/https" ] && echo browser.desktop\n')
            got, took = self.timed(bin_dir, "--url", "https://example.org/")
            self.assertEqual((got.returncode, got.stderr), (0, ""))
            self.assertLess(took, 2.0, "a still running opener with a default app waited the long time")

    def test_a_file_with_a_default_app_is_opened_in_half_a_second(self):
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp).resolve() / "a note.md"
            note.write_text("hello\n")
            bin_dir = self.bin_dir(tmp, 'case "$2 $3" in "filetype "*) echo "text/markdown; charset=utf-8" ;;\n'
                                        '"default text/markdown") echo editor.desktop ;; esac\n')
            got, took = self.timed(bin_dir, str(note))
            self.assertEqual(got.returncode, 0, got.stderr)
            self.assertEqual(json.loads(got.stdout)["receipt"], "opening requested for a note.md")
            self.assertLess(took, 2.0, "a still running opener with a default app waited the long time")

    def test_no_default_app_waits_longer_and_a_running_opener_is_still_opened(self):
        for mime in ("exit 0\n", None):   # xdg-mime names no app; xdg-mime is missing
            with self.subTest(mime=mime), tempfile.TemporaryDirectory() as tmp:
                got, took = self.timed(self.bin_dir(tmp, mime), "--url", "https://example.org/")
                self.assertEqual((got.returncode, got.stderr), (0, ""))
                self.assertGreaterEqual(took, 2.5, "with no default named, xdg-open's own fallbacks get the long time")

    def test_no_default_app_and_a_failing_opener_say_nothing_opens(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            (bin_dir / "xdg-mime").write_text("#!/bin/sh\nexit 0\n")
            (bin_dir / "xdg-open").write_text("#!/bin/sh\nexit 3\n")
            for path in bin_dir.iterdir():
                path.chmod(0o755)
            got = self.launch(bin_dir, "--url", "mailto:")
            self.assertEqual((got.returncode, got.stderr.strip()), (1, "nothing on this machine opens links"))


if __name__ == "__main__":
    unittest.main()
