#!/usr/bin/env python3
"""Native IP family transactions, exact targets, recovery and provider contracts."""
import importlib.util
import ipaddress
import copy
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
sys.path.append(str(REPO / "lib"))
from mcp_client import Consent
spec = importlib.util.spec_from_file_location("network", REPO / "lib/network.py")
network = importlib.util.module_from_spec(spec)
spec.loader.exec_module(network)
REAPPLY = network.reapply
VERIFY = network.verify
UUID = "00000000-1111-2222-3333-444444444444"


class NativeRecovery(unittest.TestCase):
    """Use production Update2 and receipts with a native settings transport."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.target = dict(interface="eth0", owner=":1.7", connection="/profile/1", uuid=UUID,
                           device="/device/1", active="/active/1", bus="a" * 32)
        self.public = {"connection": {"uuid": UUID, "id": "native"}, "ipv4": {
            "method": "manual", "address-data": [{"address": "192.0.2.5", "prefix": 24, "label": "eth0:original"}],
            "gateway": "192.0.2.1", "dns-data": ["192.0.2.53#dns.example"], "ignore-auto-dns": True}}
        self.version, self.unsaved, self.concurrent = 1, False, False
        self.updates = []
        self.versions = []
        dbus = SimpleNamespace(SystemBus=lambda: SimpleNamespace(get_object=self.object),
            Interface=lambda obj, _: obj, UInt32=int, UInt64=int, String=str, Boolean=bool,
            Dictionary=lambda value, **_: dict(value), Array=lambda value, **_: list(value))
        for mock in (patch.dict(sys.modules, dbus=dbus), patch.object(network, "profile", return_value=UUID),
                patch.object(network, "identity", lambda *_: self.target.copy()), patch.object(network, "read", self.read),
                patch.object(network, "applied_policy", lambda device, uuid, family="ipv4": self.read(uuid, family)),
                patch.object(network, "reapply"), patch.object(network, "lease_dns", return_value=None), patch.object(network, "verify")):
            mock.start()
            self.addCleanup(mock.stop)

    def object(self, owner, path, **_):
        self.assertEqual(owner, self.target["owner"])
        self.assertIn(path, (self.target["device"], self.target["connection"]))
        return self

    def GetAppliedConnection(self, flags, **_):
        return copy.deepcopy(self.applied), self.applied_version

    def Reapply(self, settings, version, flags, **_):
        self.assertEqual(flags, 1)
        if version != self.applied_version:
            raise RuntimeError("stale applied version")
        self.applied = copy.deepcopy(settings or self.public)
        self.applied_version += 1

    def Get(self, interface, key, **_):
        return {"VersionId": self.version, "Unsaved": self.unsaved, "State": 100}[key]

    def GetSettings(self, **_):
        return copy.deepcopy(self.public)

    def Update2(self, settings, flags, options, **_):
        supplied = options.get("version-id", 0)
        self.versions.append((supplied, self.version))
        if self.concurrent:
            self.public["connection"]["id"] = "native edit"
            self.version += 1
        # Native omission and zero disable CAS. A mock that rejects them would
        # let a missing production guard pass the concurrent-update regression.
        if supplied and supplied != self.version:
            raise RuntimeError("stale native version")
        self.public = copy.deepcopy(settings)
        self.version += 1
        self.updates.append(flags)

    def read(self, uuid, family="ipv4"):
        group = self.public[family]
        return dict(zip(network.fields(family), (group["method"],
            ",".join(v["address"] + "/" + str(v["prefix"]) for v in group.get("address-data", [])),
            group.get("gateway", ""), ",".join(group.get("dns-data", [])),
            "yes" if group.get("ignore-auto-dns", False) else "no")))

    def act(self, action, *args):
        return network.run(self.folder, action, network.reference("eth0", self.target), list(args))

    def test_address_label_and_dot_dns_survive_verified_undo(self):
        original = copy.deepcopy(self.public)
        address = self.act("address", "192.0.2.8/24", "none")
        network.run(self.folder, "restore", address["undo"], [])
        self.assertEqual(self.public["ipv4"], original["ipv4"])
        dns = self.act("dns", "198.51.100.53")
        network.run(self.folder, "restore", dns["undo"], [])
        self.assertEqual(self.public["ipv4"], original["ipv4"])

    def test_undo_never_overwrites_an_address_label_set_after_the_change(self):
        address = self.act("address", "192.0.2.8/24", "none")
        self.public["ipv4"]["address-data"][0]["label"] = "eth0:external"
        self.version += 1
        updates = list(self.updates)
        with self.assertRaisesRegex(network.Refused, "address attributes changed since this receipt"):
            network.run(self.folder, "restore", address["undo"], [])
        self.assertEqual(self.public["ipv4"]["address-data"], [{"address": "192.0.2.8", "prefix": 24, "label": "eth0:external"}])
        self.assertEqual(self.updates, updates)

    def test_external_change_at_dispatch_wins_native_version_check(self):
        original = copy.deepcopy(self.public["ipv4"])
        self.concurrent = True
        with self.assertRaises(network.Refused):
            self.act("dns", "198.51.100.53")
        self.assertEqual(self.public["ipv4"], original)
        self.assertEqual(self.public["connection"]["id"], "native edit")
        self.assertEqual(self.updates, [])
        self.assertEqual(self.versions, [(1, 1)])

    def test_unsaved_native_settings_are_not_persisted_by_a_public_edit(self):
        self.act("dns", "203.0.113.53")
        self.unsaved = True
        self.act("dns", "198.51.100.53")
        self.assertEqual(self.updates, [1 | 64, 2 | 64])

    def test_unknown_address_attributes_refuse_before_mutation(self):
        self.public["ipv4"]["address-data"][0]["future-attribute"] = "native"
        with self.assertRaisesRegex(network.Refused, "cannot yet be recovered"):
            self.act("address", "192.0.2.8/24", "none")
        self.assertEqual(self.updates, [])
        self.assertEqual(self.public["ipv4"]["address-data"][0]["future-attribute"], "native")

    def test_helper_interruption_keeps_the_host_recovery_pointer(self):
        dispatched = []
        def interrupted(argv, *_):
            self.assertEqual(argv.count("--receipt"), 1)
            token = argv[argv.index("--receipt") + 1]
            self.assertRegex(token, r"^[0-9a-f]{64}$")
            pointer = self.folder / (token + ".json")
            self.assertEqual(json.loads(pointer.read_text()), {"backend": "dhcpcd"})
            dispatched.append(pointer)
            raise subprocess.TimeoutExpired("helper", 50)
        with patch.object(network, "privileged_dhcp", side_effect=interrupted), \
                patch('network_root.installation'), \
                patch('dhcp.require_mutation'), \
                self.assertRaises(network.Refused) as error:
            network.dhcpcd(self.folder, "dns", network.reference("eth0", self.target), ["192.0.2.53"])
        self.assertEqual(error.exception.status, "unconfirmed")
        records = list(self.folder.glob("*.json"))
        self.assertEqual(len(records), 1)
        self.assertEqual(records, dispatched)
        self.assertEqual(json.loads(records[0].read_text()), {"backend": "dhcpcd"})

    def test_unsafe_dhcp_owner_never_creates_host_receipts_or_authentication(self):
        import dhcp
        with patch.object(dhcp, 'query', return_value=(123, '10.5.3')), \
                patch('network_root.installation'), \
                patch.object(network, 'privileged_dhcp') as privileged:
            for action in ('dns', 'restore'):
                for check in (False, True):
                    with self.subTest(action=action, check=check), \
                            self.assertRaisesRegex(network.Refused, 'safety update'):
                        network.dhcpcd(self.folder, action, 'a'*64, [], check=check)
            self.assertEqual(list(self.folder.glob('*.json')), [])
            privileged.assert_not_called()

    def ipv6(self):
        self.public["ipv6"] = {"method": "manual",
            "address-data": [{"address": "2001:db8::5", "prefix": 64}],
            "gateway": "fe80::1", "dns-data": ["2001:db8::53#dns.example"],
            "ignore-auto-dns": True, "ip6-privacy": 2, "route-metric": 650,
            "route-data": [{"dest": "2001:db8:1::", "prefix": 64, "next-hop": "fe80::2"}]}
        return network.reference("eth0", self.target, "ipv6")

    def test_ipv6_address_dns_and_undo_preserve_ipv4_and_native_ipv6_policy(self):
        selected = self.ipv6()
        original = copy.deepcopy(self.public)
        self.assertNotEqual(selected, network.reference("eth0", self.target))
        for action, values in (("address", ["2001:db8::8/64", "fe80::2"]),
                               ("dns", ["2001:db8::54"]), ("auto", [])):
            with self.subTest(action=action):
                result = network.run(self.folder, action, selected, values)
                self.assertEqual(self.public["ipv4"], original["ipv4"])
                self.assertEqual(self.public["ipv6"]["route-data"], original["ipv6"]["route-data"])
                self.assertEqual(self.public["ipv6"]["ip6-privacy"], 2)
                # A later native edit to the other family is outside this undo.
                self.public["ipv4"]["route-metric"] = 200
                original["ipv4"]["route-metric"] = 200
                network.run(self.folder, "restore", result["undo"], [])
                self.assertEqual(self.public, original)

    def test_ipv6_interrupted_update_recovers_from_its_family_receipt(self):
        selected = self.ipv6()
        original = copy.deepcopy(self.public)
        update = self.Update2
        def interrupted(*args, **kwargs):
            update(*args, **kwargs)
            raise SystemExit(143)
        with patch.object(self, "Update2", interrupted), self.assertRaises(SystemExit):
            network.run(self.folder, "address", selected, ["2001:db8::8/64", "fe80::2"])
        receipt, = self.folder.glob("*.json")
        record = json.loads(receipt.read_text())
        self.assertFalse(record["ready"])
        self.assertEqual(set(record["before"]), set(network.fields("ipv6")))
        network.run(self.folder, "restore", receipt.stem, [])
        self.assertEqual(self.public, original)

    def test_ipv6_same_family_external_edit_and_replaced_target_are_preserved(self):
        selected = self.ipv6()
        result = network.run(self.folder, "dns", selected, ["2001:db8::54"])
        self.public["ipv6"]["dns-data"] = ["2001:db8::55"]
        with self.assertRaisesRegex(network.Refused, "leaves those changes alone"):
            network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(self.public["ipv6"]["dns-data"], ["2001:db8::55"])
        count = len(self.updates)
        self.target["connection"] = "/profile/replacement"
        with self.assertRaisesRegex(network.Refused, "changed"):
            network.run(self.folder, "auto", selected, [])
        self.assertEqual(len(self.updates), count)

    def test_ipv6_fields_cannot_be_written_through_an_ipv4_selection(self):
        self.ipv6()
        with self.assertRaises(network.Refused):
            self.act("address", "2001:db8::8/64", "fe80::1")
        self.assertEqual(self.updates, [])

    def test_reapply_keeps_pending_saved_and_applied_only_native_settings_separate(self):
        selected = self.ipv6()
        self.applied = copy.deepcopy(self.public)
        self.applied_version = 23
        self.applied["ipv4"]["address-data"][0]["address"] = "192.0.2.44"
        self.public["ipv4"]["address-data"][0]["address"] = "192.0.2.77"
        self.public["ipv6"]["ip6-privacy"] = 1
        self.public["connection"]["id"] = "pending native rename"
        old_saved, old_applied = copy.deepcopy(self.public), copy.deepcopy(self.applied)
        with patch.object(network, "reapply", REAPPLY):
            result = network.run(self.folder, "dns", selected, ["2001:db8::54"])
            self.assertEqual(self.applied["ipv4"], old_applied["ipv4"])
            self.assertEqual(self.applied["connection"], old_applied["connection"])
            self.assertEqual(self.applied["ipv6"]["ip6-privacy"], old_applied["ipv6"]["ip6-privacy"])
            self.assertEqual(self.applied["ipv6"]["dns-data"], ["2001:db8::54"])
            self.assertEqual(self.public["ipv4"], old_saved["ipv4"])
            network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(self.applied, old_applied)
        self.assertEqual(self.public, old_saved)
        self.assertEqual(self.applied_version, 25)

    def test_same_family_pending_changes_refuse_before_mutation(self):
        selected = self.ipv6()
        for action, values, key, applied in (
                ("dns", ["2001:db8::54"], "ipv6.addresses", "2001:db8::44/64"),
                ("dns", ["2001:db8::54"], "ipv6.gateway", "fe80::4"),
                ("address", ["2001:db8::8/64", "none"], "ipv6.dns", "2001:db8::55")):
            current = {**self.read(UUID, "ipv6"), key: applied}
            with self.subTest(action=action, key=key), patch.object(network, "applied_policy", return_value=current), \
                    self.assertRaisesRegex(network.Refused, "saved and applied"):
                network.run(self.folder, action, selected, values)
            self.assertEqual(self.updates, [])
            network.reapply.assert_not_called()
        changed = network.run(self.folder, "dns", selected, ["2001:db8::54"])
        count = len(self.updates)
        current = {**self.read(UUID, "ipv6"), "ipv6.addresses": "2001:db8::44/64"}
        with patch.object(network, "applied_policy", return_value=current), self.assertRaisesRegex(network.Refused, "saved and applied"):
            network.run(self.folder, "restore", changed["undo"], [])
        self.assertEqual(len(self.updates), count)

    def test_reapply_refuses_late_external_changes_to_untouched_fields(self):
        selected = self.ipv6()
        self.applied = copy.deepcopy(self.public)
        self.applied_version = 1
        self.applied["ipv6"]["address-data"][0]["address"] = "2001:db8::44"
        original = copy.deepcopy(self.applied)
        with patch.object(network, "reapply", REAPPLY), self.assertRaises(network.Refused):
            network.run(self.folder, "dns", selected, ["2001:db8::54"])
        self.assertEqual(self.applied, original)

    def test_selection_change_before_dispatch_is_read_only_including_recovery(self):
        selected = self.ipv6()
        original_save = network.save
        def changed(*args):
            original_save(*args)
            self.target["active"] = "/external-activation"
        with patch.object(network, "save", side_effect=changed), self.assertRaises(network.Refused):
            network.run(self.folder, "dns", selected, ["2001:db8::54"])
        path = next(self.folder.glob("*.json"))
        self.assertFalse(json.loads(path.read_text())["dispatching"])
        with patch.object(network, "recovery_identity") as recovery, self.assertRaises(network.Refused):
            network.run(self.folder, "restore", path.stem, [])
        recovery.assert_not_called()
        self.assertEqual(self.updates, [])
        network.reapply.assert_not_called()

    def test_reapply_uses_modern_native_fields_without_lossy_legacy_overrides(self):
        selected = self.ipv6()
        self.applied = copy.deepcopy(self.public)
        self.applied_version = 1
        for group in self.applied.values():
            if "method" in group:
                group.update(dns=[1], addresses=[[1, 2, 3]], routes=[[1, 2, 3]])
        self.applied["ipv4"]["route-data"] = [{"dest": "203.0.113.0", "prefix": 24, "table": 100}]
        self.public["ipv6"]["dns"] = [b"\0" * 16]
        with patch.object(network, "reapply", REAPPLY):
            network.run(self.folder, "dns", selected, ["2001:db8::54"])
        for family in ("ipv4", "ipv6"):
            self.assertFalse({"dns", "addresses", "routes"} & self.applied[family].keys())
        self.assertEqual(self.applied["ipv4"]["dns-data"], ["192.0.2.53#dns.example"])
        self.assertEqual(self.applied["ipv4"]["address-data"][0]["label"], "eth0:original")
        self.assertEqual(self.applied["ipv4"]["route-data"][0]["table"], 100)

    def test_an_edit_while_the_dispatch_intent_is_written_is_never_overwritten(self):
        save = network.save
        def edited(folder, token, record):
            save(folder, token, record)
            if record.get("dispatching") and not self.updates:
                self.public["ipv4"]["dns-data"] = ["203.0.113.99"]
                self.version += 1
        with patch.object(network, "save", side_effect=edited), self.assertRaises(network.Refused):
            self.act("dns", "198.51.100.53")
        self.assertEqual(self.public["ipv4"]["dns-data"], ["203.0.113.99"])
        self.assertEqual(self.updates, [])

    def test_reapply_never_pushes_settings_over_a_newer_saved_edit(self):
        selected = self.ipv6()
        self.applied, self.applied_version = copy.deepcopy(self.public), 1
        original = copy.deepcopy(self.applied)
        def edited(*args):
            self.public["ipv6"]["dns-data"] = ["2001:db8::99"]
            self.version += 1
            return REAPPLY(*args)
        with patch.object(network, "reapply", side_effect=edited), self.assertRaises(network.Refused):
            network.run(self.folder, "dns", selected, ["2001:db8::54"])
        self.assertEqual(self.applied, original)
        self.assertEqual(self.public["ipv6"]["dns-data"], ["2001:db8::99"])

    def test_verification_refuses_an_edit_made_while_live_state_is_read(self):
        expected = self.read(UUID)
        live = {"IP4.ADDRESS": "192.0.2.5/24", "IP4.GATEWAY": "192.0.2.1", "IP4.DNS": "192.0.2.53"}
        def edited(*args):
            self.public["ipv4"]["dns-data"] = ["203.0.113.99"]
            return live[args[3]]
        with patch.object(network, "native", side_effect=edited), \
                patch.object(network, "applied_policy", return_value=expected), \
                self.assertRaisesRegex(network.Refused, "changed during verification"):
            VERIFY("eth0", UUID, expected, self.target.copy())

    def test_live_recovery_refuses_a_profile_changed_by_another_editor(self):
        settings = {**self.read(UUID), "ipv4.dns": "198.51.100.1"}
        with patch.object(network, "recovery_identity", return_value=self.target.copy()), \
                self.assertRaisesRegex(network.Refused, "profile changed during recovery"):
            network.recover_live("eth0", UUID, self.target, settings)
        network.verify.assert_not_called()

    def test_failed_activation_recovery_preserves_an_edit_made_meanwhile(self):
        selected = self.ipv6()
        def revalidate(device, uuid, target):
            if self.target.get("active") != target.get("active"):
                raise network.Refused("activation changed")
        def failed(*_):
            self.target["active"] = "/new-activation"
            self.public["ipv6"]["dns-data"] = ["2001:db8::99"]
            raise network.Refused("native activation failed")
        with patch.object(network, "reapply", side_effect=failed), \
                patch.object(network, "revalidate", side_effect=revalidate), \
                patch.object(network, "recovery_identity", return_value={**self.target, "active": "/new-activation"}), \
                patch.object(network, "recover_live"), self.assertRaises(network.Refused):
            network.run(self.folder, "address", selected, ["2001:db8::8/64", "none"])
        self.assertEqual(self.public["ipv6"]["dns-data"], ["2001:db8::99"])
        self.assertEqual(self.public["ipv6"]["address-data"], [{"address": "2001:db8::8", "prefix": 64}])

    def test_an_undispatched_receipt_does_not_claim_an_external_edit(self):
        save = network.save
        def changed(*args):
            save(*args)
            self.target["active"] = "/external-activation"
        with patch.object(network, "save", side_effect=changed), self.assertRaises(network.Refused):
            self.act("dns", "198.51.100.53")
        self.target["active"] = "/active/1"
        self.public["ipv4"]["dns-data"] = ["203.0.113.99"]
        path = next(self.folder.glob("*.json"))
        with self.assertRaisesRegex(network.Refused, "changed before this operation"):
            network.run(self.folder, "restore", path.stem, [])

    def test_failed_activation_recovers_original_profile_and_preserves_other_fields(self):
        selected = self.ipv6()
        original = copy.deepcopy(self.public)
        original_active = self.target.get("active")
        def revalidate(device, uuid, target):
            if self.target.get("active") != target.get("active"):
                raise network.Refused("activation changed")
        def failed(*_):
            self.target["active"] = "/new-activation"
            self.public["connection"]["id"] = "later native name"
            raise network.Refused("native activation failed")
        with patch.object(network, "reapply", side_effect=failed), \
                patch.object(network, "revalidate", side_effect=revalidate), \
                patch.object(network, "recovery_identity", return_value={**self.target, "active": "/new-activation"}), \
                patch.object(network, "recover_live") as recover, self.assertRaisesRegex(network.Refused, "previous settings restored"):
            network.run(self.folder, "address", selected, ["2001:db8::8/64", "none"])
        recover.assert_called_once()
        self.assertEqual(self.public["ipv6"], original["ipv6"])
        self.assertEqual(self.public["ipv4"], original["ipv4"])
        self.assertEqual(self.public["connection"]["id"], "later native name")
        record = json.loads(next(self.folder.glob("*.json")).read_text())
        self.assertEqual(record["status"], "rolled_back")
        self.assertEqual(record["target"].get("active"), original_active)

    def test_interrupted_failed_activation_recovery_remains_available_after_restart(self):
        selected = self.ipv6()
        original = copy.deepcopy(self.public)
        def revalidate(device, uuid, target):
            if self.target.get("active") != target.get("active"):
                raise network.Refused("activation changed")
        def failed(*_):
            self.target["active"] = "/new-activation"
            raise network.Refused("native activation failed")
        with patch.object(network, "reapply", side_effect=failed), \
                patch.object(network, "revalidate", side_effect=revalidate), \
                patch.object(network, "recovery_identity"), \
                patch.object(network, "recover_live", side_effect=SystemExit), self.assertRaises(SystemExit):
            network.run(self.folder, "address", selected, ["2001:db8::8/64", "none"])
        path = next(self.folder.glob("*.json"))
        record = json.loads(path.read_text())
        self.assertTrue(record["restored"])
        self.assertFalse(record["ready"])
        self.assertEqual(self.public["ipv6"], original["ipv6"])
        with patch.object(network, "revalidate", side_effect=network.Refused("activation changed")), \
                patch.object(network, "recovery_identity"), patch.object(network, "recover_live") as recover:
            network.run(self.folder, "restore", path.stem, [], check=True)
            recover.assert_not_called()
            network.run(self.folder, "restore", path.stem, [])
            recover.assert_called_once()
            self.public["ipv6"]["dns-data"] = ["2001:db8::55"]
            with self.assertRaisesRegex(network.Refused, "settings changed"):
                network.run(self.folder, "restore", path.stem, [])
            self.assertEqual(self.public["ipv6"]["dns-data"], ["2001:db8::55"])


class Identity(unittest.TestCase):
    def test_only_one_consistent_live_identity_is_recorded(self):
        values = dict(uuid=UUID, owners=[":1.7"], bus="a" * 32, active="/active/1", connection="/profile/1")
        def get_object(owner, path, **_):
            def method(name, interface):
                def call(*args, **_):
                    if name == "GetDeviceByIpIface": return "/device/1"
                    if name == "GetSettings": return {"connection": {"uuid": values["uuid"]}}
                    if args[1] == "ActiveConnection": return values["active"]
                    return values["connection"]
                return call
            return SimpleNamespace(get_dbus_method=method, GetId=lambda **_: values["bus"])
        def owner(_):
            return values["owners"].pop(0) if len(values["owners"]) > 1 else values["owners"][0]
        dbus = SimpleNamespace(SystemBus=lambda: SimpleNamespace(get_object=get_object, get_name_owner=owner),
                               Interface=lambda obj, _: obj)
        with patch.dict(sys.modules, dbus=dbus):
            self.assertEqual(network.identity("eth0", UUID)["connection"], "/profile/1")
            for key, changed in (("uuid", "other"), ("owners", [":1.7", ":1.8"]), ("bus", "not-a-bus-id"),
                                 ("active", "/"), ("connection", "/")):
                original = values[key]
                values[key] = changed
                with self.subTest(key=key), self.assertRaises(network.Refused):
                    network.identity("eth0", UUID)
                values[key] = original


class RecoveryIdentity(unittest.TestCase):
    def test_recovery_accepts_only_the_original_native_objects(self):
        target = dict(bus="a" * 32, owner=":1.7", interface="eth0", device="/device/1",
                      active="/active/1", connection="/profile/1", uuid=UUID)
        values = dict(target, current_connection=target["connection"])
        calls = []
        def get_object(owner, path, **_):
            def method(name, interface):
                def call(*args, **_):
                    calls.append((owner, path, name, args))
                    if name == "GetDeviceByIpIface": return values["device"]
                    if name == "GetSettings":
                        self.assertEqual(path, target["connection"])
                        return {"connection": {"uuid": values["uuid"]}}
                    if name == "Get":
                        if args[1] == "ActiveConnection": return values["active"]
                        if args[1] == "Connection": return values["current_connection"]
                    raise AssertionError(name)
                return call
            return SimpleNamespace(get_dbus_method=method, GetId=lambda **_: values["bus"])
        dbus = SimpleNamespace(SystemBus=lambda: SimpleNamespace(get_object=get_object,
            get_name_owner=lambda _: values["owner"]), Interface=lambda obj, _: obj)
        with patch.dict(sys.modules, dbus=dbus):
            for active in ("/", "/active/2"):
                values["active"] = active
                self.assertEqual(network.recovery_identity("eth0", UUID, target), {**target, "active": active})
            for key, changed in (("bus", "b" * 32), ("owner", ":1.8"), ("device", "/device/2"),
                                 ("uuid", "other"), ("current_connection", "/profile/2")):
                original = values[key]
                values[key] = changed
                with self.subTest(key=key), self.assertRaises(network.Refused):
                    network.recovery_identity("eth0", UUID, target)
                values[key] = original
        self.assertFalse(any(name in ("ActivateConnection", "Update2", "Reapply") for _, _, name, _ in calls))


class IPv6Readback(unittest.TestCase):
    def test_native_multiple_address_and_dns_formats_agree(self):
        expected = dict(zip(network.fields("ipv6"), ("manual", "2001:db8::8/64, 2001:db8::9/64", "", "2001:db8::53, 2001:db8::54", "yes")))
        live = {"IP6.ADDRESS": "2001:db8::8/64\n2001:db8::9/64", "IP6.GATEWAY": "", "IP6.DNS": "2001:db8::53\n2001:db8::54"}
        policy = {key: value.replace(", ", ",") for key, value in expected.items()}
        with patch.object(network, "read", return_value=expected), patch.object(network, "profile", return_value=UUID), \
                patch.object(network, "native", side_effect=lambda *args: live[args[3]]), \
                patch.object(network, "applied_policy", return_value=policy), patch.object(network, "VERIFY_IPV6_SECONDS", 0), \
                patch.object(network, "ipv6_addresses", return_value={"2001:db8::8/64", "2001:db8::9/64"}):
            network.verify("eth0", UUID, expected)

    def test_automatic_dns_waits_for_the_native_lease_and_effective_servers(self):
        expected = dict(zip(network.fields("ipv6"), ("auto", "", "", "", "no")))
        live = {"IP6.ADDRESS": "2001:db8::8/64", "IP6.GATEWAY": "fe80::1", "IP6.DNS": "2001:db8::54"}
        with patch.object(network, "read", return_value=expected), patch.object(network, "profile", return_value=UUID), \
                patch.object(network, "revalidate"), patch.object(network, "native", side_effect=lambda *args: live[args[3]]), \
                patch.object(network, "applied_policy", return_value=expected), patch.object(network, "VERIFY_IPV6_SECONDS", 0), \
                patch.object(network, "ipv6_addresses", return_value={"2001:db8::8/64"}), \
                patch.object(network, "lease_dns", return_value=None) as lease:
            for dns in (None, {"2001:db8::53"}):
                lease.return_value = dns
                with self.assertRaisesRegex(network.Refused, "DHCP DNS"):
                    network.verify("eth0", UUID, expected, {"device": "/device/1"}, require_lease=True)
            live["IP6.DNS"] = "2001:db8::53"
            network.verify("eth0", UUID, expected, {"device": "/device/1"}, require_lease=True)

    def test_address_validation_handles_native_link_local_gateway_and_rejects_mixed_families(self):
        change = network.changes("address", ["2001:0db8::8/64", "fe80:0::1"], "ipv6")
        self.assertEqual(change, {"ipv6.method": "manual", "ipv6.addresses": "2001:db8::8/64", "ipv6.gateway": "fe80::1"})
        for address, gateway in (("192.0.2.8/24", "none"), ("2001:db8::8/64", "192.0.2.1"),
                ("2001:db8::8/64", "2001:db8:2::1"), ("::1/128", "none"),
                ("ff02::1/64", "none"), ("2001:db8::8/64", "fe80::1%other0")):
            with self.subTest(address=address, gateway=gateway), self.assertRaises(network.Refused):
                network.changes("address", [address, gateway], "ipv6")
        with self.assertRaises(network.Refused):
            network.changes("dns", ["2001:db8::53,192.0.2.53"], "ipv6")

    def test_kernel_readback_excludes_tentative_and_duplicate_addresses(self):
        rows = [{"ifname": "eth0", "addr_info": [
            {"family": "inet6", "local": "2001:db8::8", "prefixlen": 64},
            {"family": "inet6", "local": "2001:db8::9", "prefixlen": 64, "tentative": True},
            {"family": "inet6", "local": "2001:db8::a", "prefixlen": 64, "dadfailed": True}]}]
        with patch.object(network.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(rows))) as query:
            self.assertEqual(network.ipv6_addresses("eth0"), {"2001:db8::8/64"})
            self.assertEqual(query.call_args.args[0], ["ip", "-j", "address", "show", "dev", "eth0"])
        rows[0]["addr_info"] = [{"family": "inet", "local": "192.0.2.8", "prefixlen": 24}]
        with patch.object(network.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(rows))):
            self.assertEqual(network.ipv6_addresses("eth0"), set())
        rows[0]["ifname"] = "replacement0"
        with patch.object(network.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(rows))), self.assertRaises(network.Refused):
            network.ipv6_addresses("eth0")

    def test_ipv6_confirmation_needs_native_policy_dns_and_usable_kernel_address(self):
        expected = dict(zip(network.fields("ipv6"), ("auto", "", "", "2001:db8::53", "yes")))
        live = {"IP6.ADDRESS": "2001:db8::8/64\nfe80::1/64", "IP6.GATEWAY": "fe80::2", "IP6.DNS": "2001:db8::53"}
        policy = {k: expected[k] for k in ("ipv6.method", "ipv6.dns", "ipv6.ignore-auto-dns")}
        with patch.object(network, "read", return_value=expected), patch.object(network, "profile", return_value=UUID), \
                patch.object(network, "native", side_effect=lambda *args: live[args[3]]), \
                patch.object(network, "applied_policy", return_value=policy), patch.object(network, "VERIFY_IPV6_SECONDS", 0), \
                patch.object(network, "ipv6_addresses", return_value={"fe80::1/64"}) as kernel:
            with self.assertRaisesRegex(network.Refused, "IPv6 address"):
                network.verify("eth0", UUID, expected)
            kernel.return_value = {"2001:db8::8/64", "fe80::1/64"}
            network.verify("eth0", UUID, expected)
            live["IP6.DNS"] = "2001:db8::54"
            with self.assertRaisesRegex(network.Refused, "DNS servers"):
                network.verify("eth0", UUID, expected)
            live["IP6.DNS"] = "2001:db8::53"
            policy["ipv6.method"] = "manual"
            with self.assertRaisesRegex(network.Refused, "applied IPv6 method"):
                network.verify("eth0", UUID, expected)

    def test_disabled_recovery_waits_for_owned_address_removal_and_keeps_external_addresses(self):
        expected = dict(zip(network.fields("ipv6"), ("disabled", "", "", "", "no")))
        live = {"IP6.ADDRESS": "2001:db8::8/64", "IP6.GATEWAY": "", "IP6.DNS": ""}
        policy = {k: expected[k] for k in ("ipv6.method", "ipv6.dns", "ipv6.ignore-auto-dns")}
        with patch.object(network, "read", return_value=expected), patch.object(network, "profile", return_value=UUID), \
                patch.object(network, "native", side_effect=lambda *args: live[args[3]]), \
                patch.object(network, "applied_policy", return_value=policy), patch.object(network, "VERIFY_IPV6_SECONDS", 0), \
                patch.object(network, "ipv6_addresses", return_value={"2001:db8::8/64"}) as kernel:
            with self.assertRaisesRegex(network.Refused, "still present"):
                network.verify("eth0", UUID, expected, removed={"2001:db8::8/64"})
            live["IP6.ADDRESS"] = ""
            with self.assertRaisesRegex(network.Refused, "still present"):
                network.verify("eth0", UUID, expected, removed={"2001:db8::8/64"})
            kernel.return_value = {"2001:db8::99/64"}
            network.verify("eth0", UUID, expected, removed={"2001:db8::8/64"})

    def test_restarted_recovery_of_restored_profile_still_verifies_owned_address_removal(self):
        before = dict(zip(network.fields("ipv6"), ("disabled", "", "", "", "no")))
        after = {**before, "ipv6.method": "manual", "ipv6.addresses": "2001:db8::8/64"}
        target = dict(interface="eth0", device="/device/1", active="/active/1", connection="/profile/1", owner=":1.7", uuid=UUID)
        live = {"IP6.ADDRESS": "2001:db8::8/64", "IP6.GATEWAY": "", "IP6.DNS": ""}
        policy = {k: before[k] for k in ("ipv6.method", "ipv6.dns", "ipv6.ignore-auto-dns")}
        with tempfile.TemporaryDirectory() as directory, patch.object(network, "read", return_value=before), \
                patch.object(network, "profile", return_value=UUID), patch.object(network, "identity", return_value=target), \
                patch.object(network, "reapply"), patch.object(network, "native", side_effect=lambda *args: live[args[3]]), \
                patch.object(network, "applied_policy", return_value=policy), patch.object(network, "VERIFY_IPV6_SECONDS", 0), \
                patch.object(network, "ipv6_addresses", return_value={"2001:db8::8/64"}) as kernel:
            folder, token = Path(directory), "e" * 64
            network.save(folder, token, dict(device="eth0", uuid=UUID, target=target, before=before,
                after=after, ready=False, dispatching=True, restored=True))
            with self.assertRaisesRegex(network.Refused, "still present") as error:
                network.run(folder, "restore", token, [])
            self.assertEqual(error.exception.status, "unconfirmed")
            self.assertEqual(json.loads((folder / (token + ".json")).read_text())["status"], "unconfirmed")
            live["IP6.ADDRESS"] = ""
            kernel.return_value = {"2001:db8::99/64"}
            network.run(folder, "restore", token, [])
            self.assertEqual(json.loads((folder / (token + ".json")).read_text())["status"], "rolled_back")


class Network(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "network"
        lease = patch.object(network, "lease_dns", return_value=None)
        lease.start()
        self.addCleanup(lease.stop)
        polling = patch.object(network, "VERIFY_SECONDS", .02)
        polling.start()
        self.addCleanup(polling.stop)
        self.original = dict(zip(network.FIELDS, ("auto", "", "", "", "no")))
        self.settings = self.original.copy()
        self.live = self.original.copy()
        self.calls = []
        self.fail_reapply = False
        self.active = UUID
        self.target = dict(bus="a" * 32, owner=":1.7", interface="eth0", device="/device/1", active="/active/1", connection="/profile/1", uuid=UUID)
        self.selection = network.reference("eth0", self.target)
        target = patch.object(network, "identity", lambda *_: self.target.copy())
        target.start()
        self.addCleanup(target.stop)
        self.mock = patch.object(network, "native", self.native)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        write = patch.object(network, "write", lambda uuid, values, target, before, *metadata: network.native("connection", "modify", "path", target["connection"], *[v for key in network.FIELDS for v in (key, values[key])]))
        write.start()
        self.addCleanup(write.stop)
        addresses = patch.object(network, "address_data", lambda _, family="ipv4": [dict(address=str(v.ip), prefix=v.network.prefixlen)
            for v in (ipaddress.IPv4Interface(x) for x in dict.fromkeys(self.settings["ipv4.addresses"].replace(",", " ").split()))])
        addresses.start()
        self.addCleanup(addresses.stop)
        reapply = patch.object(network, "reapply", lambda device, *_: network.native("device", "reapply", device))
        reapply.start()
        self.addCleanup(reapply.stop)
        policy = patch.object(network, "applied_policy", lambda *_: {key: self.live[key] for key in ("ipv4.method", "ipv4.ignore-auto-dns")})
        policy.start()
        self.addCleanup(policy.stop)
        sockets = patch.object(Path, "is_socket", return_value=False)
        sockets.start()
        self.addCleanup(sockets.stop)

    def native(self, *args):
        self.calls.append(args)
        if args[:2] == ("-g", "GENERAL.CON-UUID"):
            return self.active
        if args[:3] == ("--escape", "no", "-g"):
            if args[3].startswith("IP4."):
                return {"IP4.ADDRESS": self.live["ipv4.addresses"] or "192.0.2.10/24",
                        "IP4.GATEWAY": self.live["ipv4.gateway"], "IP4.DNS": self.live["ipv4.dns"]}[args[3]]
            return self.settings[args[3]]
        if args[:3] == ("connection", "modify", "path"):
            self.assertEqual(args[3], "/profile/1")
            self.settings = dict(zip(args[4::2], args[5::2]))
            self.assertEqual(set(self.settings), set(network.FIELDS))
            return ""
        if args[:2] == ("device", "reapply"):
            if self.fail_reapply:
                self.fail_reapply = False
                raise network.Refused("reapply failed")
            self.live = self.settings.copy()
            return ""
        raise AssertionError(args)

    def test_static_dns_auto_and_exact_undo(self):
        result = network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "192.0.2.1"])
        self.assertEqual(self.settings["ipv4.addresses"], "192.0.2.8/24")
        self.assertEqual(self.settings["ipv4.method"], "manual")
        self.assertEqual((self.folder / (result["undo"] + ".json")).stat().st_mode & 0o777, 0o600)
        dns = network.run(self.folder, "dns", self.selection, ["192.0.2.53,198.51.100.53"])
        self.assertEqual(self.settings["ipv4.ignore-auto-dns"], "yes")
        self.assertEqual(self.settings["ipv4.addresses"], "192.0.2.8/24")
        network.run(self.folder, "restore", dns["undo"], [])
        network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(self.settings, self.original)
        network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "none"])
        network.run(self.folder, "auto", self.selection, [])
        self.assertEqual(self.settings, self.original)

    def test_live_readback_waits_for_native_reapply(self):
        real = self.native
        reads = 0
        def delayed(*args):
            nonlocal reads
            if args[:2] == ("device", "reapply"):
                return ""
            if args[:4] == ("--escape", "no", "-g", "IP4.ADDRESS"):
                reads += 1
                if reads >= 2:
                    self.live = self.settings.copy()
            return real(*args)
        with patch.object(network, "native", delayed), patch.object(network, "VERIFY_SECONDS", .5):
            result = network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "none"])
        self.assertGreaterEqual(reads, 2)
        self.assertIn("undo", result)
        self.assertEqual(self.live["ipv4.addresses"], "192.0.2.8/24")

    def test_noop_reapply_cannot_confirm_removed_gateway_or_automatic_policy(self):
        real = self.native
        def noop(*args):
            return "" if args[:2] == ("device", "reapply") else real(*args)
        for action, values in (("address", ["192.0.2.8/24", "none"]), ("dns", ["auto"]), ("auto", [])):
            with self.subTest(action=action):
                self.settings = dict(zip(network.FIELDS, ("manual", "192.0.2.8/24", "192.0.2.1", "192.0.2.53", "yes")))
                self.live = self.settings.copy()
                before = self.settings.copy()
                with patch.object(network, "native", noop), self.assertRaisesRegex(network.Refused, "previous settings restored"):
                    network.run(self.folder, action, self.selection, values)
                self.assertEqual(self.settings, before)
                self.assertEqual(self.live, before)

    def test_reapply_failure_restores_profile_and_live_settings(self):
        self.fail_reapply = True
        with self.assertRaisesRegex(network.Refused, "previous settings restored"):
            network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "192.0.2.1"])
        self.assertEqual(self.settings, self.original)
        self.assertEqual(sum(call[:2] == ("device", "reapply") for call in self.calls), 2)
        self.assertFalse(any(json.loads(p.read_text())["ready"] for p in self.folder.glob("*.json")))

    def test_interrupted_normalized_write_recovers_after_restart(self):
        original_native = self.native
        def interrupted(*args):
            result = original_native(*args)
            if args[:2] == ("connection", "modify"):
                self.settings["ipv4.dns"] = self.settings["ipv4.dns"].replace(",", ", ")
                raise KeyboardInterrupt()
            return result
        with patch.object(network, "native", interrupted), self.assertRaises(KeyboardInterrupt):
            network.run(self.folder, "dns", self.selection, ["192.0.2.53,198.51.100.53"])
        receipt = next(self.folder.glob("*.json"))
        self.assertFalse(json.loads(receipt.read_text())["ready"])
        network.run(self.folder, "restore", receipt.stem, [])
        self.assertEqual(self.settings, self.original)
        self.assertEqual(self.live, self.original)

    def test_interrupted_normalized_write_preserves_external_edit(self):
        original_native = self.native
        def interrupted(*args):
            result = original_native(*args)
            if args[:2] == ("connection", "modify"):
                self.settings["ipv4.dns"] = "203.0.113.53"
                raise KeyboardInterrupt()
            return result
        with patch.object(network, "native", interrupted), self.assertRaises(KeyboardInterrupt):
            network.run(self.folder, "dns", self.selection, ["192.0.2.53,198.51.100.53"])
        receipt = next(self.folder.glob("*.json"))
        with self.assertRaisesRegex(network.Refused, "changed since"):
            network.run(self.folder, "restore", receipt.stem, [])
        self.assertEqual(self.settings["ipv4.dns"], "203.0.113.53")

    def test_successful_reapply_without_live_change_is_not_success(self):
        real = self.native
        def noop(*args):
            if args[:2] == ("device", "reapply"):
                return ""
            return real(*args)
        with patch.object(network, "native", noop):
            with self.assertRaisesRegex(network.Refused, "live IPv4 address.*previous settings restored"):
                network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "none"])
        self.assertEqual(self.settings, self.original)

    def test_recovery_is_not_reported_when_live_rollback_fails(self):
        self.original.update({"ipv4.method": "manual", "ipv4.addresses": "192.0.2.5/24"})
        self.settings = self.original.copy()
        self.live = self.original.copy()
        real = self.native
        count = 0
        def broken(*args):
            nonlocal count
            if args[:2] == ("device", "reapply"):
                count += 1
                if count == 1:
                    self.live = self.settings.copy()
                    raise network.Refused("apply interrupted")
                return ""
            return real(*args)
        with patch.object(network, "native", broken):
            with self.assertRaises(network.Refused) as caught:
                network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "none"])
        self.assertNotIn("previous settings restored", str(caught.exception))
        records = [json.loads(p.read_text()) for p in self.folder.glob("*.json")]
        self.assertFalse(any(r["ready"] for r in records))

    def test_undo_preserves_later_native_edits_and_refuses_another_profile(self):
        result = network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
        saved = self.settings.copy()
        self.settings["ipv4.dns"] = "198.51.100.53"
        with self.assertRaisesRegex(network.Refused, "changed since"):
            network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(self.settings["ipv4.dns"], "198.51.100.53")
        self.settings = saved
        self.active = "00000000-1111-2222-3333-555555555555"
        with self.assertRaisesRegex(network.Refused, "changed"):
            network.run(self.folder, "restore", result["undo"], [])

    def test_recovery_refuses_native_identifier_reuse_and_service_restart(self):
        for key in ("bus", "owner", "device", "active", "connection"):
            with self.subTest(key=key):
                self.settings, self.live = self.original.copy(), self.original.copy()
                result = network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
                previous = self.target[key]
                self.target[key] += "replacement"
                writes = len([c for c in self.calls if c[:2] == ("connection", "modify")])
                with self.assertRaisesRegex(network.Refused, "selected native connection changed"):
                    network.run(self.folder, "restore", result["undo"], [])
                self.assertEqual(len([c for c in self.calls if c[:2] == ("connection", "modify")]), writes)
                self.assertEqual(self.settings["ipv4.dns"], "192.0.2.53")
                self.target[key] = previous

    def test_device_replacement_after_write_never_rolls_back_the_replacement(self):
        original_native = self.native
        def replaced(*args):
            result = original_native(*args)
            if args[:2] == ("connection", "modify"):
                self.target["device"] = "/device/2"
            return result
        with patch.object(network, "native", replaced), self.assertRaises(network.Refused) as failure:
            network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertEqual(len([c for c in self.calls if c[:2] == ("connection", "modify")]), 1)
        self.assertFalse(any(c[:2] == ("device", "reapply") for c in self.calls))

    def test_selection_refuses_replacement_before_write_and_never_accepts_a_label(self):
        for selection in ('eth0', self.selection):
            self.target['connection'] = '/profile/2'
            with self.assertRaises(network.Refused):
                network.run(self.folder, 'dns', selection, ['192.0.2.53'])
            self.assertEqual(self.settings, self.original)
            self.assertFalse(any(c[:2] == ('connection', 'modify') for c in self.calls))

    def test_whole_plan_preflight_reads_current_identity_without_writing(self):
        network.run(self.folder, 'dns', self.selection, ['192.0.2.53'], check=True)
        self.assertEqual(self.settings, self.original)
        self.assertFalse(self.folder.exists())
        self.target['connection'] = '/profile/replacement'
        with self.assertRaisesRegex(network.Refused, 'selected native connection changed'):
            network.run(self.folder, 'dns', self.selection, ['192.0.2.53'], check=True)
        self.assertFalse(any(c[:2] == ('connection', 'modify') for c in self.calls))

    def test_replacement_during_receipt_write_is_checked_before_reapply(self):
        save = network.save
        def replaced(*args):
            save(*args)
            if self.settings != self.original:
                self.target['device'] = '/device/replacement'
        with patch.object(network, 'save', replaced), self.assertRaises(network.Refused):
            network.run(self.folder, 'dns', self.selection, ['192.0.2.53'])
        self.assertFalse(any(c[:2] == ('device', 'reapply') for c in self.calls))
        self.assertEqual(len([c for c in self.calls if c[:2] == ('connection', 'modify')]), 1)

    def test_replacement_during_rollback_read_is_checked_before_rollback_write(self):
        read = network.read
        recovering = False
        def failed(*args):
            nonlocal recovering
            recovering = True
            raise network.Refused('reapply failed')
        def replaced(uuid, family="ipv4"):
            result = read(uuid, family)
            if recovering:
                self.target['connection'] = '/profile/replacement'
            return result
        with patch.object(network, 'reapply', failed), patch.object(network, 'read', replaced), self.assertRaises(network.Refused):
            network.run(self.folder, 'dns', self.selection, ['192.0.2.53'])
        self.assertEqual(len([c for c in self.calls if c[:2] == ('connection', 'modify')]), 1)

    def test_older_receipt_without_native_identity_is_retained_for_manual_recovery(self):
        result = network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
        path = self.folder / (result["undo"] + ".json")
        record = json.loads(path.read_text())
        del record["target"]
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(network.Refused, "older receipt"):
            network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(json.loads(path.read_text()), record)

    def test_native_edit_during_apply_never_becomes_our_undo_state(self):
        original_native = self.native
        def changed(*args):
            result = original_native(*args)
            if args[:2] == ("device", "reapply"):
                self.settings["ipv4.dns"] = "198.51.100.53"
            return result
        with patch.object(network, "native", changed):
            with self.assertRaisesRegex(network.Refused, "connection changed again"):
                network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
        self.assertEqual(self.settings["ipv4.dns"], "198.51.100.53")
        self.assertFalse(any(json.loads(p.read_text())["ready"] for p in self.folder.glob("*.json")))

    def test_native_edit_after_our_write_is_refused_and_kept(self):
        # Another editor moves or clears the gateway right after our write, before our next read, or while a
        # reapply fails. Our DNS change never set the gateway, so each is theirs.
        manual = dict(zip(network.FIELDS, ("manual", "192.0.2.8/24", "192.0.2.1", "", "no")))
        original_native = self.native
        for window, fail_reapply, gateway, said in (
                (("connection", "modify"), False, "192.0.2.254", "changed during apply"),
                (("connection", "modify"), True, "192.0.2.254", "changed during apply"),
                (("connection", "modify"), False, "", "changed during apply"),
                (("device", "reapply"), True, "192.0.2.254", "reapply failed; the connection changed again")):
            def changed(*args):
                try:
                    return original_native(*args)
                finally:
                    if args[:2] == window:
                        self.settings["ipv4.gateway"] = gateway
            self.settings, self.calls, self.fail_reapply = manual.copy(), [], fail_reapply
            self.live = manual.copy()
            with self.subTest(window=window, fail_reapply=fail_reapply, gateway=gateway), patch.object(network, "native", changed):
                with self.assertRaisesRegex(network.Refused, said):
                    network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
                self.assertEqual(self.settings["ipv4.gateway"], gateway)
                self.assertEqual(sum(call[:3] == ("connection", "modify", "path") for call in self.calls), 1)
        self.assertFalse(any(json.loads(p.read_text())["ready"] for p in self.folder.glob("*.json")))

    def test_native_normal_form_still_gives_a_receipt_and_exact_undo(self):
        original_native = self.native
        def normal(*args):  # a never-default profile: each list entry once with ", " between, no gateway kept
            result = original_native(*args)
            if args[:3] == ("connection", "modify", "path"):
                for key in ("ipv4.addresses", "ipv4.dns"):
                    self.settings[key] = ", ".join(dict.fromkeys(self.settings[key].replace(",", " ").split()))
                self.settings["ipv4.gateway"] = ""
            return result
        with patch.object(network, "native", normal):
            address = network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "192.0.2.1"])
            self.assertEqual(self.settings["ipv4.gateway"], "")
            dns = network.run(self.folder, "dns", self.selection, ["192.0.2.53,192.0.2.53,198.51.100.53"])
            self.assertEqual(self.settings["ipv4.dns"], "192.0.2.53, 198.51.100.53")
            self.assertEqual(json.loads((self.folder / (dns["undo"] + ".json")).read_text())["after"], self.settings)
            network.run(self.folder, "restore", dns["undo"], [])
            network.run(self.folder, "restore", address["undo"], [])
        self.assertEqual(self.settings, self.original)

    def test_the_dhcpcd_helper_named_is_a_file_of_the_tree(self):
        # a rename left the old name behind once: the dhcpcd path asked python for a file that was not there
        helper = network.dhcpcd_helper()
        self.assertTrue(helper.is_file(), helper)
        self.assertEqual(helper.parent, (REPO / "lib").resolve())
        with patch.object(network.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, '{"receipt": "ok"}', "")
            network.dhcpcd(self.folder, "show", "eth0", [])
        self.assertEqual(run.call_args.args[0][2], str(helper))

    def test_invalid_values_and_unmanaged_interfaces_never_write(self):
        for action, values in [("address", ["192.0.2.8", "192.0.2.1"]), ("address", ["192.0.2.8/24", "198.51.100.1"]), ("dns", ["192.0.2.53;exec"]), ("dns", ["224.0.0.1"]), ("auto", ["extra"])]:
            with self.subTest(action=action, values=values), self.assertRaises(network.Refused):
                network.run(self.folder, action, self.selection, values)
        self.active = "--"
        with self.assertRaisesRegex(network.Refused, "native manager keeps control"):
            network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
        self.assertEqual(self.settings, self.original)
        self.assertEqual(list(self.folder.glob("*.json")), [])


class Provider(unittest.TestCase):
    def test_setup_uses_native_services_and_never_replaces_an_owner(self):
        for family, package, manager in (("debian", "network-manager", "apt-get"),
                                         ("arch", "networkmanager", "pacman"),
                                         ("void", "NetworkManager", "xbps-install"),
                                         ("fedora", "NetworkManager", "dnf"),
                                         ("opensuse", "NetworkManager", "zypper")):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                bins = root / "bin"
                bins.mkdir()
                # Only these programs exist in this isolated native fixture.
                for name in ("sh", "id", "dirname", "sed", "tr", "grep", "sort", "paste", "cut", "awk", "mktemp", "rm", "mkdir", "cat", "date", "readlink", "jq", "ln", "chmod", "env", "head", "tail", "wc", "basename"):
                    if path := shutil.which(name):
                        (bins / name).symlink_to(path)
                (bins / "uname").write_text("#!/bin/sh\necho Linux\n")
                (bins / "sudo").write_text('#!/bin/sh\nexec "$@"\n')
                for name in (manager, "systemctl", "sv"):
                    (bins / name).write_text('#!/bin/sh\nprintf "%s\\n" "' + name + ' $*" >> "$NETWORK_TEST_ROOT/native.log"\n')
                for path in bins.iterdir():
                    if not path.is_symlink():
                        path.chmod(0o755)
                (root / "os-release").write_text("ID=" + family + "\n")
                native = root / "native"
                if family == "void":
                    for name in ("etc/runit", "etc/sv/dbus", "etc/sv/NetworkManager"):
                        (native / name).mkdir(parents=True)
                else:
                    (native / "run/systemd/system").mkdir(parents=True)
                env = {**os.environ, "HOME": tmp, "PATH": str(bins),
                       "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
                       "SPARK_SHELL_ROOT": str(native), "SPARK_OS_RELEASE": str(root / "os-release"),
                       "NETWORK_TEST_ROOT": tmp}
                def run(*flags):
                    return subprocess.run(["/bin/sh", str(REPO / "spark-shell"), "desktop", "network", "setup", *flags],
                                          env=env, text=True, capture_output=True, timeout=20)
                dry = run("--dry-run")
                self.assertEqual(dry.returncode, 0, dry.stderr + dry.stdout)
                self.assertIn(package, dry.stdout)
                self.assertFalse((root / "native.log").exists())
                applied = run("--yes")
                self.assertEqual(applied.returncode, 0, applied.stderr + applied.stdout)
                log = (root / "native.log").read_text()
                self.assertIn(package, log)
                self.assertIn("sv up" if family == "void" else "systemctl enable --now NetworkManager", log)
                if family == "void":
                    self.assertTrue((native / "var/service/dbus").is_symlink())
                    self.assertTrue((native / "var/service/NetworkManager").is_symlink())
                (bins / "dhcpcd").write_text("#!/bin/sh\nexit 1\n")
                (bins / "dhcpcd").chmod(0o755)
                refused = run("--yes")
                self.assertNotEqual(refused.returncode, 0)
                self.assertIn("keeps control", refused.stdout)
                self.assertEqual((root / "native.log").read_text(), log)

    def test_hidden_network_label_without_observed_radio_never_reaches_native_backend(self):
        # Hidden joins now require explicit security and an observed interface.
        # Native success/credential stdin is covered by wifi_hidden_native.py.
        for backend in ("nmcli", "iwctl", "wpa_cli"):
            with self.subTest(backend=backend), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                bins = root / "bin"
                bins.mkdir()
                (root / "config/spark-shell").mkdir(parents=True)
                (root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
                (root / "sys/class/net/wlan0/wireless").mkdir(parents=True)
                (root / "os-release").write_text("ID=fixture\n")
                (bins / "uname").write_text("#!/bin/sh\necho Linux\n")
                stub = "#!" + sys.executable + "\n" + "import json,os,sys\nfrom pathlib import Path\np=Path(os.environ['NETWORK_TEST_ROOT'])/'native.calls'\nwith p.open('a') as stream: stream.write(json.dumps(sys.argv)+'\\n')\nraise SystemExit(1)\n"
                for name in ("nmcli", "iwctl", "wpa_cli", "dbus-send"):
                    (bins / name).write_text(stub)
                for path in bins.iterdir():
                    path.chmod(0o755)
                env = {**os.environ, "PATH": str(bins) + ":" + os.environ["PATH"],
                       "HOME": tmp, "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
                       "SPARK_SHELL_SYS": str(root / "sys"), "SPARK_OS_RELEASE": str(root / "os-release"),
                       "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=" + str(root / "absent-bus"), "NETWORK_TEST_ROOT": tmp}
                password = 'quoted "password" with spaces'
                request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                    "name": "wifi_hidden", "arguments": {"name": "hidden cafe", "password": password}}})
                out = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), str(REPO / "spark-shell"), "provide", "wifi"],
                    input=json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{
                        "protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}})
                    + "\n" + '{"jsonrpc":"2.0","method":"notifications/initialized"}\n' + request + "\n",
                    text=True, capture_output=True, env=env, timeout=20)
                self.assertEqual(out.returncode, 0, out.stderr)
                result = next(json.loads(line) for line in out.stdout.splitlines() if json.loads(line).get("id") == 1)
                self.assertIn("missing device", result["error"]["message"])
                calls = (root / "native.calls").read_text() if (root / "native.calls").exists() else ""
                self.assertNotIn(password, calls + out.stdout + out.stderr)
                for action in ('"connect"', '"connect-hidden"', '"add_network"', '"set_network"'):
                    self.assertNotIn(action, calls)

    def test_native_profile_rows_mutation_receipt_and_guarded_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            config = root / "config/spark-shell"
            config.mkdir(parents=True)
            (config / "config").write_text("DESKTOP=sway\n")
            (root / "os-release").write_text("ID=fixture\n")
            iface = root / "sys/class/net/eth0"
            iface.mkdir(parents=True)
            for name, value in {"device": "", "type": "1", "carrier": "1", "operstate": "up"}.items():
                (iface / name).write_text(value)
            original = dict(zip(network.FIELDS, ("auto", "", "", "", "no")))
            original.update(zip(network.fields("ipv6"), ("auto", "", "", "", "no")))
            (root / "profile.json").write_text(json.dumps(original))
            programs = {"uname": "#!/bin/sh\necho Linux\n", "ip": "#!" + sys.executable + "\n" + '''import json,os,sys
from pathlib import Path
if "-j" in sys.argv:
 s=json.loads((Path(os.environ["NETWORK_TEST_ROOT"])/"profile.json").read_text())
 entries=(s["ipv6.addresses"] or "2001:db8::10/64").replace(",", " ").split()
 print(json.dumps([{"ifname":"eth0","addr_info":[{"family":"inet6","local":v.split("/")[0],"prefixlen":int(v.split("/")[1])} for v in entries]}]))
''',
                        "nmcli": "#!" + sys.executable + "\n" + '''import json, os, sys
from pathlib import Path
p=Path(os.environ["NETWORK_TEST_ROOT"])/"profile.json"
a=sys.argv[1:]
if a[:4] == ["--wait","15","--colors","no"]: a=a[4:]
if a[:2] == ["-g","GENERAL.CON-UUID"]: print("00000000-1111-2222-3333-444444444444")
elif a[:3] == ["--escape","no","-g"]:
 s=json.loads(p.read_text())
 family="ipv6" if a[3].startswith("IP6.") else "ipv4"
 live="IP6" if family=="ipv6" else "IP4"
 print(({live+".ADDRESS": s[family+".addresses"] or ("2001:db8::10/64" if family=="ipv6" else "192.0.2.10/24"), live+".GATEWAY": s[family+".gateway"], live+".DNS": s[family+".dns"]} if a[3].startswith(("IP4.","IP6.")) else s)[a[3]])
elif a[:3] == ["connection","modify","path"]: p.write_text(json.dumps({**json.loads(p.read_text()),**dict(zip(a[4::2],a[5::2]))}))
elif a[:2] == ["device","reapply"]: pass
else: sys.exit(1)
'''}
            # The native manager is a fixture here, including applied policy.
            # The separate namespace proof exercises the real GIO/D-Bus read.
            programs["python3"] = "#!" + sys.executable + "\n" + '''import importlib.util,ipaddress,json,os,sys
from pathlib import Path
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/network.py'):
 spec=importlib.util.spec_from_file_location('fixture_network',sys.argv[1]); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
 module.lease_dns=lambda *_: None
 module.applied_policy=lambda device,uuid,family='ipv4': {key:json.loads((Path(os.environ['NETWORK_TEST_ROOT'])/'profile.json').read_text())[key] for key in (family+'.method',family+'.ignore-auto-dns')}
 module.write=lambda uuid,values,target,before,*metadata: module.native('connection','modify','path',target['connection'],*[v for key in module.fields(module.family_of(values)) for v in (key,values[key])])
 module.address_data=lambda _,family="ipv4": [dict(address=str(v.ip),prefix=v.network.prefixlen) for v in (ipaddress.ip_interface(x) for x in json.loads((Path(os.environ['NETWORK_TEST_ROOT'])/'profile.json').read_text())[family+'.addresses'].replace(',', ' ').split())]
 module.reapply=lambda device,*_: module.native('device','reapply',device)
 module.identity=lambda *_: dict(bus='a'*32,owner=':1.7',interface='eth0',device='/device/1',active='/active/1',connection='/profile/1',uuid='00000000-1111-2222-3333-444444444444')
 sys.argv=sys.argv[1:]; sys.exit(module.main())
os.execv(sys.executable,[sys.executable,*sys.argv[1:]])
'''
            for name, content in programs.items():
                path = bin_dir / name
                path.write_text(content)
                path.chmod(0o755)
            env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"],
                   "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
                   "SPARK_SHELL_SYS": str(root / "sys"), "SPARK_SHELL_ROOT": str(root / "native"),
                   "SPARK_OS_RELEASE": str(root / "os-release"), "NETWORK_TEST_ROOT": tmp}
            def rpc(method, params):
                payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                consent = Consent()
                try:
                    if method == "tools/call":
                        consent.approve(1, params["name"], params.get("arguments", {}))
                    process = consent.spawn([str(REPO / "spark-shell"), "provide", "lan"], env,
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    output, error = process.communicate(json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}) + "\n" + '{"jsonrpc":"2.0","method":"notifications/initialized"}\n' + payload + "\n", timeout=20)
                    self.assertEqual(process.returncode, 0, error)
                    return next(json.loads(line) for line in output.splitlines() if json.loads(line).get("id") == 1)
                finally:
                    consent.close()
            rows = rpc("resources/read", {"uri": "spark-shell://lan/rows"})
            listed = json.loads(rows["result"]["contents"][0]["text"])["rows"]
            self.assertTrue(any(r.get("children") == "spark-shell://lan/rows/network/eth0" for r in listed), listed)
            settings = rpc("resources/read", {"uri": "spark-shell://lan/rows/network/eth0"})
            controls = json.loads(settings["result"]["contents"][0]["text"])["rows"]
            self.assertTrue(any(r.get("tool", {}).get("ask") == ["address", "gateway"] for r in controls))
            selected = next(r["tool"]["arguments"]["device"] for r in controls if r.get("tool", {}).get("name") == "lan_address")
            self.assertTrue(selected.startswith("net:eth0:"))
            root_controls = next(r["more"] for r in listed if r.get("children") == "spark-shell://lan/rows/network/eth0")
            self.assertEqual({c["name"] for c in root_controls}, {"lan_address", "lan_auto", "lan_dns"})
            selected6 = next(r["tool"]["arguments"]["device"] for r in controls if r.get("id") == "ipv6:set-address")
            self.assertEqual(selected6, selected.replace("net:", "net6:", 1))
            self.assertEqual(len(root_controls), 6)
            self.assertEqual({c["arguments"]["device"] for c in root_controls}, {selected, selected6})
            self.assertTrue(all("ipv" in c["said"] for c in root_controls))
            self.assertEqual(next(c["ask"] for c in root_controls if c["name"] == "lan_address"), ["address", "gateway"])
            result = rpc("tools/call", {"name": "lan_address", "arguments": {"device": selected, "address": "192.0.2.8/24", "gateway": "192.0.2.1"}})
            self.assertFalse(result["result"].get("isError"), result)
            undo = result["result"]["structuredContent"]["undo"]
            self.assertEqual(undo["name"], "lan_restore")
            self.assertEqual(json.loads((root / "profile.json").read_text())["ipv4.addresses"], "192.0.2.8/24")
            result = rpc("tools/call", undo)
            self.assertFalse(result["result"].get("isError"), result)
            self.assertEqual(json.loads((root / "profile.json").read_text()), original)
            for name, values in (("lan_address", {"address": "2001:db8::8/64", "gateway": "fe80::1"}),
                                 ("lan_dns", {"servers": "2001:db8::53,2001:db8::54"})):
                result = rpc("tools/call", {"name": name, "arguments": {"device": selected6, **values}})
                self.assertFalse(result["result"].get("isError"), result)
                current = json.loads((root / "profile.json").read_text())
                self.assertEqual({k: current[k] for k in network.FIELDS}, {k: original[k] for k in network.FIELDS})
                undo = result["result"]["structuredContent"]["undo"]
                restored = rpc("tools/call", undo)
                self.assertFalse(restored["result"].get("isError"), restored)
                self.assertEqual(json.loads((root / "profile.json").read_text()), original)
            rejected = rpc("tools/call", {"name": "lan_address", "arguments": {"device": selected6, "address": "192.0.2.8/24", "gateway": "none"}})
            self.assertTrue(rejected["result"].get("isError"), rejected)
            bad = rpc("tools/call", {"name": "lan_dns", "arguments": {"device": selected, "servers": "192.0.2.53;exec"}})
            self.assertIn("error", bad)
            self.assertEqual(json.loads((root / "profile.json").read_text()), original)


if __name__ == "__main__":
    unittest.main()
