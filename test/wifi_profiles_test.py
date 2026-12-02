#!/usr/bin/env python3
"""Saved profile identity and native readback without radios or credentials."""
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wifi_profiles", REPO / "lib/wifi_profiles.py")
wifi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wifi)
sys.path.insert(0, str(REPO / "test"))
import provider_acceptance
from display_test import Provider


class NativeFixture(wifi.Profiles):
    def __init__(self, manager):
        self.manager, self.device = manager, "wlan0"
        self.service = {"nmcli": wifi.NM, "wpa_cli": wifi.WPA, "iwctl": wifi.IWD}[manager]
        self.bus_id = "a" * 32
        self.owner, self.current_owner = ":1.7", ":1.7"
        self.bus = SimpleNamespace(get_name_owner=lambda _: self.current_owner)
        self.dbus = SimpleNamespace(ObjectPath=str)
        self.device_path = "/device/1"
        self.entries = [{"path": "/device/1/Networks/" + str(i), "uuid": "uuid-" + str(i),
                         "name": "Cafe", "ssid": b"Cafe", "bssid": "any"} for i in range(2)]
        self.active, self.mutations = "", []
        self.unreadable, self.noop, self.save = False, False, "OK\n"

    def get(self, path, interface, name):
        if self.unreadable:
            raise wifi.Refused("unreadable", "unconfirmed")
        return {"PermHwAddress": "00:11:22:33:44:55", "ActiveConnection": "/active" if self.active else "/",
                "Connection": self.active, "State": "completed" if self.manager == "wpa_cli" else 2,
                "Networks": [e["path"] for e in self.entries], "CurrentNetwork": self.active or "/"}[name]

    def call(self, path, interface, method, *args):
        if self.unreadable:
            raise wifi.Refused("unreadable", "unconfirmed")
        if method in ("GetDeviceByIpIface", "GetInterface"):
            return self.device_path
        if method == "ListConnections":
            return [e["path"] for e in self.entries]
        if method == "GetSettings":
            entry = next(e for e in self.entries if e["path"] == path)
            return {"connection": {"uuid": entry["uuid"], "id": entry["name"], "type": "802-11-wireless"},
                    "802-11-wireless": {"ssid": entry["ssid"]},
                    "802-11-wireless-security": {"key-mgmt": "wpa-eap"}}
        if method == "GetManagedObjects":
            result = {self.device_path: {wifi.IWD + ".Device": {"Name": self.device, "Address": "00:11:22:33:44:55"},
                wifi.IWD + ".Station": {"State": "connected" if self.active else "disconnected", "ConnectedNetwork": self.active + "/visible"}}}
            for entry in self.entries:
                result[entry["path"]] = {wifi.IWD + ".KnownNetwork": {"Name": entry["name"], "Type": "psk"}}
                result[entry["path"] + "/visible"] = {wifi.IWD + ".Network": {
                    "KnownNetwork": entry["path"], "Device": self.device_path}}
            return result
        self.mutations.append((path, interface, method, args))
        if self.noop:
            return
        if method in ("Delete", "Forget", "RemoveNetwork"):
            chosen = args[0] if method == "RemoveNetwork" else path
            self.entries = [e for e in self.entries if e["path"] != chosen]
        elif method in ("ActivateConnection", "SelectNetwork", "Connect"):
            self.active = path.removesuffix("/visible") if method == "Connect" else args[0]
        elif method in ("DeactivateConnection", "Disconnect"):
            self.active = ""
        elif method == "SaveConfig":
            if self.save != "OK\n":
                raise wifi.Refused("configuration write refused")
        else:
            raise AssertionError("unexpected native operation: " + method)

    def command(self, args, **kwargs):
        if args[-1] == "list_networks":
            output = "network id / ssid / bssid / flags\n" + "".join(
                e["path"].split("/")[-1] + "\t" + e["name"] + "\t" + e["bssid"] + "\t\n" for e in self.entries)
            return SimpleNamespace(stdout=output)
        if args[-1] == "save_config":
            return SimpleNamespace(stdout=self.save)
        raise AssertionError(args)


class RadioFixture(NativeFixture):
    def __init__(self):
        super().__init__("nmcli")
        self.points = {"/ap/" + str(i): {"Ssid": ssid, "HwAddress": "02:00:00:00:00:0" + str(i),
            "Flags": 1, "WpaFlags": 0, "RsnFlags": 0x100, "Mode": 2, "Strength": 70}
            for i, ssid in enumerate((b"Cafe", b"Cafe", b"cafe"))}
        self.ap = "/"

    def get(self, path, interface, name):
        if name == "ActiveAccessPoint":
            return self.ap
        if name == "State" and interface == wifi.NM + ".Device":
            return 100 if self.active else 30
        return super().get(path, interface, name)

    def call(self, path, interface, method, *args):
        if method == "GetAllAccessPoints":
            return list(self.points)
        if method == "GetAll" and args == (wifi.NM + ".AccessPoint",):
            return self.points[path].copy()
        return super().call(path, interface, method, *args)


