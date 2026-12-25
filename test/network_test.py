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

    def test_undo_never_overwrites_an_address_label_set_after_the_change(self):
        address = self.act("address", "192.0.2.8/24", "none")
        self.public["ipv4"]["address-data"][0]["label"] = "eth0:external"
        self.version += 1
        updates = list(self.updates)
        with self.assertRaisesRegex(network.Refused, "address attributes changed since this receipt"):
            network.run(self.folder, "restore", address["undo"], [])
        self.assertEqual(self.public["ipv4"]["address-data"], [{"address": "192.0.2.8", "prefix": 24, "label": "eth0:external"}])
        self.assertEqual(self.updates, updates)

    def test_unknown_address_attributes_refuse_before_mutation(self):
        self.public["ipv4"]["address-data"][0]["future-attribute"] = "native"
        with self.assertRaisesRegex(network.Refused, "cannot yet be recovered"):
            self.act("address", "192.0.2.8/24", "none")
        self.assertEqual(self.updates, [])
        self.assertEqual(self.public["ipv4"]["address-data"][0]["future-attribute"], "native")

    def test_unsafe_dhcp_owner_never_creates_host_receipts_or_authentication(self):
        import dhcp
        with patch.object(dhcp, 'query', return_value=(123, '10.5.3')), \
                patch('network_root.installation'), \
                patch.object(network, 'privileged_dhcp') as privileged:
            for action in ('dns', 'restore'):
                for check in (False, True):
                    with self.subTest(action=action, check=check), \
                            self.assertRaisesRegex(network.Refused, 'can stop when asked to change'):
                        network.dhcpcd(self.folder, action, 'a'*64, [], check=check)
            self.assertEqual(list(self.folder.glob('*.json')), [])
            privileged.assert_not_called()

    def test_a_cancel_a_denial_or_a_clean_refusal_leaves_no_dhcpcd_pointer(self):
        import dhcp
        answers = ((126, {"status": "cancelled"}, "native administrator authentication was cancelled", False),
                   (127, {"status": "failed"}, "native administrator authentication was denied", False),
                   (1, {"status": "failed"}, "dhcpcd does not own this interface", False),
                   (1, {"status": "unconfirmed"}, "dhcpcd did not confirm the requested IPv4 settings", True))
        for code, answer, words, kept in answers:
            with self.subTest(code=code, status=answer["status"]), patch.object(dhcp, "require_mutation"), patch("network_root.installation"), \
                    patch.object(network, "privileged_dhcp", return_value=subprocess.CompletedProcess([], code, json.dumps(answer), words)), \
                    self.assertRaisesRegex(network.Refused, words) as caught:
                network.dhcpcd(self.folder, "dns", "a" * 64, ["192.0.2.53"], interface="eth0")
            left = [path.stem for path in self.folder.glob("*.json")]
            self.assertEqual(len(left), int(kept))
            if kept:
                self.assertIn("recovery receipt " + left[0], str(caught.exception))
                (self.folder / (left[0] + ".json")).unlink()

    def test_a_helper_killed_after_it_started_keeps_its_dhcpcd_pointer(self):
        import dhcp
        for code, output, error in ((137, "\n", ""), (-9, "\n", ""), (1, "\nnot json", "stopped"), (1, "\n[]", ""), (1, '\n{"status": 1}', "")):
            with self.subTest(code=code, output=output), patch.object(dhcp, "require_mutation"), patch("network_root.installation"), \
                    patch.object(network, "privileged_dhcp", return_value=subprocess.CompletedProcess([], code, output, error)), \
                    self.assertRaises(network.Refused) as caught:
                network.dhcpcd(self.folder, "dns", "a" * 64, ["192.0.2.53"], interface="eth0")
            left = [path.stem for path in self.folder.glob("*.json")]
            self.assertEqual(caught.exception.status, "unconfirmed")
            self.assertEqual(len(left), 1)
            self.assertIn("recovery receipt " + left[0], str(caught.exception))
            (self.folder / (left[0] + ".json")).unlink()

    def ipv6(self):
        self.public["ipv6"] = {"method": "manual",
            "address-data": [{"address": "2001:db8::5", "prefix": 64}],
            "gateway": "fe80::1", "dns-data": ["2001:db8::53#dns.example"],
            "ignore-auto-dns": True, "ip6-privacy": 2, "route-metric": 650,
            "route-data": [{"dest": "2001:db8:1::", "prefix": 64, "next-hop": "fe80::2"}]}
        return network.reference("eth0", self.target, "ipv6")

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


