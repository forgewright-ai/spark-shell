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
        if method == "Scan":
            return None   # an open page's scan: it changes no network
        self.calls.append(method)
        if method in ("Connect", "ConnectHiddenNetwork"):
            if method == "ConnectHiddenNetwork":
                path = DEV + "/" + args[0].encode().hex() + "_" + self.hidden_type
                self.networks[path] = {"Name": args[0], "Type": self.hidden_type, "Device": DEV, "KnownNetwork": "/"}
            else:
                path = path
            network = self.networks[path]
            if network["KnownNetwork"] == "/" and network["Type"] == "psk":
                answer = self.passphrase.answer(*getattr(self, "ask", (path, self.owner))) if self.passphrase else None
                self.asked.append(answer)
                if answer != self.passwords.get(path, getattr(self, "hidden_password", None)):
                    raise wifi.Refused("iwd failed", "unconfirmed", "net.connman.iwd.Failed")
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

    def failing(self, error):
        """The stand-in with a Connect that fails with ERROR."""
        actual = self.native.call
        def call(path, interface, method, *args):
            if method == "Connect":
                self.native.calls.append(method)
                raise error
            return actual(path, interface, method, *args)
        return patch.object(self.native, "call", call)

    def refused(self, pattern, name, security, password):
        before = (dict(self.native.known), self.native.connected)
        with self.assertRaisesRegex(wifi.Refused, "^" + pattern + "$") as failure:
            wifi_join.connect(self.native, self.folder, self.row(name, security)["id"], password)
        self.assertEqual(failure.exception.status, "failed")
        self.assertEqual((self.native.known, self.native.connected), before)
        self.assertNotIn(password or "no key", self.receipt()[1])

    def test_a_join_that_fails_says_why(self):
        restored = ", the network in use before is back"
        told = "the network did not accept the connection \\(check its password\\)" + restored
        unanswered = wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed", "net.connman.iwd.Failed")
        with self.subTest("a wrong password: it said only that the join failed"):
            self.refused(told, "Cafe", "psk", "a wrong synthetic password")
            self.assertEqual(self.native.asked, ["a wrong synthetic password"])
        for case, error, security, password, pattern in (
                ("an open network has no password to check", unanswered, "open", "", "the Wi-Fi join failed" + restored),
                ("another answer of iwd's names none either", wifi.Refused("x", "unconfirmed", "net.connman.iwd.Aborted"),
                 "psk", "synthetic password", "the Wi-Fi join failed" + restored),
                ("an account iwd does not let in", wifi.Denied("the native Wi-Fi service denied permission"),
                 "psk", "synthetic password", "iwd denied this account permission to join a network")):
            with self.subTest(case), self.failing(error):
                for old in self.folder.glob("*.json"):
                    old.unlink()
                self.refused(pattern, "Cafe", security, password)
        with self.subTest("nothing connected before: no previous connection is named"):
            # a first join ended ", the network in use before is back" too (since v0.179)
            for old in self.folder.glob("*.json"):
                old.unlink()
            self.native.connected = "/"
            self.refused("the network did not accept the connection \\(check its password\\)", "Cafe", "psk", "another wrong one")

    def test_a_64_digit_key_is_refused_before_any_receipt_or_native_change(self):
        # it passed as WPA2's own key, and iwd, asked for a passphrase, turned it down as a wrong password
        for name, security in (("Cafe", "psk"), ("cafe", "psk")):
            with self.subTest(name=name), self.assertRaisesRegex(
                    wifi.Refused, "^iwd takes a passphrase of 8 to 63 characters, not a 64 digit key$") as failure:
                wifi_join.connect(self.native, self.folder, self.row(name, security)["id"], "0123456789abcdef" * 4)
            self.assertEqual(failure.exception.status, "failed")
        self.assertEqual((self.native.calls, self.native.asked, self.native.agents), ([], [], []))
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertEqual(self.native.connected, DEV + "/9")

    def test_a_network_that_left_while_recovery_waited_ends_the_wait(self):
        # the wait read the objects twice a turn: a network gone between the two raised, and the undo was not confirmed
        self.native.connected = "/"
        wifi_join.connect(self.native, self.folder, self.row("Cafe", "open")["id"], "")
        token, _ = self.receipt()
        actual, forgotten = self.native.call, []
        def leaving(path, interface, method, *args):
            value = actual(path, interface, method, *args)
            if method == "Forget":
                forgotten.append(path)
            elif method == "GetManagedObjects" and forgotten:
                # iwd still names the network on its station, and no longer lists it
                value[DEV][IWD + ".Station"].update(State="connected", ConnectedNetwork=DEV + "/1")
                del value[DEV + "/1"]
            return value
        with patch.object(self.native, "call", leaving):
            result = wifi_join.recover(self.native, self.folder, token, wifi_join.load(self.folder, token))
        self.assertEqual(result, {"status": "succeeded", "receipt": "the joined Wi-Fi profile was forgotten"})
        self.assertEqual(forgotten, ["/known/1"])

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

    def test_a_protected_hidden_join_never_keeps_an_open_network_or_unconfirmed_wpa3(self):
        radio = self.native.interface()["id"]
        self.native.hidden_type = "open"
        with self.assertRaisesRegex(wifi.Refused, "WPA3"):
            wifi_join.connect(self.native, self.folder, radio, "synthetic password", {"name": "Corp", "security": "wpa3"})
        self.assertEqual((self.native.calls, list(self.folder.iterdir())), ([], []))
        with self.assertRaisesRegex(wifi.Refused, "the network in use before is back"):
            wifi_join.connect(self.native, self.folder, radio, "synthetic password", {"name": "Corp", "security": "wpa2"})
        self.assertEqual(self.native.calls, ["ConnectHiddenNetwork", "Forget", "Connect"])
        self.assertEqual((self.native.connected, list(self.native.known)), (DEV + "/9", ["/known/home"]))

    def test_the_agent_answers_only_iwd_and_only_for_the_hidden_network_it_joins(self):
        radio = self.native.interface()["id"]
        self.native.hidden_type, self.native.hidden_password = "psk", "synthetic password"
        hidden = {"name": "Corp", "security": "wpa2"}
        for asked in ((DEV + "/2", self.native.owner), (DEV + "/" + b"Corp".hex() + "_psk", ":1.99")):
            self.native.ask = asked
            with self.subTest(asked=asked), self.assertRaisesRegex(wifi.Refused, "the network in use before is back"):
                wifi_join.connect(self.native, self.folder, radio, "synthetic password", hidden)
        del self.native.ask
        self.assertEqual(self.native.asked, [None, None])
        self.assertEqual(wifi_join.connect(self.native, self.folder, radio, "synthetic password", hidden)["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
