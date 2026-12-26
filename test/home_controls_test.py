#!/usr/bin/env python3
"""Every control of home's settings pages set the way home sets it (mcp_client.walk_controls): the rows the provider
emits now, a value beside the one in use sent as component/dialog/src/model.rs sends it, read back from the page read
afresh; a muted row's control refused. A new row is walked with no new case."""
import base64
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
from mcp_client import Provider, walk_controls  # noqa: E402

PAD = "spark-shell://bar/rows/pad"   # minimized windows' page
PAD_ROWS = ("bar:row:pad-width", "bar:row:pad-side", "bar:row:pad-height", "bar:row:pad-band")   # muted while on the bar
CLOCK = "spark-shell://clock/rows/settings"   # time & language
# the system clock: date -s keeps the stamp it is set to, and a +FORMAT says that stamp, as the machine's clock would
CLOCK_STAND_IN = '''#!/usr/bin/env python3
import datetime, os, sys
from pathlib import Path
kept, a = Path(os.environ["HOME"]) / "clock", sys.argv[1:]
if a[:1] == ["-s"] and len(a) == 2:
    kept.write_text(str(datetime.datetime.strptime(a[1], "%Y-%m-%d %H:%M:%S")))
elif kept.exists() and len(a) == 1 and a[0].startswith("+") and a[0] != "+%s":   # %s: the provider's deadline where no /proc/uptime is
    print(datetime.datetime.strptime(kept.read_text(), "%Y-%m-%d %H:%M:%S").strftime(a[0][1:]))
else:
    os.execv("/bin/date", ["date"] + a)
'''
# a sway that answers for the keyboard's layouts: its layouts and the one in use are a file, as the compositor keeps them
SWAY = '''#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
kb = Path(os.environ["HOME"]) / "sway-keyboard"
state = json.loads(kb.read_text()) if kb.exists() else {"names": ["us"], "at": 0}
a = sys.argv[1:]
if a == ["-t", "get_version"]: print('{"human_readable": "stand-in"}')
elif a == ["-t", "get_inputs"]:
    print(json.dumps([{"identifier": "1:1:keyboard", "type": "keyboard", "xkb_layout_names": state["names"], "xkb_active_layout_index": state["at"]}]))
elif a[:1] == ["--"]:
    words = " ".join(a[1:]).replace(\'"\', "").split()
    if words[:3] == ["input", "type:keyboard", "xkb_layout"]: state = {"names": words[3].split(","), "at": 0}
    elif words[:1] == ["input"] and words[2:3] == ["xkb_switch_layout"]:
        n = len(state["names"]); state["at"] = (state["at"] + 1) % n if words[3] == "next" else int(words[3])
    elif words[:1] == ["exec"]: subprocess.Popen(["sh", "-c", " ".join(a[2:])], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    kb.write_text(json.dumps(state))
    print('[{"success": true}]')
elif "subscribe" in a: sys.exit(2)
else: print("[]")
'''

# a desk of two screens: workspace 1 on HDMI-A-1 with firefox (11) and foot (21), focused on foot; workspace 2 on eDP-1
DESK = {"outputs": [
    {"name": "HDMI-A-1", "make": "Dell", "model": "U2723QE", "serial": "1", "active": True, "scale": 1, "transform": "normal",
     "rect": {"x": 0, "y": 0, "width": 2560, "height": 1440}, "current_mode": {"width": 2560, "height": 1440, "refresh": 60000},
     "modes": [{"width": 2560, "height": 1440, "refresh": 60000}, {"width": 1920, "height": 1080, "refresh": 60000}]},
    {"name": "eDP-1", "make": "BOE", "model": "0x0BCA", "serial": "", "active": True, "scale": 1.25, "transform": "normal",
     "rect": {"x": 2560, "y": 0, "width": 1536, "height": 864}, "current_mode": {"width": 1920, "height": 1080, "refresh": 60000},
     "modes": [{"width": 1920, "height": 1080, "refresh": 60000}]}],
    "tree": {"type": "root", "id": 1, "nodes": [
        {"type": "output", "name": "__i3", "nodes": [{"type": "workspace", "name": "__i3_scratch", "num": -1, "nodes": [], "floating_nodes": []}]},
        {"type": "output", "name": "HDMI-A-1", "rect": {"x": 0, "y": 0, "width": 2560, "height": 1440}, "nodes": [
            {"type": "workspace", "id": 10, "num": 1, "name": "1", "layout": "splith", "focus": [21, 11], "rect": {"x": 0, "y": 0, "width": 2560, "height": 1440},
             "nodes": [{"type": "con", "id": 11, "pid": 1, "app_id": "org.mozilla.firefox", "name": "Mozilla Firefox", "rect": {"x": 0, "y": 0, "width": 1280, "height": 1440}, "nodes": [], "floating_nodes": []},
                       {"type": "con", "id": 21, "pid": 2, "app_id": "foot", "name": "stat", "focused": True, "rect": {"x": 1280, "y": 0, "width": 1280, "height": 1440}, "nodes": [], "floating_nodes": []}],
             "floating_nodes": []}]},
        {"type": "output", "name": "eDP-1", "rect": {"x": 2560, "y": 0, "width": 1536, "height": 864}, "nodes": [
            {"type": "workspace", "id": 20, "num": 2, "name": "2", "layout": "splith", "focus": [], "rect": {"x": 2560, "y": 0, "width": 1536, "height": 864},
             "nodes": [], "floating_nodes": []}]}]}}


