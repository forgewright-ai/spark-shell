#!/usr/bin/env python3
"""Native join transactions: credentials, exact activation and guarded undo."""
import copy
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import socket
import threading
import uuid
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_profiles_test import RadioFixture, wifi
sys.modules["wifi_profiles"] = wifi
import wifi_join as join
import wifi_session


class Native(RadioFixture):
    def __init__(self):
        super().__init__()
        self.dbus = SimpleNamespace(ObjectPath=str, Boolean=bool, ByteArray=list, Int32=int, UInt32=int, UInt64=int,
            Dictionary=lambda value, **_: dict(value), Array=lambda value, **_: list(value))
        self.bus.add_signal_receiver = lambda *a, **k: SimpleNamespace(remove=lambda: None)
        self.observer = wifi_session.Lifetime(self, "a" * 32)
        self.profiles = {"/profile/previous": {"connection": {"uuid": "old-uuid", "id": "Cafe"}}}
        self.versions = {"/profile/previous": 1}
        self.saved = {"/profile/previous"}
        self.active, self.ap = "/profile/previous", "/ap/1"
        self.activation = "/active/previous"
        self.calls, self.credentials = [], []
        self.other_ap = self.concurrent = self.leaving = False
        self.denied = set()
        # turned: the network takes no connection, as for a wrong key; returns: NetworkManager then goes back to the
        # previous profile by itself; forbidden: this account may not add a profile
        self.turned = self.returns = self.forbidden = False
        self.over, self.starting = set(), 0

    def get(self, path, interface, key):
        if key == "VersionId":
            return self.versions[path]
        if key == "Unsaved":
            return path not in self.saved
        if key == "ActiveConnection":
            return self.activation if self.active or self.leaving else "/"
        if key == "Connection":
            return "/" if self.leaving else self.active
        if key == "State" and interface == join.ACTIVE:
            if path in self.over:
                # NetworkManager takes a failed activation's object off the bus
                raise wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed",
                                   "org.freedesktop.DBus.Error.UnknownObject")
            if self.starting:
                self.starting -= 1
                return 1
            return 3 if self.leaving else 2
        return super().get(path, interface, key)

    def call(self, path, interface, method, *args):
        if method == "ListConnections":
            return list(self.profiles)
        if method == "GetSettings":
            if path in self.denied:
                raise wifi.Refused("the native Wi-Fi service denied permission")
            return copy.deepcopy(self.profiles[path])
        if method == "AddConnection2":
            if self.forbidden:
                raise wifi.Denied("the native Wi-Fi service denied permission")
            settings, flags, options = args
            assert flags == 34 and options == {}
            self.calls.append(method)
            public = copy.deepcopy(settings)
            security = public.get("802-11-wireless-security", {})
            self.credentials.append(security.pop("psk", None))
            self.profiles["/profile/created"] = public
            self.versions["/profile/created"] = 2
            self.observer.changed("/profile/created")
            return "/profile/created", {}
        if method == "Update2":
            values, flags, options = args
            assert values and flags == 65
            if self.concurrent:
                self.profiles[path]["connection"]["id"] = "native edit"
                self.versions[path] += 1
            version = options.get("version-id", 0)
            if version and version != self.versions[path]:
                raise wifi.Refused("native version conflict")
            self.calls.append(method)
            self.profiles[path] = copy.deepcopy(values)
            self.saved.add(path)
            self.versions[path] += 1
            return {}
        if method == "ActivateConnection":
            self.calls.append(method)
            self.active = args[0]
            self.activation = "/active/created" if self.active == "/profile/created" else "/active/restored"
            self.ap = "/ap/1" if args[2] == "/" or self.other_ap else args[2]
            public = self.profiles[self.active]
            if "802-11-wireless-security" in public:
                self.versions[self.active] += 1
            if self.turned and self.active == "/profile/created":
                # the key was read (the revision above), the network turned it down, the activation is gone
                self.over.add(self.activation)
                started, self.active, self.activation, self.ap = self.activation, "", "/", "/"
                if self.returns:
                    self.active, self.activation, self.ap, self.starting = "/profile/previous", "/active/returned", "/ap/1", 6
                    self.versions["/profile/previous"] += 1
                return started
            public["connection"]["timestamp"] = 123456
            if "802-11-wireless" in public:
                public["802-11-wireless"]["seen-bssids"] = ["02:00:00:00:00:01"]
            return self.activation
        if method == "DeactivateConnection":
            self.calls.append(method)
            self.active, self.activation, self.ap = "", "/", "/"
            return None
        if method == "Delete":
            self.calls.append(method)
            del self.profiles[path]
            self.observer.changed(path)
            return None
        if method == "GetSecrets":
            raise AssertionError("join never reads native credentials")
        return super().call(path, interface, method, *args)


