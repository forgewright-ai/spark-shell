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
from mcp_client import Consent, PROTECTED, Provider as Session, home_call, walk_controls  # noqa: E402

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
    def __init__(self, test, section="output"):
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

    def page(self, section="output"):
        done = self.shell("panel", section)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [line.split(None, 1)[0] + " " + line.split(None, 2)[2] if line[0] in "●○" else line for line in done.stdout.splitlines()]

    # --- a card's ports: every screen it plays through, each named by its screen and its port
    def test_a_card_offers_every_screen_it_plays_through(self):
        self.assertEqual(self.page(), [
            "output     T24i-30 (HDMI / DisplayPort) · 40%",
            "○ Desk Speakers\toutput use id:60",
            "● T24i-30 (HDMI / DisplayPort)\toutput show",
            "○ T24i-30 (HDMI / DisplayPort 2)\toutput use route:47:1",
            "○ MB16FC (HDMI / DisplayPort 4)\toutput use route:47:3",
            "  output     mute\toutput mute",
            "  output     louder\toutput adjust 5",
            "  output     quieter\toutput adjust -5"], "the unplugged third port is no choice")

    def test_picking_a_port_another_profile_has_switches_the_card_and_undo_switches_back(self):
        done = self.shell("panel", "output", "use", "route:47:3")
        self.assertEqual((done.returncode, done.stdout), (0, "output MB16FC (HDMI / DisplayPort 4)\n"), done.stderr)
        self.assertIn("pw-cli set-param 47 Profile { index: 4, save: true }", self.calls())
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra3")
        self.assertEqual(self.page()[:5], ["output     MB16FC (HDMI / DisplayPort 4) · 40%", "○ Desk Speakers\toutput use id:60", "○ T24i-30 (HDMI / DisplayPort)\toutput use route:47:0",
                                           "○ T24i-30 (HDMI / DisplayPort 2)\toutput use route:47:1", "● MB16FC (HDMI / DisplayPort 4)\toutput show"], "the dot moves, no row does")
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.calls()[-2:], ["pw-cli set-param 47 Profile { index: 1, save: true }", "wpctl set-default 102"])
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo")

    def test_a_port_is_picked_by_its_screen_alone_where_one_port_has_it(self):
        self.assertEqual(self.shell("panel", "output", "use", "MB16FC").stdout, "output MB16FC (HDMI / DisplayPort 4)\n")
        done = self.shell("panel", "output", "use", "T24i-30")
        self.assertNotEqual(done.returncode, 0, "two ports have that screen's name")
        self.assertIn("no single output device named T24i-30 -- select it in the list", done.stdout + done.stderr)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra3", "nothing changed")

    def test_a_profile_whose_nodes_come_late_is_waited_for(self):
        st = self.state()
        st["lag"] = 6
        (self.root / "pipewire.json").write_text(json.dumps(st))
        done = self.shell("panel", "output", "use", "route:47:1")
        self.assertEqual((done.returncode, done.stdout), (0, "output T24i-30 (HDMI / DisplayPort 2)\n"), done.stderr)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra1")

    def test_a_port_that_never_comes_says_so_and_its_card_goes_back(self):
        (self.root / "never").write_text("4")
        done = self.shell("panel", "output", "use", "route:47:3")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("MB16FC (HDMI / DisplayPort 4) did not come up; its card is back as it was", done.stdout + done.stderr)
        self.assertEqual(self.state()["devices"]["47"]["profile"], 1)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo", "the screen it played on plays again")

    def test_undo_puts_back_the_profile_a_pick_moved_the_card_off(self):
        self.assertEqual(self.shell("panel", "output", "use", "id:60").returncode, 0)
        self.assertEqual(self.shell("panel", "output", "use", "route:47:3").returncode, 0)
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
        self.assertEqual(self.shell("panel", "output", "use", "route:47:3").returncode, 0)
        subprocess.run([str(self.bins / "pw-cli"), "set-param", "47", "Profile", "{ index: 5, save: true }"], env=self.env, check=True)   # another mixer's pick
        done = self.shell("panel", "undo", "all")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("the card's profile changed, that change kept", done.stdout + done.stderr)
        self.assertEqual(self.state()["devices"]["47"]["profile"], 5)

    def test_a_card_that_refuses_the_profile_changes_nothing_it_did_not_say(self):
        (self.root / "refuse").write_text("")
        done = self.shell("panel", "output", "use", "route:47:3")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("did not take", done.stdout + done.stderr)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo")

    def test_another_port_of_the_node_in_use_is_set_by_its_port(self):
        st = self.state()
        card = st["devices"]["47"]
        card["routes"].append({"index": 4, "name": "hdmi-output-0-b", "description": "HDMI / DisplayPort (second input)", "direction": "Output",
                               "priority": 0, "available": "yes", "info": [1, "device.product.name", "T24i-30"], "profiles": [1], "devices": [4]})
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertIn("○ T24i-30 (HDMI / DisplayPort (second input))\toutput use route:47:4", self.page())
        done = self.shell("panel", "output", "use", "route:47:4")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("pw-cli set-param 47 Route { index: 4, device: 4, save: true }", self.calls())
        self.assertFalse(any("Profile" in c for c in self.calls()), "the profile in use has it")

    def test_a_port_wireplumber_puts_back_is_set_again(self):
        st = self.state()
        st["devices"]["47"]["routes"].append({"index": 4, "name": "hdmi-output-0-b", "description": "HDMI / DisplayPort (second input)", "direction": "Output",
                                              "priority": 0, "available": "yes", "info": [1, "device.product.name", "T24i-30"], "profiles": [1], "devices": [4]})
        (self.root / "pipewire.json").write_text(json.dumps(st))
        (self.root / "override").write_text("")
        done = self.shell("panel", "output", "use", "route:47:4")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.calls().count("pw-cli set-param 47 Route { index: 4, device: 4, save: true }"), 2)
        self.assertEqual(self.state()["devices"]["47"]["set"], [{"index": 4, "device": 4}])

    # --- a mic behind the profile that also records, and a Bluetooth headset's, which WirePlumber switches itself
    def test_a_cards_mic_takes_the_profile_that_records_and_undo_takes_it_back(self):
        st = self.state()
        st["devices"]["40"] = analog_card()
        st["nodes"]["41"] = {"serial": 41, "class": "Audio/Sink", "name": "alsa_output.analog-stereo", "desc": "Built-in Audio Analog Stereo", "device": 40, "card": 0, "vol": 0.5, "mute": False}
        (self.root / "pipewire.json").write_text(json.dumps(st))
        self.assertIn("○ Built-in Audio (Microphone)\tmicrophone use route:40:1", self.page("microphone"))
        done = self.shell("panel", "microphone", "use", "Built-in Audio")
        self.assertEqual((done.returncode, done.stdout), (0, "microphone Built-in Audio (Microphone)\n"), done.stderr)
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
        self.assertIn("○ WH-1000XM4\toutput use id:80", self.page())
        self.assertFalse([row for row in self.page("microphone") if "WH-1000XM4" in row], "its call profile is WirePlumber's to take while a program records")

    # --- an undo made by v0.237: out and mic, level N, receipts kept as sound:out and sound-route:out. The update
    # writes them in today's names, so each runs; one that cannot is dropped, never offered
    def journal(self):
        return self.root / "state/spark-shell/panel/undo"

    def as_v0237(self):   # the journal and the receipts as v0.237 wrote them
        lines = self.journal().read_text().splitlines()
        old = {"output": "out", "microphone": "mic"}
        self.journal().write_text("".join("%s\t%s\t%s restored\n" % (old[s], c, old[s]) for s, c, _ in (l.split("\t") for l in lines)))
        for f in (self.root / "state/spark-shell/operations").glob("*.json"):
            r = json.loads(f.read_text())
            r["kind"] = r["kind"].replace(":output", ":out").replace(":microphone", ":mic")
            f.write_text(json.dumps(r))

    def test_the_update_writes_an_undo_of_v0237_in_todays_names_once(self):
        # the update's own path (config_bar_words, before it reads git): the receipts and the journal take today's
        # names, a restore whose receipt is gone and a step no tool takes are dropped, every line left runs, and a second
        # update changes nothing. git here answers nothing, so the update stops there and moves no clone
        self.assertEqual(self.shell("panel", "output", "volume", "50").returncode, 0)
        self.as_v0237()
        with self.journal().open("a") as j:
            j.write("out\tlevel 40\tout at 40%%\nmic\tmute\tmic mute\nout\trestore %s\tout restored\nmic\tloud 3\tmic loud\n" % ("0" * 64))
        token = self.journal().read_text().split("\t")[1].split()[1]
        self.stub("git", "#!/bin/sh\nexit 1\n")
        self.shell("update")
        receipts = sorted((self.root / "state/spark-shell/operations").glob("*.json"))
        self.assertEqual(self.journal().read_text(), "output\trestore %s\toutput restored\noutput\tvolume 40\toutput volume 40%%\n"
                         "microphone\tmute\tmicrophone muted\n" % token)
        self.assertEqual([json.loads(f.read_text())["kind"] for f in receipts], ["sound:output"])
        kept = [self.journal().read_bytes()] + [f.read_bytes() for f in receipts]
        self.shell("update")
        self.assertEqual([self.journal().read_bytes()] + [f.read_bytes() for f in receipts], kept, "a second update changes nothing")
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.state()["nodes"]["55"]["vol"], self.state()["nodes"]["61"]["mute"]), (0.4, True))

    def at_tool(self, name, arguments):   # an undo line of a change asked of spark in words, as v0.237 kept it
        return "@tool\t%s\tundo\n" % json.dumps({"name": name, "arguments": arguments}, separators=(",", ":"))

    def update_twice(self):   # the update's own path, git answering nothing; the journal after it, and a second changes nothing
        self.stub("git", "#!/bin/sh\nexit 1\n")
        self.shell("update")
        once = self.journal().read_bytes()
        self.shell("update")
        self.assertEqual(self.journal().read_bytes(), once, "a second update changes nothing")
        return once.decode()

    def test_an_at_tool_out_restore_of_v0237_runs_after_the_update(self):
        self.assertEqual(self.shell("panel", "output", "volume", "50").returncode, 0)
        self.as_v0237()
        token = self.journal().read_text().split("\t")[1].split()[1]
        self.journal().write_text(self.at_tool("out_restore", {"receipt": token}))
        self.assertEqual(self.update_twice(), self.at_tool("output_restore", {"receipt": token}))
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.state()["nodes"]["55"]["vol"], 0.4)

    def test_an_at_tool_of_a_renamed_clock_tool_runs_and_a_gone_tool_is_dropped(self):
        self.journal().parent.mkdir(parents=True, exist_ok=True)
        self.journal().write_text(self.at_tool("clock_format", {"format": "12"}) + self.at_tool("keyboard_next", {}) + self.at_tool("mic_level", {"level": 30}))
        self.assertEqual(self.update_twice(), self.at_tool("time_format", {"format": "12"}) + self.at_tool("microphone_volume", {"volume": 30}))
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CLOCK_FORMAT=12", (self.root / "config/spark-shell/config").read_text().splitlines())
        self.assertNotIn("keyboard_next", done.stdout + done.stderr)

    def test_a_journal_the_conversion_cannot_keep_stays_byte_for_byte(self):
        # its one step names a tool that is gone: the conversion gives nothing for a journal that held a line, so the
        # update writes nothing over it, and undo says why it starts nothing
        self.journal().parent.mkdir(parents=True, exist_ok=True)
        kept = self.at_tool("keyboard_add", {"layout": "br"}).encode()
        self.journal().write_bytes(kept)
        self.assertEqual(self.update_twice().encode(), kept)
        done = self.shell("panel", "undo", "all")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("the undo journal names an unavailable operation; no recovery was started", done.stdout + done.stderr)
        self.assertEqual(self.journal().read_bytes(), kept)

    def test_the_update_writes_the_input_steps_of_v0237_in_todays_verbs_once(self):
        # keyboard band, mouse scroll, touchpad scroll and touchpad click, as v0.237 kept them; each runs after it
        self.journal().parent.mkdir(parents=True, exist_ok=True)
        self.journal().write_text("keyboard\tband off\tkeyboard band off\nmouse\tscroll on\tmouse scroll on\n"
                                  "touchpad\tscroll on\ttouchpad scroll on\ntouchpad\tclick fingers\ttouchpad click fingers\n")
        self.assertEqual(self.update_twice(), "keyboard\theader off\tkeyboard band off\nmouse\tnatural-scroll on\tmouse scroll on\n"
                                              "touchpad\tnatural-scroll on\ttouchpad scroll on\ntouchpad\tright-click fingers\ttouchpad click fingers\n")
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        config = (self.root / "config/spark-shell/config").read_text().splitlines()
        for line in ("KEYBOARD_BAND=off", "MOUSE_SCROLL=on", "TOUCHPAD_SCROLL=on", "TOUCHPAD_CLICK=fingers"):
            self.assertIn(line, config)

    def test_an_out_restore_of_v0237_runs_after_the_update(self):
        for step in (["volume", "50"], ["use", "route:47:3"]):   # a receipt of sound:out, then one of sound-route:out
            done = self.shell("panel", "output", *step)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.as_v0237()
            self.assertRegex(self.journal().read_text(), r"^out\trestore [0-9a-f]{64}\tout restored\n$")
            done = self.shell("panel", "undo", "all")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            if step[0] == "volume":
                self.assertEqual(self.state()["nodes"]["55"]["vol"], 0.4)
            else:
                self.assertEqual(self.default(), "alsa_output.hdmi-stereo")
            kinds = {json.loads(f.read_text())["kind"] for f in (self.root / "state/spark-shell/operations").glob("*.json")}
            self.assertFalse(kinds & {"sound:out", "sound-route:out"}, kinds)

    def test_an_out_level_of_v0237_runs_after_the_update_and_a_gone_receipt_is_dropped(self):
        self.journal().parent.mkdir(parents=True, exist_ok=True)
        self.journal().write_text("out\tlevel 40\tout at 40%%\nout\trestore %s\tout restored\n" % ("0" * 64))
        st = self.state(); st["nodes"]["55"]["vol"] = 0.7
        (self.root / "pipewire.json").write_text(json.dumps(st))
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.state()["nodes"]["55"]["vol"], 0.4)

    def test_a_mic_mute_of_v0237_runs_after_the_update(self):
        self.journal().parent.mkdir(parents=True, exist_ok=True)
        self.journal().write_text("mic\tmute\tmic mute\n")
        done = self.shell("panel", "undo", "all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(self.state()["nodes"]["61"]["mute"])

    # --- the tools: a port as its row has it, and its undo
    def test_the_tool_picks_a_port_and_its_undo_takes_it_back(self):
        with Provider(self) as p:
            rows = json.loads(p.ask("resources/read", {"uri": "spark-shell://output/rows"})["result"]["contents"][0]["text"])["rows"]
            # the port is a value of the output, one pick (rule B 7): its own tool, as its row had it
            pick = next(r for r in rows if r["id"] == "output:row:device")
            self.assertEqual((pick["row_kind"], pick["step"]["kind"]), ("choice", "pick"))
            tool = next(v["tool"] for v in pick["step"]["values"] if v["shown"] == "MB16FC (HDMI / DisplayPort 4)")
            self.assertEqual(tool, {"name": "output_use", "arguments": {"name": "route:47:3"}})
            got = p.call("output_use", name="route:47:3")
            self.assertFalse(got.get("isError"), got)
            self.assertEqual(self.default(), "alsa_output.hdmi-stereo-extra3")
            undone = p.call(got["structuredContent"]["undo"]["name"], **got["structuredContent"]["undo"]["arguments"])
            self.assertFalse(undone.get("isError"), undone)
        self.assertEqual(self.default(), "alsa_output.hdmi-stereo")

    def test_mute_is_a_switch_on_both_pages(self):
        for page in ("output", "microphone"):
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
        self.assertEqual(self.shell("panel", "output", "adjust", "-5").stdout, "output volume 115%\n")
        self.assertEqual(self.state()["nodes"]["55"]["vol"], 1.15)
        self.assertEqual(self.shell("panel", "output", "volume", "50").stdout, "output volume 50%\n")
        self.assertIn("wpctl set-volume -l 1.0 55 50%", self.calls())
        self.assertNotEqual(self.shell("panel", "output", "volume", "120").returncode, 0, "a level is 0 to 100 when asked")

    def test_each_heading_holds_the_device_the_volume_and_mute(self):
        # the sound page (group two): under each heading the device, the volume and mute, each in its group; the
        # volume keys' two steps stay the panel's, which the model reads
        for page in ("output", "microphone"):
            with Provider(self, page) as p:
                rows = json.loads(p.ask("resources/read", {"uri": "spark-shell://%s/rows" % page})["result"]["contents"][0]["text"])["rows"]
                self.assertEqual([(r["text"], r["row_kind"]) for r in rows[:3]], [("device", "choice"), ("volume", "amount"), ("mute", "switch")], rows[:3])
                step = rows[1]["step"]
                self.assertEqual(step["set"]["name"], page + "_volume")
                self.assertEqual(step["values"][step["at"]]["shown"], {"output": "40%", "microphone": "50%"}[page], "the level now, as the bar says it")
                self.assertFalse([r for r in rows if (r.get("tool") or {}).get("name") == page + "_adjust"], "louder and quieter go")
                # home sends a value as text unless the step says number, and the tool takes a number alone
                sent = step["values"][step["at"] + 1]["sent"]
                said = p.call(step["set"]["name"], **{step["key"]: int(sent) if step.get("number") else sent})
                self.assertEqual(said.get("structuredContent", {}).get("effect", {}).get("level"), int(sent), said)
                again = next(r for r in p.rows(page) if r["id"] == rows[1]["id"])["step"]
                self.assertEqual(again["values"][again["at"]]["sent"], sent, "the level read afresh from the page")
                self.assertTrue(all(r.get("group") == page for r in rows[:3]), rows[:3])
        self.assertTrue(any(line.endswith("\toutput adjust 5") for line in self.page()), self.page())

    def test_every_control_of_both_pages_sets_as_home_sets_it(self):
        # every pick, amount and switch of the output's and the microphone's page, from the rows the provider emits now,
        # set as home sets it (mcp_client.walk_controls) and read back from the page read afresh
        for page in ("output", "microphone"):
            with Session([str(REPO / "spark-shell"), "provide", page], self.env) as p:
                self.assertTrue(walk_controls(self, p, page), page)

    def test_the_sound_page_sets_every_device_and_player_as_home_sets_it(self):
        # beyond the walk: every other device of both picks through its own value's tool, and each player's play or
        # pause, stop and skips where it can, each read back from the page read afresh; no player is a muted row with no step
        st = self.state()
        st["nodes"]["62"] = {"serial": 82, "class": "Audio/Source", "name": "usb-mic", "desc": "USB Mic", "vol": 0.5, "mute": False}
        (self.root / "pipewire.json").write_text(json.dumps(st))
        for page in ("output", "microphone"):
            with Session([str(REPO / "spark-shell"), "provide", page], self.env) as p:
                device = next(r for r in p.rows(page) if r["id"] == page + ":row:device")
                self.assertGreater(len(device["step"]["values"]), 1, device)
                for shown in [v["shown"] for i, v in enumerate(device["step"]["values"]) if i != device["step"]["at"]]:
                    step = next(r for r in p.rows(page) if r["id"] == device["id"])["step"]
                    name, arguments = home_call(step, [v["shown"] for v in step["values"]].index(shown))
                    said = p.call(name, **arguments)
                    self.assertFalse(said.get("isError"), (page, name, arguments, said))
                    again = next(r for r in p.rows(page) if r["id"] == device["id"])["step"]
                    self.assertEqual(again["values"][again["at"]]["shown"], shown, (page, name, arguments))
        self.player_stub({"mpv": {"status": "Playing", "tracks": ["Feeling Good", "Sinnerman"], "at": 0, "skip": True},
                          "firefox.instance_1_42": {"status": "Paused", "tracks": ["A lecture on maps"], "at": 0, "skip": False}})
        with Session([str(REPO / "spark-shell"), "provide", "media"], self.env) as p:
            def row(rid):
                return next(r for r in p.rows("media") if r["id"] == rid)
            def press(rid, call, check):
                said = p.call(call["name"], **call["arguments"])
                self.assertFalse(said.get("isError"), (rid, call, said))
                check(row(rid))
            first = p.rows("media")
            self.assertEqual([r["id"] for r in first], ["media:row:mpv", "media:row:firefox.instance_1_42"], first)
            for r in first:
                rid, now = r["id"], r["tool"]["arguments"]["to"]
                then = {"pause": "play", "play": "pause"}[now]
                press(rid, r["tool"], lambda a: self.assertEqual(a["tool"]["arguments"]["to"], then, a))
                press(rid, row(rid)["tool"], lambda a: self.assertEqual(a["tool"]["arguments"]["to"], now, a))
                if rid == "media:row:mpv":
                    press(rid, r["skip"]["next"], lambda a: self.assertEqual(a["text"], "Sinnerman", a))
                    press(rid, row(rid)["skip"]["previous"], lambda a: self.assertEqual(a["text"], "Feeling Good", a))
                else:
                    self.assertNotIn("skip", r, "a player that cannot skip offers none")
            # stop: the one that plays stops while the other is paused, so its row stays and offers play; with none
            # playing or paused the page says so, one muted row
            stop = next(c for c in row("media:row:mpv")["more"] if c["arguments"]["to"] == "stop")
            press("media:row:mpv", stop, lambda a: self.assertEqual((a["sign"], a["tool"]["arguments"]["to"]), ("blank", "play"), a))
            stop = next(c for c in row("media:row:firefox.instance_1_42")["more"] if c["arguments"]["to"] == "stop")
            said = p.call(stop["name"], **stop["arguments"])
            self.assertFalse(said.get("isError"), said)
            self.assertEqual([(r["id"], r.get("muted"), r.get("step"), r.get("tool")) for r in p.rows("media")], [("media:row:none", True, None, None)])
        self.player_stub({})
        with Session([str(REPO / "spark-shell"), "provide", "media"], self.env) as p:
            rows = p.rows("media")
            self.assertEqual(len(rows), 1, rows)
            self.assertTrue(rows[0].get("muted"), rows[0])
            self.assertFalse([k for k in ("step", "switch", "skip") if rows[0].get(k)], rows[0])
            self.assertFalse((rows[0].get("tool") or {}).get("name"), rows[0])

    def player_stub(self, players):   # playerctl and MPRIS's CanGoNext over a file of players, each action logged
        (self.root / "players.json").write_text(json.dumps(players))
        self.stub("playerctl", "#!" + sys.executable + r"""
import json, os, sys
from pathlib import Path
f = Path(os.environ["SOUND_TEST_ROOT"]) / "players.json"; ps = json.loads(f.read_text()); a = sys.argv[1:]
if "metadata" in a:
    for n, q in ps.items():
        print(a[a.index("--format") + 1].replace("{{playerInstance}}", n).replace("{{playerName}}", n.split(".")[0])
              .replace("{{status}}", q["status"]).replace("{{artist}}", "").replace("{{title}}", q["tracks"][q["at"]]))
elif "--list-all" in a:
    print("\n".join(ps))
elif "--player" in a:
    q = ps.get(a[a.index("--player") + 1]); act = a[-1]
    if not q: sys.exit(1)
    if act in ("next", "previous"):
        if not q["skip"]: sys.exit(1)
        q["at"] = (q["at"] + (1 if act == "next" else -1)) % len(q["tracks"])
    else:
        q["status"] = {"play": "Playing", "pause": "Paused", "stop": "Stopped", "play-pause": "Paused" if q["status"] == "Playing" else "Playing"}[act]
    f.write_text(json.dumps(ps))
else:
    sys.exit(1)
""")
        self.stub("dbus-send", "#!" + sys.executable + r"""
import json, os, sys
from pathlib import Path
ps = json.loads((Path(os.environ["SOUND_TEST_ROOT"]) / "players.json").read_text())
dest = next((w.split("=", 1)[1] for w in sys.argv if w.startswith("--dest=org.mpris.MediaPlayer2.")), None)
if dest is None or "string:CanGoNext" not in sys.argv: sys.exit(1)
q = ps.get(dest[len("org.mpris.MediaPlayer2."):])
if not q: sys.exit(1)
print("   variant       boolean %s" % ("true" if q["skip"] else "false"))
""")

    def test_the_page_steps_the_level_as_the_keys_do(self):
        self.assertEqual(self.shell("panel", "output", "adjust", "5").stdout, "output volume 45%\n")
        self.assertEqual(self.shell("panel", "microphone", "adjust", "-5").stdout, "microphone volume 45%\n")
        self.assertNotIn("  output     louder\toutput adjust 5", self.shell("panel").stdout.splitlines(), "home's list keeps to mute")

    # --- no device: Dummy Output is PipeWire's stand-in, never one to pick
    def test_dummy_output_is_no_device_in_any_language(self):
        self.put({}, {"30": {"serial": 31, "class": "Audio/Sink", "name": "auto_null", "desc": "Dummy-Ausgabe", "vol": 1.0, "mute": False}}, sink=30)
        self.assertEqual(self.page(), ["output     no device", "  output     no output device\toutput show"])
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
        none, why = "output     no output device", "output     no sound card: Intel chip firmware likely "
        self.chip()
        self.assertEqual(self.said(), [none, why + "missing", "output     install Sound Open Firmware, then restart"])
        for family, package, tool in (("debian", "firmware-sof-signed", "dpkg-query"), ("arch", "sof-firmware", "pacman"), ("fedora", "alsa-sof-firmware", "rpm")):
            (self.root / "os-release").write_text("ID=%s\n" % family)
            self.stub(tool, "#!/bin/sh\nexit 1\n")
            self.assertEqual(self.said(), [none, why + "missing", "output     install %s, then restart" % package])
            self.stub(tool, "#!/bin/sh\ncase \"$*\" in *%s) echo 'install ok installed' ;; *) exit 1 ;; esac\n" % package)
            self.assertEqual(self.said()[1], why + "too old")
            self.assertIn(package, self.said()[2])
        (self.root / "os-release").write_text("ID=debian\n")
        self.assertIn("warn   sound        no sound card: Intel chip firmware likely too old -- "
                      "install a newer firmware-sof-signed than your release has, then restart",
                      self.shell("check").stdout.splitlines())

    def test_a_usb_headset_beside_it_does_not_hide_it(self):
        self.chip(kind="0x040380", cards=" 0 [Headset        ]: USB-Audio - USB Headset\n                      Maker USB Headset at usb-0000:00:14.0-2, full speed\n")
        self.assertIn("likely missing", self.said()[1])

    def test_no_firmware_is_blamed_without_that_chip_or_with_its_card(self):
        for case in ({"vendor": "0x1022"}, {"kind": "0x030000"}, {"cards": " 0 [sofhdadsp      ]: sof-hda-dsp - sof-hda-dsp\n                      Maker Model\n"}):
            self.chip(**case)
            self.assertEqual(self.said(), ["output     no output device"], case)


if __name__ == "__main__":
    unittest.main()
