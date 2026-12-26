#!/usr/bin/env python3
"""Networks on wpa_supplicant: join, choose, forget, disconnect and undo, as a live session does them.

The client is the real one, on the stand-in service of wpa_ctrl_test. Every
request goes through the session's executor, as the provider's do.
"""
import io
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_profiles_test import wifi
sys.modules["wifi_profiles"] = wifi
import network
import wifi_join
import wifi_live
import wifi_session
import wpa_ctrl
from wpa_ctrl_test import KEYS, RAW, wired

GUEST = "synthetic guest key"
RESTORED = ", the network in use before is back"


class Clock:
    """wifi_live's clock: a wait passes without its time."""
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def station(case):
    """The stand-in service, not yet started, with wifi_live knowing its file and waiting on a clock.

    The service is one process (4242) that reads that file under a umask a test
    sets (service.umask): no real service of the machine is ever looked at.
    """
    service, clock = wired(case), Clock()
    service.umask = 0o077
    for stub in (patch.object(wifi_live, "time", clock),
                 patch.object(wifi_live, "services", lambda device: {str(service.config): [4242]}),
                 patch.object(wifi_live, "umask_of", lambda pid: service.umask)):
        stub.start()
        case.addCleanup(stub.stop)
    return service, clock


def session(case):
    """A live Wi-Fi session as the provider keeps one: the observer, and every call through the executor."""
    native = wifi.Profiles("wpa_cli", "wlan0")
    case.addCleanup(native.close)
    executor = wifi_session.Executor(native, wifi_session.Lifetime(native, "a" * 32))
    native.call = executor.call
    return native, executor


class Live(unittest.TestCase):
    """A station on its saved Home, Work saved too, the Cafe and the open Park around."""
    def setUp(self):
        self.service, self.clock = station(self)
        self.points = self.service.home()

    def open(self):
        """The service starts on its file as the test arranged it, and a session opens."""
        self.service.start()
        self.native, self.executor = session(self)

    def ask(self, action, target=None, **more):
        return self.executor.dispatch({"manager": "wpa_cli", "device": "wlan0", "action": action, "target": target, **more},
                                      lambda: False)

    def refused(self, receipt, action, target=None, **more):
        with self.assertRaises(wifi.Refused) as error:
            self.ask(action, target, **more)
        self.assertEqual(str(error.exception), receipt)
        return error.exception

    def around(self, point):
        """The row of one access point, by its scan result."""
        address = self.service.points[point]["bssid"].upper()
        return next(r for r in self.ask("around") if r.get("native") == address)

    def saved(self, name):
        return next(r for r in self.ask("list") if r["name"] == name)["id"]

    def join(self, name="Cafe", key=None):
        return self.ask("join", self.around(self.points[name])["id"], password=KEYS[name] if key is None else key)

    def record(self, undo):
        text = (wifi_join.receipts() / (undo.removeprefix("wifi-join:") + ".json")).read_text()
        return json.loads(text), text

    def since(self):
        """-> the service's changes from now on."""
        start = len(self.service.commands)
        return lambda: self.service.changes(start)

    def ordered(self, log, *items):
        places = [log.index(item) for item in items]
        self.assertEqual(places, sorted(places), log)

    def station(self):
        """(connected block, its access point, each block's enabled flag)."""
        return self.service.current, self.service.at, [not b["disabled"] for b in self.service.blocks.values()]