class Joins(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.native = Native()
        self.addCleanup(self.native.observer.close)
        self.target = self.native.around()[0]["id"]
        self.password = "synthetic password for this test"

    def connect(self):
        return join.connect(self.native, self.folder, self.target, self.password)

    def record(self):
        files = list(self.folder.glob("*.json"))
        self.assertEqual(len(files), 1)
        return files[0].stem, json.loads(files[0].read_text())

    def test_a_deactivating_connection_is_still_changing(self):
        # NetworkManager keeps a deleted profile's activation while it deactivates.
        self.native.active, self.native.leaving = None, True
        with self.assertRaisesRegex(wifi.Refused, "still changing"):
            self.connect()
        self.assertEqual(self.native.calls, [])
        self.assertEqual(list(self.folder.glob("*.json")), [])

    def test_same_ssid_on_another_ap_never_counts_as_success(self):
        self.native.other_ap = True
        with self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertNotIn("Delete", self.native.calls)
        self.assertNotIn("Update2", self.native.calls)

    def test_hidden_network_rejects_replaced_radio_and_invalid_security_before_mutation(self):
        target = self.native.interface()["id"]
        for network in ({"name": "Cafe", "security": "auto"}, {"name": "Cafe"},
                        {"name": "x" * 33, "security": "wpa2"}, {"name": "Cafe\n", "security": "wpa2"}):
            with self.assertRaises(wifi.Refused):
                join.connect(self.native, self.folder, target, self.password, network)
        self.native.observer.device_changed(self.native.device_path)
        with self.assertRaises(wifi.Refused):
            join.connect(self.native, self.folder, target, self.password, {"name": "Cafe", "security": "wpa2"})
        self.assertEqual(self.native.calls, [])

    def test_hidden_connection_never_accepts_another_ssid_or_security(self):
        for key, value in (("Ssid", b"another network"), ("RsnFlags", 0), ("RsnFlags", 0x400)):
            with self.subTest(key=key, value=value):
                native = Native()
                self.addCleanup(native.observer.close)
                native.points["/ap/1"][key] = value
                with self.assertRaises(wifi.Refused):
                    join.connect(native, self.folder, native.interface()["id"], self.password,
                                 {"name": "Cafe", "security": "wpa2"})
                self.assertNotIn("Update2", native.calls)
                self.assertNotIn("Delete", native.calls)

    def test_a_scan_still_running_is_no_access_point_to_a_join(self):
        # A page's read ends with {"kind": "looking"} while a scan runs and nothing else is in reach. The first
        # code gave that entry to the join's own reads too: a hidden network joined with no other in reach was
        # rolled back on a KeyError, as was a join of the only access point there.
        native = Native()
        self.addCleanup(native.observer.close)
        native.points = {"/ap/1": native.points["/ap/1"]}
        native.around()   # the session's first read, which waits a moment for its scan
        native.looking = lambda: True
        result = join.connect(native, self.folder, native.interface()["id"], self.password, {"name": "Cafe", "security": "wpa2"})
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual([row.get("kind") for row in native.around(page=True)], ["access-point", "looking"])
        self.assertEqual([row.get("kind") for row in native.around()], ["access-point"])
        self.assertEqual(native.selected(native.around()[0]["id"])["path"], "/ap/1")

    def test_secret_only_edit_during_activation_is_never_adopted(self):
        actual = self.native.call
        def edited(path, interface, method, *args):
            result = actual(path, interface, method, *args)
            if method == "ActivateConnection":
                self.native.versions["/profile/created"] += 1
            return result
        with patch.object(self.native, "call", edited), self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertNotIn("Update2", self.native.calls)
        self.assertNotIn("Delete", self.native.calls)

    def test_unconfirmed_activation_revision_cannot_be_adopted_during_recovery(self):
        actual = self.native.call
        def interrupted(path, interface, method, *args):
            result = actual(path, interface, method, *args)
            if method == "ActivateConnection":
                raise SystemExit(77)
            return result
        with patch.object(self.native, "call", interrupted), self.assertRaises(SystemExit):
            self.connect()
        token, record = self.record()
        self.native.active = self.native.activation = self.native.ap = "/"
        before = self.native.calls.copy()
        with self.assertRaises(wifi.Refused):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)

    def test_another_accounts_private_profile_never_blocks_a_join_or_its_undo(self):
        # NetworkManager lists every profile but denies GetSettings on one private to another account.
        self.native.profiles["/profile/private"] = {"connection": {"uuid": "private-uuid", "id": "Theirs"}}
        self.native.versions["/profile/private"] = 1
        self.native.denied.add("/profile/private")
        self.assertEqual(self.connect()["status"], "succeeded")
        token, record = self.record()
        self.assertEqual(join.recover(self.native, self.folder, token, record)["status"], "succeeded")
        self.assertNotIn("/profile/created", self.native.profiles)
        self.assertIn("/profile/private", self.native.profiles)

    def test_later_profile_edits_prevent_undo_and_preserve_native_state(self):
        self.connect()
        token, record = self.record()
        self.native.profiles["/profile/created"]["connection"]["id"] = "native edit"
        self.native.versions["/profile/created"] += 1
        before = self.native.calls.copy()
        with self.assertRaisesRegex(wifi.Refused, "settings were preserved"):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)
        self.assertEqual(self.native.active, "/profile/created")

    def test_another_native_active_connection_is_never_replaced_by_recovery(self):
        self.connect()
        token, record = self.record()
        self.native.active = "/profile/someone-else"
        before = self.native.calls.copy()
        with self.assertRaisesRegex(wifi.Refused, "another native connection"):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)

    def test_open_profile_external_reactivation_is_preserved(self):
        self.native.points["/ap/0"].update(Flags=0, RsnFlags=0)
        self.target, self.password = self.native.around()[0]["id"], ""
        self.connect()
        token, record = self.record()
        self.native.activation = "/active/external"
        before = self.native.calls.copy()
        with self.assertRaisesRegex(wifi.Refused, "another native activation"):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)
        self.assertIn("/profile/created", self.native.profiles)

    def test_open_profile_external_activation_before_dispatch_is_preserved(self):
        self.native.points["/ap/0"].update(Flags=0, RsnFlags=0)
        self.target, self.password = self.native.around()[0]["id"], ""
        actual_save = join.save
        def activated(folder, token, record):
            actual_save(folder, token, record)
            if record["phase"] == "connecting":
                self.native.active, self.native.activation, self.native.ap = "/profile/created", "/active/external", "/ap/0"
        with patch.object(join, "save", activated), self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertEqual(self.native.calls, ["AddConnection2"])
        self.assertEqual(self.native.activation, "/active/external")

    def test_external_connection_switch_during_final_profile_scan_is_preserved(self):
        self.connect()
        token, record = self.record()
        actual = join.created
        reads = 0
        def switched(native, state, **how):
            nonlocal reads
            result = actual(native, state, **how)
            reads += 1
            if reads == 2:
                native.active, native.activation = "/profile/external", "/active/external"
            return result
        before = self.native.calls.copy()
        with patch.object(join, "created", switched), self.assertRaises(wifi.Refused):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)
        self.assertEqual(self.native.active, "/profile/external")

    def test_native_concurrent_edit_at_persistence_is_preserved(self):
        self.native.concurrent = True
        with self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertEqual(self.native.profiles["/profile/created"]["connection"]["id"], "native edit")
        self.assertNotIn("/profile/created", self.native.saved)
        self.assertNotIn("Delete", self.native.calls)

    def test_native_edit_after_persistence_is_never_adopted_for_undo(self):
        actual = self.native.call
        def edited(path, interface, method, *args):
            result = actual(path, interface, method, *args)
            if method == "Update2":
                self.native.profiles[path]["connection"]["id"] = "later native edit"
                self.native.versions[path] += 1
            return result
        with patch.object(self.native, "call", edited), self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertEqual(self.native.profiles["/profile/created"]["connection"]["id"], "later native edit")
        token, record = self.record()
        with self.assertRaises(wifi.Refused):
            join.recover(self.native, self.folder, token, record)
        self.assertNotIn("Delete", self.native.calls)

    def test_native_secret_edit_before_first_readback_never_establishes_ownership(self):
        actual = self.native.call
        def edited(path, interface, method, *args):
            result = actual(path, interface, method, *args)
            if method == "AddConnection2":
                self.native.versions["/profile/created"] += 1
            return result
        with patch.object(self.native, "call", edited), self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertEqual(self.native.active, "/profile/previous")
        self.assertEqual(self.native.calls, ["AddConnection2"])

    def test_unacknowledged_creation_is_preserved_without_disrupting_connectivity(self):
        actual = self.native.call
        def interrupted(path, interface, operation, *args):
            result = actual(path, interface, operation, *args)
            if operation == "AddConnection2":
                raise SystemExit(77)
            return result
        with patch.object(self.native, "call", interrupted), self.assertRaises(SystemExit):
            self.connect()
        token, record = self.record()
        with self.assertRaisesRegex(wifi.Refused, "native path was not confirmed"):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.active, "/profile/previous")
        self.assertEqual(self.native.calls, ["AddConnection2"])

    def test_pending_creation_never_adopts_a_cloned_native_replacement(self):
        actual = self.native.call
        def replaced(path, interface, operation, *args):
            result = actual(path, interface, operation, *args)
            if operation == "AddConnection2":
                self.native.profiles["/profile/replacement"] = self.native.profiles.pop("/profile/created")
                self.native.versions["/profile/replacement"] = 2
                self.native.observer.changed("/profile/created")
                self.native.observer.changed("/profile/replacement")
            return result
        with patch.object(self.native, "call", replaced), self.assertRaises(wifi.Refused):
            self.connect()
        self.assertEqual(self.native.calls, ["AddConnection2"])
        self.assertIn("/profile/replacement", self.native.profiles)
        self.assertEqual(self.native.active, "/profile/previous")

    def test_publicly_identical_external_persistence_is_not_our_commit(self):
        actual = self.native.call
        def secret_changed(path, interface, operation, *args):
            if operation == "Update2":
                self.native.versions[path] += 1
                self.native.saved.add(path)
                raise wifi.Refused("native version conflict")
            return actual(path, interface, operation, *args)
        with patch.object(self.native, "call", secret_changed), self.assertRaises(wifi.Refused):
            self.connect()
        self.assertNotIn("Delete", self.native.calls)
        self.assertEqual(self.native.active, "/profile/created")

    def test_disappearance_during_consent_and_invalid_credentials_never_create(self):
        self.native.observer.changed("/ap/0")
        with self.assertRaises(wifi.Refused):
            self.connect()
        self.target = self.native.around()[0]["id"]
        self.password = "short"
        with self.assertRaises(wifi.Refused):
            self.connect()
        self.assertEqual(self.native.calls, [])
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_only_an_exact_well_formed_receipt_loads(self):
        self.connect()
        token, record = self.record()
        self.assertEqual(join.load(self.folder, token)["phase"], "ready")
        with self.assertRaisesRegex(wifi.Refused, "exact Wi-Fi recovery receipt"):
            join.load(self.folder, "../" + self.folder.name + "/" + token)
        path = self.folder/(token + ".json")
        for change in ({"version": 2}, {"phase": "unknown"}):
            path.write_text(json.dumps({**record, **change}))
            with self.subTest(change=change), self.assertRaisesRegex(wifi.Refused, "receipt is unavailable"):
                join.load(self.folder, token)

    def turned(self, pattern="the network did not accept the connection \\(check its password\\), the network in use before is back$"):
        """A join the network turns down: what it says, in how many waits."""
        self.native.turned, waits = True, []
        with patch.object(join.time, "sleep", waits.append), self.assertRaisesRegex(wifi.Refused, "^" + pattern) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "failed")
        self.assertLess(len(waits), 6, "the join waited on after NetworkManager gave the network up")
        self.assertNotIn("/profile/created", self.native.profiles)
        self.assertEqual(self.record()[1]["phase"], "recovered")
        self.assertNotIn(self.password or "no key", json.dumps(self.record()[1]))

    def test_a_wrong_password_is_told_at_once_and_its_profile_taken_back(self):
        # v0.179 to v0.183 waited 25 seconds, said "not confirmed; inspect recovery receipt" and left the profile
        # with the wrong key in NetworkManager (VM, NetworkManager 1.52): its one revision at the activation's start
        # was taken for another client's edit
        del self.native.profiles["/profile/previous"]
        self.native.active, self.native.activation = "", "/"
        # nothing was connected before, and no previous connection is named: it ended "; the previous connection was
        # restored" all the same (since v0.179), which the dialog's one line cut
        self.turned("the network did not accept the connection \\(check its password\\)$")
        self.assertEqual(self.native.calls, ["AddConnection2", "ActivateConnection", "Delete"])
        self.assertEqual((self.native.active, self.native.activation), ("", "/"))

    def test_a_wrong_password_leaves_networkmanager_s_own_return_to_the_previous_network_alone(self):
        # NetworkManager goes back by itself, which advances the previous profile's revision: no second activation
        self.native.profiles["/profile/previous"]["802-11-wireless-security"] = {"key-mgmt": "wpa-psk"}
        self.native.returns = True
        self.turned()
        self.assertEqual(self.native.calls, ["AddConnection2", "ActivateConnection", "Delete"])
        self.assertEqual((self.native.active, self.native.activation), ("/profile/previous", "/active/returned"))
        self.assertEqual(self.native.versions["/profile/previous"], 2)

    def test_a_wrong_password_brings_back_a_previous_network_that_does_not_return_by_itself(self):
        self.turned()
        self.assertEqual(self.native.calls, ["AddConnection2", "ActivateConnection", "ActivateConnection", "Delete"])
        self.assertEqual((self.native.active, self.native.activation), ("/profile/previous", "/active/restored"))

    def test_an_open_network_that_does_not_connect_names_no_password(self):
        self.native.points["/ap/0"].update(Flags=0, RsnFlags=0)
        self.target, self.password = self.native.around()[0]["id"], ""
        self.turned("the Wi-Fi join failed, the network in use before is back$")

    def test_a_hidden_network_that_does_not_connect_names_what_to_check(self):
        # NetworkManager gives up a name no network answers to as it does a key the network turns down
        self.native.turned = True
        interface = self.native.interface()["id"]
        restored = ", the network in use before is back$"
        for security, password, told in (("wpa2", self.password, "the hidden network did not connect \\(check its name and password\\)"),
                                         ("open", "", "the hidden network did not connect \\(check its name\\)")):
            with self.subTest(security=security), self.assertRaisesRegex(wifi.Refused, "^" + told + restored) as failure:
                join.connect(self.native, self.folder, interface, password, {"name": "Cellar", "security": security})
            self.assertEqual(failure.exception.status, "failed")
            self.assertNotIn("/profile/created", self.native.profiles)

    def test_a_join_this_account_is_not_allowed_says_so(self):
        # an account polkit gives no right to change NetworkManager's profiles (VM: over ssh, no local session):
        # it said only "the Wi-Fi join failed, the network in use before is back"
        self.native.forbidden = True
        with self.assertRaisesRegex(wifi.Refused, "^NetworkManager denied this account permission to join a network$") as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "failed")
        self.assertEqual(self.native.calls, [])
        self.assertEqual((self.native.active, self.native.activation), ("/profile/previous", "/active/previous"))

    def test_a_revision_is_not_taken_back_while_its_activation_still_holds_the_radio(self):
        # the join's own activation, still there and on another access point: nothing is removed (as before)
        self.native.other_ap = True
        with self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertIn("/profile/created", self.native.profiles)

    def test_credentials_must_fit_the_network_security(self):
        ssid = b"Cafe".hex()
        for security, password, pattern in (
                ("wpa3", "line\nbreak", "settings are invalid"),
                ("open", None, "settings are invalid"),
                ("open", "unexpected", "open network takes no password"),
                ("wpa3", "", "WPA3 passphrase"),
                ("wpa3", "x" * 257, "WPA3 passphrase")):
            with self.subTest(security=security, password=password), self.assertRaisesRegex(wifi.Refused, pattern):
                join.check({"kind": "access-point", "security": security, "ssid_hex": ssid}, password)

    def undo(self):
        token, record = self.record()
        count = len(self.native.calls)
        return lambda: (join.recover(self.native, self.folder, token, record), self.native.calls[count:])

    def refused(self, undo, pattern):
        calls = self.native.calls[:]
        with self.assertRaisesRegex(wifi.Refused, pattern):
            undo()
        self.assertEqual(self.native.calls, calls)

    def test_recovery_after_a_manager_restart_changes_nothing(self):
        self.connect()
        undo = self.undo()
        self.native.current_owner = ":1.9"
        self.refused(undo, "interface changed")

    def test_a_replaced_created_profile_is_never_removed(self):
        self.connect()
        undo = self.undo()
        self.native.observer.changed("/profile/created")
        self.refused(undo, "created native profile was replaced")

    def test_a_reactivated_previous_profile_with_another_identity_is_preserved(self):
        self.connect()
        undo = self.undo()
        self.native.active, self.native.activation = "/profile/previous", "/active/restored"
        self.native.profiles["/profile/previous"]["connection"]["uuid"] = "new-uuid"
        self.refused(undo, "previous native Wi-Fi identity changed")

    def during_recovery(self, change, calls=2):
        bind, seen = join.bind, []
        def changed(native, expected):
            seen.append(1)
            if len(seen) == calls:
                change()
            return bind(native, expected)
        return patch.object(join, "bind", changed)

    def test_previous_profile_edited_during_recovery_is_preserved(self):
        self.connect()
        undo = self.undo()
        def edit():
            self.native.versions["/profile/previous"] += 1
        with self.during_recovery(edit):
            self.refused(undo, "native Wi-Fi changed during recovery")

    def test_without_a_previous_profile_a_switch_during_recovery_is_preserved(self):
        del self.native.profiles["/profile/previous"]
        self.native.active, self.native.activation = "", "/"
        self.connect()
        undo = self.undo()
        with self.during_recovery(lambda: setattr(self.native, "activation", "/active/other")):
            self.refused(undo, "native connectivity changed during recovery")

    def test_undo_after_a_later_native_disconnect_never_reconnects(self):
        from wifi_iwd_test import Iwd
        import wifi_live_test
        self.connect()
        self.native.active, self.native.activation, self.native.ap = "", "/", "/"
        self.assertEqual(self.undo()()[1], ["Delete"])
        with self.subTest(manager="iwctl"):
            iwd = Iwd()
            self.addCleanup(iwd.observer.close)
            folder = Path(tempfile.mkdtemp(dir=self.folder))
            token = join.connect(iwd, folder, iwd.around()[0]["id"], "")["undo"]
            iwd.connected = "/"
            iwd.calls.clear()
            join.recover(iwd, folder, token, join.load(folder, token))
            self.assertNotIn("Connect", iwd.calls)
        with self.subTest(manager="wpa_cli"):
            # The real client in a live session, on the stand-in service of wpa_ctrl_test.
            service, _ = wifi_live_test.station(self)
            service.home()
            service.start()
            wpa, _ = wifi_live_test.session(self)
            folder = Path(tempfile.mkdtemp(dir=self.folder))
            cafe = next(r for r in wpa.around() if r["name"] == "Cafe")
            token = join.connect(wpa, folder, cafe["id"], wifi_live_test.KEYS["Cafe"])["undo"]
            self.assertEqual(service.names()[service.current], "Cafe")
            service.other("DISCONNECT")
            asked = len(service.commands)
            join.recover(wpa, folder, token, join.load(folder, token))
            self.assertEqual((service.names(), service.current), (["Home", "Work"], None))
            self.assertFalse([c for c in service.commands[asked:] if c.startswith("SELECT_NETWORK")])

    def test_a_switch_after_reactivation_keeps_the_created_profile(self):
        self.connect()
        undo = self.undo()
        wait_for = join.wait_for
        def switched(native, path, access_point=None):
            active = wait_for(native, path, access_point)
            self.native.active, self.native.activation = "/profile/created", "/active/other"
            return active
        with patch.object(join, "wait_for", switched), self.assertRaisesRegex(wifi.Refused, "changed after recovery"):
            undo()
        self.assertNotIn("Delete", self.native.calls)
        self.assertIn("/profile/created", self.native.profiles)


