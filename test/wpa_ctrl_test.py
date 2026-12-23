#!/usr/bin/env python3
"""wpa_supplicant over its control socket: requests, events and a service that ends.

The service here is a stand-in on a real datagram socket. It takes the commands
wpa_cli sends and gives the replies and events the service gives, for one
station: network blocks, scan results, a file it reads and writes. No radio and
no real key.
"""
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_profiles_test import wifi
sys.modules["wifi_profiles"] = wifi
import wifi_session
import wpa_ctrl

SHIPPED_CLIENT = wpa_ctrl.CLIENT   # read before any test points the client at its own folder

# Made up for these tests: no network's key.
KEYS = {"Home": "synthetic home key", "Work": "synthetic work key", "Cafe": "synthetic cafe key"}
RAW = "ab" * 32   # the Cafe's key again, as the 64 digits of the key itself
CHANGES = ("ADD_NETWORK", "SET_NETWORK", "SELECT_NETWORK", "ENABLE_NETWORK", "DISABLE_NETWORK", "REMOVE_NETWORK",
           "DISCONNECT", "SAVE_CONFIG", "RECONFIGURE")


def shown(data):
    """A name as the service prints it (its printf_encode)."""
    return "".join({34: '\\"', 92: "\\\\", 27: "\\e", 10: "\\n", 13: "\\r", 9: "\\t"}.get(byte)
                   or (chr(byte) if 32 <= byte <= 126 else "\\x%02x" % byte) for byte in data)


def rsn(*suites):
    """An RSN element: CCMP for both ciphers, then the authentication suites 00-0F-AC:N."""
    body = (b"\x01\x00" + b"\x00\x0f\xac\x04" + b"\x01\x00" + b"\x00\x0f\xac\x04" + len(suites).to_bytes(2, "little")
            + b"".join(b"\x00\x0f\xac" + bytes([n]) for n in suites) + b"\x00\x00")
    return bytes([48, len(body)]) + body


def wpa1(*suites):
    """The older WPA element, a vendor one: TKIP, then the authentication suites 00-50-F2:N."""
    body = (b"\x00\x50\xf2\x01" + b"\x01\x00" + b"\x00\x50\xf2\x02" + b"\x01\x00" + b"\x00\x50\xf2\x02"
            + len(suites).to_bytes(2, "little") + b"".join(b"\x00\x50\xf2" + bytes([n]) for n in suites))
    return bytes([221, len(body)]) + body


# What a network asks of a station: its radio elements, the privacy bit, and the ways in.
SECURITY = {"open": (b"", False, {"open"}), "wep": (b"", True, {"wep"}), "wpa1": (wpa1(2), True, {"psk1"}),
            "wpa2": (rsn(2), True, {"psk"}), "wpa2-sha256": (rsn(6), True, {"psk256"}), "wpa3": (rsn(8), True, {"sae"}),
            "mixed": (wpa1(2) + rsn(2, 8), True, {"psk", "sae"}), "enterprise": (rsn(1), True, {"eap"})}


