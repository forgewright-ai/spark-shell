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
def keep(name, value):   # whole or not at all: the observing helper below reads these ten times a second, and one read of a
    (root / (name + ".new")).write_text(json.dumps(value)); os.replace(root / (name + ".new"), root / name)   # half ended it
HELPER = "/usr/libexec/spark-shell/firewall/firewall_root.py"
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
if script.endswith("/lib/authorization.py") and len(sys.argv) == 2 and (root / "grant.yes").exists():   # the person's grant, given
    sys.stdin.read(); print("authorized"); sys.exit(0)
if script.endswith("/lib/firewall_service.py"):   # the firewall's managed policy is firewall.json, taken at once (no trial)
    import subprocess
    state = json.loads((root / "firewall.json").read_text())
    if sys.argv[2:] == ["status"]:   # the one read: pkexec as firewall_client would run it
        run = subprocess.run(["pkexec", "--disable-internal-agent", HELPER, "status"], capture_output=True, text=True)
        if run.returncode: print(json.dumps({"status": "cancelled", "receipt": "cancelled"})); sys.exit(1)
        print(run.stdout.strip()); sys.exit(0)
    tool, value = sys.argv[3], json.loads(sys.stdin.read() or "{}")
    subprocess.run(["pkexec", "--disable-internal-agent", HELPER, "change", tool], capture_output=True)
    if (root / "observe.stuck").exists():   # a helper that never shows the change: the change lands elsewhere
        print(json.dumps({"status": "succeeded", "receipt": "done", "state": {**state, "receipt": "f" * 64}})); sys.exit(0)
    state["receipt"] = os.urandom(32).hex()   # each change its own, as the helper's readback carries it
    if tool in ("firewall_enable", "firewall_disable"): state["policy"]["enabled"] = tool == "firewall_enable"
    elif tool == "firewall_confirm": state["status"] = "confirmed"; state["trial_remaining_ms"] = 0
    elif tool == "firewall_defaults": state["policy"].update(inbound=value["inbound"], outbound=value["outbound"])
    elif tool == "firewall_rule":   # a new rule, or one changed in place, by its id
        rule = {k: value[k] for k in ("direction", "verdict", "protocol", "port", "interface")}
        rule["interface"] = rule["interface"] or None
        rules = state["policy"]["rules"]
        if value["rule"] == "new": rules.append({"id": "%032x" % (len(rules) + 1), **rule})
        else: next(r for r in rules if r["id"] == value["rule"]).update(rule)
    elif tool == "firewall_remove_rule": state["policy"]["rules"] = [r for r in state["policy"]["rules"] if r["id"] != value["rule"]]
    else: print(json.dumps({"status": "failed", "receipt": "not in this stand-in"})); sys.exit(1)
    keep("firewall.json", state)
    print(json.dumps({"status": "succeeded", "receipt": "done", "state": state})); sys.exit(0)