class StateFolder(unittest.TestCase):
    def test_an_empty_or_relative_state_home_is_the_default_and_never_where_this_ran(self):
        import vpn
        import vpn_prepared
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / ".local/state/spark-shell"
            for value in ("", "state", "./state"):
                with self.subTest(value=value), patch.dict(os.environ, {"HOME": home, "XDG_STATE_HOME": value}):
                    self.assertEqual(join.receipts(), state / "wifi")
                    self.assertEqual(vpn.receipts(), state / "vpn")
                    self.assertEqual(vpn_prepared.Imports(None, None).folder, state / "vpn-imports")
            with patch.dict(os.environ, {"HOME": home, "XDG_STATE_HOME": home + "/elsewhere"}):
                self.assertEqual(join.receipts(), Path(home) / "elsewhere/spark-shell/wifi")


class Polling(unittest.TestCase):
    def test_an_active_connection_replaced_while_read_is_read_again(self):
        # another client's activation removes the active object between reading its path and its state (VM proof,
        # wifi_join_native open on Void): the join waits for its own connection instead of saying unconfirmed
        native = SimpleNamespace()
        reads = [wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed"),
                 {"active": "/active/2", "profile": "/profile/mine", "state": 2}]
        def current(_):
            read = reads.pop(0)
            if isinstance(read, Exception):
                raise read
            return read
        with patch.object(join, "current", current), patch.object(join.time, "sleep", lambda _: None):
            self.assertEqual(join.wait_for(native, "/profile/mine")["active"], "/active/2")
        self.assertEqual(reads, [])

    def test_an_activation_networkmanager_gave_up_ends_the_wait(self):
        gone = wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed",
                            "org.freedesktop.DBus.Error.UnknownMethod")
        for state, over in ((4, True), (gone, True), (0, False), (1, False), (2, False), (3, False)):
            def get(path, interface, key, state=state):
                self.assertEqual((path, interface, key), ("/active/mine", join.ACTIVE, "State"))
                if isinstance(state, Exception):
                    raise state
                return state
            with self.subTest(state=state):
                self.assertEqual(join.ended(SimpleNamespace(get=get), "/active/mine"), over)
        def unread(path, interface, key):
            raise wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed",
                               "org.freedesktop.DBus.Error.NoReply")
        with self.assertRaisesRegex(wifi.Refused, "did not confirm"):   # no answer is no end
            join.ended(SimpleNamespace(get=unread), "/active/mine")
        # the radio still shows the activation: its state is not asked, and the wait goes on to the profile
        reads = [{"active": "/active/mine", "profile": "/profile/mine", "state": 1},
                 {"active": "/active/mine", "profile": "/profile/mine", "state": 2}]
        def never(*_):
            raise AssertionError("the activation's state was read while the radio showed it")
        with patch.object(join, "current", lambda _: reads.pop(0)), patch.object(join.time, "sleep", lambda _: None):
            self.assertEqual(join.wait_for(SimpleNamespace(get=never), "/profile/mine", None, "/active/mine")["state"], 2)
        # gone from the radio and given up: the wait ends at once
        with patch.object(join, "current", lambda _: {"active": "/", "profile": "/", "state": 0}), \
                patch.object(join.time, "sleep", never), self.assertRaises(wifi.Rejected):
            join.wait_for(SimpleNamespace(get=lambda *_: 4), "/profile/mine", None, "/active/mine")
        # without an activation named (the previous network coming back) only the profile counts
        self.assertEqual(join.WAIT, 28)   # above NetworkManager's 25 seconds for one network, under the session's 35

    def test_a_refusal_that_is_no_lost_read_still_ends_the_wait(self):
        def current(_):
            raise wifi.Refused("the native Wi-Fi profile changed; refresh the networks")
        with patch.object(join, "current", current), self.assertRaisesRegex(wifi.Refused, "refresh"):
            join.wait_for(SimpleNamespace(), "/profile/mine")