class Service:
    """One station's control interface, its blocks in memory, its file and the access points in reach.

    A block connects when an access point carries its name, takes its way in and
    its key. Choosing a block disables the others in memory; a scan moves to the
    enabled block rated first; the file is written whole from memory and read
    again without a word about the blocks, as the service does.
    """
    def __init__(self, folder, device="wlan0"):
        self.folder, self.device = Path(folder), device
        self.path, self.config = self.folder / device, self.folder / "station.conf"
        self.lock = threading.RLock()
        self.commands, self.monitors = [], []
        self.points, self.blocks, self.file = {}, {}, []
        self.next_point = self.saves = self.edits = 0
        self.update_config, self.page = 1, 50
        self.state, self.current, self.at, self.idle = "INACTIVE", None, None, False
        self.scanning = self.hold_scans = self.broken = self.mute = self.ignore_remove = False
        self.refused, self.force, self.tamper, self.leaving = set(), None, None, None
        self.slow = None   # (COMMAND, SECONDS): its answer comes that much later
        self.config.write_text("0\n")
        self.sock = self.thread = None
        self.running = False

    # --- what a test arranges
    def point(self, ssid, security="wpa2", key=None, level=-50, hidden=False, raw=None, disables=False):
        """An access point in reach -> its scan result's id. DISABLES: it sends Transition Disable to a station that joins."""
        element, privacy, ways = SECURITY[security]
        with self.lock:
            number, self.next_point = self.next_point, self.next_point + 1
            self.points[number] = {"ssid": ssid, "bssid": "02:00:00:00:%02x:%02x" % (number // 256, number % 256),
                                   "freq": 2412 + 5 * (number % 11), "level": level, "ie": element, "privacy": privacy,
                                   "ways": ways, "key": key, "raw": raw, "hidden": hidden, "disables": disables}
            self.tell("CTRL-EVENT-BSS-ADDED %d %s" % (number, self.points[number]["bssid"]))
        return number

    def leave(self, number):
        """An access point goes out of reach, and the connection through it with it."""
        with self.lock:
            address = self.points.pop(number)["bssid"]
            if self.at == number:
                self.current, self.at, self.state = None, None, "DISCONNECTED"
            self.tell("CTRL-EVENT-BSS-REMOVED %d %s" % (number, address))

    def known(self, ssid, key=None, at=None, **fields):
        """A block of the file, as an administrator wrote it; AT is its place among the others."""
        block = {"ssid": ssid, "bssid": None, "id_str": None, "scan_ssid": 0, "key_mgmt": "WPA-PSK" if key else "NONE",
                 "proto": None, "group": None, "ieee80211w": 0, "key": key, "disabled": 0, "priority": 0, **fields}
        self.file.insert(len(self.file) if at is None else at, block)
        return block

    def home(self):
        """A station's file and surroundings: Home and Work saved and in reach, Cafe and the open Park around.

        Home is the stronger, so the station starts on it. -> each access point's scan result by name.
        """
        self.known(b"Home", KEYS["Home"], at=0)
        self.known(b"Work", KEYS["Work"], at=1)
        return {"Home": self.point(b"Home", key=KEYS["Home"], level=-30), "Work": self.point(b"Work", key=KEYS["Work"], level=-60),
                "Cafe": self.point(b"Cafe", key=KEYS["Cafe"], level=-45, raw=bytes.fromhex(RAW)),
                "Park": self.point(b"Park", "open", level=-70)}

    def edit(self, change):
        """The file changed outside the service, after the service read it."""
        with self.lock:
            change()
            self.edits += 1
            self.config.write_text("edited %d\n" % self.edits)
            os.utime(self.config, ns=(self.made + (5 + self.edits) * 10 ** 9,) * 2)

    def start(self):
        """The service starts: its socket, in place of one left behind, then its file as it stands."""
        self.path.unlink(missing_ok=True)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(str(self.path))
        self.sock.settimeout(.02)
        self.made = os.stat(self.path).st_ctime_ns
        os.utime(self.config, ns=(self.made - 5 * 10 ** 9,) * 2)   # read before the socket was made
        with self.lock:
            self.load()
        self.running = True
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()
        return self

    def stop(self, word=True):
        """The service ends with a last word to those listening; or is killed: no word, its socket left behind."""
        if self.thread is None:
            return
        with self.lock:
            if word:
                self.tell("CTRL-EVENT-TERMINATING")
            self.running = False
        self.thread.join()
        self.thread = None
        self.sock.close()
        if word:
            self.path.unlink(missing_ok=True)
        self.monitors.clear()

    def restart(self):
        self.stop()
        time.sleep(.03)   # a socket made again in the same clock tick could pass for the old one
        return self.start()

    def scan(self):
        """Another client's scan, start to results."""
        with self.lock:
            self.scanning = True
            self.tell("CTRL-EVENT-SCAN-STARTED")
            self.found()

    def found(self):
        with self.lock:
            self.scanning = False
            self.tell("CTRL-EVENT-SCAN-RESULTS")
            self.roam()

    def other(self, command):
        """Another client's request; it is not in the log of this client's."""
        with self.lock:
            reply = self.answer(command.encode())
            self.commands.pop()
            return reply

    def changes(self, since=0):
        return [c for c in self.commands[since:] if c.split(" ")[0] in CHANGES]

    def names(self, blocks=None):
        blocks = self.blocks.values() if blocks is None else blocks
        return [b["ssid"].decode() for b in blocks]

    # --- the station
    def load(self):
        self.blocks = {n: dict(block, paused=False) for n, block in enumerate(self.file)}
        self.current = self.at = None
        self.state, self.idle = "DISCONNECTED", False
        self.roam()

    def reach(self, block):
        """(scan result, accepted) for the strongest access point this block would try, or (None, False)."""
        # each way the block names: an access point is tried when it takes one of them, as the service matches them
        ways = {{"NONE": "open", "WPA-PSK": "psk", "WPA-PSK-SHA256": "psk256", "SAE": "sae"}.get(w) for w in block["key_mgmt"].split()}
        way = "open" if "open" in ways else None
        found = [(-point["level"], number) for number, point in self.points.items()
                 if point["ssid"] == block["ssid"] and ways & point["ways"]
                 and (not point["hidden"] or block["scan_ssid"]) and block["bssid"] in (None, point["bssid"])]
        if not found:
            return None, False
        point = self.points[min(found)[1]]
        return min(found)[1], way == "open" or block["key"] is not None and block["key"] in (point["key"], point["raw"])

    def associate(self, number):
        block = self.blocks[number]
        self.current = self.at = None
        point, accepted = (self.force, True) if self.force is not None else self.reach(block)
        self.force = None   # once: the next association is the station's own again
        if point is None:
            self.state = "SCANNING"
        elif not accepted:
            block["paused"], self.state = True, "SCANNING"
            self.tell('CTRL-EVENT-SSID-TEMP-DISABLED id=%d ssid="%s" auth_failures=1 duration=10 reason=WRONG_KEY'
                      % (number, shown(block["ssid"])))
        else:
            self.current, self.at, self.state = number, point, "COMPLETED"
            if block["scan_ssid"]:
                self.points[point]["hidden"] = False   # it answered to its name
            # Transition Disable, as wpa_supplicant 2.10 takes it: a block of SAE whose group list still holds TKIP (its
            # own default) loses it, and the service writes its file whole, by itself, where its file takes changes.
            if self.points[point]["disables"] and block["key_mgmt"] == "SAE" and "TKIP" in (block["group"] or "CCMP TKIP").split():
                block["group"] = "CCMP"
                if self.update_config:
                    self.write()
            self.tell("CTRL-EVENT-CONNECTED - Connection to %s completed [id=%d id_str=]" % (self.points[point]["bssid"], number))

    def write(self):
        """The file, whole from memory."""
        self.file = [{k: v for k, v in self.blocks[n].items() if k != "paused"} for n in sorted(self.blocks)]
        self.saves += 1
        self.config.write_text("%d\n" % self.saves)
        os.utime(self.config, ns=(self.made + 10 ** 9 + self.saves * 10 ** 6,) * 2)

    def roam(self):
        """After a scan or a change: the enabled block rated first (priority, then signal), when it is another."""
        if self.idle:
            return   # DISCONNECT holds until a block is chosen
        rated = []
        for number, block in self.blocks.items():
            point, accepted = self.reach(block)
            if not block["disabled"] and not block["paused"] and point is not None and accepted:
                rated.append((-block["priority"], -self.points[point]["level"], number))
        if rated and min(rated)[2] != self.current:
            self.associate(min(rated)[2])
        elif not rated and self.current is None:
            self.state = "SCANNING" if any(not b["disabled"] for b in self.blocks.values()) else "INACTIVE"

    # --- the wire
    def serve(self):
        while self.running:
            try:
                data, client = self.sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                return
            with self.lock:
                if self.mute or not self.running:
                    continue
                reply = self.answer(data)
                if self.slow is not None and data.startswith(self.slow[0]):
                    time.sleep(self.slow[1])
                if data == b"ATTACH":
                    self.monitors.append(client)
                elif data == b"DETACH" and client in self.monitors:
                    self.monitors.remove(client)
                self.send(reply, client)
                if data == b"SCAN" and reply == "OK\n":
                    # The answer first, then the scan: its start and, unless held, its results.
                    self.tell("CTRL-EVENT-SCAN-STARTED")
                    if not self.hold_scans:
                        self.found()
                if self.leaving is not None and data.startswith(b"BSS RANGE="):
                    self.leave(self.leaving)   # a result that goes between its listing and its read
                    self.leaving = None

    def send(self, text, client):
        try:
            self.sock.sendto(text.encode("utf-8", "surrogateescape"), client)
        except (OSError, TypeError):
            if client in self.monitors:
                self.monitors.remove(client)

    def tell(self, event):
        if self.sock is not None and self.running:
            for client in list(self.monitors):
                self.send("<3>" + event, client)

    def flags(self, number):
        block = self.blocks[number]
        return (("[CURRENT]" if number == self.current else "") + ("[DISABLED]" if block["disabled"] else "")
                + ("[TEMP-DISABLED]" if block["paused"] else ""))

    def result(self, number):
        point = self.points.get(number)
        if point is None:
            return ""   # an empty reply, as the service gives for a result it no longer holds
        name = b"" if point["hidden"] else point["ssid"]
        # The name and rates first and another vendor's element last: the reader walks past them.
        elements = bytes([0, len(name)]) + name + b"\x01\x04\x82\x84\x8b\x96" + point["ie"] + b"\xdd\x05\x00\x10\x18\x02\x00"
        return "id=%d\nbssid=%s\nfreq=%d\ncapabilities=0x%04x\nlevel=%d\nie=%s\nssid=%s\n" % (
            number, point["bssid"], point["freq"], 0x0401 | (0x10 if point["privacy"] else 0), point["level"],
            elements.hex(), shown(name))

    def answer(self, data):
        text = data.decode("utf-8", "surrogateescape")
        word, _, rest = text.partition(" ")
        parts = rest.split(" ", 2)
        # A key's value is never kept, here either.
        self.commands.append("SET_NETWORK %s %s" % (parts[0], parts[1])
                             if word == "SET_NETWORK" and len(parts) == 3 and parts[1] in ("psk", "sae_password") else text)
        block = self.blocks.get(int(parts[0])) if parts[0].isdecimal() else None
        number = int(parts[0]) if block is not None else None
        if text in ("PING", "ATTACH", "DETACH"):
            return "PONG\n" if text == "PING" else "OK\n"
        if text == "STATUS":
            lines = []
            if self.current is not None:
                point = self.points[self.at]
                lines = ["bssid=" + point["bssid"], "freq=%d" % point["freq"], "ssid=" + shown(point["ssid"]),
                         "id=%d" % self.current, "mode=station"]
            return "\n".join(lines + ["wpa_state=" + self.state, "address=02:00:00:00:aa:aa"]) + "\n"
        if text == "GET update_config":
            return str(self.update_config)
        if word == "LIST_NETWORKS":
            last = int(rest[8:]) if rest.startswith("LAST_ID=") else -1
            listed = [n for n in sorted(self.blocks) if n > last][:self.page]
            return "network id / ssid / bssid / flags\n" + "".join("%d\t%s\t%s\t%s\n" % (
                n, shown(self.blocks[n]["ssid"] or b""), self.blocks[n]["bssid"] or "any", self.flags(n)) for n in listed)
        if word == "BSS":
            if rest == "CURRENT MASK=1":
                return "id=%d\n" % self.at if self.at is not None else ""
            ranged = re.fullmatch(r"RANGE=(\d+)- MASK=1", rest)
            if ranged:
                return "".join("id=%d\n" % n for n in [n for n in sorted(self.points) if n >= int(ranged[1])][:self.page])
            one = re.fullmatch(r"ID-(\d+) MASK=1497", rest)   # id, bssid, freq, capabilities, level, ie, ssid (the mask is hexadecimal)
            return self.result(int(one[1])) if one else "FAIL\n"
        if text == "ADD_NETWORK":
            number = max(self.blocks, default=-1) + 1   # one past the highest: a removed block's number comes back
            self.blocks[number] = {"ssid": None, "bssid": None, "id_str": None, "scan_ssid": 0, "key_mgmt": "WPA-PSK",
                                   "proto": None, "group": None, "ieee80211w": 0, "key": None, "disabled": 1, "priority": 0, "paused": False}
            self.tell("CTRL-EVENT-NETWORK-ADDED %d" % number)
            return "%d\n" % number
        if word == "SET_NETWORK":
            return "OK\n" if block is not None and len(parts) == 3 and self.assign(block, parts[1], parts[2]) else "FAIL\n"
        if word == "GET_NETWORK" and block is not None and len(parts) == 2:
            field, value = parts[1], block.get(parts[1])
            if field in ("psk", "sae_password"):
                return "*" if block["key"] is not None else "FAIL\n"
            if field in ("id_str", "ssid"):
                return '"%s"' % (value.decode("utf-8", "replace") if isinstance(value, bytes) else value) if value else "FAIL\n"
            return str(value) if field in ("priority", "disabled", "scan_ssid", "key_mgmt") or value else "FAIL\n"
        if word == "SELECT_NETWORK" and block is not None:
            for other in self.blocks:
                self.blocks[other]["disabled"] = int(other != number)
            block["paused"], self.idle = False, False
            self.associate(number)
            return "OK\n"
        if word == "ENABLE_NETWORK" and block is not None:
            block["disabled"], block["paused"] = 0, False
            if self.current is None:
                self.roam()   # a connection in use is left alone
            return "OK\n"
        if word == "DISABLE_NETWORK" and block is not None:
            block["disabled"] = 1
            if self.current == number:
                # Another network takes over at the next scan, not at once.
                self.current, self.at, self.state = None, None, "DISCONNECTED"
            return "OK\n"
        if word == "REMOVE_NETWORK" and block is not None:
            if self.ignore_remove:
                return "OK\n"
            del self.blocks[number]
            self.tell("CTRL-EVENT-NETWORK-REMOVED %d" % number)
            if self.current == number:
                self.current, self.at, self.state = None, None, "DISCONNECTED"
            return "OK\n"
        if text == "DISCONNECT":
            self.current, self.at, self.state, self.idle = None, None, "DISCONNECTED", True
            self.tell("CTRL-EVENT-DISCONNECTED bssid=00:00:00:00:00:00 reason=3 locally_generated=1")
            return "OK\n"
        if text == "SAVE_CONFIG":
            if not self.update_config:
                return "FAIL\n"
            self.write()
            return "OK\n"
        if text == "RECONFIGURE":
            if self.broken:
                return "FAIL\n"   # a file that does not parse leaves memory as it was
            self.load()
            return "OK\n"
        if text == "SCAN":
            if self.scanning:
                return "FAIL-BUSY\n"
            self.scanning = True
            return "OK\n"
        return "FAIL\n" if word in CHANGES or word == "GET_NETWORK" else "UNKNOWN COMMAND\n"

    def assign(self, block, field, value):
        quoted = len(value) >= 2 and value[0] == value[-1] == '"'
        if field in self.refused:
            return False
        if field == "ssid":
            block["ssid"] = value[1:-1].encode() if quoted else bytes.fromhex(value)
        elif field == "bssid":
            block["bssid"] = None if value == "any" else value
        elif field == "id_str" and (quoted or value == "NULL"):
            block["id_str"] = value[1:-1] if quoted else None
        elif field in ("scan_ssid", "ieee80211w", "priority", "disabled") and value.isdecimal():
            block[field] = int(value)
        elif field in ("key_mgmt", "proto") or field == "group" and set(value.split()) <= {"CCMP", "TKIP"}:
            block[field] = value
        elif field == "psk" and (quoted and 8 <= len(value) - 2 <= 63 or re.fullmatch(r"[0-9a-f]{64}", value)):
            block["key"] = value[1:-1] if quoted else bytes.fromhex(value)   # unquoted: the raw 256-bit key
        elif field == "sae_password" and quoted:
            block["key"] = value[1:-1]
        else:
            return False
        if self.tamper is not None:
            self.tamper(field, block)
        return True


def wired(case):
    """A service, not yet started, and the client pointed at it for this account until CASE ends.

    Its folder is the client's runtime and state home too, and is short: a
    socket's path has about a hundred bytes.
    """
    base = tempfile.gettempdir()
    folder = Path(tempfile.mkdtemp(prefix="w", dir=base if len(base.encode()) <= 40 else "/tmp"))
    case.addCleanup(shutil.rmtree, folder, True)
    service = Service(folder)
    case.addCleanup(service.stop)
    for stub in (patch.object(wpa_ctrl, "DIRECTORIES", (str(folder / "absent"), str(folder))),
                 patch.object(wpa_ctrl, "OWNERS", (os.getuid(),)), patch.object(wpa_ctrl, "boot", lambda: "b" * 32),
                 patch.object(wpa_ctrl, "CLIENT", str(folder)),
                 patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(folder), "XDG_STATE_HOME": str(folder / "state")})):
        stub.start()
        case.addCleanup(stub.stop)
    return service


