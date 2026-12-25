#!/usr/bin/env python3
"""The sound section against a stand-in PipeWire that keeps its cards and nodes: the outputs and inputs a card offers
through its other profiles and ports, picked and taken back with the card's profile, the names that tell them apart, a
level another mixer set above 100, Dummy Output, and the page's own steps. The HDMI card is the box's own, as pw-dump
read it (2026-12-04)."""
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
from mcp_client import Consent, PROTECTED, Provider as Session, walk_controls  # noqa: E402

# wpctl, pw-dump and pw-cli in one: the state is a file, a profile set makes its nodes (after LAG dumps), the default
# follows the node last set by name as WirePlumber's does, every change is logged and every dump counted
PIPEWIRE = r'''import json, os, re, sys
from pathlib import Path
root = Path(os.environ["SOUND_TEST_ROOT"]); st = json.loads((root / "pipewire.json").read_text())
tool, a = Path(sys.argv[0]).name, sys.argv[1:]
def save():
    (root / "pipewire.new").write_text(json.dumps(st)); (root / "pipewire.new").replace(root / "pipewire.json")
def log(*words):
    with (root / "calls").open("a") as f: f.write(" ".join([tool, *words]) + "\n")
def group(cls): return "Audio/Sink" if cls == "Audio/Sink" else "Audio/Source"
def node(ref):
    if ref in ("@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"):
        ref = str(st["default"].get("Audio/Sink" if "SINK" in ref else "Audio/Source"))
    return st["nodes"].get(ref)
def make(dev, profile):
    d = st["devices"][dev]
    for cd, name, desc, cls in d["makes"].get(str(profile), []):
        st["next"] += 1
        st["nodes"][str(st["next"])] = {"serial": st["next"] + 1000, "class": cls, "name": name, "desc": desc, "device": int(dev), "card": cd, "vol": 0.4, "mute": False}
        r = next(r for r in d["routes"] if profile in r["profiles"] and r["devices"][r["profiles"].index(profile)] == cd)
        d["set"] = [s for s in d["set"] if s["device"] != cd] + [{"index": r["index"], "device": cd}]
def settle():
    if st.get("pending") and st["lag"] <= 0:
        make(*st.pop("pending"))
    for g in ("Audio/Sink", "Audio/Source"):   # the node set by name when it is there, else WirePlumber's own pick
        named = [int(i) for i, n in st["nodes"].items() if group(n["class"]) == g and n["name"] == st["configured"].get(g)]
        if named: st["default"][g] = named[0]
        elif str(st["default"].get(g)) not in st["nodes"]:
            left = sorted((int(i) for i, n in st["nodes"].items() if group(n["class"]) == g), reverse=True)
            st["default"][g] = left[0] if left else None
if tool == "pw-dump":
    with (root / "dumps").open("a") as f: f.write("dump\n")
    st["lag"] = st.get("lag", 0) - 1; settle(); save()
    out = []
    for i, d in st["devices"].items():
        out.append({"id": int(i), "type": "PipeWire:Interface:Device", "info": {"props": {"media.class": "Audio/Device", "device.api": d.get("api", "alsa"), "device.description": d["desc"], "object.serial": d["serial"]},
                    "params": {"EnumProfile": [{"index": p[0], "name": p[1], "available": p[2], "priority": p[3], "description": p[1]} for p in d["profiles"]],
                               "Profile": [{"index": d["profile"]}], "EnumRoute": d["routes"], "Route": d["set"]}}})
    for i, n in st["nodes"].items():
        props = {"media.class": n["class"], "node.name": n["name"], "node.description": n["desc"], "object.serial": n["serial"]}
        if "device" in n: props.update({"device.id": n["device"], "card.profile.device": n["card"]})
        out.append({"id": int(i), "type": "PipeWire:Interface:Node", "info": {"props": props, "state": "suspended"}})
    print(json.dumps(out))
elif tool == "pw-cli" and a[:1] == ["set-param"]:
    log(*a)
    if (root / "refuse").exists(): sys.exit(1)
    dev, what, spec = a[1], a[2], a[3]
    index = int(re.search(r"index: *(\d+)", spec)[1])
    d = st["devices"][dev]
    if what == "Profile":
        d["profile"] = index
        st["nodes"] = {i: n for i, n in st["nodes"].items() if n.get("device") != int(dev)}
        d["set"] = []
        if (root / "never").exists() and (root / "never").read_text() == str(index): pass
        elif st.get("lag", 0) > 0: st["pending"] = [dev, index]
        else: make(dev, index)
        settle()
    elif (root / "override").exists(): (root / "override").unlink()   # WirePlumber put back the port it kept
    else:
        cd = int(re.search(r"device: *(\d+)", spec)[1])
        d["set"] = [s for s in d["set"] if s["device"] != cd] + [{"index": index, "device": cd}]
    save()
elif tool == "wpctl" and a[:1] == ["status"]:
    print("PipeWire 'pipewire-0' [1.6.12]\n\nAudio\n ├─ Devices:\n │  ")
    for title, classes in (("Sinks", ("Audio/Sink",)), ("Sources", ("Audio/Source", "Audio/Source/Virtual"))):
        print(" ├─ %s:" % title)
        for i, n in sorted(st["nodes"].items(), key=lambda x: int(x[0])):
            if n["class"] in classes:
                star = "*" if st["default"].get(group(n["class"])) == int(i) else " "
                print(" │  %s %4s. %-40s [vol: %.2f%s]" % (star, i, n["desc"], n["vol"], " MUTED" if n["mute"] else ""))
        print(" │  ")
    print(" └─ Streams:\n")
elif tool == "wpctl" and a[:1] == ["get-volume"]:
    n = node(a[1])
    if not n: sys.exit(1)
    print("Volume: %.2f%s" % (n["vol"], " [MUTED]" if n["mute"] else ""))
elif tool == "wpctl" and a[:1] == ["inspect"]:
    n = node(a[1])
    if not n: sys.exit(1)
    print('id %s, type PipeWire:Interface:Node\n  * object.serial = "%d"' % (a[1], n["serial"]))
elif tool == "wpctl" and a[:1] in (["set-volume"], ["set-mute"], ["set-default"]):
    log(*a)
    words = a[1:]
    limit = None
    if words[:1] == ["-l"]: limit, words = float(words[1]), words[2:]
    n = node(words[0])
    if not n: sys.exit(1)
    if a[0] == "set-volume":
        m = re.fullmatch(r"(\d+)%([+-]?)", words[1])
        v = int(m[1]) / 100
        v = n["vol"] + v if m[2] == "+" else n["vol"] - v if m[2] == "-" else v
        n["vol"] = round(min(v, limit) if limit is not None else v, 2)
    elif a[0] == "set-mute":
        n["mute"] = (not n["mute"]) if words[1] == "toggle" else words[1] == "1"
    else:
        st["default"][group(n["class"])] = int(words[0]); st["configured"][group(n["class"])] = n["name"]
    save()
else:
    sys.exit(1)
'''