class AccessPoints(unittest.TestCase):
    def test_identical_names_and_case_collisions_retain_distinct_access_points(self):
        native = RadioFixture()
        rows = native.around()
        self.assertEqual([r["name"] for r in rows], ["Cafe", "Cafe", "cafe"])
        self.assertEqual(len({r["id"] for r in rows}), 3)
        for row in rows:
            self.assertEqual(native.selected(row["id"])["native"], row["native"])
            self.assertFalse(row["mutable"], "unobserved discovery never grants mutation")
        for name in ("Cafe", "cafe", "/ap/0", "02:00:00:00:00:00"):
            with self.assertRaises(wifi.Refused):
                native.selected(name)

    def test_strength_changes_preserve_identity_but_security_and_bytes_do_not(self):
        native = RadioFixture()
        held = native.around()[0]["id"]
        native.points["/ap/0"]["Strength"] = 21
        self.assertEqual(native.selected(held)["strength"], 21)
        for key, value in (("RsnFlags", 0x400), ("Ssid", b"different"), ("HwAddress", "02:00:00:00:00:ff")):
            before = native.points["/ap/0"][key]
            native.points["/ap/0"][key] = value
            with self.assertRaises(wifi.Refused):
                native.selected(held)
            native.points["/ap/0"][key] = before

    def test_connected_state_requires_the_exact_ap_and_active_device(self):
        native = RadioFixture()
        native.ap, native.active = "/ap/1", "/profile/1"
        self.assertEqual([r["connected"] for r in native.around()], [False, True, False])
        native.active = ""
        self.assertFalse(any(r["connected"] for r in native.around()))

    def test_untrusted_or_incomplete_radio_data_never_issues_a_mutable_target(self):
        native = RadioFixture()
        native.points["/ap/0"]["Ssid"] = b"\xff\nCafe"
        held = native.around()[0]
        self.assertEqual(held["ssid_hex"], b"\xff\nCafe".hex())
        native.points["/ap/0"]["Ssid"] = b"x" * 33
        with self.assertRaises(wifi.Refused):
            native.around()
        native.points["/ap/0"]["Ssid"] = b"Cafe"
        native.points["/ap/0"]["HwAddress"] = "not an address"
        with self.assertRaises(wifi.Refused):
            native.around()


