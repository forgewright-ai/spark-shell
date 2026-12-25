#!/usr/bin/env python3
"""Every control of the network group's pages set the way home sets it (mcp_client.walk_controls): wi-fi's switch, ip
address's method, address, gateway and dns, the firewall's switch, inbound and outbound on network, and bluetooth's
switch. Nothing here reaches a radio, a firewall or a connection: NetworkManager, the firewall service and BlueZ are
stand-ins that keep their state in a file of this scratch home. Then the undo of v0.237 and v0.238, written by the
update in today's section and tool names (lan is wired, bt is bluetooth)."""
import json
import os
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
from mcp_client import Provider, walk_controls  # noqa: E402
import home_controls_test  # noqa: E402   (its Pages not imported by name: unittest would run its cases here too)

# python3 in front of the real one: the network, firewall and bluetooth helpers answer from files here, every other
# script runs as it is
PYTHON = r'''import importlib.util, ipaddress, json, os, sys
from pathlib import Path
root = Path(os.environ["HOME"])
flags = []
while len(sys.argv) > 1 and sys.argv[1] in ("-I", "-B"): flags.append(sys.argv.pop(1))
script = sys.argv[1] if len(sys.argv) > 1 else ""
def keep(name, value): (root / name).write_text(json.dumps(value))
if script.endswith("/lib/network.py"):   # NetworkManager's profile is profile.json; nmcli below reads and writes it
    spec = importlib.util.spec_from_file_location("fixture_network", script); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    profile = lambda: json.loads((root / "profile.json").read_text())
    m.lease_dns = lambda *_: None
    m.applied_policy = lambda device, uuid, family="ipv4": {k: profile()[k] for k in (family + ".method", family + ".ignore-auto-dns")}
    m.write = lambda uuid, values, target, before, *metadata: m.native("connection", "modify", "path", target["connection"], *[v for k in m.fields(m.family_of(values)) for v in (k, values[k])])
    m.address_data = lambda _, family="ipv4": [dict(address=str(v.ip), prefix=v.network.prefixlen) for v in (ipaddress.ip_interface(x) for x in profile()[family + ".addresses"].replace(",", " ").split())]
    m.reapply = lambda device, *_: m.native("device", "reapply", device)
    m.identity = lambda *_: dict(bus="a" * 32, owner=":1.7", interface="eth0", device="/device/1", active="/active/1", connection="/profile/1", uuid="00000000-1111-2222-3333-444444444444")
    sys.argv = sys.argv[1:]; sys.exit(m.main())
if script.endswith("/lib/firewall_service.py"):   # the firewall's managed policy is firewall.json, taken at once (no trial)
    state = json.loads((root / "firewall.json").read_text())
    if sys.argv[2:] == ["status"]: print(json.dumps(state)); sys.exit(0)
    tool, value = sys.argv[3], json.loads(sys.stdin.read() or "{}")
    if tool in ("firewall_enable", "firewall_disable"): state["policy"]["enabled"] = tool == "firewall_enable"
    elif tool == "firewall_defaults": state["policy"].update(inbound=value["inbound"], outbound=value["outbound"])
    else: print(json.dumps({"status": "failed", "receipt": "not in this stand-in"})); sys.exit(1)
    keep("firewall.json", state)
    print(json.dumps({"status": "succeeded", "receipt": "done", "state": state})); sys.exit(0)
if script.endswith("/lib/bluetooth.py"):   # BlueZ's adapter and devices are bluetooth.json
    state = json.loads((root / "bluetooth.json").read_text())
    a = [w for w in sys.argv[2:] if not w.startswith("--")]
    if "--bridge" in sys.argv[2:]: a = [w for w in a if w != sys.argv[sys.argv.index("--bridge") + 1]]
    if a[:2] == ["devices", "list"]: print(json.dumps(state)); sys.exit(0)
    if a[:2] == ["devices", "power"]:
        adapter = next(x for x in state["adapters"] if x["id"] == a[2]); adapter["powered"] = a[3] == "on"
        keep("bluetooth.json", state)
        print(json.dumps({"status": "succeeded", "receipt": "bluetooth " + a[3]})); sys.exit(0)
    print(json.dumps({"status": "failed", "receipt": "not in this stand-in"})); sys.exit(1)
os.execv(sys.executable, [sys.executable, *flags, *sys.argv[1:]])
'''
# nmcli: the profile's settings and its live state from profile.json, a change written there; the wi-fi radio a file
NMCLI = r'''import json, os, sys
from pathlib import Path
root = Path(os.environ["HOME"]); p = root / "profile.json"; radio = root / "radio"
a = sys.argv[1:]
if a[:4] == ["--wait", "15", "--colors", "no"]: a = a[4:]
if a == ["-t", "-f", "RUNNING", "general"]: print("running")
elif a == ["radio", "wifi"]: print(radio.read_text().strip() if radio.exists() else "enabled")
elif a[:2] == ["radio", "wifi"] and a[2:] in (["on"], ["off"]): radio.write_text("enabled" if a[2] == "on" else "disabled")
elif a[:2] == ["-g", "GENERAL.CON-UUID"]: print("00000000-1111-2222-3333-444444444444")
elif a[:2] == ["-g", "GENERAL.NM-MANAGED"]: print("yes")
elif a[:3] == ["--escape", "no", "-g"]:
    s = json.loads(p.read_text()); family = "ipv6" if a[3].startswith("IP6.") else "ipv4"; live = "IP6" if family == "ipv6" else "IP4"
    print(({live + ".ADDRESS": s[family + ".addresses"] or ("2001:db8::10/64" if family == "ipv6" else "192.0.2.10/24"),
            live + ".GATEWAY": s[family + ".gateway"], live + ".DNS": s[family + ".dns"]} if a[3].startswith(("IP4.", "IP6.")) else s)[a[3]])
elif a[:3] == ["connection", "modify", "path"]: p.write_text(json.dumps({**json.loads(p.read_text()), **dict(zip(a[4::2], a[5::2]))}))
elif a[:2] == ["device", "reapply"]: pass
elif "dev" in a and "wifi" in a and "list" in a: pass   # no network in range
else: sys.exit(1)
'''
# ip: the kernel's addresses of eth0 as the profile has them now
IP = r'''import json, os, sys
from pathlib import Path
s = json.loads((Path(os.environ["HOME"]) / "profile.json").read_text())
if "-j" not in sys.argv: sys.exit(0)
info = [{"family": "inet6" if ":" in v else "inet", "local": v.split("/")[0], "prefixlen": int(v.split("/")[1]), "scope": "global"}
        for v in (s["ipv4.addresses"] or "192.0.2.10/24").replace(",", " ").split() + (s["ipv6.addresses"] or "2001:db8::10/64").replace(",", " ").split()]
if "route" in sys.argv: print("[]")
else: print(json.dumps([{"ifname": "eth0", "operstate": "UP", "flags": ["UP", "LOWER_UP"], "addr_info": info}]))
'''
FIREWALL = {"status": "confirmed", "reference": "firewall:" + "a" * 64, "receipt": None, "unresolved": None, "retired": None,
            "undo_policy": None, "saved_policy": None, "trial_remaining_ms": 0, "other_tables": 0, "other_filter_hooks": 0,
            "scope": "stand-in", "native_owners": {"firewalld": {}, "ufw": {}, "legacy": {}},
            "policy": {"enabled": True, "inbound": "drop", "outbound": "accept", "rules": []}}