class Joins(Live):
    def test_a_join_is_saved_and_leaves_the_other_networks_enabled(self):
        self.open()
        result = self.join()
        self.assertEqual((result["status"], result["receipt"]), ("succeeded", "selected Wi-Fi network connected and saved"))
        self.assertRegex(result["undo"], r"^wifi-join:[0-9a-f]{32}$")
        changes = self.service.changes()
        marker = next(c for c in changes if c.startswith('SET_NETWORK 2 id_str "'))
        self.assertRegex(marker, r'^SET_NETWORK 2 id_str "[0-9a-f]{32}"$')
        self.assertEqual(changes[0], "ADD_NETWORK")
        self.assertEqual(sorted(changes[1:9]), sorted([
            "SET_NETWORK 2 ssid " + b"Cafe".hex(), marker, "SET_NETWORK 2 scan_ssid 0", "SET_NETWORK 2 bssid 02:00:00:00:00:02",
            "SET_NETWORK 2 proto RSN", "SET_NETWORK 2 key_mgmt WPA-PSK", "SET_NETWORK 2 ieee80211w 1", "SET_NETWORK 2 psk"]))
        # The marker goes before the block is chosen; the access point is let go once it is
        # the one associated; the file is written last, with all of it.
        self.ordered(changes, marker, "SET_NETWORK 2 id_str NULL", "SELECT_NETWORK 2", "SET_NETWORK 2 bssid any", "SAVE_CONFIG")
        for after in ("SET_NETWORK 2 priority 1", "ENABLE_NETWORK 0", "ENABLE_NETWORK 1"):
            self.ordered(changes, "SELECT_NETWORK 2", after, "SAVE_CONFIG")
        self.assertEqual((len(changes), changes[-1]), (16, "SAVE_CONFIG"))
        log = self.service.commands
        self.assertIn("BSS CURRENT MASK=1", log[log.index("SELECT_NETWORK 2"):log.index("SET_NETWORK 2 bssid any")],
                      "the access point is read back before it is let go")
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]))
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Cafe"])
        cafe = self.service.file[2]
        self.assertEqual({k: cafe[k] for k in ("bssid", "id_str", "priority", "disabled", "scan_ssid", "key_mgmt", "proto", "ieee80211w")},
                         {"bssid": None, "id_str": None, "priority": 1, "disabled": 0, "scan_ssid": 0,
                          "key_mgmt": "WPA-PSK", "proto": "RSN", "ieee80211w": 1})
        self.assertEqual([(b["priority"], b["disabled"]) for b in self.service.file[:2]], [(0, 0), (0, 0)])
        self.assertEqual([(r["name"], r["connected"]) for r in self.ask("list")], [("Home", False), ("Work", False), ("Cafe", True)])

    def test_the_key_goes_to_the_service_once_and_into_no_receipt(self):
        self.open()
        record, text = self.record(self.join()["undo"])
        self.assertEqual(self.service.blocks[2]["key"], KEYS["Cafe"])
        self.assertEqual(self.service.commands.count("SET_NETWORK 2 psk"), 1)
        self.assertFalse([c for c in self.service.commands if KEYS["Cafe"] in c])
        self.assertFalse([c for c in self.service.commands if c.startswith("GET_NETWORK") and not c.endswith((" id_str", " priority"))])
        self.assertNotIn(KEYS["Cafe"], text)
        self.assertEqual((record["manager"], record["phase"], record["kept"], record["security"]), ("wpa_cli", "ready", True, "wpa2"))
        for path in wifi_join.receipts().iterdir():
            self.assertNotIn(KEYS["Cafe"], path.read_text())
            self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")

    def test_the_joined_network_holds_through_a_scan_and_then_roams(self):
        near = self.service.point(b"Cafe", key=KEYS["Cafe"], level=-35)   # the same network, a stronger access point
        self.open()
        self.join()
        self.assertEqual(self.station()[:2], (2, self.points["Cafe"]), "the access point chosen, not the stronger one")
        self.service.scan()   # Home is stronger than either, and enabled
        self.assertEqual(self.service.current, 2)
        self.service.leave(self.points["Cafe"])   # the router is replaced
        self.service.scan()
        self.assertEqual(self.station()[:2], (2, near))

    def test_a_wrong_password_is_told_at_once_and_the_previous_connection_restored(self):
        self.open()
        error = self.refused("the network did not accept the connection (check its password)" + RESTORED,
                             "join", self.around(self.points["Cafe"])["id"], password="not the cafe's key")
        self.assertEqual(error.status, "failed")
        self.assertLess(self.clock.now, 1, "a connection the network turned down is not waited out")
        self.assertEqual(self.service.names(), ["Home", "Work"])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))
        self.assertEqual(self.service.changes()[-3:], ["REMOVE_NETWORK 2", "SELECT_NETWORK 0", "ENABLE_NETWORK 1"])
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work"]))
        records = [json.loads(p.read_text()) for p in wifi_join.receipts().glob("*.json") if p.stem != "wpa-file"]
        self.assertEqual([r["phase"] for r in records], ["recovered"])
        self.assertEqual(self.join()["receipt"], wifi_live.KEPT, "and the right one is taken next")

    def test_a_wrong_password_with_nothing_connected_before_names_no_previous_connection(self):
        # a first join: it ended "; the previous connection was restored" (since v0.179) where there was none
        self.open()
        self.ask("disconnect", self.saved("Home"))
        self.refused("the network did not accept the connection (check its password)",
                     "join", self.around(self.points["Cafe"])["id"], password="not the cafe's key")
        self.assertEqual((self.service.state, self.service.current, self.service.names()), ("DISCONNECTED", None, ["Home", "Work"]))
        self.assertEqual(self.join()["receipt"], wifi_live.KEPT, "and the right one is taken next")

    def test_another_access_point_of_the_same_name_is_not_the_one_joined(self):
        other = self.service.point(b"Cafe", key=KEYS["Cafe"], level=-35)
        self.open()
        row = self.around(self.points["Cafe"])
        self.service.force = other   # the service takes the block to the other one all the same
        self.refused("the Wi-Fi join failed" + RESTORED, "join", row["id"], password=KEYS["Cafe"])
        self.assertFalse([c for c in self.service.changes() if c in ("SET_NETWORK 2 bssid any", "SAVE_CONFIG")])
        self.assertEqual(self.service.names(), ["Home", "Work"])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))

    def test_a_hidden_network_is_asked_for_by_its_name(self):
        attic = self.service.point(b"Attic", key="synthetic attic key", level=-40, hidden=True)
        self.open()
        listed = self.around(attic)
        self.assertEqual((listed["name"], listed["mutable"]), ("", False), "in the results without its name: no row to join")
        radio = self.ask("interface")
        self.assertEqual((radio["kind"], radio["mutable"]), ("interface", True))
        result = self.ask("hidden", radio["id"], password="synthetic attic key", network={"name": "Attic", "security": "wpa2"})
        self.assertEqual(result["receipt"], wifi_live.KEPT)
        changes = self.service.changes()
        self.assertIn("SET_NETWORK 2 scan_ssid 1", changes)
        self.assertFalse([c for c in changes if c.startswith("SET_NETWORK 2 bssid")], "no access point to hold or let go")
        self.assertEqual(self.station(), (2, attic, [True, True, True]))
        self.assertEqual((self.service.file[2]["scan_ssid"], self.service.file[2]["ssid"]), (1, b"Attic"))
        for network in ({"name": "Attic"}, {"name": "Attic", "security": "auto"}, {"name": "x" * 33, "security": "wpa2"}):
            with self.subTest(network=network), self.assertRaises(wifi.Refused):
                self.ask("hidden", self.ask("interface")["id"], password="synthetic attic key", network=network)
        self.assertEqual(self.service.changes(), changes)

    def test_wpa3_is_joined_with_sae_and_with_nothing_less(self):
        vault = self.service.point(b"Vault", "wpa3", key="synthetic vault key", level=-40)
        both = self.service.point(b"Both", "mixed", key="synthetic both key", level=-42)
        lab = self.service.point(b"Lab", "wpa2", key="synthetic lab key", level=-44)
        self.open()
        self.assertEqual([(r["security"], r["security_modes"]) for r in map(self.around, (vault, both, lab))],
                         [("wpa3", ["wpa3"]), ("wpa3", ["wpa2", "wpa3"]), ("wpa2", ["wpa2"])])
        self.assertEqual(self.ask("join", self.around(vault)["id"], password="synthetic vault key")["receipt"], wifi_live.KEPT)
        changes = self.service.changes()
        self.assertLessEqual({"SET_NETWORK 2 key_mgmt SAE", "SET_NETWORK 2 ieee80211w 2", "SET_NETWORK 2 proto RSN",
                              "SET_NETWORK 2 sae_password"}, set(changes))
        self.assertNotIn("SET_NETWORK 2 psk", changes)
        fresh = self.since()
        self.ask("join", self.around(both)["id"], password="synthetic both key")
        self.assertIn("SET_NETWORK 3 key_mgmt SAE", fresh(), "a network that takes both is joined with the stronger")
        self.assertEqual((self.service.current, [b["priority"] for b in self.service.file]), (3, [0, 0, 1, 2]))
        # A hidden network said to be WPA3 that offers WPA2 alone is never joined with less.
        fresh, started = self.since(), self.clock.now
        self.refused("the Wi-Fi join failed" + RESTORED, "hidden", self.ask("interface")["id"], password="synthetic lab key",
                     network={"name": "Lab", "security": "wpa3"})
        self.assertIn("SET_NETWORK 4 key_mgmt SAE", fresh())
        self.assertGreaterEqual(self.clock.now - started, 25, "it had its time to connect")
        self.assertEqual((self.service.names(), self.service.current), (["Home", "Work", "Vault", "Both"], 3))
        # And an association the service makes all the same is read back and refused.
        self.service.force = lab
        self.refused("the Wi-Fi join failed" + RESTORED, "hidden", self.ask("interface")["id"], password="synthetic lab key",
                     network={"name": "Lab", "security": "wpa3"})
        self.assertEqual(self.station(), (3, both, [True, True, True, True]))
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Vault", "Both"])

    def test_a_network_that_takes_the_key_with_sha256_alone_is_joined(self):
        # December review, lib-network-2: the block named WPA-PSK alone, which such an access point does not take.
        strict = self.service.point(b"Strict", "wpa2-sha256", key="synthetic strict key", level=-40)
        self.open()
        row = self.around(strict)
        self.assertEqual((row["security"], row["key_management"], row["mutable"]), ("wpa2", ["wpa-psk-sha256"], True))
        self.assertEqual(self.ask("join", row["id"], password="synthetic strict key")["status"], "succeeded")
        changes = self.service.changes()
        self.assertIn("SET_NETWORK 2 key_mgmt WPA-PSK WPA-PSK-SHA256", changes)
        self.assertEqual(changes.count("SET_NETWORK 2 psk"), 1)
        self.assertEqual((self.service.current, self.service.at), (2, strict))
        self.assertEqual(self.service.file[2]["key_mgmt"], "WPA-PSK WPA-PSK-SHA256")
        # a block of WPA-PSK alone is not one this access point takes
        self.assertEqual(self.service.reach({"ssid": b"Strict", "key_mgmt": "WPA-PSK", "scan_ssid": 0, "bssid": None,
                                             "key": "synthetic strict key"}), (None, False))
        # the Cafe, which takes the plain way, is still written WPA-PSK alone
        fresh = self.since()
        self.join()
        self.assertIn("SET_NETWORK 3 key_mgmt WPA-PSK", fresh())

    def test_a_64_digit_key_is_the_key_itself_and_a_bad_one_reaches_no_service(self):
        self.open()
        cafe = self.around(self.points["Cafe"])["id"]
        for n, bad in enumerate(("short", "x" * 64, "line\nbreak", "caf\u00e9 caf\u00e9", "", "x" * 1025, 7)):
            with self.subTest(credential=n), self.assertRaises(wifi.Refused):
                self.ask("join", cafe, password=bad)
        self.assertEqual(self.service.changes(), [])
        self.assertEqual(list(wifi_join.receipts().glob("*.json")), [])
        self.assertEqual(self.ask("join", cafe, password=RAW.upper())["receipt"], wifi_live.KEPT)
        self.assertEqual(self.service.blocks[2]["key"], bytes.fromhex(RAW), "written unquoted: the key, not a passphrase")
        self.assertEqual(self.station()[:2], (2, self.points["Cafe"]))

    def test_an_open_network_takes_no_key(self):
        self.open()
        park = self.around(self.points["Park"])["id"]
        self.refused("an open network takes no password", "join", park, password="anything at all")
        self.assertEqual(self.service.changes(), [])
        self.assertEqual(self.ask("join", park, password="")["receipt"], wifi_live.KEPT)
        changes = self.service.changes()
        self.assertIn("SET_NETWORK 2 key_mgmt NONE", changes)
        self.assertFalse([c for c in changes if c.split(" ")[2:3] in (["psk"], ["sae_password"], ["proto"], ["ieee80211w"])])
        self.assertEqual(self.station()[:2], (2, self.points["Park"]))

    def test_the_first_network_of_a_station_with_none_saved(self):
        self.service.file.clear()
        self.open()
        self.assertEqual((self.service.state, self.ask("list")), ("INACTIVE", []))
        result = self.join()
        self.assertEqual(result["receipt"], wifi_live.KEPT)
        self.assertFalse([c for c in self.service.changes() if " priority " in c or c.startswith("ENABLE_NETWORK")])
        self.assertEqual(self.service.names(self.service.file), ["Cafe"])
        self.assertEqual(self.ask("restore", result["undo"]), {"status": "succeeded", "receipt": "the joined Wi-Fi network was removed"})
        self.assertEqual((self.service.names(), self.service.file, self.service.current), ([], [], None))

    def test_a_file_that_takes_no_changes_keeps_the_join_until_the_service_restarts(self):
        self.open()
        self.service.update_config = 0
        result = self.join()
        self.assertEqual(result["receipt"], "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
                                            "as its file takes no changes")
        changes = self.service.changes()
        self.assertFalse([c for c in changes if c in ("SAVE_CONFIG", "RECONFIGURE", "SET_NETWORK 2 id_str NULL")])
        self.assertRegex(self.service.blocks[2]["id_str"], r"^[0-9a-f]{32}$")   # how its undo still knows the block
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]))
        self.assertEqual((self.service.blocks[2]["priority"], self.service.blocks[2]["bssid"]), (1, None))
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work"]))
        self.assertFalse(self.record(result["undo"])[0].get("kept"))
        fresh = self.since()
        self.assertEqual(self.ask("restore", result["undo"])["receipt"], "previous Wi-Fi network is active; the joined network was removed")
        self.assertEqual(fresh(), ["REMOVE_NETWORK 2", "SELECT_NETWORK 0", "ENABLE_NETWORK 1"])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))

    def test_a_file_that_cannot_be_looked_at_is_not_read_again_and_says_so(self):
        # its folder lets in no account but its owner: the service is reached by its socket, its file is not seen
        self.open()
        stat_of = os.stat
        def hidden(path, *args, **kwargs):
            if str(path) == str(self.service.config):
                raise PermissionError(13, "Permission denied")
            return stat_of(path, *args, **kwargs)
        with patch.object(os, "stat", hidden):
            result = self.join()
            self.assertEqual(result["receipt"], "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
                                                "as its file cannot be looked at")
            self.assertEqual(self.ask("forget", self.saved("Work")),
                             {"status": "succeeded", "receipt": "selected Wi-Fi profile removed until wpa_supplicant restarts, "
                                                                "as its file cannot be looked at"})
        changes = self.service.changes()
        self.assertFalse([c for c in changes if c in ("SAVE_CONFIG", "RECONFIGURE")])
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work"]))

    def test_a_join_never_reads_a_file_changed_outside_again_and_is_not_saved_over_it(self):
        self.open()
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))
        result = self.join()
        self.assertEqual(result["receipt"], "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
                                            "as its file was changed outside")
        changes = self.service.changes()
        self.assertFalse([c for c in changes if c in ("SAVE_CONFIG", "RECONFIGURE")])
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Guest"], "the edit stands")
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]))
        self.assertFalse(self.record(result["undo"])[0].get("kept"))

    def test_a_join_that_fails_ends_no_link_and_drops_no_block_the_file_does_not_hold(self):
        # the join read a changed file again before its receipt: the unsaved block and the link went, even on a wrong key
        self.open()
        self.service.update_config = 0
        self.ask("join", self.around(self.points["Park"])["id"], password="")
        self.service.update_config = 1
        self.service.edit(lambda: None)
        fresh = self.since()
        self.refused("the network did not accept the connection (check its password)" + RESTORED,
                     "join", self.around(self.points["Cafe"])["id"], password="not the cafe's key")
        self.assertNotIn("RECONFIGURE", fresh())
        self.assertEqual(self.service.names(), ["Home", "Work", "Park"])
        self.assertEqual(self.station()[:2], (2, self.points["Park"]))
        self.assertEqual(self.service.saves, 0)

    def test_a_join_is_not_saved_over_a_file_changed_while_it_connected(self):
        # the file was looked at once, before the join; the save came up to 25 s later and wrote the service's
        # memory over whatever its admin had put in the file meanwhile
        self.open()
        connected = wifi_live.wait_connected
        def meanwhile(*args, **kwargs):
            self.service.edit(lambda: self.service.known(b"Guest", GUEST))
            return connected(*args, **kwargs)
        with patch.object(wifi_live, "wait_connected", meanwhile):
            result = self.join()
        self.assertEqual(result["receipt"], "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
                                            "as its file was changed outside")
        self.assertNotIn("SAVE_CONFIG", self.service.changes())
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Guest"], "the edit stands, not written over")
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]))
        self.assertFalse(self.record(result["undo"])[0].get("kept"))
        self.assertEqual(self.ask("restore", result["undo"])["receipt"], "previous Wi-Fi network is active; the joined network was removed")

    def test_the_service_says_itself_whether_its_file_takes_changes(self):
        self.open()
        before = sorted(os.listdir(self.service.folder))
        self.assertIs(wifi_live.takes_changes("wlan0"), True)
        self.service.update_config = 0
        self.assertIs(wifi_live.takes_changes("wlan0"), False)
        self.assertIsNone(wifi_live.takes_changes("wlan9"), "no service answers for it: not known")
        self.assertEqual(sorted(os.listdir(self.service.folder)), before, "the question leaves no socket of its own behind")

    def test_a_file_the_service_cannot_read_again_is_not_written(self):
        self.open()
        self.service.edit(lambda: None)
        self.service.broken = True
        result = self.join()
        self.assertIn("until it restarts", result["receipt"])
        changes = self.service.changes()
        self.assertEqual(("RECONFIGURE" in changes, "SAVE_CONFIG" in changes, self.service.saves), (False, False, 0))
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]))

    def test_a_block_that_is_not_this_joins_is_never_chosen(self):
        self.open()
        # Another client's block takes the new id: it has another marker.
        self.service.tamper = lambda field, block: block.update(id_str="f" * 32) if field == "id_str" and block["id_str"] else None
        with self.assertRaises(wifi.Refused) as error:
            self.join()
        self.assertRegex(str(error.exception), r"^the Wi-Fi join was not confirmed; inspect recovery receipt wifi-join:[0-9a-f]{32} before retrying$")
        self.assertEqual(error.exception.status, "unconfirmed")
        changes = self.service.changes()
        self.assertFalse([c for c in changes if c.split(" ")[0] in ("SELECT_NETWORK", "REMOVE_NETWORK", "ENABLE_NETWORK", "SAVE_CONFIG")])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True, False]))

    def test_a_station_still_connecting_is_not_joined(self):
        self.open()
        row = self.around(self.points["Cafe"])
        self.service.state = "ASSOCIATING"
        self.refused("the native Wi-Fi connection is still changing; refresh the networks", "join", row["id"], password=KEYS["Cafe"])
        self.assertEqual(self.service.changes(), [])
        self.assertEqual(list(wifi_join.receipts().glob("*.json")), [])


