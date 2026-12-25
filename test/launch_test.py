#!/usr/bin/env python3
"""File and folder opening uses the native host, with roots and real exit status."""
import base64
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


class WhatEnterDoes(unittest.TestCase):
    """One function for every caller (files, notes, search, the model's files tool): a program file or a package file
    is never handed to the opener, a script or text with no app of its own goes to home's view, and the opener is
    started only for a type whose set app is still here; its fallback, a browser, never is."""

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
            table = "".join("*/*%s) echo '%s' ;;\n" % (k, v) for k, v in sorted((types or {}).items(), key=lambda kv: -len(kv[0])) if k)
            bare = (types or {}).get("", "application/octet-stream")
            chosen = "".join("'%s') echo '%s' ;;\n" % (k, v) for k, v in (defaults or {}).items())
            (bin_dir / "xdg-mime").write_text('#!/bin/sh\n[ "$1" = query ] || exit 1\nif [ "$2" = filetype ]; then case $3 in\n'
                                              + table + "*/*.*) echo application/octet-stream ;;\n*) echo '" + bare + "' ;;\nesac\nelse case $3 in\n" + chosen + "esac; fi\n")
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

    def test_no_app_set_with_a_browser_installed_starts_no_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".dat": "application/x-thing"}, apps={"browser.desktop": "browser"})
            got = self.enter(root, self.put(files, "table.dat", b"\x00\x01\x02"))
            self.assertEqual(got, (1, "", "nothing on this machine opens that kind of file", []), "neither xdg-open nor the browser")
            self.assertFalse((root / "aside").exists(), "the dialog never stepped aside")

    def test_an_app_set_but_removed_is_no_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".pdf": "application/pdf"}, defaults={"application/pdf": "reader.desktop"})
            pdf = self.put(files, "bill.pdf", b"%PDF-1.4\n\x00\xff")
            self.assertEqual(self.enter(root, pdf, kind="pdf")[2:], ("nothing on this machine opens that kind of file", []), "its entry is gone")
            entry = root / "data" / "applications" / "reader.desktop"
            entry.write_text("[Desktop Entry]\nExec=gone-reader %f\n")
            self.assertEqual(self.enter(root, pdf, kind="pdf")[2:], ("nothing on this machine opens that kind of file", []), "its program is gone")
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

    def test_a_script_opens_as_text_in_home_s_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, files = self.world(tmp, types={".sh": "application/x-shellscript", "": "application/x-shellscript"},
                                     defaults={"application/x-shellscript": "viewer.desktop", "text/plain": "viewer.desktop"},
                                     apps={"viewer.desktop": "viewer"})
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
            self.assertEqual(self.enter(root, arch)[2], "nothing on this machine opens that kind of file", "an archive, not a package")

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


class HomeSaysWhatAFileIs(unittest.TestCase):
    """Through the files and notes providers, as home and the model call them: the line for a program or a package, a
    file made under a refused name lit and not opened, a new note with no app shown here and kept, the kind words and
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
                got[m["id"] - 10] = m.get("result")
        return [got.get(n) for n in range(len(messages))]

    def call(self, tool, **arguments):
        return {"method": "tools/call", "params": {"name": tool, "arguments": arguments}}

    def calls(self):
        return (self.root / "calls").read_text().splitlines() if (self.root / "calls").exists() else []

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
                                    "nothing on this machine opens that kind of file"])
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

    def test_a_new_note_with_no_app_is_shown_here_and_kept(self):
        got = self.provide("notes", self.call("notes_new"))[0]
        self.assertFalse(got.get("isError"), got)
        notes = list((self.home / "notes").glob("*.md"))
        self.assertEqual(len(notes), 1, "the note is not deleted")
        self.assertEqual(got["structuredContent"]["view"], str(notes[0]))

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
    unittest.main()