class TerminalAuthentication(unittest.TestCase):
    def test_no_native_agent_prompts_from_a_background_process_group(self):
        # The dialog runs providers in their own group: a password prompt
        # there would hand what the person types to the dialog's input.
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        tty = os.fdopen(slave, "r+b", buffering=0)
        with patch.object(network, "open", create=True, return_value=tty), \
                patch.object(network.os, "geteuid", return_value=1000), \
                patch.object(network.os, "tcgetpgrp", return_value=os.getpgrp() + 1), \
                patch.object(network.subprocess, "Popen") as agent:
            with network.terminal_authentication((os.getpid(), "1")):
                pass
        agent.assert_not_called()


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
        dns = network.run(self.folder, "dns", self.selection, ["192.0.2.53, 198.51.100.53"])
        self.assertEqual(self.settings["ipv4.dns"], "192.0.2.53,198.51.100.53")
        self.assertEqual(self.settings["ipv4.ignore-auto-dns"], "yes")
        self.assertEqual(self.settings["ipv4.addresses"], "192.0.2.8/24")
        network.run(self.folder, "restore", dns["undo"], [])
        network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(self.settings, self.original)
        network.run(self.folder, "address", self.selection, ["192.0.2.8/24", "none"])
        network.run(self.folder, "auto", self.selection, [])
        self.assertEqual(self.settings, self.original)

    def test_a_lease_of_the_address_just_given_up_is_accepted(self):
        # The fake leases 192.0.2.10/24, as a router with a reservation does.
        fixed = network.run(self.folder, "address", self.selection, ["192.0.2.10/24", "192.0.2.1"])
        network.run(self.folder, "restore", fixed["undo"], [])
        self.assertEqual(self.settings, self.original)
        network.run(self.folder, "address", self.selection, ["192.0.2.10/24", "192.0.2.1"])
        self.assertIn("undo", network.run(self.folder, "auto", self.selection, []))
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

    def test_show_where_nothing_takes_the_settings_is_absent_and_a_change_says_why(self):
        # no NetworkManager and no dhcpcd socket (iwd, systemd-networkd): the page shows what the interface holds, with
        # no line about a manager that is not there; v0.181 opened onto two refusals
        def gone(*args):
            raise network.Refused("NetworkManager did not answer; check the native connection")
        with patch.object(network, "native", gone), patch.object(network.Path, "is_socket", return_value=False), \
                patch.object(network, "held", lambda device: "absent"):
            for action in ("show", "show6"):
                with self.subTest(action=action), self.assertRaises(network.Refused) as refused:
                    network.run(self.folder, action, "eth0", [])
                self.assertEqual(refused.exception.status, "absent")
            with self.assertRaises(network.Refused) as refused:
                network.run(self.folder, "dns", "net6:eth0:" + "a" * 64, ["2001:db8::53"])
            self.assertEqual(refused.exception.status, "failed")
            self.assertIn("NetworkManager does not run it", str(refused.exception))
        with patch.object(network, "native", gone), patch.object(network.Path, "is_socket", return_value=True), \
                patch.object(network.sys, "platform", "linux"), patch.object(network.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 1, '{"status": "failed"}', "dhcpcd does not own this interface\n")
            with self.assertRaises(network.Refused) as refused:
                network.run(self.folder, "show", "eth0", [])
            self.assertEqual(refused.exception.status, "absent")
            run.return_value = subprocess.CompletedProcess([], 1, '{"status": "failed"}', "use native dhcpcd settings for this special mode\n")
            with self.assertRaisesRegex(network.Refused, "special mode") as refused:
                network.run(self.folder, "show", "eth0", [])
            self.assertEqual(refused.exception.status, "failed")
            # IPv6 on a dhcpcd machine: nothing takes it, whatever the socket says
            with self.assertRaises(network.Refused) as refused:
                network.run(self.folder, "show6", "eth0", [])
            self.assertEqual(refused.exception.status, "absent")
        self.assertEqual(list(self.folder.glob("*.json")), [])

    def test_a_read_tells_networkmanager_idle_or_silent_from_no_manager_at_all(self):
        # The first read called every refusal "absent": a NetworkManager machine with nothing connected, and one
        # whose NetworkManager timed out, were told that no manager takes their settings.
        late = subprocess.TimeoutExpired("nmcli", 10)
        for answers, status in (
                ({"RUNNING": FileNotFoundError()}, "absent"),
                ({"RUNNING": (0, "not running\n")}, "absent"),
                ({"RUNNING": (8, "")}, "absent"),
                ({"RUNNING": (0, "running\n"), "STATE": (10, "")}, "absent"),
                ({"RUNNING": (0, "running\n"), "STATE": (0, "10 (unmanaged)\n")}, "absent"),
                ({"RUNNING": (0, "running\n"), "STATE": (0, "30 (disconnected)\n")}, "idle"),
                ({"RUNNING": (0, "running\n"), "STATE": (0, "20 (unavailable)\n")}, "idle"),
                ({"RUNNING": late}, "failed"),
                ({"RUNNING": (0, "running\n"), "STATE": late}, "failed")):
            def nmcli(command, **_):
                self.assertEqual(command[:5], ["nmcli", "--wait", "5", "--colors", "no"])
                answer = answers["RUNNING" if "RUNNING" in command else "STATE"]
                if isinstance(answer, Exception):
                    raise answer
                return subprocess.CompletedProcess(command, answer[0], answer[1], "")
            with self.subTest(answers=answers), patch.object(network.subprocess, "run", nmcli):
                self.assertEqual(network.held("wlan0"), status)
        def none(*args):
            raise network.Refused("this interface has no active NetworkManager profile; its native manager keeps control")
        for status, words in (("idle", "^this interface has no active NetworkManager profile"), ("failed", "^NetworkManager did not answer")):
            with patch.object(network, "native", none), patch.object(network, "held", lambda device: status), \
                    patch.object(network.Path, "is_socket", return_value=False):
                for action in ("show", "show6"):
                    with self.subTest(status=status, action=action), self.assertRaisesRegex(network.Refused, words) as refused:
                        network.run(self.folder, action, "wlan0", [])
                    self.assertEqual(refused.exception.status, status)

    def test_invalid_values_and_unmanaged_interfaces_never_write(self):
        for action, values in [("address", ["192.0.2.8", "192.0.2.1"]), ("address", ["192.0.2.8/24", "198.51.100.1"]), ("dns", ["192.0.2.53;exec"]), ("dns", ["224.0.0.1"]), ("auto", ["extra"])]:
            with self.subTest(action=action, values=values), self.assertRaises(network.Refused):
                network.run(self.folder, action, self.selection, values)
        self.active = "--"
        with self.assertRaisesRegex(network.Refused, "native manager keeps control"):
            network.run(self.folder, "dns", self.selection, ["192.0.2.53"])
        self.assertEqual(self.settings, self.original)
        self.assertEqual(list(self.folder.glob("*.json")), [])