class Undo(Live):
    def setUp(self):
        super().setUp()
        self.open()
        self.undo = self.join()["undo"]
        self.changes = self.since()

    def test_undo_takes_the_join_out_of_the_service_and_its_file(self):
        self.assertEqual(self.ask("show-recovery", self.undo), {"id": self.undo, "phase": "ready", "device": "wlan0"})
        self.assertEqual(self.ask("restore", self.undo),
                         {"status": "succeeded", "receipt": "previous Wi-Fi network is active; the joined network was removed"})
        self.assertEqual(self.changes(), ["REMOVE_NETWORK 2", "SAVE_CONFIG", "SELECT_NETWORK 0", "ENABLE_NETWORK 1"])
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work"])
        self.assertEqual([b["disabled"] for b in self.service.file], [0, 0])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))
        self.assertEqual(self.ask("restore", self.undo), {"status": "succeeded", "receipt": "this Wi-Fi recovery was already completed"})
        self.assertEqual(self.changes()[4:], [])

    def test_undo_after_the_person_disconnected_does_not_reconnect(self):
        self.ask("disconnect", self.saved("Cafe"))
        self.assertEqual(self.ask("restore", self.undo), {"status": "succeeded", "receipt": "the joined Wi-Fi network was removed"})
        self.assertEqual(self.changes(), ["DISCONNECT", "REMOVE_NETWORK 2", "SAVE_CONFIG"])
        self.assertEqual((self.service.state, self.service.current, self.service.names()), ("DISCONNECTED", None, ["Home", "Work"]))

    def test_undo_after_the_service_restarted_changes_nothing(self):
        self.service.restart()
        deadline = time.monotonic() + 3
        while self.native.observer.alive and time.monotonic() < deadline:
            time.sleep(.01)
        with self.assertRaises(wifi_session.SessionEnded):
            self.ask("restore", self.undo)
        # The provider's next session, on the service that came back.
        self.native, self.executor = session(self)
        self.refused("the native Wi-Fi interface changed; recovery needs a current selection", "restore", self.undo)
        self.assertEqual(self.changes(), [])
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]), "saved: it came back with the service")
        self.assertEqual(self.record(self.undo)[0]["phase"], "ready")

    def test_a_network_another_client_chose_is_left_connected(self):
        self.service.other("SELECT_NETWORK 1")
        error = self.refused("another native network is now active; recovery left it unchanged", "restore", self.undo)
        self.assertEqual((error.status, self.changes()), ("unconfirmed", []))
        self.assertEqual(self.station(), (1, self.points["Work"], [False, True, False]))

    def test_an_ignored_removal_is_not_reported_as_undone(self):
        self.service.ignore_remove = True
        error = self.refused("the joined Wi-Fi network's removal was not confirmed", "restore", self.undo)
        self.assertEqual((error.status, self.record(self.undo)[0]["phase"]), ("unconfirmed", "ready"))
        self.assertNotIn("SAVE_CONFIG", self.changes())

    def test_undo_after_the_file_changed_outside_leaves_the_file_alone(self):
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))
        error = self.refused("the joined Wi-Fi network was removed until wpa_supplicant restarts; forget it from the networks "
                             "to take it out of its file", "restore", self.undo)
        self.assertEqual((error.status, self.changes()), ("unconfirmed", ["REMOVE_NETWORK 2"]))
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Cafe", "Guest"])

    def test_a_join_forgotten_since_is_no_longer_this_joins_to_undo(self):
        self.ask("forget", self.saved("Cafe"))
        fresh = self.since()
        self.refused("the joined Wi-Fi network is no longer known as this join's; forget it from the networks", "restore", self.undo)
        self.assertEqual(fresh(), [])
        # Joined again, the new block has the old one's number and name: still not the first join's.
        self.join()
        self.assertEqual(sorted(self.service.blocks), [0, 1, 2])
        fresh = self.since()
        self.refused("another native network is now active; recovery left it unchanged", "restore", self.undo)
        self.ask("disconnect", self.saved("Cafe"))
        self.refused("the joined Wi-Fi network is no longer known as this join's; forget it from the networks", "restore", self.undo)
        self.assertEqual((fresh(), self.service.names()), (["DISCONNECT"], ["Home", "Work", "Cafe"]))

    def test_a_receipt_of_one_manager_never_recovers_on_another(self):
        message = {"manager": "nmcli", "device": "wlan0", "action": "restore", "target": self.undo}
        with patch.object(self.native, "manager", "nmcli"), self.assertRaisesRegex(wifi.Refused, "belongs to another network manager"):
            self.executor.dispatch(message, lambda: False)
        self.assertEqual((self.changes(), self.record(self.undo)[0]["phase"]), ([], "ready"))
        # And NetworkManager's or iwd's receipt is not this service's to undo.
        for n, record in enumerate(({"version": 1, "phase": "ready"}, {"version": 1, "phase": "ready", "manager": "iwctl"})):
            network.save(wifi_join.receipts(), str(n) * 32, record)
            error = self.refused("this Wi-Fi recovery receipt belongs to another network manager", "restore", "wifi-join:" + str(n) * 32)
            self.assertEqual(error.status, "unconfirmed")
        self.assertEqual((self.changes(), self.station()), ([], (2, self.points["Cafe"], [True, True, True])))


class DisabledBefore(Live):
    def test_a_block_another_client_enabled_after_the_join_stays_enabled(self):
        self.service.file[1]["disabled"] = 1
        self.open()
        undo = self.join()["undo"]
        self.assertNotIn("ENABLE_NETWORK 1", self.service.changes(), "a network disabled before the join stays so")
        self.assertEqual([b["disabled"] for b in self.service.file], [0, 1, 0])
        self.service.other("ENABLE_NETWORK 1")
        fresh = self.since()
        error = self.refused("native Wi-Fi networks changed since the join; their settings were preserved", "restore", undo)
        self.assertEqual((error.status, fresh()), ("unconfirmed", ["REMOVE_NETWORK 2", "SAVE_CONFIG"]))
        self.assertEqual((self.service.names(), [b["disabled"] for b in self.service.blocks.values()]), (["Home", "Work"], [0, 0]))


class Around(Live):
    def test_a_scan_still_running_is_said_and_its_results_are_in_a_later_read(self):
        for name in ("Work", "Cafe", "Park"):
            self.service.leave(self.points[name])   # nothing around but the network in use
        self.service.hold_scans = True
        self.open()
        names, clock = (lambda rows: [r.get("name", r.get("kind")) for r in rows]), Clock()
        with patch.object(wifi, "time", clock):
            self.assertEqual(names(self.ask("around")), ["Home", "looking"])
            self.assertGreaterEqual(clock.now, 2, "a session's first read gives its scan a moment")
            self.service.found()
            self.native.bus.events.settle()
            self.assertEqual(names(self.ask("around")), ["Home"], "over, with nothing new")
            self.service.point(b"Cafe", key=KEYS["Cafe"])
            self.native.bus.events.settle()
            self.assertEqual(names(self.ask("around")), ["Home", "Cafe"])
            self.assertEqual(self.service.commands.count("SCAN"), 1, "one scan for the reads of half a minute")
            clock.now += 31
            self.ask("around")
        self.assertEqual((self.service.commands.count("SCAN"), self.service.changes()), (2, []))


class Saved(Live):
    def test_a_saved_network_chosen_holds_through_a_scan_and_is_saved(self):
        self.open()
        self.assertEqual([(r["name"], r["connected"], r["mutable"]) for r in self.ask("list")],
                         [("Home", True, True), ("Work", False, True)])
        self.assertEqual(self.ask("connect", self.saved("Work")), {"status": "succeeded", "receipt": "connected"})
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 1", "SET_NETWORK 1 priority 1", "ENABLE_NETWORK 0", "SAVE_CONFIG"])
        self.assertEqual([(b["priority"], b["disabled"]) for b in self.service.file], [(0, 0), (1, 0)])
        self.service.scan()   # the stronger Home is in reach and enabled
        self.assertEqual(self.station(), (1, self.points["Work"], [True, True]))
        # Back to Home: above Work now.
        self.ask("connect", self.saved("Home"))
        self.assertEqual([b["priority"] for b in self.service.file], [2, 1])
        self.service.scan()
        self.assertEqual(self.service.current, 0)
        # Chosen again, already above the others: nothing to write.
        fresh = self.since()
        self.ask("connect", self.saved("Home"))
        self.assertEqual(fresh(), ["SELECT_NETWORK 0", "ENABLE_NETWORK 1"])

    def test_a_saved_block_tells_its_way_in_and_no_other_field_is_read(self):
        for name, way in (("Park", "NONE"), ("Lab", "SAE"), ("Corp", "WPA-EAP"), ("Plain", "WPA-PSK IEEE8021X"), ("Odd", "OWE")):
            self.service.known(name.encode(), None if way == "NONE" else "synthetic key of " + name, key_mgmt=way)
        self.open()
        self.assertEqual({r["name"]: r["modes"] for r in self.ask("list")},
                         {"Home": ["wpa2"], "Work": ["wpa2"], "Park": ["open"], "Lab": ["wpa3"], "Corp": ["enterprise"],
                          "Plain": ["wpa2", "enterprise"], "Odd": None})
        self.assertEqual({c.split()[2] for c in self.service.commands if c.startswith("GET_NETWORK")}, {"key_mgmt"})

    def test_a_saved_network_that_does_not_connect_leaves_the_previous_one_connected(self):
        self.service.known(b"Away", "synthetic away key")       # no access point in reach
        self.service.known(b"Cafe", "the cafe's key last year")   # the network turns its key down
        self.open()
        self.refused("the selected network did not connect (out of reach?)" + RESTORED, "connect", self.saved("Away"))
        self.assertGreaterEqual(self.clock.now, 25, "it had its time to connect")
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 2", "SELECT_NETWORK 0", "ENABLE_NETWORK 1", "ENABLE_NETWORK 2",
                                                  "ENABLE_NETWORK 3"])
        fresh, started = self.since(), self.clock.now
        self.refused("the network did not accept its saved key" + RESTORED, "connect", self.saved("Cafe"))
        self.assertLess(self.clock.now - started, 1)
        self.assertEqual(fresh()[0], "SELECT_NETWORK 3")
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True, True, True]))
        self.assertEqual([b["priority"] for b in self.service.blocks.values()], [0, 0, 0, 0], "no rank for a network that did not connect")
        self.assertEqual((self.service.saves, "SAVE_CONFIG" in self.service.changes()), (0, False))

    def test_a_saved_network_that_does_not_connect_with_nothing_connected_before_names_no_previous_connection(self):
        self.service.known(b"Cafe", "the cafe's key last year")
        self.open()
        self.ask("disconnect", self.saved("Home"))
        self.refused("the network did not accept its saved key", "connect", self.saved("Cafe"))
        self.assertEqual((self.service.state, self.service.current), ("DISCONNECTED", None))

    def test_choosing_never_reads_again_or_writes_a_file_changed_outside(self):
        self.open()
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))
        self.ask("connect", self.saved("Work"))
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 1", "SET_NETWORK 1 priority 1", "ENABLE_NETWORK 0"])
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work", "Guest"]))

    def test_a_forgotten_network_is_taken_out_of_the_file(self):
        self.open()
        self.assertEqual(self.ask("forget", self.saved("Work")), {"status": "succeeded", "receipt": "network forgotten"})
        self.assertEqual(self.service.changes(), ["REMOVE_NETWORK 1", "SAVE_CONFIG"])
        self.assertEqual((self.service.names(self.service.file), [r["name"] for r in self.ask("list")]), (["Home"], ["Home"]))
        self.assertEqual(self.service.current, 0)
        # The connected one goes with its connection.
        self.ask("forget", self.saved("Home"))
        self.assertEqual((self.service.file, self.service.current, self.ask("list")), ([], None, []))

    def test_forgetting_after_the_file_changed_reads_it_again_and_checks_the_block(self):
        self.open()
        held = self.saved("Work")
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))   # after the others: each keeps its number
        self.assertEqual(self.ask("forget", held)["receipt"], "network forgotten")
        self.assertEqual(self.service.changes(), ["RECONFIGURE", "REMOVE_NETWORK 1", "SAVE_CONFIG"])
        self.assertEqual(self.service.names(self.service.file), ["Home", "Guest"])

    def test_a_number_that_names_another_network_after_the_file_was_read_again_is_not_removed(self):
        self.open()
        for change in (lambda: self.service.known(b"Guest", GUEST, at=0),   # before the others: each has a new number
                       lambda: self.service.file.pop()):                    # Work is gone from the file
            with self.subTest(names=self.service.names()):
                held, before, fresh = self.saved("Work"), self.service.names(), self.since()
                self.service.edit(change)
                self.refused("the saved networks changed when their file was read again; refresh the networks", "forget", held)
                self.assertEqual(fresh(), ["RECONFIGURE"])
                self.assertEqual(self.service.names(), self.service.names(self.service.file))
                self.assertNotEqual(self.service.names(), before, "the edit applied")
        self.assertEqual(self.service.saves, 0)

    def test_disconnecting_leaves_every_network_saved(self):
        self.open()
        self.refused("that network is not connected -- reopen wi-fi", "disconnect", self.saved("Work"))
        self.assertEqual(self.ask("disconnect", self.saved("Home")), {"status": "succeeded", "receipt": "disconnected"})
        self.assertEqual(self.service.changes(), ["DISCONNECT"])
        self.assertEqual((self.service.state, self.service.names(), self.service.saves), ("DISCONNECTED", ["Home", "Work"], 0))
        self.assertEqual([r["connected"] for r in self.ask("list")], [False, False])
        self.ask("connect", self.saved("Home"))
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))

    def test_where_the_file_takes_no_changes_the_receipt_says_what_returns(self):
        self.open()
        self.service.update_config = 0
        self.assertEqual(self.ask("connect", self.saved("Work"))["receipt"], "connected")
        self.assertEqual(self.ask("forget", self.saved("Home"))["receipt"],
                         "selected Wi-Fi profile removed until wpa_supplicant restarts, as its file takes no changes")
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 1", "SET_NETWORK 1 priority 1", "ENABLE_NETWORK 0", "REMOVE_NETWORK 0"])
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work"]))

    def test_without_a_live_session_the_saved_networks_are_read_only(self):
        self.service.start()
        native = wifi.Profiles("wpa_cli", "wlan0")
        self.addCleanup(native.close)
        rows = native.snapshot()
        self.assertEqual([(r["name"], r["connected"], r["mutable"]) for r in rows], [("Home", True, False), ("Work", False, False)])
        self.assertFalse(any(r["mutable"] for r in native.around()))
        for action in ("connect", "forget", "disconnect"):
            with self.subTest(action=action), self.assertRaisesRegex(wifi.Refused, "refresh the networks in a live Wi-Fi session"):
                native.act(action, rows[0]["id"])
        self.assertEqual(self.service.changes(), [])
        self.assertFalse([c for c in self.service.commands if c in ("ATTACH", "SCAN")], "one read listens to nothing and asks no scan")

    def test_the_command_reads_once_and_leaves_nothing_behind(self):
        self.service.start()
        out = io.StringIO()
        with patch.object(sys, "argv", ["wifi_profiles.py", "wpa_cli", "wlan0", "list"]), \
                patch.dict(os.environ, {"SPARK_SHELL_WIFI_SESSION": ""}), patch("sys.stdout", out):
            self.assertEqual(wifi.main(), 0)
        self.assertEqual([(r["name"], r["security"], r["connected"]) for r in json.loads(out.getvalue())],
                         [("Home", "native profile", True), ("Work", "native profile", False)])
        self.assertNotIn(KEYS["Home"], out.getvalue())
        self.assertEqual([p.name for p in self.service.folder.iterdir() if p.name.startswith("spark-shell-wpa-")], [])
        self.assertEqual(self.service.changes(), [])