ADAPTER = "bt-adapter:" + "e" * 64
BLUETOOTH = {"adapters": [{"id": ADAPTER, "name": "stand-in", "address": "XX:XX:XX:XX:XX:XX", "powered": True}], "devices": []}
FIELDS = ("method", "addresses", "gateway", "dns", "ignore-auto-dns")


class Network(unittest.TestCase):
    stop_keyboard = home_controls_test.Pages.stop_keyboard

    def setUp(self):
        home_controls_test.Pages.setUp(self)   # home_controls_test's scratch home: its stubs, nothing of this machine's asked or changed
        bins = self.root / "bin"
        for name, text in (("python3", PYTHON), ("nmcli", NMCLI), ("ip", IP)):
            (bins / name).write_text("#!" + sys.executable + "\n" + text)
            (bins / name).chmod(0o755)
        (bins / "dbus-send").write_text("#!/bin/sh\necho 'boolean true'\n")   # bluez answers on the bus
        (bins / "dbus-send").chmod(0o755)
        for name in ("eth0", "wlan0"):
            iface = self.root / "sys/class/net" / name
            iface.mkdir(parents=True)
            for key, value in {"device": "", "type": "1", "carrier": "1", "operstate": "up", "speed": "1000"}.items():
                (iface / key).write_text(value)
        (self.root / "sys/class/net/wlan0/wireless").mkdir()
        (self.root / "sys/class/bluetooth/hci0").mkdir(parents=True)
        profile = {"ipv4." + k: v for k, v in zip(FIELDS, ("auto", "", "", "", "no"))}
        profile.update({"ipv6." + k: v for k, v in zip(FIELDS, ("auto", "", "", "", "no"))})
        (self.root / "profile.json").write_text(json.dumps(profile))
        (self.root / "firewall.json").write_text(json.dumps(FIREWALL))
        (self.root / "bluetooth.json").write_text(json.dumps(BLUETOOTH))
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")

    def provider(self, section):
        return Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.env)

    def page(self, p, uri, leave=()):
        def read():
            got = p.ask("resources/read", {"uri": uri})
            self.assertIn("result", got, got)
            return [r for r in json.loads(got["result"]["contents"][0]["text"])["rows"] if r["id"] not in leave]
        return read

    def test_the_ip_address_page_sets_its_method_and_types_its_values(self):
        # automatic: the method a pick of automatic and manual, the dns typed, the address and the gateway dimmed
        # with nothing to call; manual: the address and the gateway typed as well. ipv4 and ipv6 alike
        uri = "spark-shell://wired/rows/network/eth0"
        with self.provider("wired") as p:
            read = self.page(p, uri)
            self.assertEqual([r["id"] for r in read() if r.get("muted")], ["address", "gateway", "ipv6:address", "ipv6:gateway"])
            done = walk_controls(self, p, "wired", read, {"dns": "192.0.2.53", "ipv6:dns": "2001:db8::53"})
            self.assertEqual(done, ["method", "dns", "ipv6:method", "ipv6:dns"])
            done = walk_controls(self, p, "wired", self.page(p, uri, leave=("method", "ipv6:method")),
                                 {"address": "192.0.2.8/24", "gateway": "192.0.2.1", "dns": "192.0.2.54",
                                  "ipv6:address": "2001:db8::8/64", "ipv6:gateway": "fe80::1", "ipv6:dns": "2001:db8::54"})
            self.assertEqual(sorted(done), sorted(["address", "gateway", "dns", "ipv6:address", "ipv6:gateway", "ipv6:dns"]))
        profile = json.loads((self.root / "profile.json").read_text())
        self.assertEqual((profile["ipv4.method"], profile["ipv4.addresses"], profile["ipv4.gateway"]), ("manual", "192.0.2.8/24", "192.0.2.1"))

    def test_the_wifi_switch_turns_the_radio_off_and_on(self):
        with self.provider("wifi") as p:
            rows = p.rows("wifi")
            self.assertEqual(rows[0]["id"], "wifi:switch:power", rows)
            self.assertEqual(walk_controls(self, p, "wifi"), ["wifi:switch:power"])
            self.assertEqual((self.root / "radio").read_text(), "disabled")
            off = p.rows("wifi")
            self.assertEqual([r["id"] for r in off], ["wifi:switch:power"], "off: the switch alone")
            self.assertEqual(walk_controls(self, p, "wifi"), ["wifi:switch:power"])
            self.assertEqual((self.root / "radio").read_text(), "enabled")

    def test_the_firewall_switch_and_its_defaults_on_network(self):
        # on: inbound and outbound picks, then the switch, walked last so the picks are live when set
        with self.provider("firewall") as p:
            read = self.page(p, "spark-shell://firewall/rows")
            target = FIREWALL["reference"]
            last = lambda: sorted(read(), key=lambda r: r["id"] == target)
            self.assertEqual([r["id"] for r in read()][:3], [target, target + ":inbound", target + ":outbound"])
            done = walk_controls(self, p, "firewall", last)
            self.assertEqual(done, [target + ":inbound", target + ":outbound", target])
            state = json.loads((self.root / "firewall.json").read_text())["policy"]
            self.assertEqual((state["enabled"], state["inbound"], state["outbound"]), (False, "accept", "drop"))
            # off: the picks are dimmed, their values kept
            rows = {r["id"]: r for r in read()}
            self.assertTrue(rows[target + ":inbound"].get("muted") and rows[target + ":outbound"].get("muted"), rows)
            self.assertEqual(rows[target + ":inbound"]["step"]["values"][rows[target + ":inbound"]["step"]["at"]]["sent"], "accept")

    def test_the_bluetooth_switch_turns_the_adapter_off_and_on(self):
        with self.provider("bluetooth") as p:
            rows = p.rows("bluetooth")
            self.assertEqual(rows[0]["id"], "bluetooth:switch:power:" + ADAPTER, rows)
            self.assertEqual(walk_controls(self, p, "bluetooth"), ["bluetooth:switch:power:" + ADAPTER])
            self.assertFalse(json.loads((self.root / "bluetooth.json").read_text())["adapters"][0]["powered"])
            self.assertEqual([r["id"] for r in p.rows("bluetooth")], ["bluetooth:switch:power:" + ADAPTER], "off: the switch alone")
            walk_controls(self, p, "bluetooth")
            self.assertTrue(json.loads((self.root / "bluetooth.json").read_text())["adapters"][0]["powered"])

    # --- an undo made by v0.237 or v0.238: the lan and bt sections and their tools. The update writes them in today's
    # names once, so each runs; a second update changes nothing
    def journal(self):
        return self.root / "state/spark-shell/panel/undo"

    def update_twice(self, text):
        self.journal().parent.mkdir(parents=True, exist_ok=True)
        self.journal().write_text(text)
        stub = self.root / "bin/git"
        stub.write_text("#!/bin/sh\nexit 1\n")   # the update's own path, git answering nothing
        stub.chmod(0o755)
        self.shell("update")
        once = self.journal().read_bytes()
        self.shell("update")
        self.assertEqual(self.journal().read_bytes(), once, "a second update changes nothing")
        return once.decode()

    def shell(self, *words):
        import subprocess
        return subprocess.run(["sh", str(REPO / "spark-shell"), *words], env=self.env, capture_output=True, text=True, timeout=60)

    @staticmethod
    def at_tool(name, arguments):
        return "@tool\t%s\tundo\n" % json.dumps({"name": name, "arguments": arguments}, separators=(",", ":"))

    def test_the_update_writes_each_lan_and_bt_step_of_v0238_in_todays_names(self):
        token, device, adapter = "c" * 64, "bt:" + "d" * 64, ADAPTER
        old = ("lan\trestore %s\tlan restored\n" % token
               + "bt\tconnect %s\tbt MAJOR V\n" % device + "bt\tdisconnect %s\tbt MAJOR V off\n" % device
               + "bt\tremove %s\tbt MAJOR V removed\n" % device + "bt\tpower on adapter=%s\tbt on\n" % adapter)
        self.assertEqual(self.update_twice(old),
                         "wired\trestore %s\tlan restored\n" % token
                         + "bluetooth\tconnect %s\tbluetooth MAJOR V\n" % device + "bluetooth\tdisconnect %s\tbluetooth MAJOR V off\n" % device
                         + "bluetooth\tforget %s\tbluetooth MAJOR V removed\n" % device + "bluetooth\tpower on adapter=%s\tbluetooth on\n" % adapter)

    def test_the_update_writes_each_lan_and_bt_tool_of_v0237_in_todays_names(self):
        net, device = "net:eth0:" + "a" * 64, "bt:" + "d" * 64
        old = [("lan_address", {"device": net, "address": "192.0.2.8/24", "gateway": "none"}), ("lan_auto", {"device": net}),
               ("lan_dns", {"device": net, "servers": "auto"}), ("lan_restore", {"receipt": "c" * 64}),
               ("bt_connect", {"name": device}), ("bt_disconnect", {"name": device}), ("bt_pair", {"name": device}),
               ("bt_scan", {}), ("bt_power", {"state": "on", "adapter": ADAPTER}), ("bt_remove", {"name": device})]
        new = ["wired_address", "wired_auto", "wired_dns", "wired_restore", "bluetooth_connect", "bluetooth_disconnect",
               "bluetooth_pair", "bluetooth_scan", "bluetooth_power", "bluetooth_forget"]
        self.assertEqual(self.update_twice("".join(self.at_tool(n, a) for n, a in old)),
                         "".join(self.at_tool(n, a) for n, (_, a) in zip(new, old)))

    def test_each_converted_tool_is_one_its_provider_offers(self):
        # what the update writes runs: every new name is a tool of today's wired or bluetooth provider
        for section, names in (("wired", {"wired_address", "wired_auto", "wired_dns", "wired_restore"}),
                               ("bluetooth", {"bluetooth_connect", "bluetooth_disconnect", "bluetooth_pair", "bluetooth_scan",
                                              "bluetooth_power", "bluetooth_forget"})):
            with self.provider(section) as p:
                offered = {t["name"] for t in p.ask("tools/list", {})["result"]["tools"]}
            self.assertTrue(names <= offered, (section, names - offered))

if __name__ == "__main__":
    unittest.main()
