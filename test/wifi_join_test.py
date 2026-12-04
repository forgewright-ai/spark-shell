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
            return 3 if self.leaving else 2
        return super().get(path, interface, key)

    def call(self, path, interface, method, *args):
        if method == "ListConnections":
            return list(self.profiles)
        if method == "GetSettings":
            return copy.deepcopy(self.profiles[path])
        if method == "AddConnection2":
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

    def test_create_verify_save_and_exact_undo_without_credentials_in_receipts(self):
        original = copy.deepcopy(self.native.profiles)
        result = self.connect()
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(self.native.active, "/profile/created")
        self.assertEqual(self.native.ap, "/ap/0")
        self.assertEqual(self.native.credentials, [self.password])
        token, record = self.record()
        self.assertEqual(record["phase"], "ready")
        self.assertNotIn(self.password, json.dumps(record) + json.dumps(result))
        self.assertNotIn("psk", json.dumps(record))
        self.assertEqual(join.recover(self.native, self.folder, token, record)["status"], "succeeded")
        self.assertEqual(join.public_digest(self.native.profiles["/profile/previous"]),
                         join.public_digest(original["/profile/previous"]))
        self.assertEqual(set(self.native.profiles), set(original))
        self.assertEqual(self.native.active, "/profile/previous")

    def test_same_ssid_on_another_ap_never_counts_as_success(self):
        self.native.other_ap = True
        with self.assertRaises(wifi.Refused) as failure:
            self.connect()
        self.assertEqual(failure.exception.status, "unconfirmed")
        self.assertNotIn("Delete", self.native.calls)
        self.assertNotIn("Update2", self.native.calls)

    def test_hidden_network_selects_observed_interface_and_explicit_security(self):
        for security in ("open", "wpa2", "wpa3"):
            with self.subTest(security=security):
                native = Native()
                self.addCleanup(native.observer.close)
                native.points["/ap/1"].update(Ssid=b"wifi:guest room", Flags=security != "open",
                    RsnFlags={"open": 0, "wpa2": 0x100, "wpa3": 0x400}[security])
                row = native.interface()
                result = join.connect(native, self.folder, row["id"], "" if security == "open" else self.password,
                                      {"name": "wifi:guest room", "security": security})
                public = native.profiles["/profile/created"]["802-11-wireless"]
                self.assertTrue(public["hidden"])
                self.assertNotIn("bssid", public)
                self.assertEqual(bytes(public["ssid"]), b"wifi:guest room")
                record = join.load(self.folder, result["undo"])
                self.assertEqual(join.recover(native, self.folder, result["undo"], record)["status"], "succeeded")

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

    def test_hidden_transition_ap_keeps_requested_security_without_downgrade(self):
        for security in ("wpa2", "wpa3"):
            with self.subTest(security=security):
                native = Native()
                self.addCleanup(native.observer.close)
                native.points["/ap/1"]["RsnFlags"] = 0x500
                result = join.connect(native, self.folder, native.interface()["id"], self.password,
                                      {"name": "Cafe", "security": security})
                public = native.profiles["/profile/created"]["802-11-wireless-security"]
                self.assertEqual(public["key-mgmt"], "sae" if security == "wpa3" else "wpa-psk")
                self.assertEqual(public["pmf"], 3 if security == "wpa3" else 2)
                self.assertEqual(join.recover(native, self.folder, result["undo"], join.load(self.folder, result["undo"]))["status"], "succeeded")

    def test_hidden_cli_preserves_leading_dash_ssid_and_keeps_credential_on_stdin(self):
        locator = uuid.uuid4().hex
        target = "wifi-device:" + locator + ":" + "a" * 64
        path = wifi_session.endpoint(locator)
        self.addCleanup(path.unlink, missing_ok=True)
        received = []
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(path))
            path.chmod(0o600)
            listener.listen(1)
            listener.settimeout(5)
            def serve():
                with listener.accept()[0] as connection:
                    received.append(wifi_session.receive(connection, 8192))
                    connection.sendall(b'{"status":"succeeded","receipt":"fixture accepted"}\n')
            worker = threading.Thread(target=serve)
            worker.start()
            command = [sys.executable, str(REPO / "lib/wifi_profiles.py"), "nmcli", "wlan0", "hidden", target,
                       "--ssid=-Cafe room", "--security", "wpa2"]
            result = subprocess.run(command, input=self.password + "\n", text=True, capture_output=True, timeout=8)
            worker.join(timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse(worker.is_alive())
        self.assertEqual(received, [{"manager": "nmcli", "device": "wlan0", "action": "hidden", "target": target,
                                    "network": {"name": "-Cafe room", "security": "wpa2"}, "password": self.password}])
        self.assertNotIn(self.password, json.dumps(command) + result.stdout + result.stderr)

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

    def test_created_profile_edit_during_recovery_stops_before_connectivity_changes(self):
        self.connect()
        token, record = self.record()
        actual = self.native.call
        def edited(path, interface, method, *args):
            result = actual(path, interface, method, *args)
            if method == "GetSettings" and path == "/profile/previous":
                self.native.profiles["/profile/created"]["connection"]["id"] = "later native edit"
                self.native.versions["/profile/created"] += 1
            return result
        before = self.native.calls.copy()
        with patch.object(self.native, "call", edited), self.assertRaises(wifi.Refused):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)
        self.assertEqual(self.native.active, "/profile/created")

    def test_external_connection_switch_during_final_profile_scan_is_preserved(self):
        self.connect()
        token, record = self.record()
        actual = join.created
        reads = 0
        def switched(native, state):
            nonlocal reads
            result = actual(native, state)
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

    def test_interrupted_protected_previous_recovery_resumes_without_reactivation(self):
        self.native.profiles["/profile/previous"]["802-11-wireless-security"] = {"key-mgmt": "wpa-psk"}
        for boundary in ("ActivateConnection", "Delete"):
            with self.subTest(boundary=boundary):
                self.connect()
                token, record = self.record()
                actual = self.native.call
                def interrupted(path, interface, method, *args):
                    result = actual(path, interface, method, *args)
                    if method == boundary:
                        raise SystemExit(77)
                    return result
                with patch.object(self.native, "call", interrupted), self.assertRaises(SystemExit):
                    join.recover(self.native, self.folder, token, record)
                previous = copy.deepcopy(self.native.profiles["/profile/previous"])
                before = self.native.calls.copy()
                join.recover(self.native, self.folder, token, join.load(self.folder, token))
                self.assertEqual(self.native.calls[len(before):], ["Delete"] if boundary == "ActivateConnection" else [])
                self.assertEqual(self.native.profiles["/profile/previous"], previous)
                self.assertNotIn("/profile/created", self.native.profiles)
                (self.folder / (token + ".json")).unlink()

    def test_already_active_previous_profile_edits_are_preserved_without_adoption(self):
        self.connect()
        token, record = self.record()
        self.native.active, self.native.activation = "/profile/previous", "/active/external"
        self.native.profiles["/profile/previous"]["connection"]["id"] = "external edit"
        self.native.versions["/profile/previous"] += 1
        before = self.native.calls.copy()
        original_previous = copy.deepcopy(record["previous"])
        join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls[len(before):], ["Delete"])
        self.assertEqual(self.native.activation, "/active/external")
        self.assertEqual(self.native.profiles["/profile/previous"]["connection"]["id"], "external edit")
        self.assertEqual(record["previous"], original_previous)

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

    def test_process_exit_after_acknowledged_activation_or_persistence_recovers(self):
        for method in ("activated", "Update2"):
            with self.subTest(method=method):
                self.native.calls.clear()
                actual = self.native.call
                def interrupted(path, interface, operation, *args):
                    result = actual(path, interface, operation, *args)
                    if operation == method:
                        raise SystemExit(77)
                    return result
                actual_wait = join.wait_for
                def interrupted_wait(native, path, access_point=None):
                    result = actual_wait(native, path, access_point)
                    if method == "activated" and access_point:
                        raise SystemExit(77)
                    return result
                with patch.object(self.native, "call", interrupted), patch.object(join, "wait_for", interrupted_wait), self.assertRaises(SystemExit):
                    self.connect()
                token, record = self.record()
                join.recover(self.native, self.folder, token, record)
                self.assertEqual(self.native.active, "/profile/previous")
                self.assertNotIn("/profile/created", self.native.profiles)
                (self.folder / (token + ".json")).unlink()

    def test_unacknowledged_activation_is_not_adopted_for_recovery(self):
        actual = self.native.call
        def interrupted(path, interface, operation, *args):
            result = actual(path, interface, operation, *args)
            if operation == "ActivateConnection":
                raise SystemExit(77)
            return result
        with patch.object(self.native, "call", interrupted), self.assertRaises(SystemExit):
            self.connect()
        token, record = self.record()
        before = self.native.calls.copy()
        with self.assertRaises(wifi.Refused):
            join.recover(self.native, self.folder, token, record)
        self.assertEqual(self.native.calls, before)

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

    def test_device_replacement_during_intent_write_stops_persistence(self):
        actual = join.save
        def replaced(folder, token, record):
            actual(folder, token, record)
            if record["phase"] == "persisting":
                self.native.device_path = "/device/replacement"
                self.native.observer.device_changed("/device/replacement")
        with patch.object(join, "save", replaced), self.assertRaises(wifi.Refused):
            self.connect()
        self.assertNotIn("Update2", self.native.calls)
        self.assertNotIn("/profile/created", self.native.saved)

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

    def test_wpa3_requires_sae_and_protected_management_frames(self):
        self.native.points["/ap/0"]["RsnFlags"] = 0x500
        self.target = self.native.around()[0]["id"]
        self.connect()
        security = self.native.profiles["/profile/created"]["802-11-wireless-security"]
        self.assertEqual((security["key-mgmt"], security["pmf"], security["proto"]), ("sae", 3, ["rsn"]))

    def test_failed_native_readback_never_persists_an_unconfirmed_connection(self):
        actual = join.wait_for
        def unavailable(native, path, access_point=None):
            if access_point:
                raise wifi.Refused("native readback unavailable", "unconfirmed")
            return actual(native, path)
        with patch.object(join, "wait_for", unavailable), self.assertRaises(wifi.Refused):
            self.connect()
        self.assertNotIn("Update2", self.native.calls)
        self.assertNotIn("/profile/created", self.native.profiles)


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

    def test_fixed_session_protocol_joins_and_restores_private_receipt(self):
        result = self.dispatch("join", self.target, password="synthetic-secret")
        self.assertRegex(result["undo"], r"^wifi-join:[0-9a-f]{32}$")
        state = self.dispatch("show-recovery", result["undo"])
        self.assertEqual(state, {"id": result["undo"], "phase": "ready", "device": "wlan0"})
        restored = self.dispatch("restore", result["undo"])
        self.assertEqual(restored["status"], "succeeded")
        self.assertNotIn("/profile/created", self.native.profiles)
        self.assertEqual(self.native.active, "/profile/previous")
        self.assertNotIn("synthetic-secret", repr(result) + repr(state) + repr(restored))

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

    def test_fifo_receipt_is_refused_without_waiting_for_a_writer(self):
        token = "f" * 32
        os.mkfifo(self.folder / (token + ".json"), 0o600)
        script = '''import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from wifi_join import load, Refused
try:
    load(Path(sys.argv[2]), sys.argv[3])
except Refused:
    raise SystemExit(0)
raise SystemExit(1)
'''
        result = subprocess.run([sys.executable, "-I", "-c", script, str(REPO / "lib"), str(self.folder), token],
                                capture_output=True, timeout=3)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_receipt_growth_after_stat_cannot_bypass_the_read_limit(self):
        token = "f" * 32
        path = self.folder / (token + ".json")
        path.write_text('{"version":1,"phase":"ready"}')
        path.chmod(0o600)
        actual = os.fstat
        def grown(fd):
            info = actual(fd)
            path.write_text(json.dumps({"version": 1, "phase": "ready", "padding": "x" * 65536}))
            return info
        with patch.object(join.os, "fstat", grown), self.assertRaises(wifi.Refused):
            join.load(self.folder, token)