if script.endswith("/lib/firewall_session.py") and sys.argv[2:3] == ["serve"]:   # the observing helper: its pkexec a stand-in
    import subprocess, time
    spec = importlib.util.spec_from_file_location("fixture_session", script); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    def observe(publish, check):
        helper = subprocess.Popen(["pkexec", "--disable-internal-agent", HELPER, "status", "observe"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            if not helper.stdout.readline():
                raise m.Refused("native firewall authentication was cancelled", "cancelled" if helper.wait() == 126 else "failed")
            while helper.poll() is None:
                check(); publish(json.loads((root / "firewall.json").read_text()))
                time.sleep(float((root / "observe.lag").read_text()) if (root / "observe.lag").exists() else .1)   # its sampling
            raise m.Refused("firewall observation ended; reopen firewall to refresh", "unconfirmed")
        finally:
            helper.stdin.close(); helper.terminate(); helper.wait()
    m.observe = observe
    sys.exit(m.main(sys.argv[2:]))
if script.endswith("/lib/firewall_cli.py"):   # the terminal's firewall command: what it was asked, and nothing done
    (root / "cli.log").open("a").write(" ".join(sys.argv[2:]) + "\n"); sys.exit(0)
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
if (root / "nm.off").exists(): sys.exit(1)   # no NetworkManager running here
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
# iwctl: iwd's device wlan0, powered or not as iwd.powered says (on when there is none)
IWCTL = r'''import os, sys
from pathlib import Path
power = Path(os.environ["HOME"]) / "iwd.powered"
now = power.read_text().strip() if power.exists() else "on"
a = sys.argv[1:]
if a == ["device", "wlan0", "show"]: print("            Powered               " + now)
elif a[:4] == ["device", "wlan0", "set-property", "Powered"] and a[4:] in (["on"], ["off"]): power.write_text(a[4])
elif a == ["station", "wlan0", "show"] and now == "on": print("            State                 disconnected")
else: sys.exit(1)
'''
# pkcheck: what polkit would answer with no prompt, from pkcheck.answer (0 when there is none; hang waits a minute)
PKCHECK = r'''import os, sys, time
from pathlib import Path
root = Path(os.environ["HOME"])
with (root / "pkcheck.log").open("a") as log: log.write(" ".join(sys.argv[1:]) + "\n")
answer = (root / "pkcheck.answer").read_text().strip() if (root / "pkcheck.answer").exists() else "0"
if answer == "hang": time.sleep(60)
sys.exit(int(answer) if answer.isdigit() else 1)
'''
# pkexec: each call logged; pkexec.answer 126 is a cancelled prompt; pkexec.slow the seconds before the helper says. The observing helper says firewall.json and waits
# for its reader to let go, its pid in pkexec.pid
PKEXEC = r'''import os, sys
from pathlib import Path
root = Path(os.environ["HOME"])
with (root / "pkexec.log").open("a") as log: log.write(" ".join(sys.argv[1:]) + "\n")
answer = (root / "pkexec.answer").read_text().strip() if (root / "pkexec.answer").exists() else "0"
if answer != "0": sys.exit(int(answer))
if sys.argv[-2:] == ["status", "observe"]:
    (root / "pkexec.pid").write_text(str(os.getpid()))
    if (root / "pkexec.slow").exists(): __import__("time").sleep(float((root / "pkexec.slow").read_text()))
    print((root / "firewall.json").read_text().replace("\n", " "), flush=True)
    sys.stdin.read(); sys.exit(0)
if sys.argv[-1] == "status": print((root / "firewall.json").read_text().replace("\n", " "))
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
R1 = "1" * 32   # a rule's id, as the firewall's contract takes one
FIELDS = ("method", "addresses", "gateway", "dns", "ignore-auto-dns")


# the firewall's reader is known by its start in /proc, and the firewall is Linux's: on a Mac the page says "not read"
READS = unittest.skipUnless(sys.platform == "linux", "the firewall is read on Linux alone")


class Network(unittest.TestCase):
    stop_keyboard = home_controls_test.Pages.stop_keyboard

    def setUp(self):
        home_controls_test.Pages.setUp(self)   # home_controls_test's scratch home: its stubs, nothing of this machine's asked or changed
        bins = self.root / "bin"
        for name, text in (("python3", PYTHON), ("nmcli", NMCLI), ("ip", IP), ("pkcheck", PKCHECK), ("pkexec", PKEXEC)):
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
        # this machine's programs, but never its pkcheck or pkexec (no case here asks the real polkit anything), nor
        # anything that turns its radio
        system = self.root / "system-bin"
        system.mkdir()
        for folder in os.environ["PATH"].split(":"):
            for entry in (os.listdir(folder) if os.path.isdir(folder) else []):
                if entry not in ("pkcheck", "pkexec", "iwctl", "rfkill", "wpa_cli", "nmcli") and not (system / entry).exists() and os.access(os.path.join(folder, entry), os.X_OK):
                    (system / entry).symlink_to(os.path.join(folder, entry))
        self.env["PATH"] = str(bins) + ":" + str(system)

    def provider(self, section):
        return Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.env)

    def page(self, p, uri, leave=()):
        def read():
            got = p.ask("resources/read", {"uri": uri})
            self.assertIn("result", got, got)
            return [r for r in json.loads(got["result"]["contents"][0]["text"])["rows"] if r["id"] not in leave]
        return read

    def test_the_ip_address_page_sets_its_method_and_types_its_values(self):
        # automatic: the method a pick of automatic and manual, the dns typed, the address a fact and no gateway
        # known; manual: the address and the gateway typed as well. ipv4 and ipv6 alike
        uri = "spark-shell://wired/rows/network/eth0"
        with self.provider("wired") as p:
            read = self.page(p, uri)
            # no gateway known while automatic: no row (a row never shows dimmed and empty)
            self.assertEqual([r["id"] for r in read() if r.get("muted")], ["address", "ipv6:address"])
            done = walk_controls(self, p, "wired", read, {"dns": "192.0.2.53", "ipv6:dns": "2001:db8::53"})
            self.assertEqual(done, ["method", "dns", "ipv6:method", "ipv6:dns"])
            done = walk_controls(self, p, "wired", self.page(p, uri, leave=("method", "ipv6:method")),
                                 {"address": "192.0.2.8/24", "gateway": "192.0.2.1", "dns": "192.0.2.54",
                                  "ipv6:address": "2001:db8::8/64", "ipv6:gateway": "fe80::1", "ipv6:dns": "2001:db8::54"})
            self.assertEqual(sorted(done), sorted(["address", "gateway", "dns", "ipv6:address", "ipv6:gateway", "ipv6:dns"]))
        profile = json.loads((self.root / "profile.json").read_text())
        self.assertEqual((profile["ipv4.method"], profile["ipv4.addresses"], profile["ipv4.gateway"]), ("manual", "192.0.2.8/24", "192.0.2.1"))

    def test_each_ip_method_is_set_from_its_pick(self):
        # decision 13: automatic, manual, off and link-local only, each value of the pick sent as home sends it and
        # read back from NetworkManager's profile and from the page; ipv4 and ipv6 alike
        from mcp_client import home_call
        native = {"off": "disabled", "link-local only": "link-local", "automatic": "auto", "manual": "manual"}
        with self.provider("wired") as p:
            read = self.page(p, "spark-shell://wired/rows/network/eth0")
            for prefix, family in (("", "ipv4"), ("ipv6:", "ipv6")):
                for value in ("off", "link-local only", "automatic", "manual"):
                    with self.subTest(family=family, method=value):
                        step = next(r for r in read() if r["id"] == prefix + "method")["step"]
                        name, arguments = home_call(step, [v["sent"] for v in step["values"]].index(value))
                        said = p.call(name, **arguments)
                        self.assertFalse(said.get("isError"), said)
                        self.assertEqual(json.loads((self.root / "profile.json").read_text())[family + ".method"], native[value])
                        step = next(r for r in read() if r["id"] == prefix + "method")["step"]
                        self.assertEqual(step["values"][step["at"]]["sent"], value)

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

    # --- the firewall on network, by the security ruling of 2026-12-25: pkcheck first and its 0 alone reads; else one
    # fact and Enter. pkcheck and pkexec are the stand-ins above; nothing here asks the real polkit
    FIREWALL_URI = "spark-shell://firewall/rows"

    def firewall(self, p):
        """The firewall's page read until it says more than waiting for authorization."""
        import time
        for _ in range(100):
            got = json.loads(p.ask("resources/read", {"uri": self.FIREWALL_URI})["result"]["contents"][0]["text"])
            if got["state"] not in ("waiting for authorization", "loading\u2026"):
                return got
            time.sleep(.1)
        self.fail("the firewall stayed waiting: %s" % got)

    def pkexec_calls(self):
        log = self.root / "pkexec.log"
        return log.read_text().splitlines() if log.exists() else []

    @staticmethod
    def own(rows):
        """the firewall's own rows: network discovery's switch stands after them on network, a setting of its own"""
        return [r for r in rows if not r["id"].startswith("firewall:discovery")]

    def assert_discovery(self, page):
        """network discovery's row, last on network whatever the firewall's state: read from its own facts, never from
        the firewall's. This scratch system has no step for it, so it is that fact, and a call says so"""
        mine = [r for r in page["rows"] if r["id"].startswith("firewall:discovery")]
        self.assertEqual([(r["id"], r.get("row_kind"), r["columns"], r.get("switch")) for r in mine],
                         [("firewall:discovery", "fact", ["not set up from here"], None)], page)
        self.assertEqual(page["rows"][-1]["id"], "firewall:discovery", "after the firewall's rows")

    def assert_unread(self, page, said="not read"):
        self.assertEqual([(r["id"], r["columns"]) for r in self.own(page["rows"])], [("firewall:unread", [said])], page)
        self.assertFalse(any(r.get("switch") or r.get("step") for r in self.own(page["rows"])), "no switch and no picks drawn")
        self.assert_discovery(page)

    def test_the_wifi_switch_on_iwd_powers_its_device(self):
        (self.root / "nm.off").touch()
        (self.root / "bin/iwctl").write_text("#!" + sys.executable + "\n" + IWCTL)
        (self.root / "bin/iwctl").chmod(0o755)
        with self.provider("wifi") as p:
            first = lambda: p.rows("wifi")[:1]
            self.assertEqual(first()[0]["id"], "wifi:switch:power", first())
            self.assertEqual(walk_controls(self, p, "wifi", first), ["wifi:switch:power"])
            self.assertEqual((self.root / "iwd.powered").read_text(), "off")
            self.assertEqual([r["id"] for r in p.rows("wifi")], ["wifi:switch:power"], "off: the switch alone")
            self.assertEqual(walk_controls(self, p, "wifi", first), ["wifi:switch:power"])
            self.assertEqual((self.root / "iwd.powered").read_text(), "on")

    def test_the_wifi_radio_nothing_here_turns_is_a_fact(self):
        # wpa_supplicant alone, its radio in rfkill, and /dev/rfkill not this user's: the state, never a switch
        (self.root / "nm.off").touch()
        (self.root / "bin/wpa_cli").write_text("#!/bin/sh\n[ \"$*\" = '-i wlan0 status' ] && echo wpa_state=DISCONNECTED || exit 1\n")
        (self.root / "bin/wpa_cli").chmod(0o755)
        radio = self.root / "sys/class/rfkill/rfkill0"
        radio.mkdir(parents=True)
        for key, value in {"type": "wlan", "soft": "0", "hard": "0"}.items():
            (radio / key).write_text(value + "\n")
        (radio / "soft").write_text("1\n")   # off: the page is that one row, and nothing of wpa_supplicant's is read
        with self.provider("wifi") as p:
            rows = p.rows("wifi")
            self.assertEqual([(r.get("switch"), r.get("tool"), r["columns"]) for r in rows], [(None, None, ["off"])], rows)
            said = p.call("wifi_power", state="on")
            self.assertTrue(said.get("isError"), said)   # the page offers no step to take
            self.assertEqual((radio / "soft").read_text(), "1\n")

    @READS
    def test_the_firewall_switch_and_its_defaults_on_network(self):
        # on: inbound and outbound picks, then the switch, walked last so the picks are live when set
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.firewall(p)
            read = self.page(p, self.FIREWALL_URI)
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

    @READS
    def test_a_read_after_a_change_waits_for_the_helpers_snapshot_of_it(self):
        # a CI runner, 2026-12-25: the page read just after inbound was set to accept still said drop, the observing
        # helper's snapshot from before the change; it samples every second here, so a read that does not wait fails
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.firewall(p)
            (self.root / "observe.lag").write_text("1")
            import time
            time.sleep(1.2)   # the sampling is now a second apart
            target = FIREWALL["reference"]
            said = p.call("firewall_defaults", target=target, inbound="accept", outbound="drop")
            self.assertFalse(said.get("isError") or "error" in said, said)
            rows = {r["id"]: r for r in self.page(p, self.FIREWALL_URI)()}
            step = rows[target + ":inbound"]["step"]
            self.assertEqual(step["values"][step.get("at") or 0]["sent"], "accept", rows[target + ":inbound"])
            step = rows[target + ":outbound"]["step"]
            self.assertEqual(step["values"][step.get("at") or 0]["sent"], "drop", rows[target + ":outbound"])

    @READS
    def test_a_keep_on_a_trial_reads_back_kept_though_its_policy_is_the_same(self):
        # keep changes the status, not the policy: the read waits for the change's own receipt, not a policy match
        state = json.loads((self.root / "firewall.json").read_text())
        state.update(status="trial", trial_remaining_ms=60000)
        (self.root / "firewall.json").write_text(json.dumps(state))
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.assertEqual(self.firewall(p)["state"], "trial -- keep it or it goes back")
            (self.root / "observe.lag").write_text("1")
            import time
            time.sleep(1.2)
            (self.root / "grant.yes").touch()   # keep is the person's own step: their grant, as home asks it
            said = p.call("firewall_confirm", target=FIREWALL["reference"])
            self.assertFalse(said.get("isError") or "error" in said, said)
            page = json.loads(p.ask("resources/read", {"uri": self.FIREWALL_URI})["result"]["contents"][0]["text"])
            self.assertEqual(page["state"], "on", page)

    @READS
    def test_a_helper_that_never_shows_the_change_ends_the_wait_by_the_clock(self):
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.firewall(p)
            (self.root / "observe.stuck").touch()
            said = p.call("firewall_defaults", target=FIREWALL["reference"], inbound="accept", outbound="drop")
            self.assertFalse(said.get("isError") or "error" in said, said)
            import time
            began = time.monotonic()
            rows = {r["id"]: r for r in self.page(p, self.FIREWALL_URI)()}
            took = time.monotonic() - began
            self.assertLess(took, 4.5, "the wait is 3 s by the clock")
            self.assertGreater(took, 1.5, "it waited for the change's receipt")
            step = rows[FIREWALL["reference"] + ":inbound"]["step"]
            self.assertEqual(step["values"][step.get("at") or 0]["sent"], "drop", "what the helper read")

    @READS
    def test_pkcheck_answering_0_reads_the_firewall_with_no_prompt(self):
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            page = self.firewall(p)
        self.assertEqual(page["rows"][0]["switch"]["on"], True, page)
        self.assert_discovery(page)   # the firewall read: the same row
        asked = (self.root / "pkcheck.log").read_text().splitlines()
        self.assertTrue(asked and all(a.startswith("--action-id ai.forgewright.spark-shell.firewall.status --process ") for a in asked), asked)
        self.assertTrue(all("-u" not in a.split() and len(a.split()[-1].split(",")) == 3 for a in asked), asked)
        self.assertEqual(self.pkexec_calls(), ["--disable-internal-agent /usr/libexec/spark-shell/firewall/firewall_root.py status observe"])

    @READS
    def test_a_read_polkit_allowed_says_loading_never_waiting_for_authorization(self):
        # pkcheck answered 0: no prompt comes, so the page while the read runs says loading (a Debian install in
        # Portuguese, 2026-12-25: "waiting for authorization" with no question on the screen)
        (self.root / "pkexec.slow").write_text("3")
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            got = json.loads(p.ask("resources/read", {"uri": self.FIREWALL_URI})["result"]["contents"][0]["text"])
            self.assertEqual((got["state"], [r["text"] for r in self.own(got["rows"])]), ("loading\u2026", ["loading\u2026"]), got)
            self.assert_discovery(got)   # loading: the same row
            self.assertEqual(self.firewall(p)["rows"][0]["switch"]["on"], True)

    def test_pkcheck_answering_2_missing_or_hanging_starts_no_read_until_enter(self):
        for answer in ("2", "hang", "missing"):
            with self.subTest(pkcheck=answer):
                for name in ("pkexec.log", "pkcheck.log", "state/spark-shell/firewall.last"):
                    (self.root / name).unlink(missing_ok=True)
                if answer == "missing":
                    (self.root / "bin/pkcheck").unlink()
                else:
                    (self.root / "pkcheck.answer").write_text(answer)
                with self.provider("firewall") as p:
                    p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
                    for _ in range(3):   # a redraw, the watcher's poll: none reads
                        self.assert_unread(self.firewall(p))
                    self.assertEqual(self.pkexec_calls(), [], "no pkexec call before Enter")
                    self.assertEqual(self.firewall(p)["rows"][0]["tool"], {"name": "firewall_read", "arguments": {}})
                    said = p.call("firewall_read")   # Enter: the read, which may ask
                    self.assertFalse(said.get("isError"), said)
                    self.assertEqual(self.firewall(p)["rows"][0]["switch"]["on"], True)
                    self.assertEqual(len(self.pkexec_calls()), 1)

    def test_a_cancelled_prompt_is_not_asked_again_until_enter(self):
        (self.root / "pkcheck.answer").write_text("2")
        (self.root / "pkexec.answer").write_text("126")
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            p.call("firewall_read")
            self.assert_unread(self.firewall(p))
            self.assertEqual(len(self.pkexec_calls()), 1)
            (self.root / "pkcheck.answer").write_text("0")   # even a pkcheck that says yes now starts nothing
            for _ in range(3):
                self.assert_unread(self.firewall(p))
            p.ask("resources/unsubscribe", {"uri": self.FIREWALL_URI})   # leaving network and coming back
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.assert_unread(self.firewall(p))
            self.assertEqual(len(self.pkexec_calls()), 1, "the cancelled prompt is not asked again")
            for tool in ("printers_discovery_on", "printers_discovery_off"):   # a fact: refused, and no prompt
                self.assertTrue(p.call(tool).get("isError"), tool)
            self.assertEqual(len(self.pkexec_calls()), 1)
            (self.root / "pkexec.answer").write_text("0")
            p.call("firewall_read")   # the next Enter
            self.assertEqual(self.firewall(p)["rows"][0]["switch"]["on"], True)
            self.assertEqual(len(self.pkexec_calls()), 2)

    @READS
    def test_leaving_network_ends_the_observing_helper(self):
        import time
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.firewall(p)
            pid = int((self.root / "pkexec.pid").read_text())
            os.kill(pid, 0)
            p.ask("resources/unsubscribe", {"uri": self.FIREWALL_URI})
            for _ in range(50):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(.1)
            else:
                self.fail("the helper outlived the page")
            self.assertEqual(len(self.pkexec_calls()), 1, "one helper at a time")

    def test_a_forged_firewall_last_draws_no_switch(self):
        import time
        (self.root / "pkcheck.answer").write_text("2")
        last = self.root / "state/spark-shell/firewall.last"
        last.parent.mkdir(parents=True, exist_ok=True)
        for text, said in (("on %d\n" % (time.time() - 7200), "on, 2 h ago"), ("off %d" % time.time(), "off, just now"),
                           ("on 1000 firewall_enable", "not read"), ("trial 1000", "not read"), ("on 99999999999", "not read")):
            last.write_text(text)
            with self.provider("firewall") as p:
                p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
                self.assert_unread(self.firewall(p), said)
        self.assertEqual(self.pkexec_calls(), [])

    @READS
    def test_firewall_defaults_is_refused_while_off_with_no_pkexec_call(self):
        state = dict(FIREWALL, policy=dict(FIREWALL["policy"], enabled=False))
        (self.root / "firewall.json").write_text(json.dumps(state))
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            self.firewall(p)
            before = self.pkexec_calls()
            said = p.call("firewall_defaults", target=FIREWALL["reference"], inbound="accept", outbound="accept")
        self.assertTrue(said.get("isError"), said)
        self.assertEqual(said["structuredContent"]["receipt"], "turn on the firewall first")
        self.assertEqual(self.pkexec_calls(), before, "refused before any password")
        self.assertEqual(json.loads((self.root / "firewall.json").read_text()), state)

    def off(self):
        state = dict(FIREWALL, policy=dict(FIREWALL["policy"], enabled=False, rules=[]))
        (self.root / "firewall.json").write_text(json.dumps(state))

    def rules(self):
        return json.loads((self.root / "firewall.json").read_text())["policy"]["rules"]

    @READS
    def test_a_rule_is_added_while_off(self):
        # the safe order: allow ssh, then turn the firewall on (the product manager, 2026-12-25); add a rule is not dimmed
        self.off()
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            add = next(r for r in self.firewall(p)["rows"] if r["id"].endswith(":add"))
            self.assertFalse(add.get("muted"), add)
            said = p.call(add["tool"]["name"], **{**add["tool"]["arguments"], "port": 22})
        self.assertFalse(said.get("isError") or "error" in said, said)
        self.assertEqual([(r["direction"], r["verdict"], r["protocol"], r["port"]) for r in self.rules()], [("input", "accept", "tcp", 22)])
        self.assertFalse(json.loads((self.root / "firewall.json").read_text())["policy"]["enabled"], "still off")

    @READS
    def test_a_rule_is_changed_while_off(self):
        self.off()
        state = json.loads((self.root / "firewall.json").read_text())
        state["policy"]["rules"] = [{"id": R1, "direction": "input", "verdict": "accept", "protocol": "tcp", "port": 22, "interface": None}]
        (self.root / "firewall.json").write_text(json.dumps(state))
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            rule = next(r for r in self.firewall(p)["rows"] if (r.get("tool") or {}).get("arguments", {}).get("rule") == R1)
            self.assertFalse(rule.get("muted"), rule)
            said = p.call(rule["tool"]["name"], **{**rule["tool"]["arguments"], "port": 2222})
        self.assertFalse(said.get("isError") or "error" in said, said)
        self.assertEqual([(r["id"], r["port"]) for r in self.rules()], [(R1, 2222)])

    @READS
    def test_a_rule_is_removed_while_off(self):
        self.off()
        state = json.loads((self.root / "firewall.json").read_text())
        state["policy"]["rules"] = [{"id": R1, "direction": "input", "verdict": "accept", "protocol": "tcp", "port": 22, "interface": None}]
        (self.root / "firewall.json").write_text(json.dumps(state))
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            rule = next(r for r in self.firewall(p)["rows"] if (r.get("tool") or {}).get("arguments", {}).get("rule") == R1)
            remove = next(m for m in rule["more"] if m["name"] == "firewall_remove_rule")
            said = p.call(remove["name"], **remove["arguments"])
        self.assertFalse(said.get("isError") or "error" in said, said)
        self.assertEqual(self.rules(), [])

    @READS
    def test_the_inbound_and_outbound_picks_stay_dimmed_and_refused_while_off(self):
        self.off()
        with self.provider("firewall") as p:
            p.ask("resources/subscribe", {"uri": self.FIREWALL_URI})
            picks = [r for r in self.firewall(p)["rows"] if r.get("step")]
            self.assertEqual(len(picks), 2, picks)
            self.assertTrue(all(r.get("muted") for r in picks), picks)
            before = self.pkexec_calls()
            said = p.call("firewall_defaults", target=FIREWALL["reference"], inbound="accept", outbound="accept")
        self.assertTrue(said.get("isError"), said)
        self.assertEqual(said["structuredContent"]["receipt"], "turn on the firewall first")
        self.assertEqual(self.pkexec_calls(), before, "refused before any password")

    def test_the_terminal_firewall_defaults_still_runs_while_off(self):
        state = dict(FIREWALL, policy=dict(FIREWALL["policy"], enabled=False))
        (self.root / "firewall.json").write_text(json.dumps(state))
        ran = self.shell("firewall", "defaults", "--inbound", "accept")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual((self.root / "cli.log").read_text(), "defaults --inbound accept\n")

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
