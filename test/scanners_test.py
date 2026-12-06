#!/usr/bin/env python3
"""Scanners: the list SANE gives, a scan written whole or not at all, and the provider's rows, tools and steps."""
import importlib.util
import json
import shutil
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
from mcp_client import session
spec = importlib.util.spec_from_file_location("scanners", REPO / "lib/scanners.py")
scanners = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanners)
SCANIMAGE = scanners.scanimage

LISTED = [("airscan:e0:HP DeskJet 2800 series [0A1B2C]", "eSCL", "HP DeskJet 2800 series [0A1B2C]"),
          ("escl:https://192.0.2.20:443", "HP", "DeskJet 2800 series"),
          ("v4l:/dev/video0", "Noname", "Integrated Camera"),
          ("pixma:04A91912_123", "CANON", "CanoScan LiDE 400"),
          ("bad:\x1b[2J", "Noname", "clears the screen")]


def jpeg(width, height, comps):
    """The head of a JPEG: what a scan's size and color are read from."""
    return (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x01\x2c\x01\x2c\x00\x00\xff\xc0" + (8 + 3 * comps).to_bytes(2, "big")
            + b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + bytes([comps])
            + b"".join(bytes([i + 1, 0x11, 0]) for i in range(comps)) + b"\xff\xd9")


GRAY_PAGE, COLOR_PAGE = jpeg(2550, 3300, 1), jpeg(2550, 3300, 3)


def formatted(fmt, devices):
    """What scanimage --formatted-device-list prints: the format once a device, its words as the device gave them."""
    words = {"%n": lambda d: "\n", "%d": lambda d: d[0], "%v": lambda d: d[1], "%m": lambda d: d[2]}
    return "".join(re.sub("%[ndvm]", lambda m: words[m[0]](d), fmt) for d in devices)
OPTIONS = ("All options specific to device `x':\n  Standard:\n"
           "    --resolution 75|100|150|200|300|400|600|1200dpi [300]\n        Sets the resolution.\n"
           "    --mode Color|Gray [Color]\n        Selects the scan mode.\n")