class ProviderJoins(unittest.TestCase):
    def setUp(self):
        from wifi_profiles_test import ProviderProfiles
        ProviderProfiles.setUp(self)
        self.fixture.write_text(json.dumps({"active": "", "activation": "/", "ap": "/"}))
        self.env["WIFI_JOIN_FIXTURE"] = str(self.fixture)
        script = "#!" + sys.executable + "\n" + '''import os,sys
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/wifi_session.py'):
    raise SystemExit(1)
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/wifi_profiles.py'):
    os.execv(sys.executable, [sys.executable, os.environ['WIFI_PROFILE_REPO']+'/test/wifi_provider_fixture.py', *sys.argv[1:]])
os.execv(sys.executable, [sys.executable, *sys.argv[1:]])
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
            self.assertEqual(state["profiles"]["/profile/created"]["802-11-wireless"]["bssid"], [2, 0, 0, 0, 0, 0])
            restored = provider.call(undo["name"], **undo["arguments"])
            self.assertFalse(restored.get("isError") or restored.get("error"), restored)
            self.assertNotIn("/profile/created", json.loads(self.fixture.read_text())["profiles"])
            public = json.dumps(result) + json.dumps(restored) + self.fixture.read_text()
            for path in (Path(self.env["XDG_STATE_HOME"]) / "spark-shell/wifi").glob("*.json"):
                public += path.read_text()
            self.assertNotIn("synthetic-secret", public)

    def test_mcp_join_without_native_authorization_never_dispatches(self):
        from display_test import Provider
        with Provider(self, section="wifi", authorized=False) as provider:
            result = provider.call("wifi_connect", name=self.target, password="synthetic-secret")
            self.assertTrue(result.get("isError") or result.get("error"), result)
        self.assertEqual(json.loads(self.fixture.read_text()).get("calls", []), [])

    def test_profile_label_cannot_hide_credentials_or_redirect_a_scanned_ssid(self):
        from display_test import Provider
        state = json.loads(self.fixture.read_text())
        native = Native()
        native.profiles["/profile/previous"].update({"802-11-wireless": {"ssid": list(b"Office")}})
        native.profiles["/profile/previous"]["connection"]["type"] = "802-11-wireless"
        state["profiles"] = native.profiles
        native.observer.close()
        self.fixture.write_text(json.dumps(state))
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            scan = next(r["tool"] for r in rows if (r.get("tool") or {}).get("arguments", {}).get("name") == self.target)
            self.assertIn("password", scan.get("ask", []), scan)
            result = provider.call("wifi_connect", name="Cafe")
            self.assertTrue(result.get("isError") or result.get("error"), result)
        self.assertEqual(json.loads(self.fixture.read_text()).get("calls", []), [])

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

    def test_rows_and_pages_keep_duplicate_and_case_colliding_access_points(self):
        from display_test import Provider
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            points = [row for row in rows if (row.get("tool") or {}).get("name") == "wifi_connect"]
            self.assertEqual(len(points), 3)
            self.assertEqual(len({row["tool"]["arguments"]["name"] for row in points}), 3)
            self.assertEqual(len({tuple(row["columns"]) for row in points}), 3)
            self.assertEqual(sum(row["text"].startswith("Cafe ") for row in points), 2)
            self.assertEqual(sum(row["text"].startswith("cafe ") for row in points), 1)
            for row in points:
                self.assertEqual(row["tool"]["ask"], ["password"])
                page = provider.ask("resources/read", {"uri": row["page"]})
                self.assertNotIn("error", page)
                self.assertIn(row["columns"][0], json.dumps(page))
            selected = points[1]["tool"]["arguments"]["name"]
            result = provider.call("wifi_connect", name=selected, password="synthetic-secret")
            self.assertFalse(result.get("isError") or result.get("error"), result)
            public = json.loads(self.fixture.read_text())["profiles"]["/profile/created"]
            self.assertEqual(public["802-11-wireless"]["bssid"], [2, 0, 0, 0, 0, 1])

    def test_access_point_cannot_be_used_as_a_saved_profile_removal_target(self):
        from display_test import Provider
        with Provider(self, section="wifi") as provider:
            provider.rows("spark-shell://wifi/rows")
            result = provider.call("wifi_forget", name=self.target)
            self.assertTrue(result.get("isError") or result.get("error"), result)
        self.assertEqual(json.loads(self.fixture.read_text()).get("calls", []), [])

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
            self.assertTrue(row["text"].startswith("ev[2Jilx\\room "), row)
            hidden = next(r for r in rows if r.get("columns") == ["02:00:00:00:00:01"])
            self.assertTrue(hidden["text"].startswith("hidden network:"), hidden)
            self.assertIsNone(hidden["tool"])
            self.assertNotIn("\x1b", str(rows))
            self.assertNotIn("\u202e", str(rows))

    def test_stale_ap_selection_and_display_label_never_dispatch(self):
        from display_test import Provider
        state = json.loads(self.fixture.read_text())
        state["generations"] = {"/ap/0": 2}
        self.fixture.write_text(json.dumps(state))
        with Provider(self, section="wifi") as provider:
            for target in (self.target, "Cafe"):
                result = provider.call("wifi_connect", name=target, password="synthetic-secret")
                self.assertTrue(result.get("isError") or result.get("error"), result)
        self.assertEqual(json.loads(self.fixture.read_text()).get("calls", []), [])


if __name__ == "__main__":
    unittest.main()