class Wired(unittest.TestCase):
    def setUp(self):
        self.service = wired(self)
        self.folder = self.service.folder

    def bus(self):
        bus = wpa_ctrl.Bus("wlan0")
        self.addCleanup(bus.close)
        return bus

    def heard(self, bus, *names):
        """Every signal of NAMES as (name, arguments), in the order it arrived."""
        got = []
        for name in names:
            bus.add_signal_receiver(lambda *args, name=name: got.append((name, *args)), signal_name=name)
        return got

    def home(self):
        points = self.service.home()
        self.service.start()
        return points


def ask(bus, method, *args, path=None, interface=wpa_ctrl.INTERFACE):
    return bus.get_object(None, path or bus.device_path).get_dbus_method(method, interface)(*args, timeout=5)


def get(bus, name):
    return ask(bus, "Get", wpa_ctrl.INTERFACE, name, interface=wpa_ctrl.PROPERTIES)


class Requests(Wired):
    def test_state_networks_and_settings_come_in_the_shapes_of_the_bus(self):
        self.home()
        bus = self.bus()
        self.assertEqual(ask(bus, "GetInterface", "wlan0", path=wpa_ctrl.ROOT, interface=wpa_ctrl.SERVICE), bus.device_path)
        self.assertEqual((get(bus, "State"), get(bus, "CurrentNetwork"), get(bus, "CurrentBSS")),
                         ("completed", bus.device_path + "/Networks/0", bus.device_path + "/BSSs/0"))
        self.assertEqual(get(bus, "Networks"), [bus.device_path + "/Networks/0", bus.device_path + "/Networks/1"])
        self.assertEqual(ask(bus, "ListNetworks"), [
            {"id": "0", "ssid_hex": b"Home".hex(), "name": "Home", "bssid": "any", "enabled": True, "current": True, "paused": False},
            {"id": "1", "ssid_hex": b"Work".hex(), "name": "Work", "bssid": "any", "enabled": True, "current": False, "paused": False}])
        self.assertEqual(ask(bus, "Setting"), "1")
        ask(bus, "Disconnect")
        self.assertEqual((get(bus, "State"), get(bus, "CurrentNetwork"), get(bus, "CurrentBSS")), ("disconnected", "/", "/"))
        self.assertEqual(self.service.changes(), ["DISCONNECT"])

    def test_lists_longer_than_one_reply_are_read_to_their_end(self):
        for n in range(7):
            self.service.known(b"Saved %d" % n, "passphrase %d" % n, disabled=n % 2)
            self.service.point(b"Around %d" % n)
        self.service.page = 3
        self.service.start()
        bus = self.bus()
        self.assertEqual([(b["name"], b["enabled"]) for b in ask(bus, "ListNetworks")],
                         [("Saved %d" % n, not n % 2) for n in range(7)])
        self.assertEqual(get(bus, "BSSs"), [bus.device_path + "/BSSs/%d" % n for n in range(7)])
        self.assertIn("LIST_NETWORKS LAST_ID=5", self.service.commands)
        self.assertIn("BSS RANGE=6- MASK=1", self.service.commands)

    def test_a_name_is_read_back_as_its_bytes(self):
        names = [b'say "hi"', b"back\\slash", b"tab\there", b"line\nbreak\r", b"\x1b[31mred", "caf\u00e9".encode(),
                 b"\xff\xfe raw", b"\\x41 written out", b"\x012 digits after"]
        for name in names:
            self.service.known(name)
            self.service.point(name, "open")
        self.service.start()
        bus = self.bus()
        self.assertEqual([bytes.fromhex(b["ssid_hex"]) for b in ask(bus, "ListNetworks")], names)
        self.assertEqual([ask(bus, "GetAll", wpa_ctrl.BSS, path=path, interface=wpa_ctrl.PROPERTIES)["SSID"]
                          for path in get(bus, "BSSs")], names)
        for bad in ("\\q", "\\xzz", "\\x"):
            with self.subTest(bad=bad), self.assertRaises(wpa_ctrl.Failed):
                wpa_ctrl.unescape("name" + bad + "more")
        self.assertEqual(wpa_ctrl.unescape("ends with one\\"), b"ends with one\\")

    def test_security_is_read_from_the_radio_elements(self):
        kinds = ("open", "wep", "wpa1", "wpa2", "wpa2-sha256", "wpa3", "mixed", "enterprise")
        for kind in kinds:
            self.service.point(kind.encode(), kind, level=-40)
        self.service.start()
        bus = self.bus()
        seen = {}
        for path in get(bus, "BSSs"):
            values = ask(bus, "GetAll", wpa_ctrl.BSS, path=path, interface=wpa_ctrl.PROPERTIES)
            seen[values["SSID"].decode()] = (values["RSN"]["KeyMgmt"], values["WPA"]["KeyMgmt"], values["Privacy"])
            self.assertEqual((values["Mode"], values["Signal"], len(values["BSSID"])), ("infrastructure", -40, 6))
        self.assertEqual(seen, {"open": ([], [], False), "wep": ([], [], True), "wpa1": ([], ["wpa-psk"], True),
                                "wpa2": (["wpa-psk"], [], True), "wpa2-sha256": (["wpa-psk-sha256"], [], True),
                                "wpa3": (["sae"], [], True), "mixed": (["wpa-psk", "sae"], ["wpa-psk"], True),
                                "enterprise": (["wpa-eap"], [], True)})
        # The same results as the networks code classes them, with what it may join.
        native = wifi.Profiles("wpa_cli", "wlan0")
        self.addCleanup(native.close)
        self.assertEqual({r["name"]: (r["security"], r["security_modes"]) for r in native.around()}, {
            "open": ("open", ["open"]), "wep": ("unsupported", []), "wpa1": ("unsupported", []), "wpa2": ("wpa2", ["wpa2"]),
            "wpa2-sha256": ("wpa2", ["wpa2"]), "wpa3": ("wpa3", ["wpa3"]), "mixed": ("wpa3", ["wpa2", "wpa3"]),
            "enterprise": ("enterprise", [])})

    def test_radio_elements_cut_short_are_never_read_as_open(self):
        self.assertEqual(wpa_ctrl.elements(rsn(2)[:6]), ([], [], False))            # shorter than its own length says
        self.assertEqual(wpa_ctrl.elements(b"\x30\x02\x01\x00"), (["wpa-eap"], [], False))   # a version alone: 802.1X
        self.assertEqual(wpa_ctrl.elements(b"\x30\x0c" + rsn(2)[2:14]), (["wpa-eap"], [], False))   # no suite list: 802.1X too
        with self.assertRaises(wpa_ctrl.Failed):
            wpa_ctrl.elements(b"\x30\x10" + rsn(2)[2:18])                            # a suite count with half a suite
        self.assertEqual(wpa_ctrl.elements(b"\x72\x00" + rsn(8)), (["sae"], [], True))   # a mesh
        self.assertEqual(wpa_ctrl.elements(rsn(99)), (["unknown"], [], False))

    def test_a_result_that_left_while_the_list_was_read_is_not_a_result(self):
        self.home()
        bus = self.bus()
        with self.assertRaisesRegex(wpa_ctrl.Failed, "no longer listed"):
            ask(bus, "GetAll", wpa_ctrl.BSS, path=bus.device_path + "/BSSs/77", interface=wpa_ctrl.PROPERTIES)
        native = wifi.Profiles("wpa_cli", "wlan0")
        self.addCleanup(native.close)
        self.service.leaving = 2
        self.assertEqual([r["name"] for r in native.around()], ["Home", "Work", "Park"])

    def test_a_key_is_written_once_and_never_read_back(self):
        self.home()
        bus = self.bus()
        secret = "synthetic key for this test"
        path = ask(bus, "AddNetwork", {"ssid": b"Cafe", "key_mgmt": "WPA-PSK", "proto": "RSN", "ieee80211w": 1, "group": "CCMP",
                                       "id_str": "c" * 32, "scan_ssid": 0, "bssid": "02:00:00:00:00:02", "psk": secret})
        self.assertEqual(path, bus.device_path + "/Networks/2")
        block = self.service.blocks[2]
        self.assertEqual((block["ssid"], block["key"], block["bssid"], block["id_str"], block["disabled"], block["group"]),
                         (b"Cafe", secret, "02:00:00:00:00:02", "c" * 32, 1, "CCMP"))
        self.assertEqual(self.service.commands.count("SET_NETWORK 2 psk"), 1)
        for field in ("psk", "sae_password", "password", "wep_key0"):
            with self.subTest(field=field), self.assertRaisesRegex(wpa_ctrl.Failed, "not a request"):
                ask(bus, "GetNetwork", path, field)
        self.assertEqual(ask(bus, "GetNetwork", path, "id_str"), '"' + "c" * 32 + '"')
        ask(bus, "SetNetwork", path, "id_str", None)
        self.assertIsNone(ask(bus, "GetNetwork", path, "id_str"))
        self.assertEqual([c for c in self.service.commands if c.startswith("GET_NETWORK")],
                         ["GET_NETWORK 2 id_str", "GET_NETWORK 2 id_str"])
        raw = ask(bus, "AddNetwork", {"ssid": b"Cafe", "psk": bytes.fromhex(RAW)})
        self.assertEqual(self.service.blocks[int(wpa_ctrl.number(raw))]["key"], bytes.fromhex(RAW))

    def test_a_new_block_takes_only_the_fields_and_values_this_client_writes(self):
        self.home()
        bus = self.bus()
        for values in ({"ssid": b"Cafe", "eap": "PEAP"}, {"ssid": b"Cafe", "priority": 9}, {"psk": "no name given"}, "ssid=Cafe"):
            with self.subTest(values=values), self.assertRaises(wpa_ctrl.Failed):
                ask(bus, "AddNetwork", values)
        self.assertEqual(self.service.changes(), [])
        # A value the service would read as more than one field ends the block it was for.
        for values in ({"ssid": b"Cafe", "psk": 'eight chars"\nSET_NETWORK 0 disabled 1'}, {"ssid": b"x" * 33},
                       {"ssid": b"Cafe", "bssid": "any"}, {"ssid": b"Cafe", "key_mgmt": "WPA-EAP"}, {"ssid": b"Cafe", "group": "CCMP TKIP"},
                       {"ssid": b"Cafe", "id_str": "not a marker"}, {"ssid": b"Cafe", "scan_ssid": 7}):
            with self.subTest(values=values), self.assertRaises(wpa_ctrl.Failed):
                ask(bus, "AddNetwork", values)
            self.assertEqual(sorted(self.service.blocks), [0, 1])
        self.assertFalse(self.service.blocks[0]["disabled"])
        self.assertFalse([c for c in self.service.commands if "\n" in c])

    def test_a_reply_that_comes_late_is_never_taken_for_another_commands(self):
        # A reply carries no name of its command. The first client read the next datagram as its answer: after one
        # command gave up, every answer was the command before's, for the session's life.
        self.home()
        bus = self.bus()
        first = bus.control.name
        self.service.slow = (b"STATUS", .3)
        with self.assertRaisesRegex(wpa_ctrl.Failed, "did not answer"):
            bus.status(.1)
        self.service.slow = None
        time.sleep(.4)   # its answer is sent now, to a socket that is gone
        self.assertEqual(ask(bus, "Setting"), "1", "GET update_config's own answer")
        self.assertEqual(bus.status(5)["wpa_state"], "COMPLETED")
        self.assertEqual([b["id"] for b in bus.blocks(5)], ["0", "1"])
        self.assertNotEqual(bus.control.name, first)
        self.assertEqual([p.name for p in Path(bus.control.folder).iterdir()], [Path(bus.control.name).name],
                         "the socket that gave up left nothing behind")

    def test_the_marker_is_the_first_field_a_new_block_is_given(self):
        # A block left by an add that was cut short is known as this client's by its marker alone.
        self.home()
        bus = self.bus()
        ask(bus, "AddNetwork", {"ssid": b"Cafe", "psk": "synthetic key for this test", "key_mgmt": "WPA-PSK", "id_str": "c" * 32})
        changes = self.service.changes()
        self.assertEqual(changes[:2], ["ADD_NETWORK", 'SET_NETWORK 2 id_str "%s"' % ("c" * 32)])

    def test_a_setting_the_service_refuses_removes_the_new_block(self):
        self.home()
        bus = self.bus()
        got = self.heard(bus, "NetworkAdded", "NetworkRemoved")
        self.service.refused = {"ieee80211w"}
        with self.assertRaisesRegex(wpa_ctrl.Failed, "refused a network setting"):
            ask(bus, "AddNetwork", {"ssid": b"Cafe", "ieee80211w": 2, "psk": "synthetic key for this test"})
        self.assertEqual(sorted(self.service.blocks), [0, 1])
        self.assertEqual(self.service.changes()[-1], "REMOVE_NETWORK 2")
        self.assertEqual([name for name, _ in got], ["NetworkAdded", "NetworkRemoved"])

    def test_a_change_is_confirmed_by_the_service_or_it_failed(self):
        self.home()
        bus = self.bus()
        work = bus.device_path + "/Networks/1"
        ask(bus, "SelectNetwork", work)
        self.assertEqual((get(bus, "CurrentNetwork"), self.service.blocks[0]["disabled"]), (work, 1))
        ask(bus, "EnableNetwork", bus.device_path + "/Networks/0")
        ask(bus, "SetNetwork", work, "priority", 4)
        ask(bus, "SetNetwork", work, "bssid", None)
        self.assertEqual((self.service.blocks[1]["priority"], self.service.blocks[0]["disabled"]), (4, 0))
        ask(bus, "SaveConfig")
        self.assertEqual([b["priority"] for b in self.service.file], [0, 4])
        before = len(self.service.commands)
        for method, args in (("SetNetwork", (work, "psk", "another key 123")), ("SetNetwork", (work, "priority", -1)),
                             ("SetNetwork", (work, "priority", "4\nSAVE_CONFIG")), ("SetNetwork", (work, "ssid", None)),
                             ("SelectNetwork", (bus.device_path + "/Networks/x",)), ("SelectNetwork", ("/other/Networks/1",)),
                             ("Terminate", ()), ("RemoveNetwork", ())):
            with self.subTest(method=method, args=args), self.assertRaises(wpa_ctrl.Failed):
                ask(bus, method, *args)
        self.assertEqual(self.service.commands[before:], [], "none of these reached the service")
        with self.assertRaisesRegex(wpa_ctrl.Failed, "refused the change"):
            ask(bus, "RemoveNetwork", bus.device_path + "/Networks/9")
        self.service.update_config = 0
        with self.assertRaisesRegex(wpa_ctrl.Failed, "refused the change"):
            ask(bus, "SaveConfig")
        self.assertEqual(ask(bus, "Setting"), "0")
        with self.assertRaises(wpa_ctrl.Failed):
            ask(bus, "GetInterface", "wlan9", path=wpa_ctrl.ROOT, interface=wpa_ctrl.SERVICE)

    def test_a_block_the_network_turned_down_is_listed_as_set_aside(self):
        self.service.known(b"Cafe", "not the cafe's key")
        self.home()
        bus = self.bus()
        ask(bus, "SelectNetwork", bus.device_path + "/Networks/2")
        listed = {b["name"]: (b["enabled"], b["current"], b["paused"]) for b in ask(bus, "ListNetworks")}
        self.assertEqual(listed, {"Home": (False, False, False), "Work": (False, False, False), "Cafe": (True, False, True)})
        self.assertEqual((get(bus, "State"), get(bus, "CurrentNetwork"), get(bus, "CurrentBSS")), ("scanning", "/", "/"))
        ask(bus, "EnableNetwork", bus.device_path + "/Networks/0")
        self.assertEqual((get(bus, "State"), get(bus, "CurrentNetwork")), ("completed", bus.device_path + "/Networks/0"))

    def test_calls_made_as_the_session_makes_them_answer_through_their_handlers(self):
        self.home()
        bus = self.bus()
        replies, errors = [], []
        method = bus.get_object(None, bus.device_path).get_dbus_method
        method("ListNetworks", wpa_ctrl.INTERFACE)(timeout=5, reply_handler=lambda *v: replies.append(v), error_handler=errors.append)
        method("Disconnect", wpa_ctrl.INTERFACE)(timeout=5, reply_handler=lambda *v: replies.append(v), error_handler=errors.append)
        method("GetNetwork", wpa_ctrl.INTERFACE)(bus.device_path + "/Networks/0", "psk", timeout=5,
                                                 reply_handler=lambda *v: replies.append(v), error_handler=errors.append)
        self.assertEqual((len(replies[0][0]), replies[1]), (2, ()))
        self.assertEqual([e.get_dbus_name() for e in errors], [wpa_ctrl.SERVICE + ".UnknownError"])