class Stopped(Live):
    """A request cancelled, out of time or killed: what it changed is put back, and its half is never written."""
    def when(self, command, then):
        """THEN runs once the service has answered COMMAND."""
        answer = self.service.answer
        def answered(data):
            reply = answer(data)
            if data.startswith(command.encode()):
                then()
            return reply
        self.service.answer = answered

    def cancelled(self, stop, action, target, **more):
        """The request's ending, cancelled as a closed dialog cancels it once STOP holds a word."""
        with self.assertRaises(wifi_session.SessionEnded) as error:
            self.executor.dispatch({"manager": "wpa_cli", "device": "wlan0", "action": action, "target": target, **more},
                                   lambda: bool(stop))
        return str(error.exception)

    def receipts(self):
        return [json.loads(p.read_text()) for p in sorted(wifi_join.receipts().glob("*.json")) if len(p.stem) == 32]

    def test_a_choice_cancelled_puts_the_other_networks_back_at_once(self):
        # Choosing a block disables every other. The first code enabled them again only when the network refused:
        # a dialog closed while it connected left them disabled, and the next save wrote that into the file.
        self.open()
        stop, started = [], self.clock.now
        self.when("SELECT_NETWORK 1", lambda: stop.append(1))
        self.assertEqual(self.cancelled(stop, "connect", self.saved("Work")), "the Wi-Fi request was cancelled; refresh its observed state")
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 1", "SELECT_NETWORK 0", "ENABLE_NETWORK 1"])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))
        self.assertEqual(self.clock.now, started, "nothing is waited for: no one is there to tell")
        self.assertIsNone(wifi_live.noted("wpa-busy"))
        # The next save writes what a person chose, and nothing of the cancelled choice.
        self.assertEqual(self.join()["receipt"], wifi_live.KEPT)
        self.assertNotIn("RECONFIGURE", self.service.changes())
        self.assertEqual([(b["priority"], b["disabled"]) for b in self.service.file], [(0, 0), (0, 0), (1, 0)])

    def test_a_choice_that_runs_out_of_time_puts_them_back_too(self):
        self.open()
        self.when("SELECT_NETWORK 1", lambda: setattr(self.executor, "deadline", 0))
        with self.assertRaisesRegex(wifi_session.SessionEnded, "^the Wi-Fi request timed out"):
            self.ask("connect", self.saved("Work"))
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 1", "SELECT_NETWORK 0", "ENABLE_NETWORK 1"])
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))
        self.assertIsNone(wifi_live.noted("wpa-busy"))

    def test_a_choice_whose_process_died_is_never_written_into_the_file(self):
        # Killed between the choice and its end, a request puts nothing back: the other networks stay disabled in the
        # service's memory. Its note says that memory is not the file: a join after it is not saved and leaves the note.
        self.open()
        self.when("SELECT_NETWORK 1", self.native.observer.disconnected)
        self.refused("the selected network did not connect, and the previous Wi-Fi state was not confirmed; refresh the networks",
                     "connect", self.saved("Work"))
        self.assertEqual(self.station(), (1, self.points["Work"], [False, True]))
        self.assertEqual(wifi_live.noted("wpa-busy"), {"socket": self.native.owner})
        self.native, self.executor = session(self)   # the next dialog's session, on the same service
        fresh = self.since()
        self.assertIn("until it restarts", self.join()["receipt"])
        self.assertFalse([c for c in fresh() if c in ("SAVE_CONFIG", "RECONFIGURE")])
        self.assertEqual([(b["priority"], b["disabled"]) for b in self.service.file], [(0, 0), (0, 0)])
        self.assertEqual(self.station()[:2], (2, self.points["Cafe"]))
        self.assertEqual(wifi_live.noted("wpa-busy"), {"socket": self.native.owner})
        # A note of a service that has ended since names another socket: it says nothing of this one.
        network.save(wifi_live.ledger(), "wpa-busy", {"socket": "0:0:1"})
        fresh = self.since()
        self.ask("connect", self.saved("Home"))
        self.assertEqual(fresh()[-1], "SAVE_CONFIG")
        self.assertNotIn("RECONFIGURE", fresh())

    def test_a_join_cancelled_while_it_connects_is_taken_back(self):
        self.open()
        stop = []
        self.when("SELECT_NETWORK 2", lambda: stop.append(1))
        self.cancelled(stop, "join", self.around(self.points["Cafe"])["id"], password=KEYS["Cafe"])
        self.assertEqual(self.service.changes()[-3:], ["REMOVE_NETWORK 2", "SELECT_NETWORK 0", "ENABLE_NETWORK 1"])
        self.assertEqual((self.service.names(), self.station()), (["Home", "Work"], (0, self.points["Home"], [True, True])))
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work"]))
        self.assertEqual([r["phase"] for r in self.receipts()], ["recovered"])
        self.assertIsNone(wifi_live.noted("wpa-busy"))

    def test_a_block_whose_path_never_came_back_is_known_by_its_marker_and_removed(self):
        # The service made the block and was given its key; the request was cancelled before the block's path was kept.
        # The first code knew a block by that path alone: the block stayed, and the next save wrote its key.
        self.open()
        stop = []
        self.when("SET_NETWORK 2 psk", lambda: stop.append(1))
        self.cancelled(stop, "join", self.around(self.points["Cafe"])["id"], password=KEYS["Cafe"])
        self.assertEqual(self.service.changes()[-1], "REMOVE_NETWORK 2")
        self.assertEqual((self.service.names(), self.station()), (["Home", "Work"], (0, self.points["Home"], [True, True])))
        self.assertEqual([(r["phase"], r["path"]) for r in self.receipts()], [("recovered", None)])

    def test_a_block_made_by_a_request_that_failed_late_is_known_by_its_marker_too(self):
        # No cancel here: the service's events stalled after the last field, and the request that made the block failed.
        self.open()
        settle = wpa_ctrl.Events.settle
        def stalled(events, timeout=5):
            if self.service.changes()[-1:] == ["SET_NETWORK 2 psk"]:
                raise wpa_ctrl.Failed("the service's events stalled")
            return settle(events, timeout)
        target = self.around(self.points["Cafe"])["id"]
        with patch.object(wpa_ctrl.Events, "settle", stalled):
            self.refused("the Wi-Fi join failed" + RESTORED, "join", target, password=KEYS["Cafe"])
        self.assertEqual(self.service.changes()[-1], "REMOVE_NETWORK 2")
        self.assertEqual((self.service.names(), self.station()), (["Home", "Work"], (0, self.points["Home"], [True, True])))
        self.assertEqual([(r["phase"], r["path"]) for r in self.receipts()], [("recovered", None)])
        self.assertIsNone(wifi_live.noted("wpa-busy"))


class KeysFile(Live):
    """The service writes its file under its own umask: no save opens a closed file to other accounts."""
    def closed(self, mode=0o600, umask=0o022, folder=0o755):
        os.chmod(self.service.config, mode)
        os.chmod(self.service.folder, folder)
        self.service.umask = umask

    def test_a_closed_file_stays_closed_and_the_change_stays_in_the_service(self):
        # wpa_supplicant writes NAME.tmp under its umask and moves it onto the file: 0600 comes back 0644.
        self.closed()
        self.open()
        unkept = "; wpa_supplicant keeps it until it restarts, as saving could open its file of keys to other accounts"
        result = self.join()
        self.assertEqual(result["receipt"], "selected Wi-Fi network connected" + unkept)
        self.assertEqual(self.station(), (2, self.points["Cafe"], [True, True, True]))
        self.assertRegex(self.service.blocks[2]["id_str"], r"^[0-9a-f]{32}$")   # how its undo still knows the block
        self.assertEqual(self.ask("restore", result["undo"])["receipt"], "previous Wi-Fi network is active; the joined network was removed")
        self.assertEqual(self.ask("connect", self.saved("Work"))["receipt"], "connected")
        self.assertEqual(self.ask("forget", self.saved("Home"))["receipt"],
                         "selected Wi-Fi profile removed until wpa_supplicant restarts, as saving could open its file of keys "
                         "to other accounts")
        self.assertFalse([c for c in self.service.changes() if c in ("SAVE_CONFIG", "RECONFIGURE")])
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work"]))
        self.assertEqual(stat.S_IMODE(os.stat(self.service.config).st_mode), 0o600)

    def test_a_wpa3_join_never_makes_the_service_write_its_file_by_itself(self):
        # measured on wpa_supplicant 2.10: an access point that sends Transition Disable makes the service drop TKIP from
        # a block of SAE that still lists it (the service's own default) and write its file again, under its umask. The
        # closed file came back open with the new key in it, though the join's receipt said nothing was saved
        self.closed()
        self.points["Six"] = self.service.point(b"Six", "wpa3", key="synthetic six key", level=-40, disables=True)
        self.open()
        result = self.join("Six", key="synthetic six key")
        self.assertEqual(result["receipt"], "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
                                            "as saving could open its file of keys to other accounts")
        self.assertEqual((self.service.saves, self.service.names(self.service.file), self.service.blocks[2]["group"]),
                         (0, ["Home", "Work"], "CCMP"))
        self.assertEqual(self.station()[:2], (2, self.points["Six"]))

    def test_a_join_is_not_saved_where_its_file_was_closed_while_it_connected(self):
        # a file every account read when the join began: a save showed no one anything new. Its admin closed it while
        # the join connected, and the save, decided before the join, opened it again with the new key in it
        self.closed(mode=0o644)
        self.open()
        connected = wifi_live.wait_connected
        def meanwhile(*args, **kwargs):
            os.chmod(self.service.config, 0o600)
            return connected(*args, **kwargs)
        with patch.object(wifi_live, "wait_connected", meanwhile):
            result = self.join()
        self.assertEqual(result["receipt"], "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
                                            "as saving could open its file of keys to other accounts")
        self.assertNotIn("SAVE_CONFIG", self.service.changes())
        self.assertEqual((stat.S_IMODE(os.stat(self.service.config).st_mode), self.service.names(self.service.file)), (0o600, ["Home", "Work"]))
        self.assertFalse(self.record(result["undo"])[0].get("kept"))
        self.assertEqual(self.ask("restore", result["undo"])["receipt"], "previous Wi-Fi network is active; the joined network was removed")

    def test_a_file_changed_outside_is_not_read_again_for_a_save_that_will_not_happen(self):
        self.closed()
        self.open()
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))
        self.assertIn("until it restarts", self.join()["receipt"])
        self.assertNotIn("RECONFIGURE", self.service.changes())

    def test_a_service_that_writes_closed_files_saves_as_before(self):
        self.closed(umask=0o077)
        self.open()
        self.assertEqual(self.join()["receipt"], wifi_live.KEPT)
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Cafe"])


