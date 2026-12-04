#!/usr/bin/env python3
"""iwd joins: one-shot agent, exact network, guarded forget of our profile."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_profiles_test import wifi
sys.modules["wifi_profiles"] = wifi
import wifi_iwd
import wifi_join
import wifi_session

IWD = wifi.IWD
wifi_iwd.SETTLE = .05
DEV = "/net/connman/iwd/0/3"


class Iwd(wifi.Profiles):
    """A radio near Cafe (open), Cafe (psk), cafe (psk) and a saved Home."""
    def __init__(self):
        self.manager, self.device, self.service = "iwctl", "wlan0", IWD
        self.bus_id, self.owner = "a" * 32, ":1.9"
        self.bus = SimpleNamespace(get_name_owner=lambda _: self.owner,
                                   add_signal_receiver=lambda *a, **k: SimpleNamespace(remove=lambda: None))
        self.dbus = SimpleNamespace(ObjectPath=str)
        self.networks = {DEV + "/" + n: {"Name": name, "Type": kind, "Device": DEV, "KnownNetwork": "/"}
                         for n, name, kind in (("1", "Cafe", "open"), ("2", "Cafe", "psk"), ("3", "cafe", "psk"),
                                               ("9", "Home", "open"))}
        self.networks[DEV + "/9"]["KnownNetwork"] = "/known/home"
        self.known = {"/known/home": {"Name": "Home", "Type": "open"}}
        self.passwords = {DEV + "/2": "synthetic password", DEV + "/3": "another password"}
        self.connected, self.calls, self.asked, self.agents = DEV + "/9", [], [], []
        self.observer = wifi_session.Lifetime(self, "a" * 32)
        self.iwd_agent = self.fake_agent

    @contextmanager
    def fake_agent(self, native, path, passphrase):
        self.agents.append(path)
        self.passphrase = passphrase
        try:
            yield
        finally:
            self.passphrase = None

    def get(self, path, interface, name):
        raise AssertionError("iwd state is read from managed objects")

    def call(self, path, interface, method, *args):
        if method == "GetManagedObjects":
            values = {DEV: {IWD + ".Device": {"Name": "wlan0", "Address": "02:00:00:00:00:aa"},
                            IWD + ".Station": {"State": "connected" if self.connected != "/" else "disconnected",
                                               "ConnectedNetwork": self.connected}}}
            values.update({p: {IWD + ".Network": dict(v)} for p, v in self.networks.items()})
            values.update({p: {IWD + ".KnownNetwork": dict(v)} for p, v in self.known.items()})
            return values
        if method == "GetOrderedNetworks":
            return [(p, -4000) for p in self.networks]
        self.calls.append(method)
        if method in ("Connect", "ConnectHiddenNetwork"):
            if method == "ConnectHiddenNetwork":
                path = DEV + "/h"
                self.networks[path] = {"Name": args[0], "Type": self.hidden_type, "Device": DEV, "KnownNetwork": "/"}
            else:
                path = path
            network = self.networks[path]
            if network["KnownNetwork"] == "/" and network["Type"] == "psk":
                answer = self.passphrase.answer(path) if self.passphrase else None
                self.asked.append(answer)
                if answer != self.passwords.get(path, getattr(self, "hidden_password", None)):
                    raise wifi.Refused("iwd failed", "unconfirmed")
            self.connected = path
            if network["KnownNetwork"] == "/":
                known = "/known/" + path.rsplit("/", 1)[1]
                self.known[known] = {"Name": network["Name"], "Type": network["Type"]}
                network["KnownNetwork"] = known
                self.observer.interfaces_added(known, {IWD + ".KnownNetwork": {}})
                # iwd then touches the new profile's file once.
                self.observer.known_updated(IWD + ".KnownNetwork", {"LastConnectedTime": "now"}, [], path=known)
            return None
        if method == "Forget":
            del self.known[path]
            for network in self.networks.values():
                if network["KnownNetwork"] == path:
                    network["KnownNetwork"] = "/"
            if self.networks.get(self.connected, {}).get("KnownNetwork", "") == "/":
                self.connected = "/"
            self.observer.interfaces_removed(path, {IWD + ".KnownNetwork": {}})
            return None
        if method in ("RegisterAgent", "UnregisterAgent"):
            return None
        raise AssertionError("unexpected native operation: " + method)


class Joins(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.native = Iwd()
        self.addCleanup(self.native.observer.close)

    def row(self, name, security):
        found, = [r for r in self.native.around() if r["name"] == name and r["security"] == security]
        return found

    def receipt(self):
        files = list(self.folder.glob("*.json"))
        self.assertEqual(len(files), 1)
        return files[0].stem, files[0].read_text()

    def test_same_name_other_type_and_case_collisions_stay_distinct(self):
        rows = self.native.around()
        self.assertEqual(len({r["id"] for r in rows}), 4)
        self.assertEqual({(r["name"], r["security"], r["mutable"]) for r in rows},
                         {("Cafe", "open", True), ("Cafe", "psk", True), ("cafe", "psk", True), ("Home", "open", False)})
        self.assertTrue(self.row("Home", "open")["connected"])

    def test_join_answers_one_request_saves_and_undo_forgets_only_ours(self):
        result = wifi_join.connect(self.native, self.folder, self.row("Cafe", "psk")["id"], "synthetic password")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(self.native.asked, ["synthetic password"])
        self.assertIsNone(self.native.passphrase)
        token, text = self.receipt()
        self.assertNotIn("synthetic password", text)
        self.assertIn("/known/2", self.native.known)
        result = wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(set(self.native.known), {"/known/home"})
        self.assertEqual(self.native.connected, DEV + "/9")

    def test_agent_never_answers_another_network_or_twice(self):
        passphrase = wifi_iwd.Passphrase(lambda path: path == DEV + "/2", "secret value")
        self.assertIsNone(passphrase.answer(DEV + "/3"))
        self.assertIsNone(passphrase.answer(DEV + "/2"), "one request per join")
        passphrase = wifi_iwd.Passphrase(lambda path: path == DEV + "/2", "secret value")
        self.assertEqual(passphrase.answer(DEV + "/2"), "secret value")
        self.assertEqual(passphrase.password, "")

    def test_wrong_password_creates_nothing_and_restores_the_previous_network(self):
        with self.assertRaises(wifi.Refused) as error:
            wifi_join.connect(self.native, self.folder, self.row("Cafe", "psk")["id"], "wrong password!")
        self.assertIn("restored", str(error.exception))
        self.assertEqual(set(self.native.known), {"/known/home"})
        self.assertEqual(self.native.connected, DEV + "/9")

    def test_hidden_join_with_the_wrong_explicit_security_never_sends_a_password(self):
        self.native.hidden_type, self.native.hidden_password = "psk", "hidden password"
        radio = self.native.interface()
        with self.assertRaises(wifi.Refused):
            wifi_join.connect(self.native, self.folder, radio["id"], "", {"name": "Lab", "security": "open"})
        self.assertEqual(self.native.asked, [None])
        self.assertEqual(set(self.native.known), {"/known/home"})
        result = wifi_join.connect(self.native, self.folder, self.native.interface()["id"], "hidden password",
                                   {"name": "Lab", "security": "wpa2"})
        self.assertEqual(result["status"], "succeeded")
        self.assertIn("ConnectHiddenNetwork", self.native.calls)

    def test_profile_recreated_by_another_client_is_never_forgotten(self):
        wifi_join.connect(self.native, self.folder, self.row("Cafe", "open")["id"], "")
        token, _ = self.receipt()
        self.native.observer.interfaces_removed("/known/1", {IWD + ".KnownNetwork": {}})
        self.native.observer.interfaces_added("/known/1", {IWD + ".KnownNetwork": {}})
        self.native.calls.clear()
        with self.assertRaises(wifi.Refused) as error:
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertNotIn("Forget", self.native.calls)
        self.assertIn("/known/1", self.native.known)

    def test_profile_replaced_in_place_by_another_client_is_never_forgotten(self):
        wifi_join.connect(self.native, self.folder, self.row("Cafe", "open")["id"], "")
        token, _ = self.receipt()
        # iwd reports a replacement faster than its file watch as one update.
        self.native.observer.known_updated(IWD + ".KnownNetwork", {"LastConnectedTime": "later"}, [], path="/known/1")
        self.native.calls.clear()
        with self.assertRaises(wifi.Refused) as error:
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertNotIn("Forget", self.native.calls)
        self.assertIn("/known/1", self.native.known)

    def test_profile_rewritten_during_recovery_is_reported_not_claimed(self):
        wifi_join.connect(self.native, self.folder, self.row("Cafe", "open")["id"], "")
        token, _ = self.receipt()
        # Another client rewrites the profile file: iwd drops the object, then
        # adds it again while recovery reconnects the previous network.
        del self.native.known["/known/1"]
        self.native.networks[DEV + "/1"]["KnownNetwork"] = "/"
        self.native.connected = "/"
        actual = self.native.call
        def readded(path, interface, method, *args):
            value = actual(path, interface, method, *args)
            if method == "Connect":
                self.native.known["/known/1"] = {"Name": "Cafe", "Type": "open"}
            return value
        with patch.object(self.native, "call", readded), self.assertRaises(wifi.Refused) as error:
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertNotIn("Forget", self.native.calls)
        self.assertIn("/known/1", self.native.known)

    def test_interrupted_join_never_forgets_a_profile_of_unproven_origin(self):
        actual = self.native.call
        def interrupted(path, interface, method, *args):
            value = actual(path, interface, method, *args)
            if method == "Connect":
                raise SystemExit(77)
            return value
        with patch.object(self.native, "call", interrupted), self.assertRaises(SystemExit):
            wifi_join.connect(self.native, self.folder, self.row("Cafe", "open")["id"], "")
        token, _ = self.receipt()
        record = wifi_join.load(self.folder, token)
        self.assertEqual(record["phase"], "connecting")
        with self.assertRaises(wifi.Refused):
            wifi_join.recover(self.native, self.folder, token, record)
        self.assertIn("/known/1", self.native.known)

    def test_undo_after_a_daemon_restart_changes_nothing(self):
        wifi_join.connect(self.native, self.folder, self.row("Cafe", "psk")["id"], "synthetic password")
        token, _ = self.receipt()
        self.native.owner = ":1.10"
        with self.assertRaisesRegex(wifi.Refused, "interface changed"):
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertNotIn("Forget", self.native.calls)
        self.assertIn("/known/2", self.native.known)

    def test_a_profile_replaced_while_it_settles_is_not_claimed(self):
        sleep, replaced = wifi_iwd.time.sleep, []
        def replace(seconds):
            if "/known/2" in self.native.known and not replaced:
                replaced.append(1)
                self.native.observer.interfaces_removed("/known/2", {IWD + ".KnownNetwork": {}})
                self.native.observer.interfaces_added("/known/2", {IWD + ".KnownNetwork": {}})
            sleep(seconds)
        with patch.object(wifi_iwd.time, "sleep", replace), self.assertRaises(wifi.Refused):
            wifi_join.connect(self.native, self.folder, self.row("Cafe", "psk")["id"], "synthetic password")
        self.assertEqual(replaced, [1])
        self.assertIn("/known/2", self.native.known)

    def test_saved_network_and_another_active_network_are_left_alone(self):
        with self.assertRaises(wifi.Refused):
            wifi_join.connect(self.native, self.folder, self.row("Home", "open")["id"], "")
        self.assertEqual(self.native.calls, [])
        wifi_join.connect(self.native, self.folder, self.row("Cafe", "open")["id"], "")
        token, _ = self.receipt()
        self.native.connected = DEV + "/3"
        self.native.calls.clear()
        with self.assertRaises(wifi.Refused):
            wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(self.native.calls, [])
        self.assertEqual(json.loads((self.folder / (token + ".json")).read_text())["phase"], "ready")


if __name__ == "__main__":
    unittest.main()
