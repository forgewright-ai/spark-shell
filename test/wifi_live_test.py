#!/usr/bin/env python3
"""wpa_supplicant joins for this session: exact AP, no saving, guarded undo."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_profiles_test import wifi
sys.modules["wifi_profiles"] = wifi
import wifi_join
import wifi_live
import wifi_session

IFACE = "/fi/w1/wpa_supplicant1/Interfaces/1"


class Supplicant(wifi.Profiles):
    """One interface, three BSSs (two named Cafe, one cafe) and two saved blocks."""
    def __init__(self):
        self.manager, self.device, self.service = "wpa_cli", "wlan0", wifi.WPA
        self.bus_id, self.owner = "a" * 32, ":1.7"
        self.bus = SimpleNamespace(get_name_owner=lambda _: self.owner,
                                   add_signal_receiver=lambda *a, **k: SimpleNamespace(remove=lambda: None))
        self.dbus = SimpleNamespace(ObjectPath=str, ByteArray=bytes, Int32=int,
                                    Dictionary=lambda value, **_: dict(value))
        self.device_path = IFACE
        self.bss = {IFACE + "/BSSs/" + str(i): {"SSID": ssid, "BSSID": bytes([2, 0, 0, 0, 0, i]), "Signal": -40,
                    "Mode": "infrastructure", "Privacy": True, "RSN": {"KeyMgmt": ["wpa-psk"]}, "WPA": {"KeyMgmt": []}}
                    for i, ssid in enumerate((b"Cafe", b"Cafe", b"cafe"))}
        self.blocks = {0: {"ssid": "Home", "bssid": "any", "enabled": True, "id_str": ""},
                       1: {"ssid": "Work", "bssid": "any", "enabled": True, "id_str": ""}}
        self.next_id = 2
        self.current, self.current_bss, self.state = IFACE + "/Networks/0", IFACE + "/BSSs/9", "completed"
        self.bss[IFACE + "/BSSs/9"] = {"SSID": b"Home", "BSSID": bytes([2, 0, 0, 0, 0, 9]), "Signal": -30,
                                       "Mode": "infrastructure", "Privacy": True, "RSN": {"KeyMgmt": ["wpa-psk"]}}
        self.calls, self.added, self.reject = [], [], None
        self.observer = wifi_session.Lifetime(self, "a" * 32)

    def path(self, number):
        return IFACE + "/Networks/" + str(number)

    def get(self, path, interface, name):
        return {"State": self.state, "CurrentNetwork": self.current, "CurrentBSS": self.current_bss,
                "BSSs": [p for p in self.bss if not p.endswith("/9")],
                "Networks": [self.path(n) for n in self.blocks]}[name]

    def call(self, path, interface, method, *args):
        if method == "GetInterface":
            return IFACE
        if method == "GetAll":
            return dict(self.bss[path])
        self.calls.append(method)
        if method == "AddNetwork":
            values = dict(args[0])
            self.added.append(values)
            number, self.next_id = self.next_id, self.next_id + 1
            self.blocks[number] = {"ssid": bytes(values["ssid"]).decode(), "bssid": values.get("bssid", "any"),
                                   "enabled": False, "id_str": values["id_str"]}
            self.observer.changed(self.path(number))
            return self.path(number)
        if method == "SelectNetwork":
            chosen = int(args[0].rsplit("/", 1)[1])
            if not self.blocks[chosen]["id_str"] and not getattr(self, "by_id", False):
                # wpa_supplicant 2.12 lists blocks loaded from its file without
                # D-Bus objects; only blocks added over D-Bus have one.
                raise wifi.Refused("UnknownMethod", "unconfirmed")
            for number, block in self.blocks.items():
                block["enabled"] = number == chosen
            self.current = args[0]
            if self.reject and self.blocks[chosen]["ssid"] != "Home":
                self.current_bss = self.reject
            elif self.blocks[chosen]["ssid"] == "Home":
                self.current_bss = IFACE + "/BSSs/9"
            else:
                wanted = self.blocks[chosen]["bssid"]
                self.current_bss = next(p for p, v in self.bss.items() if wanted == "any" and v["SSID"].decode() == self.blocks[chosen]["ssid"]
                                        or ":".join("%02x" % b for b in v["BSSID"]) == wanted)
            self.state = "completed"
            return None
        if method == "RemoveNetwork":
            number = int(args[0].rsplit("/", 1)[1])
            del self.blocks[number]
            if self.current == args[0]:
                self.current, self.current_bss, self.state = "/", "/", "disconnected"
            self.observer.changed(args[0])
            return None
        if method == "Set":
            raise wifi.Refused("UnknownMethod", "unconfirmed")
        if method == "Disconnect":
            self.current, self.current_bss, self.state = "/", "/", "disconnected"
            return None
        raise AssertionError("unexpected native operation: " + method)

    def command(self, args, **kwargs):
        if args[3] == "list_networks":
            return SimpleNamespace(stdout="network id / ssid / bssid / flags\n" + "".join(
                "%d\t%s\t%s\t%s\n" % (n, b["ssid"], b["bssid"], ("[CURRENT]" if self.path(n) == self.current else "")
                                      + ("" if b["enabled"] else "[DISABLED]")) for n, b in self.blocks.items()))
        if args[3] in ("select_network", "enable_network", "disable_network"):
            self.calls.append(args[3])
            number = int(args[4])
            if args[3] == "select_network":
                self.by_id = True
                try:
                    self.call(IFACE, "", "SelectNetwork", self.path(number))
                finally:
                    self.by_id = False
                self.calls.pop()
            else:
                self.blocks[number]["enabled"] = args[3] == "enable_network"
            return SimpleNamespace(stdout="OK\n")
        if args[3] == "get_network":
            block = self.blocks.get(int(args[4]))
            return SimpleNamespace(stdout='"%s"\n' % block["id_str"] if block and block["id_str"] else "FAIL\n")
        raise AssertionError(args)


class LiveJoins(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.native = Supplicant()
        self.addCleanup(self.native.observer.close)
        stub = patch.object(wifi_live.subprocess, "run", self.native.command)
        stub.start()
        self.addCleanup(stub.stop)
        self.password = "synthetic password for this test"

    def receipt(self):
        files = list(self.folder.glob("*.json"))
        self.assertEqual(len(files), 1)
        return files[0].stem, files[0].read_text()

    def test_duplicate_and_case_colliding_access_points_keep_distinct_targets(self):
        rows = self.native.around()
        self.assertEqual([r["name"] for r in rows], ["Cafe", "Cafe", "cafe"])
        self.assertEqual(len({r["id"] for r in rows}), 3)
        self.assertTrue(all(r["mutable"] and r["security"] == "wpa2" for r in rows))

    def test_join_pins_the_bssid_never_saves_and_undo_restores_the_previous_network(self):
        target = self.native.around()[1]
        result = wifi_join.connect(self.native, self.folder, target["id"], self.password)
        self.assertEqual(result["status"], "succeeded")
        self.assertIn("not saved", result["receipt"])
        added = self.native.added[0]
        self.assertEqual((added["bssid"], added["key_mgmt"], added["ieee80211w"]), ("02:00:00:00:00:01", "WPA-PSK", 1))
        self.assertEqual(self.native.current_bss, IFACE + "/BSSs/1")
        self.assertNotIn("SaveConfig", self.native.calls)
        token, text = self.receipt()
        self.assertNotIn(self.password, text)
        self.assertFalse(self.native.blocks[1]["enabled"], "selection pauses the other blocks in memory")
        result = wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(sorted(self.native.blocks), [0, 1])
        self.assertTrue(all(b["enabled"] for b in self.native.blocks.values()))
        self.assertEqual((self.native.state, self.native.current), ("completed", IFACE + "/Networks/0"))

    def test_hidden_wpa3_join_requires_sae_and_never_accepts_a_downgrade(self):
        self.native.bss[IFACE + "/BSSs/5"] = {"SSID": b"Lab", "BSSID": bytes([2, 0, 0, 0, 0, 5]), "Signal": -50,
                                              "Mode": "infrastructure", "Privacy": True, "RSN": {"KeyMgmt": ["wpa-psk"]}}
        self.native.reject = IFACE + "/BSSs/5"
        radio = self.native.interface()
        with self.assertRaises(wifi.Refused) as error:
            wifi_join.connect(self.native, self.folder, radio["id"], self.password, {"name": "Lab", "security": "wpa3"})
        self.assertIn("restored", str(error.exception))
        added = self.native.added[0]
        self.assertEqual((added["key_mgmt"], added["ieee80211w"], added["scan_ssid"]), ("SAE", 2, 1))
        self.assertNotIn("bssid", added)
        self.assertEqual(sorted(self.native.blocks), [0, 1])
        self.assertTrue(all(b["enabled"] for b in self.native.blocks.values()))

    def test_raw_key_and_invalid_credentials_are_checked_before_any_native_write(self):
        target = self.native.around()[0]["id"]
        for bad in ("short", "x" * 64, "line\nbreak"):
            with self.assertRaises(wifi.Refused):
                wifi_join.connect(self.native, self.folder, target, bad)
        self.assertEqual(self.native.calls, [])
        wifi_join.connect(self.native, self.folder, target, "ab" * 32)
        self.assertEqual(self.native.added[0]["psk"], bytes.fromhex("ab" * 32))

    def test_reload_reusing_the_created_path_is_never_removed_by_undo(self):
        wifi_join.connect(self.native, self.folder, self.native.around()[0]["id"], self.password)
        token, _ = self.receipt()
        # A reload rebuilt the blocks from the file; one reuses our number.
        self.native.blocks = {0: {"ssid": "Home", "bssid": "any", "enabled": True, "id_str": ""},
                              1: {"ssid": "Work", "bssid": "any", "enabled": True, "id_str": ""},
                              2: {"ssid": "Cafe", "bssid": "any", "enabled": True, "id_str": ""}}
        self.native.current, self.native.state = IFACE + "/Networks/0", "completed"
        self.native.calls.clear()
        with self.assertRaises(wifi.Refused) as error:
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertEqual(self.native.calls, [])
        self.assertIn(2, self.native.blocks)

    def joined(self):
        wifi_join.connect(self.native, self.folder, self.native.around()[1]["id"], self.password)
        token, _ = self.receipt()
        return lambda: wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))

    def test_undo_after_a_daemon_restart_changes_nothing(self):
        undo = self.joined()
        count = len(self.native.calls)
        self.native.owner = ":1.8"
        with self.assertRaisesRegex(wifi.Refused, "interface changed"):
            undo()
        self.assertEqual(self.native.calls[count:], [])

    def test_a_block_without_this_joins_marker_is_never_selected(self):
        call = self.native.call
        def unmarked(path, interface, method, *args):
            value = call(path, interface, method, *args)
            if method == "AddNetwork":
                self.native.blocks[int(value.rsplit("/", 1)[1])]["id_str"] = "other"
            return value
        with patch.object(self.native, "call", unmarked), self.assertRaises(wifi.Refused):
            wifi_join.connect(self.native, self.folder, self.native.around()[1]["id"], self.password)
        self.assertNotIn("SelectNetwork", self.native.calls)

    def test_an_ignored_removal_is_not_reported_as_recovered(self):
        undo = self.joined()
        call = self.native.call
        def ignored(path, interface, method, *args):
            if method == "RemoveNetwork":
                self.native.calls.append(method)
                return None
            return call(path, interface, method, *args)
        with patch.object(self.native, "call", ignored), self.assertRaisesRegex(wifi.Refused, "removal was not confirmed"):
            undo()

    def test_another_active_network_is_left_unchanged_by_recovery(self):
        wifi_join.connect(self.native, self.folder, self.native.around()[0]["id"], self.password)
        token, _ = self.receipt()
        self.native.current = IFACE + "/Networks/1"
        self.native.calls.clear()
        with self.assertRaises(wifi.Refused):
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(self.native.calls, [])

    def test_saved_blocks_refuse_changes_with_the_session_only_message(self):
        held = self.native.snapshot()[0]
        for action in ("connect", "forget"):
            with self.assertRaises(wifi.Refused) as error:
                self.native.act(action, held["id"])
            self.assertIn("this session only", str(error.exception))
        self.assertEqual(self.native.calls, [])

    def test_receipt_of_one_manager_never_recovers_on_another(self):
        wifi_join.connect(self.native, self.folder, self.native.around()[0]["id"], self.password)
        token, _ = self.receipt()
        record = wifi_join.load(self.folder, token)
        self.native.manager = "nmcli"
        with self.assertRaises(wifi.Refused):
            wifi_join.recover(self.native, self.folder, token, record)
        self.assertEqual(json.loads((self.folder / (token + ".json")).read_text())["phase"], "ready")


if __name__ == "__main__":
    unittest.main()