class SessionJoins(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.native = Native()
        self.addCleanup(self.native.observer.close)
        self.executor = wifi_session.Executor(self.native, self.native.observer)
        actual = self.native.call
        def checked(path, interface, method, *args):
            self.executor.check()
            result = actual(path, interface, method, *args)
            self.executor.check()
            return result
        self.native.call = checked
        folder = patch.object(join, "receipts", lambda: self.folder)
        folder.start()
        self.addCleanup(folder.stop)
        self.target = self.native.around()[0]["id"]

    def dispatch(self, action, target, **extra):
        value = {"manager": "nmcli", "device": "wlan0", "action": action, "target": target, **extra}
        result = self.executor.dispatch(value, lambda: False)
        self.assertNotIn("password", value)
        return result

    def test_hidden_session_requires_exact_radio_and_explicit_network_fields(self):
        radio = self.dispatch("interface", None)
        for extra in ({"password": "synthetic-secret"},
                      {"password": "synthetic-secret", "network": {"name": "Cafe", "security": "auto"}},
                      {"password": "synthetic-secret", "network": {"name": "Cafe", "security": "wpa2"}, "command": "run"}):
            with self.assertRaises(wifi.Refused):
                self.dispatch("hidden", radio["id"], **extra)
        self.assertEqual(self.native.calls, [])
        result = self.dispatch("hidden", radio["id"], password="synthetic-secret",
                               network={"name": "Cafe", "security": "wpa2"})
        self.assertEqual(self.dispatch("restore", result["undo"])["status"], "succeeded")

    def test_cancelled_join_does_not_create_or_keep_a_credential_in_request(self):
        value = {"manager": "nmcli", "device": "wlan0", "action": "join", "target": self.target,
                 "password": "synthetic-secret"}
        with self.assertRaises(wifi_session.SessionEnded):
            self.executor.dispatch(value, lambda: True)
        self.assertNotIn("password", value)
        self.assertEqual(self.native.calls, [])

    def test_receipts_refuse_path_traversal_symlinks_public_files_and_oversize(self):
        result = self.dispatch("join", self.target, password="synthetic-secret")
        token = result["undo"].removeprefix("wifi-join:")
        path = self.folder / (token + ".json")
        original = path.read_bytes()
        before = self.native.calls.copy()
        for invalid in ("../" + token, "x" * 32):
            with self.assertRaises(wifi.Refused):
                self.dispatch("restore", "wifi-join:" + invalid)
        path.chmod(0o644)
        with self.assertRaises(wifi.Refused):
            self.dispatch("restore", result["undo"])
        path.chmod(0o600)
        path.write_bytes(b" " * 32769)
        with self.assertRaises(wifi.Refused):
            self.dispatch("restore", result["undo"])
        path.unlink()
        other = self.folder / "other"
        other.write_bytes(original)
        path.symlink_to(other)
        with self.assertRaises(wifi.Refused):
            self.dispatch("restore", result["undo"])
        self.assertEqual(self.native.calls, before)

    def test_wrong_session_and_extra_native_arguments_never_dispatch(self):
        for target, extra in ((self.target.replace("a" * 32, "c" * 32), {}),
                              (self.target, {"command": "anything"})):
            with self.assertRaises(wifi.Refused):
                self.dispatch("join", target, password="synthetic-secret", **extra)
        self.assertEqual(self.native.calls, [])


class ProviderJoins(unittest.TestCase):
    def setUp(self):
        from wifi_profiles_test import ProviderProfiles
        ProviderProfiles.setUp(self)
        self.fixture.write_text(json.dumps({"active": "", "activation": "/", "ap": "/"}))
        self.env["WIFI_JOIN_FIXTURE"] = str(self.fixture)
        script = "#!" + sys.executable + "\n" + '''import os,sys
flags=[]
while len(sys.argv)>1 and sys.argv[1] in ('-I','-B'): flags.append(sys.argv.pop(1))   # the shell starts its Python isolated: the script is the first word after the flags
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/wifi_session.py'):
    raise SystemExit(1)
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/wifi_profiles.py'):
    os.execv(sys.executable, [sys.executable, os.environ['WIFI_PROFILE_REPO']+'/test/wifi_provider_fixture.py', *sys.argv[1:]])
os.execv(sys.executable, [sys.executable, *flags, *sys.argv[1:]])
'''
        (self.bins / "python3").write_text(script)
        (self.bins / "nmcli").write_text("#!/bin/sh\ncase \"$*\" in *RUNNING*) echo running;; *NM-MANAGED*) echo yes;; *SIGNAL*) echo '80:WPA2:Cafe';; esac\n")
        native = Native()
        native.observer.epoch = "b" * 32
        self.target = native.around()[0]["id"]
        native.observer.close()

    def test_exact_authorized_mcp_join_and_guarded_restore_keep_credentials_private(self):
        from display_test import Provider
        with Provider(self, section="wifi") as provider:
            result = provider.call("wifi_connect", name=self.target, password="synthetic-secret")
            self.assertFalse(result.get("isError") or result.get("error"), result)
            undo = result["structuredContent"]["undo"]
            self.assertEqual(undo["name"], "wifi_restore")
            self.assertTrue(undo["arguments"]["receipt"].startswith("wifi-join:"))
            state = json.loads(self.fixture.read_text())
            # Joined through the access point chosen, saved as any desktop saves a network: it reconnects by itself
            # and roams between the network's access points (v0.179 to v0.183 saved it tied to one, autoconnect off).
            saved = state["profiles"]["/profile/created"]
            self.assertNotIn("bssid", saved["802-11-wireless"])
            self.assertNotIn("autoconnect", saved["connection"])
            restored = provider.call(undo["name"], **undo["arguments"])
            self.assertFalse(restored.get("isError") or restored.get("error"), restored)
            self.assertNotIn("/profile/created", json.loads(self.fixture.read_text())["profiles"])
            public = json.dumps(result) + json.dumps(restored) + self.fixture.read_text()
            for path in (Path(self.env["XDG_STATE_HOME"]) / "spark-shell/wifi").glob("*.json"):
                public += path.read_text()
            self.assertNotIn("synthetic-secret", public)

    def test_wifi_prefix_and_spaces_are_preserved_in_discovered_and_hidden_ssids(self):
        from display_test import Provider
        for action, security in (("wifi_connect", "open"), ("wifi_connect", "wpa2"),
                                 ("wifi_hidden", "open"), ("wifi_hidden", "wpa2"), ("wifi_hidden", "wpa3")):
            with self.subTest(action=action, security=security):
                native = Native()
                native.observer.epoch = "b" * 32
                for point in native.points.values():
                    point.update(Ssid=b"wifi:guest room", Flags=security != "open",
                                 RsnFlags={"open": 0, "wpa2": 0x100, "wpa3": 0x400}[security])
                state = {"active": "", "activation": "/", "ap": "/",
                         "points": {p: {**v, "Ssid": v["Ssid"].hex()} for p, v in native.points.items()}}
                self.fixture.write_text(json.dumps(state))
                native.observer.close()
                with Provider(self, section="wifi") as provider:
                    rows = provider.rows("spark-shell://wifi/rows")["rows"]
                    row = next(r for r in rows if (r.get("tool") or {}).get("name") == action)
                    arguments = row["tool"]["arguments"].copy()
                    if action == "wifi_hidden":
                        self.assertEqual(row["tool"]["ask"], ["name", "security", "password"])
                        arguments.update(name="wifi:guest room", security=security)
                    else:
                        self.assertEqual("password" in row["tool"].get("ask", []), security != "open")
                    if security != "open":
                        arguments["password"] = 'quoted "secret" with spaces'
                    result = provider.call(action, **arguments)
                    self.assertFalse(result.get("isError") or result.get("error"), result)
                    state = json.loads(self.fixture.read_text())
                    self.assertEqual(bytes(state["profiles"]["/profile/created"]["802-11-wireless"]["ssid"]), b"wifi:guest room")
                    self.assertNotIn('quoted "secret" with spaces', json.dumps(state) + json.dumps(result))
                    undo = result["structuredContent"]["undo"]
                    self.assertFalse(provider.call(undo["name"], **undo["arguments"]).get("isError"))

    def test_an_open_network_shows_its_signal_alone_and_join_a_hidden_network_stands_apart(self):
        # the designer, 2026-12-25: the lock tells a protected network, so "open" is no word; a gap before join a
        # hidden network, as bluetooth has before find new devices
        from display_test import Provider
        native = Native()
        native.observer.epoch = "b" * 32
        for point in native.points.values():
            point.update(Flags=False, RsnFlags=0)
        state = {"active": "", "activation": "/", "ap": "/", "points": {p: {**v, "Ssid": v["Ssid"].hex()} for p, v in native.points.items()}}
        self.fixture.write_text(json.dumps(state))
        native.observer.close()
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
        nets = [r for r in rows if (r.get("tool") or {}).get("name") == "wifi_connect"]
        self.assertTrue(nets, rows)
        for r in nets:
            self.assertEqual([c for c in r.get("columns") or [] if c], [], r)
            self.assertFalse(r.get("lock"), r)
            self.assertNotEqual(r.get("group"), "", r)
        hidden = next(r for r in rows if (r.get("tool") or {}).get("name") == "wifi_hidden")
        self.assertEqual(hidden.get("group"), "", hidden)

    def test_rows_are_one_a_network_and_a_join_goes_through_one_exact_access_point(self):
        from display_test import Provider
        native = Native()
        native.observer.epoch = "b" * 32
        around = {row["native"]: row["id"] for row in native.around()}
        native.observer.close()
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            points = [row for row in rows if (row.get("tool") or {}).get("name") == "wifi_connect"]
            # Two access points named Cafe are one network and one row; cafe is another network.
            self.assertEqual(sorted(row["text"].split(" ")[0] for row in points), ["Cafe", "cafe"])
            self.assertEqual(len({row["tool"]["arguments"]["name"] for row in points}), 2)
            for row in points:
                self.assertEqual(row["tool"]["ask"], ["password"])
                self.assertEqual(row["columns"], [], "a network is not one access point: no address beside it")
                page = provider.ask("resources/read", {"uri": row["page"]})
                self.assertNotIn("error", page)
            cafe = next(row for row in points if row["text"] == "Cafe")   # the name alone: its signal is the icon beside it
            # Of equal signals the first address stands for the network, the same one at every read.
            self.assertEqual(cafe["tool"]["arguments"]["name"], around["02:00:00:00:00:00"])
            again = provider.rows("spark-shell://wifi/rows")["rows"]
            self.assertEqual([row["id"] for row in again], [row["id"] for row in rows])
            result = provider.call("wifi_connect", name=cafe["tool"]["arguments"]["name"], password="synthetic-secret")
            self.assertFalse(result.get("isError") or result.get("error"), result)
            state = json.loads(self.fixture.read_text())
            self.assertEqual(state["ap"], "/ap/0", "activated on the access point the row stood for")
            self.assertNotIn("bssid", state["profiles"]["/profile/created"]["802-11-wireless"])

    def test_discovery_labels_scrub_controls_without_corrupting_target_or_columns(self):
        from display_test import Provider
        native = Native()
        native.observer.epoch = "b" * 32
        native.points["/ap/0"]["Ssid"] = b"ev\x1b[2Jil\xe2\x80\xaex\\room"
        native.points["/ap/1"]["Ssid"] = b""
        target = native.around()[0]["id"]
        state = {"active": "", "activation": "/", "ap": "/",
                 "points": {p: {**v, "Ssid": v["Ssid"].hex()} for p, v in native.points.items()}}
        self.fixture.write_text(json.dumps(state))
        native.observer.close()
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            row = next(r for r in rows if (r.get("tool") or {}).get("arguments", {}).get("name") == target)
            self.assertEqual(row["text"], "ev[2Jilx\\room", row)   # the name alone: its signal is the icon beside it
            # An access point that hides its name is no row: join a hidden network asks for the name.
            self.assertFalse([r for r in rows if "hidden network:" in r["text"] or r.get("columns") == ["02:00:00:00:00:01"]])
            self.assertTrue(any((r.get("tool") or {}).get("name") == "wifi_hidden" for r in rows))
            self.assertNotIn("\x1b", str(rows))
            self.assertNotIn("\u202e", str(rows))


if __name__ == "__main__":
    unittest.main()
