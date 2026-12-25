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
PNG_PAGE = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + bytes(17) + b"\x00\x00\x00\x00IEND\xaeB`\x82"


def formatted(fmt, devices):
    """What scanimage --formatted-device-list prints: the format once a device, its words as the device gave them."""
    words = {"%n": lambda d: "\n", "%d": lambda d: d[0], "%v": lambda d: d[1], "%m": lambda d: d[2]}
    return "".join(re.sub("%[ndvm]", lambda m: words[m[0]](d), fmt) for d in devices)
FEEDER_OPTION = "    --source Flatbed|ADF|ADF Duplex [Flatbed]\n        Selects the scan source.\n"
OPTIONS = ("All options specific to device `x':\n  Standard:\n"
           "    --resolution 75|100|150|200|300|400|600|1200dpi [300]\n        Sets the resolution.\n"
           "    --mode Color|Gray [Color]\n        Selects the scan mode.\n")


def soon():
    """A call's end, as main() sets it."""
    return time.monotonic() + scanners.CALL_SECONDS


def pages_of(pdf):
    return scanners.page_count(Path(pdf).read_bytes())


class Run:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class Library(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.listed = LISTED
        self.options = OPTIONS
        self.scan_fails = ""
        self.feeder = None      # the sheets in the feeder, when the scanner has one
        self.feed_cut = None    # the sheets a feeder run gives before the call's time runs out
        self.cancel_at = None   # the scan a person cancels, by its count
        self.scans = 0
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.home)]))
        (self.home / "run").mkdir(mode=0o700)
        for patcher in (patch.object(scanners, "scanimage", self.scanimage),
                        patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config"),
                                                "XDG_RUNTIME_DIR": str(self.home / "run")}),
                        patch.object(Path, "home", lambda: self.home)):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop("SCANNERS_KNOWN", None)

    def scanimage(self, *args, seconds):
        self.calls.append(args)
        if args[0].startswith("--formatted-device-list="):
            return Run(stdout=formatted(args[0].partition("=")[2], self.listed))
        if "--all-options" in args:
            device = next(a.partition("=")[2] for a in args if a.startswith("--device-name="))
            if getattr(self, "answers", None) is not None and device not in self.answers:
                return Run(1, stderr="scanimage: open of device %s failed: Invalid argument\n" % device)
            return Run(stdout=self.options + (FEEDER_OPTION if self.feeder is not None else ""))
        self.scans += 1
        if any(a.startswith("--batch=") for a in args):
            return self.feed(args)
        if self.scans == self.cancel_at:
            raise scanners.Cancelled("the scan was cancelled")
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

    def feed(self, args):
        """scanimage --batch on the feeder: a page a sheet, written whole, until the feeder is empty or time runs out."""
        pattern = next(a.partition("=")[2] for a in args if a.startswith("--batch="))
        number = int(next(a.partition("=")[2] for a in args if a.startswith("--batch-start=")))
        if not self.feeder:
            return Run(7, stderr="scanimage: sane_start: Document feeder out of documents\n")
        given = 0
        while self.feeder:
            if given == self.feed_cut:
                Path(pattern % number + ".part").write_bytes(b"half a sheet")
                raise scanners.TimedOut("the scanner did not answer in time")
            Path(pattern % number).write_bytes(self.feeder.pop(0))
            number, given = number + 1, given + 1
            if self.scans == self.cancel_at:   # a person cancels after the first sheet
                raise scanners.Cancelled("the scan was cancelled")
        return Run(stderr="scanimage: sane_start: Document feeder out of documents\nBatch terminated, %d pages scanned\n" % given)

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

    def test_one_scanner_found_three_ways_is_one_row_escl_first(self):
        # a Debian VM, 2026-12-25: scanimage -L listed one test scanner by airscan's eSCL and WSD and by SANE's eSCL
        #   device `airscan:w1:Impressora Teste' is a WSD Impressora Teste ip=192.0.2.40 scanner
        #   device `airscan:e0:Impressora Teste' is a eSCL Impressora Teste ip=192.0.2.40 scanner
        #   device `escl:http://192.0.2.40:8080' is a Impressora Teste flatbed scanner
        wsd, escl_airscan = ("airscan:w1:Impressora Teste", "WSD", "Impressora Teste"), ("airscan:e0:Impressora Teste", "eSCL", "Impressora Teste")
        sane_escl = ("escl:http://192.0.2.40:8080", "Impressora", "Impressora Teste")
        self.listed = [wsd, escl_airscan, sane_escl, LISTED[3]]
        self.assertEqual([s["id"] for s in scanners.status()["scanners"]], ["airscan:e0:Impressora Teste", "pixma:04A91912_123"])
        self.listed = [wsd, sane_escl]
        self.assertEqual([s["id"] for s in scanners.status()["scanners"]], ["escl:http://192.0.2.40:8080"], "eSCL before WSD")
        self.listed = [wsd]
        self.assertEqual([s["id"] for s in scanners.status()["scanners"]], ["airscan:w1:Impressora Teste"], "WSD alone stays")

    def test_a_scanner_address_is_a_host_or_an_ip_with_a_port_always_in_the_device(self):
        # the VM machine, Debian 13, 2026-12-25: escl takes a device with its port; without one, "Invalid argument"
        self.assertEqual(scanners.addresses("192.0.2.40"),
                         ["escl:http://192.0.2.40:80", "escl:https://192.0.2.40:443", "escl:http://192.0.2.40:8080"])
        self.assertEqual(scanners.addresses("192.0.2.40:8080"), ["escl:http://192.0.2.40:8080", "escl:https://192.0.2.40:8080"])
        self.assertEqual(scanners.addresses("scanner.local"),
                         ["escl:http://scanner.local:80", "escl:https://scanner.local:443", "escl:http://scanner.local:8080"])
        self.assertEqual(scanners.addresses("[2001:db8::40]:8080")[0], "escl:http://[2001:db8::40]:8080")
        self.assertEqual(scanners.addresses("2001:db8::40")[0], "escl:http://[2001:db8::40]:80")
        for bad in ("", "a b", "scanner.local;reboot", "http://scanner.local", "scanner.local/eSCL", "net:evil.example:pixma",
                    "scanner.local:0", "scanner.local:70000", "-x", "../etc", "scanner.local:80:90", "scan\nner"):
            with self.subTest(bad=bad), self.assertRaisesRegex(scanners.Refused, "a scanner's address"):
                scanners.add(bad)
        self.assertEqual(self.calls, [], "a refused address never reaches scanimage")

    def test_an_added_scanner_is_the_first_form_that_answers_kept_in_the_persons_config(self):
        self.listed = [LISTED[3]]
        self.answers = {"escl:http://192.0.2.40:8080"}
        got = scanners.add("192.0.2.40")
        self.assertEqual(got, {"receipt": "added 192.0.2.40", "id": "escl:http://192.0.2.40:8080"})
        self.assertEqual([a[0] for a in self.calls], ["--device-name=escl:http://192.0.2.40:80", "--device-name=escl:https://192.0.2.40:443",
                                                      "--device-name=escl:http://192.0.2.40:8080"])
        kept = self.home / ".config/spark-shell/scanners.json"
        self.assertEqual(json.loads(kept.read_text()), [{"id": "escl:http://192.0.2.40:8080", "name": "192.0.2.40"}])
        self.assertEqual(scanners.status()["scanners"], [{"id": "pixma:04A91912_123", "name": "CANON CanoScan LiDE 400"},
                         {"id": "escl:http://192.0.2.40:8080", "name": "192.0.2.40", "kept": True, "answers": True}])
        self.assertEqual(scanners.prepare("document", "escl:http://192.0.2.40:8080")["device"], "escl:http://192.0.2.40:8080")
        with self.assertRaisesRegex(scanners.Refused, "added already"):
            scanners.add("192.0.2.40")
        # off: a fact on its row, never a failure of the list
        self.answers = set()
        self.assertEqual(scanners.status()["scanners"][1]["answers"], False)
        with self.assertRaisesRegex(scanners.Refused, "^no scanner answered at 192.0.2.41$"):
            scanners.add("192.0.2.41")
        self.assertEqual(len(json.loads(kept.read_text())), 1, "a scanner that never answered is not kept")
        # forget: only one added by address
        with self.assertRaisesRegex(scanners.Refused, "not added by its address"):
            scanners.forget("pixma:04A91912_123")
        self.assertEqual(scanners.forget("escl:http://192.0.2.40:8080"), {"receipt": "forgot 192.0.2.40"})
        self.assertEqual(json.loads(kept.read_text()), [])

    def test_a_kept_list_someone_else_wrote_opens_no_other_backend(self):
        kept = self.home / ".config/spark-shell/scanners.json"
        kept.parent.mkdir(parents=True)
        kept.write_text(json.dumps([{"id": "net:evil.example:pixma", "name": "x"}, {"id": "escl:http://192.0.2.40:80/x", "name": "y"},
                                    {"id": "escl:http://192.0.2.40:80", "name": "ok"}]))
        self.assertEqual([item["id"] for item in scanners.added()], ["escl:http://192.0.2.40:80"])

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
        result = scanners.document("pixma:04A91912_123", soon())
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
        first = Path(scanners.photo("pixma:04A91912_123", "jpeg", soon())["path"])
        self.assertEqual((first.parent, first.suffix), (self.home / "Pictures/scans", ".jpg"))
        self.assertEqual(first.read_bytes(), COLOR_PAGE, "a photo is the JPEG scanimage wrote")
        scan = self.calls[-1]
        self.assertEqual(scan[scan.index("--mode") + 1], "24bit Color")
        self.assertEqual(scan[scan.index("--resolution") + 1], "300")
        second = Path(scanners.photo("pixma:04A91912_123", "jpeg", soon())["path"])
        self.assertNotEqual(first, second, "a second scan in the same second keeps the first")
        doc = Path(scanners.document("pixma:04A91912_123", soon())["path"])
        self.assertEqual(doc.parent, self.home / "documents/scans", "a folder outside the home is never written")
        self.assertEqual(self.calls[-1][self.calls[-1].index("--mode") + 1], "Grayscale")

    def test_an_unlisted_device_a_mode_it_lacks_and_a_failed_scan_leave_nothing(self):
        for device in ("net:evil.example:pixma", "v4l:/dev/video0", "-L"):
            with self.subTest(device=device), self.assertRaisesRegex(scanners.Refused, "no longer found"):
                scanners.document(device, soon())
        self.assertFalse(any("--all-options" in c or any(a.startswith("--output-file=") for a in c) for c in self.calls),
                         "an unlisted device is never opened")
        self.options = "    --mode Lineart [Lineart]\n"
        with self.assertRaisesRegex(scanners.Refused, "cannot scan in color"):
            scanners.photo("pixma:04A91912_123", "jpeg", soon())
        self.options = OPTIONS
        for said, words in (("scanimage: open of device x failed: Device busy", "busy"), ("Error during device I/O", "did not finish"),
                            ("timeout", "in time"), ("junk", "could not be read")):
            self.scan_fails = said
            with self.subTest(said=said), self.assertRaisesRegex(scanners.Refused, words):
                scanners.document("pixma:04A91912_123", soon())
        self.assertEqual(list((self.home / "documents/scans").iterdir()), [], "a scan cut short leaves no file")

    def test_the_rows_list_is_what_a_scan_is_checked_against_for_five_minutes(self):
        known = self.home / "known"
        known.write_text("%d\n%s" % (time.time(), json.dumps({"scanners": [{"id": "test:0", "name": "frontend-tester"}]})))
        with patch.dict(os.environ, {"SCANNERS_KNOWN": str(known)}):
            scanners.document("test:0", soon())
            self.assertFalse(any(c[0].startswith("--formatted-device-list=") for c in self.calls), "no second search")
            known.write_text("%d\n%s" % (time.time() - 301, json.dumps({"scanners": [{"id": "test:0", "name": "frontend-tester"}]})))
            with self.assertRaisesRegex(scanners.Refused, "no longer found"):
                scanners.document("test:0", soon())

    def test_pages_from_the_glass_are_one_pdf_until_it_is_saved(self):
        first = scanners.document("pixma:04A91912_123", soon())
        doc = Path(first["path"])
        self.assertEqual((first["receipt"], pages_of(doc)), ("scanned to ~/documents/scans/" + doc.name, 1))
        self.assertEqual(scanners.batch_state(), {"scanner": "pixma:04A91912_123", "pages": 1})
        added = scanners.add_pages("pixma:04A91912_123", soon())
        self.assertEqual(added["receipt"], "added 1 page to ~/documents/scans/%s, 2 in all" % doc.name)
        scanners.add_pages("pixma:04A91912_123", soon())
        self.assertEqual(pages_of(doc), 3, "three presses, one PDF of three pages")
        self.assertEqual(doc.read_bytes().count(GRAY_PAGE), 3)
        self.assertEqual([p.name for p in doc.parent.iterdir()], [doc.name], "one file, no part")
        with self.assertRaisesRegex(scanners.Refused, "another scanner"):
            scanners.add_pages("airscan:e0:HP DeskJet 2800 series [0A1B2C]", soon())
        self.assertEqual(scanners.save()["receipt"], "saved ~/documents/scans/%s, 3 pages" % doc.name)
        self.assertEqual(scanners.batch_state(), {})
        self.assertFalse((self.home / "run/spark-shell/scan").exists(), "the pages go when the document is saved")
        with self.assertRaisesRegex(scanners.Refused, "no document is being scanned"):
            scanners.add_pages("pixma:04A91912_123", soon())

    def test_the_batch_is_private_and_ends_when_its_document_changes_or_a_new_one_starts(self):
        doc = Path(scanners.document("pixma:04A91912_123", soon())["path"])
        folder = self.home / "run/spark-shell/scan"
        self.assertEqual(oct(folder.stat().st_mode & 0o777), "0o700")
        second = Path(scanners.document("pixma:04A91912_123", soon())["path"])
        self.assertEqual((pages_of(doc), pages_of(second)), (1, 1), "a new document leaves the last one whole")
        second.write_bytes(second.read_bytes() + b"% an edit\n")
        with self.assertRaisesRegex(scanners.Refused, "no document is being scanned"):
            scanners.add_pages("pixma:04A91912_123", soon())
        self.assertFalse(folder.exists(), "a batch whose document changed is dropped, the document left as it is")
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            third = Path(scanners.document("pixma:04A91912_123", soon())["path"])
            self.assertEqual((pages_of(third), scanners.batch_state()), (1, {}), "with no runtime folder a document is one press")

    def test_the_feeder_gives_every_sheet_and_an_empty_one_scans_the_glass(self):
        self.feeder = [GRAY_PAGE] * 4
        result = scanners.document("pixma:04A91912_123", soon())
        self.assertEqual((result["pages"], pages_of(result["path"])), (4, 4))
        self.assertTrue(result["receipt"].startswith("scanned 4 pages to ~/documents/scans/"))
        feed = self.calls[-1]
        self.assertEqual(feed[feed.index("--source") + 1], "ADF", "one side of each sheet: not the duplex feeder")
        self.feeder = [GRAY_PAGE] * 2
        self.assertTrue(scanners.add_pages("pixma:04A91912_123", soon())["receipt"].endswith(", 6 in all"))
        glass = scanners.add_pages("pixma:04A91912_123", soon())
        self.assertEqual(glass["pages"], 7, "an empty feeder: the page on the glass")
        self.assertEqual(self.calls[-1][self.calls[-1].index("--source") + 1], "Flatbed")
        self.options = OPTIONS.replace("Standard:\n", "Standard:\n    --source ADF Front|ADF Duplex [ADF Front]\n")
        self.feeder = None
        with self.assertRaisesRegex(scanners.Refused, "the feeder is empty"):
            scanners.add_pages("pixma:04A91912_123", soon())
        self.assertEqual(pages_of(glass["path"]), 7, "a press that scanned nothing leaves the document")

    def test_a_feeder_run_cut_by_time_keeps_its_whole_pages_and_says_so(self):
        self.feeder, self.feed_cut = [GRAY_PAGE] * 5, 3
        result = scanners.document("pixma:04A91912_123", soon())
        self.assertEqual(pages_of(result["path"]), 3)
        self.assertIn("the feeder stopped there", result["receipt"])
        self.assertEqual(sorted(p.name for p in (self.home / "run/spark-shell/scan").iterdir()),
                         ["batch.json", "page-0001.jpg", "page-0002.jpg", "page-0003.jpg"], "the half sheet is gone")
        self.feeder, self.feed_cut = [GRAY_PAGE, b"a sheet that is no JPEG", GRAY_PAGE], None
        added = scanners.add_pages("pixma:04A91912_123", soon())
        self.assertEqual(added["pages"], 4, "a broken sheet ends the pages taken; the ones after it are left out")
        self.assertEqual(sorted(p.name for p in (self.home / "run/spark-shell/scan").iterdir())[-1], "page-0004.jpg")

    def test_a_document_that_does_not_count_back_its_pages_is_not_written(self):
        with patch.object(scanners, "pdf_of_pages", lambda pages, dpi: b"%PDF-1.4\n%%EOF\n"):
            with self.assertRaisesRegex(scanners.Refused, "could not be written whole"):
                scanners.document("pixma:04A91912_123", soon())
        self.assertEqual(list((self.home / "documents/scans").iterdir()), [])
        self.assertEqual(scanners.batch_state(), {})

    def test_a_cancel_leaves_the_document_as_it_was(self):
        self.cancel_at = 1
        with self.assertRaises(scanners.Cancelled):
            scanners.document("pixma:04A91912_123", soon())
        self.assertEqual(list((self.home / "documents/scans").iterdir()), [], "a first page cancelled: no file at all")
        self.assertFalse((self.home / "run/spark-shell/scan").exists())
        self.cancel_at = None
        doc = Path(scanners.document("pixma:04A91912_123", soon())["path"])
        for feeder in (None, [GRAY_PAGE] * 3):
            with self.subTest(feeder=bool(feeder)):
                self.feeder = feeder
                before = doc.read_bytes()
                self.cancel_at = self.scans + 1
                with self.assertRaises(scanners.Cancelled):
                    scanners.add_pages("pixma:04A91912_123", soon())
                self.assertEqual(doc.read_bytes(), before, "a cancelled page adds nothing")
                self.assertEqual((scanners.batch_state()["pages"], pages_of(doc)), (1, 1))
                self.assertEqual(sorted(p.name for p in doc.parent.iterdir()), [doc.name])
                self.assertEqual(sorted(p.name for p in (self.home / "run/spark-shell/scan").iterdir()),
                                 ["batch.json", "page-0001.jpg"], "the cancelled pages are gone")

    def test_a_photo_as_png_is_a_whole_png(self):
        png = PNG_PAGE
        real = self.scanimage

        def scanimage(*args, seconds):
            if "--format=png" in args:
                out = next(a.partition("=")[2] for a in args if a.startswith("--output-file="))
                Path(out).write_bytes(self.png)
                return Run()
            return real(*args, seconds=seconds)
        self.png = png
        with patch.object(scanners, "scanimage", scanimage):
            made = Path(scanners.photo("pixma:04A91912_123", "png", soon())["path"])
            self.assertEqual((made.parent, made.suffix, made.read_bytes()), (self.home / "pictures/scans", ".png", png))
            self.png = png[:-12]
            with self.assertRaisesRegex(scanners.Refused, "could not be read"):
                scanners.photo("pixma:04A91912_123", "png", soon())
        self.assertEqual([p.name for p in made.parent.iterdir()], [made.name], "a cut PNG leaves nothing")
        with self.assertRaisesRegex(scanners.Refused, "scanners take"):
            scanners.act(["photo", "pixma:04A91912_123", "tiff"], soon())

    def test_discard_moves_the_document_to_the_trash(self):
        doc = Path(scanners.document("pixma:04A91912_123", soon())["path"])
        trashed = []
        with patch.object(scanners, "trash", trashed.append):
            self.assertEqual(scanners.discard()["receipt"], "moved ~/documents/scans/%s to the trash" % doc.name)
        self.assertEqual(trashed, [str(doc)])
        self.assertEqual(scanners.batch_state(), {})
        with self.assertRaisesRegex(scanners.Refused, "no document is being scanned"):
            scanners.discard()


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
elif "--all-options" in a:
    if os.environ.get("SCAN_TEST_OFF") and any(os.environ["SCAN_TEST_OFF"] in x for x in a): sys.exit(1)
    print("    --mode Gray|Color [Gray]\\n    --resolution 1..1200dpi (in steps of 1) [50]")
