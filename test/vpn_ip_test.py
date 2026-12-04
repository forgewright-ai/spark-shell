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

    def test_route_operations_preserve_other_routes_and_restore_the_selected_route(self):
        entry = self.native.entries["/profile/1"]
        routes = [{"dest": "2001:db8:1::", "prefix": 64, "next-hop": "fe80::1"},
                  {"dest": "2001:db8:1::", "prefix": 64, "next-hop": "fe80::2", "metric": 400}]
        entry["settings"]["ipv6"]["route-data"] = copy.deepcopy(routes)
        args = {"family": "ipv6", "destination": "2001:db8:1::/64", "gateway": "fe80::1", "metric": -1, "present": False}
        result = self.act("vpn_route", args, index=1)
        self.assertEqual(entry["settings"]["ipv6"]["route-data"], routes[1:])
        entry["settings"]["ipv6"]["route-data"].append({"dest": "2001:db8:3::", "prefix": 64, "table": 900})
        entry["version"] += 1
        self.native.restore(result["undo"])
        self.assertCountEqual(entry["settings"]["ipv6"]["route-data"], routes+[{"dest": "2001:db8:3::", "prefix": 64, "table": 900}])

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

    def test_explicit_none_completes_public_auto_and_empty_network_operations(self):
        original = copy.deepcopy(self.native.entries['/profile/1']['settings']['ipv4'])
        result = self.act('vpn_address', {'family': 'ipv4', 'method': 'auto', 'addresses': 'none', 'gateway': 'none'}, index=1)
        self.assertEqual(self.native.entries['/profile/1']['settings']['ipv4']['address-data'], [])
        self.native.restore(result['undo'])
        self.assertEqual(vpn_ip_fields(self.native.entries['/profile/1']['settings']['ipv4']), vpn_ip_fields(original))
        result = self.act('vpn_wireguard_routes', {'peer': KEY, 'networks': 'none'})
        self.assertEqual(self.native.entries['/profile/0']['settings']['wireguard']['peers'][0]['allowed-ips'], [])
        self.native.restore(result['undo'])


def vpn_ip_fields(group):
    return {k: v for k, v in group.items() if k != "dns" and not (k == "address-data" and not v)}


if __name__ == "__main__":
    unittest.main()
