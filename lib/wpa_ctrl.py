#!/usr/bin/env python3
"""wpa_supplicant over its control socket, the interface wpa_cli itself uses.

Every stock service offers this socket to its admin group. Its D-Bus interface
needs a start option and a bus policy most services do not carry, so the Wi-Fi
code reaches this module through the same few calls it makes on a bus. Requests
and events use separate sockets: a reply is never taken for an event. Only
public network fields are read; a key is written once and never read back.
"""
import errno
import os
from pathlib import Path
import re
import socket
import stat
import tempfile
import threading
import time

SERVICE = "fi.w1.wpa_supplicant1"
ROOT = "/fi/w1/wpa_supplicant1"
INTERFACE = SERVICE + ".Interface"
BSS = SERVICE + ".BSS"
PROPERTIES = "org.freedesktop.DBus.Properties"
# A test's stand-in for / (the suite sets it for every root path): its sockets, never this machine's service.
SYSTEM = os.environ.get("SPARK_SHELL_ROOT", "").rstrip("/")
DIRECTORIES = (SYSTEM + "/run/wpa_supplicant", SYSTEM + "/var/run/wpa_supplicant")
CLIENT = "/tmp"   # where wpa_cli binds its own socket: a service that answers wpa_cli can answer there
OWNERS = (0,)   # the service's socket is root's
PUBLIC = ("ssid", "bssid", "id_str", "key_mgmt", "scan_ssid", "disabled", "priority")
# Authentication suites of the RSN element (00-0F-AC) and the WPA one (00-50-F2), named as the service names them.
RSN_SUITES = {1: "wpa-eap", 2: "wpa-psk", 3: "wpa-ft-eap", 4: "wpa-ft-psk", 5: "wpa-eap-sha256", 6: "wpa-psk-sha256",
              8: "sae", 9: "ft-sae", 11: "wpa-eap-suite-b", 12: "wpa-eap-suite-b-192", 13: "wpa-ft-eap-sha384",
              14: "wpa-fils-sha256", 15: "wpa-fils-sha384", 16: "wpa-ft-fils-sha256", 17: "wpa-ft-fils-sha384",
              18: "owe", 24: "sae-ext-key", 25: "ft-sae-ext-key"}
WPA_SUITES = {0: "wpa-none", 1: "wpa-eap", 2: "wpa-psk"}


class Failed(Exception):
    """The service did not carry out a request; a denial is named as a bus names one."""
    def __init__(self, message, denied=False):
        super().__init__(message)
        self.denied = denied

    def get_dbus_name(self):
        return SERVICE + (".PermissionDenied" if self.denied else ".UnknownError")


class types:
    """The value shapes the Wi-Fi code builds for a bus, as plain values."""
    ObjectPath = str
    ByteArray = bytes
    Int32 = int

    @staticmethod
    def Dictionary(value, signature=None):
        return dict(value)


def boot():
    """This boot's identity, where a bus has its own: receipts never outlive it."""
    value = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip().replace("-", "")
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        raise Failed("no boot identity")
    return value


def server(device):
    """The interface's socket and its identity, which changes when the service makes it again."""
    denied = False
    for folder in DIRECTORIES:
        path = os.path.join(folder, device)
        try:
            info = os.stat(path)
        except PermissionError:
            denied = True
            continue
        except OSError:
            continue
        if stat.S_ISSOCK(info.st_mode) and info.st_uid in OWNERS:
            return path, "%d:%d:%d" % (info.st_dev, info.st_ino, info.st_ctime_ns)
    raise Failed("the control socket is unavailable", denied)


