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

    def test_default_policy_refuses_native_gateway_normalization_before_dispatch(self):
        for family in (4, 6):
            group = self.native.entries["/profile/1"]["settings"]["ipv"+str(family)]
            group["gateway"] = "192.0.2.1" if family == 4 else "fe80::1"
            group["never-default"] = False
            before = copy.deepcopy(self.native.entries)
            with self.assertRaisesRegex(vpn.Refused, "explicit VPN gateway"):
                self.act("vpn_routing", {"family": "ipv"+str(family), "automatic": False, "default_route": False}, index=1)
            self.assertEqual(self.native.entries, before)
        self.assertEqual(self.native.mutations, [])

    def test_route_policy_recovery_preserves_later_unrelated_fields_and_refuses_new_gateway(self):
        entry = self.native.entries["/profile/0"]
        result = self.act("vpn_routing", {"family": "ipv4", "automatic": False, "default_route": True})
        entry["settings"]["ipv6"]["route-metric"] = 300
        entry["settings"]["ipv4"]["gateway"] = "192.0.2.1"
        entry["version"] += 1
        with self.assertRaisesRegex(vpn.Refused, "gateway changed"):
            self.native.restore(result["undo"])
        self.assertEqual(entry["settings"]["ipv4"]["gateway"], "192.0.2.1")
        del entry["settings"]["ipv4"]["gateway"]
        entry["version"] += 1
        self.native.restore(result["undo"])
        self.assertEqual(entry["settings"]["ipv6"]["route-metric"], 300)

    def test_external_edits_and_interruption_use_existing_guarded_receipts(self):
        args = {"family": "ipv4", "automatic": False, "default_route": False}
        update = self.native.update
        def interrupted(*values):
            update(*values)
            raise SystemExit(143)
        with patch.object(self.native, "update", side_effect=interrupted), self.assertRaises(SystemExit):
            self.act("vpn_routing", args)
        receipt = next(Path(self.folder.name).rglob("*.json"))
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, "d"*32)
        self.addCleanup(self.native.observer.close)
        self.executor = Executor(self.native, self.native.observer)
        self.assertEqual(self.native.restore("vpn-recovery:"+receipt.stem)["status"], "succeeded")
        result = self.act("vpn_routing", args)
        entry = self.native.entries["/profile/0"]
        entry["settings"]["ipv4"]["ignore-auto-routes"] = False
        entry["settings"]["ipv4"]["never-default"] = False
        entry["version"] += 1
        with self.assertRaises(vpn.Refused):
            self.native.restore(result["undo"])
        self.assertFalse(entry["settings"]["ipv4"]["ignore-auto-routes"])

    def test_allowed_networks_stored_with_host_bits_are_changed_and_restored_as_stored(self):
        peer = self.native.entries["/profile/0"]["settings"]["wireguard"]["peers"][0]
        peer["allowed-ips"] = ["192.0.2.1/24", "2001:db8::1/64"]
        with self.assertRaises(vpn.Refused):   # a typed list stays strict
            self.act("vpn_wireguard_routes", {"peer": KEY, "networks": "192.0.2.1/24"})
        self.assertEqual(self.native.mutations, [])
        result = self.act("vpn_wireguard_routes", {"peer": KEY, "networks": "198.51.100.0/24"})
        stored = lambda: self.native.entries["/profile/0"]["settings"]["wireguard"]["peers"][0]["allowed-ips"]
        self.assertEqual(stored(), ["198.51.100.0/24"])
        self.assertEqual(self.native.restore(result["undo"])["status"], "succeeded")
        self.assertEqual(stored(), ["192.0.2.1/24", "2001:db8::1/64"])
        peer = self.native.entries["/profile/0"]["settings"]["wireguard"]["peers"][0]
        peer["allowed-ips"] = ["192.0.2.1/24 up"]
        self.native.entries["/profile/0"]["version"] += 1
        with self.assertRaises(vpn.Refused):
            self.act("vpn_wireguard_routes", {"peer": KEY, "networks": "198.51.100.0/24"})

    def test_a_space_after_a_comma_is_no_part_of_an_address(self):
        profile = self.native.snapshot()[0]["id"]
        for tool, args, key, expected in (
                ("vpn_dns", {"family": "ipv4", "servers": "192.0.2.53, 198.51.100.53"}, "servers", ["192.0.2.53", "198.51.100.53"]),
                ("vpn_wireguard_routes", {"peer": KEY, "networks": "192.0.2.0/24, 198.51.100.0/24"}, "networks",
                 ["192.0.2.0/24", "198.51.100.0/24"]),
                ("vpn_address", {"family": "ipv4", "method": "manual", "addresses": "192.0.2.10/24, 198.51.100.10/24",
                                 "gateway": "none"}, "addresses", ["192.0.2.10/24", "198.51.100.10/24"])):
            with self.subTest(tool=tool):
                self.assertEqual(normalize(tool, {"profile": profile, **args})["value"][key], expected)

    def tampered(self, tool, args, change, index=0):
        token = self.act(tool, args, index)["undo"]
        path = vpn.receipts() / (token.split(":")[1] + ".json")
        record = json.loads(path.read_text())
        change(record["before"])
        path.write_text(json.dumps(record))
        count = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_tampered_ip_recovery_fields_never_restore(self):
        address = {"family": "ipv4", "method": "manual", "addresses": "198.51.100.10/24", "gateway": "none"}
        routing = {"family": "ipv4", "automatic": False, "default_route": False}
        many = [{"address": "192.0.2.%d" % n, "prefix": 24} for n in range(1, 66)]
        for tool, args, change in (
                ("vpn_routing", routing, lambda before: before.update(extra=1)),
                ("vpn_routing", routing, lambda before: before.update({"ignore-auto-routes": "yes"})),
                ("vpn_address", address, lambda before: before.update(method="evil")),
                ("vpn_address", address, lambda before: before.update({"address-data": many})),
                ("vpn_address", address, lambda before: before["address-data"][0].update(extra="x")),
                ("vpn_address", address, lambda before: before["address-data"][0].update(label="bad label!"))):
            with self.subTest(tool=tool, change=change):
                self.setUp()
                self.tampered(tool, args, change)
        self.setUp()
        self.native.entries["/profile/1"]["settings"]["ipv6"]["route-data"] = [
            {"dest": "2001:db8:1::", "prefix": 64, "next-hop": "fe80::1"}]
        self.tampered("vpn_route", {"family": "ipv6", "destination": "2001:db8:1::/64", "gateway": "fe80::1",
                                    "metric": -1, "present": False},
                      lambda before: before["route"].update(dest="2001:db8:9::"), index=1)

    def test_legacy_only_native_fields_are_never_changed(self):
        group = self.native.entries["/profile/0"]["settings"]["ipv4"]
        group["addresses"] = group.pop("address-data")
        with self.assertRaisesRegex(vpn.Refused, "does not expose recoverable IP fields"):
            self.act("vpn_address", {"family": "ipv4", "method": "manual", "addresses": "198.51.100.10/24",
                                     "gateway": "none"})
        self.assertEqual(self.native.mutations, [])

    def test_invalid_or_unknown_fields_refuse_the_whole_request(self):
        valid = {"family": "ipv6", "present": True, "destination": "2001:db8:1::/64", "gateway": "none", "metric": 0}
        invalid = [dict(valid, present=1), dict(valid, command="untrusted"), dict(valid, metric=True),
                   dict(valid, metric=-2), dict(valid, destination="192.0.2.0/24"),
                   dict(valid, gateway="fe80::1%vpn0"), dict(valid, destination="2001:db8:1::1/64")]
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(vpn.Refused):
                self.act("vpn_route", args)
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
            self.act("vpn_route", {"family": "ipv4", "destination": "192.0.2.0/24", "gateway": "none", "metric": -1, "present": False})
        self.assertEqual(self.native.mutations, [])
        self.assertEqual(list(Path(self.folder.name).rglob("*.json")), [])
        self.assertEqual(group["route-data"][0]["future-option"], SECRET)


def vpn_ip_fields(group):
    return {k: v for k, v in group.items() if k != "dns" and not (k == "address-data" and not v)}


if __name__ == "__main__":
    unittest.main()