class Events(Wired):
    def test_events_arrive_in_order_as_the_signals_of_the_bus(self):
        self.home()
        bus = self.bus()
        got = self.heard(bus, "NetworkAdded", "NetworkRemoved", "BSSAdded", "BSSRemoved")
        with self.service.lock:
            for event in ("CTRL-EVENT-NETWORK-ADDED 5", "CTRL-EVENT-BSS-ADDED 9 02:00:00:00:00:09",
                          "CTRL-EVENT-SCAN-STARTED", "CTRL-EVENT-BSS-REMOVED 9 02:00:00:00:00:09",
                          "CTRL-EVENT-NETWORK-REMOVED 5", "CTRL-EVENT-NETWORK-ADDED not-a-number", "WPS-AP-AVAILABLE"):
                self.service.tell(event)
        bus.events.settle()
        self.assertEqual(got, [("NetworkAdded", bus.device_path + "/Networks/5"), ("BSSAdded", bus.device_path + "/BSSs/9"),
                               ("BSSRemoved", bus.device_path + "/BSSs/9"), ("NetworkRemoved", bus.device_path + "/Networks/5")])

    def test_a_change_returns_only_after_its_events_were_delivered(self):
        self.home()
        bus = self.bus()
        got = self.heard(bus, "NetworkAdded", "NetworkRemoved")
        for turn in range(40):
            path = ask(bus, "AddNetwork", {"ssid": b"Cafe"})
            self.assertEqual(got[-1], ("NetworkAdded", path), "turn %d" % turn)
            ask(bus, "RemoveNetwork", path)
            self.assertEqual(got[-1], ("NetworkRemoved", path), "turn %d" % turn)
        self.assertEqual(len(got), 80)

    def test_a_reply_is_never_taken_for_an_event_nor_an_event_for_a_reply(self):
        self.home()
        bus = self.bus()
        got = self.heard(bus, "BSSAdded")
        for n in range(30):
            self.service.point(b"Burst %d" % n)
            self.assertEqual(get(bus, "State"), "completed")
        bus.events.settle()
        self.assertEqual(len(got), 30)

    def test_a_scan_is_running_from_its_request_to_its_results(self):
        self.home()
        quiet = self.bus()
        self.assertFalse(ask(quiet, "Scan"), "without listening, its end would never be known")
        self.assertFalse(get(quiet, "Scanning"))
        bus = self.bus()
        self.heard(bus, "BSSAdded")
        for turn in range(20):
            self.assertTrue(ask(bus, "Scan"))
            bus.events.settle()
            self.assertFalse(get(bus, "Scanning"), "turn %d" % turn)
        # The results can be delivered before the request's own answer is read: still over.
        answer = bus.ask
        def late(command, timeout):
            reply = answer(command, timeout)
            bus.events.settle()
            return reply
        with patch.object(bus, "ask", late):
            self.assertTrue(ask(bus, "Scan"))
        self.assertFalse(get(bus, "Scanning"))
        with patch.object(bus, "ask", lambda command, timeout: "FAIL\n"):
            self.assertFalse(ask(bus, "Scan"), "refused: none is running")
        self.assertFalse(get(bus, "Scanning"))
        self.service.hold_scans = True
        self.assertTrue(ask(bus, "Scan"))
        self.assertTrue(get(bus, "Scanning"))
        self.assertTrue(ask(bus, "Scan"), "busy: one is under way")
        self.assertEqual(self.service.commands[-2:], ["SCAN", "SCAN"])
        bus.events.settle()
        self.assertTrue(get(bus, "Scanning"))
        self.service.found()
        bus.events.settle()
        self.assertFalse(get(bus, "Scanning"))
        self.assertEqual(self.service.changes(), [], "a scan changes no network")

    def test_a_mark_the_service_never_answered_holds_up_no_later_wait(self):
        # the marks were counted and never set level again: one lost answer stalled every wait after it
        self.home()
        bus = self.bus()
        got = self.heard(bus, "BSSAdded")
        self.service.mute = True
        with self.assertRaisesRegex(wpa_ctrl.Failed, "stalled"):
            bus.events.settle(.3)
        self.service.mute = False
        with self.service.lock:
            self.service.tell("CTRL-EVENT-BSS-ADDED 9 02:00:00:00:00:09")
        bus.events.settle(2)
        self.assertEqual(got, [("BSSAdded", bus.device_path + "/BSSs/9")])
        bus.events.settle(2)

    def test_a_receiver_that_fails_ends_no_events_and_is_no_service_loss(self):
        self.home()
        bus = self.bus()
        def failing(path):
            raise KeyError(path)
        bus.add_signal_receiver(failing, signal_name="BSSAdded")
        got = self.heard(bus, "BSSAdded", "NameOwnerChanged", "Disconnected")
        with self.service.lock:
            self.service.tell("CTRL-EVENT-BSS-ADDED 9 02:00:00:00:00:09")
        path = ask(bus, "AddNetwork", {"ssid": b"Cafe"})
        ask(bus, "RemoveNetwork", path)   # a change the service confirms: its events settle
        self.assertEqual(got, [("BSSAdded", bus.device_path + "/BSSs/9")])
        self.assertTrue(bus.events.is_alive())

    def test_a_receiver_taken_away_hears_nothing_more(self):
        self.home()
        bus = self.bus()
        got = []
        match = bus.add_signal_receiver(lambda path: got.append(path), signal_name="NetworkAdded")
        ask(bus, "AddNetwork", {"ssid": b"One"})
        match.remove()
        ask(bus, "AddNetwork", {"ssid": b"Two"})
        self.assertEqual(got, [bus.device_path + "/Networks/2"])


