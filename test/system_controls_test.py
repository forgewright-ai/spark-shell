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


    # --- notifications
    def notifications_here(self, history=()):
        """A session bus (its socket in the runtime folder) and a dbus-send that keeps what it was asked; with HISTORY,
        a server of ours that runs (a sleep, its state file by its pid and start) with those (id, app, summary)."""
        import socket, subprocess
        bus = socket.socket(socket.AF_UNIX)
        bus.bind(str(self.root / "run/bus"))
        self.addCleanup(bus.close)
        send = self.root / "bin/dbus-send"
        send.write_text('#!/bin/sh\necho "$*" >> "$HOME/dbus.log"\ncase "$*" in *.Restore*) echo "   boolean true" ;; esac\n')
        send.chmod(0o755)
        if history:
            sleeper = subprocess.Popen(["sleep", "60"])
            self.addCleanup(sleeper.wait)
            self.addCleanup(sleeper.kill)
            born = Path("/proc/%d/stat" % sleeper.pid).read_text().rsplit(") ", 1)[1].split()[19]
            (self.root / "run/spark-shell-notifications.state").write_text(json.dumps(
                {"pid": sleeper.pid, "born": born, "drawer": True, "shown": [],
                 "history": [{"id": i, "app": a, "summary": t} for i, a, t in history]}))

    def test_do_not_disturb_is_a_switch_and_clear_all_is_dimmed_with_nothing_on_the_screen(self):
        self.notifications_here()
        rows = self.rows("notifications")
        self.assertEqual([r["id"] for r in rows], ["notifications:switch:do_not_disturb", "notifications:row:clear-all"], rows)
        self.assertEqual(rows[0]["text"], "do not disturb")
        self.assertFalse(rows[0].get("line"), rows[0])
        self.assertEqual((rows[1]["text"], rows[1].get("muted")), ("clear all", True))
        done, _ = self.walk("notifications", "")
        self.assertEqual(done, ["notifications:switch:do_not_disturb"])
        self.assertIn("DO_NOT_DISTURB=yes", (self.root / "config/spark-shell/config").read_text())

    @unittest.skipUnless(Path("/proc/self/stat").exists(), "a running server is read by /proc, Linux's")
    def test_a_history_row_shows_that_one_again_its_app_at_the_end(self):
        self.notifications_here(history=[(7, "thunderbird", "Lunch on Friday?"), (5, "foot", "Build finished")])
        rows = self.rows("notifications")
        hist = [r for r in rows if r.get("group") == "history"]
        self.assertEqual([(r["text"], r["columns"], r.get("end"), r["tool"]) for r in hist],
                         [("Lunch on Friday?", ["thunderbird"], True, {"name": "notifications_restore", "arguments": {"id": "7"}}),
                          ("Build finished", ["foot"], True, {"name": "notifications_restore", "arguments": {"id": "5"}})])
        self.assertNotIn("show the last one again", [r["text"] for r in rows])
        self.config("")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "notifications"], self.env) as p:
            p.rows("notifications")
            said = p.call("notifications_restore", id="5")
            self.assertFalse(said.get("isError"), said)
            self.assertTrue(p.call("notifications_restore", id="99").get("isError"), "not in the history")
        self.assertIn("Restore uint32:5", (self.root / "dbus.log").read_text())

    # --- power
    def power_here(self):
        """A runit machine (the fixture's) that can suspend, its restart and shut down through sudo's rule (sudo a stub
        that refuses: nothing here acts), in a session, with a battery at 80% that discharges."""
        (self.root / "state/spark-shell").mkdir(parents=True, exist_ok=True)
        (self.root / "state/spark-shell/power.sudoers").write_text("%wheel ALL=(root) NOPASSWD: /usr/bin/true\n")
        (self.root / "sys/power").mkdir(parents=True, exist_ok=True)
        (self.root / "sys/power/state").write_text("freeze mem disk\n")
        b = self.root / "sys/class/power_supply/BAT0"
        b.mkdir(parents=True, exist_ok=True)
        for k, v in {"type": "Battery", "present": "1", "capacity": "80", "status": "Discharging", "energy_now": "40000000",
                     "energy_full": "50000000", "energy_full_design": "60000000", "power_now": "20000000", "cycle_count": "123"}.items():
            (b / k).write_text(v + "\n")
        self.env.update({"WAYLAND_DISPLAY": "wayland-9", "SWAYSOCK": str(self.root / "run/no-sway.sock")})

    def test_power_is_five_steps_with_no_headings_then_the_battery_and_its_two_switches(self):
        self.power_here()
        rows = self.rows("power")
        self.assertEqual([(r["id"], r["text"], r.get("group")) for r in rows], [
            ("power:lock", "lock", None), ("power:logout", "log out", None),
            ("power:suspend", "suspend", ""), ("power:restart", "restart", ""), ("power:shutdown", "shut down", ""),
            ("power:row:charge", "charge", "battery"), ("power:row:capacity", "maximum capacity", "battery"),
            ("power:row:cycles", "charge cycles", "battery"), ("power:row:power", "power draw", "battery"),
            ("power:switch:battery_warning", "warn at 15%", "low battery"), ("power:switch:battery_shutdown", "shut down at 3%", "low battery")])
        by = self.by_id(rows)
        self.assertEqual(by["power:row:charge"]["columns"], ["80% \u00b7 discharging \u00b7 2:00"])
        self.assertEqual([by["power:row:" + k]["columns"] for k in ("capacity", "cycles", "power")], [["83%"], ["123"], ["20.0 w"]])
        self.assertFalse(any(by["power:row:" + k].get("muted") for k in ("charge", "capacity", "cycles", "power")))
        self.assertEqual([by["power:" + k].get("key") for k in ("lock", "logout", "restart", "shutdown")], ["Super+Esc", "Super+Shift+E", "F11", "F12"])
        for k in ("logout", "restart", "shutdown"):   # what the step closes is its sentence, not a column
            self.assertEqual((by["power:" + k]["columns"], by["power:" + k].get("line")), ([], "nothing open to close"), k)
        self.assertNotIn("power:row:battery", by)

    def test_power_s_low_battery_switches_walk_and_land_in_the_config(self):
        self.power_here()
        done, calls = self.walk("power", "")
        self.assertEqual(done, ["power:switch:battery_warning", "power:switch:battery_shutdown"])
        self.assertEqual([c[0] for c in calls], ["power_battery_warning", "power_battery_shutdown"])
        conf = (self.root / "config/spark-shell/config").read_text()
        self.assertIn("BATTERY_WARNING=no", conf)
        self.assertIn("BATTERY_SHUTDOWN=no", conf)

    def test_desktop_power_turns_the_low_battery_switches_as_the_page_does(self):
        import subprocess
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        run = lambda *a: subprocess.run(["sh", str(REPO / "spark-shell"), "desktop", "power", *a], env=self.env, capture_output=True, text=True, timeout=30)
        off, bad = run("battery-shutdown", "off"), run("battery-warning", "maybe")
        self.assertEqual((off.returncode, off.stdout.strip()), (0, "shut down at low battery off"), off.stderr)
        self.assertEqual((bad.returncode, bad.stdout.strip()), (1, "it takes on or off"))
        self.assertIn("BATTERY_SHUTDOWN=no", (self.root / "config/spark-shell/config").read_text())

    def test_power_with_no_battery_has_no_battery_group(self):
        rows = self.rows("power")
        self.assertFalse([r for r in rows if r.get("group") in ("battery", "low battery")], rows)

    def config(self, text):
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n" + text)


def load_tests(loader, tests, pattern):   # group four's cases alone: the pages Pages walks run in home_controls_test
    return unittest.TestSuite(System(n) for n in System.__dict__ if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
