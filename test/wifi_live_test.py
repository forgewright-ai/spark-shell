#!/usr/bin/env python3
"""Networks on wpa_supplicant: join, choose, forget, disconnect and undo, as a live session does them.

The client is the real one, on the stand-in service of wpa_ctrl_test. Every
request goes through the session's executor, as the provider's do.
"""
import io
import json
import os
from pathlib import Path
import sys
import time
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
from wpa_ctrl_test import KEYS, RAW, wired

GUEST = "synthetic guest key"
RESTORED = "; the previous connection was restored"


class Clock:
    """wifi_live's clock: a wait passes without its time."""
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def station(case):
    """The stand-in service, not yet started, with wifi_live knowing its file and waiting on a clock."""
    service, clock = wired(case), Clock()
    for stub in (patch.object(wifi_live, "time", clock),
                 patch.object(wifi_live, "config_file", lambda device: str(service.config))):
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

    def test_a_file_changed_outside_is_read_again_before_the_join_is_saved(self):
        self.open()
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))
        self.assertEqual(self.join()["receipt"], wifi_live.KEPT)
        changes = self.service.changes()
        self.ordered(changes, "RECONFIGURE", "ADD_NETWORK", "SELECT_NETWORK 3", "SAVE_CONFIG")
        self.assertEqual(changes.count("RECONFIGURE"), 1)
        self.assertEqual(self.service.names(self.service.file), ["Home", "Work", "Guest", "Cafe"], "the edit is kept, the join added")
        self.assertEqual(self.station(), (3, self.points["Cafe"], [True, True, True, True]))
        # The file is this code's own writing now: the next change reads nothing again.
        fresh = self.since()
        self.ask("forget", self.saved("Guest"))
        self.assertEqual(fresh(), ["REMOVE_NETWORK 2", "SAVE_CONFIG"])

    def test_a_file_the_service_cannot_read_again_is_not_written(self):
        self.open()
        self.service.edit(lambda: None)
        self.service.broken = True
        result = self.join()
        self.assertIn("until it restarts", result["receipt"])
        changes = self.service.changes()
        self.assertEqual((changes[0], "SAVE_CONFIG" in changes, self.service.saves), ("RECONFIGURE", False, 0))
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
        self.assertEqual(self.ask("connect", self.saved("Work")), {"status": "succeeded", "receipt": "selected Wi-Fi profile connected"})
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

    def test_choosing_never_reads_again_or_writes_a_file_changed_outside(self):
        self.open()
        self.service.edit(lambda: self.service.known(b"Guest", GUEST))
        self.ask("connect", self.saved("Work"))
        self.assertEqual(self.service.changes(), ["SELECT_NETWORK 1", "SET_NETWORK 1 priority 1", "ENABLE_NETWORK 0"])
        self.assertEqual((self.service.saves, self.service.names(self.service.file)), (0, ["Home", "Work", "Guest"]))

    def test_a_forgotten_network_is_taken_out_of_the_file(self):
        self.open()
        self.assertEqual(self.ask("forget", self.saved("Work")), {"status": "succeeded", "receipt": "selected Wi-Fi profile removed"})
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
        self.assertEqual(self.ask("forget", held)["receipt"], "selected Wi-Fi profile removed")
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
        self.refused("the selected profile is no longer connected; refresh the networks", "disconnect", self.saved("Work"))
        self.assertEqual(self.ask("disconnect", self.saved("Home")), {"status": "succeeded", "receipt": "selected Wi-Fi profile disconnected"})
        self.assertEqual(self.service.changes(), ["DISCONNECT"])
        self.assertEqual((self.service.state, self.service.names(), self.service.saves), ("DISCONNECTED", ["Home", "Work"], 0))
        self.assertEqual([r["connected"] for r in self.ask("list")], [False, False])
        self.ask("connect", self.saved("Home"))
        self.assertEqual(self.station(), (0, self.points["Home"], [True, True]))

    def test_where_the_file_takes_no_changes_the_receipt_says_what_returns(self):
        self.open()
        self.service.update_config = 0
        self.assertEqual(self.ask("connect", self.saved("Work"))["receipt"], "selected Wi-Fi profile connected")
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


if __name__ == "__main__":
    unittest.main()
