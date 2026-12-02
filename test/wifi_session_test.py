#!/usr/bin/env python3
"""Native lifetime subscriptions; never retain settings or reuse a selection."""
import importlib.util
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wifi_session", REPO / "lib/wifi_session.py")
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
sys.path.insert(0, str(REPO / "test"))
from wifi_profiles_test import NativeFixture, RadioFixture, wifi
sys.modules["wifi_profiles"] = wifi


class Lifetime(unittest.TestCase):
    def setUp(self):
        self.listeners = []
        def subscribe(callback, **kwargs):
            listener = {"callback": callback, **kwargs, "removed": False}
            self.listeners.append(listener)
            return SimpleNamespace(remove=lambda: listener.update(removed=True))
        self.native = SimpleNamespace(manager="wpa_cli", service="fi.w1.wpa_supplicant1", owner=":1.7",
            bus=SimpleNamespace(add_signal_receiver=subscribe), device_path="/device/1")
        self.book = session.Lifetime(self.native, "a" * 32)
        self.addCleanup(lambda: self.book.close())

    def emit(self, name, *args, **kwargs):
        for listener in self.listeners:
            if listener["signal_name"] == name and not listener["removed"]:
                listener["callback"](*args, **kwargs)

    def reference(self, path="/device/1/Networks/0"):
        return self.book.reference("wifi:" + "b" * 64, path)

    def test_same_owner_path_and_settings_cannot_reuse_a_held_selection(self):
        selected = self.reference()
        self.emit("NetworkRemoved", "/device/1/Networks/0")
        self.emit("NetworkAdded", "/device/1/Networks/0", {"psk": "synthetic-secret"})
        self.assertNotEqual(self.reference(), selected)
        self.assertNotIn("synthetic-secret", repr(self.book.__dict__))
        self.assertEqual(self.book.generations, {"/device/1/Networks/0": 2})

    def test_unrelated_profile_events_leave_the_selected_profile_valid(self):
        selected = self.reference()
        self.emit("NetworkRemoved", "/device/1/Networks/1")
        self.assertEqual(self.reference(), selected)

    def test_device_replacement_invalidates_its_profiles(self):
        selected = self.reference()
        self.emit("InterfaceRemoved", "/device/1")
        self.assertNotEqual(self.reference(), selected)

    def test_owner_change_and_bus_disconnect_end_monitoring(self):
        self.emit("NameOwnerChanged", self.native.service, ":1.7", ":1.8")
        with self.assertRaises(session.SessionEnded):
            self.reference()
        self.book.close()
        self.book = session.Lifetime(self.native, "a" * 32)
        self.emit("Disconnected")
        with self.assertRaises(session.SessionEnded):
            self.reference()

    def test_observer_restart_invalidates_selections_even_with_the_same_locator(self):
        selected = self.reference()
        self.book.close()
        self.book = session.Lifetime(self.native, "a" * 32)
        self.assertNotEqual(self.reference(), selected)

    def test_iwd_uses_object_manager_lifecycle_for_known_profiles(self):
        self.book.close()
        self.native.manager, self.native.service = "iwctl", "net.connman.iwd"
        self.book = session.Lifetime(self.native, "a" * 32)
        selected = self.reference()
        self.emit("InterfacesRemoved", "/device/1/Networks/0", ["net.connman.iwd.KnownNetwork"])
        self.emit("InterfacesAdded", "/device/1/Networks/0", {"net.connman.iwd.KnownNetwork": {"Name": "Cafe"}})
        self.assertNotEqual(self.reference(), selected)

    def test_access_point_reuse_invalidates_the_same_bssid_and_ssid(self):
        self.book.close()
        native = RadioFixture()
        native.bus.add_signal_receiver = self.native.bus.add_signal_receiver
        self.book = session.Lifetime(native, "a" * 32)
        native.observer = self.book
        executor = session.Executor(native, self.book)
        message = {"manager": "nmcli", "device": "wlan0", "action": "around", "target": None}
        first, second, third = executor.dispatch(message, lambda: False)
        self.assertTrue(first["mutable"])
        self.emit("AccessPointRemoved", first["path"])
        self.emit("AccessPointAdded", first["path"])
        with self.assertRaises(wifi.Refused):
            executor.dispatch({**message, "action": "show", "target": first["id"]}, lambda: False)
        self.assertEqual(native.selected(second["id"])["id"], second["id"])
        self.assertEqual(native.selected(third["id"])["id"], third["id"])
        self.assertEqual(native.mutations, [])

    def test_registry_exhaustion_expires_references_instead_of_reusing_them(self):
        selected = self.reference()
        for number in range(10001):
            self.book.changed("/network/" + str(number))
        self.assertLessEqual(len(self.book.generations), 10000)
        self.assertNotEqual(self.reference(), selected)

    def test_close_removes_every_subscription_and_refuses_further_reference_use(self):
        self.book.close()
        self.assertTrue(all(listener["removed"] for listener in self.listeners))
        with self.assertRaises(session.SessionEnded):
            self.reference()

    def test_event_loop_exit_invalidates_monitoring_without_a_bus_signal(self):
        session.observe(SimpleNamespace(run=lambda: None), self.book)
        with self.assertRaises(session.SessionEnded):
            self.reference()