def unescape(text):
    """The bytes of a name the service printed: \\xNN, \\\\, \\", \\n, \\r, \\t and \\e."""
    out, i = bytearray(), 0
    while i < len(text):
        if text[i] != "\\" or i + 1 == len(text):
            out += text[i].encode("latin-1")
            i += 1
            continue
        code = text[i + 1]
        if code == "x":
            digits = re.match(r"[0-9a-fA-F]{1,2}", text[i + 2:])
            if not digits:
                raise Failed("an unreadable network name")
            out.append(int(digits[0], 16))
            i += 2 + len(digits[0])
            continue
        if code not in "\\\"nrte":
            raise Failed("an unreadable network name")
        out += {"\\": b"\\", '"': b'"', "n": b"\n", "r": b"\r", "t": b"\t", "e": b"\x1b"}[code]
        i += 2
    return bytes(out)


def suites(body, family, names):
    """The authentication suites in an RSN or WPA element body; none listed means 802.1X."""
    # version, group cipher, pairwise count and list, then the authentication count and list
    if len(body) < 8:
        return ["wpa-eap"]
    at = 8 + 4 * int.from_bytes(body[6:8], "little")
    if len(body) < at + 2:
        return ["wpa-eap"]
    count = int.from_bytes(body[at:at + 2], "little")
    found = []
    for n in range(count):
        suite = body[at + 2 + 4 * n:at + 6 + 4 * n]
        if len(suite) < 4:
            raise Failed("an unreadable access point")
        found.append(names.get(suite[3], "unknown") if suite[:3] == family else "unknown")
    return found


def elements(data):
    """A scan result's public radio elements: authentication suites and mesh."""
    rsn, wpa, mesh, i = None, None, False, 0
    while i + 2 <= len(data):
        tag, size = data[i], data[i + 1]
        body = data[i + 2:i + 2 + size]
        if len(body) < size:
            break
        if tag == 48 and rsn is None:
            rsn = suites(body, b"\x00\x0f\xac", RSN_SUITES)
        elif tag == 221 and wpa is None and body[:4] == b"\x00\x50\xf2\x01":
            wpa = suites(body[4:], b"\x00\x50\xf2", WPA_SUITES)
        elif tag == 114:
            mesh = True
        i += 2 + size
    return rsn or [], wpa or [], mesh


def fields(reply):
    return dict(line.split("=", 1) for line in reply.splitlines() if "=" in line)


def number(path):
    tail = str(path).rsplit("/", 1)[-1]
    if not tail.isdecimal():
        raise Failed("not a native object")
    return tail


class Control:
    """One datagram socket to one interface: a command, then its reply."""
    def __init__(self, device, folder=None):
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", device):
            raise Failed("not an interface name")
        self.path, self.identity = server(device)
        self.lock = threading.Lock()
        self.own = folder is None
        self.folder = folder or self.private()
        self.name = self.sock = None
        try:
            self.open()
        except OSError as exc:
            self.close()
            raise Failed("the control socket did not open", exc.errno in (errno.EACCES, errno.EPERM)) from None

    def open(self):
        self.name = os.path.join(self.folder, os.urandom(6).hex())
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(self.name)
        # Connected: this socket takes datagrams from the service's socket alone.
        self.sock.connect(self.path)

    def drop(self):
        """This socket and its name, gone: a reply sent to it now reaches no one."""
        try:
            if self.sock is not None:
                self.sock.close()
        finally:
            self.sock = None
            try:
                if self.name is not None:
                    os.unlink(self.name)
            except OSError:
                pass
            self.name = None

    @staticmethod
    def private():
        """A folder of this login's own, which the service (root) can still reach to reply."""
        # A hardened unit can hide a login's runtime folder from its service (ProtectHome); it comes last.
        for base in (CLIENT, tempfile.gettempdir(), os.environ.get("XDG_RUNTIME_DIR", "")):
            if base.startswith("/") and len(base.encode()) <= 60 and os.path.isdir(base):
                return tempfile.mkdtemp(prefix="spark-shell-wpa-", dir=base)
        raise Failed("no folder for the control socket")

    def request(self, command, timeout=5):
        """COMMAND's reply. A command may hold a key: it is never kept or logged."""
        data = command if isinstance(command, bytes) else command.encode("utf-8")
        with self.lock:
            try:
                if self.sock is None:
                    self.open()
                self.sock.settimeout(max(.1, min(float(timeout), 15)))
                self.sock.send(data)
                while True:
                    reply = self.sock.recv(65536)
                    if not reply.startswith(b"<"):
                        return reply.decode("latin-1")
            except OSError:
                # A reply carries no name of its command. One that comes after this gave up would be read
                # as the next command's, and every reply after it as the one before: the next command
                # gets a socket of its own.
                self.drop()
                raise Failed("the service did not answer") from None

    def close(self):
        try:
            self.drop()
        finally:
            if self.own:
                try:
                    os.rmdir(self.folder)
                except OSError:
                    pass


