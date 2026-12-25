#!/usr/bin/env python3
"""Group four's pages (accounts, power, storage, printing, notifications, system, about), each read and set the way home
reads and sets it, in a scratch home with stubs (home_controls_test's Pages): nothing of this machine's is asked or
changed. No user is made or removed, nothing suspends or powers off, no drive is mounted, no printer added: the tools
each page calls are stand-ins that keep what they were told in the scratch home."""
import json
import os
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import home_controls_test as hc  # noqa: E402
from mcp_client import Provider  # noqa: E402


class System(hc.Pages):
    def setUp(self):
        super().setUp()
        (self.root / "os-release").write_text('ID=fixture\nNAME="Fixture Linux"\nPRETTY_NAME="Fixture Linux"\n')

    def rows(self, section, uri=None, config=""):
        return json.loads(self.read(section, uri or "spark-shell://%s/rows" % section, config))["rows"]

    def by_id(self, rows):
        return {r["id"]: r for r in rows}

    # --- about
    def test_about_is_one_page_spark_shell_first_then_the_machine(self):
        rows = self.rows("system", "spark-shell://system/rows/details")
        own = [r["id"] for r in rows if r.get("group") == "spark-shell"]
        self.assertEqual(own[0], "system:fact:version", own)
        self.assertEqual(own[-3:], ["system:project", "system:license", "system:credits"], own)
        names = [r["text"] for r in rows]
        for gone in ("battery", "screens", "spark-shell", "spark-dialog", "license and credits", "system", "packages"):
            self.assertNotIn(gone, names, rows)
        for here in ("name", "kernel", "install folder"):
            self.assertIn(here, names, rows)
        got = self.by_id(rows)
        # the release is spark-shell's, with no v; never the dialog's crate
        dialog = [line.split('"')[1] for line in (REPO / "component/dialog/Cargo.toml").read_text().splitlines() if line.startswith("version = ")][0]
        self.assertNotIn(dialog, got["system:fact:version"]["columns"][0])
        self.assertFalse(got["system:fact:version"]["columns"][0].startswith("v"), got["system:fact:version"])
        self.assertIsNone(got["system:fact:version"].get("tool"))
        self.assertIsNone(got["system:fact:version"].get("children"))
        # project acts (the browser), license and credits open their pages, the rest are facts
        self.assertEqual(got["system:project"]["tool"]["name"], "about_site")
        self.assertEqual(got["system:license"]["columns"], ["mit"])
        for k in ("system:license", "system:credits"):
            self.assertTrue(got[k]["page"].startswith("spark-shell://system/page/"), got[k])
        self.assertEqual(rows[-1]["id"], "system:copy-details")

    def test_about_s_license_and_credits_pages_are_the_files(self):
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "system"], self.env) as p:
            for k, first in (("system:license", "MIT License"), ("system:credits", None)):
                rows = json.loads(p.ask("resources/read", {"uri": "spark-shell://system/rows/details"})["result"]["contents"][0]["text"])["rows"]
                uri = next(r for r in rows if r["id"] == k)["page"]
                page = json.loads(p.ask("resources/read", {"uri": uri})["result"]["contents"][0]["text"])
                self.assertTrue(page["lines"], page)
                if first:
                    self.assertEqual(page["lines"][0].strip(), first)

    def test_copy_details_copies_every_fact(self):
        # a wl-copy stand-in keeps what it was given: battery, screens and the dialog leave the page, not the copy
        copy = self.root / "bin/wl-copy"
        copy.write_text('#!/bin/sh\ncat > "$HOME/copied"\n')
        copy.chmod(0o755)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "system"], self.env) as p:
            said = p.call("system_copy_details")
        self.assertFalse(said.get("isError"), said)
        out = (self.root / "copied").read_text()
        for word in ("spark-shell", "version", "hardware", "operating system", "desktop", "spark-dialog", "Fixture Linux"):
            self.assertIn(word, out)

    # --- system
    def test_system_is_four_rows_and_about_with_no_lines(self):
        rows = self.rows("system")
        self.assertEqual([r["id"] for r in rows], ["system:check", "system:updates", "system:running", "system:software", "system:about"])
        self.assertEqual([r["text"] for r in rows], ["check", "updates", "processes", "software", "about"])
        self.assertTrue(all(not r.get("line") for r in rows), rows)
        got = self.by_id(rows)
        self.assertIn(got["system:updates"]["columns"][0], ("up to date", "no release named") + tuple(
            c for c in got["system:updates"]["columns"] if c.endswith(" available")))
        self.assertFalse(got["system:updates"]["columns"][0].startswith("v"), got["system:updates"])

    def test_processes_says_memory_in_gb_of_the_total_about_shows(self):
        (self.root / "proc/meminfo").write_text("MemTotal:       16000000 kB\nMemAvailable:   12800000 kB\n")
        rows = self.by_id(self.rows("system"))
        self.assertEqual(rows["system:running"]["columns"], ["3.1 of 15 gb memory in use"])
        about = self.by_id(self.rows("system", "spark-shell://system/rows/details"))
        self.assertEqual(about["system:fact:memory"]["columns"], ["15 gb"])


def load_tests(loader, tests, pattern):   # group four's cases alone: the pages Pages walks run in home_controls_test
    return unittest.TestSuite(System(n) for n in System.__dict__ if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