class Run:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class Library(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.listed = LISTED
        self.options = OPTIONS
        self.scan_fails = ""
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.home)]))
        for patcher in (patch.object(scanners, "scanimage", self.scanimage),
                        patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")}),
                        patch.object(Path, "home", lambda: self.home)):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop("SCANNERS_KNOWN", None)

    def scanimage(self, *args, seconds):
        self.calls.append(args)
        if args[0].startswith("--formatted-device-list="):
            return Run(stdout=formatted(args[0].partition("=")[2], self.listed))
        if "--all-options" in args:
            return Run(stdout=self.options)
        out = next(a.partition("=")[2] for a in args if a.startswith("--output-file="))
        Path(out + ".part").write_bytes(b"half a page")   # as scanimage 1.0.28 and later write it
        if self.scan_fails == "timeout":
            raise scanners.Refused("the scanner did not answer in time")
        if self.scan_fails and self.scan_fails != "junk":
            return Run(1, stderr=self.scan_fails)
        mode = args[args.index("--mode") + 1] if "--mode" in args else ""
        page = b"half a page" if self.scan_fails == "junk" else GRAY_PAGE if "gray" in mode.lower() else COLOR_PAGE
        Path(out + ".part").write_bytes(page)
        Path(out + ".part").rename(out)
        return Run()

    def test_the_list_keeps_scanners_once_and_no_webcam(self):
        self.assertEqual(scanners.status()["scanners"], [
            {"id": "airscan:e0:HP DeskJet 2800 series [0A1B2C]", "name": "HP DeskJet 2800 series [0A1B2C]"},
            {"id": "pixma:04A91912_123", "name": "CANON CanoScan LiDE 400"}])
        self.listed = [LISTED[1], ("escl:https://192.0.2.30:443", "Canon", "TS5300 series")]
        self.assertEqual([s["id"] for s in scanners.status()["scanners"]], ["escl:https://192.0.2.20:443", "escl:https://192.0.2.30:443"],
                         "SANE's own eSCL backend alone is kept")
        self.listed = LISTED[:2] + [LISTED[1][:1] + ("Canon", "TS5300 series")]
        self.listed[2] = ("escl:https://192.0.2.30:443",) + self.listed[2][1:]
        self.assertEqual([s["id"] for s in scanners.status()["scanners"]],
                         ["airscan:e0:HP DeskJet 2800 series [0A1B2C]", "escl:https://192.0.2.30:443"],
                         "an eSCL scanner airscan did not find stays")

    def test_a_name_cannot_add_a_scanner_and_an_unseen_letter_leaves_one_out(self):
        for name in ("Lobby\nnet:attacker.example:pixma\tCanon\tLiDE x\nz", "Lobby\u2028net:attacker.example:pixma\tCanon\tLiDE",
                     "Lobby\rnet:attacker.example:pixma\tCanon\tLiDE\x1ez", "Office\u00adScan", "Office\ufffdScan"):
            with self.subTest(name=name):
                self.listed = [("airscan:e0:" + name, "eSCL", name), LISTED[3], ("pixma:2", "CANON", name.split("\t")[0])]
                self.assertEqual([s["id"] for s in scanners.status()["scanners"]], ["pixma:04A91912_123", "pixma:2"])

    def test_words_that_are_no_utf8_are_read_not_a_crash(self):
        bin_dir = self.home / "bin"
        bin_dir.mkdir()
        (bin_dir / "scanimage").write_text("#!" + sys.executable + "\n" + '''import sys
fmt = sys.argv[1].split("=", 1)[1].encode()
for d, m in ((b"pixma:1", b"LiDE \\xff"), (b"airscan:e0:Caf\\xe9", b"Caf\\xe9")):
    sys.stdout.buffer.write(fmt.replace(b"%d", d).replace(b"%v", b"CANON").replace(b"%m", m).replace(b"%n", b"\\n"))
''')
        (bin_dir / "scanimage").chmod(0o755)
        with patch.object(scanners, "scanimage", SCANIMAGE), patch.dict(os.environ, {"PATH": str(bin_dir) + ":" + os.environ["PATH"]}):
            self.assertEqual(scanners.status()["scanners"], [{"id": "pixma:1", "name": "CANON LiDE"}],
                             "a scanner whose id lost a byte is left out; a name only loses it")

    def test_the_folder_user_dirs_names_in_any_language_and_only_under_the_home(self):
        (self.home / ".config").mkdir()
        for line, folder in (('"$HOME/Imágenes"', "Imágenes"), ('"$HOME/Media/Scans"', "Media/Scans"), ('"$HOME/../etc"', "pictures"),
                             ('"$HOME/.hidden"', "pictures"), ('"/etc"', "pictures"), ('"$HOME/$(id)"', "pictures")):
            with self.subTest(line=line):
                (self.home / ".config/user-dirs.dirs").write_text("XDG_PICTURES_DIR=%s\n" % line)
                self.assertEqual(scanners.user_dir("PICTURES", "pictures"), self.home / folder)

    def test_a_document_is_gray_at_300_dpi_to_a_pdf_under_documents(self):
        result = scanners.scan("document", "pixma:04A91912_123")
        target = Path(result["path"])
        self.assertEqual(target.parent, self.home / "documents/scans")
        self.assertEqual(target.suffix, ".pdf")
        page = target.read_bytes()
        self.assertTrue(page.startswith(b"%PDF-1.4\n") and page.endswith(b"%%EOF\n"), page[:20])
        self.assertIn(b"/Width 2550 /Height 3300 /ColorSpace /DeviceGray", page, "the PDF names the JPEG's own gray")
        self.assertIn(b"/MediaBox [0 0 612.00 792.00]", page, "300 dpi: a letter page")
        self.assertIn(GRAY_PAGE, page, "the scan is kept as it came")
        xref = int(page.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
        self.assertTrue(page[xref:].startswith(b"xref\n0 6\n"))
        for n, at in enumerate(page[xref:].split(b"\n")[3:8], 1):
            self.assertTrue(page[int(at[:10]):].startswith(b"%d 0 obj" % n), (n, at))
        self.assertEqual(result["receipt"], "scanned to ~/documents/scans/" + target.name)
        self.assertEqual([p.name for p in target.parent.iterdir()], [target.name], "no part file is left")
        scan = self.calls[-1]
        self.assertIn("--device-name=pixma:04A91912_123", scan)
        self.assertEqual(scan[scan.index("--mode") + 1], "Gray")
        self.assertEqual(scan[scan.index("--resolution") + 1], "300")
        self.assertIn("--format=jpeg", scan)

    def test_a_photo_is_color_to_a_jpeg_in_the_pictures_folder_the_user_dirs_name(self):
        (self.home / ".config").mkdir()
        (self.home / ".config/user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/Pictures"\nXDG_DOCUMENTS_DIR="/etc"\n')
        self.options = "    --mode Lineart|Grayscale|24bit Color [Lineart]\n    --resolution 50..1200dpi (in steps of 1) [75]\n"
        first = Path(scanners.scan("photo", "pixma:04A91912_123")["path"])
        self.assertEqual((first.parent, first.suffix), (self.home / "Pictures/scans", ".jpg"))
        self.assertEqual(first.read_bytes(), COLOR_PAGE, "a photo is the JPEG scanimage wrote")
        scan = self.calls[-1]
        self.assertEqual(scan[scan.index("--mode") + 1], "24bit Color")
        self.assertEqual(scan[scan.index("--resolution") + 1], "300")
        second = Path(scanners.scan("photo", "pixma:04A91912_123")["path"])
        self.assertNotEqual(first, second, "a second scan in the same second keeps the first")
        doc = Path(scanners.scan("document", "pixma:04A91912_123")["path"])
        self.assertEqual(doc.parent, self.home / "documents/scans", "a folder outside the home is never written")
        self.assertEqual(self.calls[-1][self.calls[-1].index("--mode") + 1], "Grayscale")

    def test_an_unlisted_device_a_mode_it_lacks_and_a_failed_scan_leave_nothing(self):
        for device in ("net:evil.example:pixma", "v4l:/dev/video0", "-L"):
            with self.subTest(device=device), self.assertRaisesRegex(scanners.Refused, "no longer found"):
                scanners.scan("document", device)
        self.assertFalse(any("--all-options" in c or any(a.startswith("--output-file=") for a in c) for c in self.calls),
                         "an unlisted device is never opened")
        self.options = "    --mode Lineart [Lineart]\n"
        with self.assertRaisesRegex(scanners.Refused, "cannot scan in color"):
            scanners.scan("photo", "pixma:04A91912_123")
        self.options = OPTIONS
        for said, words in (("scanimage: open of device x failed: Device busy", "busy"), ("Error during device I/O", "did not finish"),
                            ("timeout", "in time"), ("junk", "could not be read")):
            self.scan_fails = said
            with self.subTest(said=said), self.assertRaisesRegex(scanners.Refused, words):
                scanners.scan("document", "pixma:04A91912_123")
        self.assertEqual(list((self.home / "documents/scans").iterdir()), [], "a scan cut short leaves no file")

    def test_the_rows_list_is_what_a_scan_is_checked_against_for_five_minutes(self):
        known = self.home / "known"
        known.write_text("%d\n%s" % (time.time(), json.dumps({"scanners": [{"id": "test:0", "name": "frontend-tester"}]})))
        with patch.dict(os.environ, {"SCANNERS_KNOWN": str(known)}):
            scanners.scan("document", "test:0")
            self.assertFalse(any(c[0].startswith("--formatted-device-list=") for c in self.calls), "no second search")
            known.write_text("%d\n%s" % (time.time() - 301, json.dumps({"scanners": [{"id": "test:0", "name": "frontend-tester"}]})))
            with self.assertRaisesRegex(scanners.Refused, "no longer found"):
                scanners.scan("document", "test:0")


class Provider(unittest.TestCase):
    def fixture(self, root):
        """A home on a Linux sway desktop; a scanimage that logs each call, lists test:0 and a webcam, scans a gray page."""
        home = root / "home"
        bin_dir = root / "bin"
        bin_dir.mkdir()
        (home / ".config/spark-shell").mkdir(parents=True)
        (home / ".config/spark-shell/config").write_text("DESKTOP=sway\n")
        (root / "os-release").write_text("ID=fixture\n")
        (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")
        (bin_dir / "scanimage").write_text("#!" + sys.executable + "\n" + '''import os, sys
from pathlib import Path
with open(os.environ["SCAN_TEST_LOG"], "a") as f: f.write(" ".join(sys.argv[1:]) + "\\n")
a = sys.argv[1:]
if os.environ.get("SCAN_TEST_FAIL"): sys.exit(1)
if a[0].startswith("--formatted-device-list="):
    import time; time.sleep(float(os.environ.get("SCAN_TEST_SLEEP", "0")))
    for d in ("test:0", "Noname", "frontend-tester"), ("v4l:/dev/video0", "Noname", "cam"):
        sys.stdout.write(a[0].split("=", 1)[1].replace("%d", d[0]).replace("%v", d[1]).replace("%m", d[2]).replace("%n", "\\n"))
elif "--all-options" in a: print("    --mode Gray|Color [Gray]\\n    --resolution 1..1200dpi (in steps of 1) [50]")
else: Path(next(x.split("=", 1)[1] for x in a if x.startswith("--output-file="))).write_bytes(GRAY_PAGE)
'''.replace("GRAY_PAGE", repr(GRAY_PAGE)))
        for path in bin_dir.iterdir():
            path.chmod(0o755)
        log = root / "scanimage.log"
        env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"], "HOME": str(home),
               "XDG_CONFIG_HOME": str(home / ".config"), "XDG_STATE_HOME": str(home / ".local/state"),
               "XDG_CACHE_HOME": str(home / ".cache"), "SPARK_OS_RELEASE": str(root / "os-release"),
               "SCAN_TEST_LOG": str(log), "SPARK_SHELL_NO_APPLY": "1"}
        return home, log, env

    def rpc(self, env, method, params):
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        out = subprocess.run([str(REPO / "spark-shell"), "provide", "scanners"], input=session(payload), text=True,
                             capture_output=True, env=env, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return next(json.loads(line) for line in out.stdout.splitlines() if json.loads(line).get("id") == 1)

    def initialize(self, env):
        """Seconds until the provider answers initialize, and its answer."""
        started = time.monotonic()
        with subprocess.Popen([str(REPO / "spark-shell"), "provide", "scanners"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env) as provider:
            try:
                provider.stdin.write(session())
                provider.stdin.flush()
                line = provider.stdout.readline()
                took = time.monotonic() - started
            finally:
                provider.kill()
        return took, json.loads(line)["result"]

    def test_a_slow_list_leaves_initialize_within_the_dialogs_wait(self):
        """scanimage -L took 8.4 s on the box; the dialog waits T_INIT for initialize and dropped the section past it."""
        wait = int(re.search(r"T_INIT: Duration = Duration::from_secs\((\d+)\)",
                             (REPO / "component/dialog/src/mcp.rs").read_text()).group(1))
        with tempfile.TemporaryDirectory() as tmp:
            home, log, env = self.fixture(Path(tmp))
            env["SCAN_TEST_SLEEP"] = str(wait + 3)
            took, first = self.initialize(env)
            self.assertLess(took, wait, "initialize waited for the list")
            self.assertEqual(first["serverInfo"]["title"], "", "the title comes with the rows")
            self.assertFalse(log.exists(), "initialize asked SANE for the list")
            print("scanners answered initialize in %.2f s, the list %d s away, T_INIT %d s" % (took, wait + 3, wait), file=sys.stderr)
            del env["SCAN_TEST_SLEEP"]
            rows = json.loads(self.rpc(env, "resources/read", {"uri": "spark-shell://scanners/rows"})["result"]["contents"][0]["text"])
            self.assertEqual(rows["state"], "1 scanner")
            took, again = self.initialize(env)
            self.assertEqual(again["serverInfo"]["title"], "1 scanner", "a kept list names the scanners at once")

    def test_rows_tools_and_a_scan_from_a_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, log, env = self.fixture(Path(tmp))
            rpc = lambda method, params: self.rpc(env, method, params)
            tools = {t["name"]: t for t in rpc("tools/list", {})["result"]["tools"]}
            self.assertEqual(sorted(tools), ["scanners_document", "scanners_find", "scanners_photo"])
            self.assertTrue(tools["scanners_find"]["annotations"]["readOnlyHint"])
            self.assertFalse(tools["scanners_document"]["annotations"]["readOnlyHint"])
            rows = json.loads(rpc("resources/read", {"uri": "spark-shell://scanners/rows"})["result"]["contents"][0]["text"])["rows"]
            said = [r["text"] for r in rows]
            self.assertEqual(said, ["scan a document with frontend-tester", "scan a photo with frontend-tester", "look for scanners again"])
            self.assertEqual(rows[0]["tool"], {"name": "scanners_document", "arguments": {"scanner": "test:0"}})
            found = rpc("tools/call", {"name": "scanners_find", "arguments": {}})["result"]
            self.assertFalse(found.get("isError"), found)
            self.assertIn("1 scanner found", json.dumps(found))
            asked = rpc("tools/call", {"name": "scanners_document", "arguments": {"scanner": "test:0"}})
            self.assertIn("authorization", json.dumps(asked), "a model's scan waits for a person")
            self.assertFalse((home / "documents/scans").exists())
            out = subprocess.run([str(REPO / "spark-shell"), "panel", "scanners", "document", "test:0"], text=True,
                                 capture_output=True, env=env, timeout=30)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            made = list((home / "documents/scans").iterdir())
            self.assertEqual(len(made), 1)
            self.assertIn("scanned to ~/documents/scans/" + made[0].name, out.stdout)
            self.assertTrue(made[0].read_bytes().startswith(b"%PDF-1.4"))
            self.assertIn(GRAY_PAGE, made[0].read_bytes())
            scans = [line for line in log.read_text().splitlines() if "--output-file=" in line]
            self.assertEqual(len(scans), 1)
            self.assertIn("--mode Gray --resolution 300 --format=jpeg", scans[0])
            env["SCAN_TEST_FAIL"] = "1"
            asked = lambda: sum(line.startswith("--formatted-device-list=") for line in log.read_text().splitlines())
            before = asked()
            found = rpc("tools/call", {"name": "scanners_find", "arguments": {}})["result"]
            self.assertIn("could not be listed", json.dumps(found))
            for _ in range(2):
                rows = json.loads(rpc("resources/read", {"uri": "spark-shell://scanners/rows"})["result"]["contents"][0]["text"])["rows"]
                self.assertEqual([r["text"] for r in rows], ["the scanners could not be listed", "look for scanners again"])
            self.assertEqual(asked(), before + 1, "a failed list is kept as the list is: the dialog's reads never ask SANE again")


def stuck_sane():
    """Ubuntu 26.04's SANE 1.4.0, its version when it is: after a color page from its test backend, scanimage is now
    and then left with one thread, waiting for good on the dynamic loader's lock (ld-linux, by /proc maps) that the
    backend's reader thread held when it went (lab runs 47665678345 and 47666013070: up to 3 photos in 5 on some
    runners, none under strace, PNM as JPEG). Nothing when SANE is another."""
    try:
        release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    except OSError:
        return ""
    if release.get("ID") != "ubuntu" or release.get("VERSION_ID", "").strip('"') != "26.04":
        return ""
    version = subprocess.run(["dpkg-query", "-W", "-f=${Version}", "libsane1"], capture_output=True, text=True).stdout.strip()
    return version if version.startswith("1.4.0") else ""


class RealSane(unittest.TestCase):
    """This family's own scanimage and SANE's test scanner: a document and a photo scanned for real (the desktop rows)."""

    def test_a_document_and_a_photo_from_sanes_test_scanner(self):
        if not shutil.which("scanimage"):
            self.skipTest("no scanimage here")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sane").mkdir()
            (root / "sane/dll.conf").write_text("test\n")
            env = {**os.environ, "HOME": str(root / "home"), "XDG_CONFIG_HOME": str(root / "home/.config"),
                   "SANE_CONFIG_DIR": str(root / "sane")}
            env.pop("SCANNERS_KNOWN", None)
            listed = subprocess.run([sys.executable, "-I", str(REPO / "lib/scanners.py"), "status"], text=True,
                                    capture_output=True, env=env, timeout=60)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            ids = [s["id"] for s in json.loads(listed.stdout)["scanners"]]
            if "test:0" not in ids:
                self.skipTest("SANE's test backend is not installed here: %s" % ids)
            stuck = stuck_sane()
            for kind, head in (("document", b"%PDF"), ("photo", b"\xff\xd8\xff")):
                with self.subTest(kind=kind):
                    if kind == "photo" and stuck:
                        self.skipTest("Ubuntu 26.04's SANE (libsane1 %s): its test scanner leaves scanimage deadlocked after a "
                                      "color page now and then, on the dynamic loader's lock; the document scanned" % stuck)
                    out = subprocess.run([sys.executable, "-I", str(REPO / "lib/scanners.py"), kind, "test:0"], text=True,
                                         capture_output=True, env=env, timeout=120)
                    self.assertEqual(out.returncode, 0, out.stderr)
                    made = Path(json.loads(out.stdout)["path"])
                    self.assertTrue(made.read_bytes().startswith(head), made)
                    if kind == "document":   # SANE's gray JPEG, one component, and the PDF says gray
                        page = made.read_bytes()
                        self.assertIn(b"/ColorSpace /DeviceGray", page)
                        sof = re.search(rb"\xff[\xc0-\xc2]..\x08....(.)", page[page.index(b"\xff\xd8"):], re.S)
                        self.assertEqual(sof[1], b"\x01", "the test scanner scanned in gray")
                    self.assertEqual(sorted(p.name for p in made.parent.iterdir()), [made.name], "no part file is left")
            print("scanned a document%s through %s" % ("" if stuck else " and a photo", subprocess.run(
                ["scanimage", "--version"], text=True, capture_output=True).stdout.strip()), file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