class Operations(unittest.TestCase):
    def fixture(self, manager="nmcli"):
        native = NativeFixture(manager)
        native.bus.add_signal_receiver = lambda *args, **kwargs: SimpleNamespace(remove=lambda: None)
        native.observer = session.Lifetime(native, "a" * 32)
        self.addCleanup(native.observer.close)
        self.patch = patch.object(wifi.subprocess, "run", native.command)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        return native

    def test_recreated_identical_profile_is_rejected_after_authorization_delay(self):
        for manager in ("nmcli", "iwctl", "wpa_cli"):
            native = self.fixture(manager)
            held = native.snapshot()[1]
            native.observer.changed(held["path"])
            native.observer.changed(held["path"], {"psk": "synthetic-secret"})
            with self.assertRaises(wifi.Refused):
                native.act("forget", held["id"])
            self.assertEqual(native.mutations, [])
            self.assertNotEqual(native.snapshot()[1]["id"], held["id"])

    def test_replacement_during_snapshot_never_issues_a_reference_to_old_data(self):
        native = self.fixture()
        original = native.call
        def replace(path, interface, method, *args):
            result = original(path, interface, method, *args)
            if method == "GetSettings":
                native.observer.changed(path)
            return result
        native.call = replace
        with self.assertRaises(wifi.Refused):
            native.snapshot()

    def test_replacement_after_final_snapshot_stops_native_dispatch(self):
        native = self.fixture()
        held = native.snapshot()[1]
        native.selected(held["id"])
        native.observer.changed(held["path"])
        with self.assertRaises(wifi.Refused):
            native.check_selection()
        self.assertEqual(native.mutations, [])

    def test_replacement_between_snapshot_and_selection_bookkeeping_is_rejected(self):
        native = self.fixture()
        held = native.snapshot()[1]
        original = native.snapshot
        def replaced():
            result = original()
            native.observer.changed(held["path"])
            return result
        native.snapshot = replaced
        with self.assertRaises(wifi.Refused):
            native.selected(held["id"])

    def test_unsubscribed_client_still_gets_protected_lifetime_references(self):
        native = self.fixture()
        executor = session.Executor(native, native.observer)
        message = {"manager": "nmcli", "device": "wlan0", "action": "list", "target": None}
        held = executor.dispatch(message, lambda: False)[0]
        native.observer.changed(held["path"])
        message.update(action="forget", target=held["id"])
        with self.assertRaises(wifi.Refused):
            executor.dispatch(message, lambda: False)
        self.assertEqual(native.mutations, [])

    def test_fixed_protocol_refuses_wrong_device_extra_keys_and_commands(self):
        native = self.fixture()
        executor = session.Executor(native, native.observer)
        message = {"manager": "nmcli", "device": "wlan0", "action": "list", "target": None}
        for change in ({"device": "wlan1"}, {"manager": "iwctl"}, {"command": "anything"},
                       {"action": "exec"}, {"action": "forget", "target": "Cafe"}):
            with self.assertRaises(wifi.Refused):
                executor.dispatch({**message, **change}, lambda: False)
        self.assertEqual(native.mutations, [])

    def test_closed_client_and_deadline_stop_before_native_dispatch(self):
        native = self.fixture()
        executor = session.Executor(native, native.observer)
        message = {"manager": "nmcli", "device": "wlan0", "action": "forget", "target": native.snapshot()[0]["id"]}
        with self.assertRaises(session.SessionEnded):
            executor.dispatch(message, lambda: True)
        executor.deadline = 0
        with self.assertRaises(session.SessionEnded):
            executor.check()
        self.assertEqual(native.mutations, [])

    def test_wpa_whole_file_save_is_not_used_without_a_preservation_guard(self):
        native = self.fixture("wpa_cli")
        first, second = native.snapshot()
        with self.assertRaises(wifi.Refused) as error:
            native.act("forget", second["id"])
        self.assertEqual(error.exception.status, "failed")
        self.assertEqual([r["id"] for r in native.snapshot()], [first["id"], second["id"]])
        self.assertEqual(native.mutations, [])

    def test_wpa_reload_without_lifecycle_events_cannot_authorize_mutations(self):
        native = self.fixture("wpa_cli")
        native.active = native.entries[0]["path"]
        held = native.snapshot()[0]
        native.entries[0] = dict(native.entries[0], uuid="reloaded-profile")
        # Old native reloads can reuse every public path without add/remove
        # signals. An observed bus alone is insufficient for this manager.
        self.assertEqual(native.snapshot()[0]["id"], held["id"])
        for action in ("connect", "disconnect", "forget"):
            with self.assertRaises(wifi.Refused):
                native.act(action, held["id"])
        self.assertEqual(native.mutations, [])

    def test_cancellation_or_replaced_interface_prevents_subsequent_native_writes(self):
        for cause in ("cancel", "device"):
            native = self.fixture()
            executor = session.Executor(native, native.observer)
            held = native.snapshot()[1]
            native.selected(held["id"])
            if cause == "cancel":
                executor.cancelled = lambda: True
            else:
                native.observer.device_changed(native.device_path)
            with self.assertRaises(session.SessionEnded):
                executor.call(held["path"], wifi.NM + ".Settings.Connection", "Delete")
            self.assertEqual(native.mutations, [])

    def test_bounded_socket_input_and_closed_connection(self):
        left, right = socket.socketpair()
        with left, right:
            right.sendall(json.dumps({"action": "list"}).encode() + b"\n")
            self.assertEqual(session.receive(left, 64), {"action": "list"})
            right.sendall(b"x" * 65)
            with self.assertRaises(session.SessionEnded):
                session.receive(left, 64)
        left, right = socket.socketpair()
        with left:
            right.close()
            with self.assertRaises(session.SessionEnded):
                session.receive(left, 64)


if __name__ == "__main__":
    unittest.main()
