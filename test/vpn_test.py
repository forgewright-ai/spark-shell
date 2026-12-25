#!/usr/bin/env python3
"""VPN native identities, public configuration, permissions and hostile input."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import vpn

KEY = "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE="
SECRET = "synthetic-private-credential"


class Native(vpn.Profiles):
    def __init__(self):
        self.bus_id, self.owner, self.current_owner = "a" * 32, ":1.7", ":1.7"
        self.listeners = []
        def subscribe(callback, **kwargs):
            entry = {"callback": callback, **kwargs}
            self.listeners.append(entry)
            return SimpleNamespace(remove=lambda: self.listeners.remove(entry))
        self.bus = SimpleNamespace(get_name_owner=lambda _: self.current_owner, add_signal_receiver=subscribe)
        self.dbus = SimpleNamespace(Dictionary=lambda value=None, **_: dict(value or {}),
            Array=lambda value, **_: list(value), UInt32=int, UInt64=int, Boolean=bool)
        self.observer = vpn.Lifetime(self, "b" * 32)
        self.cancelled, self.deadline = lambda: False, float("inf")
        self.entries = {}
        for number, (name, protocol) in enumerate((("Office", "wireguard"), ("Office", "openvpn"), ("office", "wireguard"))):
            path = "/profile/" + str(number)
            self.entries[path] = {"version": 2, "unsaved": False, "settings": {
                "connection": {"id": name, "uuid": "00000000-1111-2222-3333-" + str(number).zfill(12),
                               "type": "wireguard" if protocol == "wireguard" else "vpn", "autoconnect": False},
                "ipv4": {"method": "manual", "address-data": [{"address": "192.0.2.10", "prefix": 24}],
                         "dns-data": ["192.0.2.53#dns.example"], "dns": [42], "never-default": True},
                "ipv6": {"method": "auto", "route-metric": 65},
                "wireguard": {"listen-port": 51820, "peers": [{"public-key": KEY,
                              "endpoint": "vpn.example:51820", "allowed-ips": ["192.0.2.0/24"], "preshared-key-flags": 1}]},
                "vpn": {"service-type": vpn.OPENVPN, "data": {"remote": "vpn.example", "port": "1194",
                        "proto-tcp": "no", "key": "/private/client.key", "future-option": SECRET}},
                "future-native-group": {"field": "preserve"}}}
        self.activations, self.mutations = [], []
        self.concurrent, self.noop, self.deny, self.unreadable = False, False, False, False
        self.after_write = lambda path: None

    def call(self, path, interface, method, *args):
        self.check()
        if self.unreadable:
            raise vpn.Refused("native readback unavailable", "unconfirmed")
        if method == "Get":
            _, key = args
            if key == "ActiveConnections":
                return [a["path"] for a in self.activations]
            if interface == vpn.PROPERTIES and args[0] == vpn.ACTIVE:
                active = next(a for a in self.activations if a["path"] == path)
                return active[{"Connection": "profile", "State": "state", "Devices": "devices"}[key]]
            return self.entries[path][{"VersionId": "version", "Unsaved": "unsaved"}[key]]
        if method == "ListConnections":
            return list(self.entries)
        if method == "GetSettings":
            return copy.deepcopy(self.entries[path]["settings"])
        if method == "Update2":
            if self.deny:
                raise vpn.Refused("the native VPN manager denied permission")
            value, flags, options = args
            if self.concurrent:
                self.entries[path]["version"] += 1
                self.entries[path]["settings"]["connection"]["id"] = "native edit"
            if options["version-id"] != self.entries[path]["version"]:
                raise vpn.Refused("native revision refused")
            self.dispatched = True
            self.mutations.append((path, method, flags))
            if not self.noop:
                self.entries[path]["settings"] = copy.deepcopy(value)
                self.entries[path]["version"] += 1
            self.after_write(path)
            return {}
        raise AssertionError("unexpected native call " + method)

    def emit(self, name, *args, **kwargs):
        for entry in self.listeners[:]:
            if entry["signal_name"] == name:
                entry["callback"](*args, **kwargs)


class Contracts(unittest.TestCase):
    def test_endpoint_validation_rejects_options_credentials_and_malformed_addresses(self):
        for value in ("--script-security", "you@example.com", "vpn.example\nup bad", "https://vpn.example",
                      "vpn.example;echo", "127.0.0.1", "::", "ff02::1", "fe80::1%eth0", "256.256.256.256",
                      "0x7f.1", "0x7f000001", "0x0", "0xe0.1"):
            with self.subTest(value=value), self.assertRaises(vpn.Refused):
                vpn.endpoint({"host": value, "port": 1194})
        self.assertEqual(vpn.endpoint({"host": "2001:db8::1", "port": 51820}), "[2001:db8::1]:51820")
        self.assertEqual(vpn.endpoint({"host": "VPN.Example", "port": 1194}), "vpn.example:1194")
        for value in (0, 65536, True, "1194", 1.5):
            with self.assertRaises(vpn.Refused):
                vpn.port(value)

    def test_complete_schema_refuses_private_fields_unknown_fields_and_wrong_peer(self):
        value = {"host": "vpn.example", "port": 51820, "peer": KEY}
        self.assertEqual(vpn.validate("wireguard", "endpoint", value), value)
        for key in ("private-key", "password", "preshared-key", "command", "up"):
            with self.assertRaises(vpn.Refused):
                vpn.validate("wireguard", "endpoint", {**value, key: SECRET})
        for key in (SECRET, "A" * 44, "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="):
            with self.assertRaises(vpn.Refused):
                vpn.validate("wireguard", "endpoint", {**value, "peer": key})
        for family, servers in ((4, ["::1"]), (6, ["192.0.2.53"]), (4, ["192.0.2.53", "192.0.2.53"]),
                                (4, ["192.0.2.53\npassword=" + SECRET])):
            with self.assertRaises(vpn.Refused):
                vpn.validate("openvpn", "dns", {"family": family, "servers": servers})


class Operations(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        state = patch.dict(os.environ, XDG_STATE_HOME=self.temp.name)
        state.start()
        self.addCleanup(state.stop)
        self.native = Native()
        self.addCleanup(self.native.observer.close)
        self.dbus = patch.dict(sys.modules, dbus=self.native.dbus)
        self.dbus.start()
        self.addCleanup(self.dbus.stop)

    def selected(self, index=0):
        return self.native.snapshot()[index]["id"]

    def endpoint(self, reference=None):
        return self.native.configure(reference or self.selected(), "endpoint",
            {"host": "new.example", "port": 51821, "peer": KEY})

    def test_untrusted_native_wireguard_endpoint_metadata_is_not_reflected(self):
        peer = self.native.entries["/profile/0"]["settings"]["wireguard"]["peers"][0]
        for address in ("user:" + SECRET + "@vpn.example:51820", SECRET + "@vpn.example:51820",
                        "vpn.example/" + SECRET + ":51820", "vpn.example\n" + SECRET + ":51820"):
            peer["endpoint"] = address
            output = json.dumps(self.native.snapshot())
            self.assertNotIn(SECRET, output)
            self.assertIn("configured by the native profile", output)
            with self.assertRaises(vpn.Refused):
                self.endpoint()
        self.assertEqual(self.native.mutations, [])

    def test_a_wifi_scan_is_no_change_to_the_vpn_session(self):
        names = {entry["signal_name"] for entry in self.native.listeners}
        self.assertFalse(names & {"AccessPointAdded", "AccessPointRemoved"})
        self.assertLessEqual({"NewConnection", "Removed", "DeviceRemoved", "PropertiesChanged"}, names)
        revision = self.native.observer.revision
        self.native.emit("AccessPointAdded", "/org/freedesktop/NetworkManager/AccessPoint/7")
        self.assertEqual(self.native.observer.revision, revision)

    def test_service_restart_monitor_loss_and_observer_restart_refuse_old_selection(self):
        for change in (lambda: self.native.emit("NameOwnerChanged", vpn.NM, ":1.7", ":1.8"),
                       lambda: self.native.observer.disconnected(),
                       lambda: setattr(self.native, "current_owner", ":1.8")):
            with self.subTest(change=change):
                native = self.native = Native()
                selected = self.selected()
                change()
                with self.assertRaises(vpn.Refused):
                    self.endpoint(selected)
                self.assertEqual(native.mutations, [])
                native.observer.close()

    def test_active_or_reactivated_profile_requires_a_fresh_selection_and_disconnect(self):
        selected = self.selected()
        self.native.activations = [{"path": "/active/1", "profile": "/profile/0", "state": 2, "devices": ["/device/1"]}]
        with self.assertRaises(vpn.Refused):
            self.endpoint(selected)
        selected = self.selected()
        with self.assertRaisesRegex(vpn.Refused, "disconnect"):
            self.endpoint(selected)
        self.assertEqual(self.native.mutations, [])

    def test_activation_and_device_incarnations_cannot_reuse_a_selected_reference(self):
        self.native.activations = [{"path": "/active/1", "profile": "/profile/0", "state": 2, "devices": ["/device/1"]}]
        selected = self.selected()
        self.native.emit("PropertiesChanged", vpn.NM, {"ActiveConnections": []}, [])
        self.native.emit("PropertiesChanged", vpn.NM, {"ActiveConnections": ["/active/1"]}, [])
        with self.assertRaises(vpn.Refused):
            self.native.selected(selected, mutable=True)
        selected = self.selected()
        self.native.emit("DeviceRemoved", "/device/1")
        with self.assertRaises(vpn.Refused):
            self.native.selected(selected, mutable=True)
        self.assertEqual(self.native.mutations, [])

    def test_invalidated_active_connection_property_ends_lifetime_instead_of_guessing(self):
        selected = self.selected()
        self.native.emit("PropertiesChanged", vpn.NM, {}, ["ActiveConnections"])
        with self.assertRaises(vpn.Refused):
            self.endpoint(selected)
        self.assertEqual(self.native.mutations, [])

    def test_snapshot_retry_never_retargets_a_replaced_selection(self):
        selected = self.selected()
        profile = self.native.profile
        replaced = False
        def racing_profile(path):
            nonlocal replaced
            value = profile(path)
            if not replaced:
                replaced = True
                self.native.emit("Removed", path="/profile/0")
                self.native.emit("NewConnection", "/profile/0")
            return value
        with patch.object(self.native, "profile", side_effect=racing_profile):
            with self.assertRaisesRegex(vpn.Refused, "stale"):
                self.endpoint(selected)
        self.assertNotEqual(self.selected(), selected)
        self.assertEqual(self.native.mutations, [])

    def test_snapshot_retry_respects_cancellation_and_monitor_loss(self):
        for cancelled in (True, False):
            with self.subTest(cancelled=cancelled):
                self.native = Native()
                self.addCleanup(self.native.observer.close)
                observed = self.native.observed_snapshot
                def ended():
                    observed()
                    if cancelled:
                        self.native.cancelled = lambda: True
                    else:
                        self.native.observer.disconnected()
                    return None
                with patch.object(self.native, "observed_snapshot", side_effect=ended) as read:
                    with self.assertRaises(vpn.Refused):
                        self.native.snapshot()
                    self.assertEqual(read.call_count, 1)
                self.assertEqual(self.native.mutations, [])

    def test_snapshot_does_not_retry_failed_native_readback(self):
        with patch.object(self.native, "profile", side_effect=vpn.Refused("readback unavailable")) as read:
            with self.assertRaisesRegex(vpn.Refused, "readback unavailable"):
                self.native.snapshot()
            self.assertEqual(read.call_count, 1)

    def test_disappearing_profile_discards_the_read_only_after_verified_absence(self):
        selected = self.selected()
        profile = self.native.profile
        def vanished(path):
            if path == "/profile/0":
                del self.native.entries[path]
                # Its lifecycle event has not arrived yet.
                raise vpn.Refused("object disappeared", "unconfirmed")
            return profile(path)
        with patch.object(self.native, "profile", side_effect=vanished):
            rows = self.native.snapshot()
        self.assertEqual({row['path'] for row in rows}, {'/profile/1', '/profile/2'})
        with self.assertRaisesRegex(vpn.Refused, "stale"):
            self.endpoint(selected)
        self.assertEqual(self.native.mutations, [])

    def test_profile_read_failure_cannot_hide_replacement_or_failed_enumeration(self):
        selected = self.selected()
        profile = self.native.profile
        for failure in ('replacement', 'enumeration'):
            def vanished(path):
                if path == '/profile/0':
                    if failure == 'replacement':
                        self.native.emit('Removed', path=path)
                        self.native.emit('NewConnection', path)
                    else:
                        self.native.unreadable = True
                    raise vpn.Refused('object disappeared', 'unconfirmed')
                return profile(path)
            with patch.object(self.native, 'profile', side_effect=vanished) as read:
                with self.assertRaises(vpn.Refused):
                    self.native.snapshot()
                self.assertEqual(read.call_count, 1)
            self.native.unreadable = False
        with self.assertRaisesRegex(vpn.Refused, 'stale'):
            self.endpoint(selected)
        self.assertEqual(self.native.mutations, [])

    def test_cancelled_and_expired_operations_do_not_mutate(self):
        selected = self.selected()
        self.native.cancelled = lambda: True
        with self.assertRaises(vpn.Refused):
            self.endpoint(selected)
        self.native.cancelled = lambda: False
        self.native.deadline = time.monotonic() - 1
        with self.assertRaises(vpn.Refused):
            self.endpoint(selected)
        self.assertEqual(self.native.mutations, [])

    def test_later_native_edit_to_owned_field_prevents_recovery(self):
        result = self.endpoint()
        entry = self.native.entries["/profile/0"]
        entry["settings"]["wireguard"]["peers"][0]["endpoint"] = "external.example:51822"
        entry["version"] += 1
        before = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore(result["undo"])
        self.assertEqual(len(self.native.mutations), before)
        self.assertEqual(entry["settings"]["wireguard"]["peers"][0]["endpoint"], "external.example:51822")

    def test_native_restart_or_observed_profile_replacement_prevents_recovery(self):
        result = self.endpoint()
        self.native.emit("Removed", path="/profile/0")
        with self.assertRaises(vpn.Refused):
            self.native.restore(result["undo"])
        self.native.observer.close()
        self.native.current_owner = self.native.owner = ":1.8"
        self.native.observer = vpn.Lifetime(self.native, "d" * 32)
        self.addCleanup(self.native.observer.close)
        with self.assertRaises(vpn.Refused):
            self.native.restore(result["undo"])

    def openvpn(self):
        return self.native.configure(self.selected(1), "endpoint", {"host": "new.example", "port": 443, "transport": "tcp"})

    def tamper(self, token, change):
        path = vpn.receipts() / (token.split(":")[1] + ".json")
        record = json.loads(path.read_text())
        change(record)
        path.write_text(json.dumps(record))

    def refused(self, pattern, token):
        count = len(self.native.mutations)
        with self.assertRaisesRegex(vpn.Refused, pattern):
            self.native.restore(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_only_an_exact_receipt_token_restores(self):
        token = self.endpoint()["undo"]
        self.refused("exact VPN recovery receipt", token + ":again")
        self.assertEqual(self.native.restore(token)["status"], "succeeded")

    def test_tampered_receipt_fields_never_restore(self):
        dns = lambda: self.native.configure(self.selected(), "dns", {"family": 4, "servers": ["192.0.2.54"]})
        cases = ((self.endpoint, lambda r: r["target"].update(extra=1)),
                 (self.endpoint, lambda r: r["before"].update(endpoint=None)),
                 (self.openvpn, lambda r: r["before"].update(port=1194)),
                 (dns, lambda r: r["before"].update({"ignore-auto-dns": "yes"})))
        for number, (make, change) in enumerate(cases):
            with self.subTest(case=number):
                self.setUp()
                token = make()["undo"]
                self.tamper(token, change)
                self.refused("receipt is unavailable|recovery fields are invalid|recovery endpoint is invalid|"
                             "DNS fields are invalid", token)

    def test_an_endpoint_the_manager_stored_with_its_port_is_changed_and_restored_as_it_was(self):
        for stored in ("vpn.example:1194", "a.example:1194, [2001:db8::1]:443:tcp"):
            with self.subTest(stored=stored):
                self.setUp()
                data = self.native.entries["/profile/1"]["settings"]["vpn"]["data"]
                data["remote"] = stored
                del data["port"], data["proto-tcp"]
                token = self.openvpn()["undo"]
                now = self.native.entries["/profile/1"]["settings"]["vpn"]["data"]
                self.assertEqual((now["remote"], now["port"], now["proto-tcp"]), ("new.example", "443", "yes"))
                self.assertEqual(self.native.restore(token)["status"], "succeeded")
                now = self.native.entries["/profile/1"]["settings"]["vpn"]["data"]
                self.assertEqual((now["remote"], "port" in now, "proto-tcp" in now), (stored, False, False))
        for stored in ("vpn.example:0", "--up /tmp/run", "a.example;b"):
            with self.subTest(stored=stored):
                self.setUp()
                self.native.entries["/profile/1"]["settings"]["vpn"]["data"]["remote"] = stored
                with self.assertRaisesRegex(vpn.Refused, "server cannot be safely recovered"):
                    self.openvpn()
                self.assertEqual(self.native.mutations, [])

    def test_an_ipv6_openvpn_server_is_stored_in_brackets_and_restored(self):
        token = self.native.configure(self.selected(1), "endpoint", {"host": "2001:db8::1", "port": 443, "transport": "tcp"})["undo"]
        data = self.native.entries["/profile/1"]["settings"]["vpn"]["data"]
        self.assertEqual(data["remote"], "[2001:db8::1]")
        self.assertEqual(vpn.observed_remotes(data), [("[2001:db8::1]:443", "tcp")])
        self.assertEqual(self.native.restore(token)["status"], "succeeded")
        self.assertEqual(self.native.entries["/profile/1"]["settings"]["vpn"]["data"]["remote"], "vpn.example")

    def test_unrecoverable_native_settings_are_never_changed(self):
        for change, action, value, pattern in (
                (lambda e: e["settings"]["ipv6"].update(dns=[1]), "dns", {"family": 6, "servers": ["2001:db8::53"]},
                 "does not expose recoverable DNS"),
                (lambda e: e["settings"]["ipv4"].update({"dns-data": ["192.0.2.%d" % n for n in range(65)]}), "dns",
                 {"family": 4, "servers": ["192.0.2.54"]}, "exceed the recovery limit"),
                (lambda e: e["settings"]["vpn"]["data"].update({"proto-tcp": "maybe"}), "endpoint",
                 {"host": "new.example", "port": 443, "transport": "tcp"}, "transport cannot be safely recovered")):
            with self.subTest(pattern=pattern):
                self.setUp()
                index = 1 if action == "endpoint" else 0
                change(self.native.entries["/profile/" + str(index)])
                with self.assertRaisesRegex(vpn.Refused, pattern):
                    self.native.configure(self.selected(index), action, value)
                self.assertEqual(self.native.mutations, [])

    def test_recovery_refuses_without_observation_a_changed_identity_or_an_active_profile(self):
        token = self.endpoint()["undo"]
        observer, self.native.observer = self.native.observer, None
        self.refused("needs a live native VPN observation", token)
        self.native.observer = observer
        self.native.entries["/profile/0"]["settings"]["connection"]["uuid"] = "00000000-1111-2222-3333-999999999999"
        self.refused("original VPN profile changed", token)
        self.native.entries["/profile/0"]["settings"]["connection"]["uuid"] = "00000000-1111-2222-3333-000000000000"
        self.native.activations = [{"path": "/active/1", "profile": "/profile/0", "state": 2, "devices": ["/device/1"]}]
        self.refused("disconnect this VPN before recovering", token)

    def test_a_profile_replaced_during_the_write_is_unconfirmed(self):
        def replaced(path):
            self.native.emit("Removed", path=path)
            self.native.emit("NewConnection", path)
        self.native.after_write = replaced
        with self.assertRaisesRegex(vpn.Refused, "readback is incomplete") as caught:
            self.endpoint()
        self.assertEqual(caught.exception.status, "unconfirmed")

    def test_another_write_right_after_ours_is_unconfirmed(self):
        def edited(path):
            self.native.after_write = lambda path: None
            entry = self.native.entries[path]
            entry["settings"]["wireguard"]["peers"][0]["endpoint"] = "external.example:51822"
            entry["version"] += 1
        self.native.after_write = edited
        with self.assertRaisesRegex(vpn.Refused, "settings do not match") as caught:
            self.endpoint()
        self.assertEqual(caught.exception.status, "unconfirmed")

    def test_recovery_refuses_a_profile_edited_while_it_starts(self):
        token = self.endpoint()["undo"]
        save = vpn.save
        def edited(folder, name, record):
            save(folder, name, record)
            if record["phase"] == "restoring":
                self.native.entries["/profile/0"]["version"] += 1
        with patch.object(vpn, "save", edited):
            self.refused("profile changed before recovery", token)

    def test_a_restore_the_manager_ignored_is_unconfirmed(self):
        token = self.endpoint()["undo"]
        self.native.noop = True
        with self.assertRaisesRegex(vpn.Refused, "recovery is not confirmed") as caught:
            self.native.restore(token)
        self.assertEqual(caught.exception.status, "unconfirmed")

    def test_recovery_receipts_have_only_owned_public_settings_and_private_file_modes(self):
        result = self.endpoint()
        path = vpn.receipts() / (result["undo"].split(":")[1] + ".json")
        data = path.read_text()
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        for value in (SECRET, "future-option", "private-key", "preshared-key", "/private/client.key"):
            self.assertNotIn(value, data)
        path.chmod(0o644)
        with self.assertRaises(vpn.Refused):
            self.native.restore(result["undo"])

    def test_post_dispatch_cancellation_is_unconfirmed_with_real_transport(self):
        cancelled = [False]
        self.native.cancelled = lambda: cancelled[0]
        def dispatched(*args, **kwargs):
            self.native.mutations.append("committed")
            cancelled[0] = True
            return {}
        self.native.bus.get_object = lambda *args, **kwargs: SimpleNamespace(get_dbus_method=lambda *_: dispatched)
        with self.assertRaises(vpn.Refused) as caught:
            vpn.Profiles.call(self.native, "/profile/0", vpn.SETTINGS, "Update2", {})
        self.assertEqual(caught.exception.status, "unconfirmed")
        self.assertEqual(self.native.mutations, ["committed"])

    def test_cancellation_during_final_readback_retains_unconfirmed_recovery(self):
        update = self.native.update
        def committed(*args):
            update(*args)
            self.native.cancelled = lambda: True
        with patch.object(self.native, "update", side_effect=committed), self.assertRaises(vpn.Refused) as caught:
            self.endpoint()
        self.assertEqual(caught.exception.status, "unconfirmed")
        self.assertRegex(caught.exception.recovery, r"^vpn-recovery:[0-9a-f]{32}$")
        self.native.cancelled = lambda: False
        self.native.restore(caught.exception.recovery)
        self.assertEqual(self.native.entries["/profile/0"]["settings"]["wireguard"]["peers"][0]["endpoint"], "vpn.example:51820")

    def test_tampered_recovery_cannot_add_plugin_commands_private_fields_or_change_ownership(self):
        result = self.native.configure(self.selected(1), "endpoint", {"host": "new.example", "port": 443, "transport": "tcp"})
        path = vpn.receipts() / (result["undo"].split(":")[1] + ".json")
        original = json.loads(path.read_text())
        changes = (lambda r: r["before"].update(up="/tmp/run"),
                   lambda r: r["before"].update(password=SECRET),
                   lambda r: r.update(marker="e" * 32),
                   lambda r: r["after"].update(remote="different.example"),
                   lambda r: r["target"].update(owner="org.freedesktop.Other"))
        count = len(self.native.mutations)
        for change in changes:
            record = copy.deepcopy(original)
            change(record)
            path.write_text(json.dumps(record))
            with self.assertRaises(vpn.Refused):
                self.native.restore(result["undo"])
        self.assertEqual(len(self.native.mutations), count)


class Page(unittest.TestCase):
    """The VPN page a person reads: a name, its kind and its state. No identifier is among its words."""
    SCRIPT = r"""set -eu