class Profiles(unittest.TestCase):
    def fixture(self, manager):
        native = NativeFixture(manager)
        stub = patch.object(wifi.subprocess, "run", native.command)
        stub.start()
        self.addCleanup(stub.stop)
        return native

    def test_identical_names_are_independently_selectable_and_removable(self):
        for manager in ("nmcli",):
            with self.subTest(manager=manager):
                native = self.fixture(manager)
                first, second = native.snapshot()
                self.assertNotEqual(first["id"], second["id"])
                self.assertEqual(native.act("connect", second["id"])["status"], "succeeded")
                self.assertEqual(native.active, second["path"])
                self.assertEqual(native.act("disconnect", second["id"])["status"], "succeeded")
                self.assertEqual(native.act("forget", second["id"])["status"], "succeeded")
                self.assertEqual([r["id"] for r in native.snapshot()], [first["id"]])

    def test_names_case_collisions_and_native_handles_are_not_selection_tokens(self):
        for manager in ("nmcli", "wpa_cli", "iwctl"):
            native = self.fixture(manager)
            native.entries[1]["name"] = "cafe"
            for target in ("Cafe", "cafe", "uuid-1", "/device/1/Networks/1"):
                with self.assertRaises(wifi.Refused):
                    native.act("forget", target)
            self.assertEqual(native.mutations, [])

    def test_service_restart_and_object_path_reuse_invalidate_old_selection(self):
        for manager in ("nmcli", "wpa_cli", "iwctl"):
            native = self.fixture(manager)
            target = native.snapshot()[1]["id"]
            native.owner = native.current_owner = ":1.8"
            with self.assertRaises(wifi.Refused):
                native.act("forget", target)
            self.assertEqual(native.mutations, [])

    def test_recreated_uuid_with_a_new_native_object_is_not_the_selected_profile(self):
        native = self.fixture("nmcli")
        target = native.snapshot()[1]["id"]
        native.entries[1]["path"] = "/device/1/Networks/9"
        with self.assertRaises(wifi.Refused):
            native.act("forget", target)
        self.assertEqual(native.mutations, [])

    def test_disappearance_after_first_validation_stops_before_mutation(self):
        native = self.fixture("nmcli")
        target = native.snapshot()[1]["id"]
        original = native.selected
        def disappear(value):
            selected = original(value)
            native.entries.pop()
            return selected
        with patch.object(native, "selected", disappear), self.assertRaises(wifi.Refused):
            native.act("forget", target)
        self.assertEqual(native.mutations, [])

    def test_reusable_native_paths_refuse_mutation_without_lifetime_tracking(self):
        for manager in ("wpa_cli", "iwctl"):
            native = self.fixture(manager)
            selected = native.snapshot()[1]
            native.entries[1] = dict(native.entries[1])  # deleted and recreated, identical public fields
            for action in ("connect", "disconnect", "forget"):
                with self.assertRaises(wifi.Refused):
                    native.act(action, selected["id"])
            self.assertFalse(selected["mutable"])
            self.assertEqual(native.mutations, [])

    def test_bus_restart_invalidates_repeated_unique_owner_and_object_paths(self):
        native = self.fixture("nmcli")
        selected = native.snapshot()[1]["id"]
        native.bus_id = "b" * 32
        with self.assertRaises(wifi.Refused):
            native.act("forget", selected)
        self.assertEqual(native.mutations, [])

    def test_native_success_without_readback_is_unconfirmed(self):
        native = self.fixture("nmcli")
        native.noop = True
        with patch.object(wifi.time, "monotonic", side_effect=[0, 21]), self.assertRaises(wifi.Refused) as error:
            native.act("forget", native.snapshot()[1]["id"])
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertEqual(len(native.entries), 2)

    def test_disconnected_stale_row_cannot_disconnect_the_other_profile(self):
        native = self.fixture("nmcli")
        first, second = native.snapshot()
        native.active = first["path"]
        with self.assertRaises(wifi.Refused):
            native.act("disconnect", second["id"])
        self.assertEqual(native.active, first["path"])
        self.assertEqual(native.mutations, [])