class Events(threading.Thread):
    """The attached socket: the service's events in order, and a PING as a mark among them."""
    QUIET = 3   # seconds without a word before a mark asks whether the service is there

    def __init__(self, device, folder, deliver, lost):
        super().__init__(daemon=True)
        self.control = Control(device, folder)
        self.deliver, self.lost = deliver, lost
        self.mark = threading.Condition()
        self.sent = self.seen = 0
        self.ended = self.closed = False
        try:
            if self.control.request("ATTACH") != "OK\n":
                raise Failed("the service gave no events")
            self.sock = self.control.sock   # the attached one, for good: closed under a reader, it ends that reader's wait
            self.sock.settimeout(self.QUIET)
        except BaseException:
            self.control.close()
            raise

    def ping(self):
        with self.mark:
            self.sock.send(b"PING")
            self.sent += 1   # only a mark that left is waited for
            return self.sent

    def run(self):
        quiet = 0
        try:
            while not self.ended:
                try:
                    data = self.sock.recv(65536)
                except socket.timeout:
                    # A service that ended without a word answers no mark either.
                    quiet += 1
                    if quiet > 2:
                        break
                    self.ping()
                    continue
                quiet = 0
                text = data.decode("latin-1")
                if text.startswith("PONG"):
                    with self.mark:
                        self.seen = min(self.seen + 1, self.sent)   # an answer that came late is no later mark's
                        self.mark.notify_all()
                elif text.startswith("<"):
                    event = text[text.find(">") + 1:].strip()
                    if event.startswith("CTRL-EVENT-TERMINATING"):
                        break
                    self.deliver(event)
        except OSError:
            pass
        finally:
            with self.mark:
                self.ended = True
                self.mark.notify_all()
            if not self.closed:
                self.lost()   # the service's end, not this client's own close

    def settle(self, timeout=5):
        """Return once every event the service sent before now has been delivered."""
        deadline = time.monotonic() + timeout
        try:
            mine = self.ping()
        except OSError:
            raise Failed("the service's events ended") from None
        with self.mark:
            while self.seen < mine and not self.ended:
                left = deadline - time.monotonic()
                if left <= 0:
                    self.seen = mine   # a mark that got no answer is given up: the next wait is for its own
                    raise Failed("the service's events stalled")
                self.mark.wait(left)
            if self.ended:
                raise Failed("the service's events ended")

    def close(self):
        """Stop listening. The answer to DETACH wakes the reader, which ends and tells no one."""
        with self.mark:
            self.closed = self.ended = True
            self.mark.notify_all()
        try:
            self.sock.send(b"DETACH")
        except OSError:
            pass
        if self.is_alive() and threading.current_thread() is not self:
            self.join(.2)   # at once when the service answers; a silent one is not waited for
        self.control.close()


class Match:
    def __init__(self, bus, name, callback):
        self.bus, self.name, self.callback = bus, name, callback

    def remove(self):
        self.bus.forget(self.name, self.callback)


class Method:
    def __init__(self, bus, path, interface, method):
        self.bus, self.path, self.interface, self.method = bus, path, interface, method

    def __call__(self, *args, timeout=15, reply_handler=None, error_handler=None):
        try:
            value = self.bus.dispatch(self.path, self.interface, self.method, args, timeout)
        except Exception as exc:
            if error_handler is None:
                raise
            error_handler(exc)
            return None
        if reply_handler is None:
            return value
        reply_handler(*(() if value is None else (value,)))
        return None