class Opens(unittest.TestCase):
    """wifi_live.opens: whether the service's own write would let more accounts read its file."""
    def opens(self, mode, umask, folder, pids=(4242,), found=1, acl=None, left=None, group=None, owned=None):
        """GROUP: the service's own group, the file's unless given. OWNED: another group the file is given."""
        with tempfile.TemporaryDirectory() as base:
            home = Path(base) / "wpa"
            home.mkdir()
            path = home / "station.conf"
            path.write_text("")
            os.chmod(path, mode)
            if owned is not None:
                os.chown(path, -1, owned)
            if group is None:
                group = path.stat().st_gid
            if left == "link":
                (home / "station.conf.tmp").symlink_to(path)
            elif left is not None:
                (home / "station.conf.tmp").write_text("")
                os.chmod(home / "station.conf.tmp", left)
            os.chmod(home, folder)
            files = {str(path) + (str(n) if n else ""): list(pids) for n in range(found)}
            masks = umask if isinstance(umask, dict) else dict.fromkeys(pids, umask)
            try:
                with patch.object(wifi_live, "services", lambda device: files), patch.object(wifi_live, "umask_of", masks.get), \
                        patch.object(wifi_live, "group_of", lambda pid: group), patch.object(wifi_live, "default_acl", lambda folder: acl):
                    return wifi_live.opens(SimpleNamespace(device="wlan0"))
            finally:
                os.chmod(home, 0o700)

    @staticmethod
    def acl(*entries, version=2):
        """A default ACL as the kernel keeps it, from (tag, bits) entries: 1 owner, 4 group, 0x10 mask, 0x20 others."""
        return struct.pack("<I", version) + b"".join(struct.pack("<HHI", tag, bits, 0xFFFFFFFF) for tag, bits in entries)

    def test_a_save_opens_a_file_when_it_adds_read_for_an_account_that_can_reach_it(self):
        for mode, umask, folder, expected, why in (
                (0o600, 0o022, 0o755, True, "every account would read a file only root reads"),
                (0o640, 0o022, 0o755, True, "the others would read a file root and its group read"),
                (0o600, 0o027, 0o750, True, "the group would read it, and enters the folder"),
                (0o600, 0o022, 0o750, True, "an account of the folder's group reads what the others may"),
                (0o600, None, 0o755, True, "a umask the kernel does not tell is a service's usual 022"),
                (0o600, 0o022, 0o700, False, "no account but its owner enters the folder"),
                (0o644, 0o022, 0o755, False, "every account reads it already"),
                (0o640, 0o027, 0o755, False, "its group reads it already, and no one else would"),
                (0o600, 0o077, 0o755, False, "the service writes files only root reads"),
                (0o600, 0o177, 0o755, False, "a tighter umask still")):
            with self.subTest(why, mode=oct(mode), umask=umask, folder=oct(folder)):
                self.assertEqual(self.opens(mode, umask, folder), expected)

    def test_a_save_opens_a_file_its_group_reads_when_the_new_one_goes_to_another_group(self):
        # The mode alone would call these closed: the file's group reads it now and would after. Which group is the point.
        mine = Path(tempfile.gettempdir()).stat().st_gid
        another = mine + 1   # the service's group is only read, never used
        self.assertFalse(self.opens(0o640, 0o027, 0o755), "the service's group is the file's")
        self.assertTrue(self.opens(0o640, 0o027, 0o755, group=another), "the service's group is another: it would read the keys")
        self.assertTrue(self.opens(0o640, 0o027, 0o755, group=-1), "a group the kernel does not tell")
        self.assertFalse(self.opens(0o640, 0o077, 0o755, group=another), "no group reads the new file: whose it is shows nothing")
        self.assertFalse(self.opens(0o644, 0o022, 0o755, group=another), "every account reads it already: no group gains a thing")
        self.assertFalse(self.opens(0o640, 0o022, 0o755, acl=wifi_live.OWNER_ONLY, group=another), "nor under the ACL spark-shell on sets")
        # a folder that hands its group down (setgid) decides in place of the service's group
        self.assertFalse(self.opens(0o640, 0o027, 0o2755, group=another), "the folder's group is the file's")
        others = [g for g in os.getgroups() if g != Path(tempfile.gettempdir()).stat().st_gid] if os.getuid() else [54321]
        if others:
            def takes(g):   # a group this account may give a file: in a user namespace (the box's sandbox) a group of its
                # own outside it shows as the overflow group, and a chown to it fails with EINVAL (the box's red runs)
                with tempfile.NamedTemporaryFile() as f:
                    try:
                        os.chown(f.name, -1, g)
                        return True
                    except OSError:
                        return False
            with tempfile.TemporaryDirectory() as probe:   # the group a file made here gets, which the folder below hands down
                handed = Path(probe).stat().st_gid
            given = next((g for g in others if g != handed and takes(g)), None)
            if given is not None:
                self.assertTrue(self.opens(0o640, 0o027, 0o2755, owned=given, group=given),
                                "the folder hands down its own group, which is not the one that reads the file now")
        # a file left where the service writes keeps its own group
        self.assertFalse(self.opens(0o640, 0o027, 0o755, left=0o640, group=another), "one left there, of the file's group")

    def test_a_folders_default_acl_decides_a_new_files_mode_in_place_of_the_umask(self):
        # spark-shell on sets one on the service's folder, so the file stays closed whatever the service's umask
        self.assertEqual(wifi_live.OWNER_ONLY, self.acl((1, 7), (4, 0), (0x20, 0)))
        for acl, umask, expected, why in (
                (wifi_live.OWNER_ONLY, 0o022, False, "a new file is its owner's alone under a stock service's umask"),
                (wifi_live.OWNER_ONLY, 0o000, False, "and under no umask at all"),
                (self.acl((1, 7), (4, 5), (0x20, 5)), 0o077, True, "an ACL that opens new files does, though the umask is tight"),
                (self.acl((1, 7), (4, 0), (0x20, 4)), 0o077, True, "read for the others"),
                (self.acl((1, 7), (4, 4), (0x20, 0)), 0o077, True, "read for the group"),
                (self.acl((1, 7), (4, 0), (0x10, 4), (0x20, 0)), 0o077, True, "a mask: the most a named account gets"),
                (self.acl((1, 7), (2, 6), (4, 0), (0x10, 0), (0x20, 0)), 0o022, False, "a mask that gives no one anything"),
                (self.acl((1, 7), (4, 0), (0x20, 0), version=3), 0o077, True, "an ACL in a form not known here"),
                (self.acl((1, 7), (4, 0)), 0o077, True, "one without an entry for the others"),
                (b"\x02\x00\x00\x00\x01\x00\x07", 0o077, True, "a cut one"),
                (b"", 0o077, True, "one that could not be read")):
            with self.subTest(why):
                self.assertEqual(self.opens(0o600, umask, 0o755, acl=acl), expected)
        # An account or a group the ACL names would read the new file: the mode alone shows the same group bits as now.
        for acl, expected, why in (
                (self.acl((1, 6), (2, 4), (4, 0), (0x10, 4), (0x20, 0)), True, "an account it names reads"),
                (self.acl((1, 6), (4, 0), (8, 4), (0x10, 4), (0x20, 0)), True, "a group it names reads"),
                (self.acl((1, 6), (2, 2), (4, 4), (0x10, 6), (0x20, 0)), False, "one named only to write reads nothing"),
                (self.acl((1, 6), (2, 4), (4, 4), (0x10, 2), (0x20, 0)), False, "a mask that takes its read away")):
            with self.subTest(why):
                self.assertEqual(self.opens(0o640, 0o077, 0o755, acl=acl), expected)

    @unittest.skipUnless(hasattr(os, "setxattr"), "default ACLs as Linux keeps them")
    def test_the_kernel_makes_a_file_its_owners_alone_under_the_acl_spark_shell_sets(self):
        with tempfile.TemporaryDirectory() as base:
            try:
                os.setxattr(base, wifi_live.ACL, wifi_live.OWNER_ONLY, os.XATTR_CREATE)
            except OSError as exc:
                self.skipTest("this filesystem takes no ACL: %s" % exc)
            self.assertEqual(wifi_live.default_acl(base), wifi_live.OWNER_ONLY, "the kernel keeps it as it was set")
            before = os.umask(0o022)
            try:
                fd = os.open(os.path.join(base, "made"), os.O_WRONLY | os.O_CREAT, 0o666)   # as fopen(NAME, "w") asks
                os.close(fd)
            finally:
                os.umask(before)
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(base, "made")).st_mode), 0o600)
            self.assertEqual(wifi_live.made(base, 0o022), 0o600)
            os.removexattr(base, wifi_live.ACL)
            self.assertIsNone(wifi_live.default_acl(base))
            self.assertEqual(wifi_live.made(base, 0o022), 0o644)

    def test_a_file_left_where_the_service_writes_its_new_one_keeps_the_mode_it_has(self):
        # the service opens NAME.tmp for writing and moves it onto the file: an open one left there (a save that
        # died, an admin's copy) would become the file, whatever the umask or the folder's ACL
        self.assertTrue(self.opens(0o600, 0o077, 0o755, left=0o644))
        self.assertTrue(self.opens(0o600, 0o022, 0o755, left=0o644, acl=wifi_live.OWNER_ONLY))
        self.assertFalse(self.opens(0o600, 0o022, 0o755, left=0o600))
        self.assertTrue(self.opens(0o600, 0o077, 0o755, left="link"), "a link there is written through: not known")

    def test_a_linked_file_is_not_known_to_stay_closed(self):
        # the service's new file takes the link's place. Keys every account could read, in a folder none of them
        # enters, read as closed: the save put them in the link's folder, where every account does
        with tempfile.TemporaryDirectory() as base:
            closed, home = Path(base) / "closed", Path(base) / "wpa"
            closed.mkdir()
            home.mkdir()
            (closed / "station.conf").write_text("")
            os.chmod(closed / "station.conf", 0o644)
            os.chmod(closed, 0o700)
            os.chmod(home, 0o755)
            link = home / "station.conf"
            link.symlink_to(closed / "station.conf")
            with patch.object(wifi_live, "services", lambda device: {str(link): [1]}), patch.object(wifi_live, "umask_of", lambda pid: 0o022), \
                    patch.object(wifi_live, "group_of", lambda pid: os.getgid()), patch.object(wifi_live, "default_acl", lambda folder: None):
                self.assertEqual(wifi_live.standing(wifi_live.services(None)), ("unknown", str(link)))
                self.assertTrue(wifi_live.opens(SimpleNamespace(device="wlan0")))
                os.chmod(home, 0o700)
                self.assertEqual(wifi_live.standing(wifi_live.services(None))[0], "closed", "a link in a folder no one else enters")

    def test_a_file_left_there_by_another_account_would_be_the_new_file_and_its_own(self):
        # the service writes into the NAME.tmp that is there, and that one becomes the file: its owner's, keys and all
        real = os.lstat
        def another(path, *args, **kwargs):
            got = real(path, *args, **kwargs)
            if not str(path).endswith(".tmp"):
                return got
            return os.stat_result((got.st_mode, got.st_ino, got.st_dev, got.st_nlink, got.st_uid + 1, got.st_gid, got.st_size,
                                   got.st_atime, got.st_mtime, got.st_ctime))
        self.assertFalse(self.opens(0o600, 0o077, 0o755, left=0o600))
        with patch.object(os, "lstat", another):
            self.assertTrue(self.opens(0o600, 0o077, 0o755, left=0o600))

    def test_a_filesystem_that_keeps_no_acls_has_none_to_set(self):
        import errno
        def told(code):
            def getxattr(path, name):
                raise OSError(code, os.strerror(code))
            return getxattr
        with tempfile.TemporaryDirectory() as base:
            with patch.object(os, "getxattr", told(errno.ENOTSUP), create=True):
                self.assertEqual((wifi_live.takes_acl(base), wifi_live.default_acl(base)), (False, None))
            with patch.object(os, "getxattr", told(errno.ENODATA), create=True):
                self.assertEqual((wifi_live.takes_acl(base), wifi_live.default_acl(base)), (True, None))

    def test_the_loosest_of_the_services_that_write_the_file_decides(self):
        self.assertTrue(self.opens(0o600, {1: 0o077, 2: 0o022}, 0o755, pids=(1, 2)))
        self.assertFalse(self.opens(0o600, {1: 0o077, 2: 0o077}, 0o755, pids=(1, 2)))

    def test_a_file_that_is_not_known_is_not_known_to_stay_closed(self):
        self.assertTrue(self.opens(0o644, 0o077, 0o755, found=0), "no running service names a file")
        self.assertTrue(self.opens(0o644, 0o077, 0o755, found=2), "two files for one interface")
        with patch.object(wifi_live, "services", lambda device: {"/nonexistent/folder/station.conf": [1]}):
            self.assertTrue(wifi_live.opens(SimpleNamespace(device="wlan0")), "a file that cannot be looked at")