else: Path(next(x.split("=", 1)[1] for x in a if x.startswith("--output-file="))).write_bytes(PNG_PAGE if "--format=png" in a else GRAY_PAGE)
'''.replace("GRAY_PAGE", repr(GRAY_PAGE)).replace("PNG_PAGE", repr(PNG_PAGE)))
        for path in bin_dir.iterdir():
            path.chmod(0o755)
        log = root / "scanimage.log"
        env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"], "HOME": str(home),
               "XDG_CONFIG_HOME": str(home / ".config"), "XDG_STATE_HOME": str(home / ".local/state"),
               "XDG_CACHE_HOME": str(home / ".cache"), "SPARK_OS_RELEASE": str(root / "os-release"),
               "SCAN_TEST_LOG": str(log), "SPARK_SHELL_NO_APPLY": "1", "XDG_RUNTIME_DIR": str(root / "run")}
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
            self.assertEqual(sorted(tools), ["scanners_add", "scanners_discard", "scanners_document", "scanners_find", "scanners_forget", "scanners_page",
                                             "scanners_photo", "scanners_save"])
            self.assertTrue(tools["scanners_find"]["annotations"]["readOnlyHint"])
            self.assertFalse(tools["scanners_document"]["annotations"]["readOnlyHint"])
            rows = json.loads(rpc("resources/read", {"uri": "spark-shell://scanners/rows"})["result"]["contents"][0]["text"])["rows"]
            said = [r["text"] for r in rows]   # group four: a row a scanner, its page asks what to scan
            self.assertEqual(said, ["frontend-tester", "add by address", "find scanners"])
            self.assertEqual(rows[1]["tool"], {"name": "scanners_add", "arguments": {}, "ask": ["address"]})   # as a printer's
            self.assertEqual((rows[0]["tool"], rows[0]["children"]), (None, "spark-shell://scanners/rows/scanner/dGVzdDow"))
            page = json.loads(rpc("resources/read", {"uri": rows[0]["children"]})["result"]["contents"][0]["text"])
            self.assertEqual((page["title"], [(r["text"], r["tool"]) for r in page["rows"]]), ("frontend-tester", [
                ("scan a document with frontend-tester", {"name": "scanners_document", "arguments": {"scanner": "test:0"}}),
                ("scan a photo with frontend-tester", {"name": "scanners_photo", "arguments": {"scanner": "test:0"}})]))
            found = rpc("tools/call", {"name": "scanners_find", "arguments": {}})["result"]
            self.assertFalse(found.get("isError"), found)
            self.assertIn("1 scanner found", json.dumps(found))
            asked = rpc("tools/call", {"name": "scanners_document", "arguments": {"scanner": "test:0"}})
            self.assertIn("authorization", json.dumps(asked), "a model's scan waits for a person")
            asked = rpc("tools/call", {"name": "scanners_add", "arguments": {"address": "192.0.2.40"}})
            self.assertIn("authorization", json.dumps(asked), "a model's add waits for a person")
            self.assertFalse((home / ".config/spark-shell/scanners.json").exists())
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
                self.assertEqual([r["text"] for r in rows], ["the scanners could not be listed", "add by address", "find scanners"])
            self.assertEqual(asked(), before + 1, "a failed list is kept as the list is: the dialog's reads never ask SANE again")

    def test_a_scanner_added_by_address_opens_says_when_off_and_is_forgotten(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, log, env = self.fixture(Path(tmp))
            (Path(tmp) / "run").mkdir(mode=0o700)
            panel = lambda *words: subprocess.run([str(REPO / "spark-shell"), "panel", "scanners", *words], text=True,
                                                  capture_output=True, env=env, timeout=30)
            rows = lambda: json.loads(self.rpc(env, "resources/read", {"uri": "spark-shell://scanners/rows"})["result"]["contents"][0]["text"])["rows"]
            env["SCAN_TEST_OFF"] = ":80"   # http on 80 is not it, https on 443 answers
            out = panel("add", "192.0.2.40")
            self.assertEqual((out.returncode, out.stdout.strip()), (0, "added 192.0.2.40"), out.stderr)
            self.assertEqual(json.loads((home / ".config/spark-shell/scanners.json").read_text()),
                             [{"id": "escl:https://192.0.2.40:443", "name": "192.0.2.40"}])
            self.assertFalse(any("sudo" in line or "pkexec" in line for line in log.read_text().splitlines()))
            got = rows()
            self.assertEqual([r["text"] for r in got], ["frontend-tester", "192.0.2.40", "add by address", "find scanners"])
            kept = got[1]
            self.assertEqual((kept["children"] is not None, kept["more"]), (True, [{"name": "scanners_forget", "arguments": {"scanner": "escl:https://192.0.2.40:443"}, "said": "forget"}]))
            # off: a fact on its row, forget beside it, no failure of the list
            env["SCAN_TEST_OFF"] = "192.0.2.40"
            self.assertEqual(panel("find").returncode, 0)
            kept = rows()[1]
            self.assertEqual((kept["text"], kept["columns"], kept.get("children"), kept["row_kind"], kept["more"][0]["name"]),
                             ("192.0.2.40", ["not answering"], None, "fact", "scanners_forget"))
            out = panel("forget", "escl:https://192.0.2.40:443")
            self.assertEqual((out.returncode, out.stdout.strip()), (0, "forgot 192.0.2.40"), out.stderr)
            self.assertEqual([r["text"] for r in rows()], ["frontend-tester", "add by address", "find scanners"])
            out = panel("add", "192.0.2.40; reboot")
            self.assertEqual(out.returncode, 1)
            self.assertIn("a scanner's address", out.stdout + out.stderr)

    def test_the_page_rows_and_the_photos_png_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, log, env = self.fixture(Path(tmp))
            (Path(tmp) / "run").mkdir(mode=0o700)
            panel = lambda *words: subprocess.run([str(REPO / "spark-shell"), "panel", "scanners", *words], text=True,
                                                  capture_output=True, env=env, timeout=30)
            rows = lambda: json.loads(self.rpc(env, "resources/read", {"uri": "spark-shell://scanners/rows"})["result"]["contents"][0]["text"])["rows"]
            page = lambda: json.loads(self.rpc(env, "resources/read", {"uri": rows()[0]["children"]})["result"]["contents"][0]["text"])["rows"]
            photo = page()[1]
            self.assertEqual(photo["more"], [{"name": "scanners_photo", "arguments": {"scanner": "test:0", "format": "png"}, "said": "scan as png"}])
            out = panel("photo", "test:0 format=png")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            made = next((home / "pictures/scans").iterdir())
            self.assertEqual((made.suffix, made.read_bytes()), (".png", PNG_PAGE))
            self.assertEqual(panel("photo", "test:0").returncode, 0, "Enter on the row: a JPEG, as before")
            self.assertEqual(sorted(p.suffix for p in (home / "pictures/scans").iterdir()), [".jpg", ".png"])
            self.assertEqual(panel("document", "test:0").returncode, 0)
            said = [(r["text"], r["tool"], r["columns"]) for r in rows()]   # under the scanner, the count the value of add a page
            self.assertEqual(said[1:4], [("add a page", {"name": "scanners_page", "arguments": {"scanner": "test:0"}}, ["1"]),
                                         ("save the document", {"name": "scanners_save", "arguments": {}}, []),
                                         ("move to trash", {"name": "scanners_discard", "arguments": {}}, [])])
            out = panel("page", "test:0")
            self.assertIn(", 2 in all", out.stdout, out.stderr)
            doc = next((home / "documents/scans").iterdir())
            self.assertEqual(scanners.page_count(doc.read_bytes()), 2)
            self.assertIn("2 pages", panel("save").stdout)
            self.assertEqual([r["text"] for r in rows()], ["frontend-tester", "add by address", "find scanners"], "a saved document leaves the page rows")


def stuck_sane():
    """SANE 1.4.0, its version when it is: after a color page from its test backend, scanimage is now and then left
    with one thread, waiting for good on the dynamic loader's lock (ld-linux, by /proc maps) that the backend's
    reader thread held when it went (lab runs 47665678345 and 47666013070 on Ubuntu 26.04: up to 3 photos in 5 on
    some runners, none under strace, PNM as JPEG). Known two ways, either one enough:
    - scanimage's own "backend version", whatever the family: Arch's 1.4.0 did the same once (2026-12-12, run
      49012960207), and Fedora and Void ship it too;
    - the libsane1 package where dpkg has one: Ubuntu 26.04's scanimage says "1.2.1-debian; backend version 1.2.1"
      over a libsane1 of 1.4.0, so the first way alone stopped knowing that row, and its photo hung again
      (2026-12-13, job 151168080104) one day after this check was made to read scanimage alone.
    Nothing when SANE is another."""
    try:
        said = subprocess.run(["scanimage", "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        said = ""
    version = re.search(r"backend version (\S+)", said)
    if version and version.group(1).startswith("1.4.0"):
        return version.group(1)
    try:
        package = subprocess.run(["dpkg-query", "-W", "-f=${Version}", "libsane1"], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        package = ""
    return "libsane1 " + package if package.startswith("1.4.0") else ""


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
            (root / "run").mkdir(mode=0o700)
            env["XDG_RUNTIME_DIR"] = str(root / "run")
            for words, whole in ((["document"], lambda data: scanners.page_count(data) > 1), (["photo"], scanners.whole_jpeg),
                                 (["photo", "png"], scanners.whole_png)):
                with self.subTest(words=words):
                    if words[0] == "photo" and stuck:
                        self.skipTest("SANE %s: its test scanner leaves scanimage deadlocked after a color page now and then, "
                                      "on the dynamic loader's lock; the document scanned" % stuck)
                    out = subprocess.run([sys.executable, "-I", str(REPO / "lib/scanners.py"), words[0], "test:0", *words[1:]],
                                         text=True, capture_output=True, env=env, timeout=120)
                    self.assertEqual(out.returncode, 0, out.stderr)
                    made = Path(json.loads(out.stdout)["path"])
                    self.assertTrue(whole(made.read_bytes()), made)
                    if words == ["document"]:   # the test scanner's feeder, every sheet a gray JPEG and the PDF says gray
                        page = made.read_bytes()
                        self.assertNotIn(b"/DeviceRGB", page)
                        sof = re.search(rb"\xff[\xc0-\xc2]..\x08....(.)", page[page.index(b"\xff\xd8"):], re.S)
                        self.assertEqual(sof[1], b"\x01", "the test scanner scanned in gray")
                        print("the test scanner's feeder gave %d pages" % scanners.page_count(page), file=sys.stderr)
                    self.assertEqual(sorted(p.name for p in made.parent.iterdir() if p.name.startswith(".")), [], "no part file is left")
            print("scanned a document%s through %s" % ("" if stuck else ", a JPEG and a PNG photo", subprocess.run(
                ["scanimage", "--version"], text=True, capture_output=True).stdout.strip()), file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