class Pages(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="home-controls."))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        bins = self.root / "bin"
        bins.mkdir()
        (self.root / "config/spark-shell").mkdir(parents=True)
        (self.root / "data/spark-shell").mkdir(parents=True)
        (self.root / "os-release").write_text("ID=fixture\n")
        (self.root / "proc").mkdir()
        (self.root / "run").mkdir(mode=0o700)
        stubs = {"uname": "echo Linux"}   # the bar's page is Linux's; nothing of this machine's is asked or changed
        for name in ("sudo", "doas", "pkill", "swaymsg", "wpctl", "pactl", "brightnessctl", "nmcli", "bluetoothctl", "playerctl", "upower"):
            stubs[name] = "exit 1"
        for name, text in stubs.items():
            (bins / name).write_text("#!/bin/sh\n" + text + "\n")
            (bins / name).chmod(0o755)
        stubs["sv"] = "exit 0"   # runit's sv: a service link is all this machine has
        stubs["hwclock"] = "exit 1"
        native = self.root / "native"   # a runit machine: its zones, a sync service on (chronyd), its xkb list
        zones = native / "usr/share/zoneinfo"
        for zone in ("UTC", "America/Sao_Paulo", "Europe/Lisbon"):
            (zones / zone).parent.mkdir(parents=True, exist_ok=True)
            (zones / zone).write_bytes(b"TZif2" + bytes(39) + b"\n<UTC>0\n")
        (zones / "zone1970.tab").write_text("BR\t-2332-04637\tAmerica/Sao_Paulo\nPT\t+3843-00908\tEurope/Lisbon\n")
        (native / "etc/runit").mkdir(parents=True)
        (native / "etc/sv/chronyd").mkdir(parents=True)
        (native / "var/service").mkdir(parents=True)
        (native / "var/service/chronyd").symlink_to(native / "etc/sv/chronyd")
        (native / "etc/localtime").symlink_to(zones / "UTC")
        lst = self.root / "evdev.lst"
        lst.write_text("! layout\n  us              English (US)\n  br              Portuguese (Brazil)\n  de              German\n\n"
                       "! variant\n  intl            us: English (US, intl., with dead keys)\n")
        bar = self.root / "data/spark-shell/spark-bar"   # a spark-bar here, so the page has the modules it draws
        # its keyboard job writes its pid and waits, as spark-bar keyboard PIDFILE does
        bar.write_text('#!/bin/sh\n[ "$1" = keyboard ] || exit 0\necho $$ > "$2"\nwhile :; do sleep 1; done\n')
        self.addCleanup(self.stop_keyboard)
        bar.chmod(0o755)
        self.env = {**os.environ, "PATH": str(bins) + ":" + os.environ["PATH"], "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
                    "XDG_DATA_HOME": str(self.root / "data"), "XDG_RUNTIME_DIR": str(self.root / "run"),
                    "SPARK_OS_RELEASE": str(self.root / "os-release"), "SPARK_SHELL_ROOT": str(self.root / "native"),
                    "SPARK_SHELL_SYS": str(self.root / "sys"), "SPARK_SHELL_PROC": str(self.root / "proc"),
                    "SPARK_SHELL_PTS_DIR": str(self.root / "pts"), "SPARK_SHELL_NO_APPLY": "1", "SPARK_SHELL_BAR": str(bar),
                    "SPARK_SHELL_XKB_LST": str(lst), "SPARK_SHELL_XKB_LOCALE": str(self.root / "locale")}
        for name in ("WAYLAND_DISPLAY", "SWAYSOCK", "I3SOCK", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
            self.env.pop(name, None)

    def stop_keyboard(self):
        pid = self.root / "run/spark-shell-bar.keyboard"
        if pid.exists() and pid.read_text().strip().isdigit():
            try:
                os.kill(int(pid.read_text()), 15)
            except ProcessLookupError:
                pass

    def walk(self, section, config, uri=None, leave=(), typed=None, only=""):
        """Walk SECTION's page, or the page at URI, with CONFIG; LEAVE: ids kept out of the walk, each with its reason
        where it is named; ONLY: the prefix of the ids the page shows, where the provider sends more rows than it draws.
        Returns the ids set and every call made, with the config before and after it."""
        conf = self.root / "config/spark-shell/config"
        conf.write_text("DESKTOP=sway\n" + config)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.env) as p:
            calls, call = [], p.call

            def logged(tool, /, **arguments):
                before = conf.read_text()
                said = call(tool, **arguments)
                calls.append((tool, arguments, before, conf.read_text()))
                return said
            p.call = logged
            page = None
            if uri or leave or only:
                def page():
                    rows = json.loads(p.ask("resources/read", {"uri": uri or "spark-shell://%s/rows" % section})["result"]["contents"][0]["text"])["rows"]
                    return [r for r in rows if r["id"] not in leave and r["id"].startswith(only)]
            return walk_controls(self, p, section, page, typed), calls

    def muted_left_alone(self, rows, calls):
        """The first calls are the muted rows' (walk_controls walks them first): each refused, the config as it was."""
        for tool, arguments, before, after in calls[:len(rows)]:
            self.assertEqual(after, before, "%s %s is a muted row's, yet the config changed" % (tool, arguments))

    def test_every_control_of_the_bar_page_sets_as_home_sets_it(self):
        # minimized windows at an edge: every place, size, show, switch and module of the page. Their own rows are a
        # page of their own (spark-shell://bar/rows/pad), walked in the minimized windows case
        done, _ = self.walk("bar", "WINPAD_PLACE=top center\n")
        self.assertTrue({"bar:row:place", "bar:row:module-pad"} <= set(done), done)
        self.assertTrue(any(i.startswith("bar:row:module-") for i in done), done)

    def test_the_bar_page_with_minimized_windows_on_the_bar(self):
        # module-pad is muted here, yet bar_module pad is taken (bar_module is free): the value is kept for a place
        # off the bar, so the walk leaves it by name
        rows = json.loads(self.read("bar", "spark-shell://bar/rows", "WINPAD_PLACE=bar\n"))["rows"]
        self.assertTrue(next(r for r in rows if r["id"] == "bar:row:module-pad").get("muted"), rows)
        done, calls = self.walk("bar", "WINPAD_PLACE=bar\n", leave=("bar:row:module-pad",))
        self.assertIn("bar:row:place", done)
        self.assertNotIn("bar:row:module-pad", done)

    def test_every_control_of_minimized_windows_sets_as_home_sets_it(self):
        # off the bar: the place, the three sizes, what the icons show and the band, each set and read back
        done, _ = self.walk("bar", "WINPAD_PLACE=top center\n", uri=PAD)
        self.assertEqual(set(done), set(PAD_ROWS) | {"bar:row:pad-place", "bar:row:pad-show"}, done)

    def test_minimized_windows_on_the_bar_mute_their_sizes_and_band(self):
        # on the bar the sizes and the band come muted and are refused when called, the config as it was
        rows = json.loads(self.read("bar", PAD, "WINPAD_PLACE=bar\n"))["rows"]
        muted = [r["id"] for r in rows if r.get("muted")]
        self.assertEqual(sorted(muted), sorted(PAD_ROWS), muted)
        done, calls = self.walk("bar", "WINPAD_PLACE=bar\n", uri=PAD)
        self.assertEqual(set(done), {"bar:row:pad-place", "bar:row:pad-show"}, done)
        self.muted_left_alone(PAD_ROWS, calls)
        self.assertEqual([c[0] for c in calls[:len(PAD_ROWS)]], ["pad_place"] * 3 + ["pad_header"], calls)

    def spark(self, here):
        """spark here (a stand-in that answers nothing, as no test talks to a model), or not on PATH at all."""
        stub = self.root / "bin/spark"
        if here:
            stub.write_text("#!/bin/sh\nexit 1\n")
            stub.chmod(0o755)
        elif stub.exists():
            stub.unlink()
        self.env["PATH"] = ":".join(d for d in self.env["PATH"].split(":") if d == str(self.root / "bin") or not (Path(d) / "spark").exists())

    def test_every_control_of_the_home_dialog_sets_as_home_sets_it(self):
        # spark here: the text size, show, spacing, the three search switches, attach, the file types typed, and the
        # model chip (spark's page shows it; its tool is home's)
        self.spark(True)
        done, _ = self.walk("home", "", typed={"home:row:types": "txt md pdf"})
        self.assertEqual(set(done), {"home:row:size", "home:row:show", "home:row:app-spacing", "home:row:semantic", "home:row:previews",
                                     "home:row:clipboard", "home:row:attach", "home:row:types", "home:row:model"}, done)
        self.assertIn("DIALOG_ATTACH_TYPES=txt md pdf", (self.root / "config/spark-shell/config").read_text())

    def test_a_typed_row_takes_only_its_asked_fields(self):
        # the list's rule for a typed row (group six): the asked fields are left out on both sides, the rest must be the
        # row's own. A fixed argument changed, or one argument more, is refused; a default the row holds for an asked
        # field (gateway "none") never refuses what is typed in it. The rows are a fixture: no held page has such a row yet
        rows = {"rows": [{"id": "dns", "text": "dns", "tool": {"name": "wired_dns", "arguments": {"device": "net:eth0:1", "servers": "auto"}, "ask": ["servers"]}},
                         {"id": "address", "text": "address", "tool": {"name": "wired_address", "arguments": {"device": "net:eth0:1", "address": "", "gateway": "none"}, "ask": ["address", "gateway"]}}]}
        (self.root / "lt").mkdir()
        (self.root / "lt/rows.last").write_text(json.dumps(rows))
        script = ('set -eu; . "$1/src/mcp.sh"; TMP=$2; sec=wired; PROVIDE_PAGE=wired; _th=""; _name=$3; _plain=$4; _v=x; _arg=x; _act=x\n'
                  'provide_in_use() { return 1; }; provide_refuse() { echo refused; }\n'
                  'provide_call_listed 1 && echo listed')

        def listed(name, arguments):
            said = subprocess.run(["sh", "-c", script, "sh", str(REPO), str(self.root / "lt"), name, json.dumps(arguments)],
                                  env={**self.env, "PROVIDE_SECTIONS": "wired"}, capture_output=True, text=True, timeout=30)
            return said.stdout.strip()
        for name, arguments, want in (
                ("wired_dns", {"device": "net:eth0:1", "servers": "192.0.2.53"}, "listed"),
                ("wired_dns", {"device": "net:eth9:1", "servers": "192.0.2.53"}, "refused"),
                ("wired_dns", {"device": "net:eth0:1", "servers": "192.0.2.53", "gateway": "none"}, "refused"),
                ("wired_address", {"device": "net:eth0:1", "address": "192.0.2.8/24", "gateway": "192.0.2.1"}, "listed"),
                ("wired_address", {"device": "net:eth9:1", "address": "192.0.2.8/24", "gateway": "none"}, "refused")):
            self.assertEqual(listed(name, arguments), want, (name, arguments))

    def test_the_home_dialog_without_spark_says_so_and_takes_no_call(self):
        # no spark: search by meaning, attach and the model chip say needs spark, as facts with no switch; file types is
        # not on the page; their tools are refused, the config as it was
        self.spark(False)
        rows = {r["id"]: r for r in json.loads(self.read("home", "spark-shell://home/rows", ""))["rows"]}
        self.assertNotIn("home:row:types", rows)
        for i in ("home:row:semantic", "home:row:attach", "home:row:model"):
            self.assertEqual((rows[i]["row_kind"], rows[i].get("switch"), rows[i]["columns"]), ("fact", None, ["needs spark"]), rows[i])
        conf = self.root / "config/spark-shell/config"
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "home"], self.env) as p:
            before = conf.read_text()
            for tool, arguments in (("home_semantic", {"state": "off"}), ("home_attach", {"state": "off"}), ("home_model", {"state": "off"}), ("home_types", {"types": "pdf"})):
                said = p.call(tool, **arguments)
                self.assertTrue(said.get("isError") or "error" in said, "%s %s was taken: %s" % (tool, arguments, said))
                self.assertEqual(conf.read_text(), before, "%s %s changed the config" % (tool, arguments))
        done, _ = self.walk("home", "")
        self.assertEqual(set(done), {"home:row:size", "home:row:show", "home:row:app-spacing", "home:row:previews", "home:row:clipboard"}, done)

    def files_pages(self, lang, *folders):
        # files' rows as the dialog reads them, its roots this scratch home (the MCP roots the dialog sends)
        root = os.path.realpath(self.root)
        uri = lambda p: "spark-shell://files/rows/" + base64.urlsafe_b64encode(p.encode()).decode().rstrip("=")
        rpc = lambda i, m, **a: {"jsonrpc": "2.0", "id": i, "method": m, "params": a}
        packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name": "t", "version": "0"}),
                   {"jsonrpc": "2.0", "method": "notifications/initialized"},
                   {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + root}]}}]
        packets += [rpc(i + 1, "resources/read", uri=uri(root + f)) for i, f in enumerate(folders)]
        out = subprocess.run(["sh", str(REPO / "spark-shell"), "provide", "files"], input="".join(json.dumps(p) + "\n" for p in packets),
                             capture_output=True, text=True, env={**self.env, "SPARK_LANG": lang}, timeout=60).stdout
        got = {p["id"]: json.loads(p["result"]["contents"][0]["text"]) for p in map(json.loads, out.splitlines()) if p.get("id") not in (None, 0, "roots") and "result" in p}
        return [got[i + 1] for i in range(len(folders))]

    def test_notes_open_newest_first_and_files_places_speak_the_language(self):
        # notes (group six): files' view of ~/notes, the newest note first whatever its name; a kept order still holds.
        # Files' places say their count in the language (L9): recent's files, the trash empty. Nothing is written but
        # the notes made here
        notes = self.root / "notes"
        notes.mkdir()
        for name, at in (("2026-12-21 a.md", 1766000000), ("2026-12-23 c.md", 1766500000), ("2026-12-22 b.md", 1766100000)):
            (notes / name).write_text("x\n")
            os.utime(notes / name, (at, at))
        (self.root / "diagram.png").write_bytes(b"12345678")
        home, kept = self.files_pages("pt_BR", "", "/notes")
        self.assertEqual([r["text"] for r in kept["rows"] if r["id"].startswith("files:file:")], ["2026-12-23 c.md", "2026-12-22 b.md", "2026-12-21 a.md"])
        self.assertEqual(kept["state"], "mais recentes primeiro")
        rows = {r["id"]: r for r in home["rows"]}
        self.assertEqual(rows["files:recent"]["text"], "recentes")
        self.assertRegex(rows["files:recent"]["columns"][0], r"^\d+ arquivos?$")
        self.assertEqual((rows["files:trash"]["text"], rows["files:trash"]["columns"]), ("lixeira", ["vazio"]))
        en, = self.files_pages("", "")
        rows = {r["id"]: r for r in en["rows"]}
        self.assertEqual((rows["files:recent"]["text"], rows["files:trash"]["columns"]), ("recent", ["empty"]))
        self.assertRegex(rows["files:recent"]["columns"][0], r"^\d+ files?$")
        # a person's order for the folder is kept over the default
        (self.root / "state/spark-shell").mkdir(parents=True, exist_ok=True)
        (self.root / "state/spark-shell/files.order").write_text(os.path.realpath(notes) + "\tname\n")
        kept, = self.files_pages("", "/notes")
        self.assertEqual([r["text"] for r in kept["rows"] if r["id"].startswith("files:file:")], ["2026-12-21 a.md", "2026-12-22 b.md", "2026-12-23 c.md"])

    def test_every_action_of_the_calendar_acts_on_the_scratch_home(self):
        # the calendar (group six): one row a reminder under "reminders", its when at the stop, the dot on the one due;
        # Enter marks it done, snooze and remove are its actions; new reminder its row with F7, typed. Every change is
        # in this scratch home's ~/calendar, and remove's undo brings the event back whole
        cal = self.root / "calendar"
        cal.mkdir()
        now = datetime.datetime.now()
        for uid, at, title in (("spark-shell-a", now - datetime.timedelta(minutes=5), "call the dentist"),
                               ("spark-shell-b", now + datetime.timedelta(days=1), "pay the rent"),
                               ("spark-shell-c", now + datetime.timedelta(days=4), "water the plants")):
            (cal / (uid + ".ics")).write_text("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:%s\r\nDTSTART:%s\r\nSUMMARY:%s\r\nEND:VEVENT\r\n"
                                              "END:VCALENDAR\r\n" % (uid, at.strftime("%Y%m%dT%H%M00"), title))
        whole = (cal / "spark-shell-c.ics").read_text()
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "reminders"], self.env) as p:
            page = lambda: json.loads(p.ask("resources/read", {"uri": "spark-shell://reminders/rows"})["result"]["contents"][0]["text"])
            first = page()
            self.assertEqual(first["title"], "calendar")
            rows = [r for r in first["rows"] if r.get("date")]
            self.assertEqual([r["text"] for r in rows], ["call the dentist", "pay the rent", "water the plants"], "in time order")
            self.assertEqual({r["group"] for r in rows}, {"reminders"}, "one heading")
            self.assertEqual([r["sign"] for r in rows], ["dot", "blank", "blank"], "the dot on the one due")
            self.assertTrue(rows[1]["columns"][0].startswith("tomorrow "), rows[1])
            add = next(r for r in first["rows"] if r["id"] == "reminders:add")
            self.assertEqual((add["key"], add["tool"]["ask"]), ("F7", ["words"]))
            for r in rows:
                self.assertEqual((r["tool"]["name"], r["tool"]["said"]), ("reminders_done", "mark done"), r)
                self.assertEqual([m["said"] for m in r["more"]], ["snooze 10 minutes", "remove"], r)
            # Enter: marked done, put aside in ~/calendar/done, off the page
            said = p.call(rows[0]["tool"]["name"], **rows[0]["tool"]["arguments"])
            self.assertFalse(said.get("isError"), said)
            self.assertNotIn("call the dentist", [r["text"] for r in page()["rows"]])
            self.assertTrue(any(f.name.startswith("spark-shell-a") for f in (cal / "done").iterdir()))
            # snooze: ten minutes from now, still on the page
            snooze = rows[1]["more"][0]
            said = p.call(snooze["name"], **snooze["arguments"])
            self.assertFalse(said.get("isError"), said)
            moved = next(r for r in page()["rows"] if r["text"] == "pay the rent")
            self.assertNotEqual(moved["columns"], rows[1]["columns"])
            # remove, then its undo: the event back as it was
            remove = rows[2]["more"][1]
            said = p.call(remove["name"], **remove["arguments"])
            self.assertFalse(said.get("isError"), said)
            self.assertFalse((cal / "spark-shell-c.ics").exists())
            undo = said["structuredContent"]["undo"]
            self.assertFalse(p.call(undo["name"], **undo["arguments"]).get("isError"))
            self.assertEqual((cal / "spark-shell-c.ics").read_text(), whole, "remove loses nothing")
            # new reminder: the words typed
            said = p.call("reminders_add", words="tomorrow 08:00 feed the cat")
            self.assertFalse(said.get("isError"), said)
            self.assertIn("feed the cat", [r["text"] for r in page()["rows"]])

    def read(self, section, uri, config):
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n" + config)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.env) as p:
            return p.ask("resources/read", {"uri": uri})["result"]["contents"][0]["text"]

    def test_every_control_of_the_keyboard_sets_as_home_sets_it(self):
        # the layouts from an xkb list here (SPARK_SHELL_XKB_LST); the on-screen keyboard and its header are switches
        # a running sway stands in: it keeps the layouts and the one in use, and starts the on-screen keyboard's job
        sway = self.root / "bin/swaymsg"
        sway.write_text(SWAY)
        sway.chmod(0o755)
        self.env["SWAYSOCK"] = str(self.root / "run/sway-ipc.sock")
        done, _ = self.walk("keyboard", "KEYBOARD=us br\n")
        self.assertEqual(set(done), {"keyboard:row:layout", "keyboard:row:repeat-delay", "keyboard:row:repeat-rate", "keyboard:row:caps-lock",
                                     "keyboard:row:compose-key", "keyboard:switch:osk", "keyboard:switch:header"}, done)

    def test_the_date_and_the_time_set_as_home_types_them(self):
        # automatic time off (the sync service installed, not linked): the date and the time are typed rows, each sent
        # as text under the one field its tool asks, as home sends what is typed; the clock is a stand-in (date -s)
        (self.root / "native/var/service/chronyd").unlink()
        clock = self.root / "bin/date"
        clock.write_text(CLOCK_STAND_IN)
        clock.chmod(0o755)
        rest = ("clock:row:zone", "clock:row:auto", "clock:row:format", "clock:row:week", "clock:row:language")
        done, _ = self.walk("clock", "CLOCK_FORMAT=24\n", uri=CLOCK, leave=rest,
                            typed={"clock:row:date": "2031-03-04", "clock:row:time": "14:05"})
        self.assertEqual(done, ["clock:row:date", "clock:row:time"])
        # a date that does not exist and an hour past 23 are refused, the clock as it was
        kept = (self.root / "clock").read_text()
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\nCLOCK_FORMAT=24\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "clock"], self.env) as p:
            for tool, arguments in (("time_date", {"date": "2031-02-30"}), ("time_time", {"time": "25:00"})):
                said = p.call(tool, **arguments)
                self.assertTrue(said.get("isError") or "error" in said, "%s %s was taken: %s" % (tool, arguments, said))
                self.assertEqual((self.root / "clock").read_text(), kept, "%s %s changed the clock" % (tool, arguments))

    def test_every_control_of_the_mouse_sets_as_home_sets_it(self):
        done, _ = self.walk("mouse", "")
        self.assertEqual(set(done), {"mouse:row:speed", "mouse:row:acceleration", "mouse:row:natural-scroll", "mouse:row:scroll-speed",
                                     "mouse:row:primary-button"}, done)

    def test_every_control_of_the_touchpad_sets_as_home_sets_it(self):
        done, _ = self.walk("touchpad", "")
        self.assertEqual(set(done), {"touchpad:row:speed", "touchpad:row:tap-to-click", "touchpad:row:natural-scroll", "touchpad:row:scroll-speed",
                                     "touchpad:row:right-click", "touchpad:row:off-while-typing", "touchpad:row:off-with-mouse"}, done)

    def test_every_control_of_time_and_language_sets_as_home_sets_it(self):
        # a runit machine under SPARK_SHELL_ROOT: its zones, and a sync service on, so automatic time is a switch.
        # The date and the time are typed rows, which no step or switch sets: walk_controls leaves them
        typed = lambda: {r["id"]: r for r in json.loads(self.read("clock", CLOCK, ""))["rows"] if r["id"] in ("clock:row:date", "clock:row:time")}
        self.assertTrue(all(r.get("muted") and r["row_kind"] == "fact" for r in typed().values()), typed())   # facts while automatic time is on
        done, _ = self.walk("clock", "", uri=CLOCK)
        self.assertEqual(set(done), {"clock:row:zone", "clock:row:auto", "clock:row:format", "clock:row:week", "clock:row:language"}, done)
        # the walk turned automatic time off: the date and the time are typed now, each with its own tool
        self.assertEqual({i: (r.get("muted"), r["row_kind"], (r.get("tool") or {}).get("name")) for i, r in typed().items()},
                         {"clock:row:date": (None, "text", "time_date"), "clock:row:time": (None, "text", "time_time")})

    # group five, the look pages. SPARK_SHELL_NO_APPLY keeps every theme, wallpaper and font change in the scratch config
    def test_every_control_of_the_theme_page_sets_as_home_sets_it(self):
        # the root's own rows: wallpaper motion a switch, the screensaver a pick of five; the clock over the art is no
        # row while clock is the screensaver. The gallery, wallpaper, login screen and the pages are links or lists.
        # This machine has no player for a moving wallpaper: its switch is dimmed, and walked first as refused
        done, calls = self.walk("theme", "THEME=nord\nDISPLAY_SAVER=clock\n", only="theme:settings:")
        self.assertEqual(set(done), {"theme:settings:saver"}, done)
        self.assertEqual(calls[0][0], "theme_motion")
        self.muted_left_alone(["theme:settings:motion"], calls)

    def test_the_clock_over_the_art_is_a_switch_while_art_is_the_screensaver(self):
        done, _ = self.walk("theme", "THEME=nord\nDISPLAY_SAVER=art\n", only="theme:settings:", leave=("theme:settings:saver",))
        self.assertEqual(set(done), {"theme:settings:clock"}, done)

    def test_every_control_of_colors_sets_as_home_sets_it(self):
        # the palette and the other variant are picks whose values come with them, so full screen's pane lists them:
        # each set from that list as home sets it and read back; the twenty colors ask for a value and are left out
        done, calls = self.walk("theme", "THEME=nord\n", uri="spark-shell://theme/rows/colors", only="theme:colors:")
        self.assertEqual(set(done), {"theme:colors:from", "theme:colors:pair"}, done)
        self.assertEqual({c[0] for c in calls}, {"theme_colors", "theme_pair"})

    def test_export_palette_holds_its_five_formats(self):
        # one key, one word: its formats are its steps, so the pane lists them and Enter exports the first (group five)
        row = json.loads(self.read("theme", "spark-shell://theme/rows/palette/nord", "THEME=nord\n"))["rows"][0]
        self.assertIsNone(row["tool"], "Enter opens the list of its formats")
        steps = row["more"]
        self.assertEqual(row["text"], "export palette")
        self.assertNotIn("children", row)
        self.assertEqual([c["arguments"]["format"] for c in steps], ["env", "foot", "kitty", "ghostty", "alacritty"])
        self.assertEqual({c["name"] for c in steps}, {"theme_export_palette"})

    def test_every_control_of_interface_sets_as_home_sets_it(self):
        # pointer and dialog motion are picks whose lists are pages of their own: transparency is the one amount
        done, _ = self.walk("theme", "THEME=nord\n", uri="spark-shell://theme/rows/settings/interface")
        self.assertEqual(set(done), {"theme:row:transparency"}, done)

    # group five, workspaces: a compositor stand-in (test/sway_stand_in.py) keeps the outputs and the tree in one file
    def sway(self):
        sway = self.root / "bin/swaymsg"
        sway.write_text("#!/bin/sh\nexec %s -I %s \"$@\"\n" % (sys.executable, REPO / "test/sway_stand_in.py"))
        sway.chmod(0o755)
        self.env["SWAYSOCK"] = str(self.root / "run/sway-ipc.sock")
        self.env["SWAY_STAND_IN"] = str(self.root / "sway.json")
        (self.root / "sway.json").write_text(json.dumps(DESK))

    def window(self, cid):
        def nodes(n):
            yield n
            for k in (n.get("nodes") or []) + (n.get("floating_nodes") or []):
                yield from nodes(k)
        tree = json.loads((self.root / "sway.json").read_text())["tree"]
        for out in tree["nodes"]:
            for ws in out["nodes"]:
                for n in nodes(ws):
                    if n.get("id") == cid:
                        return ws["num"], n["type"]

    def test_every_control_of_a_windows_page_sets_as_home_sets_it(self):
        # the workspace a pick of the workspaces, the placement a pick of eight: each set and read back from the tree
        self.sway()
        done, calls = self.walk("window", "", uri="spark-shell://window/rows/window/21")
        self.assertEqual(done, ["window:page:workspace", "window:page:placement"])
        self.assertEqual([c[0] for c in calls], ["window_move", "window_place"])
        self.assertEqual(self.window(21), (2, "floating_con"), "foot moved to workspace 2, floating there")
        # its screen is named by its model, as display names it, never by its port
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "window"], self.env) as p:
            page = json.loads(p.ask("resources/read", {"uri": "spark-shell://window/rows/window/11"})["result"]["contents"][0]["text"])
        screen = next(r for r in page["rows"] if r["id"] == "window:page:screen")
        self.assertEqual(screen["columns"], ["Dell U2723QE"])

    def workspace_values(self):
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "window"], self.env) as p:
            page = json.loads(p.ask("resources/read", {"uri": "spark-shell://window/rows/window/21"})["result"]["contents"][0]["text"])
        row = next(r for r in page["rows"] if r["id"] == "window:page:workspace")
        return {v["shown"]: v.get("columns", []) for v in row["step"]["values"]}

    def test_the_workspace_pick_names_each_workspaces_screen_with_two_screens(self):
        # two screens: a workspace says the screen it is on by its model; one not made yet says none
        self.sway()
        values = self.workspace_values()
        self.assertEqual(values["1"], ["Dell U2723QE"])
        self.assertEqual(values["2"], ["built-in screen"])
        self.assertEqual(values["3"], [])

    def test_a_windows_page_speaks_the_language(self):
        self.sway()
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\nLANG_UI=pt_BR\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "window"], self.env) as p:
            page = json.loads(p.ask("resources/read", {"uri": "spark-shell://window/rows/window/21"})["result"]["contents"][0]["text"])
        texts = {r["id"]: r["text"] for r in page["rows"]}
        self.assertEqual(texts["window:page:front"], "trazer para a frente")
        self.assertNotEqual(texts["window:page:placement"], "placement")

    def test_the_workspace_pick_shows_the_name_and_moves_by_number(self):
        self.sway()
        desk = json.loads(json.dumps(DESK))
        desk["tree"]["nodes"][2]["nodes"][0]["name"] = "2 mail"
        (self.root / "sway.json").write_text(json.dumps(desk))
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "window"], self.env) as p:
            page = json.loads(p.ask("resources/read", {"uri": "spark-shell://window/rows/window/21"})["result"]["contents"][0]["text"])
            step = next(r for r in page["rows"] if r["id"] == "window:page:workspace")["step"]
            mail = next((v for v in step["values"] if v["shown"] == "mail"), None)
            self.assertIsNotNone(mail, step["values"])
            self.assertEqual(mail["sent"], "2")
            self.assertEqual(mail["columns"], ["built-in screen"])
            p.call(step["set"]["name"], **step["set"]["arguments"], **{step["key"]: mail["sent"]})
        self.assertEqual(self.window(21)[0], 2)

    def test_a_window_on_a_named_workspace_says_its_name(self):
        # sway gives a workspace made by name alone (swaymsg workspace mail) the number -1: the pick says the name,
        # never workspace 1 (the reviewer, group five)
        self.sway()
        desk = json.loads(json.dumps(DESK))
        desk["tree"]["nodes"][1]["nodes"][0].update(num=-1, name="mail")
        (self.root / "sway.json").write_text(json.dumps(desk))
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "window"], self.env) as p:
            page = json.loads(p.ask("resources/read", {"uri": "spark-shell://window/rows/window/21"})["result"]["contents"][0]["text"])
        step = next(r for r in page["rows"] if r["id"] == "window:page:workspace")["step"]
        self.assertEqual(step["at"], len(step["values"]))
        self.assertEqual(step["none"], "mail")
        self.assertTrue(all(v["sent"] in map(str, range(1, 100)) for v in step["values"]))

    def test_the_workspace_pick_names_no_screen_with_one_screen(self):
        self.sway()
        desk = json.loads(json.dumps(DESK))
        desk["outputs"] = desk["outputs"][:1]
        desk["tree"]["nodes"] = [n for n in desk["tree"]["nodes"] if n["name"] != "eDP-1"]
        (self.root / "sway.json").write_text(json.dumps(desk))
        self.assertTrue(all(c == [] for c in self.workspace_values().values()))

    def test_workspaces_arrange_and_a_windows_steps_take_as_home_sends_them(self):
        # workspaces has no pick of its own: a window row's steps and arrange windows' list, each sent as home sends it
        self.sway()
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "window"], self.env) as p:
            read = lambda uri: json.loads(p.ask("resources/read", {"uri": uri})["result"]["contents"][0]["text"])["rows"]
            row = next(r for r in read("spark-shell://window/rows") if r["id"] == "window:focus 21")
            self.assertEqual([m["said"] for m in row["more"]][:3], ["view", "capture this window", "close"])
            self.assertEqual(row["more"][0]["children"], "spark-shell://window/rows/window/21")
            for want in ("tabs", "stacked", "split"):
                pick = next(r for r in read("spark-shell://window/rows/arrange") if r["id"] == "window:arrange:" + want)
                said = p.call(pick["tool"]["name"], **pick["tool"].get("arguments", {}))
                self.assertFalse(said.get("isError") or "error" in said, said)
                lit = [r["id"] for r in read("spark-shell://window/rows/arrange") if r["sign"] == "check"]
                self.assertEqual(lit, ["window:arrange:" + want], "arrange windows read afresh after %s" % want)

    def test_a_layouts_page_opens_renames_and_removes_as_home_sends_it(self):
        # a saved layout's page: open and remove are its tools, rename asks one field (to) as home asks it
        self.sway()
        layouts = self.root / "config/spark-shell/layouts"
        layouts.mkdir(parents=True)
        (layouts / "writing").write_text(json.dumps({"words": "writing", "main": {"app": "foot"}, "side": [{"app": "firefox"}], "why": "the novel"}))
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        uri = lambda n: "spark-shell://layout/rows/layout/" + base64.urlsafe_b64encode(n.encode()).decode().rstrip("=")
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "layout"], self.env) as p:
            read = lambda u: json.loads(p.ask("resources/read", {"uri": u})["result"]["contents"][0]["text"])
            page = read(uri("writing"))
            self.assertEqual([(r["id"], r.get("columns")) for r in page["rows"]],
                             [("layout:page:open", []), ("layout:page:front", ["foot"]), ("layout:page:beside", ["firefox"]),
                              ("layout:page:rename", []), ("layout:page:remove", [])])
            rename = page["rows"][3]["tool"]
            said = p.call(rename["name"], **dict(rename["arguments"], **{rename["ask"][0]: "drafts"}))
            self.assertFalse(said.get("isError") or "error" in said, said)
            self.assertTrue((layouts / "drafts").exists() and not (layouts / "writing").exists())
            gone = read(uri("drafts"))["rows"][4]["tool"]
            said = p.call(gone["name"], **gone["arguments"])
            self.assertFalse(said.get("isError") or "error" in said, said)
            self.assertFalse((layouts / "drafts").exists())

    def test_a_layouts_page_speaks_the_language(self):
        self.sway()
        layouts = self.root / "config/spark-shell/layouts"
        layouts.mkdir(parents=True)
        (layouts / "writing").write_text(json.dumps({"words": "writing", "main": {"app": "foot"}, "side": [{"app": "firefox"}]}))
        for lang, want in (("pt_BR", ["abrir", "na frente", "ao lado", "renomear", "remover"]), ("es", ["abrir", "al frente", "al lado", "renombrar", "quitar"])):
            with self.subTest(lang):
                (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\nLANG_UI=%s\n" % lang)
                with Provider(["sh", str(REPO / "spark-shell"), "provide", "layout"], self.env) as p:
                    page = json.loads(p.ask("resources/read", {"uri": "spark-shell://layout/rows/layout/d3JpdGluZw"})["result"]["contents"][0]["text"])
                self.assertEqual([r["text"] for r in page["rows"]], want)

    def test_every_control_of_fonts_and_icons_sets_as_home_sets_it(self):
        done, _ = self.walk("theme", "THEME=nord\n", uri="spark-shell://theme/rows/settings/type")
        self.assertEqual(set(done), {"theme:row:font", "theme:row:text-size", "theme:row:icon-set"}, done)


if __name__ == "__main__":
    unittest.main()