def made_group():
    """The group a file made in the temp folder is given: a stand-in service's own, unless a test says another."""
    with tempfile.NamedTemporaryFile() as probe:
        return os.fstat(probe.fileno()).st_gid


class Service(unittest.TestCase):
    """wifi_live.services: the file a running wpa_supplicant reads for an interface, by its command line."""
    def running(self, *commands):
        """A process table of COMMANDS, each (name, words, umask[, group[, uids]]) -> its folder.

        UMASK None: a kernel that tells no umask. UIDS: the four user ids as the kernel writes them (root's, unless
        given), None for a process the kernel tells nothing of.
        """
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        for pid, (name, words, umask, *more) in enumerate(commands, 100):
            entry = Path(base.name) / str(pid)
            entry.mkdir()
            (entry / "comm").write_text(name + "\n")
            (entry / "cmdline").write_bytes(b"".join(w.encode() + b"\0" for w in [name, *words.split()]))
            uids = more[1] if len(more) > 1 else "0\t0\t0\t0"
            if uids is not None:
                # as the kernel writes it: the real, effective, saved and filesystem ids, the last group being a new file's
                (entry / "status").write_text("Name:\t%s\n%sState:\tS (sleeping)\nUid:\t%s\nGid:\t7\t8\t9\t%d\n"
                                              % (name, "" if umask is None else "Umask:\t%04o\n" % umask, uids, more[0] if more else made_group()))
        (Path(base.name) / "self").mkdir()
        (Path(base.name) / "uptime").write_text("1 1\n")
        (Path(base.name) / "1").mkdir()   # root's first process, shown to every account as on a stock machine
        (Path(base.name) / "1/comm").write_text("init\n")
        stub = patch.object(wifi_live, "PROC", base.name)
        stub.start()
        self.addCleanup(stub.stop)

    def test_the_file_is_read_from_the_command_line_as_the_service_reads_it(self):
        for words, device, expected in (
                ("-M -c /etc/wpa_supplicant/wpa_supplicant.conf", "wlp3s0", {"/etc/wpa_supplicant/wpa_supplicant.conf": [100]}),
                ("-B -i wlan0 -c /etc/a.conf", "wlan0", {"/etc/a.conf": [100]}),
                ("-B -i wlan0 -c /etc/a.conf", "wlan1", {}),
                ("-c/etc/wpa_supplicant/wpa_supplicant-wlan0.conf -iwlan0", "wlan0", {"/etc/wpa_supplicant/wpa_supplicant-wlan0.conf": [100]}),
                ("-Bc /etc/a.conf -i wlan0", "wlan0", {"/etc/a.conf": [100]}),
                ("-u -s -O /run/wpa_supplicant", "wlan0", {}),
                ("-i wlan0 -c relative.conf", "wlan0", {}),
                ("-i wlan0 -D nl80211,wext -c /etc/a.conf -N -i wlan1 -c /etc/b.conf", "wlan1", {"/etc/b.conf": [100]}),
                ("-i wlan0 -D nl80211,wext -c /etc/a.conf -N -i wlan1 -c /etc/b.conf", "wlan0", {"/etc/a.conf": [100]}),
                # a service that takes the interfaces matching a pattern, as Void's starts one with WPA_INTERFACE set
                ("-M -c /etc/a.conf -i wl*", "wlp3s0", {"/etc/a.conf": [100]}),
                ("-M -c /etc/a.conf -i wl*", "eth0", {}),
                ("-M -i wlan? -c /etc/a.conf", "wlan0", {"/etc/a.conf": [100]}),
                ("-M -i wlan? -c /etc/a.conf", "wlan10", {}),
                ("-i wlan0 -c /etc/a.conf -M -i ww* -c /etc/b.conf", "wlan0", {"/etc/a.conf": [100]}),
                ("-i wlan0 -c /etc/a.conf -M -i ww* -c /etc/b.conf", "wwan0", {"/etc/b.conf": [100]}),
                ("-i wl* -c /etc/a.conf", "wlan0", {}),   # outside -M a name is an interface's own, and no pattern
                ("-i wlan0 -c /etc/a.conf -c /etc/b.conf", "wlan0", {})):
            with self.subTest(words=words, device=device):
                self.running(("wpa_supplicant", words, 0o022))
                self.assertEqual(wifi_live.services(device), expected)
                self.assertEqual(wifi_live.config_file(device), next(iter(expected), None))

    def test_only_a_running_wpa_supplicant_counts_and_two_files_are_no_answer(self):
        self.running(("sh", "-c /etc/a.conf", 0o022), ("wpa_supplicant", "-i wlan0 -c /etc/a.conf", 0o022),
                     ("wpa_supplicant", "-i wlan0 -c /etc/a.conf", 0o077), ("wpa_supplicant", "-i wlan0 -c /etc/b.conf", None))
        self.assertEqual({name: sorted(pids) for name, pids in wifi_live.services("wlan0").items()},
                         {"/etc/a.conf": [101, 102], "/etc/b.conf": [103]})
        self.assertIsNone(wifi_live.config_file("wlan0"))
        self.assertEqual([wifi_live.umask_of(pid) for pid in (100, 101, 102, 103, 999)], [0o022, 0o022, 0o077, None, None])

    def test_a_process_name_that_is_not_text_ends_no_look(self):
        # any account names its process, and not in UTF-8 if it likes: the look ended there. check had no wifi row,
        # on did nothing, and every join and forget failed with "the native network state could not be confirmed"
        self.running(("wpa_supplicant", "-i wlan0 -c /etc/a.conf", 0o022))
        odd = Path(wifi_live.PROC, "50")
        odd.mkdir()
        (odd / "comm").write_bytes(b"\xff\xfe caf\xe9\n")
        (odd / "cmdline").write_bytes(b"\xff\0-c\0/etc/b.conf\0")
        (odd / "status").write_bytes(b"Name:\t\xff\xfe caf\xe9\nUid:\t1000\t1000\t1000\t1000\n")
        self.assertEqual(wifi_live.services("wlan0"), {"/etc/a.conf": [100]})
        said = subprocess.run([sys.executable, "-B", str(REPO / "lib/wifi_live.py"), "keys", wifi_live.PROC, "/etc/wpa_supplicant"],
                              capture_output=True, text=True)
        self.assertEqual((said.returncode, said.stderr), (0, ""), said.stdout)

    def test_only_roots_own_process_is_the_service(self):
        # a process is any account's to name wpa_supplicant and to give a file. Beside the real service it made the
        # file unknown, so no join was saved; alone, its file was the one judged, and named in check's sudo remedy
        mine = ("wpa_supplicant", "-i wlan0 -c /etc/a.conf", 0o022)
        for uids, whose in (("1000\t1000\t1000\t1000", "another account's"),
                            ("1000\t0\t0\t0", "another account's, in a program that runs as root"),
                            ("0\t0\t0\t1000", "one that makes files as another account"),
                            (None, "one the kernel tells nothing of")):
            with self.subTest(whose):
                theirs = ("wpa_supplicant", "-i wlan0 -c /srv/another/b.conf", 0o022, made_group(), uids)
                self.running(mine, theirs)
                self.assertEqual((wifi_live.services("wlan0"), wifi_live.config_file("wlan0")), ({"/etc/a.conf": [100]}, "/etc/a.conf"))
                self.running(theirs)
                self.assertEqual((wifi_live.services("wlan0"), wifi_live.keys(wifi_live.PROC, "/etc/wpa_supplicant")), ({}, None))

    def test_no_process_table_is_no_service(self):
        with patch.object(wifi_live, "PROC", "/nonexistent/proc"):
            self.assertEqual((wifi_live.services("wlan0"), wifi_live.umask_of(1), wifi_live.group_of(1)), ({}, None, None))

    def test_on_and_check_are_told_what_a_save_would_do_to_the_file_of_keys(self):
        # spark-shell on gives the service's own folder a default ACL where a save would open the file, and only there
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        own, elsewhere = Path(base.name).resolve() / "wpa_supplicant", Path(base.name).resolve() / "etc"
        for folder in (own, elsewhere):
            folder.mkdir()
            (folder / "station.conf").write_text("")
            (folder / "station.conf").chmod(0o600)
        closable = "closable" if hasattr(os, "setxattr") else "open"
        def keys(words, umask=0o022, acl=None, extra=(), group=()):
            self.running(("wpa_supplicant", words, umask, *group), *extra)
            with patch.object(wifi_live, "default_acl", lambda folder: acl):
                return wifi_live.keys(wifi_live.PROC, str(own))
        mine = "-M -c %s/station.conf" % own
        for words, umask, acl, expected, why in (
                (mine, 0o022, None, closable, "a stock service would open the file: its folder can be given the ACL"),
                (mine, 0o022, wifi_live.OWNER_ONLY, "ours", "the folder has the ACL on set"),
                (mine, 0o077, None, "closed", "the service's own umask keeps it closed"),
                (mine, 0o077, wifi_live.OWNER_ONLY, "ours", "both"),
                (mine, 0o022, Opens.acl((1, 7), (4, 5), (0x20, 5)), "open", "the folder has an ACL of its admin's, which is left"),
                (mine, 0o022, Opens.acl((1, 7), (4, 0), (0x10, 0), (0x20, 0)), "closed", "an ACL of its admin's that closes new files"),
                ("-i wlan0 -c %s/station.conf" % elsewhere, 0o022, None, "open", "a file outside the service's own folder: no folder to change"),
                ("-u -s", 0o022, None, None, "a service that reads no file (NetworkManager's) is not asked about")):
            with self.subTest(why):
                self.assertEqual(keys(words, umask, acl), expected)
        self.assertEqual(keys(mine, extra=(("wpa_supplicant", "-i wlan1 -c %s/other.conf" % own, 0o022),)), "unknown", "two files")
        # a file every account reads already, as a save by wpa_cli or by v0.178 left one: said, with the file, whatever the ACL
        (own / "station.conf").chmod(0o644)
        self.assertEqual([keys(mine), keys(mine, acl=wifi_live.OWNER_ONLY), keys(mine, umask=0o077)], ["exposed\t%s/station.conf" % own] * 3)
        (own / "station.conf").chmod(0o640)
        self.assertEqual(keys(mine, umask=0o027), "closed", "read by its group alone is as its admin set it")
        self.assertEqual((wifi_live.umask_of(100), wifi_live.group_of(100)), (0o027, made_group()), "as the kernel tells them")
        self.assertEqual(keys(mine, umask=0o027, group=(made_group() + 1,)), closable, "a service of another group would hand it the keys")
        (own / "station.conf").chmod(0o600)
        # a NAME.tmp left open where the service writes its new file would be the file: said, with that file, as no ACL
        # changes what it is. on set the ACL there and said saved, and nothing was
        (own / "station.conf.tmp").write_text("")
        (own / "station.conf.tmp").chmod(0o644)
        self.assertEqual([keys(mine), keys(mine, acl=wifi_live.OWNER_ONLY), keys(mine, umask=0o077)], ["left\t%s/station.conf.tmp" % own] * 3)
        # one its group reads is no file every account reads: check said so of it, with the keys still closed
        (own / "station.conf.tmp").chmod(0o640)
        self.assertEqual(keys(mine), "left\t%s/station.conf.tmp" % own)
        (own / "station.conf.tmp").chmod(0o600)
        self.assertEqual(keys(mine), "closed", "one left closed stays closed")
        (own / "station.conf.tmp").unlink()
        # one that is a link is written through, and the link becomes the file: check told to keep the file in its folder
        (own / "station.conf.tmp").symlink_to(elsewhere / "station.conf")
        self.assertEqual([keys(mine), keys(mine, umask=0o077)], ["left\t%s/station.conf.tmp" % own] * 2)
        (own / "station.conf.tmp").unlink()
        real = os.lstat
        def another(path, *args, **kwargs):   # as the test of standing() tells it: the NAME.tmp of another account
            got = real(path, *args, **kwargs)
            return os.stat_result((*got[:4], got.st_uid + 1, *got[5:10])) if str(path).endswith(".tmp") else got
        (own / "station.conf.tmp").write_text("")
        (own / "station.conf.tmp").chmod(0o600)
        with patch.object(os, "lstat", another):
            self.assertEqual(keys(mine, umask=0o077), "left\t%s/station.conf.tmp" % own, "another account's would be the file, and its own")
        (own / "station.conf.tmp").unlink()
        (own / "linked.conf").symlink_to(own / "station.conf")
        (own / "linked.conf.tmp").write_text("")
        (own / "linked.conf.tmp").chmod(0o600)
        self.assertEqual(keys("-M -c %s/linked.conf" % own), "unknown", "a file that is itself a link: the one left closed beside it is not why")
        (own / "linked.conf.tmp").unlink()
        (own / "linked.conf").unlink()
        # a file is named for a command a person runs as root only where it is a .conf in the service's own folder: a
        # path is what a process's words say, and check printed sudo chmod 600 with whatever file they named
        (elsewhere / "station.conf").chmod(0o644)
        self.assertEqual(keys("-i wlan0 -c %s/station.conf" % elsewhere), "exposed\t", "a file of another folder is not named")
        (elsewhere / "station.conf").chmod(0o600)
        (own / "ifupdown.sh").write_text("")
        (own / "ifupdown.sh").chmod(0o755)
        self.assertEqual(keys("-M -c %s/ifupdown.sh" % own), "exposed\t", "nor one of the folder that is no .conf")
        (own / "ifupdown.sh").unlink()
        self.assertEqual((wifi_live.named("/etc/wpa_supplicant/a.conf", True), wifi_live.named("/etc/wpa_supplicant/a.conf.tmp", True),
                          wifi_live.named("/etc/wpa_supplicant/a.conf", False), wifi_live.named("/etc/passwd", True), wifi_live.named("/etc/a b.conf", True)),
                         ("/etc/wpa_supplicant/a.conf", "/etc/wpa_supplicant/a.conf.tmp", "", "", ""))
        # a name that cannot stand in a command a person copies is not printed in one
        spaced = own / "my station.conf"
        spaced.write_text("")
        spaced.chmod(0o644)
        self.running(("wpa_supplicant", "-i wlan0", 0o022))
        Path(wifi_live.PROC, "100/cmdline").write_bytes(b"wpa_supplicant\0-i\0wlan0\0-c\0" + str(spaced).encode() + b"\0")
        self.assertEqual((wifi_live.keys(wifi_live.PROC, str(own)), wifi_live.shown("/etc/a b"), wifi_live.shown("/etc/a;b"), wifi_live.shown("/etc/wpa_supplicant/a-b_c.conf")),
                         ("exposed\t", "", "", "/etc/wpa_supplicant/a-b_c.conf"))
        # a folder whose filesystem keeps no ACLs has none to set: on asked for root at every run, and failed
        if hasattr(os, "setxattr"):
            with patch.object(wifi_live, "takes_acl", lambda folder: False):
                self.assertEqual(keys(mine), "noacl")
        # the radio's own service is the one asked about, as a session on it asks: two radios, two files
        two = (("wpa_supplicant", "-i wlan1 -c %s/other.conf" % own, 0o022),)
        with patch.object(wifi_live, "takes_changes", lambda device: None):
            self.running(("wpa_supplicant", "-i wlan0 -c %s/station.conf" % own, 0o077), *two)
            self.assertEqual((wifi_live.keys(wifi_live.PROC, str(own)), wifi_live.keys(wifi_live.PROC, str(own), "wlan0")), ("unknown", "closed"))
        # a service that writes no file at all (update_config) keeps nothing: not called saved, and given no ACL,
        # whatever a save would have done. check warned that saving could open the keys, with a remedy that saved nothing
        theirs = Opens.acl((1, 7), (4, 5), (0x20, 5))   # an ACL of its admin's that opens new files
        for umask, acl, takes, expected in ((0o077, None, False, "fixed"), (0o022, wifi_live.OWNER_ONLY, False, "fixed"),
                                            (0o022, None, False, "fixed"), (0o022, theirs, False, "fixed"),
                                            (0o022, theirs, True, "open"), (0o022, theirs, None, "open"),
                                            (0o077, None, True, "closed"), (0o077, None, None, "closed")):
            with patch.object(wifi_live, "takes_changes", lambda device: takes), patch.object(wifi_live, "default_acl", lambda folder: acl):
                self.running(("wpa_supplicant", mine, umask))
                self.assertEqual(wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), expected, (umask, acl, takes))
        with patch.object(wifi_live, "takes_changes", lambda device: False):
            self.running(("wpa_supplicant", mine, 0o022), ("wpa_supplicant", "-c %s/other.conf" % own, 0o022))
            self.assertEqual(wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), "fixed", "two files, and no save to either")
            (own / "station.conf.tmp").write_text("")
            (own / "station.conf.tmp").chmod(0o644)
            self.running(("wpa_supplicant", mine, 0o022))
            self.assertEqual(wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), "fixed", "a file left there is never made the file")
            (own / "station.conf.tmp").unlink()
            if hasattr(os, "setxattr"):
                with patch.object(wifi_live, "takes_acl", lambda folder: False):
                    self.assertEqual(wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), "fixed", "no ACL to set, and none needed")
        self.running(("sh", "-c true", 0o022))
        self.assertIsNone(wifi_live.keys(wifi_live.PROC, str(own)))
        # where this account is shown no process but its own (hidepid) the service is not seen: no join is saved there,
        # and check had no row to say why. Said only where a service says it writes a file: NetworkManager's writes none
        asked = []
        def takes(device):
            asked.append(device)
            return answer
        with patch.object(wifi_live, "takes_changes", takes):
            # every process is shown and none is the service by its words (a file given by no -c, or by two): one that
            # answers and writes its file is still there, and no join is saved
            for answer, expected in ((True, "unknown"), (False, None), (None, None)):
                self.assertEqual(wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), expected, answer)
            self.assertEqual(asked, ["wlan0"] * 3)
            answer = True
            self.assertIsNone(wifi_live.keys(wifi_live.PROC, str(own)), "no radio is named: none is asked")
            self.assertEqual(asked, ["wlan0"] * 3)
            Path(wifi_live.PROC, "1/comm").unlink()
            Path(wifi_live.PROC, "1").rmdir()
            self.assertTrue(wifi_live.unshown())
            answer = True
            self.assertEqual((wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), wifi_live.keys(wifi_live.PROC, str(own))), ("unseen", None))
            for answer in (False, None):
                self.assertIsNone(wifi_live.keys(wifi_live.PROC, str(own), "wlan0"), answer)
        # the words spark-shell reads
        self.running(("wpa_supplicant", mine, 0o077))
        said = subprocess.run([sys.executable, "-B", str(REPO / "lib/wifi_live.py"), "keys", wifi_live.PROC, str(own)], capture_output=True, text=True)
        self.assertEqual((said.returncode, said.stdout, said.stderr), (0, "closed\n", ""))
        said = subprocess.run([sys.executable, "-B", str(REPO / "lib/wifi_live.py"), "keys", wifi_live.PROC, str(own), "wlan1"], capture_output=True, text=True,
                              env=dict(os.environ, SPARK_SHELL_ROOT=base.name))   # no service of this machine is asked
        self.assertEqual((said.returncode, said.stdout, said.stderr), (0, "closed\n", ""), "a service named for no radio runs any")
        said = subprocess.run([sys.executable, "-B", str(REPO / "lib/wifi_live.py"), "acl", str(own)], capture_output=True, text=True)
        self.assertEqual((said.returncode, said.stdout, said.stderr), (0, "none\n", ""))