class IPv6WithoutARouter(unittest.TestCase):
    """A LAN with no router advertisement and no DHCPv6: fe80:: is all auto gets."""
    def setUp(self):
        Network.setUp(self)
        keys = network.fields("ipv6")
        self.original = dict(zip(keys, ("auto", "", "", "", "no")))
        self.settings = self.original.copy()
        self.live = self.original.copy()
        self.selection = network.reference("eth0", self.target, "ipv6")
        for mock in (patch.object(network, "native", self.native), patch.object(network, "VERIFY_IPV6_SECONDS", .02),
                patch.object(network, "ipv6_addresses", lambda *_, **__: {"fe80::1c2d:3eff:fe4f:5a6b/64"}),
                patch.object(network, "write", lambda uuid, values, target, before, *metadata: network.native(
                    "connection", "modify", "path", target["connection"], *[v for key in keys for v in (key, values[key])])),
                patch.object(network, "address_data", lambda *_: [dict(address=str(v.ip), prefix=v.network.prefixlen)
                    for v in map(ipaddress.IPv6Interface, self.settings["ipv6.addresses"].replace(",", " ").split())]),
                patch.object(network, "applied_policy", lambda *_: {key: self.live[key] for key in ("ipv6.method", "ipv6.ignore-auto-dns")})):
            mock.start()
            self.addCleanup(mock.stop)

    def native(self, *args):
        if args[:2] == ("-g", "GENERAL.CON-UUID"):
            return UUID
        if args[:3] == ("--escape", "no", "-g"):
            if args[3].startswith("IP6."):
                return {"IP6.ADDRESS": "fe80::1c2d:3eff:fe4f:5a6b/64", "IP6.GATEWAY": self.live["ipv6.gateway"],
                        "IP6.DNS": self.live["ipv6.dns"]}[args[3]]
            return self.settings[args[3]]
        if args[:3] == ("connection", "modify", "path"):
            self.settings = dict(zip(args[4::2], args[5::2]))
            return ""
        if args[:2] == ("device", "reapply"):
            self.live = self.settings.copy()
            return ""
        raise AssertionError(args)

    def test_a_dns_edit_is_confirmed_with_only_a_link_local_address_and_undone(self):
        result = network.run(self.folder, "dns", self.selection, ["2001:db8::53"])
        self.assertEqual(self.settings["ipv6.dns"], "2001:db8::53")
        self.assertEqual(self.settings["ipv6.method"], "auto")
        network.run(self.folder, "restore", result["undo"], [])
        self.assertEqual(self.settings, self.original)
        self.assertEqual(network.run(self.folder, "auto", self.selection, []), {"receipt": "network settings already match"})

    def test_a_fixed_address_that_never_arrives_is_still_refused(self):
        real = self.native
        with patch.object(network, "native", lambda *args: "" if args[:2] == ("device", "reapply") else real(*args)), \
                self.assertRaisesRegex(network.Refused, "live IPv6 address"):
            network.run(self.folder, "address", self.selection, ["2001:db8::8/64", "none"])


class Provider(unittest.TestCase):
    def test_a_restore_grant_holds_the_receipt_to_its_section_interfaces(self):
        # wifi_restore once restored a wired receipt under a grant naming Wi-Fi.
        with tempfile.TemporaryDirectory() as tmp:
            token = "c" * 64
            (Path(tmp) / "network").mkdir()
            (Path(tmp) / "network" / (token + ".json")).write_text(json.dumps({"backend": "dhcpcd", "device": "eth0"}))
            script = '''. "$1/src/undo.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
panel_section_ok() { :; }
bar_wired() { echo eth0; }
bar_wireless() { echo wlan0; }
network_action() { echo "checked $4" >&2; }
panel_gate "$2" restore "$3"
'''
            def gate(section):
                return subprocess.run(["sh", "-c", script, "gate", str(REPO), section, token], env={**os.environ, "STATE_DIR": tmp},
                                      capture_output=True, text=True, timeout=10)
            wifi, wired = gate("wifi"), gate("wired")
            self.assertEqual((wifi.returncode, wifi.stdout.strip(), wifi.stderr), (1, "that receipt's interface is not a wifi interface here", ""))
            self.assertEqual((wired.returncode, wired.stdout.strip(), wired.stderr), (0, token, "checked wired\n"))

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
                self.assertIn("a network manager is already installed", refused.stdout)
                self.assertEqual((root / "native.log").read_text(), log)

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
 four=(s["ipv4.addresses"] or "192.0.2.10/24").replace(",", " ").split()
 print(json.dumps([{"ifname":"eth0","addr_info":[{"family":"inet","local":v.split("/")[0],"prefixlen":int(v.split("/")[1]),"scope":"global"} for v in four]
                   + [{"family":"inet6","local":v.split("/")[0],"prefixlen":int(v.split("/")[1]),"scope":"global"} for v in entries]}]))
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
flags=[]
while len(sys.argv)>1 and sys.argv[1] in ('-I','-B'): flags.append(sys.argv.pop(1))   # the shell starts its Python isolated: the script is the first word after the flags
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/network.py'):
 spec=importlib.util.spec_from_file_location('fixture_network',sys.argv[1]); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
 module.lease_dns=lambda *_: None
 module.applied_policy=lambda device,uuid,family='ipv4': {key:json.loads((Path(os.environ['NETWORK_TEST_ROOT'])/'profile.json').read_text())[key] for key in (family+'.method',family+'.ignore-auto-dns')}
 module.write=lambda uuid,values,target,before,*metadata: module.native('connection','modify','path',target['connection'],*[v for key in module.fields(module.family_of(values)) for v in (key,values[key])])
 module.address_data=lambda _,family="ipv4": [dict(address=str(v.ip),prefix=v.network.prefixlen) for v in (ipaddress.ip_interface(x) for x in json.loads((Path(os.environ['NETWORK_TEST_ROOT'])/'profile.json').read_text())[family+'.addresses'].replace(',', ' ').split())]
 module.reapply=lambda device,*_: module.native('device','reapply',device)
 module.identity=lambda *_: dict(bus='a'*32,owner=':1.7',interface='eth0',device='/device/1',active='/active/1',connection='/profile/1',uuid='00000000-1111-2222-3333-444444444444')
 sys.argv=sys.argv[1:]; sys.exit(module.main())
