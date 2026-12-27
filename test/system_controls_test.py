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
        self.assertEqual(got["system:license"]["columns"], ["GPL-3.0-only"])
        for k in ("system:license", "system:credits"):
            self.assertTrue(got[k]["page"].startswith("spark-shell://system/page/"), got[k])
        self.assertEqual(rows[-1]["id"], "system:copy-details")

    def test_about_s_license_and_credits_pages_are_the_files(self):
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "system"], self.env) as p:
            for k, first in (("system:license", "GNU GENERAL PUBLIC LICENSE"), ("system:credits", None)):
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
        self.assertRegex(got["system:updates"]["columns"][0], r"^(up to date(, \d+ days? ago)?|no release named|\S+ available)$")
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
        self.assertEqual((rows[1]["text"], rows[1].get("muted"), rows[1].get("row_kind")), ("clear all", True, "does"))   # in place, not a note apart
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
        self.assertEqual((bad.returncode, bad.stdout.strip()), (1, "battery-warning takes on or off"))
        self.assertIn("BATTERY_SHUTDOWN=no", (self.root / "config/spark-shell/config").read_text())

    def test_the_charge_says_its_time_left_in_every_language(self):
        """The charge row's time left is the time alone, in en, es and pt_BR (es and pt_BR put their word first)."""
        self.power_here()
        for lang, state in (("en", "discharging"), ("es", "descargando"), ("pt_BR", "descarregando")):
            rows = self.rows("power", config="LANG_UI=%s\n" % lang)
            charge = next(r for r in rows if r["id"] == "power:row:charge")
            self.assertEqual(charge["columns"][0].split(" \u00b7 "), ["80%", state, "2:00"], lang)

    def test_power_with_no_battery_has_no_battery_group(self):
        rows = self.rows("power")
        self.assertFalse([r for r in rows if r.get("group") in ("battery", "low battery")], rows)

    # --- storage
    def storage_here(self):
        """A machine of three disks inside (the system one, an nvme; a WD of no partition; a Seagate of two, one mounted),
        a USB stick of one volume, mounted, and an encrypted one unlocked and mounted,
        lsblk and df stubs that answer so; udisksctl a stub that refuses: nothing is mounted or ejected. Two network
        drives saved, one to connect at login; gvfs answers nothing here, so neither is connected."""
        import json
        bins = self.root / "bin"
        blk = {"blockdevices": [
          {"name": "/dev/nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "rm": False, "hotplug": False, "size": 512110190592, "start": None, "model": "Samsung SSD 980", "vendor": None, "label": None, "fstype": None, "mountpoints": [None], "uuid": None, "partuuid": None, "maj:min": "259:0", "serial": "S1", "wwn": None,
           "children": [{"name": "/dev/nvme0n1p2", "path": "/dev/nvme0n1p2", "type": "part", "rm": False, "hotplug": False, "size": 511000000000, "start": 2048, "model": None, "vendor": None, "label": None, "fstype": "ext4", "mountpoints": ["/"], "uuid": "u1", "partuuid": "p1", "maj:min": "259:2", "serial": None, "wwn": None}]},
          {"name": "/dev/sda", "path": "/dev/sda", "type": "disk", "rm": False, "hotplug": False, "size": 1000204886016, "start": None, "model": "WDC WD10", "vendor": "ATA", "label": None, "fstype": None, "mountpoints": [None], "uuid": None, "partuuid": None, "maj:min": "8:0", "serial": "W1", "wwn": None, "children": []},
          {"name": "/dev/sdd", "path": "/dev/sdd", "type": "disk", "rm": False, "hotplug": False, "size": 2000398934016, "start": None, "model": "ST2000", "vendor": "ATA", "label": None, "fstype": None, "mountpoints": [None], "uuid": None, "partuuid": None, "maj:min": "8:48", "serial": "S2", "wwn": None,
           "children": [{"name": "/dev/sdd1", "path": "/dev/sdd1", "type": "part", "rm": False, "hotplug": False, "size": 1000000000000, "start": 2048, "model": None, "vendor": None, "label": "photos", "fstype": "ext4", "mountpoints": ["/srv/photos"], "uuid": "u4", "partuuid": "p4", "maj:min": "8:49", "serial": None, "wwn": None},
                        {"name": "/dev/sdd2", "path": "/dev/sdd2", "type": "part", "rm": False, "hotplug": False, "size": 900000000000, "start": 1953125000, "model": None, "vendor": None, "label": None, "fstype": "ntfs", "mountpoints": [None], "uuid": "u5", "partuuid": "p5", "maj:min": "8:50", "serial": None, "wwn": None}]},
          {"name": "/dev/sdc", "path": "/dev/sdc", "type": "disk", "rm": True, "hotplug": True, "size": 31000000000, "start": None, "model": "Safe", "vendor": "USB", "label": None, "fstype": None, "mountpoints": [None], "uuid": None, "partuuid": None, "maj:min": "8:32", "serial": "U2", "wwn": None,
           "children": [{"name": "/dev/sdc1", "path": "/dev/sdc1", "type": "part", "rm": True, "hotplug": True, "size": 30900000000, "start": 2048, "model": None, "vendor": None, "label": None, "fstype": "crypto_LUKS", "mountpoints": [None], "uuid": "u6", "partuuid": "p6", "maj:min": "8:33", "serial": None, "wwn": None,
             "children": [{"name": "/dev/mapper/luks-u6", "path": "/dev/mapper/luks-u6", "type": "crypt", "rm": True, "hotplug": True, "size": 30880000000, "start": None, "model": None, "vendor": None, "label": "SAFE", "fstype": "ext4", "mountpoints": ["/run/media/ada/SAFE"], "uuid": "u7", "partuuid": None, "maj:min": "254:0", "serial": None, "wwn": None}]}]},
          {"name": "/dev/sdb", "path": "/dev/sdb", "type": "disk", "rm": True, "hotplug": True, "size": 15500000000, "start": None, "model": "Flash", "vendor": "USB", "label": None, "fstype": None, "mountpoints": [None], "uuid": None, "partuuid": None, "maj:min": "8:16", "serial": "U1", "wwn": None,
           "children": [{"name": "/dev/sdb1", "path": "/dev/sdb1", "type": "part", "rm": True, "hotplug": True, "size": 15400000000, "start": 2048, "model": None, "vendor": None, "label": "STICK", "fstype": "vfat", "mountpoints": ["/run/media/ada/STICK"], "uuid": "u2", "partuuid": "p2", "maj:min": "8:17", "serial": None, "wwn": None}]}]}
        (self.root / "lsblk.json").write_text(json.dumps(blk))
        (bins / "lsblk").write_text('#!/bin/sh\ncat "$HOME/lsblk.json"\n'); (bins / "lsblk").chmod(0o755)
        (bins / "df").write_text('#!/bin/sh\nfor a; do m=$a; done\necho "Filesystem 1024-blocks Used Available Capacity Mounted on"\ncase $m in /) echo "/dev/nvme0n1p2 500000000 300000000 200000000 60% /" ;; *) echo "/dev/sdb1 15000000 2000000 13000000 13% $m" ;; esac\n'); (bins / "df").chmod(0o755)
        (bins / "udisksctl").write_text("#!/bin/sh\nexit 1\n"); (bins / "udisksctl").chmod(0o755)
        (self.root / "native/usr/share/gvfs/mounts").mkdir(parents=True, exist_ok=True)
        (self.root / "native/usr/share/gvfs/mounts/smb.mount").write_text("[Mount]\n")
        import subprocess
        for a, l in (("smb://nas.local/media", "login"), ("smb://nas.local/backup", "-")):
            subprocess.run(["python3", "-I", str(REPO / "lib/netdrive.py"), "save", str(self.root / "config/spark-shell/netdrives"), a, "--user=ada", "--login=" + l], check=True, capture_output=True)

    def test_storage_is_the_system_disk_then_a_row_a_disk_and_drive_then_the_network_drives(self):
        self.storage_here()
        rows = self.rows("storage")
        self.assertEqual([(r["text"], r.get("group"), r.get("columns")) for r in rows], [
            ("system disk", None, ["190.7 gb free of 476.8 gb"]), ("ATA WDC WD10", None, ["931.5 gb"]),
            ("photos", "ATA ST2000", ["12.4 gb free"]), ("sdd2", "ATA ST2000", ["838.2 gb"]),   # partitions apart where a disk has two
            ("SAFE", None, ["12.4 gb free"]), ("STICK", None, ["12.4 gb free"]),
            ("media", "network drives", ["not connected"]), ("backup", "network drives", ["not connected"]),   # by the share alone
            ("connect to server", "network drives", [])])
        disk, safe, stick, media = rows[0], rows[4], rows[5], rows[6]
        self.assertEqual(disk["children"], "spark-shell://system/rows/space")
        # an unlocked encrypted volume: lock is among its actions, never a row of its own beside unlock
        self.assertEqual([m["name"] for m in safe["more"]], ["storage_lock", "storage_eject"])
        self.assertFalse([r for r in rows if r["text"].startswith(("lock ", "unlock "))], rows)
        self.assertEqual([m["name"] for m in stick["more"]], ["storage_eject"], "eject is a drive's one action")
        self.assertEqual(stick["sign"], "dot")
        self.assertEqual([(m["name"], m.get("said")) for m in media["more"]], [("storage_view", "view")])
        self.assertTrue(media["more"][0]["children"].startswith("spark-shell://storage/rows/drive/"))
        self.assertNotIn("page", media)

    def test_an_unlocked_volume_with_no_file_system_inside_keeps_its_row_lock_and_eject(self):
        """Unlocked, but nothing listed inside it (no file system yet): no row takes its lock, so its own row stays,
        lock and eject its actions; the drive never vanishes (v0.238 said "lock sdc1")."""
        import json
        self.storage_here()
        blk = json.loads((self.root / "lsblk.json").read_text())
        inner = next(d for d in blk["blockdevices"] if d["name"] == "/dev/sdc")["children"][0]["children"][0]
        inner.update(fstype=None, label=None, mountpoints=[None], uuid=None)
        (self.root / "lsblk.json").write_text(json.dumps(blk))
        rows = self.rows("storage")
        self.assertEqual([r["text"] for r in rows if r.get("group") is None], ["system disk", "ATA WDC WD10", "sdc1", "STICK"])
        safe = next(r for r in rows if r["text"] == "sdc1")
        self.assertEqual([(m["name"], m["said"]) for m in safe["more"]], [("storage_lock", "lock"), ("storage_eject", "eject")], safe)
        self.assertTrue(safe["more"][0]["arguments"]["name"].startswith("fs:"))
        self.assertIsNone(safe.get("tool"))

    def test_a_network_drive_s_page_is_its_address_user_connect_at_login_and_forget(self):
        self.storage_here()
        uri = next(r for r in self.rows("storage") if r["text"] == "media")["more"][0]["children"]
        rows = self.rows("storage", uri)
        self.assertEqual([(r["text"], r.get("columns"), (r.get("switch") or {}).get("on")) for r in rows], [
            ("address", ["smb://nas.local/media"], None), ("user", ["ada"], None), ("connect at login", [], True), ("forget", [], None)])
        done, calls = self.walk("storage", "", uri=uri)
        self.assertEqual(done, ["storage:drive:login"])
        self.assertEqual([(c[0], c[1]) for c in calls], [("storage_login", {"address": "smb://nas.local/media", "state": "off"})])
        self.assertNotIn("login", (self.root / "config/spark-shell/netdrives").read_text().split("smb://nas.local/media")[1].splitlines()[0])

    def test_two_drives_of_one_share_name_are_told_apart_by_their_host(self):
        """A drive is named by its share alone; where two saved drives have the same share name, the host tells them
        apart, as partitions are. One not connected says so, with no dot."""
        import subprocess
        self.storage_here()
        subprocess.run(["python3", "-I", str(REPO / "lib/netdrive.py"), "save", str(self.root / "config/spark-shell/netdrives"), "smb://backup.local/media", "--user=ada", "--login=-"], check=True, capture_output=True)
        rows = [r for r in self.rows("storage") if r.get("group") == "network drives"]
        self.assertEqual([(r["text"], r.get("sign"), r.get("columns")) for r in rows], [
            ("media on nas.local", "blank", ["not connected"]), ("backup", "blank", ["not connected"]),
            ("media on backup.local", "blank", ["not connected"]), ("connect to server", "blank", [])])

    def test_updates_says_how_old_up_to_date_is_past_a_day_since_the_last_fetch(self):
        """Up to date is known as of the clone's last fetch that worked (update's stamp, else git's FETCH_HEAD where it
        holds lines): within a day it says so, past a day with its age in the firewall's words ("up to date, 3 days
        ago"); a fetch that failed leaves the age as it was. A clone of one release, here."""
        import subprocess
        import time
        clone = self.root / "clone"
        clone.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "one")
        git("tag", "v0.1")
        fetched = clone / ".git/FETCH_HEAD"
        fetched.write_text("0000000000000000000000000000000000000000\t\ttag 'v0.1' of origin\n")
        state = self.root / "fetch-state"
        said = lambda: subprocess.run(["sh", "-c", "STATE_DIR=%s; . src/dialog.sh; . src/system.sh\n" % state +
                                       "tl() { _f=$1; shift; printf \"$_f\" \"$@\"; }\n"
                                       "tln() { if [ \"$1\" = 1 ]; then printf \"$2\" \"$1\"; else printf \"$3\" \"$1\"; fi; }\n"
                                       "panel_version() { echo 0.1; }\nsystem_updates_state"],
                                      cwd=str(REPO), env=dict(self.env, REPO=str(clone)), capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(said(), "up to date")
        os.utime(fetched, (time.time() - 3 * 86400 - 60,) * 2)
        self.assertEqual(said(), "up to date, 3 days ago")
        os.utime(fetched, (time.time() - 86400 - 60,) * 2)
        self.assertEqual(said(), "up to date, 1 day ago")
        # a fetch that worked keeps its time; one that failed empties FETCH_HEAD and keeps nothing: the age stays
        subprocess.run(["sh", "-c", "STATE_DIR=%s; . src/dialog.sh; release_fetch_kept" % state], cwd=str(REPO), check=True)
        (state / "release.fetched").write_text("%d\n" % (time.time() - 5 * 86400 - 60))
        git("remote", "add", "origin", str(self.root / "gone"))
        subprocess.run(["git", "-C", str(clone), "fetch", "-q", "origin"], capture_output=True)
        self.assertEqual(fetched.stat().st_size, 0, "git empties FETCH_HEAD before it connects")
        self.assertEqual(said(), "up to date, 5 days ago")

    # --- accounts
    def accounts_here(self):
        """A fake world of three accounts: getent, id and pgrep read files of this home, and sudo is a stub that never
        runs anything: for the helper's role, enable and disable it edits those files, as the helper would, and logs
        every other step. Nothing of this machine's accounts is read or changed. The person running is ada."""
        import getpass
        me = getpass.getuser()
        homes = str(self.root / "homes")
        (self.root / "passwd").write_text("%s:x:1000:1000:Ada Lovelace,,,:%s/%s:/bin/bash\ngrace:x:1001:1001:Grace Hopper:%s/grace:/bin/bash\n"
                                          "linus:x:1002:1002::%s/linus:/usr/sbin/nologin\n" % (me, homes, me, homes, homes))
        (self.root / "group").write_text("%s:x:1000:\ngrace:x:1001:\nlinus:x:1002:\nfamily:x:1003:%s,grace\nwheel:x:10:%s\n" % (me, me, me))
        b = self.root / "bin"
        stubs = {
            "getent": 'case $1 in passwd) cat "$HOME/passwd" ;; group) cat "$HOME/group" ;; *) exit 2 ;; esac',
            "id": '[ "$1" = -nG ] || exec /usr/bin/id "$@"\nawk -F: -v n="$2" \'$1 == n { g = $1 } { split($4, m, ","); for (i in m) if (m[i] == n) g = g " " $1 } END { print g }\' "$HOME/group"',
            "pgrep": '[ "$2" = "%s" ]' % me,
            "sudo": 'echo "$*" >> "$HOME/sudo.log"\nwhile [ "${1#-}" != "$1" ]; do [ "$1" != -p ] || shift; shift; done\nshift\ncat > /dev/null\n'
                    'case $1 in\n  check) exit 0 ;;\n'
                    '  role) if [ "$3" = admin ]; then sed -i.b "s/^wheel:x:10:\\(.*\\)$/wheel:x:10:\\1,$2/" "$HOME/group"; else sed -i.b "/^wheel:/s/,$2//" "$HOME/group"; fi ;;\n'
                    '  disable) sed -i.b "/^$2:/s#:/bin/bash\\$#:/usr/sbin/nologin#" "$HOME/passwd" ;;\n'
                    '  enable) sed -i.b "/^$2:/s#:/usr/sbin/nologin\\$#:/bin/bash#" "$HOME/passwd" ;;\n'
                    # the helper's list of the accounts that run downloaded programs, root's (here the home's) and 0644
                    '  downloads) l="$SPARK_SHELL_ROOT/var/lib/spark-shell-accounts"; mkdir -p "$l"; chmod 0755 "$l"; touch "$l/downloads"\n'
                    '    { grep -v "^$2:" "$l/downloads"; [ "$3" != on ] || echo "$2:$(awk -F: -v n="$2" \'$1 == n { print $3 }\' "$HOME/passwd")"; } > "$l/new"; mv "$l/new" "$l/downloads"; chmod 0644 "$l/downloads" ;;\n'
                    'esac\necho "accounts: done"'}
        for name, text in stubs.items():
            (b / name).write_text("#!/bin/sh\n" + text + "\n")
            (b / name).chmod(0o755)
        helper = self.root / "native/usr/local/lib/spark-shell/accounts"
        helper.parent.mkdir(parents=True, exist_ok=True)
        helper.write_text("#!/bin/sh\nexit 1\n")
        helper.chmod(0o755)
        return me


    def test_accounts_is_the_users_first_then_your_account_and_groups(self):
        me = self.accounts_here()
        self.config("")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], self.env) as p:
            rows = p.rows("accounts")
        users = sorted([("grace", "", ["standard"]), (me, "", ["administrator, logged in"]), ("linus", "", ["standard, disabled"])])   # by name
        self.assertEqual([(r["text"], r.get("group"), r.get("columns")) for r in rows], users + [
            ("add a user", "", []), ("ai access", "your account", []), ("change password", "your account", []),
            ("family", "groups", ["%s, grace" % me]), ("add a group", "groups", [])])
        grace = next(r for r in rows if r["text"] == "grace")
        self.assertEqual((grace["sign"], grace.get("tool"), grace.get("more"), grace.get("page")), ("opens", None, [], None))
        self.assertTrue(grace["children"].startswith("spark-shell://accounts/rows/user/"))
        self.assertEqual([v["shown"] for v in rows[4]["step"]["values"]], ["off", "read only", "acts after you approve"])
        self.assertEqual(walk_controls_ids(self, Provider, self.env), ["accounts:ai"])

    def test_a_user_s_page_walks_its_account_type_and_log_in_your_own_is_facts(self):
        me = self.accounts_here()
        self.config("")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], self.env) as p:
            rows = {r["text"]: r for r in p.rows("accounts")}
            read = lambda uri: json.loads(p.ask("resources/read", {"uri": uri})["result"]["contents"][0]["text"])["rows"]
            page = lambda: read(rows["grace"]["children"])
            self.assertEqual([(r["text"], r.get("columns"), r.get("row_kind")) for r in page()], [
                ("name", ["grace"], "fact"), ("full name", ["Grace Hopper"], "fact"), ("account type", [], "choice"), ("log in", [], "switch"),
                ("run downloaded programs", [], "switch"), ("set password", [], "does"), ("groups", ["grace, family"], "fact"), ("remove", [], "does")])
            remove = page()[-1]
            self.assertEqual((remove["tool"], remove["more"]), ({"name": "accounts_remove", "arguments": {"name": "grace", "home": "keep"}, "ask": []}, []))
            # one remove: the dialog asks before it runs (destructive), keep working lit first, so Enter alone removes
            # nothing (component/dialog/tests/removal.rs); its two answers do what they say
            spec = next(t for t in p.ask("tools/list")["result"]["tools"] if t["name"] == "accounts_remove")
            self.assertTrue(spec["annotations"]["destructiveHint"])
            self.assertNotIn("remove grace", (self.root / "sudo.log").read_text() if (self.root / "sudo.log").exists() else "")
            for home in ("delete", "keep"):
                p.call("accounts_remove", name="linus", home=home)
                self.assertIn("remove linus %s" % home, (self.root / "sudo.log").read_text())
            from mcp_client import walk_controls
            done = walk_controls(self, p, "accounts", page=page)
            self.assertEqual(done, ["accounts:user:grace:type", "accounts:user:grace:login", "accounts:user:grace:downloads"])
            # an administrator's own page: its one control is the switch, after account type
            own = [(r["text"], r.get("row_kind")) for r in read(rows[me]["children"])]
            self.assertEqual(own, [("name", "fact"), ("full name", "fact"), ("account type", "fact"), ("run downloaded programs", "switch"), ("groups", "fact")])
            mine = lambda: read(rows[me]["children"])
            self.assertEqual(walk_controls(self, p, "accounts", page=mine), ["accounts:user:%s:downloads" % me])
        said = (self.root / "sudo.log").read_text()
        self.assertIn("role grace admin", said)
        self.assertIn("disable grace", said)
        self.assertIn("downloads grace on", said)
        self.assertIn("downloads %s on" % me, said)

    def test_run_downloaded_programs_is_off_on_every_install_and_root_s_list_alone_turns_it_on(self):
        """The switch (the security reviewer's terms A): off with no list, on only for a name in root's list, never
        from a list anybody can write or a link; a standard account's own page shows it as a fact, and no tool of a
        standard account's own turns it on: the helper runs for administrators alone (sudo's rule)."""
        me = self.accounts_here()
        self.config("")
        lst = self.root / "native/var/lib/spark-shell-accounts"
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], self.env) as p:
            rows = {r["text"]: r for r in p.rows("accounts")}
            switch = lambda who: next(r for r in json.loads(p.ask("resources/read", {"uri": rows[who]["children"]})["result"]["contents"][0]["text"])["rows"]
                                      if r["text"] == "run downloaded programs")
            self.assertFalse(switch("grace")["switch"]["on"])   # no list: off
            lst.mkdir(parents=True)
            (lst / "downloads").write_text("grace:1001\nlinus:1007\n")
            os.chmod(lst, 0o755)
            os.chmod(lst / "downloads", 0o644)
            self.assertTrue(switch("grace")["switch"]["on"])
            # linus's line names another number: a linus removed outside home and made again starts off
            self.assertFalse(switch("linus")["switch"]["on"])
            for mode in (0o666, 0o664):   # a list others may write is no list
                os.chmod(lst / "downloads", mode)
                self.assertFalse(switch("grace")["switch"]["on"], oct(mode))
            os.chmod(lst / "downloads", 0o644)
            os.chmod(lst, 0o777)
            self.assertFalse(switch("grace")["switch"]["on"])
            os.chmod(lst, 0o755)
            (lst / "downloads").rename(lst / "real")
            (lst / "downloads").symlink_to(lst / "real")
            self.assertFalse(switch("grace")["switch"]["on"])
        # turning it on or off is a person's step: a model's call, with no local grant, is refused and changes nothing
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], self.env) as p:
            import mcp_client
            mcp_client.PROTECTED.discard("accounts_downloads")   # no local grant: the call as a model's channel sends it
            try:
                refused = p.ask("tools/call", {"name": "accounts_downloads", "arguments": {"name": "linus", "to": "on"}})
            finally:
                mcp_client.PROTECTED.add("accounts_downloads")
            self.assertTrue("error" in refused or refused.get("result", {}).get("isError"), refused)
        self.assertNotIn("downloads linus", (self.root / "sudo.log").read_text() if (self.root / "sudo.log").exists() else "")
        # a standard account's own page: the fact, its value the catalog's on or off; nothing to set
        (self.root / "group").write_text((self.root / "group").read_text().replace("wheel:x:10:%s" % me, "wheel:x:10:"))
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], self.env) as p:
            rows = {r["text"]: r for r in p.rows("accounts")}
            own = json.loads(p.ask("resources/read", {"uri": rows[me]["children"]})["result"]["contents"][0]["text"])["rows"]
            fact = next(r for r in own if r["text"] == "run downloaded programs")
            self.assertEqual((fact["row_kind"], fact["columns"], fact.get("switch")), ("fact", ["off"], None))
            self.assertEqual([r["text"] for r in own][:4], ["name", "full name", "account type", "run downloaded programs"])

    def test_where_sudo_asks_the_account_type_pick_asks_the_password_and_changes_with_it(self):
        """sudo that asks for a password (no NOPASSWD rule): the account type pick carries the password request, as
        log in, set password and remove do; with the password the role changes, without it nothing does."""
        me = self.accounts_here()
        sudo = self.root / "bin/sudo"
        kept = sudo.read_text()
        # -n: sudo would have to ask, so it refuses; -S: the first line in is the password, s3cret or a refusal
        sudo.write_text(kept.replace('echo "$*" >> "$HOME/sudo.log"\n',
                                     'echo "$*" >> "$HOME/sudo.log"\ncase " $* " in *" -n "*) exit 1 ;; esac\n'
                                     'IFS= read -r pw; [ "$pw" = s3cret ] || { echo "Sorry, try again." >&2; exit 1; }\n', 1))
        self.config("")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], self.env) as p:
            rows = {r["text"]: r for r in p.rows("accounts")}
            page = json.loads(p.ask("resources/read", {"uri": rows["grace"]["children"]})["result"]["contents"][0]["text"])["rows"]
            kind = {r["text"]: r for r in page}
            self.assertEqual(kind["account type"]["step"]["set"]["ask"], ["password"])
            self.assertEqual(kind["log in"]["switch"]["turn_off"]["ask"], ["password"])
            self.assertEqual(kind["run downloaded programs"]["switch"]["turn_on"]["ask"], ["password"])
            self.assertEqual(kind["remove"]["tool"]["ask"], ["password"])
            bare = p.call("accounts_role", name="grace", role="admin")
            self.assertTrue(bare["isError"], bare)
            self.assertNotIn("grace", (self.root / "group").read_text().split("wheel:x:10:")[1])
            done = p.call("accounts_role", name="grace", role="admin", password="s3cret")
            self.assertFalse(done["isError"], done)
            self.assertIn("grace", (self.root / "group").read_text().split("wheel:x:10:")[1])

    def config(self, text):
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n" + text)


def walk_controls_ids(test, provider, env):   # the accounts page walked as home walks it: ai access, its one control
    from mcp_client import walk_controls
    with provider(["sh", str(REPO / "spark-shell"), "provide", "accounts"], env) as p:
        return walk_controls(test, p, "accounts")


def load_tests(loader, tests, pattern):   # group four's cases alone: the pages Pages walks run in home_controls_test
    return unittest.TestSuite(System(n) for n in System.__dict__ if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