class Endings(Wired):
    def session(self):
        """The observer the Wi-Fi session keeps on this bus."""
        native = wifi.Profiles("wpa_cli", "wlan0")
        self.addCleanup(native.close)
        native.observer = wifi_session.Lifetime(native, "a" * 32)
        return native

    def wait(self, done, seconds=3):
        deadline = time.monotonic() + seconds
        while not done() and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(done())

    def test_the_owner_changes_when_the_service_makes_its_socket_again(self):
        self.home()
        native = self.session()
        held = native.snapshot()[1]["id"]
        self.assertEqual(native.selected(held)["name"], "Work")
        self.assertEqual(str(native.bus.get_name_owner(wpa_ctrl.SERVICE)), native.owner)
        self.service.restart()
        self.assertNotEqual(str(native.bus.get_name_owner(wpa_ctrl.SERVICE)), native.owner)
        self.wait(lambda: not native.observer.alive)
        with self.assertRaises(wifi_session.SessionEnded):
            native.selected(held)
        fresh = wifi.Profiles("wpa_cli", "wlan0")
        self.addCleanup(fresh.close)
        self.assertNotEqual(fresh.owner, native.owner)
        with self.assertRaises(wifi.Refused):
            fresh.selected(held)
        self.service.stop()
        self.assertEqual(str(native.bus.get_name_owner(wpa_ctrl.SERVICE)), "")
        with self.assertRaisesRegex(wifi.Refused, "service restarted"):
            fresh.snapshot()

    def test_the_services_last_word_ends_the_session(self):
        self.home()
        bus = self.bus()
        got = self.heard(bus, "NameOwnerChanged", "Disconnected", "NetworkAdded")
        self.service.stop()
        self.wait(lambda: len(got) == 2)
        self.assertEqual(got, [("NameOwnerChanged", wpa_ctrl.SERVICE, bus.control.identity, ""), ("Disconnected",)])
        with self.assertRaisesRegex(wpa_ctrl.Failed, "events ended"):
            bus.events.settle()
        with self.assertRaisesRegex(wpa_ctrl.Failed, "did not answer"):
            get(bus, "State")

    def test_a_service_that_goes_silent_ends_the_session(self):
        self.home()
        with patch.object(wpa_ctrl.Events, "QUIET", .05):
            native = self.session()
            time.sleep(.3)
            self.assertTrue(native.observer.alive, "a quiet service that still answers its marks is there")
            self.assertGreater(self.service.commands.count("PING"), 2)
            self.service.mute = True
            self.wait(lambda: not native.observer.alive)
        with self.assertRaises(wifi_session.SessionEnded):
            native.snapshot()

    def test_a_service_killed_without_a_word_ends_the_session(self):
        self.home()
        with patch.object(wpa_ctrl.Events, "QUIET", .05):
            native = self.session()
            self.service.stop(word=False)
            self.assertTrue(self.service.path.exists(), "its socket stays behind, with no one on it")
            self.wait(lambda: not native.observer.alive)
        with self.assertRaises(wifi_session.SessionEnded):
            native.snapshot()

    def test_close_takes_the_sockets_and_their_folder_away_and_tells_no_one(self):
        self.home()
        bus = wpa_ctrl.Bus("wlan0")
        got = self.heard(bus, "Disconnected", "NameOwnerChanged")
        folder = Path(bus.control.folder)
        self.assertEqual(folder.parent, self.folder)
        self.assertEqual(len(list(folder.iterdir())), 2)
        self.assertEqual(oct(folder.stat().st_mode & 0o777), "0o700")
        reader = bus.events
        started = time.monotonic()
        bus.close()
        self.assertLess(time.monotonic() - started, .5)
        self.assertFalse(folder.exists())
        reader.join(2)
        self.assertFalse(reader.is_alive())
        self.assertEqual(got, [])
        self.assertEqual(self.service.commands[-1], "DETACH")
        self.wait(lambda: self.service.monitors == [])
        # A service that answers nothing more is not waited for either.
        late = wpa_ctrl.Bus("wlan0")
        self.heard(late, "Disconnected")
        self.service.mute = True
        started = time.monotonic()
        late.close()
        self.assertLess(time.monotonic() - started, .5)
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name.startswith("spark-shell-wpa-")], [])

    def test_a_first_command_with_no_answer_leaves_no_socket_behind(self):
        self.home()
        self.service.mute = True
        patient = wpa_ctrl.Control.request
        with patch.object(wpa_ctrl.Control, "request", lambda control, command, timeout=5: patient(control, command, .1)):
            with self.assertRaisesRegex(wpa_ctrl.Failed, "did not answer"):
                wpa_ctrl.Bus("wlan0")
            with self.assertRaisesRegex(wpa_ctrl.Failed, "did not answer"):
                wpa_ctrl.Events("wlan0", str(self.folder), lambda event: None, lambda: None)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["station.conf", "wlan0"],
                         "the service's own socket and file, and nothing of the client's")

    def test_only_the_services_own_socket_is_spoken_to(self):
        self.home()
        for name in ("../wlan0", "wlan0/x", "", "x" * 16, "wlan0\n"):
            with self.subTest(name=name), self.assertRaises(wpa_ctrl.Failed):
                wpa_ctrl.Control(name)
        with self.assertRaisesRegex(wpa_ctrl.Failed, "unavailable"):
            wpa_ctrl.Bus("wlan1")
        (self.folder / "wlan2").write_text("a file, not a socket")
        with self.assertRaisesRegex(wpa_ctrl.Failed, "unavailable"):
            wpa_ctrl.Bus("wlan2")
        with patch.object(wpa_ctrl, "OWNERS", (os.getuid() + 1,)), self.assertRaisesRegex(wpa_ctrl.Failed, "unavailable"):
            wpa_ctrl.Bus("wlan0")
        self.assertEqual(self.service.commands, [], "nothing was sent to a socket that is not the service's")
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name.startswith("spark-shell-wpa-")], [])

    def test_under_a_stand_in_root_the_machines_own_service_is_never_looked_for(self):
        # the suite gives every root path a throwaway root: on a machine whose radio has the fixture's name, the page
        # of a test read the real service, and an action of a test would have reached it
        look = "import sys; sys.path.insert(0, sys.argv[1]); import wpa_ctrl; print(*wpa_ctrl.DIRECTORIES, sep=chr(10))"
        def folders(**root):
            env = {k: v for k, v in os.environ.items() if k != "SPARK_SHELL_ROOT"}
            done = subprocess.run([sys.executable, "-I", "-B", "-c", look, str(REPO / "lib")], env={**env, **root},
                                  capture_output=True, text=True, check=True)
            return done.stdout.splitlines()
        system = ["/run/wpa_supplicant", "/var/run/wpa_supplicant"]
        self.assertEqual(folders(), system)
        self.assertEqual(folders(SPARK_SHELL_ROOT=""), system)
        self.assertEqual(folders(SPARK_SHELL_ROOT="/"), system)
        self.assertEqual(folders(SPARK_SHELL_ROOT="/a/stand in"), ["/a/stand in" + folder for folder in system])
        self.assertEqual(folders(SPARK_SHELL_ROOT="/a/stand in/"), ["/a/stand in" + folder for folder in system])

    def test_the_reply_socket_is_made_where_wpa_cli_makes_its_own(self):
        self.home()
        self.assertEqual(SHIPPED_CLIENT, "/tmp", "wpa_cli's own folder, which every packaged service answers in")
        first, later, runtime = (self.folder / name for name in ("first", "later", "runtime"))
        for made in (first, later, runtime):
            made.mkdir()
        with patch.object(wpa_ctrl, "CLIENT", str(first)), patch.object(tempfile, "gettempdir", lambda: str(later)), \
                patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(runtime)}):
            for gone, held in ((None, first), (first, later), (later, runtime)):
                if gone is not None:
                    gone.rmdir()
                control = wpa_ctrl.Control("wlan0")
                try:
                    self.assertEqual(Path(control.folder).parent, held)
                    self.assertEqual(stat.S_IMODE(os.stat(control.folder).st_mode), 0o700, "this account's alone")
                    self.assertEqual(control.request("PING"), "PONG\n")
                finally:
                    control.close()
                self.assertEqual(list(held.iterdir()), [], "nothing is left behind")
            runtime.rmdir()
            with self.assertRaisesRegex(wpa_ctrl.Failed, "no folder"):
                wpa_ctrl.Control("wlan0")

    @unittest.skipIf(os.geteuid() == 0, "root is never refused a folder")
    def test_a_socket_this_account_may_not_use_is_a_denial(self):
        self.home()
        self.folder.chmod(0o000)
        try:
            with self.assertRaises(wpa_ctrl.Failed) as error:
                wpa_ctrl.server("wlan0")
        finally:
            self.folder.chmod(0o700)
        self.assertTrue(error.exception.denied)
        self.assertTrue(error.exception.get_dbus_name().endswith("PermissionDenied"))


if __name__ == "__main__":
    unittest.main()
