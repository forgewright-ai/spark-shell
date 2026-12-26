#!/usr/bin/env python3
"""The display section against a stub compositor that keeps its screens: the page's rows, a change being tried (kept, back,
left to lapse), the undo, and what a monitor's own words may never reach."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
ROWS = "spark-shell://display/rows"
HEAD = "# rendered by spark-shell: the screens, as spark-shell desktop screen set them\n"
sys.path.insert(0, str(REPO / "test"))
from mcp_client import Consent, PROTECTED

# swaymsg: get_outputs and get_inputs are files, an output command changes them as the compositor would, every command is logged
SWAYMSG = '''import json, os, re, sys
from pathlib import Path
p = Path(os.environ["DISPLAY_TEST_ROOT"]); a = sys.argv[1:]
if a == ["-t", "get_outputs"]: print((p / "outputs").read_text())
elif a == ["-t", "get_version"]: print("{}")
elif a == ["-r", "-t", "subscribe", "-m", '["output"]']: print('{"change":"unspecified"}')
elif "subscribe" in a: sys.exit(2)
elif a == ["-t", "get_inputs"]: print((p / "inputs").read_text() if (p / "inputs").exists() else "[]")
elif a and a[0] == "--":
    with (p / "calls").open("a") as f: f.write(json.dumps(a) + "\\n")
    if (p / "refuse").exists(): sys.exit(2)
    m = re.match(r'output (?:"([^"]*)"|(\\S+)) (\\S+) ?(.*)$', " ".join(a[1:]), re.S)
    if m:
        ref, (verb, words), outs = m[1] or m[2], (m[3], m[4].split()), json.loads((p / "outputs").read_text())
        for o in outs:
            if ref not in (o["name"], " ".join(o[k] or "Unknown" for k in ("make", "model", "serial"))): continue
            if verb == "mode": o["current_mode"] = next(x for x in o["modes"] if words[0] in ("%dx%d" % (x["width"], x["height"]), "%dx%d@%gHz" % (x["width"], x["height"], x["refresh"] / 1000)))
            elif verb == "scale": o["scale"] = float(words[0])
            elif verb == "transform": o["transform"] = words[0]
            elif verb == "position": o["rect"]["x"], o["rect"]["y"] = int(words[0]), int(words[1])
            elif verb == "enable": o["active"] = True; o["current_mode"] = o["current_mode"] or o["modes"][0]
            elif verb == "disable": o["active"] = False
            elif verb == "adaptive_sync": o["adaptive_sync_status"] = "enabled" if words[0] == "on" else "disabled"
            elif verb == "hdr": o["hdr"] = words[0] == "on"
            w, h = (o["current_mode"]["width"], o["current_mode"]["height"])
            if o["transform"] in ("90", "270"): w, h = h, w
            o["rect"]["width"], o["rect"]["height"] = round(w / o["scale"]), round(h / o["scale"])
        (p / ("outputs.%d" % os.getpid())).write_text(json.dumps(outs)); (p / ("outputs.%d" % os.getpid())).replace(p / "outputs")
    print('[{"success":true}]')
else: print("[]")
'''


def modes(*sizes):
    return [{"width": w, "height": h, "refresh": r} for w, h, r in sizes]


def screen(name, make, model, serial, x=0, y=0, size=(1920, 1080, 60000), more=(), transform="normal", scale=1, on=True):
    offered = modes(size, *more)
    w, h = (size[1], size[0]) if transform in ("90", "270") else size[:2]
    rect = {"x": x, "y": y, "width": round(w / scale), "height": round(h / scale)} if on else {"x": 0, "y": 0, "width": 0, "height": 0}
    return {"name": name, "make": make, "model": model, "serial": serial, "active": on, "scale": scale, "transform": transform,
            "current_mode": offered[0] if on else None, "rect": rect, "modes": offered}


class Provider:
    def __init__(self, test, client="spark-dialog", section="display", path=None, authorized=True):
        self.test = test
        env = dict(test.env, PATH=path or test.env["PATH"])
        self.consent = Consent() if authorized else None
        spawn = self.consent.spawn if self.consent else subprocess.Popen
        self.p = spawn([str(REPO / "spark-shell"), "provide", section], env=env, text=True,
                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = 0
        self.initialized = self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": client or "test", "version": "0"}})
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.flush()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.stdin.close()
        self.p.wait(timeout=30)
        self.p.stdout.close()
        if self.consent:
            self.consent.close()

    def ask(self, method, params=None):
        self.n += 1
        if self.consent and method == "tools/call" and params.get("name") in PROTECTED:
            self.consent.approve(self.n, params["name"], params.get("arguments", {}))
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise AssertionError("the provider ended")
            if json.loads(line).get("id") == self.n:
                return json.loads(line)

    def rows(self, uri=ROWS):
        got = self.ask("resources/read", {"uri": uri})
        return json.loads(got["result"]["contents"][0]["text"]) if "result" in got else None

    def call(self, tool, /, **arguments):
        if tool in ("display_keep", "display_back") and "trial" not in arguments:
            arguments["trial"] = self.test.trials.get(arguments.get("screen"), "0" * 16)
        got = self.ask("tools/call", {"name": tool, "arguments": arguments})
        result = got.get("result", got)
        trial = result.get("structuredContent", {}).get("trial")
        if trial:
            target = trial["keep"]["arguments"]
            self.test.trials[target["screen"]] = target["trial"]
        return result


HOST_HIDDEN = {"wl-mirror"}   # a test stubs these itself; the host's own would add rows the tests do not expect


class Display(unittest.TestCase):
    @classmethod
    def setUpClass(cls):   # the host's PATH, each folder holding a HOST_HIDDEN tool swapped for links to the rest of it
        farm = Path(tempfile.mkdtemp(prefix="display-test-host."))
        cls.addClassCleanup(shutil.rmtree, farm, ignore_errors=True)
        folders, farmed = [], {}
        for folder in os.environ["PATH"].split(os.pathsep):
            real = os.path.realpath(folder)
            if real not in farmed:
                farmed[real] = folder
                if os.path.isdir(real) and any(os.path.lexists(os.path.join(real, n)) for n in HOST_HIDDEN):
                    farmed[real] = str(farm / str(len(farmed)))
                    os.mkdir(farmed[real])
                    for tool in os.listdir(real):
                        if tool not in HOST_HIDDEN:
                            os.symlink(os.path.join(real, tool), os.path.join(farmed[real], tool))
            folders.append(farmed[real])
        cls.host = os.pathsep.join(folders)

    def setUp(self):
        self.trials = {}
        self.root = Path(tempfile.mkdtemp(prefix="display-test."))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.bins = self.root / "bin"
        self.bins.mkdir()
        self.config = self.root / "config/spark-shell"
        self.config.mkdir(parents=True)
        (self.config / "config").write_text("DESKTOP=sway\nWALLPAPER=#204060\n")
        (self.root / "os-release").write_text("ID=fixture\n")
        self.run = self.root / "run"
        self.run.mkdir(mode=0o700)
        self.stub("uname", "#!/bin/sh\necho Linux\n")
        self.stub("swaymsg", "#!" + sys.executable + "\n" + SWAYMSG)
        for name in ("sudo", "doas", "pkill", "brightnessctl", "ddcutil", "fc-list"):   # nothing of this machine's
            self.stub(name, "#!/bin/sh\nexit 1\n")
        self.env = {**os.environ, "PATH": str(self.bins) + ":" + self.host, "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
                    "XDG_DATA_HOME": str(self.root / "data"), "XDG_RUNTIME_DIR": str(self.run),
                    "SPARK_OS_RELEASE": str(self.root / "os-release"), "SPARK_SHELL_ROOT": str(self.root / "native"),
                    "SPARK_SHELL_SYS": str(self.root / "sys"), "SPARK_SHELL_DEV": str(self.root / "dev"),
                    "SPARK_SHELL_PTS_DIR": str(self.root / "pts"), "SPARK_SHELL_TRIAL_SECONDS": "30",
                    "SWAYSOCK": str(self.root / "sway.sock"), "DISPLAY_TEST_ROOT": str(self.root)}
        for name in ("WAYLAND_DISPLAY", "I3SOCK", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "SPARK_SHELL_NO_SVG"):
            self.env.pop(name, None)
        self.screens = self.config / "screens.conf"
        self.put(screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000), transform="90"),
                 screen("HDMI-A-1", "Example", "T24i-30", "2", x=1200, more=((1280, 720, 60000), (1920, 1080, 59940), (2560, 1440, 59951))))

    def stub(self, name, text):
        (self.bins / name).write_text(text)
        (self.bins / name).chmod(0o755)

    def put(self, *outputs):
        (self.root / "outputs").write_text(json.dumps(outputs))

    def out(self, name):
        return next(o for o in json.loads((self.root / "outputs").read_text()) if o["name"] == name)

    def live(self):
        return {o["name"]: (o["current_mode"] and o["current_mode"]["width"], o["scale"], o["transform"], o["rect"]["x"], o["rect"]["y"])
                for o in json.loads((self.root / "outputs").read_text())}

    def calls(self):
        log = self.root / "calls"
        return [" ".join(json.loads(line)[1:]) for line in log.read_text().splitlines()] if log.exists() else []

    def conf(self, layouts=False):   # screens.conf; its layouts, a set of screens each, only when asked
        text = self.screens.read_text() if self.screens.exists() else ""
        return text if layouts else "".join(line for line in text.splitlines(True) if not line.startswith("# layout "))

    def state(self):
        folder = self.run / "spark-shell"
        return sorted(f.name for f in folder.glob("trial.*")) if folder.exists() else []

    def token(self):
        text = next((self.run / "spark-shell").glob("trial.*")).read_text()
        return next(line.split("\x1f")[1] for line in text.splitlines() if line.startswith("token\x1f"))

    def timers(self):   # the timers of this test's trials: each by its state's token
        found = []
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                words = (proc / "cmdline").read_bytes().split(b"\0")
                if b"--trial" in words and str(self.root).encode() in (proc / "environ").read_bytes():
                    found.append(proc.name)
            except OSError:
                continue
        return found

    def until(self, what, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            if what():
                return True
            time.sleep(0.05)
        return what()

    def shell(self, *words, **env):
        return subprocess.run(["sh", str(REPO / "spark-shell"), *words], env={**self.env, **env}, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)

    def raw(self, method, params, client=None):
        with Provider(self, client=client, authorized=(client == "spark-dialog")) as p:
            return p.ask(method, params)

    # --- the undo, through a client that names nothing (as it was before the page)
    def test_custom_scale_and_refresh_survive_tool_receipts_and_undo(self):
        self.put(screen("DP-1", "Example", "Display", "1", size=(1920, 1080, 59940), more=((1920, 1080, 60000),), scale=1.2000000476837158))
        for name, field, value, prior in (("display_scale", "scale", "1.5", "1.2"), ("display_mode", "mode", "1920x1080@60Hz", "1920x1080@59.94Hz")):
            result = self.raw("tools/call", {"name": name, "arguments": {"screen": "DP-1", field: value}})
            self.assertFalse(result["result"].get("isError"), result)
            self.assertNotIn("trial", result["result"]["structuredContent"])
            undo = result["result"]["structuredContent"]["undo"]
            self.assertEqual(undo["name"], "display_restore")
            undone = self.raw("tools/call", undo)
            self.assertFalse(undone["result"].get("isError"), undone)
            self.assertIn(field + " " + prior, "\n".join(self.calls()))
        before = self.calls()
        for scale in ("0", "1;exec", "nan", 1.2):
            result = self.raw("tools/call", {"name": "display_scale", "arguments": {"screen": "DP-1", "scale": scale}})
            self.assertIn("error", result)
        self.assertEqual(self.calls(), before)

    def test_undo_preserves_external_display_and_config_changes(self):
        for external in ("native", "config"):
            with self.subTest(external=external):
                self.put(screen("DP-1", "Example", "Display", "1"))
                result = self.raw("tools/call", {"name":"display_scale", "arguments":{"screen":"DP-1", "scale":"1.5"}})
                undo = result["result"]["structuredContent"]["undo"]
                if external == "native":
                    self.put(screen("DP-1", "Example", "Display", "1", scale=2))
                else:
                    self.screens.write_text(self.conf() + "# later external edit\n")
                before = ((self.root / "outputs").read_bytes(), self.conf(), self.calls())
                result = self.raw("tools/call", undo)
                self.assertTrue(result["result"]["isError"], result)
                self.assertEqual(((self.root / "outputs").read_bytes(), self.conf(), self.calls()), before)

    # --- the page
    def steps(self, rows):
        for row in rows["rows"]:
            step = row.get("step")
            if step is None:
                continue
            self.assertTrue(1 <= len(step["values"]) <= 64 and 0 <= step["at"] < len(step["values"]), row)
            most = 96 if row["id"] == "display:main" else 12   # a screen's whole name in the main screen pick: the dialog takes 96 (group five)
            self.assertTrue(all(1 <= len(v["shown"]) <= most and 1 <= len(v["sent"]) <= 32 for v in step["values"]), row)
            self.assertTrue(all(len(w) <= 12 for w in step["words"]) and step["key"].isalpha(), row)
        ids = [r["id"] for r in rows["rows"]]
        self.assertEqual(len(ids), len(set(ids)), "each row its own id")
        self.assertEqual(rows["short"], ids)

    def ddc(self, *displays):   # ddcutil for monitors on their own buses: (port, bus, monitor, level of 100)
        (self.root / "dev").mkdir(exist_ok=True)
        detect, reads = "", ""
        for port, bus, monitor, level in displays:
            (self.root / "dev" / ("i2c-%d" % bus)).touch()
            detect += "Display %d\\n   I2C bus:  /dev/i2c-%d\\n   DRM connector:  card0-%s\\n   Monitor:  %s\\n\\n" % (bus, bus, port, monitor)
            reads += '        %d) echo "VCP 10 C %d 100" ;;\n' % (bus, level)
        self.stub("ddcutil", '#!/bin/sh\nd=$DISPLAY_TEST_ROOT\ncase "$*" in\n    "detect --terse") printf "%s" ;;\n'
                  '    "--bus "*" getvcp 10 --terse") [ ! -f "$d/level-$2" ] || { echo "VCP 10 C $(cat "$d/level-$2") 100"; exit 0; }\n        case "$2" in\n%s        *) exit 1 ;;\n        esac ;;\n'
                  '    "--bus "*" setvcp 10 "*) echo "$*" >> "$d/ddc.log"; echo "$5" > "$d/level-$2" ;;\n    *) exit 1 ;;\nesac\n' % (detect, reads))

    def test_the_section_is_a_map_a_row_a_screen_the_brightness_and_the_idle_and_lock_steps(self):
        self.ddc(("DP-3", 11, "AUS:MB16FC:1", 47), ("HDMI-A-1", 1, "LEN:T24i-30:2", 80))
        (self.config / "config").write_text("DESKTOP=sway\nWALLPAPER=#204060\nDISPLAY_IDLE=12\nDISPLAY_LOCK=0\nDISPLAY_SAVER=art\n")
        self.screens.write_text('workspace 1 output "Example T24i-30 2"\n')
        self.put(screen("HDMI-A-1", "Example", "T24i-30", "2", x=1200), screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000), transform="90"),
                 screen("DP-1", "Example", "Off one", "3", on=False))
        with Provider(self) as p:
            rows = p.rows()
        self.steps(rows)
        self.assertEqual((rows["title"], rows["state"]), ("display", "3 screens"))
        self.assertEqual([r["id"] for r in rows["rows"]],
                         ["display:map", "display:main", "display:screen:DP-3", "display:screen:HDMI-A-1", "display:screen:DP-1", "display:brightness:DP-3", "display:brightness:HDMI-A-1",
                          "display:idle", "display:lock"])
        self.assertEqual([r["group"] for r in rows["rows"]], ["screens"] * 5 + ["brightness"] * 2 + ["idle and lock"] * 2)
        self.assertEqual([r["text"] for r in rows["rows"][5:7]], ["Example MB16FC", "Example T24i-30"], "a row a screen, each by its maker and model")
        main = rows["rows"][1]
        self.assertEqual((main["text"], [v["shown"] for v in main["step"]["values"]], main["step"]["values"][main["step"]["at"]]["sent"], main["step"]["set"]),
                         ("main screen", ["Example MB16FC", "Example T24i-30"], "HDMI-A-1", {"name": "display_main", "arguments": {}}), "the main screen a pick of the screens on (group five)")
        first = rows["rows"][0]
        self.assertEqual(first["move"], {"name": "display_position", "arguments": {}})
        self.assertEqual(first["screens"], [
            {"name": "DP-3", "text": "Example MB16FC", "x": 0, "y": 0, "w": 1200, "h": 1920, "on": True, "main": False, "children": ROWS + "/screen/DP-3"},
            {"name": "HDMI-A-1", "text": "Example T24i-30", "x": 1200, "y": 0, "w": 1920, "h": 1080, "on": True, "main": True, "children": ROWS + "/screen/HDMI-A-1"},
            {"name": "DP-1", "text": "Example Off one", "x": 0, "y": 0, "w": 0, "h": 0, "on": False, "main": False, "children": ROWS + "/screen/DP-1"}],
            "from the left, the ones off last; a color wallpaper has no picture")
        self.assertEqual([(r["text"], r["columns"], r["sign"], r["children"]) for r in rows["rows"][2:5]],
                         [("Example MB16FC", ["1920x1200"], "opens", ROWS + "/screen/DP-3"),
                          ("Example T24i-30", ["1920x1080"], "opens", ROWS + "/screen/HDMI-A-1"), ("Example Off one", ["off"], "opens", ROWS + "/screen/DP-1")])
        steps = {r["id"]: r["step"] for r in rows["rows"] if "step" in r}
        level = steps["display:brightness:DP-3"]
        self.assertEqual([v["sent"] for v in level["values"]], [str(n) for n in sorted(list(range(5, 101, 5)) + [47])])
        self.assertEqual((level["values"][level["at"]]["shown"], level["set"], level["key"], level["words"]),
                         ("47%", {"name": "display_brightness", "arguments": {"screen": "DP-3"}}, "level", ["dimmer", "brighter"]))
        other = steps["display:brightness:HDMI-A-1"]
        self.assertEqual((other["values"][other["at"]]["shown"], other["set"]["arguments"]), ("80%", {"screen": "HDMI-A-1"}), "each screen its own bus")
        idle, lock = steps["display:idle"], steps["display:lock"]
        self.assertNotIn("display:saver", steps, "the screensaver is theme's since v0.193")
        self.assertEqual([v["sent"] for v in idle["values"]], ["5", "10", "12", "15", "30", "60", "0"])
        self.assertEqual((idle["values"][idle["at"]]["shown"], idle["set"]["name"], idle["key"]), ("12 min", "display_idle", "minutes"))
        self.assertEqual((lock["values"][lock["at"]], [v["sent"] for v in lock["values"]], lock["set"]["name"]),
                         ({"shown": "never", "sent": "0"}, ["5", "10", "15", "30", "60", "0"], "display_lock"))
        self.assertFalse(any(r["tool"] for r in rows["rows"]), "a step sets; no brighter or dimmer row, no tick row")

    def test_no_brightness_no_python_no_desktop_and_one_screen(self):
        self.stub("python3", "#!/bin/sh\nexit 1\n")
        self.put(screen("eDP-1", "BOE", "0x0BCA", ""))
        with Provider(self) as p:
            rows, page = p.rows(), p.rows(ROWS + "/screen/eDP-1")
            state = p.initialized["result"]["serverInfo"]["title"]
        self.steps(rows)
        self.assertEqual((rows["state"], state), ("1 screen", "1 screen"))
        self.assertEqual([r["id"] for r in rows["rows"]], ["display:eDP-1:resolution", "display:eDP-1:refresh", "display:eDP-1:scale", "display:eDP-1:orientation", "display:idle", "display:lock"],
                         "one screen: its rows in place, no picture and no link (group five)")
        self.assertEqual([r["text"] for r in page["rows"]], ["resolution", "refresh rate", "scale", "orientation"], "the only screen on has no switch")
        self.assertEqual((page["rows"][1]["columns"], page["rows"][1]["muted"], page["rows"][1]["row_kind"]), (["60 Hz"], True, "fact"), "one rate: a fact")
        del self.env["SWAYSOCK"]
        with Provider(self) as p:
            rows = p.rows()
        self.assertEqual((rows["state"], [r["id"] for r in rows["rows"]]), ("", ["display:idle", "display:lock"]), "no desktop, no screens")

    def test_one_screens_page_and_its_resolutions(self):
        self.screens.write_text('workspace 1 output "HDMI-A-1"\n')
        with Provider(self) as p:
            page, other, modes_page, none = p.rows(ROWS + "/screen/HDMI-A-1"), p.rows(ROWS + "/screen/DP-3"), p.rows(ROWS + "/screen/HDMI-A-1/modes"), p.rows(ROWS + "/screen/DP-9")
            bad = [p.rows(ROWS + "/screen/" + name) for name in ("DP-9/modes", "a b", "../DP-3", "DP-3;x")]
        self.assertTrue(none is None and bad == [None] * 4, "no screen of that name, no page")
        for rows in (page, other, modes_page):
            self.steps(rows)
        self.assertEqual([r["group"] for r in page["rows"]], [None] * 4 + ["Example MB16FC", ""], "the rows about the other screen under its name; use this screen after a gap")
        self.assertTrue(all(r["group"] is None for r in modes_page["rows"]))
        self.assertEqual((page["title"], page["state"]), ("Example T24i-30", "1920x1080 60 Hz"))
        res, rate, scale, turn, beside, use = page["rows"]
        self.assertEqual((use["text"], use["switch"]), ("use this screen", {"on": True, "turn_on": {"name": "display_on", "arguments": {"screen": "HDMI-A-1"}},
                                                                   "turn_off": {"name": "display_off", "arguments": {"screen": "HDMI-A-1"}}}))
        self.assertFalse(any("main" in r["text"] for r in page["rows"] + other["rows"]), "the main screen is a pick on display (group five)")
        # its sizes are a pick, as the modes page lists them, so its pane holds them (group five)
        self.assertEqual((res["text"], res["columns"], res["row_kind"], res["step"]["kind"], res["step"]["set"]),
                         ("resolution", ["1920x1080"], "choice", "pick", {"name": "display_mode", "arguments": {"screen": "HDMI-A-1"}}))
        self.assertEqual(res["children"], ROWS + "/screen/HDMI-A-1/modes", "Enter still opens the list, its trial as before")
        self.assertEqual([v["shown"] for v in res["step"]["values"]], [r["text"] for r in modes_page["rows"]])
        self.assertEqual(res["step"]["values"][res["step"]["at"]]["shown"], "1920x1080")
        self.assertEqual([v["sent"] for v in res["step"]["values"]], [r["tool"]["arguments"]["mode"] if r.get("tool") else res["step"]["values"][res["step"]["at"]]["sent"] for r in modes_page["rows"]])
        self.assertEqual((rate["text"], rate["step"]["values"], rate["step"]["at"], rate["step"]["set"], rate["step"]["key"]),
                         ("refresh rate", [{"shown": "59.94 Hz", "sent": "1920x1080@59.94Hz"}, {"shown": "60 Hz", "sent": "1920x1080@60Hz"}], 1,
                          {"name": "display_mode", "arguments": {"screen": "HDMI-A-1"}}, "mode"), "the rates of the size in use, apart from the sizes")
        self.assertEqual((scale["step"]["values"], scale["step"]["at"], scale["step"]["set"], scale["step"]["key"]),
                         ([{"shown": s, "sent": v} for s, v in (("75%", "0.75"), ("100%", "1"), ("125%", "1.25"), ("150%", "1.5"), ("200%", "2"))], 1,
                          {"name": "display_scale", "arguments": {"screen": "HDMI-A-1"}}, "scale"))
        self.assertEqual(turn["step"]["values"], [{"shown": s, "sent": v} for s, v in (("left", "270"), ("upright", "normal"), ("right", "90"), ("upside down", "180"))],
                         "the compositor turns the picture clockwise")
        self.assertEqual((turn["step"]["at"], other["rows"][3]["step"]["at"]), (1, 2))
        self.assertEqual((beside["text"], beside["step"]["set"], [v["sent"] for v in beside["step"]["values"]], beside["step"]["at"], other["rows"][4]["step"]["at"]),
                         ("this screen", {"name": "display_place", "arguments": {"screen": "HDMI-A-1", "other": "DP-3"}}, ["left-of", "right-of", "above", "below"], 1, 0))
        self.assertEqual([(r["text"], r["sign"], r["back"]) for r in modes_page["rows"]],
                         [("2560x1440", "blank", True), ("1920x1080", "check", True), ("1280x720", "blank", True)], "the sizes alone, the largest first")
        self.assertEqual([r["tool"] and r["tool"]["arguments"]["mode"] for r in modes_page["rows"]], ["2560x1440@59.951Hz", None, "1280x720@60Hz"],
                         "a size at the rate in use where it has it, else its fastest")

    # group five: every control of display and of a screen's page set as home sets it (mcp_client.walk_controls). A
    # change home makes is tried: the walk keeps each one, as the person does with Enter on keep, before the next
    def walk(self, p, uri=ROWS, only=None):
        # a screen's resolution changes the rates the refresh rate offers, so it is walked on its own (only)
        from mcp_client import walk_controls
        call = p.call

        def kept(tool, /, **arguments):
            said = call(tool, **arguments)
            trial = said.get("structuredContent", {}).get("trial")
            if trial:
                self.assertFalse(call(trial["keep"]["name"], **trial["keep"]["arguments"]).get("isError"), trial)
            return said
        p.call = kept
        keep = (lambda r: r["id"].endswith(":resolution")) if only == "resolution" else (lambda r: not r["id"].endswith(":resolution"))
        return walk_controls(self, p, "display", page=lambda: [r for r in p.rows(uri)["rows"] if keep(r)])

    def test_a_screen_of_one_size_states_it(self):
        # one size: a fact, no list of one to open (group five)
        self.put(screen("eDP-1", "BOE", "0x0BCA", "", more=((1920, 1080, 48000),)))
        with Provider(self) as p:
            res = next(r for r in p.rows(ROWS + "/screen/eDP-1")["rows"] if r["text"] == "resolution")
        self.assertEqual((res["row_kind"], res["muted"], res["columns"], res.get("children"), res.get("step")), ("fact", True, ["1920x1080"], None, None))

    def test_a_screens_resolution_sets_from_its_pick_as_home_sets_it(self):
        # its sizes come with it (group five): one picked as home picks it, kept through its trial, read back
        self.put(screen("HDMI-A-1", "Example", "T24i-30", "2", more=((1280, 720, 60000),)))
        with Provider(self) as p:
            done = self.walk(p, ROWS + "/screen/HDMI-A-1", only="resolution")
        self.assertEqual(done, ["display:HDMI-A-1:resolution"])
        self.assertEqual(self.out("HDMI-A-1")["current_mode"]["width"], 1280)

    def test_every_control_of_display_sets_as_home_sets_it(self):
        self.ddc(("DP-3", 11, "AUS:MB16FC:1", 47), ("HDMI-A-1", 1, "LEN:T24i-30:2", 80))
        with Provider(self) as p:
            done = self.walk(p)
        self.assertEqual(set(done), {"display:main", "display:brightness:DP-3", "display:brightness:HDMI-A-1", "display:idle", "display:lock"}, done)
        self.assertIn('workspace 1 output "Example T24i-30 2"', self.calls(), "the main screen, the one of workspace 1, moved to the other")

    def test_every_control_of_a_screens_page_sets_as_home_sets_it(self):
        # each screen's page walked from the screens as they came: use this screen is last, so the screen goes off last
        for name, others in (("HDMI-A-1", "DP-3"), ("DP-3", "HDMI-A-1")):
            with self.subTest(name):
                self.setUp()
                with Provider(self) as p:
                    done = self.walk(p, ROWS + "/screen/" + name)
                self.assertEqual(set(done), {"display:%s:%s" % (name, k) for k in ("scale", "orientation", "beside:" + others, "on")}
                                 | ({"display:HDMI-A-1:refresh"} if name == "HDMI-A-1" else set()), done)
                self.assertFalse(self.out(name)["active"], "use this screen, walked last, turned it off")

    def test_every_control_of_the_only_screen_sets_as_home_sets_it(self):
        # one screen: its rows are display's own, with no use this screen; the rates of its size are the step
        self.put(screen("eDP-1", "BOE", "0x0BCA", "", more=((1920, 1080, 48000),)))
        with Provider(self) as p:
            done = self.walk(p)
        self.assertEqual(set(done), {"display:eDP-1:refresh", "display:eDP-1:scale", "display:eDP-1:orientation", "display:idle", "display:lock"}, done)
        self.assertEqual(self.live()["eDP-1"][1:3], (1.25, "90"), "the scale and the turn beside the ones in use, kept")

    def test_a_scale_of_its_own_a_mirrored_turn_places_and_a_screen_off(self):
        for scale, shown, sent in ((1.2000000476837158, "120%", "1.2"), (1.3333333730697632, "133%", "1.3333"), (1.25, "125%", "1.25"), (3, "300%", "3")):
            self.put(screen("DP-3", "Example", "MB16FC", "1", scale=scale))
            with Provider(self) as p:
                step = next(r["step"] for r in p.rows(ROWS + "/screen/DP-3")["rows"] if r["text"] == "scale")
            self.assertEqual(step["values"][step["at"]], {"shown": shown, "sent": sent})
            self.assertLessEqual(len(step["values"]), 6)
            self.assertEqual([float(v["sent"]) for v in step["values"]], sorted(float(v["sent"]) for v in step["values"]))
        flipped = screen("DP-3", "Example", "MB16FC", "1")
        flipped["transform"] = "flipped-90"
        self.put(flipped, screen("HDMI-A-1", "Example", "T24i-30", "2", on=False))
        with Provider(self) as p:
            page, off = p.rows(ROWS + "/screen/DP-3"), p.rows(ROWS + "/screen/HDMI-A-1")
            rows = p.rows()
        self.assertEqual([(r["columns"], r["muted"], "step" in r) for r in page["rows"] if r["text"] == "orientation"], [(["mirrored"], True, False)])
        self.assertEqual([r["text"] for r in page["rows"]], ["resolution", "refresh rate", "scale", "orientation"], "the last one on: no switch, no screen to stand beside")
        self.assertEqual((off["state"], [(r["text"], r["switch"]["on"]) for r in off["rows"]]), ("off", [("use this screen", False)]))
        self.assertEqual(rows["rows"][1]["columns"], ["1920x1080"], "the resolution alone at the row's end (group five)")
        places = {(-1920, 0): "left-of", (1920, 0): "right-of", (0, -1080): "above", (0, 1080): "below", (-1920, -1080): "left-of",
                  (-100, 0): "left-of", (40, 10): "right-of", (0, -500): "above", (3, 700): "below", (0, 0): "left-of"}
        for (x, y), side in places.items():
            self.put(screen("DP-3", "Example", "MB16FC", "1", x=x, y=y), screen("HDMI-A-1", "Example", "T24i-30", "2"))
            with Provider(self) as p:
                step = next(r["step"] for r in p.rows(ROWS + "/screen/DP-3")["rows"] if r["text"] == "this screen")
            self.assertEqual(step["values"][step["at"]]["sent"], side, (x, y))

    def test_names_of_screens_that_share_a_model_or_hold_odd_words(self):
        odd = 'A "quoted" | model'
        self.put(screen("DP-1", "Example", "Twin", "1"), screen("DP-2", "Example", "Twin", "2", x=1920), screen("DP-3", "Example", odd, "3", x=3840),
                 screen("DP-4", "", "Unknown", "", x=5760), screen("DP-5", None, None, None, x=7680))
        with Provider(self) as p:
            rows, page = p.rows(), p.rows(ROWS + "/screen/DP-3")
        self.assertEqual([r["text"] for r in rows["rows"][2:7]], ["Example Twin (1)", "Example Twin (2)", 'Example A "quoted" / model', "DP-4", "DP-5"],
                         "the maker and model, a number where two share them, the port where it says none")
        self.assertEqual(page["title"], 'Example A "quoted" / model')
        self.assertEqual([r["group"] for r in page["rows"] if r["text"] == "this screen"], ["Example Twin (1)", "Example Twin (2)", "DP-4", "DP-5"])
        # a maker's short name, as macOS and GNOME name a screen; a model that holds it already is not named twice
        self.put(screen("DP-1", "ASUSTek COMPUTER INC", "MB16FC", "1"), screen("HDMI-A-1", "Lenovo Group Limited", "T24i-30", "2", x=1920),
                 screen("DP-2", "Lenovo Group Limited", "T24i-30", "3", x=3840), screen("DP-3", "Dell Inc.", "DELL U2720Q", "4", x=5760))
        with Provider(self) as p:
            rows = p.rows()
        self.assertEqual([r["text"] for r in rows["rows"][2:6]], ["ASUS MB16FC", "Lenovo T24i-30 (1)", "Lenovo T24i-30 (2)", "DELL U2720Q"])

    def test_the_maps_pictures_are_made_apart_and_kept(self):
        if not shutil.which("rsvg-convert"):
            self.skipTest("no rsvg-convert")
        (self.config / "config").write_text("DESKTOP=sway\nTHEME=nord\nWALLPAPER=fjord\n")
        with Provider(self) as p:
            first = p.rows()["rows"][0]["screens"]
            self.assertFalse(any("picture" in s for s in first), "the page opens without them")
            self.assertTrue(self.until(lambda: all("picture" in s for s in p.rows()["rows"][0]["screens"])))
            pictures = {s["name"]: Path(s["picture"]) for s in p.rows()["rows"][0]["screens"]}
        size = {}
        for name, path in pictures.items():
            data = path.read_bytes()
            self.assertEqual(data[:8], bytes.fromhex("89504e470d0a1a0a"))
            self.assertEqual(path.parent, self.root / "state/spark-shell/thumbs/screens")
            size[name] = (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))
        self.assertEqual(size, {"DP-3": (225, 360), "HDMI-A-1": (360, 202)}, "each in its screen's shape")
        made = {path: path.stat().st_mtime_ns for path in pictures.values()}
        with Provider(self) as p:
            p.rows()
            time.sleep(0.5)
        self.assertEqual({path: path.stat().st_mtime_ns for path in pictures.values()}, made, "once, not at each read")
        self.assertFalse((self.root / "state/spark-shell/thumbs/screens/.making").exists())

    # --- the arrangement: what was set kept, the screens on edge to edge
    def three(self):
        self.put(screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000), transform="90"),
                 screen("HDMI-A-1", "Example", "T24i-30", "2", x=1200), screen("DP-1", "Example", "T24i-30", "3", x=3120))

    def xs(self):
        return {o["name"]: o["rect"]["x"] for o in json.loads((self.root / "outputs").read_text()) if o["active"]}

    def test_a_screen_off_or_unplugged_leaves_no_gap_and_comes_back_to_its_place(self):
        self.three()
        with Provider(self, authorized=False) as p:
            self.tried(p, "display_off", screen="HDMI-A-1")
            self.assertEqual(self.xs(), {"DP-3": 0, "DP-1": 1200}, "the right one slides over: the pointer crosses")
            self.assertIn('output "Example T24i-30 2" disable\n', self.conf())
            self.assertIn('output "Example T24i-30 2" position 1200 0\n', self.conf(), "the one off keeps its place")
            self.tried(p, "display_on", screen="HDMI-A-1")
            self.assertEqual(self.xs(), {"DP-3": 0, "HDMI-A-1": 1200, "DP-1": 3120}, "back in the middle, the right one moved on")
        saved = self.conf()
        outputs = json.loads((self.root / "outputs").read_text())
        (self.root / "outputs").write_text(json.dumps([o for o in outputs if o["name"] != "HDMI-A-1"]))   # unplugged
        self.assertEqual(self.shell("desktop", "screen", "--ensure-visible").returncode, 0)
        self.assertEqual((self.xs(), self.conf()), ({"DP-3": 0, "DP-1": 1200}, saved), "no gap, live alone: what was set stays")
        middle = next(o for o in outputs if o["name"] == "HDMI-A-1")
        middle["rect"]["x"] = 3120   # plugged in again: the compositor puts it at the end
        (self.root / "outputs").write_text(json.dumps(json.loads((self.root / "outputs").read_text()) + [middle]))
        self.shell("desktop", "screen", "--ensure-visible")
        self.assertEqual((self.xs(), self.conf()), ({"DP-3": 0, "HDMI-A-1": 1200, "DP-1": 3120}, saved), "each back at its place")
        sent = len(self.calls())
        self.shell("desktop", "screen", "--ensure-visible")
        self.assertEqual(len(self.calls()), sent, "settled once: nothing sent again")
        unplugged = [o for o in json.loads((self.root / "outputs").read_text()) if o["name"] != "HDMI-A-1"]
        (self.root / "outputs").write_text(json.dumps(unplugged))
        self.shell("desktop", "screen", "--ensure-visible")
        self.assertEqual(self.shell("desktop", "screen", "dp-1", "scale", "1.5").returncode, 0)   # changed while one is gone
        (self.root / "outputs").write_text(json.dumps(json.loads((self.root / "outputs").read_text()) + [middle]))
        self.shell("desktop", "screen", "--ensure-visible")
        self.assertEqual(self.xs(), {"DP-3": 0, "HDMI-A-1": 1200, "DP-1": 3120}, "a change made while one was gone keeps its place for it")

    def test_desktop_recovers_the_panel_first_without_saving_an_enable(self):
        self.screens.write_text(HEAD + 'output "Example Panel 1" disable\n')
        self.put(screen("DP-3", "Example", "Monitor", "2", on=False), screen("eDP-1", "Example", "Panel", "1", on=False))
        result = self.shell("desktop", "screen", "--ensure-visible")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.out("eDP-1")["active"])
        self.assertFalse(self.out("DP-3")["active"])
        self.assertIn('output "Example Panel 1" disable', self.conf())

    def test_login_recovers_before_the_form_and_when_the_last_monitor_goes(self):
        login = self.root / "login"
        login.mkdir()
        template = REPO / "template/login"
        shutil.copy(template / "recover.jq", login)
        (login / "window").write_text((template / "window").read_text().replace("/@LOGIN_ETC@", str(login)))
        (login / "run").write_text('#!/bin/sh\ncp "$DISPLAY_TEST_ROOT/outputs" "$DISPLAY_TEST_ROOT/at-open"\n')
        (login / "run").chmod(0o755)
        saved = 'output "Example Panel 1" disable\n'
        (login / "screens.conf").write_text(saved)

        def window(*args):
            subprocess.run(["sh", str(login / "window"), *args], env=self.env, check=True, timeout=10)

        panel = screen("eDP-1", "Example", "Panel", "1", on=False)
        self.put(panel)
        window()
        self.assertTrue(json.loads((self.root / "at-open").read_text())[0]["active"])
        self.assertIn("exec /@LOGIN_ETC@/window --watch\n", (template / "sway.conf").read_text())
        self.put(panel, dict(screen("DP-2", "Example", "Monitor", "2"), power=False))
        window("--watch")
        self.assertFalse(self.out("eDP-1")["active"], "an active monitor asleep on idle still counts")
        self.put(panel)
        window("--watch")
        self.assertTrue(self.out("eDP-1")["active"])
        self.assertEqual((login / "screens.conf").read_text(), saved)
        for outputs in ([], [{"name": "DP-1"}], [{"name": "eDP-1; exec false", "active": False}]):
            self.put(*outputs)
            window("--watch")
        self.assertEqual(self.calls(), ["output eDP-1 enable"] * 2)

    def test_a_screen_alone_in_its_rows_keeps_its_place_along_them(self):
        self.put(screen("DP-3", "Example", "MB16FC", "1", size=(3840, 2160, 60000)), screen("eDP-1", "Example", "Panel", "2", x=960, y=2160))
        self.assertEqual(self.shell("desktop", "screen", "--ensure-visible").returncode, 0)
        self.assertEqual(self.out("eDP-1")["rect"]["x"], 960, "a laptop centered below stays centered")
        self.assertEqual(self.shell("desktop", "screen", "edp-1", "position", "200", "2400").returncode, 0)
        self.assertEqual((self.out("eDP-1")["rect"]["x"], self.out("eDP-1")["rect"]["y"]), (200, 2160), "dragged along: its x kept, no gap above it")

    def test_a_place_beside_another_and_a_drag_onto_one_land_edge_to_edge(self):
        self.three()
        for args, want in ((("dp-3", "right-of", "dp-1"), {"HDMI-A-1": 0, "DP-1": 1920, "DP-3": 3840}),
                           (("dp-3", "left-of", "hdmi-a-1"), {"DP-3": 0, "HDMI-A-1": 1200, "DP-1": 3120}),
                           (("dp-1", "left-of", "hdmi-a-1"), {"DP-3": 0, "DP-1": 1200, "HDMI-A-1": 3120}),
                           (("hdmi-a-1", "position", "1300", "100"), {"DP-3": 0, "DP-1": 1200, "HDMI-A-1": 3120})):
            done = self.shell("desktop", "screen", *args)
            self.assertEqual((done.returncode, self.xs()), (0, want), (args, done.stdout))
        self.assertEqual(self.out("HDMI-A-1")["rect"]["y"], 100, "dropped onto another: past it, its height kept")
        self.shell("desktop", "screen", "dp-1", "above", "dp-3")
        ys = {o["name"]: (o["rect"]["x"], o["rect"]["y"]) for o in json.loads((self.root / "outputs").read_text())}
        self.assertEqual(ys, {"DP-3": (0, 1080), "DP-1": (0, 0), "HDMI-A-1": (1200, 1180)}, "above: the top at 0; the one it left slides over to the next")
        for line in ('output "Example MB16FC 1" position 0 1080', 'output "Example T24i-30 3" position 0 0', 'output "Example T24i-30 2" position 1200 1180'):
            self.assertIn(line + "\n", self.conf())

    # --- brightness, a screen at a time
    def test_each_screen_has_its_own_brightness_and_the_focused_one_takes_a_key(self):
        self.ddc(("DP-3", 11, "AUS:MB16FC:1", 40), ("HDMI-A-1", 1, "LEN:T24i-30:2", 80))
        outputs = json.loads((self.root / "outputs").read_text())
        outputs[1]["focused"] = True
        (self.root / "outputs").write_text(json.dumps(outputs))
        with Provider(self, authorized=False) as p:
            got = self.tried(p, "display_brightness", level="30", screen="DP-3")
            self.assertEqual(got["receipt"], "DP-3 brightness at 30%")
            self.assertEqual((self.root / "ddc.log").read_text(), "--bus 11 setvcp 10 30\n", "its own bus alone")
            undo = got["undo"]
            self.assertEqual(self.tried(p, "display_brightness", level="down")["receipt"], "HDMI-A-1 brightness at 75%", "no screen named: the focused one")
            self.assertEqual(p.call("display_brightness", level="30", screen="DP 3")["error"]["message"], "display_brightness: screen is a connected screen port")
        done = self.shell("desktop", "display", "brightness", "up")
        self.assertEqual((done.returncode, done.stdout), (0, "HDMI-A-1 brightness at 80%\n"), "the keys too")
        with Provider(self, authorized=False) as p:
            self.tried(p, undo["name"], **undo["arguments"])
        self.assertEqual((self.root / "level-11").read_text(), "40\n", "the undo goes back to its own screen")
        self.assertEqual(self.shell("desktop", "display").stdout.splitlines()[1:], ["brightness DP-3 40%", "brightness HDMI-A-1 80%"])

    def test_the_keys_reach_a_screen_that_has_brightness_when_the_focused_one_has_none(self):
        self.ddc(("DP-3", 11, "AUS:MB16FC:1", 40))
        outputs = json.loads((self.root / "outputs").read_text())
        for o in outputs:
            o["focused"] = o["name"] == "HDMI-A-1"
        (self.root / "outputs").write_text(json.dumps(outputs))
        done = self.shell("desktop", "display", "brightness", "up")
        self.assertEqual((done.returncode, done.stdout), (0, "DP-3 brightness at 45%\n"), "HDMI-A-1 has no DDC/CI: the one that has it")
        done = self.shell("desktop", "display", "brightness", "up", "HDMI-A-1")
        self.assertNotEqual(done.returncode, 0, "named, it is that one or none")

    # --- variable refresh rate and HDR, where the screen has them
    def test_vrr_and_hdr_are_switches_where_the_screen_has_them(self):
        able = screen("DP-3", "Example", "MB16FC", "1")
        able.update(features={"adaptive_sync": True, "hdr": True}, adaptive_sync_status="disabled", hdr=False)
        self.put(able, screen("HDMI-A-1", "Example", "T24i-30", "2", x=1920))
        with Provider(self, authorized=False) as p:
            rows = {r["text"]: r for r in p.rows(ROWS + "/screen/DP-3")["rows"]}
            plain = [r["text"] for r in p.rows(ROWS + "/screen/HDMI-A-1")["rows"]]
            self.assertEqual(rows["variable refresh rate"]["switch"]["turn_on"], {"name": "display_vrr", "arguments": {"screen": "DP-3", "state": "on"}})
            self.assertFalse(rows["HDR"]["switch"]["on"])
            self.assertTrue("variable refresh rate" not in plain and "HDR" not in plain, "none on a screen without them")
            got = self.tried(p, "display_vrr", screen="DP-3", state="on")
            self.assertEqual((got["receipt"], self.out("DP-3")["adaptive_sync_status"]), ("DP-3 variable refresh rate on", "enabled"))
            self.assertIn('output "Example MB16FC 1" adaptive_sync on\n', self.conf())
            self.tried(p, "display_hdr", screen="DP-3", state="on")
            self.assertTrue(self.out("DP-3")["hdr"])
            self.assertIn('output "Example MB16FC 1" hdr on\n', self.conf())
            back = self.tried(p, "display_hdr", screen="DP-3", state="off")["undo"]
            self.tried(p, back["name"], **back["arguments"])
            self.assertTrue(self.out("DP-3")["hdr"], "the undo turns it back on")
            self.assertTrue(p.call("display_vrr", screen="HDMI-A-1", state="on")["isError"])
        self.assertNotIn("adaptive_sync", "\n".join(c for c in self.calls() if "HDMI-A-1" in c or "T24i" in c))

    # --- mirroring, through wl-mirror
    def test_a_screen_mirrors_another_through_wl_mirror_and_stops(self):
        with Provider(self, authorized=False) as p:
            self.assertFalse(any("mirror" in r["text"] for r in p.rows(ROWS + "/screen/HDMI-A-1")["rows"]), "no wl-mirror, no row")
            self.assertTrue(p.call("display_mirror", screen="HDMI-A-1", source="DP-3")["isError"])
        self.stub("wl-mirror", '#!/bin/sh\necho "$*" >> "$DISPLAY_TEST_ROOT/mirror.log"\nexec sleep 60\n')
        with Provider(self, authorized=False) as p:
            row = next(r for r in p.rows(ROWS + "/screen/HDMI-A-1")["rows"] if r["text"] == "mirror" and r["group"] == "Example MB16FC")
            self.assertEqual((row["switch"]["on"], row["switch"]["turn_on"]), (False, {"name": "display_mirror", "arguments": {"screen": "HDMI-A-1", "source": "DP-3"}}))
            got = self.tried(p, "display_mirror", screen="HDMI-A-1", source="DP-3")
            self.assertEqual(got["receipt"], "HDMI-A-1 shows DP-3")
            self.assertIn('# mirror "Example T24i-30 2" "Example MB16FC 1"\n', self.conf())
            self.assertTrue(self.until(lambda: (self.root / "mirror.log").exists()))
            self.assertEqual((self.root / "mirror.log").read_text(), "--fullscreen-output HDMI-A-1 DP-3\n")
            self.assertEqual(next(r for r in p.rows()["rows"] if r["id"] == "display:screen:HDMI-A-1")["columns"], ["1920x1080"])
            self.assertTrue(p.call("display_mirror", screen="DP-3", source="HDMI-A-1")["isError"], "a screen that shows another is shown by none")
            self.shell("desktop", "screen", "--ensure-visible")
            self.assertEqual(len((self.root / "mirror.log").read_text().splitlines()), 1, "one wl-mirror, however often it settles")
            undo = self.tried(p, "display_mirror", screen="HDMI-A-1", source="none")["undo"]
            self.assertNotIn("mirror", self.conf())
            self.assertTrue(self.until(lambda: not self.mirrors()), "its wl-mirror ended")
            self.tried(p, undo["name"], **undo["arguments"])
            self.assertIn('# mirror "Example T24i-30 2" "Example MB16FC 1"\n', self.conf(), "the undo mirrors again")
            self.tried(p, "display_off", screen="DP-3")
            self.assertTrue(self.until(lambda: not self.mirrors()), "its picture gone: wl-mirror ends, the line stays for when it is back")
            self.assertIn("# mirror", self.conf())

    def mirrors(self):
        found = []
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                if b"sleep\x0060" in (proc / "cmdline").read_bytes() and str(self.root).encode() in (proc / "environ").read_bytes():
                    found.append(proc.name)
            except OSError:
                continue
        return found

    # --- the minutes
    def test_idle_screen_and_screen_lock_take_the_value_home_sends(self):
        # home sends a step's value as model.rs's Step::call_at does: a number only where the step says number. The
        # minutes are an integer, so the two steps say it; a string was refused (v0.177 to v0.238)
        from mcp_client import home_call
        with Provider(self) as p:
            for rid, key in (("display:idle", "DISPLAY_IDLE"), ("display:lock", "DISPLAY_LOCK")):
                step = next(r for r in p.rows()["rows"] if r["id"] == rid)["step"]
                i = step["at"] + 1 if step["at"] + 1 < len(step["values"]) else step["at"] - 1
                name, arguments = home_call(step, i)
                got = p.call(name, **arguments)
                self.assertFalse(got.get("isError", True), (rid, arguments, got))
                after = next(r for r in p.rows()["rows"] if r["id"] == rid)["step"]
                self.assertEqual(after["values"][after["at"]]["sent"], step["values"][i]["sent"], rid)
                self.assertIn("%s=%s" % (key, step["values"][i]["sent"]), (self.config / "config").read_text().splitlines())

    def test_the_minutes_match_the_integer_schema(self):
        with Provider(self) as p:
            for tool, key, value in (("display_idle", "DISPLAY_IDLE", 20), ("display_idle", "DISPLAY_IDLE", 25), ("display_lock", "DISPLAY_LOCK", 0), ("display_lock", "DISPLAY_LOCK", 999)):
                got = p.call(tool, minutes=value)
                self.assertFalse(got.get("isError", True), got)
                self.assertIn("%s=%s" % (key, value), (self.config / "config").read_text().splitlines())
            again = p.call("display_lock", minutes=999)
            self.assertEqual(again["structuredContent"]["receipt"], "lock screen after 999 minutes", "the one in use again is a receipt")
            before = (self.config / "config").read_text()
            for junk in ("20", "0", "08", "1000", "-1", "5;x", "", " 5", "5 ", "five", "1e1", 5.5, 1000, -1, True, None, ["5"]):
                got = p.call("display_idle", minutes=junk)
                self.assertEqual(got.get("error", {}).get("code"), -32602, (junk, got))
            for junk in ("0; exec bad", "1.5", 1.5, "99999", 70000, "", None):
                got = p.call("display_position", screen="DP-3", x=junk, y=0)
                self.assertEqual(got.get("error", {}).get("code"), -32602, (junk, got))
            for _ in range(2):   # display_saver, theme_saver's name before v0.193, still answers; the one in use again is a receipt too
                got = self.tried(p, "display_saver", name="art")
                self.assertEqual(got["receipt"], "idle screen shows the art, the clock over it")
            before += "DISPLAY_SAVER=art\n"
            got = p.call("display_saver", name="fire")
            self.assertEqual(got.get("error", {}).get("code"), -32602)
            self.assertEqual((self.config / "config").read_text(), before)
            got = p.call("display_position", screen="DP-3", x=3120, y=0)
            self.assertEqual((got["isError"], got["structuredContent"]["undo"]["name"]), (False, "display_restore"))
        self.assertIn('output "Example MB16FC 1" position 1920 0\n', self.conf(), "right of the other, edge to edge")
        self.assertIn('output "Example T24i-30 2" position 0 0\n', self.conf())

    # --- the trial
    def tried(self, p, tool, **arguments):
        got = p.call(tool, **arguments)
        self.assertFalse(got.get("isError", True), got)
        return got["structuredContent"]

    def test_a_change_is_tried_kept_and_undone(self):
        first = '# rendered by spark-shell: the screens, as spark-shell desktop screen set them\noutput "Example T24i-30 2" position 1200 0\n'
        self.screens.write_text(first)
        with Provider(self) as p:
            got = self.tried(p, "display_mode", screen="HDMI-A-1", mode="1280x720@60Hz")
            self.assertEqual(got["trial"], {"said": "1280x720 60 Hz", "seconds": 30, "keep": {"name": "display_keep", "arguments": {"screen": "HDMI-A-1", "trial": self.token()}},
                                            "back": {"name": "display_back", "arguments": {"screen": "HDMI-A-1", "trial": self.token()}}})
            self.assertEqual((got["receipt"], "undo" in got, got["rows"]["title"]), ("HDMI-A-1 1280x720 60 Hz, back in 30 seconds unless kept", False, "display"))
            self.assertEqual((self.out("HDMI-A-1")["current_mode"]["width"], self.conf()), (1280, first), "live at once, screens.conf as it was")
            state = self.run / "spark-shell" / self.state()[0]
            self.assertEqual((len(self.state()), oct(state.stat().st_mode & 0o777), oct(state.parent.stat().st_mode & 0o777)), (1, "0o600", "0o700"))
            if Path("/proc/self/cmdline").exists():
                self.assertEqual(len(self.timers()), 1)
                timer = int(self.timers()[0])
                self.assertEqual(os.getsid(timer), timer, "a session of its own")
                held = [os.readlink(f) for f in Path("/proc/%d/fd" % timer).iterdir() if int(f.name) < 10]
                self.assertTrue(all("pipe" not in f for f in held), held)
            kept = self.tried(p, "display_keep", screen="HDMI-A-1")
            self.assertEqual((kept["receipt"], kept["undo"]["name"], "trial" in kept),
                             ("HDMI-A-1 1280x720 60 Hz kept", "display_restore", False))
            self.assertEqual(self.conf(), HEAD + 'output "Example T24i-30 2" mode 1280x720@60Hz\noutput "Example MB16FC 1" position 0 0\noutput "Example T24i-30 2" position 1200 0\n')
            self.assertEqual(self.state(), [])
            self.assertTrue(self.until(lambda: not self.timers(), 5), "the timer ended with it")
            again, back = p.call("display_keep", screen="HDMI-A-1"), p.call("display_back", screen="HDMI-A-1")
            self.assertEqual([(g["isError"], g["content"][0]["text"]) for g in (again, back)], [(True, "nothing is being tried on HDMI-A-1: it was kept, or it went back")] * 2)
            self.assertEqual(self.conf().count("mode"), 1)
            undone = self.tried(p, kept["undo"]["name"], **kept["undo"]["arguments"])
            self.assertEqual(undone["trial"]["said"], "1920x1080 60 Hz", "an undo from the dialog is tried like any change")
            self.tried(p, "display_keep", screen="HDMI-A-1")
        self.assertEqual(self.conf(), HEAD + 'output "Example T24i-30 2" mode 1920x1080@60Hz\noutput "Example MB16FC 1" position 0 0\noutput "Example T24i-30 2" position 1200 0\n')

    def test_keep_preserves_changes_made_after_the_trial(self):
        first = 'output "Example T24i-30 2" position 1200 0\n'
        self.screens.write_text(first)
        before = (self.root / "outputs").read_text()
        with Provider(self) as p:
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            (self.root / "outputs").write_text(before)   # the compositor's reload reads the file, which has the old
            self.assertTrue(p.call("display_keep", screen="DP-3")["isError"])
            self.assertEqual((self.root / "outputs").read_text(), before)
            self.assertEqual(self.conf(), first)
            self.tried(p, "display_back", screen="DP-3")
            self.tried(p, "display_scale", screen="HDMI-A-1", scale="1.5")
            sent = len(self.calls())
            self.tried(p, "display_keep", screen="HDMI-A-1")
            self.assertEqual(len(self.calls()), sent, "what is live already is not sent again")

    def test_back_restores_at_once_and_the_schema_names_the_trial(self):
        before = self.live()
        with Provider(self) as p:
            tools = {t["name"]: t for t in p.ask("tools/list")["result"]["tools"]}
            for name in ("display_mode", "display_scale", "display_transform"):
                self.assertEqual(tools[name]["outputSchema"]["properties"]["trial"]["required"], ["said", "seconds", "keep", "back"])
            self.assertNotIn("trial", tools["display_position"]["outputSchema"]["properties"])
            for name in ("display_keep", "display_back"):
                self.assertEqual((tools[name]["_meta"], tools[name]["annotations"]["idempotentHint"]), ({"spark-shell/person": True}, True))
            for tool, value, said in (("scale", "1.5", "scale 150%"), ("mode", "1280x720", "1280x720"), ("transform", "90", "turned right"), ("transform", "270", "turned left"), ("transform", "180", "upside down")):
                got = self.tried(p, "display_" + tool, screen="HDMI-A-1", **{tool: value})
                self.assertEqual(got["trial"]["said"], said)
                self.assertNotEqual(self.live(), before)
                got = self.tried(p, "display_back", screen="HDMI-A-1")
                self.assertEqual((got["receipt"], "undo" in got, "trial" in got), ("HDMI-A-1 is back as it was", False, False))
                self.assertEqual((self.live(), self.state()), (before, []))
            got = p.call("display_keep", screen="DP-3")
            self.assertEqual((got["isError"], got["content"][0]["text"]), (True, "nothing is being tried on DP-3: it was kept, or it went back"))
            self.tried(p, "display_scale", screen="HDMI-A-1", scale="2")
            got = p.call("display_keep", screen="DP-3")
            self.assertTrue(got["isError"], "another screen's word is no answer")
            self.assertEqual(len(self.state()), 1)
            for junk in ("", "a b", "DP-3;x", 'x"y', None, 3):
                got = p.call("display_back", screen=junk)
                self.assertTrue("error" in got or got["isError"], (junk, got))
            self.tried(p, "display_back", screen="HDMI-A-1")
        self.assertEqual(self.conf(), "", "nothing was written")

    def test_a_turn_moves_the_screens_beside_it_and_goes_back_by_itself_with_the_provider_gone(self):
        first = HEAD + 'output "Example MB16FC 1" transform 90\noutput "Example T24i-30 2" position 1200 0\n'
        self.screens.write_text(first)
        before = self.live()
        self.env["SPARK_SHELL_TRIAL_SECONDS"] = "2"
        with Provider(self) as p:
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            self.assertEqual((self.out("HDMI-A-1")["rect"]["x"], self.conf()), (1920, first), "the neighbor follows, live alone")
        (self.config / "config").write_text("NOT A CONFIG\n")   # a bad line never keeps the screen from going back
        self.assertTrue(self.until(lambda: self.live() == before), self.live())
        self.assertTrue(self.until(lambda: self.state() == []), self.state())
        self.assertEqual(self.conf(), first)
        self.assertTrue(self.until(lambda: not self.timers(), 5))
        (self.config / "config").write_text("DESKTOP=sway\nWALLPAPER=#204060\n")
        with Provider(self) as p:
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            self.tried(p, "display_keep", screen="DP-3")
        self.assertEqual(self.conf(), HEAD + 'output "Example MB16FC 1" transform normal\noutput "Example MB16FC 1" position 0 0\n'
                                      'output "Example T24i-30 2" position 1920 0\n', "kept, the neighbor's place with it")
        time.sleep(2.5)
        self.assertEqual(self.live()["DP-3"][2], "normal", "a kept change stays")

    def test_a_turn_that_puts_a_screen_left_of_zero_moves_every_screen_and_back_puts_each(self):
        self.put(screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000), transform="90"), screen("HDMI-A-1", "Example", "T24i-30", "2", x=1200))
        first = 'output "Example MB16FC 1" position 0 0\n'
        self.screens.write_text(first)
        before = self.live()
        with Provider(self) as p:
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            self.assertEqual([self.out(n)["rect"]["x"] for n in ("DP-3", "HDMI-A-1")], [0, 1920], "all moved so none sits left of 0")
            self.assertEqual(self.conf(), first)
            self.tried(p, "display_back", screen="DP-3")
            self.assertEqual((self.live(), self.conf()), (before, first))
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            self.tried(p, "display_keep", screen="DP-3")
        for line in ('output "Example MB16FC 1" transform normal\n', 'output "Example MB16FC 1" position 0 0\n', 'output "Example T24i-30 2" position 1920 0\n'):
            self.assertIn(line, self.conf())

    def test_pending_trial_needs_an_explicit_answer_before_any_other_change(self):
        with Provider(self) as p, Provider(self, authorized=False) as model:
            got = self.tried(p, "display_scale", screen="HDMI-A-1", scale="1")
            self.assertNotIn("trial", got)
            self.tried(p, "display_scale", screen="HDMI-A-1", scale="1.25")
            token, before, calls = self.token(), self.live(), self.calls()
            self.assertIn("error", model.call("display_keep", screen="HDMI-A-1"))
            for client, tool, args in ((p, "display_scale", {"scale":"1.250"}),
                                      (p, "display_transform", {"transform":"180"}),
                                      (model, "display_position", {"x":1200,"y":0}),
                                      (model, "display_main", {})):
                refused = client.call(tool, screen="HDMI-A-1", **args)
                self.assertTrue(refused["isError"], refused)
                self.assertEqual((self.token(), self.conf(), self.live(), self.calls()), (token, "", before, calls))
            done = self.shell("desktop", "screen", "HDMI-A-1", "scale", "0.75")
            self.assertNotEqual(done.returncode, 0, done.stdout)
            self.assertEqual(self.token(), token)
            self.tried(p, "display_keep", screen="HDMI-A-1")
            self.tried(p, "display_transform", screen="DP-3", transform="180")
            self.assertIn('scale 1.25', self.conf())
            self.assertNotIn('transform 180', self.conf())
            self.tried(p, "display_back", screen="DP-3")

    def test_delayed_answer_cannot_keep_another_trial_or_monitor(self):
        with Provider(self) as p:
            first = self.tried(p, "display_scale", screen="HDMI-A-1", scale="1.25")["trial"]["keep"]
            self.tried(p, "display_back", screen="HDMI-A-1")
            self.tried(p, "display_scale", screen="HDMI-A-1", scale="1.5")
            current = self.token()
            self.assertTrue(p.call(first["name"], **first["arguments"])["isError"])
            self.assertEqual((self.token(), self.conf()), (current, ""))
            outputs = json.loads((self.root / "outputs").read_text())
            outputs[1]["serial"] = "replacement"
            (self.root / "outputs").write_text(json.dumps(outputs))
            self.assertTrue(p.call("display_keep", screen="HDMI-A-1")["isError"])
            self.assertEqual((self.token(), self.conf()), (current, ""))

    def test_display_persistence_failure_is_not_a_successful_receipt(self):
        self.screens.write_text("# original config\n")
        self.stub("mv", '#!/bin/sh\ncase "$*" in *screens.conf*) exit 1;; esac\nexec /bin/mv "$@"\n')
        with Provider(self, authorized=False) as p:
            got = p.call("display_position", screen="HDMI-A-1", x=0, y=1920)
            self.assertTrue(got["isError"], got)
            self.assertEqual(got["structuredContent"]["status"], "unconfirmed")
            self.assertNotIn("undo", got["structuredContent"])
            self.assertEqual((self.out("HDMI-A-1")["rect"]["x"], self.out("HDMI-A-1")["rect"]["y"]), (0, 1920))
            got = p.call("display_main", screen="HDMI-A-1")
            self.assertTrue(got["isError"], got)
        done = self.shell("desktop", "screen", "HDMI-A-1", "position", "1400", "0")
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.conf(), "# original config\n")
        for receipt in (self.root / "state/spark-shell/operations").glob("*.json"):
            self.assertNotEqual(json.loads(receipt.read_text())["status"], "succeeded")

    def test_keep_commits_all_trial_fields_together_or_retains_the_trial(self):
        first = 'output "Example T24i-30 2" position 1200 0\n'
        self.screens.write_text(first)
        self.stub("mv", '#!/bin/sh\nif [ -f "$DISPLAY_TEST_ROOT/fail-config" ]; then case "$*" in *screens.conf*) exit 1;; esac; fi\nexec /bin/mv "$@"\n')
        with Provider(self) as p:
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            token = self.token()
            (self.root / "fail-config").touch()
            failed = p.call("display_keep", screen="DP-3")
            self.assertTrue(failed["isError"], failed)
            self.assertEqual(failed["structuredContent"]["status"], "unconfirmed")
            self.assertEqual((self.conf(), self.token()), (first, token))
            (self.root / "fail-config").unlink()
            self.tried(p, "display_keep", screen="DP-3")
            self.assertIn('transform normal', self.conf())
            self.assertIn('position 1920 0', self.conf())
            self.assertFalse(self.state())

    def test_failed_timer_recovery_remains_available_after_reconnecting(self):
        with Provider(self) as p:
            self.tried(p, "display_scale", screen="HDMI-A-1", scale="1.5")
        token = self.token()
        (self.root / "refuse").touch()
        self.shell("desktop", "--trial", token, "0")
        self.assertEqual(self.token(), token)
        with Provider(self) as p:
            row = next(r for r in p.rows()["rows"] if r["id"] == "display:trial")
            back = row["tool"]
            self.assertEqual(back["arguments"], {"screen":"HDMI-A-1", "trial":token})
            (self.root / "refuse").unlink()
            self.tried(p, back["name"], **back["arguments"])
            self.assertEqual(self.out("HDMI-A-1")["scale"], 1)
            self.assertFalse(self.state())
            self.assertFalse(any(r["id"] == "display:trial" for r in p.rows()["rows"]))

    def test_external_trial_conflict_preserves_state_and_allows_later_changes(self):
        with Provider(self) as p:
            self.tried(p, "display_scale", screen="HDMI-A-1", scale="1.5")
            outputs = json.loads((self.root / "outputs").read_text())
            outputs[1]["scale"] = 1.75
            (self.root / "outputs").write_text(json.dumps(outputs))
            failed = p.call("display_back", screen="HDMI-A-1")
            self.assertTrue(failed["isError"], failed)
            self.assertEqual(failed["structuredContent"]["status"], "unconfirmed")
            self.assertEqual(self.out("HDMI-A-1")["scale"], 1.75)
            self.assertFalse(self.state())
        records = [json.loads(path.read_text()) for path in (self.root / "state/spark-shell/operations").glob("*.json")]
        self.assertTrue(any(record["status"] == "unconfirmed" and "trial" in record["before"] for record in records))
        with Provider(self, authorized=False) as p:
            self.tried(p, "display_position", screen="HDMI-A-1", x=1300, y=0)

    def test_another_client_changes_at_once_and_never_keeps(self):
        for client in ("spark", "", "spark-dialog"):
            self.screens.unlink(missing_ok=True)
            self.put(screen("DP-3", "Example", "MB16FC", "1"))
            with Provider(self, client=client, authorized=False) as p:
                got = self.tried(p, "display_scale", screen="DP-3", scale="1.5")
                self.assertEqual(("trial" in got, got["undo"]["name"], got["receipt"], self.state()), (False, "display_restore", "DP-3 scale 1.5", []))
                self.assertIn("scale 1.5\n", self.conf())
                got = p.call("display_keep", screen="DP-3")
                self.assertIn("error", got)
                names = [t["name"] for t in p.ask("tools/list")["result"]["tools"]]
                self.assertNotIn("display_keep", names)
        for verb in ("keep", "back"):
            done = self.shell("bar", "panel", "display", verb, "DP-3")
            self.assertEqual(done.returncode, 1, done.stdout)
        with Provider(self) as p:
            self.tried(p, "display_scale", screen="DP-3", scale="2")
            for verb in ("keep", "back"):
                self.assertEqual(self.shell("bar", "panel", "display", verb, "DP-3").returncode, 1, "a plan from the prompt never answers for the person")
            self.assertEqual(len(self.state()), 1)
            self.tried(p, "display_back", screen="DP-3")

    def test_a_refused_change_leaves_no_trial_and_no_runtime_folder_tries_none(self):
        (self.root / "refuse").touch()
        with Provider(self) as p:
            got = p.call("display_scale", screen="DP-3", scale="1.5")
            self.assertEqual((got["isError"], self.state(), self.conf()), (True, [], ""), got)
            (self.root / "refuse").unlink()
            for tool, arguments in (("display_mode", {"mode": "800x600"}), ("display_mode", {"mode": "1x1"}), ("display_transform", {"transform": "flipped"}), ("display_scale", {"scale": "0"})):
                got = p.call(tool, screen="DP-3", **arguments)
                self.assertTrue("error" in got or got["isError"], got)
            got = p.call("display_scale", screen="DP-9", scale="2")
            self.assertTrue(got["isError"])
        self.assertEqual((self.state(), self.conf()), ([], ""))
        before = self.live()
        self.env["XDG_RUNTIME_DIR"], self.env["TMPDIR"] = "", str(self.root / "none")   # no folder to adopt either
        (self.root / "none").mkdir()
        with Provider(self) as p:
            got = p.call("display_scale", screen="DP-3", scale="1.5")
        self.assertTrue(got["isError"] and "XDG_RUNTIME_DIR" in got["content"][0]["text"], got)
        self.assertEqual((self.live(), self.conf()), (before, ""))

    def test_calls_at_once_leave_one_trial_whole(self):
        with Provider(self) as a, Provider(self) as b, Provider(self) as c:
            wants = ((a, "HDMI-A-1", "1.25"), (b, "HDMI-A-1", "1.5"), (c, "DP-3", "2"))
            threads = [threading.Thread(target=lambda w=w: w[0].call("display_scale", screen=w[1], scale=w[2])) for w in wants]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual((len(self.state()), [f for f in (self.run / "spark-shell").iterdir() if f.name.endswith(".lock")]), (1, []))
            self.assertTrue(self.until(lambda: len(self.timers()) <= 1, 5), self.timers())
            lines = self.conf().splitlines()
            self.assertTrue(all(line.startswith("# rendered") or line in {'output "Example T24i-30 2" scale 1.25', 'output "Example T24i-30 2" scale 1.5', 'output "Example MB16FC 1" scale 2'} for line in lines), lines)
            answers = [[p.call("display_keep", screen=name)["isError"] for p in (a, b)] for name in ("HDMI-A-1", "DP-3")]
            self.assertEqual(sorted(map(sorted, answers)), [[False, True], [True, True]], "one answer ends it")
        self.assertEqual(self.state(), [])
        for o in ("HDMI-A-1", "DP-3"):
            scale, ref = self.out(o)["scale"], "Example " + {"HDMI-A-1": "T24i-30 2", "DP-3": "MB16FC 1"}[o]
            if scale != 1:
                self.assertIn('output "%s" scale %g\n' % (ref, scale), self.conf(), "the kept trial is written")
        self.env["SPARK_SHELL_TRIAL_SECONDS"] = "1"
        for wait in (0.75, 0.9, 1.0, 1.1):   # an answer as the time runs out: kept whole, or back whole
            with Provider(self) as p:
                scale = self.out("DP-3")["scale"]
                config_before = self.conf()
                new = 1.5 if scale != 1.5 else 1.25
                self.tried(p, "display_scale", screen="DP-3", scale=str(new))
                time.sleep(wait)
                kept = not p.call("display_keep", screen="DP-3")["isError"]
                self.assertTrue(self.until(lambda: self.state() == []))
                self.assertEqual(self.out("DP-3")["scale"], new if kept else scale)
                if kept:
                    self.assertIn('output "Example MB16FC 1" scale %g\n' % new, self.conf())
                else:
                    self.assertEqual(self.conf(), config_before)

    def test_the_timer_acts_on_its_own_trial_and_a_provider_needs_jq(self):
        before = self.live()
        with Provider(self) as p:
            self.tried(p, "display_transform", screen="DP-3", transform="normal")
            for words in (("0000000000000000", "0"), ("", "0"), ("zz", "0"), ("$(id)", "0")):
                self.shell("desktop", "--trial", *words)
            self.assertEqual((self.live()["DP-3"][2], len(self.state())), ("normal", 1), "another trial's timer finds nothing")
            self.shell("desktop", "--trial", self.token(), "0")
        self.assertEqual((self.live(), self.state(), self.conf()), (before, [], ""), "the turn back, the neighbor with it")
        farm = self.root / "farm"
        farm.mkdir()
        for folder in self.env["PATH"].split(os.pathsep):
            for tool in Path(folder).iterdir() if Path(folder).is_dir() else ():
                if tool.name != "jq" and not (farm / tool.name).exists() and os.access(tool, os.X_OK):
                    (farm / tool.name).symlink_to(tool)
        done = subprocess.run(["sh", str(REPO / "spark-shell"), "provide", "display"], env={**self.env, "PATH": str(farm)}, input="", capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout), (1, ""), "no jq, no provider")

    # --- touchscreens and pens
    TOUCH = "1267:12345:ELAN_Touchscreen"

    def inputs(self, *devices):   # sway's inputs: (identifier, name, type)
        (self.root / "inputs").write_text(json.dumps([{"identifier": i, "name": n, "type": t} for i, n, t in devices]))

    BUSES = {   # where a device hangs in the fixture /sys: each folder above it that has a subsystem, and that subsystem
        "i2c": ("devices/pci0000:00/0000:00:15.0", "bus/pci", "i2c_designware.0", "bus/platform", "i2c-0/i2c-ELAN0001:00", "bus/i2c"),
        "usb": ("devices/pci0000:00/0000:00:14.0", "bus/pci", "usb1/1-2", "bus/usb"),
        "bluetooth": ("devices/platform/serial8250", "bus/platform", "tty/ttyS1/hci0", "class/bluetooth")}

    def sysfs(self, n, name, vendor, product, bus, bustype="0018"):   # an input device in the fixture /sys
        top, at, chain = self.root / "sys", self.root / "sys", self.BUSES[bus]
        for folder, subsystem in zip(chain[::2], chain[1::2]):
            at = at / folder
            at.mkdir(parents=True, exist_ok=True)
            (top / subsystem).mkdir(parents=True, exist_ok=True)
            if not (at / "subsystem").is_symlink():
                (at / "subsystem").symlink_to(os.path.relpath(top / subsystem, at))
        dev = at / ("dev%d/input" % n) / ("input%d" % n)
        (dev / "id").mkdir(parents=True)
        (dev / "name").write_text(name + "\n")
        (dev / "id/vendor").write_text(vendor + "\n")
        (dev / "id/product").write_text(product + "\n")
        (dev / "id/bustype").write_text(bustype + "\n")
        (top / "class/input").mkdir(parents=True, exist_ok=True)
        (top / "class/input" / ("input%d" % n)).symlink_to(os.path.relpath(dev, top / "class/input"))

    def mapped(self):
        return [line for line in self.conf().splitlines() if line.startswith("input ")]

    def test_a_touchscreen_goes_on_a_screen_and_back_to_automatic(self):
        self.assertEqual(self.shell("desktop", "touch").stdout, "no touchscreen or pen here\n")
        self.inputs((self.TOUCH, "ELAN Touchscreen", "touch"), ("1:1:AT_keyboard", "AT keyboard", "keyboard"))
        self.assertEqual(self.shell("desktop", "touch").stdout, "ELAN Touchscreen  %s  automatic: all the screens\n" % self.TOUCH, "a keyboard is no touchscreen")
        done = self.shell("desktop", "touch", self.TOUCH, "dp-3")
        self.assertEqual((done.returncode, done.stdout), (0, "ELAN Touchscreen on DP-3\n"), done.stderr)
        self.assertEqual(self.calls(), ['input "%s" map_to_output "Example MB16FC 1"' % self.TOUCH], "by the screen's id, so it follows the screen to any port")
        self.assertEqual(self.mapped(), ['input "%s" map_to_output "Example MB16FC 1"' % self.TOUCH])
        self.assertEqual(self.shell("desktop", "touch").stdout, "ELAN Touchscreen  %s  on DP-3\n" % self.TOUCH)
        self.screens.write_text(self.conf() + 'output "Example T24i-30 2" scale 1.5\n')
        self.assertEqual(self.shell("desktop", "touch", "ELAN Touchscreen", "hdmi-a-1").returncode, 0, "by its name too, on the command line")
        self.assertEqual(self.conf().splitlines()[1:], ['input "%s" map_to_output "Example T24i-30 2"' % self.TOUCH, 'output "Example T24i-30 2" scale 1.5'],
                         "one line a device, in place of the one before")
        self.put(screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000)), screen("HDMI-A-1", "Example", "T24i-30", "2", on=False))
        self.assertEqual(self.shell("desktop", "touch").stdout, "ELAN Touchscreen  %s  on HDMI-A-1, which is off: no touch till it is on\n" % self.TOUCH)
        self.put(screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000)))
        self.assertEqual(self.shell("desktop", "touch").stdout, "ELAN Touchscreen  %s  on Example T24i-30 2, unplugged: off till it is back\n" % self.TOUCH)
        done = self.shell("desktop", "touch", self.TOUCH, "auto")
        self.assertEqual((done.returncode, done.stdout), (0, "ELAN Touchscreen automatic\n"), done.stderr)
        self.assertEqual(self.calls()[-1], 'input "%s" map_to_output "*"' % self.TOUCH, "sway's own choice for one not built in: all the screens")
        self.assertEqual(self.mapped(), [])
        self.screens.write_text('input %s map_to_output dp-3\ninput type:touch events enabled\n' % self.TOUCH)
        self.assertEqual(self.shell("desktop", "touch").stdout, "ELAN Touchscreen  %s  on DP-3\n" % self.TOUCH, "a line by hand, bare and in any case, read as sway reads it")
        self.shell("desktop", "touch", self.TOUCH, "auto")
        self.assertEqual(self.conf().splitlines()[1:], ["input type:touch events enabled"], "automatic takes it off; no other input line")

    def test_a_built_in_touchscreen_is_on_the_built_in_screen(self):
        self.put(screen("eDP-1", "BOE", "0x0BCA", "Unknown"), screen("HDMI-A-1", "Example", "T24i-30", "2", x=1920))
        self.sysfs(5, "ELAN Touchscreen ", "04f3", "3039", "i2c")
        self.sysfs(9, "Wacom One Pen", "056a", "03a6", "usb", "0003")
        self.sysfs(12, "Slim Pen", "045e", "0c1a", "bluetooth", "0005")
        self.inputs(("1267:12345:ELAN_Touchscreen", "ELAN Touchscreen", "touch"), ("1386:934:Wacom_One_Pen", "Wacom One Pen", "tablet_tool"),
                    ("1118:3098:Slim_Pen", "Slim Pen", "tablet_tool"))
        self.assertEqual(self.shell("desktop", "touch").stdout, "Slim Pen  1118:3098:Slim_Pen  automatic: all the screens\n"
                         "ELAN Touchscreen  1267:12345:ELAN_Touchscreen  automatic: eDP-1\nWacom One Pen  1386:934:Wacom_One_Pen  automatic: all the screens\n",
                         "on i2c behind a platform device, as sway tells built in; USB is not, nor Bluetooth, which udev gives no path")
        hci = self.root / "sys/devices/platform/serial8250/tty/ttyS1/hci0"
        (hci / "subsystem").unlink()
        self.assertIn("Slim_Pen  automatic: all the screens\n", self.shell("desktop", "touch").stdout, "its bus type alone says Bluetooth")
        (hci / "dev12/input/input12/id/bustype").write_text("0018\n")
        self.assertIn("Slim_Pen  automatic: eDP-1\n", self.shell("desktop", "touch").stdout, "with neither, a platform parent is built in")
        (hci / "subsystem").symlink_to(os.path.relpath(self.root / "sys/class/bluetooth", hci))
        self.assertIn("Slim_Pen  automatic: all the screens\n", self.shell("desktop", "touch").stdout, "a Bluetooth parent alone says it too")
        self.shell("desktop", "touch", "1267:12345:ELAN_Touchscreen", "auto")
        self.assertEqual(self.calls()[-1], 'input "1267:12345:ELAN_Touchscreen" map_to_output "eDP-1"')
        self.put(screen("eDP-1", "BOE", "0x0BCA", "Unknown", on=False), screen("HDMI-A-1", "Example", "T24i-30", "2"))
        self.assertIn("ELAN_Touchscreen  automatic: all the screens\n", self.shell("desktop", "touch").stdout, "its screen off: sway spans them all")

    def test_a_touch_change_is_refused_whole(self):
        self.put(screen("DP-3", "Example", "MB16FC", "1"), screen("HDMI-A-1", "Example", "T24i-30", "2", x=1920), screen("DP-1", "Example", "Off", "3", on=False))
        self.inputs(("1:2:Twin", "Twin", "touch"), ("1:2:Twin", "Twin", "touch"), ("3:4:Pen", "Pen", "tablet_tool"), ("5:6:Pen", "Pen", "tablet_tool"),
                    ('7:8:Bad"_;exec_x', 'Bad"', "touch"), ("9:9:Pad", "Pad", "touch"))
        for args, said in ((("1:2:Twin", "dp-3"), "share the id"), (("Pen", "dp-3"), "two devices are called Pen"), (("7:8:Bad\"_;exec_x", "dp-3"), "cannot be told"),
                           (("9:9:Nope", "dp-3"), "no touchscreen or pen"), (("9:9:Pad", "dp-1"), "is off"), (("9:9:Pad", "nowhere"), "no screen named"),
                           (("9:9:Pad",), "takes a device and a screen")):
            done = self.shell("desktop", "touch", *args)
            self.assertNotEqual(done.returncode, 0, args)
            self.assertIn(said, done.stderr + done.stdout, args)
        self.assertIn("no screen named nowhere", self.shell("desktop", "screen", "nowhere", "scale", "2").stdout, "said, not a silent exit")
        (self.root / "refuse").touch()
        self.assertNotEqual(self.shell("desktop", "touch", "9:9:Pad", "dp-3").returncode, 0)
        self.assertEqual([c for c in self.calls() if c.startswith("input ")], ['input "9:9:Pad" map_to_output "Example MB16FC 1"'], "only the one sway refused was sent")
        self.assertEqual(self.mapped(), [], "nothing written when sway refuses")

    def test_the_page_has_a_row_a_touchscreen_its_screen_a_step(self):
        self.inputs((self.TOUCH, "ELAN Touchscreen", "touch"), ("1:2:Twin", "Twin", "touch"), ("1:2:Twin", "Twin", "touch"), ("9:9:Pad", "Pad", "touch"))
        with Provider(self) as p:
            rows = p.rows()
            self.steps(rows)
            touch = [r for r in rows["rows"] if r["group"] == "touch"]
            self.assertEqual([r["id"] for r in touch], ["display:touch:1267:12345:ELAN_Touchscreen", "display:touch:1:2:Twin", "display:touch:9:9:Pad"])
            step = touch[0]["step"]
            self.assertEqual(([v["shown"] for v in step["values"]], [v["sent"] for v in step["values"]], step["at"]),
                             (["all screens", "MB16FC", "T24i-30"], ["auto", "DP-3", "HDMI-A-1"], 0))
            self.assertEqual((step["set"], step["key"]), ({"name": "display_touch", "arguments": {"device": self.TOUCH}}, "screen"))
            self.assertEqual((touch[1].get("step"), touch[1]["columns"], touch[1].get("muted")), (None, ["two share its id"], True), "no step for a twin")
            got = self.tried(p, "display_touch", device=self.TOUCH, screen="DP-3")
            self.assertEqual((got["receipt"], got["undo"]), ("ELAN Touchscreen on DP-3", {"name": "display_touch", "arguments": {"device": self.TOUCH, "screen": "auto"}}))
            row = next(r for r in p.rows()["rows"] if r["id"] == "display:touch:" + self.TOUCH)
            self.assertEqual(row["step"]["at"], 1)
            got = self.tried(p, "display_touch", device=self.TOUCH, screen="HDMI-A-1")
            self.assertEqual(got["undo"]["name"], "display_restore", "from a screen, a receipt that names it")
            self.tried(p, got["undo"]["name"], **got["undo"]["arguments"])
            self.assertEqual(self.mapped(), ['input "%s" map_to_output "Example MB16FC 1"' % self.TOUCH], "the undo puts it on the screen before")
            undo = self.tried(p, "display_touch", device=self.TOUCH, screen="HDMI-A-1")["undo"]
            self.put(screen("DP-3", "Example", "Other", "9", size=(1920, 1200, 60000), transform="90"),
                     screen("HDMI-A-1", "Example", "T24i-30", "2", x=1200, more=((1280, 720, 60000), (1920, 1080, 59940), (2560, 1440, 59951))))
            self.assertTrue(p.call(undo["name"], **undo["arguments"]).get("isError", True), "another monitor on that port: no undo onto it")
            self.assertEqual(self.mapped(), ['input "%s" map_to_output "Example T24i-30 2"' % self.TOUCH])
            self.put(screen("DP-3", "Example", "MB16FC", "1", size=(1920, 1200, 60000), transform="90"),
                     screen("HDMI-A-1", "Example", "T24i-30", "2", x=1200, more=((1280, 720, 60000), (1920, 1080, 59940), (2560, 1440, 59951))))
            self.tried(p, "display_touch", device=self.TOUCH, screen="DP-3")
            before = self.calls()
            for device, where in ((self.TOUCH, "DP-9"), (self.TOUCH, "DP-3;exec x"), ("1:2:Twin", "DP-3"), ('7:8:a"b', "DP-3"), ("9:9:Nope", "DP-3"), (self.TOUCH + " x", "DP-3"),
                                  ("ELAN Touchscreen", "DP-3"), ("Pad", "DP-3")):   # by its id alone: a name is the device's own words
                self.assertTrue(p.call("display_touch", device=device, screen=where).get("isError", True), (device, where))
            self.assertEqual(self.calls(), before)
            self.put(screen("HDMI-A-1", "Example", "T24i-30", "2"))
            row = next(r for r in p.rows()["rows"] if r["id"] == "display:touch:" + self.TOUCH)
            self.assertEqual((row["columns"], [m["arguments"]["screen"] for m in row["more"]]), (["its screen is off or unplugged"], ["auto", "HDMI-A-1"]))
            self.put(screen("DP-3", "Example", "MB16FC", "1", on=False), screen("HDMI-A-1", "Example", "T24i-30", "2"))
            self.assertNotIn("undo", self.tried(p, "display_touch", device=self.TOUCH, screen="HDMI-A-1"), "no way back to a screen that is off")

    def test_a_laptops_touch_step_has_labels_the_dialog_takes(self):
        self.put(screen("eDP-1", "BOE", "0x0BCA", "Unknown"), screen("DP-1", "Example", "VX2758-2KP-MHD", "1", x=1920))
        self.inputs((self.TOUCH, "ELAN Touchscreen", "touch"))
        before = HEAD + 'output "Example VX2758-2KP-MHD 1" scale 1.5\n'
        self.screens.write_text(before)
        with Provider(self) as p:
            rows = p.rows()
            self.steps(rows)
            step = next(r for r in rows["rows"] if r["id"] == "display:touch:" + self.TOUCH)["step"]
            self.assertEqual([(v["shown"], v["sent"]) for v in step["values"]], [("all screens", "auto"), ("eDP-1", "eDP-1"), ("DP-1", "DP-1")],
                             "a name over 12 bytes goes by its port")
            undo = self.tried(p, "display_touch", device=self.TOUCH, screen="eDP-1")["undo"]
            self.tried(p, undo["name"], **undo["arguments"])
            self.assertEqual(self.conf(), before, "a change and its undo leave the file as it was")
            self.assertIn("trial", self.tried(p, "display_scale", screen="DP-1", scale="2"))
            got = p.call("display_touch", device=self.TOUCH, screen="DP-1")
            self.assertTrue(got.get("isError", True) and "trial is pending" in json.dumps(got), got)
            self.tried(p, "display_back", screen="DP-1")

    def test_the_terminal_panel_says_each_touchscreen_and_undo_puts_it_back(self):
        self.inputs((self.TOUCH, "ELAN Touchscreen", "touch"))
        self.assertIn("touch ELAN Touchscreen · automatic: all the screens\tdisplay show\n", self.shell("panel", "display").stdout)
        self.assertEqual(self.shell("panel", "display", "touch", self.TOUCH + " screen=DP-3").stdout, "ELAN Touchscreen on DP-3\n")
        self.assertIn("touch ELAN Touchscreen · on DP-3\tdisplay show\n", self.shell("panel", "display").stdout)
        self.assertEqual(self.shell("panel", "undo", "all").stdout, "✓ ELAN Touchscreen automatic\n")
        self.assertEqual(self.mapped(), [])

    def test_a_touch_line_reaches_the_login_screen_and_no_other_input_line_does(self):
        login = self.root / "native/etc/spark-shell/login"
        login.mkdir(parents=True)
        (login / "sway.conf").write_text("# a login screen\n")
        with (self.config / "config").open("a") as f:
            f.write("LOGIN=yes\n")
        self.screens.write_text('input "1:1:AT_keyboard" xkb_options ctrl:nocaps\ninput type:touch events disabled\n')
        self.inputs((self.TOUCH, "ELAN Touchscreen", "touch"))
        done = self.shell("desktop", "touch", self.TOUCH, "dp-3")
        self.assertEqual(done.returncode, 0, done.stderr)
        copy = (login / "screens.conf").read_text()
        self.assertIn('input "%s" map_to_output "Example MB16FC 1"\n' % self.TOUCH, copy)
        self.assertNotIn("xkb_options", copy)
        self.assertNotIn("events disabled", copy)
        self.assertIn("input type:touch events disabled\n", self.conf(), "a line by hand stays in the desktop's own file")

    # --- what a monitor says of itself
    def test_a_monitors_own_words_never_reach_the_config_or_the_shell(self):
        crafted = ['a"b', "$(touch /tmp/no)", "`id`", "a;exec x", "a\nexec x", "a\\", "a'b", "a|b", "a#b", "a&b", "a>b", "a\tb", "a[b]", "a*b", "a{b}", "écran", "x" * 121, "a\x01b"]
        for n, word in enumerate(crafted):
            first, second = screen("DP-1", "Example", "One", "1"), screen("DP-2", "Example", "Two", "2", x=1920)
            first[("make", "model", "serial")[n % 3]] = word
            self.put(first, second)
            self.screens.unlink(missing_ok=True)
            (self.root / "calls").unlink(missing_ok=True)
            for args in (("scale", "1.5"), ("left-of", "dp-2"), ("main",)):
                done = self.shell("desktop", "screen", "dp-1", *args)
                self.assertEqual(done.returncode, 0, (word, args, done.stdout))
            self.shell("desktop", "screen", "dp-2", "right-of", "dp-1")
            self.check_lines(word)
        for n, word in enumerate(crafted[:6]):   # and a trial's state, its way back and its lines
            first, second = screen("DP-1", "Example", "One", "1"), screen("DP-2", "Example", "Two", "2", x=1920)
            first[("serial", "make", "model")[n % 3]] = word
            self.put(first, second)
            self.screens.unlink(missing_ok=True)
            (self.root / "calls").unlink(missing_ok=True)
            with Provider(self) as p:
                self.tried(p, "display_transform", screen="DP-1", transform="180")
                self.assertNotIn(word, next((self.run / "spark-shell").glob("trial.*")).read_text())
                self.tried(p, "display_keep", screen="DP-1")
                self.tried(p, "display_transform", screen="DP-1", transform="normal")
                self.tried(p, "display_back", screen="DP-1")
                json.dumps(p.rows())
            self.check_lines(word)
            self.assertIn('output "DP-1" transform 180\n', self.conf())

    def check_lines(self, word):
        for line in self.conf(layouts=True).splitlines():
            self.assertRegex(line, r'^(# rendered by .*|# the main screen .*|output "(DP-1|Example Two 2)" [a-z0-9 .-]+'
                                   r'|# layout [0-9]+ "(DP-1|Example Two 2)" -?[0-9]+ -?[0-9]+|workspace 1 output "DP-1"|exec swaymsg focus output \'"DP-1"\')$', repr(word))
        for call in self.calls():
            self.assertRegex(call, r'^(output "?(DP-1|Example Two 2)"? [a-z0-9 .-]+|workspace 1 output "DP-1")$', repr(word))

    def test_a_line_by_a_refused_id_from_before_gives_way_to_the_ports(self):
        self.put(screen("DP-1", "Example", "One", "#A&1"), screen("DP-2", "Example", "Two", "2", x=1920))
        self.screens.write_text('output "Example One #A&1" scale 1.5\noutput "Example One #A&1" transform 90\noutput "Example One #A&1" position 5 0\n'
                                '# beside "Example One #A&1" left-of "Example Two 2"\noutput "Example Two 2" scale 1.5\n')
        self.shell("desktop", "screen", "dp-1", "scale", "2")
        self.assertEqual(self.conf().splitlines()[1:], ['output "Example One #A&1" transform 90', 'output "Example Two 2" scale 1.5', 'output "DP-1" scale 2',
                                                        'output "DP-1" position 0 0', 'output "Example Two 2" position 960 0'], "its place by its port; the old one and the beside line gone")

    def test_a_plain_id_is_written_and_two_screens_that_share_one_go_by_their_ports(self):
        good = ("Lenovo Group Limited", "T24i-30 (rev. 1.2) a/b, c+d: e_f", "V30-A1")
        self.put(screen("DP-1", *good))
        self.shell("desktop", "screen", "dp-1", "scale", "1.5")
        self.assertIn('output "%s" scale 1.5\n' % " ".join(good), self.conf())
        self.put(screen("DP-1", *good), screen("DP-2", *good, x=1920))
        self.shell("desktop", "screen", "dp-1", "scale", "2")
        self.assertIn('output "DP-1" scale 2\n', self.conf())
        self.put(screen("DP-1", "Example", "DP-2 stand-in", "1"), screen("DP-2", "Example", "Two", "2", x=1920))
        self.shell("desktop", "screen", "dp-2", "scale", "3")
        self.assertIn('output "Example Two 2" scale 3\n', self.conf(), "a port's own name before another screen's words")


if __name__ == "__main__":
    unittest.main()
