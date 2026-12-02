#!/usr/bin/env python3
"""Network profile transactions: only native IPv4 fields, exact undo and failure."""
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
from mcp_client import Consent
spec = importlib.util.spec_from_file_location("network", REPO / "lib/network.py")
network = importlib.util.module_from_spec(spec)
spec.loader.exec_module(network)
UUID = "00000000-1111-2222-3333-444444444444"


class NativeRecovery(unittest.TestCase):
    """Use production Update2 and receipts with a native settings transport."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.target = dict(interface="eth0", owner=":1.7", connection="/profile/1", uuid=UUID)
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
                patch.object(network, "reapply"), patch.object(network, "verify")):
            mock.start()
            self.addCleanup(mock.stop)

    def object(self, owner, path, **_):
        self.assertEqual((owner, path), (self.target["owner"], self.target["connection"]))
        return self

    def Get(self, interface, key, **_):
        return {"VersionId": self.version, "Unsaved": self.unsaved}[key]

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

    def read(self, uuid):
        group = self.public["ipv4"]
        return dict(zip(network.FIELDS, (group["method"],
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
        def interrupted(argv, **_):
            self.assertEqual(argv.count("--receipt"), 1)
            token = argv[argv.index("--receipt") + 1]
            self.assertRegex(token, r"^[0-9a-f]{64}$")
            pointer = self.folder / (token + ".json")
            self.assertEqual(json.loads(pointer.read_text()), {"backend": "dhcpcd"})
            dispatched.append(pointer)
            raise subprocess.TimeoutExpired("helper", 50)
        with patch.object(network.subprocess, "run", side_effect=interrupted), \
                self.assertRaises(network.Refused) as error:
            network.dhcpcd(self.folder, "dns", network.reference("eth0", self.target), ["192.0.2.53"])
        self.assertEqual(error.exception.status, "unconfirmed")
        records = list(self.folder.glob("*.json"))
        self.assertEqual(len(records), 1)
        self.assertEqual(records, dispatched)
        self.assertEqual(json.loads(records[0].read_text()), {"backend": "dhcpcd"})


class Network(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "network"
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
        addresses = patch.object(network, "address_data", lambda _: [dict(address=str(v.ip), prefix=v.network.prefixlen)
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
        calls = 0
        def replaced(*args):
            nonlocal calls
            save(*args)
            calls += 1
            if calls == 2:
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
        def replaced(uuid):
            result = read(uuid)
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

    def test_hidden_network_uses_each_native_backend_without_password_arguments(self):
        for backend in ("nmcli", "iwctl", "wpa_cli"):
            with self.subTest(backend=backend), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                bin_dir = root / "bin"
                bin_dir.mkdir()
                (root / "config/spark-shell").mkdir(parents=True)
                (root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
                (root / "sys/class/net/wlan0/wireless").mkdir(parents=True)
                (root / "os-release").write_text("ID=fixture\n")
                (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")
                (bin_dir / "dbus-send").write_text('#!/bin/sh\nif [ "$NETWORK_TEST_BACKEND" = iwctl ]; then echo boolean true; else echo boolean false; fi\n')
                stub = "#!" + sys.executable + "\n" + '''import json, os, sys
from pathlib import Path
r=Path(os.environ["NETWORK_TEST_ROOT"]); name=Path(sys.argv[0]).name; a=sys.argv[1:]
with (r/"argv").open("a") as f: f.write(json.dumps([name,*a])+"\\n")
if name=="wpa_passphrase":
    pw=sys.stdin.read(); print("#psk="+pw); print("psk="+"a"*64); sys.exit()
if name != os.environ["NETWORK_TEST_BACKEND"]: sys.exit(1)
if name=="nmcli":
    if a==["-t","-f","RUNNING","general"]: print("running")
    elif a==["-g","GENERAL.NM-MANAGED","device","show","wlan0"]: print("yes")
    elif a==["-t","-e","yes","-f","IN-USE,SSID","dev","wifi","list"] and (r/"received").exists(): print("*:hidden cafe")
    elif a[:5]==["--ask","dev","wifi","connect","hidden cafe"]:
        (r/"received").write_text(sys.stdin.read()); print("connected")
elif name=="iwctl":
    if a==["station","wlan0","show"]: print("Connected network hidden cafe" if (r/"received").exists() else "Station wlan0\\nState disconnected")
    elif a==["station","wlan0","connect-hidden","hidden cafe"]:
        if not sys.stdin.isatty(): sys.exit(5)
        import termios, tty
        tty.setraw(sys.stdin.fileno())
        print("Passphrase: ", end="", flush=True)
        received=b""
        while True:
            chunk=os.read(sys.stdin.fileno(), 256)
            if b"\\n" in chunk:
                # Native readline cannot mask and submit in one input batch.
                if chunk != b"\\n": sys.exit(6)
                break
            received += chunk
            os.write(sys.stdout.fileno(), b"*" * len(chunk))
        (r/"received").write_bytes(received)
elif name=="wpa_cli":
    if a[:2]==["-i","wlan0"]: a=a[2:]
    if not a: (r/"wire").write_text(sys.stdin.read()); print("OK")
    elif a==["status"]:
        if (r/"selected").exists(): print("ssid=hidden cafe\\nwpa_state=COMPLETED")
    elif a==["add_network"]: print(2)
    elif a==["reassociate"]: (r/"selected").touch(); print("OK")
    else: print("OK")
'''
                for name in ("nmcli", "iwctl", "wpa_cli", "wpa_passphrase"):
                    (bin_dir / name).write_text(stub)
                for path in bin_dir.iterdir():
                    path.chmod(0o755)
                env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"],
                       "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
                       "SPARK_SHELL_SYS": str(root / "sys"), "SPARK_OS_RELEASE": str(root / "os-release"),
                       "NETWORK_TEST_ROOT": tmp, "NETWORK_TEST_BACKEND": backend}
                password = 'quoted "password" with spaces'
                request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wifi_hidden", "arguments": {"name": "hidden cafe", "password": password}}})
                out = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), str(REPO / "spark-shell"), "provide", "wifi"], input=json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}) + "\n" + '{"jsonrpc":"2.0","method":"notifications/initialized"}\n' + request + "\n", text=True, capture_output=True, env=env, timeout=20)
                self.assertEqual(out.returncode, 0, out.stderr)
                result = next(json.loads(line) for line in out.stdout.splitlines() if json.loads(line).get("id") == 1)
                self.assertFalse(result["result"].get("isError"), result)
                self.assertIn("connected to hidden cafe", result["result"]["structuredContent"]["receipt"])
                argv = (root / "argv").read_text()
                self.assertNotIn(password, argv + out.stdout + out.stderr)
                self.assertNotIn("a" * 64, argv + out.stdout + out.stderr)
                if backend == "wpa_cli":
                    self.assertNotIn('"iwctl"', argv)
                    self.assertNotIn('"select_network"', argv)
                    self.assertNotIn('"enable_network", "all"', argv)
                    self.assertEqual((root / "wire").read_text(), "set_network 2 psk " + "a" * 64 + "\n")
                    self.assertIn('"scan_ssid", "1"', argv)
                else:
                    self.assertEqual((root / "received").read_text().rstrip("\n"), password)
                    self.assertIn('"hidden", "yes"' if backend == "nmcli" else '"connect-hidden"', argv)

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
            (root / "profile.json").write_text(json.dumps(original))
            programs = {"uname": "#!/bin/sh\necho Linux\n", "ip": "#!/bin/sh\nexit 0\n",
                        "nmcli": "#!" + sys.executable + "\n" + '''import json, os, sys
from pathlib import Path
p=Path(os.environ["NETWORK_TEST_ROOT"])/"profile.json"
a=sys.argv[1:]
if a[:4] == ["--wait","15","--colors","no"]: a=a[4:]
if a[:2] == ["-g","GENERAL.CON-UUID"]: print("00000000-1111-2222-3333-444444444444")
elif a[:3] == ["--escape","no","-g"]:
 s=json.loads(p.read_text())
 print(({"IP4.ADDRESS": s["ipv4.addresses"] or "192.0.2.10/24", "IP4.GATEWAY": s["ipv4.gateway"], "IP4.DNS": s["ipv4.dns"]} if a[3].startswith("IP4.") else s)[a[3]])
elif a[:3] == ["connection","modify","path"]: p.write_text(json.dumps(dict(zip(a[4::2],a[5::2]))))
elif a[:2] == ["device","reapply"]: pass
else: sys.exit(1)
'''}
            # The native manager is a fixture here, including applied policy.
            # The separate namespace proof exercises the real GIO/D-Bus read.
            programs["python3"] = "#!" + sys.executable + "\n" + '''import importlib.util,ipaddress,json,os,sys
from pathlib import Path
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/network.py'):
 spec=importlib.util.spec_from_file_location('fixture_network',sys.argv[1]); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
 module.applied_policy=lambda *_: {key:json.loads((Path(os.environ['NETWORK_TEST_ROOT'])/'profile.json').read_text())[key] for key in ('ipv4.method','ipv4.ignore-auto-dns')}
 module.write=lambda uuid,values,target,before,*metadata: module.native('connection','modify','path',target['connection'],*[v for key in module.FIELDS for v in (key,values[key])])
 module.address_data=lambda _: [dict(address=str(v.ip),prefix=v.network.prefixlen) for v in (ipaddress.IPv4Interface(x) for x in json.loads((Path(os.environ['NETWORK_TEST_ROOT'])/'profile.json').read_text())['ipv4.addresses'].replace(',', ' ').split())]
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
            result = rpc("tools/call", {"name": "lan_address", "arguments": {"device": selected, "address": "192.0.2.8/24", "gateway": "192.0.2.1"}})
            self.assertFalse(result["result"].get("isError"), result)
            undo = result["result"]["structuredContent"]["undo"]
            self.assertEqual(undo["name"], "lan_restore")
            self.assertEqual(json.loads((root / "profile.json").read_text())["ipv4.addresses"], "192.0.2.8/24")
            result = rpc("tools/call", undo)
            self.assertFalse(result["result"].get("isError"), result)
            self.assertEqual(json.loads((root / "profile.json").read_text()), original)
            bad = rpc("tools/call", {"name": "lan_dns", "arguments": {"device": selected, "servers": "192.0.2.53;exec"}})
            self.assertIn("error", bad)
            self.assertEqual(json.loads((root / "profile.json").read_text()), original)


if __name__ == "__main__":
    unittest.main()