os.execv(sys.executable,[sys.executable,*flags,*sys.argv[1:]])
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
                    process = consent.spawn([str(REPO / "spark-shell"), "provide", "wired"], env,
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    output, error = process.communicate(json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}) + "\n" + '{"jsonrpc":"2.0","method":"notifications/initialized"}\n' + payload + "\n", timeout=20)
                    self.assertEqual(process.returncode, 0, error)
                    return next(json.loads(line) for line in output.splitlines() if json.loads(line).get("id") == 1)
                finally:
                    consent.close()
            rows = rpc("resources/read", {"uri": "spark-shell://wired/rows"})
            listed = json.loads(rows["result"]["contents"][0]["text"])["rows"]
            opens = next(r for r in listed if r.get("children") == "spark-shell://wired/rows/network/eth0")
            self.assertEqual(opens["more"], [], "the ip address row opens its page, which holds every change")
            settings = rpc("resources/read", {"uri": "spark-shell://wired/rows/network/eth0"})
            controls = json.loads(settings["result"]["contents"][0]["text"])["rows"]
            method = next(r for r in controls if r["id"] == "method")
            self.assertEqual([v["sent"] for v in method["step"]["values"]], ["automatic", "manual", "off", "link-local only"])
            selected = method["step"]["values"][0]["tool"]["arguments"]["device"]
            self.assertTrue(selected.startswith("net:eth0:"))
            selected6 = next(r for r in controls if r["id"] == "ipv6:dns")["tool"]["arguments"]["device"]
            self.assertEqual(selected6, selected.replace("net:", "net6:", 1))
            self.assertEqual({r["id"]: r["tool"]["ask"] for r in controls if r.get("row_kind") == "text" and not r.get("muted")}, {"dns": ["servers"], "ipv6:dns": ["servers"]},
                             "automatic: the address and the gateway are dimmed, the dns typed")
            result = rpc("tools/call", {"name": "wired_address", "arguments": {"device": selected, "address": "192.0.2.8/24", "gateway": "192.0.2.1"}})
            self.assertFalse(result["result"].get("isError"), result)
            undo = result["result"]["structuredContent"]["undo"]
            self.assertEqual(undo["name"], "wired_restore")
            self.assertEqual(json.loads((root / "profile.json").read_text())["ipv4.addresses"], "192.0.2.8/24")
            result = rpc("tools/call", undo)
            self.assertFalse(result["result"].get("isError"), result)
            self.assertEqual(json.loads((root / "profile.json").read_text()), original)
            for name, values in (("wired_address", {"address": "2001:db8::8/64", "gateway": "fe80::1"}),
                                 ("wired_dns", {"servers": "2001:db8::53,2001:db8::54"})):
                result = rpc("tools/call", {"name": name, "arguments": {"device": selected6, **values}})
                self.assertFalse(result["result"].get("isError"), result)
                current = json.loads((root / "profile.json").read_text())
                self.assertEqual({k: current[k] for k in network.FIELDS}, {k: original[k] for k in network.FIELDS})
                undo = result["result"]["structuredContent"]["undo"]
                restored = rpc("tools/call", undo)
                self.assertFalse(restored["result"].get("isError"), restored)
                self.assertEqual(json.loads((root / "profile.json").read_text()), original)
            rejected = rpc("tools/call", {"name": "wired_address", "arguments": {"device": selected6, "address": "192.0.2.8/24", "gateway": "none"}})
            self.assertTrue(rejected["result"].get("isError"), rejected)
            bad = rpc("tools/call", {"name": "wired_dns", "arguments": {"device": selected, "servers": "192.0.2.53;exec"}})
            self.assertIn("error", bad)
            self.assertEqual(json.loads((root / "profile.json").read_text()), original)