class ProviderProfiles(unittest.TestCase):
    def setUp(self):
        provider_acceptance.Providers.setUp(self)
        self.bins = self.home / "bin"
        self.bins.mkdir()
        iface = self.home / "sys/class/net/wlan0"
        (iface / "wireless").mkdir(parents=True)
        for name, value in {"type": "1", "carrier": "1", "operstate": "up"}.items():
            (iface / name).write_text(value)
        self.fixture = self.home / "wifi.json"
        native = NativeFixture("nmcli")
        self.fixture.write_text(json.dumps({"entries": [dict(e, ssid=e["ssid"].hex()) for e in native.entries], "active": "", "owner": ":1.7"}))
        self.env.update(PATH=str(self.bins) + os.pathsep + self.env["PATH"], SPARK_SHELL_SYS=str(self.home / "sys"),
                        WIFI_PROFILE_FIXTURE=str(self.fixture), WIFI_PROFILE_REPO=str(REPO))
        programs = {
            "uname": "#!/bin/sh\necho Linux\n", "ip": "#!/bin/sh\nexit 0\n",
            "nmcli": "#!" + sys.executable + "\n" + '''import json,os,sys
from pathlib import Path
a=sys.argv[1:]; state=json.loads(Path(os.environ['WIFI_PROFILE_FIXTURE']).read_text())
if a == ['-t','-f','RUNNING','general']: print('running')
elif a[:2] == ['-g','GENERAL.NM-MANAGED']: print('yes')
elif 'UUID,NAME,TYPE' in a:
 for e in state['entries']: print(e['uuid']+':'+e['name']+':802-11-wireless')
elif 'IN-USE,SSID' in a:
 if state.get('joined'): print('*:'+state['joined'])
 for e in state['entries']:
  if e['path']==state['active']: print('*:'+e['name'])
elif 'SIGNAL,SECURITY,SSID' in a: print(state.get('scan','80:WPA2:Cafe'))
elif 'wifi' in a and 'connect' in a:
 state['joined']=a[a.index('connect')+1]
 Path(os.environ['WIFI_PROFILE_FIXTURE']).write_text(json.dumps(state))
else: raise SystemExit(1)
''',
            "python3": "#!" + sys.executable + "\n" + '''import json,os,sys
from pathlib import Path
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/wifi_profiles.py'):
 sys.path.insert(0,os.environ['WIFI_PROFILE_REPO']+'/test')
 from wifi_profiles_test import NativeFixture,wifi
 p=Path(os.environ['WIFI_PROFILE_FIXTURE']); state=json.loads(p.read_text())
 native=NativeFixture(sys.argv[2]); native.entries=[dict(e,ssid=bytes.fromhex(e['ssid'])) for e in state['entries']]
 native.owner=native.current_owner=state['owner']; native.active=state['active']
 try:
  result=native.snapshot() if sys.argv[4]=='list' else native.selected(sys.argv[5]) if sys.argv[4]=='show' else native.act(sys.argv[4],sys.argv[5])
  if sys.argv[4] not in ('list','show'):
   p.write_text(json.dumps({'entries':[dict(e,ssid=e['ssid'].hex()) for e in native.entries],'active':native.active,'owner':native.owner}))
   with p.with_suffix('.calls').open('a') as output: output.write(json.dumps(native.mutations)+'\\n')
  print(json.dumps(result)); raise SystemExit(0)
 except wifi.Refused as error:
  print(json.dumps({'status':error.status,'receipt':str(error)})); raise SystemExit(1)
os.execv(sys.executable,[sys.executable,*sys.argv[1:]])
'''}
        for name, text in programs.items():
            path = self.bins / name
            path.write_text(text)
            path.chmod(0o755)

    def test_duplicate_profiles_keep_identity_through_rows_page_and_removal(self):
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            profiles = [r for r in rows if (r.get("tool") or {}).get("name") == "wifi_connect"]
            self.assertEqual(len(profiles), 2, rows)
            first, second = [r["tool"]["arguments"]["name"] for r in profiles]
            self.assertNotEqual(first, second)
            self.assertEqual(profiles[1]["more"][0]["arguments"]["name"], second)
            page = provider.ask("resources/read", {"uri": profiles[1]["page"]})
            self.assertNotIn("error", page)
            result = provider.call("wifi_forget", name=second)
            self.assertFalse(result.get("isError") or result.get("error"), result)
            self.assertEqual([e["uuid"] for e in json.loads(self.fixture.read_text())["entries"]], ["uuid-0"])

    def test_profile_label_cannot_hide_credentials_or_redirect_a_scanned_ssid(self):
        state = json.loads(self.fixture.read_text())
        state["entries"] = [dict(state["entries"][0], ssid=b"Office".hex())]
        self.fixture.write_text(json.dumps(state))
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            scan = next(r["tool"] for r in rows if (r.get("tool") or {}).get("arguments", {}).get("name") == "Cafe")
            self.assertIn("password", scan.get("ask", []), scan)
            result = provider.call("wifi_connect", name="Cafe")
            self.assertTrue(result.get("isError") or result.get("error"), result)
            self.assertFalse(self.fixture.with_suffix(".calls").exists())
            self.assertEqual(json.loads(self.fixture.read_text())["active"], "")

    def test_wifi_prefix_is_an_ssid_for_open_secured_and_hidden_joins(self):
        for security in ("", "WPA2", "hidden"):
            with self.subTest(security=security):
                state = json.loads(self.fixture.read_text())
                for cache in (self.home / "state").rglob("wifi.scan*"):
                    if cache.is_file():
                        cache.unlink()
                state["scan"] = "80:" + security + ":wifi:guest"
                state.pop("joined", None)
                self.fixture.write_text(json.dumps(state))
                with Provider(self, section="wifi") as provider:
                    rows = provider.rows("spark-shell://wifi/rows")["rows"]
                    scan = next(r for r in rows if (r.get("tool") or {}).get("arguments", {}).get("name") == "wifi:guest")
                    self.assertEqual("password" in scan["tool"].get("ask", []), bool(security))
                    self.assertNotIn("error", provider.ask("resources/read", {"uri": scan["page"]}))
                    result = provider.call("wifi_hidden" if security == "hidden" else "wifi_connect", name="wifi:guest", **({"password":"synthetic-secret"} if security else {}))
                    self.assertFalse(result.get("isError") or result.get("error"), result)
                    self.assertEqual(json.loads(self.fixture.read_text())["joined"], "wifi:guest")
                    self.assertNotIn("synthetic-secret", json.dumps(result))

    def test_old_selection_cannot_delete_reused_profile_after_native_restart(self):
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            target = next(r["tool"]["arguments"]["name"] for r in rows if (r.get("tool") or {}).get("name") == "wifi_connect")
            data = json.loads(self.fixture.read_text())
            data["owner"] = ":1.8"
            self.fixture.write_text(json.dumps(data))
            result = provider.call("wifi_forget", name=target)
            self.assertTrue(result.get("isError") or result.get("error"), result)
            self.assertFalse(self.fixture.with_suffix(".calls").exists())


if __name__ == "__main__":
    unittest.main()