class Object:
    def __init__(self, bus, path):
        self.bus, self.path = bus, path

    def get_dbus_method(self, method, interface):
        return Method(self.bus, self.path, interface, method)


class Bus:
    """One interface's control socket, answering the calls the Wi-Fi code makes on a bus.

    Object paths are the service's own shapes: an interface, its Networks by
    block id and its BSSs by scan-result id. The owner is the socket's
    identity, so a restarted service is a new owner.
    """
    def __init__(self, device):
        self.device = device
        self.device_path = ROOT + "/Interfaces/" + device
        self.control = Control(device)
        self.lock = threading.Lock()
        self.receivers = {}
        self.events = None
        self.scanning = False
        try:
            if self.control.request("PING") != "PONG\n":
                raise Failed("the service did not answer")
        except BaseException:
            self.control.close()
            raise

    # --- the bus surface
    def get_name_owner(self, service):
        try:
            return server(self.device)[1]
        except Failed:
            return ""

    def get_object(self, owner, path, introspect=False):
        return Object(self, str(path))

    def add_signal_receiver(self, callback, signal_name=None, dbus_interface=None, bus_name=None, **_):
        with self.lock:
            self.receivers.setdefault(signal_name, []).append(callback)
            if self.events is None:
                self.events = Events(self.device, self.control.folder, self.event, self.gone)
                self.events.start()
        return Match(self, signal_name, callback)

    def forget(self, name, callback):
        with self.lock:
            if callback in self.receivers.get(name, []):
                self.receivers[name].remove(callback)

    def emit(self, name, *args):
        with self.lock:
            callbacks = list(self.receivers.get(name, []))
        for callback in callbacks:
            try:
                callback(*args)
            except Exception:
                pass   # a receiver's own failure is not the service's end: the events go on

    def event(self, text):
        word, _, rest = text.partition(" ")
        signal = {"CTRL-EVENT-NETWORK-ADDED": ("NetworkAdded", "/Networks/"),
                  "CTRL-EVENT-NETWORK-REMOVED": ("NetworkRemoved", "/Networks/"),
                  "CTRL-EVENT-BSS-ADDED": ("BSSAdded", "/BSSs/"),
                  "CTRL-EVENT-BSS-REMOVED": ("BSSRemoved", "/BSSs/")}.get(word)
        value = rest.split(" ", 1)[0]
        if signal and value.isdecimal():
            self.emit(signal[0], self.device_path + signal[1] + value)
        elif word in ("CTRL-EVENT-SCAN-RESULTS", "CTRL-EVENT-SCAN-FAILED"):
            self.scanning = False

    def gone(self):
        self.emit("NameOwnerChanged", SERVICE, self.control.identity, "")
        self.emit("Disconnected")

    def close(self):
        if self.events is not None:
            self.events.close()
        self.control.close()

    # --- requests
    def ask(self, command, timeout):
        return self.control.request(command, timeout)

    def done(self, command, timeout):
        """A change the service confirms; its events are delivered before this returns."""
        reply = self.ask(command, timeout)
        if self.events is not None:
            self.events.settle()
        if reply != "OK\n":
            raise Failed("the service refused the change")

    def status(self, timeout):
        return fields(self.ask("STATUS", timeout))

    def blocks(self, timeout):
        """Every network block's public row; LAST_ID pages past one reply's size."""
        rows, last = [], -1
        while True:
            reply = self.ask("LIST_NETWORKS LAST_ID=%d" % last, timeout)
            page = [line.split("\t") for line in reply.splitlines()[1:]]
            page = [p for p in page if len(p) == 4 and p[0].isdecimal()]
            if not page or int(page[0][0]) <= last:
                return rows
            for block, name, bssid, flags in page:
                raw = unescape(name)
                rows.append({"id": block, "ssid_hex": raw.hex(), "name": raw.decode("utf-8", "replace"), "bssid": bssid,
                             "enabled": "[DISABLED]" not in flags, "current": "[CURRENT]" in flags,
                             "paused": "[TEMP-DISABLED]" in flags})
            last = int(page[-1][0])

    def scanned(self, timeout):
        ids, last = [], -1
        while True:
            reply = self.ask("BSS RANGE=%d- MASK=1" % (last + 1), timeout)
            page = [int(v) for k, v in (line.split("=", 1) for line in reply.splitlines() if "=" in line) if k == "id" and v.isdecimal()]
            page = [n for n in page if n > last]
            if not page:
                return ids
            ids += page
            last = page[-1]

    def bss(self, path, timeout):
        """One scan result: name, address, level, privacy, mode and authentication suites."""
        entry = fields(self.ask("BSS ID-%s MASK=1497" % number(path), timeout))
        try:
            address = bytes.fromhex(entry["bssid"].replace(":", ""))
            capabilities, frequency = int(entry["capabilities"], 16), int(entry["freq"])
            rsn, wpa, mesh = elements(bytes.fromhex(entry.get("ie", "")))
            values = {"SSID": unescape(entry["ssid"]), "BSSID": address, "Signal": int(entry["level"]),
                      "Privacy": bool(capabilities & 0x10)}
        except (KeyError, ValueError):
            # Gone since it was listed, or larger than one reply: not a result to act on.
            raise Failed("the access point is no longer listed") from None
        if frequency > 45000:
            values["Mode"] = {1: "ad-hoc", 2: "personal", 3: "infrastructure"}.get(capabilities & 3, "")
        else:
            values["Mode"] = "ad-hoc" if capabilities & 2 else "mesh" if mesh else "infrastructure"
        values["RSN"] = {"KeyMgmt": rsn}
        values["WPA"] = {"KeyMgmt": wpa}
        return values

    def add(self, values, timeout):
        """A new, disabled block from explicit fields. Any refusal removes it again."""
        allowed = {"ssid", "id_str", "scan_ssid", "bssid", "key_mgmt", "proto", "group", "ieee80211w", "psk", "sae_password"}
        if not isinstance(values, dict) or not set(values) <= allowed or "ssid" not in values:
            raise Failed("not a network this client writes")
        block = self.ask("ADD_NETWORK", timeout).strip()
        if not block.isdecimal():
            raise Failed("the service added no network")
        try:
            # The marker first: a block left by an add that was cut short is known as this client's by it.
            for key, value in sorted(values.items(), key=lambda item: item[0] != "id_str"):
                if self.ask(b"SET_NETWORK " + block.encode() + b" " + key.encode() + b" " + self.written(key, value), timeout) != "OK\n":
                    raise Failed("the service refused a network setting")
        except Exception:
            try:
                self.ask("REMOVE_NETWORK " + block, timeout)
            except Failed:
                pass
            raise
        finally:
            if self.events is not None:
                self.events.settle()
        return self.device_path + "/Networks/" + block

    @staticmethod
    def written(key, value):
        """A field as the service parses it: bytes as hex, text quoted, numbers and words bare."""
        if key in ("scan_ssid", "ieee80211w") and isinstance(value, int) and 0 <= value <= 2:
            return str(value).encode()
        if key == "ssid" and isinstance(value, bytes) and 1 <= len(value) <= 32:
            return value.hex().encode()
        if key == "psk" and isinstance(value, bytes) and len(value) == 32:
            return value.hex().encode()
        if key == "bssid" and isinstance(value, str) and re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", value):
            return value.encode()
        if (key, value) in (("key_mgmt", "NONE"), ("key_mgmt", "WPA-PSK"), ("key_mgmt", "WPA-PSK WPA-PSK-SHA256"), ("key_mgmt", "SAE"),
                            ("proto", "RSN"), ("group", "CCMP")):
            return value.encode()
        if key == "id_str" and isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value):
            return b'"' + value.encode() + b'"'
        if key in ("psk", "sae_password") and isinstance(value, str) and value and not any(ord(c) < 32 or ord(c) == 127 for c in value):
            return b'"' + value.encode("utf-8") + b'"'
        raise Failed("not a network setting this client writes")

    def dispatch(self, path, interface, method, args, timeout):
        path = str(path)
        if (path, interface, method) == (ROOT, SERVICE, "GetInterface"):
            if args != (self.device,):
                raise Failed("another interface")
            return self.device_path
        if path == self.device_path and (interface, method) == (PROPERTIES, "Get") and args[:1] == (INTERFACE,):
            name = args[1]
            if name == "State":
                return self.status(timeout).get("wpa_state", "unknown").lower()
            if name == "CurrentNetwork":
                block = self.status(timeout).get("id", "")
                return self.device_path + "/Networks/" + block if block.isdecimal() else "/"
            if name == "CurrentBSS":
                found = fields(self.ask("BSS CURRENT MASK=1", timeout)).get("id", "")
                return self.device_path + "/BSSs/" + found if found.isdecimal() else "/"
            if name == "Networks":
                return [self.device_path + "/Networks/" + b["id"] for b in self.blocks(timeout)]
            if name == "Scanning":
                return self.scanning
            if name == "BSSs":
                return [self.device_path + "/BSSs/%d" % n for n in self.scanned(timeout)]
        if path.startswith(self.device_path + "/BSSs/") and (interface, method, args) == (PROPERTIES, "GetAll", (BSS,)):
            return self.bss(path, timeout)
        if path == self.device_path and interface == INTERFACE:
            if method == "ListNetworks" and not args:
                return self.blocks(timeout)
            if method == "AddNetwork" and len(args) == 1:
                return self.add(args[0], timeout)
            if method == "Setting" and not args:
                return self.ask("GET update_config", timeout).strip()
            if method == "Scan" and not args:
                # Busy is an answer too: a scan is under way. Its end is an event, so only
                # a client that listens knows one is running. The mark is set before the
                # request: the results can be told before the request's answer is read here.
                self.scanning, accepted = self.events is not None, False
                try:
                    accepted = self.ask("SCAN", timeout).strip() in ("OK", "FAIL-BUSY")
                finally:
                    if not accepted:
                        self.scanning = False
                return accepted and self.events is not None
            if method in ("Disconnect", "SaveConfig", "Reconfigure") and not args:
                return self.done({"Disconnect": "DISCONNECT", "SaveConfig": "SAVE_CONFIG", "Reconfigure": "RECONFIGURE"}[method], timeout)
            block = number(args[0]) if args and str(args[0]).startswith(self.device_path + "/Networks/") else None
            if block is not None and len(args) == 1 and method in ("SelectNetwork", "RemoveNetwork", "EnableNetwork", "DisableNetwork"):
                return self.done({"SelectNetwork": "SELECT_NETWORK ", "RemoveNetwork": "REMOVE_NETWORK ",
                                  "EnableNetwork": "ENABLE_NETWORK ", "DisableNetwork": "DISABLE_NETWORK "}[method] + block, timeout)
            if block is not None and method == "GetNetwork" and len(args) == 2 and args[1] in PUBLIC:
                reply = self.ask("GET_NETWORK %s %s" % (block, args[1]), timeout).strip()
                return None if reply == "FAIL" else reply
            if block is not None and method == "SetNetwork" and len(args) == 3:
                # The few public fields a completed choice changes: no marker in the
                # file, any access point of the network, and the chosen one preferred.
                word = {("id_str", None): "id_str NULL", ("bssid", None): "bssid any"}.get((args[1], args[2]))
                if args[1] == "priority" and isinstance(args[2], int) and 0 <= args[2] < 2 ** 31:
                    word = "priority %d" % args[2]
                if word:
                    return self.done("SET_NETWORK %s %s" % (block, word), timeout)
        raise Failed("not a request this client makes")