def hdmi_card():   # the box's HD-Audio Generic: four HDMI ports, the third unplugged, one profile at a time
    def port(index, desc, profiles, devices, screen=None):
        info = [4, "port.type", "hdmi", "card.profile.port", str(index)] + (["device.product.name", screen] if screen else [])
        info[0] = (len(info) - 1) // 2
        return {"index": index, "name": "hdmi-output-%d" % index, "description": desc, "direction": "Output", "priority": 5900,
                "available": "yes" if screen else "no", "info": info, "profiles": profiles, "devices": devices}
    return {"desc": "HD-Audio Generic", "serial": 50, "profile": 1,
            "profiles": [[0, "off", "yes", 0], [1, "output:hdmi-stereo", "yes", 5900], [2, "output:hdmi-stereo-extra1", "yes", 5700],
                         [3, "output:hdmi-stereo-extra2", "no", 5700], [4, "output:hdmi-stereo-extra3", "yes", 5700], [7, "pro-audio", "unknown", 1]],
            "routes": [port(0, "HDMI / DisplayPort", [1], [4], "T24i-30"), port(1, "HDMI / DisplayPort 2", [2], [5], "T24i-30"),
                       port(2, "HDMI / DisplayPort 3", [3], [6]), port(3, "HDMI / DisplayPort 4", [4], [9], "MB16FC")],
            "set": [{"index": 0, "device": 4}],
            "makes": {"1": [[4, "alsa_output.hdmi-stereo", "HD-Audio Generic Digital Stereo (HDMI) [T24i-30]", "Audio/Sink"]],
                      "2": [[5, "alsa_output.hdmi-stereo-extra1", "HD-Audio Generic Digital Stereo (HDMI 2) [T24i-30]", "Audio/Sink"]],
                      "4": [[9, "alsa_output.hdmi-stereo-extra3", "HD-Audio Generic Digital Stereo (HDMI 4) [MB16FC]", "Audio/Sink"]]}}


