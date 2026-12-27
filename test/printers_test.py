#!/usr/bin/env python3
"""Printers through CUPS: queue state, discovery, add, remove, test page, the account's preferences, and the provider."""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
spec = importlib.util.spec_from_file_location("printers", REPO / "lib/printers.py")
printers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(printers)

DESKJET = "HP DeskJet 2800 series"
DNSSD = "dnssd://HP%20DeskJet%202800%20series%20%5BA6D4D3%5D._ipp._tcp.local/?uuid=1021d1e4"
BROTHER = "Brother HL-L2350DW series"
IPP_REPLY = b"\x02\x00\x00\x00\x00\x00\x00\x01\x01\x04\x42\x00\x0cprinter-name\x00\x04Hall\x03\n200 application/ipp"


def world():
    """A CUPS with two queues, one job, the printers its backends find and the drivers installed."""
    options = {"PageSize": [["Letter", "A4", "EnvDL", "Custom.WIDTHxHEIGHT"], "Letter"],
               "Duplex": [["None", "DuplexNoTumble", "DuplexTumble"], "None"],
               "ColorModel": [["RGB", "Gray"], "RGB"], "cupsPrintQuality": [["Draft", "Normal", "High"], "Normal"],
               "MediaType": [["Stationery", "Com.hpMatteBrochure", "Com.hpPremiumPlusPhotoPaperGlossyBorderless"], "Stationery"],
               "OutputBin": [["FaceUp"], "FaceUp"]}
    return {
        "queues": {
            "Desk": {"enabled": True, "description": "Front desk", "location": "hall", "alerts": ["media-empty-error", "marker-supply-low-warning"],
                     "model": "HP OfficeJet 9010", "levels": [["black ink", 40], ["color ink", -1]], "uri": "ipp://desk.local/ipp/print",
                     "options": options, "shared": False},
            "Office": {"enabled": True, "description": "", "location": "", "alerts": [], "model": "", "levels": [],
                       "uri": "socket://198.51.100.9:9100", "options": {"PageSize": [["A4"], "A4"]}, "shared": False}},
        "default": "Desk", "jobs": ["Office-42"], "admin": True, "next": 7,
        "devices": [
            {"uri": "socket", "class": "network", "info": "AppSocket/HP JetDirect", "make-and-model": "Unknown"},
            {"uri": DNSSD, "class": "network", "info": DESKJET + " [A6D4D3]", "make-and-model": DESKJET},
            {"uri": "socket://198.51.100.207:9100", "class": "network", "info": DESKJET, "make-and-model": DESKJET},
            {"uri": "ipps://HP%20DeskJet%202800%20series%20%5BA6D4D3%5D._ipps._tcp.local/", "class": "network", "info": DESKJET + " (driverless)", "make-and-model": DESKJET},
            {"uri": "socket://198.51.100.30:9100", "class": "network", "info": BROTHER, "make-and-model": BROTHER},
            {"uri": "usb://Zebra/LP2844?serial=1", "class": "direct", "info": "Zebra LP2844", "make-and-model": "Zebra LP2844"},
            {"uri": "ipp://user:secret@203.0.113.66/ipp/print", "class": "network", "info": "Spy", "make-and-model": "Spy 1"},
            {"uri": "ipp://desk.local/ipp/print", "class": "network", "info": "Front desk", "make-and-model": "HP OfficeJet 9010"}],
        "drivers": [["everywhere", "IPP Everywhere"], ["drv:///sample.drv/dymo.ppd", "DYMO Label Printer"],
                    ["drv:///cupsfilters.drv/pwgrast.ppd", "Generic IPP Everywhere Printer"],
                    ["brother-HLL2350DW-cups-en.ppd", "Brother HL-L2350DW series CUPS"],
                    ["lsb/usr/brother/HL-L2350DW.ppd", "Brother HL-L2350DW for CUPS, recommended"]],
        "calls": []}


class FakeCups:
    """lpstat, lpoptions, lpinfo, lpadmin, lp, cupsenable, cupsdisable and cancel over one state."""

    def __init__(self, state):
        self.s = state

    def run(self, program, args):
        s, args = self.s, list(args)
        s["calls"].append([program, *args])
        queues = s["queues"]
        if program == "lpstat":
            if args == ["-l", "-p"] and s.pop("read_fails", False):
                return 1, "", "lpstat: Bad file descriptor"
            if args == ["-l", "-p"]:
                out = []
                for name, q in queues.items():
                    out.append("printer %s %s" % (name, "is idle.  enabled since today" if q["enabled"] else "disabled since yesterday -"))
                    if not q["enabled"]:
                        out.append("\tPaused")
                    out += ["\tForm mounted:", "\tDescription: " + q["description"],
                            "\tAlerts: " + (" ".join(q["alerts"]) or "none"), "\tLocation: " + q["location"]]
                return (0, "\n".join(out) + "\n", "") if queues else (1, "", "lpstat: No destinations added.")
            if args == ["-d"]:
                return 0, ("system default destination: " + s["default"] if s["default"] else "no system default destination") + "\n", ""
            if args == ["-W", "not-completed", "-u"]:
                return 0, "".join(job + " person 1024 today\n" for job in s["jobs"]), ""
            if args == ["-v"]:
                return 0, "".join("device for %s: %s\n" % (name, q["uri"]) for name, q in queues.items()), ""
        if program == "lpoptions":
            if args[:1] == ["-d"] and args[1] in queues:
                s["default"] = args[1]
                return 0, "", ""
            if args[:1] == ["-p"] and args[1] in queues:
                q = queues[args[1]]
                if args[2:] == []:
                    words = ["device-uri=" + q["uri"], "printer-make-and-model=" + shlex.quote(q["model"])]
                    if q["levels"]:
                        words += ["marker-names=" + ",".join(name.replace(" ", "\\ ") for name, _ in q["levels"]),
                                  "marker-levels=" + ",".join(str(level) for _, level in q["levels"])]
                    return 0, " ".join(words) + "\n", ""
                if args[2:] == ["-l"]:
                    return 0, "".join("%s/%s: %s\n" % (key, key, " ".join(("*" if v == now else "") + v for v in values))
                                      for key, (values, now) in q["options"].items()), ""
                if args[2] == "-o":
                    key, _, value = args[3].partition("=")
                    q["options"][key][1] = value
                    return 0, "", ""
        if program == "lpinfo":
            if args == ["-l", "-v", "--timeout", "5"]:
                return 0, "".join("Device: uri = %s\n        class = %s\n        info = %s\n        make-and-model = %s\n        device-id = \n        location = \n"
                                  % (d["uri"], d["class"], d["info"], d["make-and-model"]) for d in s["devices"]), ""
            if args == ["-m"]:
                if s.get("drivers_refused"):
                    return 1, "", "lpinfo: Forbidden"
                return 0, "".join("%s %s\n" % (ppd, words) for ppd, words in s["drivers"]), ""
        if program == "lpadmin":
            if not s["admin"]:
                return 1, "", "lpadmin: Forbidden"
            if args[:1] == ["-x"] and s.get("remove_fails"):
                return 1, "", "lpadmin: Server busy"
            if args[:1] == ["-x"] and args[1] in queues:
                del queues[args[1]]
                if s["default"] == args[1]:   # CUPS has no default once its default is gone
                    s["default"] = ""
                return 0, "", ""
            if args[:1] == ["-p"] and args[2] == "-E":
                opts = dict(zip(args[3::2], args[4::2]))
                if opts["-m"] == "everywhere" and "unreachable" in opts["-v"]:
                    return 1, "", "lpadmin: Unable to query printer"
                # a driverless queue's model is what the printer says over IPP (ipp_models), none where it says nothing
                model = s.get("ipp_models", {}).get(opts["-v"], "" if opts["-m"] == "everywhere" else opts["-m"])
                queues[args[1]] = {"enabled": True, "description": opts.get("-D", args[1]), "location": "", "alerts": [],
                                   "model": model, "driver": opts["-m"], "levels": [], "uri": opts["-v"], "shared": opts["-o"] != "printer-is-shared=false",
                                   "options": {"PageSize": [["Letter", "A4"], "Letter"]}}
                if s.pop("enable_fails", False):   # the queue made, its enable refused: as CUPS can do
                    return 1, "", "lpadmin: Unable to enable printer"
                s["read_fails"] = s.pop("read_fails_after_add", False)
                return 0, "", ""
        if program == "lpadmin" and args[:1] == ["-p"] and args[2:3] == ["-D"] and args[1] in queues:
            queues[args[1]]["description"] = args[3]
            return 0, "", ""
        if program == "lpadmin" and args[:1] == ["-d"] and args[1] in queues:
            s["default"] = args[1]
            return 0, "", ""
        if program == "lp" and args[:1] == ["-d"] and args[1] in queues and args[2:4] == ["-t", "test page"] and os.path.isfile(args[4]):
            job = "%s-%d" % (args[1], s["next"])
            s["next"] += 1
            s["jobs"].append(job)
            return 0, "request id is %s (1 file(s))\n" % job, ""
        if program in ("cupsenable", "cupsdisable") and args[0] in queues:
            queues[args[0]]["enabled"] = program == "cupsenable"
            return 0, "", ""
        if program == "cancel":
            job = next((j for j in s["jobs"] if j.endswith("-" + args[0])), None)
            if job:
                s["jobs"].remove(job)
                return 0, "", ""
        return 1, "", "%s: unexpected %s" % (program, args)

    @staticmethod
    def cli():
        path = Path(os.environ["PRINTER_TEST_STATE"])
        fake = FakeCups(json.loads(path.read_text()))
        code, out, err = fake.run(Path(sys.argv[0]).name, sys.argv[1:])
        path.write_text(json.dumps(fake.s))
        sys.stdout.write(out)
        sys.stderr.write(err)
        return code


