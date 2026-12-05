#!/usr/bin/env python3
"""Native lifetime subscriptions; never retain settings or reuse a selection."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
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

    def test_owner_change_and_bus_disconnect_end_monitoring(self):
        self.emit("NameOwnerChanged", self.native.service, ":1.7", ":1.8")
        with self.assertRaises(session.SessionEnded):
            self.reference()
        self.book.close()
        self.book = session.Lifetime(self.native, "a" * 32)
        self.emit("Disconnected")
        with self.assertRaises(session.SessionEnded):
            self.reference()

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
        return native

    def test_a_replacement_seen_by_a_retried_read_cannot_renew_a_held_selection(self):
        native = self.fixture('iwctl')
        selected = native.snapshot()[1]
        original, reads = native.call, 0
        def call(path, interface, method, *args):
            nonlocal reads
            result = original(path, interface, method, *args)
            if method == 'GetManagedObjects':
                reads += 1
                if reads == 1:
                    native.observer.changed(selected['path'])
            return result
        native.call = call
        with self.assertRaises(wifi.Refused):
            native.act('forget', selected['id'])
        self.assertEqual(reads, 2)
        self.assertFalse(native.mutations)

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

    def test_a_shared_runtime_directory_is_never_used(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(session, "Path", lambda _: Path(directory)):
                folder = session.endpoint("a" * 32).parent
                folder.chmod(0o755)
                with self.assertRaisesRegex(session.SessionEnded, "runtime directory is unavailable"):
                    session.endpoint("a" * 32)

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

    def test_a_saved_network_that_does_not_connect_is_told_when_the_service_gives_it_up(self):
        # v0.179 to v0.183 (VM, a saved key the network no longer takes): NetworkManager gave the network up after
        # 4 seconds, the page waited 20 and said "the native Wi-Fi state did not confirm the request"; iwd's own
        # answer was passed on as "the native Wi-Fi service did not confirm the request"
        told = r"^the selected network did not connect \(a changed password, or out of reach\?\)$"
        gone = wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed",
                            "org.freedesktop.DBus.Error.UnknownObject")
        def unjoined(native, state):
            """NATIVE with an activation that never makes the profile the active one; its STATE, or its end."""
            call, get = native.call, native.get
            def activating(path, interface, method, *args):
                return "/active/9" if method == "ActivateConnection" else call(path, interface, method, *args)
            def read(path, interface, name):
                if path != "/active/9":
                    return get(path, interface, name)
                if isinstance(state, Exception):
                    raise state
                return state
            return patch.object(native, "call", activating), patch.object(native, "get", read)
        for state in (4, gone):
            native = self.fixture()
            held, waits = native.snapshot()[1], []
            calls, reads = unjoined(native, state)
            with self.subTest(state=state), calls, reads, patch.object(wifi.time, "sleep", waits.append), \
                    self.assertRaisesRegex(wifi.Refused, told) as failure:
                native.act("connect", held["id"])
            self.assertEqual((failure.exception.status, waits), ("failed", []))
        # still activating: the wait goes on, 28 seconds for NetworkManager's 25; a disconnect keeps its 20
        for action, state, seconds in (("connect", 1, 28), ("disconnect", 2, 20)):
            native = self.fixture()
            held, clock = native.snapshot()[1], [0]
            if action == "disconnect":
                native.active, native.noop = held["path"], True
                held = native.snapshot()[1]
            calls, reads = unjoined(native, state)
            with self.subTest(action=action), calls, reads, patch.object(wifi.time, "monotonic", lambda: clock[0]), \
                    patch.object(wifi.time, "sleep", lambda _: clock.__setitem__(0, clock[0] + 1)), \
                    self.assertRaisesRegex(wifi.Refused, "did not confirm the request") as failure:
                native.act(action, held["id"])
            self.assertEqual((failure.exception.status, clock[0]), ("unconfirmed", seconds))
        # iwd answers its Connect with the end itself
        for name, pattern, status in (("net.connman.iwd.Failed", told, "failed"),
                                      ("net.connman.iwd.Aborted", "^the native Wi-Fi service did not confirm the request$", "unconfirmed")):
            native = self.fixture("iwctl")
            held, call = native.snapshot()[1], native.call
            def answered(path, interface, method, *args, name=name):
                if method == "Connect":
                    raise wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed", name)
                return call(path, interface, method, *args)
            with self.subTest(name=name), patch.object(native, "call", answered), self.assertRaisesRegex(wifi.Refused, pattern) as failure:
                native.act("connect", held["id"])
            self.assertEqual(failure.exception.status, status)

    def test_a_native_refusal_says_its_kind_and_a_failed_join_keeps_its_time(self):
        import time
        native = self.fixture()
        executor = session.Executor(native, native.observer)
        class Error(Exception):
            def get_dbus_name(self):
                return self.args[0]
        def answers(name):
            def method(*args, timeout, reply_handler, error_handler):
                error_handler(Error(name))
            return SimpleNamespace(get_dbus_method=lambda member, interface: method)
        # a join words a denial and an end of its activation differently: the kind and the native name reach it
        for name, kind, status, kept in (
                ("org.freedesktop.NetworkManager.Settings.PermissionDenied", wifi.Denied, "failed", ""),
                ("org.freedesktop.DBus.Error.AccessDenied", wifi.Denied, "failed", ""),
                ("net.connman.iwd.Failed", wifi.Refused, "unconfirmed", "net.connman.iwd.Failed"),
                ("org.freedesktop.DBus.Error.UnknownObject", wifi.Refused, "unconfirmed",
                 "org.freedesktop.DBus.Error.UnknownObject")):
            native.bus.get_object = lambda owner, path, introspect, name=name: answers(name)
            with self.subTest(name=name):
                with self.assertRaises(kind) as failure:
                    executor.call("/x", "org.example", "Get")
                self.assertIs(type(failure.exception), kind)
                self.assertEqual((failure.exception.status, failure.exception.native), (status, kept))
        # taking a join back: one that failed keeps the time it has left, and at least a few seconds;
        # one cancelled or out of time gets a few seconds and no more
        for left, failed, low, high in ((30, True, 29, 30), (1, True, 7, 8), (30, False, 7, 8), (-5, False, 7, 8)):
            executor.deadline, executor.cancelled = time.monotonic() + left, lambda: True
            executor.undoing(failed) if failed else executor.undoing()
            with self.subTest(left=left, failed=failed):
                self.assertFalse(executor.cancelled())
                self.assertTrue(low < executor.deadline - time.monotonic() <= high)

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


class Stopping(unittest.TestCase):
    """The provider's stop signal while a request is under way."""
    SERVER = r"""
import os, sys, time
sys.path.insert(0, sys.argv[1])
import wifi_session

class Lifetime:
    locator, alive = "c" * 32, True
    def disconnected(self): self.alive = False
    def close(self): self.alive = False

class Executor:
    def __init__(self): self.lifetime = Lifetime()
    def dispatch(self, value, cancelled):
        open(sys.argv[2] + "/started", "w").close()
        while not cancelled():
            time.sleep(.01)
        # Cancelled by the stop: may this request still reach the service, to put back what it changed?
        open(sys.argv[2] + "/ending", "w").write("observed" if self.lifetime.alive else "ended")
        return {"status": "unconfirmed"}

if sys.argv[3] == "undoing":
    Executor.undoing = lambda self: None
wifi_session.serve_native(Executor(), sys.argv[2], os.getppid(), "wifi", observe_events=False)
"""

    def stopped(self, kind):
        """A session of KIND stopped in mid request -> (what the request still had, exit status, files left)."""
        import signal
        import time
        base = tempfile.gettempdir()
        folder = tempfile.mkdtemp(dir=base if len(base.encode()) <= 30 else "/tmp")
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        env = {**os.environ, "XDG_RUNTIME_DIR": folder}
        server = subprocess.Popen([sys.executable, "-I", "-B", "-c", self.SERVER, str(REPO / "lib"), folder, kind], env=env)
        self.addCleanup(server.kill)
        def wait(path):
            deadline = time.monotonic() + 10
            while not os.path.exists(path):
                self.assertLess(time.monotonic(), deadline, path + " never came")
                self.assertIsNone(server.poll())
                time.sleep(.02)
        wait(folder + "/wifi.session")
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": folder}):
            path = session.endpoint("c" * 32)
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(path))
            client.sendall(b"{}\n")
            wait(folder + "/started")
            server.send_signal(signal.SIGTERM)
            status = server.wait(10)
            answer = client.recv(4096)
        self.assertEqual(json.loads(answer), {"status": "unconfirmed"}, "the request under way still answers")
        return Path(folder, "ending").read_text(), status, sorted(p.name for p in path.parent.iterdir())

    def test_a_wifi_request_under_way_can_still_put_back_what_it_changed(self):
        # A dialog closed while a network connects stops its session. The first code ended the observer with the
        # signal, so the request's every later call failed: the networks it had disabled stayed disabled.
        self.assertEqual(self.stopped("undoing"), ("observed", 0, []))

    def test_a_session_whose_executor_takes_nothing_back_ends_at_once_as_before(self):
        self.assertEqual(self.stopped("plain"), ("ended", 0, []))


if __name__ == "__main__":
    unittest.main()
