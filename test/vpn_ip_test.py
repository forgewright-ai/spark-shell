#!/usr/bin/env python3
"""VPN IP contracts, guarded recovery and preservation of native policy."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vpn_test import Native, KEY, SECRET, vpn
from vpn_contract import normalize
from vpn_session import Executor


class IP(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        env = patch.dict(os.environ, XDG_STATE_HOME=self.folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.native = Native()
        self.addCleanup(self.native.observer.close)
        dbus = patch.dict(sys.modules, dbus=self.native.dbus)
        dbus.start()
        self.addCleanup(dbus.stop)
        self.executor = Executor(self.native, self.native.observer)

    def act(self, tool, value, index=0):
        selected = self.native.snapshot()[index]["id"]
        request = normalize(tool, {"profile": selected, **value})
        return self.executor.dispatch(request, lambda: False)

    def test_both_address_families_restore_labels_and_preserve_routes_dns_and_credentials(self):
        for family in (4, 6):
            with self.subTest(family=family):
                entry = self.native.entries["/profile/0"]
                group = entry["settings"]["ipv4"]
                group["address-data"][0]["label"] = "vpn0:original"
                original = copy.deepcopy(entry["settings"])
                result = self.act("vpn_address", {"family": "ipv"+str(family), "method": "manual",
                    "addresses": "198.51.100.10/24" if family == 4 else "2001:db8::10/64", "gateway": "none"})
                changed = entry["settings"]["ipv"+str(family)]
                self.assertEqual(changed["method"], "manual")
                self.assertEqual(changed["address-data"][0]["prefix"], 24 if family == 4 else 64)
                self.assertEqual(entry["settings"]["vpn"], original["vpn"])
                self.native.restore(result["undo"])
                for key in ("ipv4", "ipv6"):
                    self.assertEqual(vpn_ip_fields(entry["settings"][key]), vpn_ip_fields(original[key]))
                self.assertNotIn(SECRET, "".join(p.read_text() for p in Path(self.folder.name).rglob("*.json")))

    def test_routes_and_default_policy_restore_only_the_selected_family(self):
        entry = self.native.entries["/profile/1"]
        entry["settings"]["ipv6"]["route-data"] = [{"dest": "2001:db8:1::", "prefix": 64, "next-hop": "fe80::1"}]
        before = copy.deepcopy(entry["settings"])
        result = self.act("vpn_routes", {"family": "ipv6", "automatic": False, "default_route": False,
            "routes": [{"destination": "2001:db8:2::/64", "gateway": "fe80::2", "metric": 500}]}, index=1)
        self.assertEqual(entry["settings"]["ipv6"]["route-data"],
                         [{"dest": "2001:db8:2::", "prefix": 64, "next-hop": "fe80::2", "metric": 500}])
        self.assertTrue(entry["settings"]["ipv6"]["never-default"])
        entry["settings"]["ipv4"]["route-metric"] = 70
        entry["settings"]["ipv6"]["route-metric"] = 71
        entry["version"] += 1
        self.native.restore(result["undo"])
        self.assertEqual(entry["settings"]["ipv6"]["route-data"], before["ipv6"]["route-data"])
        self.assertEqual(entry["settings"]["ipv4"]["route-metric"], 70)
        self.assertEqual(entry["settings"]["ipv6"]["route-metric"], 71)

    def test_wireguard_allowed_networks_bind_the_public_peer_and_preserve_other_peers(self):
        entry = self.native.entries["/profile/0"]
        peers = entry["settings"]["wireguard"]["peers"]
        other = {"public-key": "AgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgI=", "allowed-ips": ["2001:db8:1::/64"]}
        peers.append(other)
        original = copy.deepcopy(peers)
        result = self.act("vpn_wireguard_routes", {"peer": KEY, "networks": "0.0.0.0/0,::/0"})
        after = entry["settings"]["wireguard"]["peers"]
        self.assertEqual(after[0]["allowed-ips"], ["0.0.0.0/0", "::/0"])
        self.assertEqual(after[1], other)
        self.assertEqual(after[0]["preshared-key-flags"], 1)
        self.native.restore(result["undo"])
        self.assertEqual(entry["settings"]["wireguard"]["peers"], original)

    def test_external_edits_and_interruption_use_existing_guarded_receipts(self):
        args = {"family": "ipv4", "automatic": False, "default_route": False, "routes": []}
        update = self.native.update
        def interrupted(*values):
            update(*values)
            raise SystemExit(143)
        with patch.object(self.native, "update", side_effect=interrupted), self.assertRaises(SystemExit):
            self.act("vpn_routes", args)
        receipt = next(Path(self.folder.name).rglob("*.json"))
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, "d"*32)
        self.addCleanup(self.native.observer.close)
        self.executor = Executor(self.native, self.native.observer)
        self.assertEqual(self.native.restore("vpn-recovery:"+receipt.stem)["status"], "succeeded")
        result = self.act("vpn_routes", args)
        entry = self.native.entries["/profile/0"]
        entry["settings"]["ipv4"]["route-data"] = [{"dest": "203.0.113.0", "prefix": 24}]
        entry["version"] += 1
        with self.assertRaises(vpn.Refused):
            self.native.restore(result["undo"])
        self.assertEqual(entry["settings"]["ipv4"]["route-data"], [{"dest": "203.0.113.0", "prefix": 24}])

    def test_invalid_or_unknown_fields_refuse_the_whole_request(self):
        valid = {"family": "ipv6", "automatic": True, "default_route": True,
            "routes": [{"destination": "2001:db8:1::/64", "gateway": "none", "metric": 0}]}
        invalid = [dict(valid, automatic=1), dict(valid, routes=valid["routes"]*2),
                   dict(valid, routes=[dict(valid["routes"][0], command="untrusted")]),
                   dict(valid, routes=[dict(valid["routes"][0], metric=True)]),
                   dict(valid, routes=[dict(valid["routes"][0], destination="192.0.2.0/24")]),
                   dict(valid, routes=[dict(valid["routes"][0], gateway="fe80::1%vpn0")]),
                   dict(valid, routes=[dict(valid["routes"][0], destination="2001:db8:1::1/64")])]
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(vpn.Refused):
                self.act("vpn_routes", args)
        for values in ({"family": "ipv4", "method": "auto", "addresses": "", "gateway": "none"},
                       {"family": "ipv4", "method": "manual", "addresses": "", "gateway": "none"}):
            with self.assertRaises(vpn.Refused):
                self.act("vpn_address", values)
        with self.assertRaises(vpn.Refused):
            self.act("vpn_wireguard_routes", {"peer": KEY, "networks": "::/0"}, index=1)
        self.assertEqual(self.native.mutations, [])

    def test_unknown_native_route_attributes_are_preserved_without_receipt_disclosure(self):
        group = self.native.entries["/profile/0"]["settings"]["ipv4"]
        group["route-data"] = [{"dest": "192.0.2.0", "prefix": 24, "future-option": SECRET}]
        with self.assertRaises(vpn.Refused):
            self.act("vpn_routes", {"family": "ipv4", "routes": [], "automatic": True, "default_route": False})
        self.assertEqual(self.native.mutations, [])
        self.assertEqual(list(Path(self.folder.name).rglob("*.json")), [])
        self.assertEqual(group["route-data"][0]["future-option"], SECRET)

    def test_duplicate_peer_and_stale_selection_cannot_mutate_another_target(self):
        selected = self.native.snapshot()[0]["id"]
        entry = self.native.entries["/profile/0"]
        entry["version"] += 1
        request = normalize("vpn_wireguard_routes", {"profile": selected, "peer": KEY, "networks": "::/0"})
        with self.assertRaises(vpn.Refused):
            self.executor.dispatch(request, lambda: False)
        entry["settings"]["wireguard"]["peers"] *= 2
        with self.assertRaises(vpn.Refused):
            self.act("vpn_wireguard_routes", {"peer": KEY, "networks": "::/0"})
        self.assertEqual(self.native.mutations, [])


def vpn_ip_fields(group):
    return {k: v for k, v in group.items() if k != "dns" and not (k == "address-data" and not v)}


if __name__ == "__main__":
    unittest.main()