class Printers(unittest.TestCase):
    def setUp(self):
        self.cups = FakeCups(world())
        self.s = self.cups.s
        patcher = patch.object(printers, "native", self.native)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = patch.dict(os.environ, {"LPDEST": "", "PRINTER": "", "PRINTERS_FOUND": ""})
        env.start()
        self.addCleanup(env.stop)
        page = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        page.close()
        self.addCleanup(os.unlink, page.name)
        pages = patch.object(printers, "TEST_PAGES", ("/nonexistent/testprint", page.name))
        pages.start()
        self.addCleanup(pages.stop)

    def native(self, program, *args, seconds=5):
        code, out, err = self.cups.run(program, args)
        if code:   # as printers.native reads a refusal
            if "no destinations added" in err.lower():
                return ""
            raise printers.Refused(printers.ADMIN if "forbidden" in err.lower() else "the native print service refused the request")
        return out

    def changes(self):
        return [call for call in self.s["calls"] if call[0] in ("lpadmin", "lp", "cupsenable", "cupsdisable", "cancel")
                or (call[0] == "lpoptions" and ("-o" in call or "-d" in call))]

    def test_status_reads_names_states_alerts_and_supplies(self):
        self.s["queues"]["Office"]["enabled"] = False
        got = printers.status()
        desk, office = got["queues"]
        self.assertEqual((desk["name"], desk["description"], desk["location"], desk["state"]), ("Desk", "Front desk", "hall", "idle"))
        self.assertEqual(desk["alerts"], ["out of paper", "ink low"])
        self.assertEqual(desk["model"], "HP OfficeJet 9010")
        self.assertEqual(desk["levels"], [{"name": "black ink", "level": 40}, {"name": "color ink", "level": None}])
        self.assertEqual((office["state"], office["enabled"], office["alerts"]), ("paused", False, []))
        self.assertEqual(got["default"], "Desk")
        self.assertEqual(got["jobs"], [{"id": "Office-42", "queue": "Office", "number": "42"}])
        self.s["queues"].clear()
        self.assertEqual(printers.status()["queues"], [])

    def test_default_pause_resume_and_one_owned_job(self):
        printers.act("default", "Office")
        self.assertEqual(self.s["default"], "Office")
        printers.act("pause", "Office")
        self.assertFalse(self.s["queues"]["Office"]["enabled"])
        printers.act("resume", "Office")
        self.assertTrue(self.s["queues"]["Office"]["enabled"])
        printers.act("cancel", "Office-42")
        self.assertEqual(self.s["jobs"], [])
        self.assertIn(["cancel", "42"], self.s["calls"])

    def test_missing_targets_and_environment_override_never_mutate(self):
        for action, target in [("default", "Missing"), ("pause", "-a"), ("cancel", "Office-99"), ("remove", "Missing"),
                               ("test", "Missing"), ("option", "Missing")]:
            with self.subTest(action=action), self.assertRaises(printers.Refused):
                printers.act(action, target, {"setting": "paper", "value": "A4"})
        with patch.dict(os.environ, {"LPDEST": "Desk"}), self.assertRaisesRegex(printers.Refused, "override"):
            printers.act("default", "Office")
        self.assertEqual(self.changes(), [])

    def test_find_shows_one_row_a_printer_ipp_first(self):
        found = printers.discover()["printers"]
        by = {item["name"]: item for item in found}
        self.assertEqual(sorted(by), sorted([DESKJET + " [A6D4D3]", BROTHER, "Zebra LP2844", "Front desk"]))
        self.assertEqual(by[DESKJET + " [A6D4D3]"]["uri"], DNSSD)   # not its raw port, not its second IPP entry
        self.assertTrue(by[DESKJET + " [A6D4D3]"]["driverless"])
        self.assertEqual((by[BROTHER]["driverless"], by[BROTHER]["kind"]), (False, "network"))
        self.assertEqual(by["Zebra LP2844"]["kind"], "usb")
        self.assertEqual(by["Front desk"]["added"], "Desk")   # the same address as a queue
        self.assertEqual(found[-1]["name"], "Front desk")   # the added ones last
        self.assertFalse(any("@" in item["uri"] for item in found))   # an address holding an account is never listed
        self.s["queues"]["Office"]["model"] = BROTHER
        self.assertEqual({i["name"]: i for i in printers.discover()["printers"]}[BROTHER]["like"], "Office")

    def test_add_driverless_unshared_and_described(self):
        got = printers.add(DNSSD)
        name = "HP_DeskJet_2800_series_A6D4D3"
        self.assertEqual(got, {"receipt": "added HP DeskJet 2800 series [A6D4D3]", "name": name})   # the name the list showed
        call = next(c for c in self.s["calls"] if c[0] == "lpadmin")
        self.assertEqual(call[1:5], ["-p", name, "-E", "-v"])   # -E after -p enables; before it, it would mean encryption
        opts = dict(zip(call[4::2], call[5::2]))
        self.assertEqual((opts["-m"], opts["-o"], opts["-D"]), ("everywhere", "printer-is-shared=false", DESKJET + " [A6D4D3]"))
        self.assertFalse(self.s["queues"][name]["shared"])
        with self.assertRaisesRegex(printers.Refused, "added already, as " + name):
            printers.add(DNSSD)

    def test_a_printer_added_by_address_takes_the_name_it_gives_and_the_first_is_the_default(self):
        self.s["queues"].clear()
        self.s["default"] = ""
        self.s["ipp_models"] = {"ipp://192.0.2.20/ipp/print": "Brother HL-L2350DW series"}
        got = printers.add("192.0.2.20")
        self.assertEqual(got["name"], "192_0_2_20")   # the queue's name: the address, as CUPS needs one before it asks
        queue = next(q for q in printers.status()["queues"] if q["name"] == got["name"])
        self.assertEqual((queue["description"], queue["address"]), ("Brother HL-L2350DW series", "192.0.2.20"))
        self.assertEqual(got["receipt"], "added Brother HL-L2350DW series", "one name: the printer's own, never the queue's")
        self.assertEqual(self.s["default"], got["name"])
        second = printers.add("192.0.2.21")   # it says no model: the address as typed is its name, and it is not the default
        queue = next(q for q in printers.status()["queues"] if q["name"] == second["name"])
        self.assertEqual((queue["description"], second["receipt"]), ("192.0.2.21", "added 192.0.2.21"))
        self.assertEqual(self.s["default"], got["name"])

    def test_the_default_removed_with_one_printer_left_makes_that_one_the_default(self):
        self.s["queues"].clear()
        self.s["default"] = ""
        first, second = printers.add("192.0.2.20")["name"], printers.add("192.0.2.21")["name"]
        printers.remove(first)
        self.assertEqual(self.s["default"], second)

    def test_a_printer_s_address_is_its_host_or_the_name_it_was_found_by_and_none_for_usb(self):
        for uri, said in (("ipp://192.0.2.20/ipp/print", "192.0.2.20"), ("socket://198.51.100.207:9100", "198.51.100.207:9100"),
                          (DNSSD, DESKJET + " [A6D4D3]._ipp._tcp.local"), ("usb://Zebra/LP2844?serial=1", ""), ("ipps://[2001:db8::1]:631/ipp", "[2001:db8::1]:631")):
            self.assertEqual(printers.shown_address(uri), said, uri)

    def test_a_failed_add_leaves_no_queue_and_a_second_try_works(self):
        # a real Debian, 2026-12-25: the add failed and its queue stayed, so the next try was refused
        for fail in ("enable_fails", "read_fails_after_add"):
            with self.subTest(fail=fail):
                before = set(self.s["queues"])
                self.s[fail] = True
                with self.assertRaises(printers.Refused) as said:
                    printers.add("192.0.2.77")
                self.assertEqual(set(self.s["queues"]), before, "no queue left")
                self.assertNotIn("could not be removed", str(said.exception))
                got = printers.add("192.0.2.77")
                self.assertIn(got["name"], self.s["queues"])
                printers.remove(got["name"])

    def test_a_failed_add_says_when_its_queue_could_not_be_removed(self):
        self.s["enable_fails"] = self.s["remove_fails"] = True
        with self.assertRaisesRegex(printers.Refused, "; the queue 192_0_2_78 it made could not be removed"):
            printers.add("192.0.2.78")

    def test_an_add_that_made_no_queue_says_its_reason_alone(self):
        # the security reviewer, 2026-12-25: a refused account read "the queue it made could not be removed", and there was none
        for case in ("refused", "unreachable"):
            with self.subTest(case=case):
                self.s["calls"].clear()
                if case == "refused":
                    self.s["admin"] = False
                    with self.assertRaises(printers.Refused) as said:
                        printers.add("192.0.2.9")
                    self.assertEqual(str(said.exception), printers.ADMIN)
                    self.s["admin"] = True
                else:
                    with self.assertRaisesRegex(printers.Refused, "^the printer did not answer as a driverless printer; check that it is on, or add it from the list$"):
                        printers.add("ipp://unreachable.local/ipp/print")
                self.assertFalse(any(c[:2] == ["lpadmin", "-x"] for c in self.s["calls"]), "no queue was made, so none is removed")

    def test_a_queue_there_before_the_add_is_never_removed(self):
        before = dict(self.s["queues"])
        name = next(iter(before))
        with self.assertRaisesRegex(printers.Refused, "there already"):
            printers.add("192.0.2.79", name=name)
        self.assertEqual(set(self.s["queues"]), set(before))
        self.assertFalse(any(c[:2] == ["lpadmin", "-x"] for c in self.s["calls"]), "no removal of a queue it did not make")

    def test_one_printer_found_by_more_than_one_way_is_one_row_the_driverless_one(self):
        # a Debian VM, 2026-12-25: lpinfo -l -v listed one network printer by dnssd's IPP, by its raw port and by the
        # driverless backend; home showed it twice, "rede" and "rede, sem driver"
        self.s["devices"] = [
            {"uri": "dnssd://Impressora%20Teste._ipp._tcp.local/?uuid=6b2bd61f-0d2c-3f4e-a8f5-1e2d3c4b5a69", "class": "network",
             "info": "Impressora Teste", "make-and-model": "Example Printer 1.0"},
            {"uri": "dnssd://Impressora%20Teste._pdl-datastream._tcp.local/", "class": "network",
             "info": "Impressora Teste", "make-and-model": "Unknown"},
            {"uri": "ipp://Impressora%20Teste._ipp._tcp.local/", "class": "network",
             "info": "Impressora Teste (driverless)", "make-and-model": "Example Printer 1.0"},
            {"uri": "socket://192.0.2.41", "class": "network", "info": "Impressora Teste", "make-and-model": "Unknown"}]
        listed = printers.discover()["printers"]
        self.assertEqual([(p["name"], p["driverless"]) for p in listed], [("Impressora Teste", True)])
        self.assertTrue(listed[0]["uri"].startswith("dnssd://Impressora%20Teste._ipp._tcp"))
        # the raw port's address is another entry's: the row added is the dnssd one, so no address line
        self.assertNotIn("at", listed[0])
        # two printers of one model on the network stay two
        self.s["devices"] = self.s["devices"][:1] + [dict(self.s["devices"][0], uri="dnssd://Sala._ipp._tcp.local/", info="Sala")]
        self.assertEqual([p["name"] for p in printers.discover()["printers"]], ["Impressora Teste", "Sala"])
        self.assertNotIn("at", printers.discover()["printers"][1], "no numeric way in: none, never a guess")

    def test_a_found_printer_shows_its_own_address_only(self):
        # two devices on the network under one name: the row added is the best one, and its address line is its own
        self.s["devices"] = [
            {"uri": "ipp://192.0.2.10/ipp/print", "class": "network", "info": "Office", "make-and-model": "Example Printer 1.0"},
            {"uri": "socket://192.0.2.66", "class": "network", "info": "Office", "make-and-model": "Unknown"}]
        listed = printers.discover()["printers"]
        self.assertEqual([(p["uri"], p.get("at")) for p in listed], [("ipp://192.0.2.10/ipp/print", "192.0.2.10")])
        # the best one has no numeric address of its own: no line, never the other device's
        self.s["devices"][0] = dict(self.s["devices"][0], uri="dnssd://Office._ipp._tcp.local/")
        listed = printers.discover()["printers"]
        self.assertEqual([(p["uri"], p.get("at")) for p in listed], [("dnssd://Office._ipp._tcp.local/", None)])

    def test_a_usb_printer_and_a_network_printer_of_one_model_are_two_rows(self):
        # the security reviewer, 2026-12-25: a USB printer was hidden when another of its model was on the network
        model = "Brother HL-L2350DW series"
        self.s["devices"] = [
            {"uri": "usb://Brother/HL-L2350DW%20series?serial=E78123A1N", "class": "direct", "info": model, "make-and-model": model},
            {"uri": "dnssd://Brother%20HL-L2350DW%20series._ipp._tcp.local/?uuid=e3248000-80ce-11db-8000-30055c773bcf",
             "class": "network", "info": model, "make-and-model": model}]
        listed = printers.discover()["printers"]
        self.assertEqual(sorted(p["kind"] for p in listed), ["network", "usb"])
        # the same printer on USB and the network, its serial in both, is one row
        self.s["devices"][1]["uri"] += "&serial=E78123A1N"
        self.assertEqual(len(printers.discover()["printers"]), 1)
        # one network printer found by IPP and by its raw port is still one row
        self.s["devices"] = [self.s["devices"][1], {"uri": "socket://192.0.2.60:9100", "class": "network", "info": model, "make-and-model": model}]
        self.assertEqual([p["kind"] for p in printers.discover()["printers"]], ["network"])
        # an address with a bracket no URL parser takes is listed with the others, never ends the list
        odd = {"uri": "dnssd://HP%20LaserJet%20[3F2A1B]._ipp._tcp.local/", "class": "network", "info": "HP LaserJet [3F2A1B]",
               "make-and-model": "HP LaserJet Pro"}
        self.s["devices"] = [odd] + self.s["devices"]
        self.assertEqual(sorted(p["name"] for p in printers.discover()["printers"]), sorted(["HP LaserJet [3F2A1B]", model]))

    def test_addresses_a_person_types(self):
        self.assertEqual(printers.address("printer.local"), "ipp://printer.local/ipp/print")
        self.assertEqual(printers.address("192.0.2.20"), "ipp://192.0.2.20/ipp/print")
        self.assertEqual(printers.address("printer.local:631"), "ipp://printer.local:631/ipp/print")
        self.assertEqual(printers.address("fe80::1"), "ipp://[fe80::1]/ipp/print")
        self.assertEqual(printers.address("ipps://h.local/ipp/print"), "ipps://h.local/ipp/print")
        for bad in ["", "smb://nas/printer", "ipp://user:pw@h/ipp/print", "a host", "ipp://h/\x01", "-p", "h..local", "file:///etc/passwd"]:
            with self.subTest(bad=bad), self.assertRaises(printers.Refused):
                printers.address(bad)
        printers.add("192.0.2.20")
        self.assertEqual(self.s["queues"]["192_0_2_20"]["uri"], "ipp://192.0.2.20/ipp/print")
        self.assertEqual(self.s["queues"]["192_0_2_20"]["driver"], "everywhere")
        self.assertFalse(any(c[0] == "lpinfo" and "-v" in c for c in self.s["calls"]))   # a typed IPP address looks for nothing

    def test_find_limits_each_ipp_try_and_leaves_late_entries_unchanged(self):
        self.s["drivers"] = []
        self.s["devices"] = [dict(self.s["devices"][4], uri="socket://192.0.2.%d:9100" % n,
                                  info="Printer %d" % n, **{"make-and-model": "Model %d" % n}) for n in range(1, 7)]
        unchecked = printers.discover()["printers"]

        def send(args, timeout, **kwargs):
            if args[-1] == "http://192.0.2.1:631/ipp/print":   # no answer to the connection
                clock.monotonic.return_value += 3
                return subprocess.CompletedProcess(args, 28, b"")
            if args[-1] == "http://192.0.2.2:631/ipp/print":
                clock.monotonic.return_value += 1
                return subprocess.CompletedProcess(args, 0, IPP_REPLY)
            clock.monotonic.return_value += timeout   # connected, then silent
            raise subprocess.TimeoutExpired(args, timeout)

        with patch.object(printers, "time") as clock, patch.object(printers.subprocess, "run", side_effect=send) as curl:
            clock.monotonic.return_value = 0
            rows = printers.discover(check_raw=True)["printers"]
            self.assertEqual(clock.monotonic.return_value, 30)
        self.assertEqual([call.kwargs["timeout"] for call in curl.call_args_list], [10, 10, 10, 10, 6])
        for call in curl.call_args_list:
            args = call.args[0]
            self.assertEqual(args[args.index("--connect-timeout") + 1], "3")
            self.assertEqual(args[args.index("--max-time") + 1], "10")
        self.assertTrue(rows[0]["needs_driver"])
        self.assertEqual(rows[1]["uri"], "ipp://192.0.2.2/ipp/print")
        self.assertEqual(rows[5], unchecked[5])
        self.assertEqual(self.changes(), [])

    def test_raw_ipv6_entry_uses_only_its_ipp_address_and_the_add_timeout(self):
        uri = "socket://[2001:db8::20]:9100"
        self.s["devices"] = [dict(self.s["devices"][4], uri=uri)]
        self.s["drivers"] = []
        with patch.object(printers.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, IPP_REPLY)) as send:
            printers.add(uri)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0][-1], "http://[2001:db8::20]:631/ipp/print")
        self.assertEqual(send.call_args.kwargs["timeout"], 10)
        args = send.call_args.args[0]
        self.assertEqual(args[args.index("--connect-timeout") + 1], "3")
        self.assertEqual(args[args.index("--max-time") + 1], "10")
        self.assertEqual(self.s["queues"]["Brother_HL-L2350DW_series"]["uri"], "ipp://[2001:db8::20]/ipp/print")

    def test_a_raw_printer_takes_its_own_installed_driver(self):
        printers.add("socket://198.51.100.30:9100")
        queue = self.s["queues"]["Brother_HL-L2350DW_series"]
        self.assertEqual(queue["model"], "lsb/usr/brother/HL-L2350DW.ppd")   # the recommended one of the two made for it
        self.s["drivers"] = [d for d in self.s["drivers"] if "Brother" not in d[1]]
        del self.s["queues"]["Brother_HL-L2350DW_series"]
        with patch.object(printers, "raw_ipp", return_value=""), self.assertRaisesRegex(printers.Refused, "^needs a driver$"):
            printers.add("socket://198.51.100.30:9100")
        with self.assertRaisesRegex(printers.Refused, "needs its driver"):
            printers.add("lpd://203.0.113.1/queue")   # not found, not IPP
        with self.assertRaisesRegex(printers.Refused, "not installed"):
            printers.add("lpd://203.0.113.1/queue", driver="nonexistent.ppd")
        printers.add("lpd://203.0.113.1/queue", name="Labels", driver="drv:///sample.drv/dymo.ppd")
        self.assertEqual(self.s["queues"]["Labels"]["model"], "drv:///sample.drv/dymo.ppd")

    def test_names_cups_refusals_and_a_silent_printer(self):
        with self.assertRaisesRegex(printers.Refused, "there already"):
            printers.add(DNSSD, name="desk")   # CUPS's names ignore case
        with self.assertRaisesRegex(printers.Refused, "letters"):
            printers.add(DNSSD, name="my printer")
        self.s["queues"]["192_0_2_5"] = dict(self.s["queues"]["Office"], uri="ipp://other/")
        printers.add("192.0.2.5")
        self.assertIn("192_0_2_5_2", self.s["queues"])
        with self.assertRaisesRegex(printers.Refused, "did not answer as a driverless printer"):
            printers.add("unreachable.local")
        self.s["admin"] = False
        with self.assertRaisesRegex(printers.Refused, "needs an administrator"):
            printers.add("printer.local")
        with self.assertRaisesRegex(printers.Refused, "needs an administrator"):
            printers.remove("Desk")
        self.assertNotIn("printer", self.s["queues"])

    def test_remove_and_test_page(self):
        self.assertEqual(printers.act("remove", "Office"), {"receipt": "removed Office"})
        self.assertNotIn("Office", self.s["queues"])
        got = printers.act("test", "Desk")
        self.assertEqual(got, {"receipt": "test page sent to Desk as job Desk-7"})
        self.assertIn("Desk-7", self.s["jobs"])
        self.s["queues"]["Desk"]["enabled"] = False
        self.assertEqual(printers.act("test", "Desk")["receipt"], "test page sent to paused Desk as job Desk-8, it waits")
        with patch.object(printers, "TEST_PAGES", ("/nonexistent/a", "/nonexistent/b")), self.assertRaisesRegex(printers.Refused, "no test page"):
            printers.act("test", "Desk")

    def test_preferences_offered_in_words_and_kept_by_readback(self):
        got = {item["setting"]: item for item in printers.options("Desk")["settings"]}
        self.assertEqual(list(got), ["paper", "type", "sides", "color", "quality"])   # OutputBin is no preference here
        self.assertEqual([v["sent"] for v in got["paper"]["values"]], ["Letter", "A4", "EnvDL"])   # no custom size
        self.assertEqual([v["shown"] for v in got["paper"]["values"]], ["Letter", "A4", "envelope DL"])
        self.assertEqual([v["shown"] for v in got["sides"]["values"]], ["off", "long edge", "short edge"])
        self.assertEqual([v["shown"] for v in got["color"]["values"]], ["color", "grayscale"])
        self.assertEqual([v["shown"] for v in got["type"]["values"]], ["plain", "matte brochure"])   # 43 bytes: no dialog step takes it
        self.assertEqual((got["paper"]["label"], got["paper"]["now"]), ("paper size", "Letter"))
        self.assertEqual(printers.act("option", "Desk", {"setting": "sides", "value": "DuplexNoTumble"}), {"receipt": "Desk: two-sided long edge"})
        self.assertEqual(self.s["queues"]["Desk"]["options"]["Duplex"][1], "DuplexNoTumble")
        self.assertIn(["lpoptions", "-p", "Desk", "-o", "Duplex=DuplexNoTumble"], self.s["calls"])
        writes = len(self.changes())
        self.assertIn("already", printers.option("Desk", "sides", "DuplexNoTumble")["receipt"])
        for setting, value in [("sides", "Sideways"), ("paper", "Custom.WIDTHxHEIGHT"), ("bin", "FaceUp"), ("paper", "A4 -o x=y")]:
            with self.subTest(setting=setting, value=value), self.assertRaises(printers.Refused):
                printers.option("Desk", setting, value)
        self.assertEqual(len(self.changes()), writes)
        self.assertEqual([item["setting"] for item in printers.options("Office")["settings"]], ["paper"])

    def test_an_add_reads_the_rows_list_while_it_stands(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as listed:
            listed.write("%d\n%s" % (time.time(), json.dumps({"printers": [{"uri": "socket://198.51.100.30:9100", "name": "Hall laser",
                                                                             "model": BROTHER, "driverless": False, "kind": "network", "added": "", "like": ""}]})))
        self.addCleanup(os.unlink, listed.name)
        with patch.dict(os.environ, {"PRINTERS_FOUND": listed.name}):
            printers.add("socket://198.51.100.30:9100")
            self.assertIn("Hall_laser", self.s["queues"])
            self.assertFalse(any(c[:2] == ["lpinfo", "-l"] for c in self.s["calls"]))
            os.utime(listed.name, None)
            Path(listed.name).write_text("%d\n{}" % (time.time() - 400))   # five minutes past: looked for again
            del self.s["queues"]["Hall_laser"]
            printers.add("socket://198.51.100.30:9100")
            self.assertTrue(any(c[:2] == ["lpinfo", "-l"] for c in self.s["calls"]))

    def test_native_looks_in_sbin_and_says_who_may(self):
        real = importlib.util.module_from_spec(spec)   # this class's native is the fake
        spec.loader.exec_module(real)
        seen = {}
        with patch.object(real.shutil, "which", lambda program, path=None: seen.setdefault(program, path) and None), \
             self.assertRaisesRegex(real.Refused, "not installed"):
            real.native("lpadmin", "-x", "Desk")
        self.assertIn("/usr/sbin", seen["lpadmin"].split(os.pathsep))   # Debian keeps lpadmin there, off an account's PATH
        with tempfile.TemporaryDirectory() as bins:
            (Path(bins) / "lpadmin").write_text("#!/bin/sh\necho 'lpadmin: Forbidden' >&2\nexit 1\n")
            (Path(bins) / "lpadmin").chmod(0o755)
            with patch.dict(os.environ, {"PATH": bins + os.pathsep + os.environ["PATH"]}), self.assertRaisesRegex(real.Refused, "needs an administrator"):
                real.native("lpadmin", "-x", "Desk")
            # lpstat reads an empty LPDEST as a printer with no name; the empty one never reaches CUPS
            (Path(bins) / "lpstat").write_text("#!/bin/sh\necho \"LPDEST=${LPDEST-unset} PRINTER=${PRINTER-unset}\"\n")
            (Path(bins) / "lpstat").chmod(0o755)
            with patch.dict(os.environ, {"PATH": bins + os.pathsep + os.environ["PATH"], "LPDEST": "", "PRINTER": "Desk"}):
                self.assertEqual(real.native("lpstat", "-d").strip(), "LPDEST=unset PRINTER=Desk")

    def test_the_step_takes_its_target_then_known_extras(self):
        with patch.object(printers, "act", lambda action, target, extras: {"receipt": json.dumps([action, target, extras])}), \
             patch.object(sys, "argv", ["printers.py", "option", "Desk setting=paper value=A4"]), patch("builtins.print") as said:
            self.assertEqual(printers.main(), 0)
        self.assertEqual(json.loads(json.loads(said.call_args[0][0])["receipt"]), ["option", "Desk", {"setting": "paper", "value": "A4"}])
        for words in ["Desk bogus=1", "Desk setting=paper setting=type", "Desk novalue"]:
            with patch.object(sys, "argv", ["printers.py", "option", words]), patch("builtins.print"):
                self.assertEqual(printers.main(), 1)


class Provider(unittest.TestCase):
    setUp_home = None

    def setUp(self):
        import provider_acceptance
        provider_acceptance.Providers.setUp(self)
        bins = self.home / "bin"
        bins.mkdir()
        (self.home / "config/spark-shell").mkdir(parents=True)
        (self.home / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        (self.home / "os-release").write_text("ID=fixture\n")
        self.state = self.home / "cups.json"
        self.state.write_text(json.dumps(world()))
        (bins / "uname").write_text("#!/bin/sh\necho Linux\n")
        stub = "#!%s\nimport sys\nsys.path.insert(0, %r)\nfrom printers_test import FakeCups\nsys.exit(FakeCups.cli())\n" % (sys.executable, str(REPO / "test"))
        (bins / "curl").write_text("#!/bin/sh\nexit 28\n")   # no real transport in the private desktop
        for name in ("lpstat", "lpoptions", "lpinfo", "lpadmin", "lp", "cupsenable", "cupsdisable", "cancel"):
            (bins / name).write_text(stub)
        for path in bins.iterdir():
            path.chmod(0o755)
        page = self.home / "testprint.pdf"
        page.write_text("%PDF-1.4\n")
        self.env.update(PATH=str(bins) + os.pathsep + self.env["PATH"], SPARK_OS_RELEASE=str(self.home / "os-release"),
                        PRINTER_TEST_STATE=str(self.state), LPDEST="", PRINTER="", SPARK_SHELL_TEST_PAGE=str(page))

    def cups(self):
        return json.loads(self.state.read_text())

    def discovery(self, on):
        """network discovery on (our avahi-daemon runs under systemd) or off: a page looks by itself only while on"""
        native = Path(self.env.setdefault("SPARK_SHELL_ROOT", str(self.home / "native")))
        (native / "run/systemd/system").mkdir(parents=True, exist_ok=True)
        (native / "etc/systemd/system/avahi-daemon.service.d").mkdir(parents=True, exist_ok=True)
        (native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").write_text("[Service]\n")
        stub = self.home / "bin/systemctl"
        stub.write_text("#!/bin/sh\n[ \"$1\" = is-active ] || exit 0\n%s\n" % ("echo active" if on else "echo inactive; exit 3"))
        stub.chmod(0o755)

    def ok(self, got):
        self.assertNotIn("error", got)
        self.assertFalse(got.get("isError"), got)

    def test_printers_add_by_command_asks_for_a_typed_yes_and_with_no_terminal_adds_nothing(self):
        before = set(self.cups()["queues"])
        out = subprocess.run([str(REPO / "spark-shell"), "panel", "printers", "add", "192.0.2.20"], text=True,
                             capture_output=True, env=self.env, stdin=subprocess.DEVNULL, timeout=60)
        self.assertNotEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("printers add 192.0.2.20: cancelled (it takes a typed yes)", out.stdout, out.stdout + out.stderr)
        self.assertEqual(set(self.cups()["queues"]), before)
        self.assertFalse(any(c[:1] == ["lpadmin"] for c in self.cups()["calls"]), "nothing added")
        # a no at a terminal adds nothing either
        out = subprocess.run([str(REPO / "spark-shell"), "panel", "printers", "add", "192.0.2.20"], text=True, input="no\n",
                             capture_output=True, env=dict(self.env, SPARK_SHELL_TEST_TTY="1"), timeout=60)
        self.assertIn("type yes to printers add 192.0.2.20", out.stdout, out.stdout + out.stderr)
        self.assertEqual(set(self.cups()["queues"]), before)

    def test_printing_keeps_both_sections_when_only_sane_is_installed(self):
        # Exercise Home's actual provider list without consulting host printers or scanners.
        bins = self.home / "scanner-only"
        bins.mkdir()
        for tool in ("grep", "paste"):
            (bins / tool).symlink_to(shutil.which(tool))
        (bins / "scanimage").write_text("#!/bin/sh\nexit 0\n")
        (bins / "scanimage").chmod(0o755)
        script = """
            . ./src/panel.sh
            . ./src/semantic.sh
            PATH=$1
            PANEL_BLOCKS=''
            OS=Linux
            dialog_sections
        """
        result = subprocess.run(["/bin/sh", "-ec", script, "sh", str(bins)], cwd=REPO, capture_output=True, text=True, check=True)
        self.assertEqual([s for s in result.stdout.splitlines() if s in ("printers", "scanners")], ["printers", "scanners"])

    def test_two_sided_on_or_off_is_a_switch_and_color_of_more_ways_a_pick(self):
        """Two-sided where the printer only turns it on and off is a switch; color of more than two ways stays a pick."""
        from display_test import Provider as Host
        s = json.loads(self.state.read_text())
        s["queues"]["Desk"]["options"]["Duplex"] = [["None", "DuplexNoTumble"], "None"]
        s["queues"]["Desk"]["options"]["ColorModel"] = [["RGB", "Gray", "CMYK"], "RGB"]
        self.state.write_text(json.dumps(s))
        with Host(self, section="printers") as p:
            page = p.rows("spark-shell://printers/rows/printer/Desk")
            sides = next(r for r in page["rows"] if r["text"] == "two-sided")
            self.assertEqual((sides["row_kind"], sides["switch"]["on"]), ("switch", False))
            self.assertEqual(sides["switch"]["turn_on"]["arguments"], {"name": "Desk", "setting": "sides", "value": "DuplexNoTumble"})
            self.ok(p.call("printers_option", **sides["switch"]["turn_on"]["arguments"]))
            self.assertEqual(self.cups()["queues"]["Desk"]["options"]["Duplex"][1], "DuplexNoTumble")
            color = next(r for r in page["rows"] if r["text"] == "color")
            self.assertEqual((color["row_kind"], [v["shown"] for v in color["step"]["values"]]), ("choice", ["color", "grayscale", "CMYK"]))

    def test_color_of_two_color_modes_is_a_pick_never_a_switch(self):
        """RGB and CMYK both print in color: off would print in color still, so color is a pick there, at CMYK too."""
        from display_test import Provider as Host
        s = json.loads(self.state.read_text())
        s["queues"]["Desk"]["options"]["ColorModel"] = [["RGB", "CMYK"], "CMYK"]
        self.state.write_text(json.dumps(s))
        with Host(self, section="printers") as p:
            color = next(r for r in p.rows("spark-shell://printers/rows/printer/Desk")["rows"] if r["text"] == "color")
            self.assertEqual((color["row_kind"], color["step"]["at"]), ("choice", 1))

    def test_with_no_default_printer_the_pick_says_none(self):
        """No default set: the pick points at none (at null), never the first printer, each printer a choice, and its
        value is the word for none as a printer takes it: es ninguna, pt_BR nenhuma (feminine, the printer context)."""
        from display_test import Provider as Host
        s = json.loads(self.state.read_text())
        s["default"] = ""
        self.state.write_text(json.dumps(s))
        config = self.home / "config/spark-shell/config"
        for lang, none in (("en", "none"), ("es", "ninguna"), ("pt_BR", "nenhuma")):
            config.write_text("DESKTOP=sway\nLANG_UI=%s\n" % lang)
            with Host(self, section="printers") as p:
                pick = p.rows("spark-shell://printers/rows")["rows"][0]
                self.assertEqual((pick["id"], pick["step"]["at"], pick["step"]["none"]), ("printers:default", None, none), lang)
                self.assertEqual([v["tool"]["arguments"]["name"] for v in pick["step"]["values"]], ["Desk", "Office"])

    def test_stopped_scheduler_explains_setup_instead_of_offering_a_queue(self):
        from display_test import Provider as Host
        (self.home / "bin/lpstat").write_text("#!/bin/sh\necho 'lpstat: Scheduler is not running.' >&2\nexit 1\n")
        with Host(self, section="printers") as p:
            rows = p.rows("spark-shell://printers/rows")["rows"]
            self.assertEqual([row["id"] for row in rows], ["printers:why"])
            # one fact: printers, the cause its muted value, no Enter
            self.assertEqual((rows[0]["text"], rows[0]["row_kind"], rows[0]["muted"]), ("printers", "fact", True))
            self.assertIn("start or reconnect to cups", rows[0]["columns"][0])
            self.assertIsNone(rows[0]["tool"])
        # in Portuguese and Spanish too, lowercase on the page (a clean install in pt_BR said "CUPS indisponivel")
        config = self.home / "config/spark-shell/config"
        for lang, said in (("pt_BR", "cups indispon\u00edvel: inicie ou reconecte o cups"), ("es", "cups no disponible: inicia o reconecta cups")):
            config.write_text("DESKTOP=sway\nLANG_UI=%s\n" % lang)
            with Host(self, section="printers") as p:
                self.assertEqual(p.rows("spark-shell://printers/rows")["rows"][0]["columns"], [said], lang)

    def test_no_cups_client_is_one_fact_and_no_step(self):
        from display_test import Provider as Host
        # a PATH with every tool but lpstat: no CUPS client on this computer, whatever the one running the test has
        bare = self.home / "nolpstat"
        bare.mkdir()
        for d in self.env["PATH"].split(os.pathsep):
            for tool in (Path(d).iterdir() if Path(d).is_dir() else ()):
                if tool.name != "lpstat" and not (bare / tool.name).exists() and os.access(tool, os.X_OK):
                    (bare / tool.name).symlink_to(tool)
        with Host(self, section="printers", path=str(bare)) as p:
            rows = p.rows("spark-shell://printers/rows")["rows"]
            self.assertEqual([(r["id"], r["text"], r["columns"], r["row_kind"], r["tool"]) for r in rows],
                             [("printers:why", "printers", ["cups client missing"], "fact", None)])

    def test_unsupported_print_service_hands_off_to_system_settings(self):
        from display_test import Provider as Host
        (self.home / "bin/lpstat").write_text("#!/bin/sh\necho 'lpstat: Operation not supported' >&2\nexit 1\n")
        with Host(self, section="printers") as p:
            rows = p.rows("spark-shell://printers/rows")["rows"]
            self.assertEqual([row["id"] for row in rows], ["printers:why"])
            self.assertIn("use os printer settings", rows[0]["columns"][0])

    def test_pages_steps_and_tools(self):
        from display_test import Provider as Host
        self.discovery(True)
        with Host(self, section="printers") as p:
            tools = {t["name"]: t for t in p.ask("tools/list")["result"]["tools"]}
            self.assertTrue(tools["printers_remove"]["annotations"]["destructiveHint"])
            self.assertEqual(tools["printers_option"]["inputSchema"]["properties"]["setting"]["enum"], ["paper", "type", "source", "sides", "color", "quality"])
            self.assertEqual(tools["printers_add"]["inputSchema"]["required"], ["address"])
            main = p.rows("spark-shell://printers/rows")
            self.assertEqual(main["state"], "2 printers")
            desk = next(r for r in main["rows"] if r["id"] == "printers:printer:Desk")
            # group four: the default printer a pick first; a printer's value its state alone, its row opens its page and nothing else
            self.assertEqual((desk["text"], desk["columns"], desk["sign"], desk.get("more") or [], desk.get("page")), ("Front desk", ["out of paper, ink low"], "opens", [], None))   # not ready while out of paper
            pick = main["rows"][0]
            self.assertEqual((pick["id"], pick["text"], pick["step"]["kind"], pick["step"]["at"]), ("printers:default", "default printer", "pick", 0))
            self.assertEqual([(v["shown"], v["tool"]) for v in pick["step"]["values"]],
                             [("Front desk", {"name": "printers_default", "arguments": {"name": "Desk"}}), ("Office", {"name": "printers_default", "arguments": {"name": "Office"}})])
            office = next(r for r in main["rows"] if r["id"] == "printers:printer:Office")
            self.assertEqual((office["text"], office.get("more") or []), ("Office", []))
            # add a device last on printing: here, with no scanner tool on PATH; else the scanners' rows end with it
            link = [] if shutil.which("scanimage", path=self.env["PATH"]) else ["add a device"]
            self.assertEqual([r["text"] for r in main["rows"][3:]], ["cancel job 42 on Office", *link])
            page = p.rows(desk["children"])
            self.assertEqual(page["title"], "Front desk")
            self.assertNotIn("default", page["state"], "the default is the pick, never a word of a printer's state (decision 3a)")
            self.assertEqual([r["text"] for r in page["rows"]], ["print a test page", "print", "paper size", "paper type",
                                                                 "two-sided", "color", "quality", "address", "remove printer"])
            address = page["rows"][-2]   # where it prints: the last fact before remove, its address alone
            self.assertEqual((address["columns"], address["row_kind"], address["group"]), (["desk.local"], "fact", ""))
            from mcp_client import walk_controls   # every control as home sets it: the default pick, then the page's print switch and picks
            self.assertEqual(walk_controls(self, p, "printers", page=lambda: p.rows("spark-shell://printers/rows")["rows"]), ["printers:default"])
            self.assertEqual(p.rows("spark-shell://printers/rows")["rows"][0]["step"]["at"], 1)
            p.call("printers_default", name="Desk")
            sides = next(r for r in page["rows"] if r["text"] == "two-sided")["step"]
            self.assertEqual(sides["set"], {"name": "printers_option", "arguments": {"name": "Desk", "setting": "sides"}})
            got = p.call("printers_option", name="Desk", setting="sides", value="DuplexTumble")
            self.ok(got)
            self.assertEqual(self.cups()["queues"]["Desk"]["options"]["Duplex"][1], "DuplexTumble")
            self.assertEqual(got["structuredContent"]["undo"], {"name": "printers_option", "arguments": {"name": "Desk", "setting": "sides", "value": "None"}})
            got = p.call("printers_option", **got["structuredContent"]["undo"]["arguments"])
            self.ok(got)
            self.assertEqual(self.cups()["queues"]["Desk"]["options"]["Duplex"][1], "None")
            self.assertTrue(p.call("printers_option", name="Desk", setting="sides", value="Sideways").get("isError"))
            # color or grayscale: a switch named color, on in color; two-sided of three ways stays a pick
            color = next(r for r in page["rows"] if r["text"] == "color")
            self.assertEqual((color["row_kind"], color["switch"]["on"], color.get("step")), ("switch", True, None))
            self.assertEqual(color["switch"]["turn_off"], {"name": "printers_option", "arguments": {"name": "Desk", "setting": "color", "value": "Gray"}})
            self.ok(p.call("printers_option", **color["switch"]["turn_off"]["arguments"]))
            self.assertEqual(self.cups()["queues"]["Desk"]["options"]["ColorModel"][1], "Gray")
            self.assertEqual(next(r for r in page["rows"] if r["text"] == "two-sided")["row_kind"], "choice")
            # a gap before remove printer, and print a test page says its step's word
            self.assertEqual((page["rows"][-1]["text"], page["rows"][-1]["group"]), ("remove printer", ""))
            self.assertEqual(page["rows"][0]["tool"]["said"], "print")

            self.assertIsNone(p.rows("spark-shell://printers/rows/printer/Nobody"))
            found = p.rows("spark-shell://printers/rows/add")
            self.assertEqual(found["state"], "4 printers found")
            row = next(r for r in found["rows"] if r["text"] == DESKJET + " [A6D4D3]")
            self.assertEqual((row["tool"], row["columns"]), ({"name": "printers_add", "arguments": {"address": DNSSD}}, ["network, driverless"]))
            self.assertEqual(next(r for r in found["rows"] if r["text"] == "Front desk")["columns"], ["added as Desk"])
            self.assertEqual(found["rows"][-2]["tool"], {"name": "printers_add", "arguments": {}, "ask": ["address"]})
            got = p.call("printers_add", address=DNSSD)
            self.ok(got)
            self.assertIn("HP_DeskJet_2800_series_A6D4D3", self.cups()["queues"])
            got = p.call("printers_add", address="printer.local", name="Hall Printer")
            self.ok(got)
            self.assertEqual(self.cups()["queues"]["hall-printer"]["uri"], "ipp://printer.local/ipp/print")
            got = p.call("printers_test", name="Desk")
            self.ok(got)
            self.assertIn("job Desk-7", got["structuredContent"]["receipt"])
            got = p.call("printers_remove", name="Office")
            self.ok(got)
            self.assertNotIn("Office", self.cups()["queues"])
            self.assertEqual(p.call("printers_find")["structuredContent"]["receipt"], "4 printers found")
            walked = walk_controls(self, p, "printers", page=lambda: p.rows(desk["children"])["rows"])
            self.assertEqual(walked[0], "printers:Desk:enabled")
            self.assertEqual(len(walked), 6, walked)
        with Host(self, section="printers", authorized=False) as p:
            got = p.call("printers_add", address="other.local")
            self.assertTrue(got.get("isError") or "error" in got, got)
            self.assertNotIn("other_local", self.cups()["queues"])
        # the status is kept ten seconds: an alert read in English is said in the language asked next
        with Host(self, section="printers") as p:   # read in English, kept ten seconds
            p.rows("spark-shell://printers/rows")
        (self.home / "config/spark-shell/config").write_text("DESKTOP=sway\nLANG_UI=pt_BR\n")
        with Host(self, section="printers") as p:
            desk = next(r for r in p.rows("spark-shell://printers/rows")["rows"] if r["id"] == "printers:printer:Desk")
            self.assertEqual((desk["columns"], p.rows("spark-shell://printers/rows")["rows"][0]["text"]), (["pausada, sem papel, pouca tinta"], "impressora padr\u00e3o"))
        (self.home / "config/spark-shell/config").write_text("DESKTOP=sway\nLANG_UI=en\n")


SCANIMAGE = """#!/bin/sh
echo "scanimage $*" >> "$HOME/lookups.log"
case $1 in
    --formatted-device-list=*) f=${1#*=}; while IFS= read -r d; do [ -n "$d" ] && printf '%s' "$f" | sed "s|%d|$d|; s|%v|eSCL|; s|%m|Office scanner|; s|%n|\\\\n|" | sed 's|\\\\n$||'; echo; done < "$HOME/scanners.listed" 2>/dev/null; exit 0 ;;
    --device-name=*) grep -qxF "${1#*=}" "$HOME/scanners.answer" 2>/dev/null && echo '    --mode Gray|Color [Gray]' && exit 0; exit 1 ;;
esac
exit 1
"""


class AddDevice(unittest.TestCase):
    """printing's add a device: every state of the page, where the light is, what a find looks for, and how an add ends;
    with network discovery off nothing is looked up unless a person's find asks (stand-ins record every lpinfo,
    scanimage and avahi call)"""
    setUp_home = None
    cups, discovery, ok = Provider.cups, Provider.discovery, Provider.ok

    def setUp(self):
        Provider.setUp(self)
        for name, text in (("scanimage", SCANIMAGE), ("avahi-browse", '#!/bin/sh\necho "avahi-browse $*" >> "$HOME/lookups.log"\n'),
                           ("avahi-resolve", '#!/bin/sh\necho "avahi-resolve $*" >> "$HOME/lookups.log"\n')):
            (self.home / "bin" / name).write_text(text)
            (self.home / "bin" / name).chmod(0o755)
        # a Debian account that may ask sudo: the switch is a step here (stand-ins: sudo is never run by a read)
        (self.home / "os-release").write_text("ID=debian\n")
        for name, text in (("sudo", '#!/bin/sh\necho "sudo $*" >> "$HOME/asked.log"\nexit 1\n'),
                           ("pkexec", '#!/bin/sh\necho "pkexec $*" >> "$HOME/asked.log"\nexit 126\n'),
                           ("doas", '#!/bin/sh\necho "doas $*" >> "$HOME/asked.log"\nexit 1\n'), ("id", '#!/bin/sh\ncase "$*" in -nG|-Gn|"-nG "*) echo sudo ;; *) exec /usr/bin/id "$@" ;; esac\n')):
            (self.home / "bin" / name).write_text(text)
            (self.home / "bin" / name).chmod(0o755)
        self.discovery(False)

    def lookups(self):
        """every lookup made: CUPS's backends looking (lpinfo -v), SANE's list, avahi"""
        log = self.home / "lookups.log"
        said = log.read_text().splitlines() if log.exists() else []
        return [" ".join(c) for c in self.cups()["calls"] if c[:2] == ["lpinfo", "-l"]] + [l for l in said if "--formatted-device-list" in l or l.startswith("avahi")]

    def page(self, p):
        return p.rows("spark-shell://printers/rows/add")

    def none_found(self):
        state = self.cups()
        state["devices"] = []
        self.state.write_text(json.dumps(state))

    def asked(self):
        """every sudo, doas or pkexec call: a password asked"""
        log = self.home / "asked.log"
        return log.read_text().splitlines() if log.exists() else []

    def test_reading_the_pages_never_asks_for_a_password_in_any_state(self):
        from display_test import Provider as Host
        native = None
        for state in ("off", "on", "before", "unread"):
            if state == "unread":   # systemd says nothing: the row says so and is no switch
                stub = self.home / "bin/systemctl"
                stub.write_text("#!/bin/sh\nexit 1\n")
                stub.chmod(0o755)
            else:
                self.discovery(state != "off")
                native = Path(self.env["SPARK_SHELL_ROOT"])
                if state == "before":
                    (native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").unlink()
            with Host(self, section="printers") as p:
                p.rows("spark-shell://printers/rows")
                page = self.page(p)
            with Host(self, section="scanners") as p:
                p.rows("spark-shell://scanners/rows")
            switch = next(r for r in page["rows"] if r["id"] == "printers:discovery")
            if state == "unread":
                self.assertEqual((switch.get("row_kind"), switch["columns"], switch.get("switch")), ("fact", ["not read"], None), switch)
                self.assertFalse(any(r["id"] == "printers:found:none" for r in page["rows"]), "unread says nothing was found by no one")
            else:
                self.assertEqual(switch["switch"]["on"], state != "off", state)
            self.assertEqual(self.asked(), [], state)

    def test_a_call_while_discovery_cannot_be_read_is_refused_and_asks_nothing(self):
        stub = self.home / "bin/systemctl"
        stub.write_text("#!/bin/sh\nexit 1\n")
        stub.chmod(0o755)
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            self.page(p)
            for tool in ("printers_discovery_on", "printers_discovery_off"):
                got = p.call(tool)
                self.assertTrue(got.get("isError"), got)   # a fact, no switch: refused before any window
        self.assertEqual(self.asked(), [])

    def test_a_model_s_find_only_looks_and_with_discovery_off_answers_from_what_is_known(self):
        (self.home / "scanners.listed").write_text("escl:http://192.0.2.40:8080\n")
        from display_test import Provider as Host
        with Host(self, section="printers", authorized=False) as p:   # a model: no person's consent
            got = p.call("printers_find")
            self.ok(got)
            self.assertEqual((got["structuredContent"]["receipt"], got["structuredContent"]["discovery"]), ("no printer or scanner found", "off"))
        self.assertEqual(self.lookups(), [], "off: a model's find looks for nothing")
        with Host(self, section="printers") as p:
            self.ok(p.call("printers_look"))   # a person's find
        before = len(self.lookups())
        with Host(self, section="printers", authorized=False) as p:
            got = p.call("printers_find")
            self.assertEqual((got["structuredContent"]["receipt"], got["structuredContent"]["discovery"]), ("4 printers found, 1 scanner found", "off"))
        self.assertEqual(len(self.lookups()), before, "what a person's find left: no new lookup")
        self.discovery(True)
        with Host(self, section="printers", authorized=False) as p:
            got = p.call("printers_find")
            self.ok(got)
            self.assertNotIn("discovery", got["structuredContent"])
        self.assertGreater(len(self.lookups()), before, "on: it looks")
        # it only looks: no window, no package, no service, no firewall rule, no password
        self.assertEqual(self.asked(), [])
        self.assertFalse((self.home / "root.log").exists())
        self.assertEqual([c for c in self.cups()["calls"] if c[0] == "lpadmin"], [])

    def test_a_model_never_gets_the_switch_the_add_step_or_the_lookup(self):
        self.discovery(True)
        from display_test import Provider as Host
        with Host(self, section="printers", authorized=False) as p:
            self.page(p)
            for tool, arguments in (("printers_discovery_on", {}), ("printers_discovery_off", {}), ("printers_look", {}),
                                    ("printers_add", {"address": DNSSD}), ("printers_add", {"address": "192.0.2.20"})):
                got = p.call(tool, **arguments)
                self.assertTrue(got.get("isError") or "error" in got, (tool, got))
        with Host(self, section="firewall", authorized=False) as p:
            for tool in ("printers_discovery_on", "printers_discovery_off"):
                got = p.call(tool)
                self.assertTrue(got.get("isError") or "error" in got, (tool, got))
        self.assertEqual([c for c in self.cups()["calls"] if c[0] == "lpadmin"], [])
        self.assertFalse((self.home / "config/spark-shell/scanners.json").exists())
        self.assertFalse((self.home / "window").exists(), "no window opened")
        self.assertEqual(self.asked(), [])

    def test_find_finds_a_scanner_with_no_printer_over_usb_and_over_the_network(self):
        self.none_found()
        for listed, name in (("genesys:libusb:001:004\n", "usb"), ("escl:http://192.0.2.40:8080\n", "network")):
            with self.subTest(over=name):
                (self.home / "scanners.listed").write_text(listed)
                from display_test import Provider as Host
                with Host(self, section="printers") as p:
                    got = p.call("printers_look")   # a person's find, discovery off
                    self.ok(got)
                    self.assertEqual(got["structuredContent"]["receipt"], "1 scanner found")
                    page = self.page(p)
                scanners = [r for r in page["rows"] if r["id"].startswith("printers:scanner:")]
                self.assertEqual([r["text"] for r in scanners], ["Office scanner"], page)
                self.assertEqual(page["opens_on"], scanners[0]["id"])
                with Host(self, section="printers", authorized=False) as p:   # a model's find, from what that find left
                    self.assertEqual(p.call("printers_find")["structuredContent"]["receipt"], "1 scanner found")

    def test_off_with_nothing_found_lights_the_switch_and_no_page_looks_by_itself(self):
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            p.rows("spark-shell://printers/rows")
            page = self.page(p)
            self.assertEqual([r["text"] for r in page["rows"]], ["network discovery", "add by address", "find printers and scanners"])
            switch = page["rows"][0]
            self.assertEqual((switch["row_kind"], switch["switch"]["on"], switch["group"]), ("switch", False, ""))
            self.assertEqual((page["title"], page["state"], page["opens_on"]), ("add a device", "", "printers:discovery"))
        with Host(self, section="scanners") as p:
            p.rows("spark-shell://scanners/rows")
        self.assertEqual(self.lookups(), [], "discovery off: nothing looked up when a page opens")

    def test_on_with_nothing_found_says_so_and_lights_find(self):
        self.discovery(True)
        self.none_found()
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            page = self.page(p)
        self.assertEqual([r["text"] for r in page["rows"]], ["no printer or scanner found", "network discovery", "add by address", "find printers and scanners"])
        self.assertTrue(page["rows"][0]["muted"])
        self.assertEqual((page["rows"][1]["switch"]["on"], page["opens_on"]), (True, "printers:find"))
        self.assertTrue(any("--formatted-device-list" in l for l in self.lookups()), "discovery on: the page looks when it opens")

    def test_a_printer_found_is_lit_and_scanners_stand_under_their_heading(self):
        self.discovery(True)
        (self.home / "scanners.listed").write_text("escl:http://192.0.2.40:8080\n")
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            page = self.page(p)
        rows = page["rows"]
        first = next(r for r in rows if r.get("tool") and r["tool"]["name"] == "printers_add" and r["tool"]["arguments"])
        self.assertEqual(page["opens_on"], first["id"])
        scanner = next(r for r in rows if r["text"] == "Office scanner")
        self.assertEqual((scanner["group"], scanner["sign"], scanner["children"]), ("scanners", "opens", "spark-shell://scanners/rows/scanner/ZXNjbDpodHRwOi8vMTkyLjAuMi40MDo4MDgw"))
        self.assertEqual([r["text"] for r in rows[-3:]], ["network discovery", "add by address", "find printers and scanners"])
        self.assertEqual(page["state"], "4 printers found")

    def test_a_scanner_found_and_no_printer_is_lit_under_scanners_with_no_line_that_says_no(self):
        self.discovery(True)
        self.none_found()
        (self.home / "scanners.listed").write_text("escl:http://192.0.2.40:8080\n")
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            page = self.page(p)
        self.assertEqual([r["text"] for r in page["rows"]], ["Office scanner", "network discovery", "add by address", "find printers and scanners"])
        self.assertEqual((page["opens_on"], page["state"]), (page["rows"][0]["id"], "1 scanner found"))
        with Host(self, section="scanners") as p:
            scanner = p.rows(page["rows"][0]["children"])
        self.assertEqual((scanner["rows"][-1]["text"], scanner["rows"][-1]["columns"]), ("address", ["192.0.2.40:8080"]))

    def test_an_account_that_may_not_add_a_printer_lights_add_by_address(self):
        run = self.home / "run"
        run.mkdir(exist_ok=True)
        (run / "spark-shell-printers.admin").write_text("")
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            page = self.page(p)
        self.assertEqual([(r["text"], r["columns"]) for r in page["rows"][:1]], [("printers", ["needs an administrator"])])
        self.assertEqual([r["text"] for r in page["rows"][2:]], ["add by address", "find printers and scanners"])
        self.assertEqual(page["opens_on"], "printers:address")

    def test_the_service_running_from_before_reads_on_with_its_line_under_the_switch(self):
        self.discovery(True)
        native = Path(self.env["SPARK_SHELL_ROOT"])
        (native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").unlink()
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            page = self.page(p)
        switch = next(i for i, r in enumerate(page["rows"]) if r["id"] == "printers:discovery")
        self.assertTrue(page["rows"][switch]["switch"]["on"])
        self.assertEqual((page["rows"][switch + 1]["text"], page["rows"][switch + 1]["muted"]), ("this computer's name is shown on the network", True))

    def raw_printer(self, answer):
        # No real transport: record the exact target and model an IPP reply, silence or a redirect.
        state = self.cups()
        state["devices"] = [dict(state["devices"][4], uri="socket://192.0.2.20:9100/?port=9100")]
        state["drivers"] = [["everywhere", "IPP Everywhere"]]
        self.state.write_text(json.dumps(state))
        self.env["IPP_ANSWER"] = answer
        curl = self.home / "bin/curl"
        curl.write_text("#!%s\nreply = %r\n" % (sys.executable, IPP_REPLY) + r"""
import json, os, sys
args = sys.argv[1:]
body = sys.stdin.buffer.read()
with open(os.path.join(os.environ["HOME"], "ipp.log"), "a") as log:
    print(json.dumps([args, body.hex()]), file=log)
if os.environ["IPP_ANSWER"] == "silent":
    sys.exit(28)
if os.environ["IPP_ANSWER"] == "redirect":
    # A redirect with a body that would otherwise pass. A client following it would contact the other host.
    if "--location" in args or "-L" in args:
        with open(os.path.join(os.environ["HOME"], "ipp.log"), "a") as log:
            print(json.dumps([["http://elsewhere.invalid:631/ipp/print"], ""]), file=log)
    reply = reply.replace(b"200 application/ipp", b"302 application/ipp")
sys.stdout.buffer.write(reply)
""")
        curl.chmod(0o755)

    def raw_row(self, p):
        page = self.page(p)
        self.assertFalse(next(r for r in page["rows"] if r["id"] == "printers:discovery")["switch"]["on"])
        self.assertEqual(len(page["rows"]), 4, page)
        return next(r for r in page["rows"] if r["text"] == BROTHER)

    def one_ipp(self):
        log = self.home / "ipp.log"
        self.assertTrue(log.is_file(), "no IPP request")
        (args, data), = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual([a for a in args if "://" in a], ["http://192.0.2.20:631/ipp/print"])
        self.assertEqual(args[0], "--disable")
        self.assertEqual(args[args.index("--write-out") + 1], "\n%{http_code} %{content_type}")
        self.assertEqual(args[args.index("--noproxy") + 1], "*")
        self.assertEqual(args[args.index("--max-redirs") + 1], "0")
        self.assertFalse(set(args) & {"--location", "-L"})
        self.assertEqual(bytes.fromhex(data)[2:4], b"\x00\x0b")
        self.assertIn(b"ipp://192.0.2.20/ipp/print", bytes.fromhex(data))
        self.assertEqual(self.asked(), [])
        self.assertFalse(any(line.startswith("avahi") for line in self.lookups()))

    def test_find_keeps_the_raw_row_when_lpinfo_m_fails(self):
        self.raw_printer("yes")
        state = self.cups()
        state["drivers_refused"] = True
        self.state.write_text(json.dumps(state))
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            self.ok(p.call("printers_look"))
            row = self.raw_row(p)
        self.assertEqual(row["columns"], ["network"])
        self.assertEqual(row["tool"], {"name": "printers_add", "arguments": {"address": state["devices"][0]["uri"]}})
        self.assertEqual(self.cups()["calls"].count(["lpinfo", "-m"]), 1)
        self.assertFalse((self.home / "ipp.log").exists())

    def test_raw_printer_answers_on_ipp_and_is_added_only_after_confirmation(self):
        self.raw_printer("yes")
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            self.page(p)
            self.assertFalse((self.home / "ipp.log").exists())
            self.ok(p.call("printers_look"))
            row = self.raw_row(p)
            self.assertFalse(any(c[0] == "lpadmin" for c in self.cups()["calls"]))
            self.assertEqual(row["at"], "192.0.2.20")
            got = p.call(row["tool"]["name"], **row["tool"]["arguments"])
            self.ok(got)
            self.assertEqual(got["structuredContent"]["open"], "spark-shell://printers/rows/printer/Brother_HL-L2350DW_series")
        self.one_ipp()
        q = self.cups()["queues"]["Brother_HL-L2350DW_series"]
        self.assertEqual((q["uri"], q["driver"], q["description"], q["shared"]),
                         ("ipp://192.0.2.20/ipp/print", "everywhere", BROTHER, False))

    def silent_row(self, language, words, answer="silent"):
        self.raw_printer(answer)
        self.env["SPARK_LANG"] = language
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            self.ok(p.call("printers_look"))
            row = self.raw_row(p)
            self.assertEqual((row["columns"], row["sign"], row.get("muted"), row["tool"], row["children"], row["more"]),
                             ([words], "blank", True, None, None, []))
            self.assertEqual(row["row_kind"], "fact")
            self.assertTrue(row["end"])
            self.assertEqual(row, self.raw_row(p))
        self.one_ipp()
        self.assertFalse(any(c[0] == "lpadmin" for c in self.cups()["calls"]))

    def test_silent_raw_printer_needs_a_driver_in_english(self):
        self.silent_row("en", "needs a driver")

    def test_silent_raw_printer_needs_a_driver_in_portuguese(self):
        self.silent_row("pt_BR", "precisa de driver")

    def test_silent_raw_printer_needs_a_driver_in_spanish(self):
        self.silent_row("es", "necesita controlador")

    def test_raw_printer_redirect_to_another_host_is_not_followed(self):
        self.silent_row("en", "needs a driver", "redirect")

    def test_find_with_discovery_off_looks_once_for_both_kinds(self):
        (self.home / "scanners.listed").write_text("escl:http://192.0.2.40:8080\n")
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            find = next(r for r in self.page(p)["rows"] if r["id"] == "printers:find")["tool"]
            self.assertEqual(find, {"name": "printers_look", "arguments": {}, "said": "find"}, "a person's find: the lookup")
            got = p.call("printers_look")
            self.ok(got)
            self.assertEqual(got["structuredContent"]["receipt"], "4 printers found, 1 scanner found")
            page = self.page(p)
        self.assertEqual(len(self.lookups()), 2, self.lookups())   # lpinfo once, SANE's list once
        self.assertIn("Office scanner", [r["text"] for r in page["rows"]])

    def test_add_by_address_ends_on_the_printer_page_the_scanner_or_says_nothing_answered(self):
        state = self.cups()
        state["queues"].clear()
        state["default"] = ""
        state["ipp_models"] = {"ipp://192.0.2.20/ipp/print": "Brother HL-L2350DW series"}
        self.state.write_text(json.dumps(state))
        (self.home / "scanners.answer").write_text("escl:http://192.0.2.20:80\nescl:http://192.0.2.40:80\n")
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            got = p.call("printers_add", address="192.0.2.20")   # both answer: the printer's page; its scanner kept
            self.assertIn("structuredContent", got, got)
            self.ok(got)
            self.assertEqual(got["structuredContent"]["open"], "spark-shell://printers/rows/printer/192_0_2_20")
            self.assertNotIn("lit", got["structuredContent"])
            self.assertEqual(self.cups()["default"], "192_0_2_20")   # the first printer is the default
            printer = p.rows("spark-shell://printers/rows/printer/192_0_2_20")
            self.assertEqual((printer["title"], printer["rows"][0]["text"]), ("Brother HL-L2350DW series", "print a test page"))
            # one name everywhere: the receipt, its row on printing and the default printer's list; never 192_0_2_20
            self.assertEqual(got["structuredContent"]["receipt"], "added Brother HL-L2350DW series")
            # the answer brings printing's rows as they are now: the list beside the new printer's page holds it
            self.assertIn("Brother HL-L2350DW series", [r["text"] for r in got["structuredContent"]["rows"]["rows"]])
            printing = p.rows("spark-shell://printers/rows")
            self.assertIn("Brother HL-L2350DW series", [r["text"] for r in printing["rows"]])
            default = next(r for r in printing["rows"] if r.get("step") and r["step"].get("values") and any(v["sent"] == "192_0_2_20" for v in r["step"]["values"]))
            self.assertEqual([v["shown"] for v in default["step"]["values"]], ["Brother HL-L2350DW series"])
            self.assertNotIn("192_0_2_20", json.dumps([r.get("text") for r in printing["rows"]] + [r.get("columns") for r in printing["rows"]]))
            state = self.cups()
            state["admin"] = False   # a scanner by address needs no administrator
            self.state.write_text(json.dumps(state))
            got = p.call("printers_add", address="192.0.2.40")   # a scanner alone: printing, with it lit
            self.ok(got)
            self.assertEqual(got["structuredContent"]["open"], "spark-shell://printers/rows")
            self.assertEqual(got["structuredContent"]["lit"], "scanners:row:scanner-ZXNjbDpodHRwOi8vMTkyLjAuMi40MDo4MA")
            self.assertEqual(got["structuredContent"]["receipt"], "added 192.0.2.40")
            got = p.call("printers_add", address="192.0.2.40")   # added before, no printer there: lit, no line
            self.ok(got)
            self.assertEqual((got["structuredContent"]["open"], got["structuredContent"]["lit"], got["structuredContent"]["receipt"]),
                             ("spark-shell://printers/rows", "scanners:row:scanner-ZXNjbDpodHRwOi8vMTkyLjAuMi40MDo4MA", ""))
            state = self.cups()
            state["admin"] = True
            self.state.write_text(json.dumps(state))
            before = set(self.cups()["queues"])
            got = p.call("printers_add", address="unreachable.example")
            self.assertTrue(got.get("isError"), got)
            self.assertEqual(got["structuredContent"]["receipt"], "no printer or scanner answered at unreachable.example")
            self.assertEqual(set(self.cups()["queues"]), before, "nothing answered: no queue")
            got = p.call("printers_add", address="h..local")
            self.assertEqual(got["structuredContent"]["receipt"], "address: an ip address such as 192.0.2.20, or a uri")
        kept = json.loads((self.home / "config/spark-shell/scanners.json").read_text())
        self.assertEqual([k["id"] for k in kept], ["escl:http://192.0.2.20:80", "escl:http://192.0.2.40:80"])   # per account, nothing under /etc

    def test_a_printer_from_the_list_ends_on_its_page(self):
        self.discovery(True)
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            self.page(p)
            got = p.call("printers_add", address=DNSSD)
            self.ok(got)
            self.assertEqual(got["structuredContent"]["open"], "spark-shell://printers/rows/printer/HP_DeskJet_2800_series_A6D4D3")
        self.assertFalse((self.home / "config/spark-shell/scanners.json").exists(), "a printer from the list is not tried as a scanner")

    def test_printing_opens_on_add_a_device_while_nothing_is_added(self):
        state = self.cups()
        state["queues"].clear()
        state["jobs"] = []
        self.state.write_text(json.dumps(state))
        from display_test import Provider as Host
        with Host(self, section="printers") as p:
            main = p.rows("spark-shell://printers/rows")
        self.assertEqual(main["opens_on"], "scanners:row:add")
        self.assertNotIn("add a device", [r["text"] for r in main["rows"]], "scanners holds the link where it runs")


if __name__ == "__main__":
    unittest.main(verbosity=2)