def headset():   # a Bluetooth headset: its mic is in the call profile alone, which WirePlumber takes while a program records
    def port(index, name, desc, direction, profiles, devices):
        return {"index": index, "name": name, "description": desc, "direction": direction, "priority": 0, "available": "yes",
                "info": [0], "profiles": profiles, "devices": devices}
    return {"desc": "WH-1000XM4", "serial": 90, "profile": 1, "api": "bluez5",
            "profiles": [[0, "off", "yes", 0], [1, "a2dp-sink", "yes", 16], [2, "headset-head-unit", "yes", 1]],
            "routes": [port(0, "headphone-output", "Headphones", "Output", [1, 2], [0, 1]), port(1, "headset-input", "Headset Microphone", "Input", [2], [0])],
            "set": [{"index": 0, "device": 0}],
            "makes": {"1": [[0, "bluez_output.a2dp", "WH-1000XM4", "Audio/Sink"]],
                      "2": [[1, "bluez_output.hfp", "WH-1000XM4", "Audio/Sink"], [0, "bluez_input.hfp", "WH-1000XM4", "Audio/Source"]]}}


def analog_card():   # a laptop's own: its mic in the profile that also plays, the speakers in both
    def port(index, name, desc, direction, profiles, devices):
        return {"index": index, "name": name, "description": desc, "direction": direction, "priority": 100, "available": "yes",
                "info": [0], "profiles": profiles, "devices": devices}
    return {"desc": "Built-in Audio", "serial": 40, "profile": 1,
            "profiles": [[0, "off", "yes", 0], [1, "output:analog-stereo", "yes", 6500], [2, "output:analog-stereo+input:analog-stereo", "yes", 6565], [3, "pro-audio", "unknown", 1]],
            "routes": [port(0, "analog-output-speaker", "Speakers", "Output", [1, 2], [0, 0]), port(1, "analog-input-mic", "Microphone", "Input", [2], [1])],
            "set": [{"index": 0, "device": 0}],
            "makes": {"1": [[0, "alsa_output.analog-stereo", "Built-in Audio Analog Stereo", "Audio/Sink"]],
                      "2": [[0, "alsa_output.analog-stereo", "Built-in Audio Analog Stereo", "Audio/Sink"], [1, "alsa_input.analog-stereo", "Built-in Audio Analog Stereo", "Audio/Source"]]}}


class Provider:
    def __init__(self, test, section="out"):
        self.consent = Consent()
        self.p = self.consent.spawn([str(REPO / "spark-shell"), "provide", section], env=test.env, text=True,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = 0
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "spark-dialog", "version": "0"}})
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.flush()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.stdin.close()
        self.p.wait(timeout=30)
        self.p.stdout.close()
        self.consent.close()

    def ask(self, method, params=None):
        self.n += 1
        if method == "tools/call" and params.get("name") in PROTECTED:
            self.consent.approve(self.n, params["name"], params.get("arguments", {}))
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise AssertionError("the provider ended")
            if json.loads(line).get("id") == self.n:
                return json.loads(line)

    def call(self, tool, /, **arguments):
        got = self.ask("tools/call", {"name": tool, "arguments": arguments})
        return got.get("result", got)

    def rows(self, section):
        got = self.ask("resources/read", {"uri": "spark-shell://%s/rows" % section})
        return json.loads(got["result"]["contents"][0]["text"])["rows"]


