#!/usr/bin/env python3
"""File and folder opening uses the native host, with roots and real exit status."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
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
                (bin_dir / "files").write_text("#!/bin/sh\n")   # the set app is here: its entry and its program
                apps = root / "data" / "applications"
                apps.mkdir(parents=True)
                (apps / "files.desktop").write_text("[Desktop Entry]\nType=Application\nExec=files %f\n")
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
                       "XDG_DATA_HOME": str(root / "data"), "XDG_DATA_DIRS": str(root / "none"),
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
                self.assertIn("nothing on this computer opens that kind of file", result["content"][0]["text"])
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
        env = {**os.environ, "PATH": str(bin_dir), "XDG_RUNTIME_DIR": str(bin_dir.parent), "WAYLAND_DISPLAY": "fixture",
               "XDG_DATA_HOME": str(bin_dir.parent / "data"), "XDG_DATA_DIRS": str(bin_dir.parent / "none")}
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
            (Path(tmp) / "data" / "applications").mkdir(parents=True)
            (Path(tmp) / "data" / "applications" / "editor.desktop").write_text("[Desktop Entry]\nExec=sleep %f\n")
            (bin_dir / "sleep").symlink_to("/bin/sleep")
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


ELF = b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 56
WIN = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 56
DEB = b"!<arch>\ndebian-binary   1700000000  0     0     100644  4         `\n2.0\n"
RPM = b"\xed\xab\xee\xdb\x03\x00\x00\x00"


class Fixture(unittest.TestCase):
    """A bin of stand-ins, launch.py run in it, and what it did."""

    def world(self, tmp, types=None, defaults=None, apps=None, tools=("xdg-mime", "file")):
        """A bin with a logging xdg-open (and open, a browser, a viewer, wine), an xdg-mime that reads TYPES (an ending
        -> its type, "" for none) and DEFAULTS (a type -> its .desktop id), and the entries in APPS (id -> program)."""
        root = Path(tmp).resolve()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        log = '#!/bin/sh\nprintf "%s|%s\\n" "${0##*/}" "$*" >> "' + str(root / "calls") + '"\n'
        for name in ("xdg-open", "open", "browser", "viewer", "wine"):
            (bin_dir / name).write_text(log)
        if "xdg-mime" in tools:
            table = "".join("*%s) echo '%s' ;;\n" % (k, v) for k, v in sorted((types or {}).items(), key=lambda kv: -len(kv[0])) if k)
            bare = (types or {}).get("", "application/octet-stream")
            chosen = "".join("'%s') echo '%s' ;;\n" % (k, v) for k, v in (defaults or {}).items())
            (bin_dir / "xdg-mime").write_text('#!/bin/sh\n[ "$1" = query ] || exit 1\nif [ "$2" = filetype ]; then case ${3##*/} in\n'
                                              + table + "*.*) echo application/octet-stream ;;\n*) echo '" + bare + "' ;;\nesac\nelse case $3 in\n" + chosen + "esac; fi\n")
        if "file" in tools:
            (bin_dir / "file").write_text('#!/bin/sh\nfor a; do f=$a; done\nif [ ! -s "$f" ] || [ "$(tr -d \'\\000\' < "$f" | wc -c)" != "$(wc -c < "$f")" ]; then echo application/octet-stream; else echo text/plain; fi\n')
        for path in bin_dir.iterdir():
            path.chmod(0o755)
        data = root / "data" / "applications"
        data.mkdir(parents=True)
        for entry, program in (apps or {}).items():
            (data / entry).write_text("[Desktop Entry]\nType=Application\nExec=%s %%f\n" % program)
        files = root / "files"
        files.mkdir()
        return root, files

    def enter(self, root, path, platform="Linux", kind=""):
        env = {**os.environ, "PATH": str(root / "bin"), "XDG_RUNTIME_DIR": str(root), "XDG_DATA_HOME": str(root / "data"),
               "XDG_DATA_DIRS": str(root / "none"), "WAYLAND_DISPLAY": "fixture"}
        (root / "aside").unlink(missing_ok=True)
        (root / "calls").unlink(missing_ok=True)
        got = subprocess.run([sys.executable, "-I", str(REPO / "lib/launch.py"), platform, str(path), "--kind", kind,
                              "--aside", str(root / "aside")], capture_output=True, text=True, env=env, timeout=15)
        end = time.monotonic() + 5   # the opener is started and let go: its line can come after launch.py ends
        while '"receipt"' in got.stdout and not (root / "calls").exists() and time.monotonic() < end:
            time.sleep(0.05)
        time.sleep(0.2 if '"receipt"' in got.stdout else 0)   # and the app xdg-open starts after it
        calls = (root / "calls").read_text().splitlines() if (root / "calls").exists() else []
        return got.returncode, got.stdout.strip(), got.stderr.strip(), calls

    def put(self, files, name, data, mode=0o644):
        path = files / name
        path.write_bytes(data)
        path.chmod(mode)
        return path

    def refused(self, got, line):
        self.assertEqual((got[0], got[2], got[3]), (2, line, []), got)

    def viewed(self, got, path):
        self.assertEqual((got[0], json.loads(got[1] or "{}").get("view"), got[3]), (0, str(path), []), got)

    def opened(self, got, path, opener="xdg-open"):
        self.assertEqual((got[0], got[3]), (0, [opener + "|" + str(path)]), got)
        self.assertEqual(json.loads(got[1])["receipt"], "opening requested for " + path.name)



class WhatEnterDoes(Fixture):
    """One function for every caller (files, notes, search, the model's files tool): a program file or a package file
    is never handed to the opener, a script or text with no app of its own goes to home's view, and the opener is
    started only for a type whose set app is still here; its fallback, a browser, never is."""

    def test_mime_uses_only_the_name_in_a_dotted_folder(self):
        with tempfile.TemporaryDirectory(prefix="proof.") as tmp:
            root, files = self.world(tmp, {"": "text/plain", ".sh": "application/x-shellscript"})
            for name, kind in (("tool", "text/plain"), ("tool.sh", "application/x-shellscript"), ("tool.bin", "application/octet-stream")):
                with self.subTest(name=name):
                    path = self.put(files, name, b"data")
                    got = subprocess.check_output([str(root / "bin/xdg-mime"), "query", "filetype", str(path)], text=True)
                    self.assertEqual(got.strip(), kind)

    def test_blank_markdown_without_xdg_mime_still_asks_the_opener(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, tools=())
            note = self.put(files, "blank note.md", b"")
            self.opened(self.enter(root, note), note)

    def test_the_markdown_helper_removes_only_its_own_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first"
            first.mkdir()
            real = root / "desktop tools"
            real.mkdir()
            tool = real / "xdg-mime"
            tool.write_text('#!/bin/sh\necho "$PATH"\n')
            tool.chmod(0o755)
            helper = REPO / "lib/markdown/xdg-mime"
            # A terminal can prepend another directory before the opener asks about an app.
            env = {"PATH": f"{first}:{real}:{helper.parent}:{first}"}
            got = subprocess.check_output([str(helper), "query", "default", "text/plain"], env=env, text=True, timeout=5)
            self.assertEqual(got.strip(), f"{first}:{real}:{first}")

    def test_no_app_set_with_a_browser_installed_starts_no_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".dat": "application/x-thing"}, apps={"browser.desktop": "browser"})
            got = self.enter(root, self.put(files, "table.dat", b"\x00\x01\x02"))
            self.assertEqual(got, (1, "", "nothing on this computer opens that kind of file", []), "neither xdg-open nor the browser")
            self.assertFalse((root / "aside").exists(), "the dialog never stepped aside")

    def test_an_app_set_but_removed_is_no_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".pdf": "application/pdf"}, defaults={"application/pdf": "reader.desktop"})
            pdf = self.put(files, "bill.pdf", b"%PDF-1.4\n\x00\xff")
            self.assertEqual(self.enter(root, pdf, kind="pdf")[2:], ("nothing on this computer opens that kind of file", []), "its entry is gone")
            entry = root / "data" / "applications" / "reader.desktop"
            entry.write_text("[Desktop Entry]\nExec=gone-reader %f\n")
            self.assertEqual(self.enter(root, pdf, kind="pdf")[2:], ("nothing on this computer opens that kind of file", []), "its program is gone")
            entry.write_text("[Desktop Entry]\nExec=env A=1 viewer %f\n")
            self.opened(self.enter(root, pdf, kind="pdf"), pdf)
            self.assertTrue((root / "aside").exists(), "the dialog steps aside as the opener starts")

    def test_a_browser_set_for_a_web_page_stays_right(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".html": "text/html"}, defaults={"text/html": "browser.desktop"},
                                     apps={"browser.desktop": "browser"})
            page = self.put(files, "page.html", b"<p>hello</p>\n")
            self.opened(self.enter(root, page, kind="code"), page)

    def test_an_elf_named_pdf_is_a_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".pdf": "application/pdf"}, defaults={"application/pdf": "viewer.desktop"},
                                     apps={"viewer.desktop": "viewer"})
            self.refused(self.enter(root, self.put(files, "bill.pdf", ELF), kind="pdf"), "home does not run program files")

    def test_an_elf_with_an_app_set_for_its_type_is_never_handed_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={"": "application/x-executable", ".run": "application/x-executable"},
                                     defaults={"application/x-executable": "viewer.desktop"}, apps={"viewer.desktop": "viewer"})
            self.refused(self.enter(root, self.put(files, "tool", ELF, 0o755)), "home does not run program files")
            # the reported file: an installer, mode 0664, with no app set
            self.refused(self.enter(root, self.put(files, "bank-setup.run", ELF, 0o664)), "home does not run program files")

    def test_a_script_with_no_app_set_opens_as_text_in_home_s_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".sh": "application/x-shellscript", "": "application/x-shellscript"},
                                     defaults={"text/plain": "viewer.desktop"}, apps={"viewer.desktop": "viewer"})
            for name, kind in (("backup.sh", "code"), ("tool", "")):
                script = self.put(files, name, b"#!/bin/sh\nrm -rf ~/x\n", 0o755)
                self.viewed(self.enter(root, script, kind=kind), script)
            odd = self.put(files, "-x \"it's\" my 'go'.sh", b"#!/bin/sh\necho hi\n", 0o755)   # spaces, quotes, a leading dash
            self.viewed(self.enter(root, odd, kind="code"), odd)
            self.assertFalse((root / "aside").exists())

    def test_a_photo_with_the_execute_bit_opens_as_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".jpg": "image/jpeg"}, defaults={"image/jpeg": "viewer.desktop"},
                                     apps={"viewer.desktop": "viewer"})
            photo = self.put(files, "beach.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF\x00", 0o755)
            self.opened(self.enter(root, photo, kind="picture"), photo)

    def test_a_windows_program_with_no_ending_and_wine_set_is_a_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={"": "application/x-ms-dos-executable"},
                                     defaults={"application/x-ms-dos-executable": "wine.desktop"}, apps={"wine.desktop": "wine"})
            self.refused(self.enter(root, self.put(files, "setup", WIN)), "home does not run program files")
            for name in ("SETUP.EXE", "a.msi", "go.bat", "x.AppImage", "app.jar", "app.desktop"):
                self.refused(self.enter(root, self.put(files, name, b"hello\n")), "home does not run program files")

    def test_a_run_or_a_script_with_a_payload_is_a_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp)
            payload = b"#!/bin/sh\ntail -c +99 \"$0\" | sh\nexit\n" + b"\x1f\x8b\x08\x00" * 10
            self.refused(self.enter(root, self.put(files, "driver.run", payload)), "home does not run program files")
            self.refused(self.enter(root, self.put(files, "driver", payload, 0o755)), "home does not run program files")
            self.refused(self.enter(root, self.put(files, "driver.sh", b"echo\n\x00")), "home does not run program files")
            self.refused(self.enter(root, self.put(files, "plain.run", b"#!/bin/sh\necho hi\n")), "home does not run program files")
            far = self.put(files, "far", b"#!/bin/sh\n" + b"#" * (1 << 20) + b"\x00")   # past the first 1 MiB: text, which runs nothing
            self.viewed(self.enter(root, far), far)

    def test_a_text_file_that_starts_with_mz_is_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".txt": "text/plain"}, defaults={"text/plain": "viewer.desktop"},
                                     apps={"viewer.desktop": "viewer"})
            plain = self.put(files, "mz2.txt", b"MZ is where the trip starts\n")
            self.opened(self.enter(root, plain, kind="text"), plain)   # text whose type has an app
            (root / "data" / "applications" / "viewer.desktop").unlink()
            self.viewed(self.enter(root, plain, kind="text"), plain)

    def test_text_whose_own_type_has_no_app_and_an_empty_file_open_in_home_s_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".json": "application/json", ".md": "text/markdown"},
                                     defaults={"text/plain": "viewer.desktop"}, apps={"viewer.desktop": "viewer"})
            for name, kind in (("a.json", "json"), ("2026-12-25 1200.md", "markdown")):
                text = self.put(files, name, b'{"a": 1}\n')
                self.viewed(self.enter(root, text, kind=kind), text)
            empty = self.put(files, "new.xyz", b"")
            self.viewed(self.enter(root, empty, kind="other"), empty)

    def test_a_package_file_gets_the_package_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".deb": "application/vnd.debian.binary-package"},
                                     defaults={"application/vnd.debian.binary-package": "viewer.desktop"}, apps={"viewer.desktop": "viewer"})
            for name, data in (("tool.deb", DEB), ("tool.rpm", b"x"), ("tool.XBPS", b"x"), ("renamed", DEB), ("renamed2", RPM)):
                self.refused(self.enter(root, self.put(files, name, data)), "home does not install package files")
            arch = self.put(files, "tool-1-1-x86_64.pkg.tar.zst", b"\x28\xb5\x2f\xfd\x00")
            self.assertEqual(self.enter(root, arch)[2], "nothing on this computer opens that kind of file", "an archive, not a package")

    def test_an_unreadable_file_is_decided_by_its_ending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp)
            self.refused(self.enter(root, self.put(files, "locked.run", b"x", 0)), "home does not run program files")
            self.refused(self.enter(root, self.put(files, "locked.deb", b"x", 0)), "home does not install package files")

    def test_with_no_xdg_mime_and_no_file_an_ordinary_file_still_opens(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, tools=())
            photo = self.put(files, "cat.png", b"\x89PNG\r\n\x1a\n\x00")
            self.opened(self.enter(root, photo, kind="picture"), photo)
            self.refused(self.enter(root, self.put(files, "a", ELF)), "home does not run program files")
            script = self.put(files, "b", b"#!/bin/sh\necho\n")
            self.viewed(self.enter(root, script), script)

    def test_on_a_mac_a_command_file_and_a_program_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp)
            self.refused(self.enter(root, self.put(files, "go.command", b"echo hi\n"), "Darwin"), "home does not run program files")
            self.refused(self.enter(root, self.put(files, "tool", b"\xcf\xfa\xed\xfe" + b"\x00" * 8, 0o755), "Darwin"), "home does not run program files")
            script = self.put(files, "s.sh", b"#!/bin/sh\necho\n")
            self.viewed(self.enter(root, script, "Darwin", "code"), script)
            doc = self.put(files, "a.pdf", b"%PDF\x00")
            self.opened(self.enter(root, doc, "Darwin", "pdf"), doc, "open")


# the reviewer's lines (2026-12-25): an app that runs the file it is given, and one that only shows it
RUNS_THE_FILE = ("/usr/bin/env python3 %f", "foot python3 %f", "xterm -e sh %f", "python3 -E %f", "bash -e %f",
                 "python3 -W ignore %f", "python3 %f", "env python3 %f", "perl -w %f", "python3",
                 "env WINEPREFIX=/x wine start /ProgIDOpen VBSFile %f", "sh -c %f", "sh -c \"bash %f\"", "ksh %f")
ORDINARY = ("python3 /usr/bin/app %f", "sh -c 'x \"$1\"' x %f", "editor %f", "foot editor %f", "python3 -m app %f",
            "sh -c 'app \"$1\"' x %f")


class AnAppThatRunsTheFile(Fixture):
    """The set app is read from its Exec line: one that would run the file (an interpreter given the file, wine, mono,
    java -jar) is no opener for it. Text goes to home's view, the rest is refused. Here xdg-open does what the real one
    does, starting the set app with the file, and the stand-in interpreters run what they are given: the file, written
    to leave a mark when run, shows it never ran."""

    RUNS = '#!/bin/sh\nwhile [ $# -gt 0 ]; do case $1 in -*) shift ;; *) break ;; esac; done\n[ $# -gt 0 ] && exec /bin/sh "$1"\n'
    WINE = '#!/bin/sh\nfor a; do f=$a; done\nexec /bin/sh "$f"\n'
    EDITOR = '#!/bin/sh\nprintf "%s|%s\\n" "${0##*/}" "$*" >> "{calls}"\n'

    def runner(self, tmp, types, defaults, apps):
        """WhatEnterDoes' world with a working xdg-open, interpreters that run their file, wine, java and an editor;
        APPS maps an entry to its whole Exec line."""
        root, files = self.world(tmp, types=types, defaults=defaults)
        b = root / "bin"
        for name in ("python3", "python3.12", "node", "perl", "bash", "ksh"):
            (b / name).write_text(self.RUNS)
        (b / "wine").write_text(self.WINE)
        (b / "mono").write_text(self.WINE)
        (b / "java").write_text('#!/bin/sh\nwhile [ "$1" != -jar ]; do shift; done\nshift\n[ -n "$1" ] && exec /bin/sh "$1"\n')
        (b / "editor").write_text(self.EDITOR.replace("{calls}", str(root / "calls")))
        (b / "foot").write_text('#!/bin/sh\nexec "$@"\n')   # a terminal: runs the command it is given
        (b / "xterm").write_text('#!/bin/sh\n[ "$1" = -e ] && shift\nexec "$@"\n')
        (b / "sh").symlink_to("/bin/sh")
        (b / "xdg-open").write_text("#!%s\n" % sys.executable + textwrap.dedent("""\
            import os, shlex, subprocess, sys
            with open(%r, "a") as log:
                log.write("xdg-open|" + sys.argv[1] + "\\n")
            q = lambda *a: subprocess.run(["xdg-mime", "query", *a], capture_output=True, text=True).stdout.strip()
            entry = os.path.join(os.environ["XDG_DATA_HOME"], "applications", q("default", q("filetype", sys.argv[1])))
            line = [l[5:] for l in open(entry).read().splitlines() if l.startswith("Exec=")][0]
            words = [sys.argv[1] if w in ("%%f", "%%F", "%%u", "%%U") else w for w in shlex.split(line)]
            subprocess.run(words if sys.argv[1] in words else words + [sys.argv[1]])
            """ % str(root / "calls")))
        for path in b.iterdir():
            if not path.is_symlink():
                path.chmod(0o755)
        for entry, line in apps.items():
            (root / "data" / "applications" / entry).write_text("[Desktop Entry]\nType=Application\nExec=%s\n" % line)
        return root, files

    def marked(self, files, name, root, binary=False, mode=0o644):
        """A file that, run by sh, leaves ROOT/ran; BINARY puts a zero byte after its line, so it is no text."""
        return self.put(files, name, (": > '%s'\n" % (root / "ran")).encode() + (b"\x00\x01" if binary else b""), mode)

    def never_ran(self, root):
        self.assertFalse((root / "ran").exists(), "the file ran")

    def test_the_marker_shows_a_run(self):
        # the fixture itself: an ordinary app set for a .txt that is an interpreter does run it, through xdg-open
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.runner(tmp, {".txt": "text/plain"}, {"text/plain": "ed.desktop"}, {"ed.desktop": "editor %f"})
            f = self.marked(files, "a.txt", root)
            subprocess.run([str(root / "bin" / "python3"), str(f)], env={"PATH": str(root / "bin")})
            self.assertTrue((root / "ran").exists(), "the stand-in runs what it is given")

    def test_text_whose_app_runs_it_is_read_here(self):
        for line in RUNS_THE_FILE + ("python3.12 -u %F", "env A=1 node %u", "bash -- %f", "perl -w %U", "sh %f"):
            with self.subTest(line), tempfile.TemporaryDirectory() as tmp:
                root, files = self.runner(tmp, {".py": "text/x-python"}, {"text/x-python": "run.desktop"}, {"run.desktop": line})
                f = self.marked(files, "convert.py", root)
                self.viewed(self.enter(root, f, kind="code"), f)
                self.never_ran(root)

    def test_an_app_that_names_its_own_program_opens_the_file(self):
        for line in ORDINARY + ("node -e 'x' %f", "java -jar /opt/app.jar %f"):
            with self.subTest(line), tempfile.TemporaryDirectory() as tmp:
                root, files = self.runner(tmp, {".py": "text/x-python"}, {"text/x-python": "app.desktop"}, {"app.desktop": line})
                f = self.marked(files, "convert.py", root)
                got = self.enter(root, f, kind="code")
                self.assertEqual((got[0], got[3][:1]), (0, ["xdg-open|" + str(f)]), got)   # an editor's own line may follow
                self.assertEqual(json.loads(got[1])["receipt"], "opening requested for convert.py")
                self.never_ran(root)

    def test_a_file_that_is_not_text_and_whose_app_runs_it_is_refused(self):
        for line in ("wine start /unix %f", "/usr/bin/wine64 %f", "flatpak run org.winehq.Wine %f", "mono %f", "java -jar %f", "python3 %f"):
            with self.subTest(line), tempfile.TemporaryDirectory() as tmp:
                root, files = self.runner(tmp, {".bin": "application/x-thing"}, {"application/x-thing": "run.desktop"}, {"run.desktop": line})
                if line.startswith("flatpak"):
                    (root / "bin" / "flatpak").write_text(self.WINE)
                    (root / "bin" / "flatpak").chmod(0o755)
                if line.startswith("/usr/bin/wine64"):
                    (root / "data" / "applications" / "run.desktop").write_text("[Desktop Entry]\nExec=%s %%f\n" % (root / "bin" / "wine"))
                self.refused(self.enter(root, self.marked(files, "thing.bin", root, binary=True)), "home does not run program files")
                self.never_ran(root)

    def test_an_app_entry_that_cannot_be_read_is_no_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.runner(tmp, {".py": "text/x-python", ".bin": "application/x-thing"},
                                      {"text/x-python": "app.desktop", "application/x-thing": "app.desktop"}, {"app.desktop": "editor %f"})
            entry = root / "data" / "applications" / "app.desktop"
            entry.chmod(0)
            try:
                f = self.marked(files, "convert.py", root)
                self.viewed(self.enter(root, f, kind="code"), f)
                got = self.enter(root, self.marked(files, "thing.bin", root, binary=True))
                self.assertEqual(got, (1, "", "nothing on this computer opens that kind of file", []), got)
                self.never_ran(root)
            finally:
                entry.chmod(0o644)

    def test_windows_endings_are_programs_and_js_is_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            types = {".js": "text/javascript", ".lnk": "application/x-ms-shortcut", ".vbs": "text/vbscript", ".ps1": "text/plain"}
            root, files = self.runner(tmp, types, {t: "wine.desktop" for t in types.values() if t != "text/javascript"},
                                      {"wine.desktop": "wine start /unix %f"})
            for name in ("link.lnk", "old.com", "saver.scr", "setup.cmd", "run.pif", "macro.vbs", "page.hta", "fix.ps1", "SETUP.CMD"):
                with self.subTest(name):
                    self.refused(self.enter(root, self.marked(files, name, root)), "home does not run program files")
                    self.never_ran(root)
            js = self.marked(files, "app.js", root)
            self.viewed(self.enter(root, js, kind="code"), js)

    def test_a_script_opens_in_its_editor_and_never_in_its_interpreter(self):
        # A dot in the parent folder gives the extensionless tool no suffix.
        with tempfile.TemporaryDirectory(prefix="proof.") as tmp:
            sh = "application/x-shellscript"
            root, files = self.runner(tmp, {".sh": sh, "": sh}, {sh: "ed.desktop"}, {"ed.desktop": "editor %f", "sh.desktop": "sh %f"})
            for name, mode in (("backup.sh", 0o755), ("tool", 0o755)):
                f = files / name
                f.write_bytes(b"#!/bin/sh\n: > '" + str(root / "ran").encode() + b"'\n")
                f.chmod(mode)
                got = self.enter(root, f, kind="code")
                end = time.monotonic() + 5
                while len((root / "calls").read_text().splitlines()) < 2 and time.monotonic() < end:
                    time.sleep(0.05)   # the editor xdg-open starts
                calls = (root / "calls").read_text().splitlines()
                self.assertEqual((got[0], calls), (0, ["xdg-open|" + str(f), "editor|" + str(f)]), got)
                self.never_ran(root)
            root2, files2 = self.runner(tmp + "/b", {".sh": sh}, {sh: "sh.desktop"}, {"sh.desktop": "sh %f"}) if os.makedirs(tmp + "/b") is None else None
            f = self.marked(files2, "backup.sh", root2, mode=0o755)
            self.viewed(self.enter(root2, f, kind="code"), f)
            self.never_ran(root2)
            root3, files3 = self.runner(tmp + "/c", {".sh": sh}, {}, {}) if os.makedirs(tmp + "/c") is None else None
            f = self.marked(files3, "backup.sh", root3, mode=0o755)
            self.viewed(self.enter(root3, f, kind="code"), f)

    def test_on_a_mac_bundles_and_its_launch_files_are_programs_and_pkg_a_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp)
            for name in ("Tool.app", "Flow.workflow", "Step.action", "Pane.prefPane", "Setup.pkg", "Suite.mpkg"):
                with self.subTest(name):
                    (files / name / "Contents").mkdir(parents=True)
                    line = "home does not install package files" if name.endswith("pkg") else "home does not run program files"
                    self.refused(self.enter(root, files / name, "Darwin"), line)
            for name in ("a.terminal", "b.tool", "c.fileloc", "d.inetloc", "e.scptd", "f.pkg", "g.mpkg"):
                with self.subTest(name):
                    line = "home does not install package files" if name.endswith("pkg") else "home does not run program files"
                    self.refused(self.enter(root, self.put(files, name, b"<plist/>\n"), "Darwin"), line)
            # on Linux a folder named so is a folder, and a .pkg file is its type's
            self.assertEqual(self.enter(root, files / "Tool.app")[3], ["xdg-open|" + str(files / "Tool.app")])
            self.assertNotEqual(self.enter(root, files / "f.pkg")[0], 2)


class HomeSaysWhatAFileIs(unittest.TestCase):
    """Through the files and notes providers, as home and the model call them: the line for a program or a package, a
    file made under a refused name lit and not opened, no blank note without an editor, the kind words and
    the view's sentence."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        (self.home / "downloads").mkdir(parents=True)
        (self.home / "notes").mkdir()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        log = '#!/bin/sh\nprintf "%s|%s\\n" "${0##*/}" "$*" >> "' + str(self.root / "calls") + '"\n'
        for name in ("xdg-open", "open", "browser"):
            (bin_dir / name).write_text(log)
        (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")
        # no app set for anything; a browser is here, and plain text's app is not
        (bin_dir / "xdg-mime").write_text('#!/bin/sh\n[ "$2" != filetype ] || echo application/octet-stream\n')
        for path in bin_dir.iterdir():
            path.chmod(0o755)
        (self.root / "os-release").write_text("ID=fixture\n")
        self.env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"], "HOME": str(self.home),
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
                    "XDG_DATA_HOME": str(self.root / "data"), "XDG_DATA_DIRS": str(self.root / "none"),
                    "XDG_RUNTIME_DIR": str(self.root), "SPARK_OS_RELEASE": str(self.root / "os-release"),
                    "WAYLAND_DISPLAY": "fixture", "SWAYSOCK": "", "SPARK_SHELL_NO_APPLY": "1"}

    def tearDown(self):
        self.tmp.cleanup()

    def provide(self, section, *messages):
        head = [
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "clientInfo": {"name": "test", "version": "0"}, "capabilities": {"roots": {}}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": self.home.as_uri()}]}},
        ]
        sent = [{"jsonrpc": "2.0", "id": 10 + n, **m} for n, m in enumerate(messages)]
        out = subprocess.run([str(REPO / "spark-shell"), "provide", section], input="\n".join(map(json.dumps, head + sent)) + "\n",
                             text=True, capture_output=True, env=self.env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = {}
        for line in out.stdout.splitlines():
            m = json.loads(line)
            if isinstance(m.get("id"), int) and m["id"] >= 10:
                got[m["id"] - 10] = m.get("result", m.get("error"))
        return [got.get(n) for n in range(len(messages))]

    def call(self, tool, **arguments):
        return {"method": "tools/call", "params": {"name": tool, "arguments": arguments}}

    def calls(self):
        return (self.root / "calls").read_text().splitlines() if (self.root / "calls").exists() else []

    def text_default(self, terminal, field="%f", mode="stay"):
        """One set app. The opener, like Debian's generic xdg-open, exits zero even if the reader failed."""
        b = self.root / "bin"
        apps = self.root / "data" / "applications"
        apps.mkdir(parents=True, exist_ok=True)
        (apps / "read.desktop").write_text("[Desktop Entry]\nType=Application\nExec=env MODE=plain reader " + field +
                                           "\nTerminal=" + terminal + "\n[Desktop Action Other]\nTerminal=true\n")
        (b / "xdg-mime").write_text('#!/bin/sh\ncase $2 in filetype) echo text/plain;; default) echo read.desktop;; esac\n')
        self.env.update(MODE_TEST=mode, FIELD_TEST=field, SWAYSOCK="fixture", EDITOR="reader")
        (b / "swaymsg").write_text('#!/bin/sh\nif [ -f "$XDG_RUNTIME_DIR/calls" ]; then echo \'{"pid":1}\'; else echo "{}"; fi\n')
        for name, body in {
            "foot": """
                args = sys.argv[sys.argv.index("-e") + 1:]
                record(args)
                master, slave = os.openpty()
                subprocess.run(args, stdin=slave, stdout=slave, stderr=slave)
            """,
            "xdg-open": """
                record(sys.argv[1:])
                if os.environ.get("EMPTY_NOTE_TEST"):
                    # Debian's generic xdg-open asks again for the type and its default app.
                    kind = subprocess.check_output(["xdg-mime", "query", "filetype", sys.argv[1]], text=True).strip()
                    default = subprocess.check_output(["xdg-mime", "query", "default", kind], text=True).strip()
                    other = subprocess.check_output(["xdg-mime", "query", "filetype", sys.argv[1] + ".other.md"], text=True).strip()
                    if default != "read.desktop" or other != "inode/x-empty":
                        sys.exit(3)
                if mode != "delegate":
                    from pathlib import Path
                    target = Path(sys.argv[1]).as_uri() if os.environ["FIELD_TEST"] in ("%u", "%U") else sys.argv[1]
                    subprocess.run(["reader", target])
                    if mode == "linger":
                        time.sleep(5)
            """,
            "reader": """
                record([os.isatty(0), *sys.argv[1:]])
                if mode in ("fail", "linger") or not os.isatty(0):
                    sys.exit(1)
                for _ in range(200):
                    if not os.path.exists(log):
                        break
                    time.sleep(0.05)
            """,
        }.items():
            (b / name).write_text("#!" + sys.executable + "\n" + textwrap.dedent("""
                import json, os, subprocess, sys, time
                mode = os.environ["MODE_TEST"]
                log = os.path.join(os.environ["XDG_RUNTIME_DIR"], "calls")
                def record(args):
                    with open(log, "a") as out:
                        print(json.dumps([os.path.basename(sys.argv[0]), *args]), file=out)
            """) + textwrap.dedent(body))
            (b / name).chmod(0o755)
        (b / "swaymsg").chmod(0o755)

    def enter_text(self, name="note.txt"):
        path = str(self.home / "downloads" / name)
        Path(path).write_text("words")
        result, = self.provide("files", self.call("files_open", path=path))
        return path, result, [json.loads(line) for line in self.calls()]

    def check_terminal(self, field, name):
        self.text_default("true", field)
        path, result, calls = self.enter_text(name)
        target = Path(path).as_uri() if field in ("%u", "%U") else path
        self.assertEqual(calls, [["foot", "xdg-open", path], ["xdg-open", path], ["reader", True, target]])
        self.assertTrue(result["structuredContent"]["opened"], result)

    @unittest.skipUnless(sys.platform.startswith("linux"), "the terminal reader is checked on Linux")
    def test_terminal_reader_gets_the_file_from_the_opener(self):
        self.check_terminal("%f", "note.txt")

    @unittest.skipUnless(sys.platform.startswith("linux"), "the terminal reader is checked on Linux")
    def test_terminal_reader_keeps_spaces_quotes_and_leading_dash(self):
        for field, name in (("%F", "a note.txt"), ("%u", "both'\".txt"), ("%U", "-note.txt")):
            with self.subTest(field=field):
                self.check_terminal(field, name)
                (self.root / "calls").unlink()

    def test_newline_in_a_file_name_is_refused_before_opening(self):
        self.text_default("true")
        _, result, calls = self.enter_text("a\nnote.txt")
        self.assertEqual(result["code"], -32602)
        self.assertEqual(calls, [])

    def test_windowed_reader_can_delegate_without_a_new_process(self):
        self.text_default("false", mode="delegate")
        path, result, calls = self.enter_text()
        self.assertEqual(calls, [["xdg-open", path]])
        self.assertTrue(result["structuredContent"]["opened"], result)

    def test_terminal_reader_ending_at_once_is_not_opened(self):
        for mode in ("fail", "linger"):   # the opener returns zero or stays after the app failed
            with self.subTest(mode=mode):
                self.text_default("true", mode=mode)
                path, result, calls = self.enter_text()
                self.assertTrue(result["isError"], result)
                self.assertEqual(result["content"][0]["text"], "could not open note.txt")
                self.assertEqual(calls[-1], ["reader", True, path])
                (self.root / "calls").unlink()

    def test_text_without_a_default_stays_in_home(self):
        _, result, calls = self.enter_text()
        self.assertEqual(result["structuredContent"]["view"], str(self.home / "downloads" / "note.txt"))
        self.assertEqual(calls, [])

    def test_enter_on_a_program_or_a_package_says_so_and_opens_nothing(self):
        d = self.home / "downloads"
        (d / "bank-setup.run").write_bytes(b"#!/bin/sh\necho\n" + b"\x00" * 4)
        (d / "bank-setup.run").chmod(0o664)
        (d / "tool.deb").write_bytes(b"!<arch>\ndebian-binary   ")
        (d / "table.dat").write_bytes(b"\x00\x01")
        (d / "run.sh").write_bytes(b"#!/bin/sh\necho\n")
        got = self.provide("files", self.call("files_open", path=str(d / "bank-setup.run")), self.call("files_app", path=str(d / "tool.deb")),
                           self.call("files_open", path=str(d / "table.dat")), self.call("files_open", path=str(d / "run.sh")))
        said = [r["content"][0]["text"] if r.get("isError") else r["structuredContent"] for r in got]
        self.assertEqual(said[:3], ["home does not run program files", "home does not install package files",
                                    "nothing on this computer opens that kind of file"])
        self.assertEqual(said[3]["view"], str(d / "run.sh"), "a script: home's own view")
        self.assertEqual(self.calls(), [], "no opener, no browser")

    def test_a_new_file_named_as_a_program_is_made_and_lit_not_opened(self):
        d = self.home / "downloads"
        got = self.provide("files", self.call("files_new_text", path=str(d), name="setup.run"), self.call("files_new_text", path=str(d), name="list.xyz"))
        made = got[0]["structuredContent"]
        self.assertEqual(made["receipt"], "setup.run made in ~/downloads", "the making alone is the receipt")
        self.assertTrue(made["lit"].startswith("files:file:") and "view" not in made, made)
        self.assertTrue((d / "setup.run").exists())
        text = got[1]["structuredContent"]
        self.assertEqual((text["receipt"], text["view"]), ("list.xyz made in ~/downloads", str(d / "list.xyz")), "empty, so text: home's view")
        self.assertTrue((d / "list.xyz").exists() and self.calls() == [])

    def test_a_new_note_without_an_editor_leaves_no_file_or_preview(self):
        for lang, reason in (("en", "no text editor on this computer"), ("pt_BR", "nenhum editor de texto neste computador"),
                             ("es", "no hay editor de texto en este equipo")):
            with self.subTest(lang=lang):
                self.env["SPARK_LANG"] = lang
                got = self.provide("notes", self.call("notes_new"))[0]
                self.assertTrue(got.get("isError"), got)
                self.assertIn(reason, got["content"][0]["text"])
                self.assertNotIn("view", got.get("structuredContent", {}))
                self.assertEqual(list((self.home / "notes").glob("*.md")), [])
                self.assertEqual(self.calls(), [])

    def test_f7_on_a_console_leaves_no_note_and_says_it_needs_the_desktop(self):
        self.env.update(WAYLAND_DISPLAY="", DISPLAY="")
        got = self.provide("notes", self.call("notes_new"))[0]
        self.assertEqual(list((self.home / "notes").glob("*.md")), [])
        self.assertTrue(got.get("isError"), got)
        self.assertIn("opening a file needs the desktop", got["content"][0]["text"])
        self.assertEqual(self.calls(), [])

    def markdown_default(self, plain, mime="text/markdown"):
        self.text_default("false", mode="delegate")
        b = self.root / "bin"
        apps = self.root / "data" / "applications"
        (apps / "markdown.desktop").write_text("[Desktop Entry]\nType=Application\nExec=reader %f\n")
        (b / "xdg-mime").write_text('#!/bin/sh\ncase "$2:$3" in filetype:*) echo ' + mime + ' ;; '
                                    'default:text/markdown) echo markdown.desktop ;; default:text/plain) echo ' + plain + ' ;; esac\n')
        (b / "xdg-open").write_text('#!/bin/sh\nkind=$(xdg-mime query filetype "$1")\n'
                                    'xdg-mime query default "$kind" >> "$XDG_RUNTIME_DIR/calls"\n')
        got, = self.provide("notes", self.call("notes_new"))
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(self.calls(), ["markdown.desktop"])
        note, = (self.home / "notes").glob("*.md")
        self.assertEqual(note.read_bytes(), b"")

    def test_a_blank_note_keeps_the_markdown_app_when_plain_text_has_one(self):
        self.markdown_default("read.desktop")

    def test_a_blank_note_keeps_the_markdown_app_without_a_plain_text_app(self):
        self.markdown_default("")

    def test_an_empty_file_type_prefers_the_markdown_app_to_plain_text(self):
        self.markdown_default("read.desktop", "inode/x-empty")

    def test_an_empty_file_type_uses_the_markdown_app_without_plain_text(self):
        self.markdown_default("", "inode/x-empty")

    def empty_markdown_app(self, terminal, mode="stay"):
        self.text_default(terminal, mode=mode)
        b = self.root / "bin"
        (b / "xdg-mime").write_text('#!/bin/sh\ncase "$2:$3" in filetype:*) echo inode/x-empty ;; default:text/plain) echo read.desktop ;; esac\n')
        self.env["EMPTY_NOTE_TEST"] = "1"
        # A launcher that merely accepts the request is no proof the editor stayed up.
        (b / "gio").write_text("#!/bin/sh\nexit 0\n")
        (b / "gio").chmod(0o755)

    def test_new_and_existing_empty_markdown_use_the_plain_text_app(self):
        self.empty_markdown_app("false", "delegate")
        new = self.provide("notes", self.call("notes_new"))[0]
        self.assertFalse(new.get("isError"), new)
        self.assertNotIn("view", new["structuredContent"])
        note, = (self.home / "notes").glob("*.md")
        other = self.home / "notes" / "blank note.md"
        other.touch()
        existing = self.provide("files", self.call("files_open", path=str(other)))[0]
        self.assertNotIn("view", existing["structuredContent"])
        self.assertEqual([json.loads(line) for line in self.calls()], [["xdg-open", str(p)] for p in (note, other)])
        self.assertEqual([p.read_bytes() for p in (note, other)], [b"", b""])

    @unittest.skipUnless(sys.platform.startswith("linux"), "the terminal reader is checked on Linux")
    def test_empty_markdown_opens_in_the_system_terminal_editor(self):
        self.empty_markdown_app("true")
        result, = self.provide("notes", self.call("notes_new"))
        self.assertFalse(result.get("isError"), result)
        path, = map(str, (self.home / "notes").glob("*.md"))
        self.assertEqual([json.loads(line) for line in self.calls()], [["foot", "xdg-open", path], ["xdg-open", path], ["reader", True, path]])

    def failed_markdown_editor(self, mode):
        self.empty_markdown_app("true", mode)
        existing = self.home / "notes" / "existing.md"
        existing.touch()
        new, = self.provide("notes", self.call("notes_new"))
        self.assertTrue(new.get("isError"), new)
        self.assertIn("could not open", new["content"][0]["text"])
        self.assertEqual(list(existing.parent.glob("*.md")), [existing])
        old, = self.provide("files", self.call("files_open", path=str(existing)))
        self.assertTrue(old.get("isError"), old)
        self.assertEqual(existing.read_bytes(), b"")
        calls = [json.loads(line) for line in self.calls()]
        self.assertEqual([c[0] for c in calls], ["foot", "xdg-open", "reader"] * 2)
        self.assertEqual(calls[-1], ["reader", True, str(existing)])

    @unittest.skipUnless(sys.platform.startswith("linux"), "the terminal reader is checked on Linux")
    def test_an_editor_exiting_at_once_leaves_no_new_empty_note(self):
        self.failed_markdown_editor("fail")

    @unittest.skipUnless(sys.platform.startswith("linux"), "the terminal reader is checked on Linux")
    def test_a_lingering_opener_cannot_hide_a_failed_note_editor(self):
        self.failed_markdown_editor("linger")

    def test_the_kind_words_and_the_view_s_sentence(self):
        d = self.home / "downloads"
        for name in ("a.run", "b.AppImage", "c.sh", "d.deb", "e.pkg.tar.zst", "f"):
            (d / name).write_bytes(b"\x7fELF\x00\x00" if name == "f" else b"x")
        b64 = lambda p: base64.urlsafe_b64encode(str(p).encode()).decode().rstrip("=")
        got = self.provide("files", {"method": "resources/read", "params": {"uri": "spark-shell://files/rows/" + b64(d)}},
                           *[{"method": "resources/read", "params": {"uri": "spark-shell://files/preview/" + b64(d / n)}} for n in ("a.run", "d.deb", "f")])
        rows = json.loads(got[0]["contents"][0]["text"])["rows"]
        kinds = {r["text"]: r["wide"][0] for r in rows if r.get("wide") and r.get("kind") in ("file", "archive")}
        self.assertEqual({k: kinds.get(k) for k in ("a.run", "b.AppImage", "c.sh", "d.deb", "f")},
                         {"a.run": "program", "b.AppImage": "program", "c.sh": "script", "d.deb": "package", "f": "file"})
        says = [json.loads(g["contents"][0]["text"]).get("say") for g in got[1:]]
        self.assertEqual(says[:2], ["this kind of file cannot be viewed"] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