OS=Linux; TMP=$PAGE/tmp; REPO=$PAGE_REPO; SCRUB_JQ=.; PROVIDE_PERSON=${PERSON:-}
SPARK_LANG=en; . "$REPO/test/lang_fixture.sh"   # tl, in English whatever the machine speaks
. "$REPO/src/vpn.sh"
vpn_request() { _action=$(jq -r .action); [ -e "$PAGE/$_action.json" ] && cat "$PAGE/$_action.json"; }
provide_person_ok() { [ "$PROVIDE_PERSON" = 1 ]; }
vpn_here() { [ -e "$PAGE/nm" ]; }
provide_vpn_rows
"""
    UUID = "9c4acae9-6974-47b2-a5bd-2dc5da3e279d"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.page = Path(folder.name).resolve()
        (self.page / "tmp").mkdir()
        (self.page / "nm").write_text("")

    def write(self, action, value):
        (self.page / (action + ".json")).write_text(json.dumps(value))

    def rows(self, person=""):
        got = subprocess.run(["sh", "-c", self.SCRIPT], capture_output=True, text=True, timeout=20,
                              env={**os.environ, "PAGE": str(self.page), "PAGE_REPO": str(Path(__file__).resolve().parents[1]), "PERSON": person})
        self.assertEqual(got.returncode, 0, got.stderr)
        page = json.loads(got.stdout)
        self.assertEqual(page["short"], [row["id"] for row in page["rows"]])
        return page

    def profile(self, **changes):
        return {"id": "vpn:" + "a" * 32, "uuid": self.UUID, "name": "Office", "type": "wireguard", "connected": False, "active": [],
                "mutable": True, "peers": [], "transport": "udp", "endpoint": "", **changes}

    def test_a_profile_is_its_name_kind_and_state_and_its_uuid_is_no_word_on_the_page(self):
        self.write("list", [self.profile(), self.profile(id="vpn:" + "b" * 32, uuid="0" * 8 + self.UUID[8:], name="Home", type="openvpn",
                                                         connected=True, active=["/a/1"])])
        self.write("recoveries", {"rows": [{"id": "vpn-undo:1", "uuid": self.UUID, "action": "dns", "name": "Office", "available": True, "family": 6},
                                           {"id": "vpn-undo:2", "uuid": self.UUID, "action": "remove", "name": "Office", "available": False}],
                                  "unreadable": True, "next": None})
        page = self.rows()
        self.assertEqual((page["title"], page["state"]), ("vpn", "connected"))
        rows = {row["id"]: row for row in page["rows"]}
        office, home = rows["vpn:" + "a" * 32], rows["vpn:" + "b" * 32]
        self.assertEqual((office["text"], office["columns"], office["tool"]["name"]), ("Office", ["WireGuard", "not connected"], "vpn_connect"))
        self.assertEqual((home["text"], home["columns"], home["sign"], home["tool"]["name"]), ("Home", ["OpenVPN", "connected"], "on", "vpn_disconnect"))
        self.assertEqual(office["uuid"], self.UUID, "a proof finds its row by this field")
        # each change says which it was, as its step says it on the profile (v0.238.1 said "recover dns: Office")
        self.assertEqual((rows["vpn-undo:1"]["columns"], rows["vpn-undo:2"]["columns"]),
                         (["ipv6 dns servers", "can be undone"], ["remove", "not confirmed -- reopen"]))
        self.assertEqual(rows["vpn-undo:2"]["tool"], None)
        words = [row["text"] for row in page["rows"]] + [word for row in page["rows"] for word in row["columns"]]
        self.assertFalse([word for word in words if self.UUID[9:] in word], "v0.179 to v0.183 printed each profile's uuid beside its name")
        self.assertTrue(all(len(word) <= 46 for word in words), "a row is cut at the window's width")

    def test_no_profile_and_a_person_at_the_dialog_are_offered_the_ways_to_add_one(self):
        self.write("list", [])
        self.write("recoveries", {"rows": [], "unreadable": False, "next": None})
        self.assertEqual((self.rows()["state"], self.rows()["rows"]), ("no profiles", []))
        self.write("prepared-list", [{"prepared": "vpn-draft:1", "name": "Office", "type": "openvpn"}])
        rows = self.rows(person="1")["rows"]
        self.assertEqual([(row["text"], row["columns"]) for row in rows], [
            ("review Office", ["OpenVPN", "not saved"]), ("import a vpn profile", []),
            ("add a WireGuard profile", []), ("add an OpenVPN profile", [])])

    def test_a_read_that_fails_is_said_once_and_a_machine_without_networkmanager_says_whose_profiles_they_are(self):
        page = self.rows()
        self.assertEqual((page["state"], [(row["text"], row["muted"]) for row in page["rows"]]),
                         ("not read", [("vpn profiles could not be read", True)]))
        (self.page / "nm").unlink()
        page = self.rows()
        self.assertEqual((page["state"], [(row["text"], row["muted"]) for row in page["rows"]]), ("not available", [
            ("needs NetworkManager", True)]))
        self.assertEqual([(row["tool"], row["more"]) for row in page["rows"]], [(None, [])])


if __name__ == "__main__":
    unittest.main()