class Sound(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="sound-test."))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.bins = self.root / "bin"
        self.bins.mkdir()
        (self.root / "config/spark-shell").mkdir(parents=True)
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        (self.root / "os-release").write_text("ID=fixture\n")
        (self.root / "proc").mkdir()   # no ALSA card of this machine's
        (self.root / "run").mkdir(mode=0o700)
        self.stub("uname", "#!/bin/sh\necho Linux\n")
        for name in ("wpctl", "pw-dump", "pw-cli"):
            self.stub(name, "#!" + sys.executable + "\n" + PIPEWIRE)
        for name in ("sudo", "doas", "pkill", "pactl", "amixer", "bluetoothctl", "playerctl", "swaymsg"):   # nothing of this machine's
            self.stub(name, "#!/bin/sh\nexit 1\n")
        self.env = {**os.environ, "PATH": str(self.bins) + ":" + os.environ["PATH"], "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
                    "XDG_DATA_HOME": str(self.root / "data"), "XDG_RUNTIME_DIR": str(self.root / "run"),
                    "SPARK_OS_RELEASE": str(self.root / "os-release"), "SPARK_SHELL_ROOT": str(self.root / "native"),
                    "SPARK_SHELL_SYS": str(self.root / "sys"), "SPARK_SHELL_PROC": str(self.root / "proc"),
                    "SPARK_SHELL_PTS_DIR": str(self.root / "pts"), "SOUND_TEST_ROOT": str(self.root)}
        for name in ("WAYLAND_DISPLAY", "SWAYSOCK", "I3SOCK", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "PIPEWIRE_REMOTE", "PULSE_SERVER"):
            self.env.pop(name, None)
        self.put({"47": hdmi_card()}, {
            "55": {"serial": 70, "class": "Audio/Sink", "name": "alsa_output.hdmi-stereo", "desc": "HD-Audio Generic Digital Stereo (HDMI) [T24i-30]",
                   "device": 47, "card": 4, "vol": 0.4, "mute": False},
            "60": {"serial": 80, "class": "Audio/Sink", "name": "desk-speakers", "desc": "Desk Speakers", "vol": 1.0, "mute": False},
            "61": {"serial": 81, "class": "Audio/Source/Virtual", "name": "desk-mic", "desc": "Desk Mic", "vol": 0.5, "mute": False}},
            sink=55, source=61)

    def stub(self, name, text):
        (self.bins / name).write_text(text)
        (self.bins / name).chmod(0o755)

    def put(self, devices, nodes, sink=None, source=None, lag=0):
        named = {g: nodes[str(i)]["name"] for g, i in (("Audio/Sink", sink), ("Audio/Source", source)) if i is not None}
        (self.root / "pipewire.json").write_text(json.dumps({"devices": devices, "nodes": nodes, "default": {"Audio/Sink": sink, "Audio/Source": source},
                                                             "configured": named, "next": 100, "lag": lag}))

    def state(self):
        return json.loads((self.root / "pipewire.json").read_text())

    def default(self, group="Audio/Sink"):
        st = self.state()
        n = st["nodes"].get(str(st["default"][group]))
        return n and n["name"]

    def calls(self):
        log = self.root / "calls"
        return log.read_text().splitlines() if log.exists() else []

    def shell(self, *words):
        return subprocess.run(["sh", str(REPO / "spark-shell"), *words], env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)

    def page(self, section="out"):
        done = self.shell("panel", section)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [line.split(None, 1)[0] + " " + line.split(None, 2)[2] if line[0] in "●○" else line for line in done.stdout.splitlines()]

    # --- a card's ports: every screen it plays through, each named by its screen and its port
    def test_a_card_offers_every_screen_it_plays_through(self):
        self.assertEqual(self.page(), [
            "out        T24i-30 (HDMI / DisplayPort) · 40%",
            "○ Desk Speakers\tout use id:60",
            "● T24i-30 (HDMI / DisplayPort)\tout show",
            "○ T24i-30 (HDMI / DisplayPort 2)\tout use route:47:1",
            "○ MB16FC (HDMI / DisplayPort 4)\tout use route:47:3",
            "  out        mute\tout mute",
            "  out        louder\tout adjust 5",
            "  out        quieter\tout adjust -5"], "the unplugged third port is no choice")

    def test_picking_a_port_another_profile_has_switches_the_card_and_undo_switches_back(self):
        done = self.shell("panel", "out", "use", "route:47:3")
        self.assertEqual((done.returncode, done.stdout), (0, "out MB16FC (HDMI / DisplayPort 4)\n"), done.stderr)
        self.assertIn("pw-cli set-param 47 Profile { index: 4, save: true }", self.calls())
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra3")
        self.assertEqual(self.page()[:5], ["out        MB16FC (HDMI / DisplayPort 4) · 40%", "○ Desk Speakers\tout use id:60", "○ T24i-30 (HDMI / DisplayPort)\tout use route:47:0",
                                           "○ T24i-30 (HDMI / DisplayPort 2)\tout use route:47:1", "● MB16FC (HDMI / DisplayPort 4)\tout show"], "the dot moves, no row does")
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.calls()[-2:], ["pw-cli set-param 47 Profile { index: 1, save: true }", "wpctl set-default 102"])
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo")

    def test_a_port_is_picked_by_its_screen_alone_where_one_port_has_it(self):
        self.assertEqual(self.shell("panel", "out", "use", "MB16FC").stdout, "out MB16FC (HDMI / DisplayPort 4)\n")
        done = self.shell("panel", "out", "use", "T24i-30")
        self.assertNotEqual(done.returncode, 0, "two ports have that screen's name")
        self.assertIn("select one unique audio device", done.stdout + done.stderr)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra3", "nothing changed")

    def test_a_profile_whose_nodes_come_late_is_waited_for(self):
        st = self.state()
        st["lag"] = 6
        (self.root / "pipewire.json").write_text(json.dumps(st))
        done = self.shell("panel", "out", "use", "route:47:1")
        self.assertEqual((done.returncode, done.stdout), (0, "out T24i-30 (HDMI / DisplayPort 2)\n"), done.stderr)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra1")

    def test_a_port_that_never_comes_says_so_and_its_card_goes_back(self):
        (self.root / "never").write_text("4")
        done = self.shell("panel", "out", "use", "route:47:3")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("MB16FC (HDMI / DisplayPort 4) did not come up; its card is back as it was", done.stdout + done.stderr)
        self.assertEqual(self.state()["devices"]["47"]["profile"], 1)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo", "the screen it played on plays again")

    def test_undo_puts_back_the_profile_a_pick_moved_the_card_off(self):
        self.assertEqual(self.shell("panel", "out", "use", "id:60").returncode, 0)
        self.assertEqual(self.shell("panel", "out", "use", "route:47:3").returncode, 0)
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.calls()[-2:], ["pw-cli set-param 47 Profile { index: 1, save: true }", "wpctl set-default 60"])
        self.assertEqual(self.default(), "desk-speakers")
        self.assertEqual(self.state()["devices"]["47"]["profile"], 1, "T24i-30's node is there again, for a program that plays to it")

    def test_undo_keeps_a_profile_picked_since_on_the_same_port(self):
        st = self.state()
        card = st["devices"]["47"]
        card["profiles"].append([5, "output:hdmi-surround-extra3", "yes", 5600])
        card["routes"][3]["profiles"], card["routes"][3]["devices"] = [4, 5], [9, 9]
        card["makes"]["5"] = [[9, "alsa_output.hdmi-surround-extra3", "HD-Audio Generic Surround (HDMI 4) [MB16FC]", "Audio/Sink"]]
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertEqual(self.shell("panel", "out", "use", "route:47:3").returncode, 0)
        subprocess.run([str(self.bins / "pw-cli"), "set-param", "47", "Profile", "{ index: 5, save: true }"], env=self.env, check=True)   # another mixer's pick
        done = self.shell("panel", "undo", "all")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("its card's profile changed; those changes are preserved", done.stdout + done.stderr)
        self.assertEqual(self.state()["devices"]["47"]["profile"], 5)

    def test_a_card_that_refuses_the_profile_changes_nothing_it_did_not_say(self):
        (self.root / "refuse").write_text("")
        done = self.shell("panel", "out", "use", "route:47:3")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("did not take", done.stdout + done.stderr)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo")

    def test_another_port_of_the_node_in_use_is_set_by_its_port(self):
        st = self.state()
        card = st["devices"]["47"]
        card["routes"].append({"index": 4, "name": "hdmi-output-0-b", "description": "HDMI / DisplayPort (second input)", "direction": "Output",
                               "priority": 0, "available": "yes", "info": [1, "device.product.name", "T24i-30"], "profiles": [1], "devices": [4]})
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertIn("○ T24i-30 (HDMI / DisplayPort (second input))\tout use route:47:4", self.page())
        done = self.shell("panel", "out", "use", "route:47:4")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("pw-cli set-param 47 Route { index: 4, device: 4, save: true }", self.calls())
        self.assertFalse(any("Profile" in c for c in self.calls()), "the profile in use has it")

    def test_a_port_wireplumber_puts_back_is_set_again(self):
        st = self.state()
        st["devices"]["47"]["routes"].append({"index": 4, "name": "hdmi-output-0-b", "description": "HDMI / DisplayPort (second input)", "direction": "Output",
                                              "priority": 0, "available": "yes", "info": [1, "device.product.name", "T24i-30"], "profiles": [1], "devices": [4]})
        (self.root / "pipewire.json").write_text(json.dumps(st))
        (self.root / "override").write_text("")
        done = self.shell("panel", "out", "use", "route:47:4")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.calls().count("pw-cli set-param 47 Route { index: 4, device: 4, save: true }"), 2)
        self.assertEqual(self.state()["devices"]["47"]["set"], [{"index": 4, "device": 4}])

    # --- a mic behind the profile that also records, and a Bluetooth headset's, which WirePlumber switches itself
    def test_a_cards_mic_takes_the_profile_that_records_and_undo_takes_it_back(self):
        st = self.state()
        st["devices"]["40"] = analog_card()
        st["nodes"]["41"] = {"serial": 41, "class": "Audio/Sink", "name": "alsa_output.analog-stereo", "desc": "Built-in Audio Analog Stereo", "device": 40, "card": 0, "vol": 0.5, "mute": False}
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertIn("○ Built-in Audio (Microphone)\tmic use route:40:1", self.page("mic"))
        done = self.shell("panel", "mic", "use", "Built-in Audio")
        self.assertEqual((done.returncode, done.stdout), (0, "mic Built-in Audio (Microphone)\n"), done.stderr)
        self.assertIn("pw-cli set-param 40 Profile { index: 2, save: true }", self.calls())
        self.assertEqual(self.default("Audio/Source"), "alsa_input.analog-stereo")
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.state()["devices"]["40"]["profile"], self.default("Audio/Source")), (1, "desk-mic"))

    def test_a_bluetooth_headset_is_its_nodes_and_no_profile_of_ours(self):
        st = self.state()
        st["devices"]["70"] = headset()
        st["nodes"]["80"] = {"serial": 95, "class": "Audio/Sink", "name": "bluez_output.a2dp", "desc": "WH-1000XM4", "device": 70, "card": 0, "vol": 0.5, "mute": False}
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertIn("○ WH-1000XM4\tout use id:80", self.page())
        self.assertFalse([row for row in self.page("mic") if "WH-1000XM4" in row], "its call profile is WirePlumber's to take while a program records")

    # --- the tools: a port as its row has it, and its undo
    def test_the_tool_picks_a_port_and_its_undo_takes_it_back(self):
        with Provider(self) as p:
            rows = json.loads(p.ask("resources/read", {"uri": "spark-shell://out/rows"})["result"]["contents"][0]["text"])["rows"]
            # the port is a value of the output, one pick (rule B 7): its own tool, as its row had it
            pick = next(r for r in rows if r["id"] == "out:row:output")
            self.assertEqual((pick["row_kind"], pick["step"]["kind"]), ("choice", "pick"))
            tool = next(v["tool"] for v in pick["step"]["values"] if v["shown"] == "MB16FC (HDMI / DisplayPort 4)")
            self.assertEqual(tool, {"name": "out_use", "arguments": {"name": "route:47:3"}})
            got = p.call("out_use", name="route:47:3")
            self.assertFalse(got.get("isError"), got)
            self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra3")
            undone = p.call(got["structuredContent"]["undo"]["name"], **got["structuredContent"]["undo"]["arguments"])
            self.assertFalse(undone.get("isError"), undone)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo")

    def test_mute_is_a_switch_on_both_pages(self):
        for page in ("out", "mic"):
            with Provider(self, page) as p:
                def row():
                    rows = json.loads(p.ask("resources/read", {"uri": "spark-shell://%s/rows" % page})["result"]["contents"][0]["text"])["rows"]
                    return next(r for r in rows if r.get("switch"))
                calls = {"turn_on": {"name": page + "_mute", "arguments": {}}, "turn_off": {"name": page + "_unmute", "arguments": {}}}
                first = row()
                self.assertEqual((first["text"], first["also"], first["tool"], first["switch"]), ("mute", "mute", None, dict(calls, on=False)))
                self.assertFalse(p.call(page + "_mute").get("isError"))
                muted = row()
                self.assertEqual((muted["id"], muted["text"], muted["also"], muted["switch"]), (first["id"], "mute", "unmute", dict(calls, on=True)))

    # --- levels: one another mixer set above 100, and the page's steps
    def test_a_step_up_never_lowers_a_level_set_above_100(self):
        st = self.state()
        st["nodes"]["55"]["vol"] = 1.2
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertEqual(self.shell("bar", "volume", "up").returncode, 0)
        self.assertEqual(self.state()["nodes"]["55"]["vol"], 1.2)
        self.assertEqual(self.shell("panel", "out", "adjust", "-5").stdout, "out at 115%\n")
        self.assertEqual(self.state()["nodes"]["55"]["vol"], 1.15)
        self.assertEqual(self.shell("panel", "out", "level", "50").stdout, "out at 50%\n")
        self.assertIn("wpctl set-volume -l 1.0 55 50%", self.calls())
        self.assertNotEqual(self.shell("panel", "out", "level", "120").returncode, 0, "a level is 0 to 100 when asked")

    def test_the_volume_is_one_amount_that_leads_the_page(self):
        # line 074 of the home redesign: the volume and mute lead the page, the devices under their heading; the volume
        # keys' two steps stay the panel's, which the model reads
        for page in ("out", "mic"):
            with Provider(self, page) as p:
                rows = json.loads(p.ask("resources/read", {"uri": "spark-shell://%s/rows" % page})["result"]["contents"][0]["text"])["rows"]
                self.assertEqual([r["row_kind"] for r in rows[:2]], ["amount", "switch"], rows[:2])
                step = rows[0]["step"]
                self.assertEqual((rows[0]["text"], step["set"]["name"]), ("volume", page + "_level"))
                self.assertEqual(step["values"][step["at"]]["shown"], {"out": "40%", "mic": "50%"}[page], "the level now, as the bar says it")
                self.assertFalse([r for r in rows if (r.get("tool") or {}).get("name") == page + "_adjust"], "louder and quieter go")
                # home sends a value as text unless the step says number, and the tool takes a number alone
                sent = step["values"][step["at"] + 1]["sent"]
                said = p.call(step["set"]["name"], **{step["key"]: int(sent) if step.get("number") else sent})
                self.assertEqual(said.get("structuredContent", {}).get("effect", {}).get("level"), int(sent), said)
                again = next(r for r in p.rows(page) if r["id"] == rows[0]["id"])["step"]
                self.assertEqual(again["values"][again["at"]]["sent"], sent, "the level read afresh from the page")
                self.assertTrue(all(r.get("group") for r in rows[2:]), rows[2:])
        self.assertTrue(any(line.endswith("\tout adjust 5") for line in self.page()), self.page())

    def test_every_control_of_both_pages_sets_as_home_sets_it(self):
        # every pick, amount and switch of the output's and the input's page, from the rows the provider emits now, set
        # as home sets it (mcp_client.walk_controls) and read back from the page read afresh
        for page in ("out", "mic"):
            with Session([str(REPO / "spark-shell"), "provide", page], self.env) as p:
                self.assertTrue(walk_controls(self, p, page), page)

    def test_the_page_steps_the_level_as_the_keys_do(self):
        self.assertEqual(self.shell("panel", "out", "adjust", "5").stdout, "out at 45%\n")
        self.assertEqual(self.shell("panel", "mic", "adjust", "-5").stdout, "mic at 45%\n")
        self.assertNotIn("  out        louder\tout adjust 5", self.shell("panel").stdout.splitlines(), "home's list keeps to mute")

    # --- no device: Dummy Output is PipeWire's stand-in, never one to pick
    def test_dummy_output_is_no_device_in_any_language(self):
        self.put({}, {"30": {"serial": 31, "class": "Audio/Sink", "name": "auto_null", "desc": "Dummy-Ausgabe", "vol": 1.0, "mute": False}}, sink=30)
        self.assertEqual(self.page(), ["out        nothing found", "  out        no output found\tout show"])
        self.assertNotEqual(self.shell("bar", "volume", "up").returncode, 0)
        self.assertEqual(self.calls(), [], "nothing was set on it")

    # --- an Intel sound chip and no card: the firmware is named, with what to do, and nothing is fetched
    def chip(self, vendor="0x8086", kind="0x040100", cards="--- no soundcards ---\n"):
        for n, v, c in (("0000:00:00.0", "0x8086", "0x060000"), ("0000:00:1f.3", vendor, kind)):
            d = self.root / "sys/bus/pci/devices" / n
            d.mkdir(parents=True, exist_ok=True)
            (d / "vendor").write_text(v + "\n")
            (d / "class").write_text(c + "\n")
        (self.root / "proc/asound").mkdir(exist_ok=True)
        (self.root / "proc/asound/cards").write_text(cards)
        self.put({}, {})

    def said(self):
        return [line.split("\t")[0].strip() for line in self.page()[1:]]

    def test_an_intel_chip_with_no_card_names_its_firmware(self):
        none, why = "out        no output found", "out        intel sound hardware and no sound card: its firmware is likely "
        self.chip()
        self.assertEqual(self.said(), [none, why + "missing", "out        install your system's Sound Open Firmware package and restart"])
        for family, package, tool in (("debian", "firmware-sof-signed", "dpkg-query"), ("arch", "sof-firmware", "pacman"), ("fedora", "alsa-sof-firmware", "rpm")):
            (self.root / "os-release").write_text("ID=%s\n" % family)
            self.stub(tool, "#!/bin/sh\nexit 1\n")
            self.assertEqual(self.said(), [none, why + "missing", "out        install %s and restart" % package])
            self.stub(tool, "#!/bin/sh\ncase \"$*\" in *%s) echo 'install ok installed' ;; *) exit 1 ;; esac\n" % package)
            self.assertEqual(self.said()[1], why + "older than the chip")
            self.assertIn(package, self.said()[2])
        (self.root / "os-release").write_text("ID=debian\n")
        self.assertIn("warn   sound        intel sound hardware and no sound card: its firmware is likely older than the chip -- "
                      "install a newer firmware-sof-signed than your release came with, and restart",
                      self.shell("check").stdout.splitlines())

    def test_a_usb_headset_beside_it_does_not_hide_it(self):
        self.chip(kind="0x040380", cards=" 0 [Headset        ]: USB-Audio - USB Headset\n                      Maker USB Headset at usb-0000:00:14.0-2, full speed\n")
        self.assertIn("likely missing", self.said()[1])

    def test_no_firmware_is_blamed_without_that_chip_or_with_its_card(self):
        for case in ({"vendor": "0x1022"}, {"kind": "0x030000"}, {"cards": " 0 [sofhdadsp      ]: sof-hda-dsp - sof-hda-dsp\n                      Maker Model\n"}):
            self.chip(**case)
            self.assertEqual(self.said(), ["out        no output found"], case)


if __name__ == "__main__":
    unittest.main()