class Page(unittest.TestCase):
    """A connection's page: what the interface holds now on any stack, and a change only where one can be made."""
    SCRIPT = '''set -eu
OS=Linux; ROOT=$PAGE/root; TMP=$PAGE/tmp; STATE_DIR=$PAGE/state; REPO=$PAGE_REPO; SCRUB_JQ=.
. "$REPO/src/lang.sh"
mkdir_private() { mkdir -p "$1"; }
. "$REPO/src/devices.sh"
scrub_text() { cat; }
bar_wired() { echo eth0; }
bar_wireless() { echo wlan0; }
ip() {   # the kernel's answers, as files; with a file named late, the routes a moment after the addresses
    case "$*" in
        '-j addr show dev '*) cat "$PAGE/addr.json" ;;
        '-j -4 route show default dev '*) [ ! -e "$PAGE/late" ] || sleep .3; cat "$PAGE/route4.json" ;;
        '-j -6 route show default dev '*) cat "$PAGE/route6.json" ;;
        *) return 1 ;;
    esac
}
# the page's own resolver, never the machine's (CI's runner has one, and an eth0): with no file it answers nothing
resolvectl() { [ "$1 $2" = "dns eth0" ] && [ -e "$PAGE/resolved" ] && cat "$PAGE/resolved"; }
python3() {   # lib/network.py's answer for one family: its JSON on stdout, a refusal's words on stderr
    [ "$1" != -I ] || shift   # the page starts it isolated: the script comes after the flag
    _answer=$PAGE/$4.json
    [ -e "$_answer" ] || { echo '{"status": "absent"}'; echo 'no native network profile takes these settings' >&2; return 1; }
    cat "$_answer"; [ ! -e "$PAGE/$4.refused" ] || { cat "$PAGE/$4.refused" >&2; return 1; }
}
"$@"
'''

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.page = Path(folder.name).resolve()
        for name in ("root/etc", "tmp", "state"):
            (self.page / name).mkdir(parents=True)
        self.write("addr.json", [{"ifname": "eth0", "operstate": "UP", "addr_info": [
            {"family": "inet", "local": "192.0.2.9", "prefixlen": 24, "scope": "global", "dynamic": True},
            {"family": "inet6", "local": "2001:db8::9", "prefixlen": 64, "scope": "global", "dynamic": True},
            {"family": "inet6", "local": "2001:db8::dead", "prefixlen": 64, "scope": "global", "deprecated": True},
            {"family": "inet6", "local": "fe80::9", "prefixlen": 64, "scope": "link"}]}])
        self.write("route4.json", [{"dst": "default", "gateway": "192.0.2.1", "dev": "eth0"}])
        self.write("route6.json", [{"dst": "default", "gateway": "fe80::1", "dev": "eth0"}])
        (self.page / "root/etc/resolv.conf").write_text("# made by a manager\nnameserver 192.0.2.53\nnameserver 2001:db8::53\n")

    def write(self, name, value):
        (self.page / name).write_text(json.dumps(value))

    def call(self, *arguments, expected=0):
        result = subprocess.run(["sh", "-c", self.SCRIPT, "page", *arguments], capture_output=True, text=True, timeout=20,
                                env={**os.environ, "PAGE": str(self.page), "PAGE_REPO": str(REPO)})
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    @staticmethod
    def said(page):
        """The page as a person reads it: each row's group, name and value."""
        def value(row):
            step = row.get("step")
            return step["values"][step["at"]]["shown"] if step else (row.get("columns") or [""])[0]
        return [(row["group"], row["text"], value(row)) for row in page["rows"]]

    def rows(self, section="wired", device="eth0"):
        page = self.call("provide_network_rows", section, device)
        self.assertEqual(page["short"], [row["id"] for row in page["rows"]])
        return page, [(row["group"], row["text"]) for row in page["rows"]]

    def test_no_manager_takes_the_settings_and_the_page_is_what_the_interface_holds(self):
        # systemd-networkd, ifupdown, a dhcp client without its socket: v0.181 opened a blank page with three
        # rows that refused, and "this IPv6 interface needs an active native NetworkManager profile".
        page, rows = self.rows()
        self.assertEqual((page["title"], page["state"]), ("ip address", "eth0 \u00b7 connected"))
        self.assertEqual(self.said(page), [
            ("ipv4", "method", "automatic"), ("ipv4", "address", "192.0.2.9/24"), ("ipv4", "gateway", "192.0.2.1"), ("ipv4", "dns", "192.0.2.53"),
            ("ipv6", "method", "automatic"), ("ipv6", "address", "2001:db8::9/64"), ("ipv6", "gateway", "fe80::1"), ("ipv6", "dns", "2001:db8::53"),
            (None, "not set from here", "no network manager here")])
        self.assertEqual([row["id"] for row in page["rows"]],
            ["method", "address", "gateway", "dns", "ipv6:method", "ipv6:address", "ipv6:gateway", "ipv6:dns", "held"])
        # facts, as every page says one (the UI/UX manager, 2026-12-25): the name full, the value muted
        self.assertTrue(all(row.get("tool") is None and row.get("step") is None and row.get("muted") and row.get("row_kind") == "fact"
                            for row in page["rows"][:-1]),
                        "facts, no row that refuses, and nothing called automatic that no manager here set")
        # the page's last row is its summary, which the dialog sets apart: that no change is taken here, and why
        self.assertEqual(page["rows"][-1], {"id": "held", "group": None, "text": "not set from here", "muted": True,
                                            "columns": ["no network manager here"]})
        # two servers a family: one row, the servers one after the other
        (self.page / "root/etc/resolv.conf").write_text("nameserver 192.0.2.53\nnameserver 192.0.2.54\nnameserver 2001:db8::53\n")
        self.assertEqual([(row["id"], row["columns"]) for row in self.rows()[0]["rows"] if row["id"].startswith("dns")],
                         [("dns", ["192.0.2.53, 192.0.2.54"])])

    def test_what_the_interface_holds_is_named_in_a_persons_words(self):
        live = self.call("network_live", "eth0")
        self.assertEqual(live, {"up": True,
            "ipv4": {"addresses": ["192.0.2.9/24"], "dynamic": True, "local": False, "gateway": "192.0.2.1"},
            "ipv6": {"addresses": ["2001:db8::9/64"], "dynamic": True, "local": False, "gateway": "fe80::1"},
            "dns": {"ipv4": ["192.0.2.53"], "ipv6": ["2001:db8::53"]}})
        # an address typed by hand; IPv6 with its link address alone; a cable out
        self.write("addr.json", [{"ifname": "eth0", "operstate": "DOWN", "addr_info": [
            {"family": "inet", "local": "192.0.2.9", "prefixlen": 24, "scope": "global"},
            {"family": "inet6", "local": "fe80::9", "prefixlen": 64, "scope": "link"}]}])
        self.write("route6.json", [])
        page, rows = self.rows()
        self.assertEqual(page["state"], "eth0 \u00b7 not connected")
        self.assertEqual(self.said(page)[0], ("ipv4", "method", "manual"))
        self.assertEqual([(text, value) for group, text, value in self.said(page) if group == "ipv6"],
                         [("method", "link-local only"), ("address", "fe80::9/64"), ("dns", "2001:db8::53")])
        # nothing held at all, and the kernel's tool not answering: said, never a failed page
        self.write("addr.json", [{"ifname": "eth0", "operstate": "DOWN", "addr_info": []}])
        self.write("route4.json", [])
        (self.page / "root/etc/resolv.conf").unlink()
        nothing = [("ipv4", "method", "no address"), ("ipv6", "method", "no address"), (None, "not set from here", "no network manager here")]
        self.assertEqual(self.said(self.rows()[0]), nothing)
        (self.page / "addr.json").write_text("not json")
        self.assertEqual(self.said(self.rows()[0]), nothing)

    def test_an_answer_that_is_not_json_says_nothing_where_sigpipe_is_ignored(self):
        # A service manager and GitHub's runners start a program with SIGPIPE ignored: a write into a pipe whose
        # reader left is then told on stderr. The first reader piped its three answers into one jq, which leaves at
        # an answer that is not JSON: the next answer's write failed, and `want --json` held "printf: I/O error".
        (self.page / "addr.json").write_text("2: eth0    inet 192.0.2.10/24 brd 192.0.2.255 scope global eth0\n")
        (self.page / "late").touch()
        result = subprocess.run(["sh", "-c", "trap '' PIPE\n" + self.SCRIPT, "page", "network_live", "eth0"], capture_output=True,
                                text=True, timeout=20, env={**os.environ, "PAGE": str(self.page), "PAGE_REPO": str(REPO)})
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(json.loads(result.stdout), {"up": False,
            "ipv4": {"addresses": [], "dynamic": False, "local": False, "gateway": ""},
            "ipv6": {"addresses": [], "dynamic": False, "local": False, "gateway": ""}, "dns": {"ipv4": [], "ipv6": []}})

    def test_a_local_resolver_is_asked_which_servers_this_link_uses(self):
        (self.page / "root/etc/resolv.conf").write_text("nameserver 127.0.0.53\noptions edns0\n")
        (self.page / "resolved").write_text("Link 2 (eth0): 192.0.2.53 2001:db8::53%2\n")
        self.assertEqual(self.call("network_live", "eth0")["dns"], {"ipv4": ["192.0.2.53"], "ipv6": ["2001:db8::53"]})
        # A long list wraps onto lines without the link's name. The first reader cut every line at its first
        # colon: a wrapped IPv6 server lost its first group.
        (self.page / "resolved").write_text("Link 2 (eth0): 2001:db8::53%2\n               2001:db8::54\n               192.0.2.53\n")
        self.assertEqual(self.call("network_live", "eth0")["dns"], {"ipv4": ["192.0.2.53"], "ipv6": ["2001:db8::53", "2001:db8::54"]})
        # Installed, and not the resolver in use (it answers nothing for the link): the file's own line, not an empty list.
        for silent in ("", "Link 2 (eth0):\n"):
            (self.page / "resolved").write_text(silent)
            self.assertEqual(self.call("network_live", "eth0")["dns"], {"ipv4": ["127.0.0.53"], "ipv6": []})
        (self.page / "resolved").unlink()   # no answer at all: the file's own line
        self.assertEqual(self.call("network_live", "eth0")["dns"], {"ipv4": ["127.0.0.53"], "ipv6": []})

    def test_a_link_that_never_tells_its_state_is_up_by_its_carrier(self):
        # USB tethering and some drivers leave operstate UNKNOWN. The first page said "not connected" above their address.
        address = [{"family": "inet", "local": "192.0.2.9", "prefixlen": 24, "scope": "global", "dynamic": True}]
        for state, flags, up in (("UNKNOWN", ["BROADCAST", "UP", "LOWER_UP"], True), ("UNKNOWN", ["BROADCAST", "UP"], False),
                                 ("UNKNOWN", None, False), ("DOWN", ["BROADCAST", "UP", "LOWER_UP"], False), ("UP", ["UP"], True)):
            with self.subTest(state=state, flags=flags):
                link = {"ifname": "eth0", "operstate": state, "addr_info": address}
                self.write("addr.json", [link if flags is None else {**link, "flags": flags}])
                self.assertEqual(self.call("network_live", "eth0")["up"], up)
                self.assertEqual(self.rows()[0]["state"], "eth0 \u00b7 " + ("connected" if up else "not connected"))

    def shown(self, family, **more):
        settings = {family + ".method": "auto", family + ".addresses": "", family + ".gateway": "", family + ".dns": "",
                    family + ".ignore-auto-dns": "no"}
        return {"target": ("net:" if family == "ipv4" else "net6:") + "a" * 64, "settings": settings, **more}

    def test_a_manager_that_takes_changes_makes_the_method_a_pick_and_the_values_typed_rows(self):
        # decisions 9 and 13: the method a pick of what this machine sets (automatic, manual, off, link-local only), the address, the gateway
        # and the dns typed rows, each with its exact target; the address and the gateway dimmed while it is automatic
        self.write("show.json", self.shown("ipv4"))
        self.write("show6.json", self.shown("ipv6"))
        page, rows = self.rows("wifi", "wlan0")
        self.assertEqual([(text, value) for group, text, value in self.said(page) if group == "ipv4"],
                         [("method", "automatic"), ("address", "192.0.2.9/24"), ("gateway", "192.0.2.1"), ("dns", "automatic")])
        method = next(row for row in page["rows"] if row["id"] == "method")
        self.assertEqual((method["row_kind"], method["step"]["kind"], [v["sent"] for v in method["step"]["values"]]), ("choice", "pick", ["automatic", "manual", "off", "link-local only"]))
        self.assertEqual([v["tool"] for v in method["step"]["values"][2:]],
                         [{"name": "wifi_method", "arguments": {"device": "net:" + "a" * 64, "method": m}, "said": s} for m, s in (("off", "off"), ("link-local", "link-local only"))])
        self.assertEqual(method["step"]["values"][0]["tool"], {"name": "wifi_auto", "arguments": {"device": "net:" + "a" * 64}, "said": "automatic"})
        self.assertEqual(method["step"]["values"][1]["tool"], {"name": "wifi_address", "arguments": {"device": "net:" + "a" * 64, "address": "192.0.2.9/24",
                                                               "gateway": "192.0.2.1"}, "said": "manual"})
        self.assertEqual([row["id"] for row in page["rows"] if row.get("muted")], ["address", "gateway", "ipv6:address", "ipv6:gateway"])
        dns = next(row for row in page["rows"] if row["id"] == "ipv6:dns")
        self.assertEqual((dns["row_kind"], dns["tool"]), ("text", {"name": "wifi_dns", "arguments": {"device": "net6:" + "a" * 64}, "ask": ["servers"], "said": "dns"}))
        # a manual profile whose link is down still shows what was typed, each value a typed row, and dns typed by hand is not called automatic
        fixed = self.shown("ipv4")
        fixed["settings"].update({"ipv4.method": "manual", "ipv4.addresses": "192.0.2.77/24, 192.0.2.78/24", "ipv4.gateway": "192.0.2.1",
                                  "ipv4.dns": "192.0.2.5", "ipv4.ignore-auto-dns": "yes"})
        self.write("show.json", fixed)
        self.write("addr.json", [{"ifname": "eth0", "operstate": "DOWN", "addr_info": []}])
        self.write("route4.json", [])
        page, rows = self.rows()
        self.assertEqual([(text, value) for group, text, value in self.said(page) if group == "ipv4"],
                         [("method", "manual"), ("address", "192.0.2.77/24"), ("address", "192.0.2.78/24"), ("gateway", "192.0.2.1"), ("dns", "192.0.2.53")])
        typed = {row["id"]: row["tool"] for row in page["rows"] if row.get("row_kind") == "text" and row["group"] == "ipv4"}
        self.assertEqual(typed, {
            "address": {"name": "wired_address", "arguments": {"device": "net:" + "a" * 64, "gateway": "192.0.2.1"}, "ask": ["address"], "said": "address"},
            "gateway": {"name": "wired_address", "arguments": {"device": "net:" + "a" * 64, "address": "192.0.2.77/24"}, "ask": ["gateway"], "said": "gateway"},
            "dns": {"name": "wired_dns", "arguments": {"device": "net:" + "a" * 64}, "ask": ["servers"], "said": "dns"}})
        (self.page / "root/etc/resolv.conf").unlink()
        self.assertIn(("ipv4", "dns", "192.0.2.5"), self.said(self.rows()[0]))

    def test_a_manager_that_cannot_take_a_change_says_why_once_and_offers_no_row_that_refuses(self):
        # dhcpcd 10.5.x, as on Void: the values, then one muted line for the page, no edit row (v0.181: three rows that refused)
        why = "a fixed address or DNS is not set from here: dhcpcd 10.5.2 can stop when asked to change"
        self.write("show.json", self.shown("ipv4", mutable=False, why=why))
        page, rows = self.rows()
        self.assertEqual([(text, value) for group, text, value in self.said(page) if group == "ipv4"],
            [("method", "automatic"), ("address", "192.0.2.9/24"), ("gateway", "192.0.2.1"), ("dns", "192.0.2.53")])
        self.assertEqual(page["rows"][-1], {"id": "held", "group": None, "text": "not set from here", "muted": True,
                                            "columns": ["dhcpcd 10.5.2 can stop when asked to change"]},
                         "the last row, where the dialog sets a summary apart: the manager's own cause before any other")
        self.assertEqual([row["id"] for row in page["rows"] if row.get("muted") and row.get("row_kind") != "fact"], ["held"], "said once")
        self.assertFalse([row for row in page["rows"] if row.get("tool") or row.get("step")])
        # a refusal of the read is said in its own words, under that family's values
        self.write("show6.json", {"status": "unconfirmed"})
        (self.page / "show6.refused").write_text("the native network profile changed; refresh the page\n")
        page, rows = self.rows()
        self.assertEqual([(row["id"], row["text"], row.get("muted")) for row in page["rows"] if row["group"] == "ipv6"][-1],
                         ("ipv6:unread", "the native network profile changed; refresh the page", True))
        self.assertEqual(page["rows"][-1]["columns"], ["dhcpcd 10.5.2 can stop when asked to change"])
        # refused for both: its words under each, and no line that guesses why
        (self.page / "show.json").write_text(json.dumps({"status": "unconfirmed"}))
        (self.page / "show.refused").write_text("the native network profile changed; refresh the page\n")
        self.assertEqual([row["id"] for row in self.rows()[0]["rows"] if row.get("muted") and row.get("row_kind") != "fact"], ["unread", "ipv6:unread"])

    def test_networkmanager_with_no_connection_in_use_says_that_and_one_that_did_not_answer_says_so(self):
        # Wi-Fi off a network on a NetworkManager machine: its settings are a connection's, and none is in use.
        # The first page said "no manager here takes its settings" there.
        for action in ("show", "show6"):
            self.write(action + ".json", {"status": "idle"})
            (self.page / (action + ".refused")).write_text("this interface has no active NetworkManager profile; its native manager keeps control\n")
        page, rows = self.rows()
        self.assertEqual(page["rows"][-1], {"id": "held", "group": None, "text": "not set from here", "muted": True,
                                            "columns": ["no connection in use"]})
        self.assertEqual([row["id"] for row in page["rows"] if row.get("muted") and row.get("row_kind") != "fact"], ["held"])
        self.assertFalse([text for group, text in rows if "NetworkManager" in text or "native" in text])
        # NetworkManager that did not answer is said as that, under each family, with no line that guesses why.
        for action in ("show", "show6"):
            self.write(action + ".json", {"status": "failed"})
            (self.page / (action + ".refused")).write_text("NetworkManager did not answer; check the native connection\n")
        page, rows = self.rows()
        self.assertEqual([(row["id"], row["text"]) for row in page["rows"] if row.get("muted") and row.get("row_kind") != "fact"],
                         [("unread", "NetworkManager did not answer; check the native connection"),
                          ("ipv6:unread", "NetworkManager did not answer; check the native connection")])

    def test_a_family_that_takes_no_change_beside_one_that_does_says_so_in_its_own_group(self):
        # an older dhcpcd sets IPv4 and nothing here sets IPv6: the page still ends in what it takes, or in why not
        self.write("show.json", self.shown("ipv4"))
        page, rows = self.rows()
        self.assertEqual([row["id"] for row in page["rows"] if row["group"] == "ipv4" and (row.get("step") or row.get("tool"))], ["method", "dns"])
        self.assertEqual(page["rows"][-1], {"id": "ipv6:held", "group": "ipv6", "text": "not set from here", "muted": True,
                                            "columns": ["no network manager here"]})
        self.assertEqual([row["id"] for row in page["rows"] if row.get("row_kind") == "fact"],
                         ["address", "gateway", "ipv6:method", "ipv6:address", "ipv6:gateway", "ipv6:dns"], "facts while automatic and where nothing sets them")
        self.assertEqual([row["id"] for row in page["rows"] if row.get("muted") and row.get("row_kind") != "fact"], ["ipv6:held"], "the family said once")

    def test_off_and_link_local_only_are_networkmanagers_and_the_gateway_waits_for_an_address(self):
        # decision 13 on dhcpcd: automatic and manual only, its file sets no off and no link-local only
        self.write("show.json", self.shown("ipv4", profile="dhcpcd:eth0"))
        method = next(row for row in self.rows()[0]["rows"] if row["id"] == "method")
        self.assertEqual([v["sent"] for v in method["step"]["values"]], ["automatic", "manual"])
        # off, no address: the address typed, and no gateway row until an address is set: a row never shows dimmed and
        # empty (the UI/UX manager, 2026-12-25)
        off = self.shown("ipv4")
        off["settings"]["ipv4.method"] = "disabled"
        self.write("show.json", off)
        self.write("addr.json", [{"ifname": "eth0", "operstate": "UP", "addr_info": []}])
        self.write("route4.json", [])
        page = self.rows()[0]
        rows = {row["id"]: row for row in page["rows"] if row["group"] == "ipv4"}
        self.assertEqual(rows["method"]["step"]["values"][rows["method"]["step"]["at"]]["sent"], "off")
        self.assertEqual([v["sent"] for v in rows["method"]["step"]["values"]], ["automatic", "off", "link-local only"], "manual needs an address")
        self.assertEqual((rows["address"]["columns"], rows["address"]["row_kind"]), ([], "text"), "no address held: one to type")
        self.assertNotIn("gateway", rows, "no gateway known and none to type")
        # link-local only: the link's own address, no gateway to type and no manual made of it
        self.write("addr.json", [{"ifname": "eth0", "operstate": "UP", "addr_info": [
            {"family": "inet", "local": "169.254.7.9", "prefixlen": 16, "scope": "link"}]}])
        local = self.shown("ipv4")
        local["settings"]["ipv4.method"] = "link-local"
        self.write("show.json", local)
        rows = {row["id"]: row for row in self.rows()[0]["rows"] if row["group"] == "ipv4"}
        self.assertEqual([v["sent"] for v in rows["method"]["step"]["values"]], ["automatic", "off", "link-local only"])
        self.assertEqual(rows["method"]["step"]["values"][rows["method"]["step"]["at"]]["sent"], "link-local only")
        self.assertEqual(rows["address"]["row_kind"], "text")
        self.assertNotIn("gateway", rows, "link-local only: no gateway")

    def test_only_this_sections_own_interface_has_a_page(self):
        self.call("provide_network_rows", "wired", "wlan0", expected=1)
        self.call("provide_network_rows", "wifi", "eth0", expected=1)
        self.call("provide_network_rows", "vpn", "eth0", expected=1)


if __name__ == "__main__":
    unittest.main()