class KeysFolder(unittest.TestCase):
    """spark-shell on, off and check: the default ACL on wpa_supplicant's own folder (src/devices.sh)."""
    SCRIPT = r"""set -eu
T=$1; ROOT=$T/root; OS=$4; TMP=$T/tmp; STATE_DIR=$T/state; CONFIG_DIR=$T/config; REPO=$2; TAB=$(printf '\t'); BAR_SYS=$T/sys
SPARK_SHELL_ROOT=$ROOT; export SPARK_SHELL_ROOT   # as the suite runs: a service's socket is looked for under it, never this machine's
MODE=$5; acting=0; todo=0; fails=0
mkdir_private() { [ -d "$1" ] || (umask 077 && mkdir -p "$1"); }
row() { printf 'row %s %s: %s\n' "$1" "$2" "${3:-}"; }
ok() { printf 'ok %s: %s\n' "$1" "$2"; }
need() { [ "$MODE" != dry ] || { printf 'would %s: %s\n' "$1" "$2"; return 1; }; }
seat_root() { printf 'asked %s\n' "$1"; }
root_do() { printf '%s\n' "$1" >> "$T/root.log"; "$@"; }
eval "$(sed -n '/^root_wrote() {/,/^}/p' "$REPO/src/core.sh")"   # the real one (src/core.sh, which this harness does not load): what on's closing list records
chk() { printf 'chk %s %s: %s%s\n' "$1" "$2" "$3" "${4:+ -- $4}"; }
bar_wireless() { cat "$T/radio" 2>/dev/null || :; }   # this machine's radios, as src/bar.sh lists them
python3() {   # the real one, but a look a test answers itself ($T/says-keys, $T/says-acl), and none at all ($T/no-python)
    _look=${3:-}; [ "${2:-}" != -I ] || _look=${4:-}   # python3 -B -I SCRIPT LOOK: the shell starts it isolated
    case $_look in keys|acl)
        [ ! -e "$T/no-python" ] || return 127
        [ ! -e "$T/says-$_look" ] || { cat "$T/says-$_look"; return 0; } ;;
    esac
    command python3 "$@"
}
. "$REPO/src/devices.sh"
"$3"
"""
    LINUX = hasattr(os, "setxattr")   # default ACLs as Linux keeps them: elsewhere no folder is called closable
    SET = LINUX   # and this filesystem takes one

    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.base = Path(base.name).resolve()
        self.folder = self.base / "root/etc/wpa_supplicant"
        for folder in (self.folder, self.base / "root/proc/1", self.base / "tmp", self.base / "state"):
            folder.mkdir(parents=True)
        (self.base / "root/proc/1/comm").write_text("init\n")   # root's first process, shown as on a stock machine
        self.file = self.folder / "wpa_supplicant.conf"
        self.file.write_text("")
        self.file.chmod(0o600)
        self.folder.chmod(0o755)
        if self.SET:
            try:
                os.setxattr(self.base / "tmp", wifi_live.ACL, wifi_live.OWNER_ONLY)
            except OSError:
                self.SET = False   # this filesystem takes no ACL

    def service(self, words=None, umask=0o022):
        entry = self.base / "root/proc/100"
        entry.mkdir(exist_ok=True)
        (entry / "comm").write_text("wpa_supplicant\n")
        (entry / "cmdline").write_bytes(b"".join(w.encode() + b"\0" for w in ["wpa_supplicant", *(words or "-M -c %s" % self.file).split()]))
        (entry / "status").write_text("Name:\twpa_supplicant\nUmask:\t%04o\nUid:\t0\t0\t0\t0\nGid:\t0\t0\t0\t%d\n" % (umask, made_group()))

    def says(self, look, word=None):
        """A look the test answers itself (keys, acl), or the real one again with no word."""
        (self.base / ("says-" + look)).unlink(missing_ok=True)
        if word is not None:
            (self.base / ("says-" + look)).write_text(word + "\n")

    def step(self, name, system="Linux", mode="apply"):
        got = subprocess.run(["sh", "-c", self.SCRIPT, "keys", str(self.base), str(REPO), name, system, mode],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual((got.returncode, got.stderr), (0, ""), got.stdout)
        return got.stdout.splitlines()

    def asked_root(self):
        log = self.base / "root.log"
        return log.read_text().split() if log.exists() else []

    def made(self):
        """The mode of a file made in the folder as the service makes its new one: under a umask of 022, asking for 0666."""
        before = os.umask(0o022)
        try:
            os.close(os.open(self.folder / "made.tmp", os.O_WRONLY | os.O_CREAT, 0o666))
        finally:
            os.umask(before)
        mode = stat.S_IMODE((self.folder / "made.tmp").stat().st_mode)
        (self.folder / "made.tmp").unlink()
        return mode

    def test_on_sets_the_acl_where_a_save_would_open_the_keys_and_off_takes_it_back(self):
        # A stock wpa_supplicant (umask 022) and a file its admin closed: without this a joined network lasts
        # until the service restarts, as the save that would keep it would also show every account its key.
        self.service()
        self.assertEqual(self.step("wifi_keys_check"), [
            "chk wifi warn: a Wi-Fi network you join lasts until wpa_supplicant restarts: saving it %s open the file of keys "
            "to other accounts -- %s" % (("would", "spark-shell on desktop") if self.LINUX else
                                         ("could", "keep its one file in /etc/wpa_supplicant, then spark-shell on desktop"))])
        self.assertEqual(self.step("wifi_keys_apply", mode="dry")[0].split(":")[0] if self.LINUX else "would wifi", "would wifi")
        self.assertEqual((self.asked_root(), self.made()), ([], 0o644), "a dry run changes nothing")
        if not self.LINUX:
            self.assertEqual((self.step("wifi_keys_apply"), self.asked_root()), ([], []), "nothing to set here: nothing asked")
            return
        if not self.SET:
            # a filesystem that takes no ACL: said, with what it means, and no record of a thing not done
            self.assertEqual(self.step("wifi_keys_apply"), ["asked on", "row todo wifi: /etc/wpa_supplicant takes no default ACL here: "
                                                            "a Wi-Fi network you join lasts until wpa_supplicant restarts"])
            self.assertFalse((self.base / "state/wifi.keys").exists())
            return
        said = self.step("wifi_keys_apply")
        self.assertEqual(said, ["asked on", "ok wifi: a Wi-Fi network you join is saved, its key closed to other accounts (/etc/wpa_supplicant)"])
        self.assertEqual(self.asked_root(), ["python3"], "set as root, and by nothing else")
        self.assertEqual(wifi_live.default_acl(self.folder), wifi_live.OWNER_ONLY, "the shell sets the ACL the save rule knows as ours")
        self.assertEqual((self.made(), stat.S_IMODE(self.folder.stat().st_mode), stat.S_IMODE(self.file.stat().st_mode)),
                         (0o600, 0o755, 0o600), "a new file is root's alone; the folder and the file are as they were")
        self.assertTrue((self.base / "state/wifi.keys").exists())
        with patch.object(wifi_live, "PROC", str(self.base / "root/proc")):
            self.assertEqual(wifi_live.standing(wifi_live.services(None))[0], "closed", "the save is made from here on")
        # again: said, with no root asked; check agrees
        self.assertEqual(self.step("wifi_keys_apply"), ["ok wifi: a Wi-Fi network you join is saved, its key closed to other accounts (/etc/wpa_supplicant)"])
        self.assertEqual(self.asked_root(), ["python3"])
        self.assertEqual(self.step("wifi_keys_check"), ["chk wifi ok: a Wi-Fi network you join is saved, its key closed to other accounts"])
        # off: by the record, the ACL goes and a new file takes its maker's umask again
        self.assertEqual(self.step("wifi_keys_off", mode="dry")[0].split(":")[0], "would wifi")
        self.assertEqual(self.step("wifi_keys_off"), ["asked off", "row ok wifi: files made in /etc/wpa_supplicant take their maker's umask again"])
        self.assertEqual((wifi_live.default_acl(self.folder), self.made(), (self.base / "state/wifi.keys").exists()), (None, 0o644, False))
        self.assertEqual(self.step("wifi_keys_off"), [], "nothing recorded: nothing done")

    def test_an_acl_that_is_not_the_one_on_set_is_its_admins(self):
        if not self.SET:
            self.skipTest("default ACLs as Linux keeps them")
        self.service()
        mine = Opens.acl((1, 7), (4, 5), (0x20, 5))
        os.setxattr(self.folder, wifi_live.ACL, mine)
        self.assertEqual((self.step("wifi_keys_apply"), self.asked_root()), ([], []), "a folder with an ACL of its own is left")
        self.assertEqual(wifi_live.default_acl(self.folder), mine)
        # set by on, then changed by the admin: off drops its record and leaves the ACL
        os.removexattr(self.folder, wifi_live.ACL)
        self.step("wifi_keys_apply")
        os.setxattr(self.folder, wifi_live.ACL, mine)
        self.assertEqual(self.step("wifi_keys_off"), [])
        self.assertEqual((wifi_live.default_acl(self.folder), (self.base / "state/wifi.keys").exists()), (mine, False))

    def test_off_takes_back_only_the_acl_it_looks_at_and_drops_no_record_it_could_not_check(self):
        if not self.SET:
            self.skipTest("default ACLs as Linux keeps them")
        self.service()
        self.step("wifi_keys_apply")
        record, mine = self.base / "state/wifi.keys", Opens.acl((1, 7), (4, 5), (0x20, 5))
        # no look (python3 gone from this login): that read as "not ours", and the record went, the ACL left for good
        (self.base / "no-python").write_text("")
        self.assertEqual((self.step("wifi_keys_off"), record.exists(), wifi_live.default_acl(self.folder)), ([], True, wifi_live.OWNER_ONLY))
        (self.base / "no-python").unlink()
        # the ACL its admin set between the look and the password: root took away whatever was there
        os.setxattr(self.folder, wifi_live.ACL, mine)
        self.says("acl", "ours")
        self.assertEqual(self.step("wifi_keys_off"), ["asked off"])
        self.assertEqual((wifi_live.default_acl(self.folder), record.exists()), (mine, False), "its admin's now: left, and no longer recorded")
        self.says("acl")
        # a dry run drops no record either
        os.removexattr(self.folder, wifi_live.ACL)
        record.write_text("")
        self.assertEqual((self.step("wifi_keys_off", mode="dry"), record.exists()), ([], True))
        self.assertEqual((self.step("wifi_keys_off"), record.exists()), ([], False), "none there: nothing of this code's is left")

    def test_what_on_and_check_say_of_each_state_of_the_keys(self):
        self.service()
        self.file.chmod(0o644)
        (self.base / "radio").write_text("wlan0\n")   # the radio is named to the look, and the real look still answers
        self.assertEqual(self.step("wifi_keys_check")[0].split(" -- ")[0], "chk wifi warn: every account on this machine can read wpa_supplicant's file of Wi-Fi keys")
        self.file.chmod(0o600)
        saved = "a Wi-Fi network you join lasts until wpa_supplicant restarts: "
        for word, row in (
                ("fixed", "chk wifi ok: " + saved + "its file takes no changes (update_config)"),
                ("noacl", "chk wifi warn: " + saved + "saving it would open the file of keys to other accounts, and /etc/wpa_supplicant "
                          "takes no default ACL -- start wpa_supplicant with umask 077"),
                ("exposed\t", "chk wifi warn: every account on this machine can read wpa_supplicant's file of Wi-Fi keys -- close it to "
                              "other accounts (chmod 600, as root), then spark-shell on desktop"),
                ("exposed\t/etc/wpa_supplicant/wpa_supplicant.conf", "chk wifi warn: every account on this machine can read wpa_supplicant's file of "
                 "Wi-Fi keys -- close it (sudo chmod 600 /etc/wpa_supplicant/wpa_supplicant.conf), then spark-shell on desktop"),
                ("left\t/etc/wpa_supplicant/wpa_supplicant.conf.tmp", "chk wifi warn: a file left beside wpa_supplicant's file of Wi-Fi keys would open "
                 "the keys to other accounts at the next save -- remove it (sudo rm /etc/wpa_supplicant/wpa_supplicant.conf.tmp), then spark-shell on desktop"),
                ("left\t", "chk wifi warn: a file left beside wpa_supplicant's file of Wi-Fi keys would open the keys to other accounts at the "
                           "next save -- remove the .tmp beside it (as root), then spark-shell on desktop"),
                ("unseen", "chk wifi warn: " + saved + "this account is not shown its process, so a save is not known to keep the keys closed -- "
                           "let this account see other accounts' processes (the gid option of /proc's hidepid)")):
            with self.subTest(word):
                self.says("keys", word)
                self.assertEqual(self.step("wifi_keys_check"), [row])
                # on: nothing to set for any of them, so no root asked
                self.assertEqual((self.step("wifi_keys_apply"), self.asked_root()), ([], []))
        self.says("keys")

    def test_nothing_is_asked_where_the_keys_stay_closed_or_no_folder_is_the_services_own(self):
        self.service(umask=0o077)
        self.assertEqual((self.step("wifi_keys_apply"), self.asked_root()), ([], []), "the service's own umask keeps the file closed")
        self.assertEqual(self.step("wifi_keys_check"), ["chk wifi ok: a Wi-Fi network you join is saved, its key closed to other accounts"])
        other = self.base / "root/etc/wpa.conf"
        other.write_text("")
        other.chmod(0o600)
        self.service("-i wlan0 -c %s" % other)
        self.assertEqual((self.step("wifi_keys_apply"), self.asked_root()), ([], []), "a file in /etc itself: that folder is never changed")
        self.assertEqual(self.step("wifi_keys_check"), [
            "chk wifi warn: a Wi-Fi network you join lasts until wpa_supplicant restarts: saving it could open the file of keys "
            "to other accounts -- keep its one file in /etc/wpa_supplicant, then spark-shell on desktop"])
        self.assertIsNone(wifi_live.default_acl(self.base / "root/etc"))
        # a file every account reads now: its admin's to close, with the command; on changes nothing
        self.service()
        self.file.chmod(0o644)
        self.assertEqual(self.step("wifi_keys_check"), [
            "chk wifi warn: every account on this machine can read wpa_supplicant's file of Wi-Fi keys -- close it (sudo chmod 600 %s), "
            "then spark-shell on desktop" % self.file])
        self.assertEqual((self.step("wifi_keys_apply"), self.asked_root(), stat.S_IMODE(self.file.stat().st_mode)), ([], [], 0o644))
        self.file.chmod(0o600)
        # no wpa_supplicant with a file (NetworkManager's, iwd, none): no row, nothing asked
        self.service("-u -s")
        self.assertEqual((self.step("wifi_keys_apply"), self.step("wifi_keys_check"), self.asked_root()), ([], [], []))
        self.service()
        self.assertEqual((self.step("wifi_keys_apply", system="Darwin"), self.step("wifi_keys_check", system="Darwin")), ([], []))


class Language(unittest.TestCase):
    """A refusal and a receipt are said in the person's language; with none set they are the English the code is written in."""
    SAID = ("import sys; sys.path.insert(0, sys.argv[1]); import network, wifi_live, wifi_profiles\n"
            "print(wifi_profiles.Refused('join a network from a live native Wi-Fi session'))\n"
            "print(wifi_live.KEPT)\n"
            "print(wifi_live.UNKEPT[wifi_live.FIXED])\n"
            "print(network.spoken('native network settings applied to eth0; set DNS explicitly for this static connection'))\n")

    def said(self, **language):
        environment = {k: v for k, v in os.environ.items()
                       if k not in ("SPARK_UI_LANG", "SPARK_LANG", "SPARK_LANG_DIR", "LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")}
        done = subprocess.run([sys.executable, "-I", "-c", self.SAID, str(REPO / "lib")], env={**environment, **language},
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_spanish_is_said_in_spanish(self):
        self.assertEqual(self.said(SPARK_UI_LANG="es"), [
            "únete a una red desde una sesión wi-fi nativa en vivo",
            "red wi-fi elegida conectada y guardada",
            "red wi-fi elegida conectada; wpa_supplicant la conserva hasta que se reinicie, porque su archivo no admite cambios",
            "ajustes de red nativos aplicados a eth0; define el DNS de forma explícita para esta conexión estática"])

    def test_portuguese_has_every_sentence_too(self):
        english = self.said()
        for now, was in zip(self.said(SPARK_UI_LANG="pt_BR"), english):
            self.assertNotEqual(now, was)

    def test_no_language_is_english(self):
        self.assertEqual(self.said(), [
            "join a network from a live native Wi-Fi session",
            "selected Wi-Fi network connected and saved",
            "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, as its file takes no changes",
            "native network settings applied to eth0; set DNS explicitly for this static connection"])


if __name__ == "__main__":
    unittest.main()
