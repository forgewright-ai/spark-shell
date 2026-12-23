#!/usr/bin/env python3
"""Saved Wi-Fi profiles, addressed by their native service and object identity.

Only public settings are inspected. Credentials remain with the native manager
and its authentication agent. Discovery labels never become mutation targets.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
from spark_lang import tr  # noqa: E402

NM = "org.freedesktop.NetworkManager"
WPA = "fi.w1.wpa_supplicant1"
IWD = "net.connman.iwd"
PROPERTIES = "org.freedesktop.DBus.Properties"
# a saved network that NetworkManager or iwd gave up: neither says which of the two it was
UNJOINED = "the selected network did not connect (a changed password, or out of reach?)"



def why_not(mutable, named, station, security, observer):
    """-> the word a network that cannot be joined here says in its row, in a person's terms; empty for one that can."""
    if security == "enterprise":   # first: a path whose mutable does not weigh the security still says it (red, #234)
        return "enterprise"
    if security == "unsupported":
        return "unsupported security"   # WEP, WPA1 alone, OWE
    if mutable:
        return ""
    if not named:
        return "no name"
    if not station:
        return "not an access point"   # ad hoc, mesh: joined another way
    if observer is None:
        return "not ready to join"
    return ""

class Refused(Exception):
    def __init__(self, message, status="failed", native=""):
        super().__init__(tr(message))   # said in the person's language; code reads the status, never these words
        self.status = status
        self.native = native   # the native error's name, where one told why


class Rejected(Refused):
    """The network turned the connection down, as it does for a wrong key."""


class Denied(Refused):
    """The native service does not let this account make the change."""


def restored(back):
    """How a failure's words end. BACK: a connection was in use before, and is again; with none before, nothing is said."""
    return tr("; the previous connection was restored") if back else ""


def ended(native, activation):
    """True once NetworkManager has given ACTIVATION up: its object is deactivated, or gone from the bus."""
    try:
        return int(native.get(activation, NM + ".Connection.Active", "State")) == 4
    except Refused as exc:
        if exc.native.endswith((".UnknownObject", ".UnknownMethod")):
            return True
        raise


def reference(values):
    return "wifi:" + hashlib.sha256(json.dumps(values, sort_keys=True,
                                               separators=(",", ":")).encode()).hexdigest()


class Profiles:
    def __init__(self, manager, device):
        if manager not in ("nmcli", "wpa_cli", "iwctl") or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", device):
            raise Refused("choose a native Wi-Fi interface")
        self.manager, self.device = manager, device
        self.service = {"nmcli": NM, "wpa_cli": WPA, "iwctl": IWD}[manager]
        try:
            if manager == "wpa_cli":
                # The control socket of every stock service, as wpa_cli uses it. The
                # service's bus interface needs a start option and a policy most lack.
                import wpa_ctrl
                self.dbus, self.bus = wpa_ctrl.types, wpa_ctrl.Bus(device)
                self.bus_id, self.owner = wpa_ctrl.boot(), str(self.bus.get_name_owner(self.service))
                return
            import dbus
            self.dbus = dbus
            self.bus = dbus.SystemBus()
            self.bus_id = str(dbus.Interface(self.bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
                                            "org.freedesktop.DBus").GetId(timeout=5))
            if not re.fullmatch(r"[0-9a-f]{32}", self.bus_id):
                raise ValueError()
            self.owner = str(self.bus.get_name_owner(self.service))
        except ImportError as exc:
            raise Refused("Python's D-Bus module is not installed") from exc
        except Exception as exc:
            name = {"nmcli": "NetworkManager", "wpa_cli": "wpa_supplicant", "iwctl": "iwd"}[manager]
            raise Refused(tr("%s did not answer") % name) from exc

    def close(self):
        if self.manager == "wpa_cli":
            self.bus.close()

    def call(self, path, interface, method, *args):
        try:
            obj = self.bus.get_object(self.owner, path, introspect=False)
            return obj.get_dbus_method(method, interface)(*args, timeout=15)
        except Exception as exc:
            # Native errors and settings can contain private authentication data.
            name = getattr(exc, "get_dbus_name", lambda: "")()
            if name.endswith(("NotAuthorized", "PermissionDenied", "AccessDenied")):
                raise Denied("the native Wi-Fi service denied permission") from exc
            raise Refused("the native Wi-Fi service did not confirm the request", "unconfirmed", name) from exc

    def undoing(self, failed=False):
        """A session's executor takes this place: there, a cancelled request's undo is let through."""

    def get(self, path, interface, name):
        return self.call(path, PROPERTIES, "Get", interface, name)

    def row(self, path, native, name, ssid, security, extra=()):
        token = reference([self.bus_id, self.owner, self.device_path, path, native, ssid, security, *extra])
        observer = getattr(self, "observer", None)
        if observer is not None:
            token = observer.reference(token, path)
        return {"id": token,
                "native": str(native), "path": str(path), "name": str(name), "ssid": str(ssid),
                "security": str(security), "connected": False,
                "mutable": self.manager == "nmcli" or observer is not None}

    def snapshot(self):
        observer = getattr(self, "observer", None)
        # Native removal can deliver its lifecycle signal during readback of
        # the completed operation. Discard that whole read and enumerate once
        # more. Native errors never retry, and selected() still checks the
        # original observation version before granting mutation authority.
        for _ in range(2):
            before = observer.version() if observer is not None else None
            rows = self._snapshot()
            if observer is None or before == observer.version():
                return rows
        raise Refused("native Wi-Fi profiles changed during discovery; refresh the networks")

    def around(self, page=False):
        """Public AP observations; equal SSIDs never collapse native targets.

        For a PAGE, a last entry {"kind": "looking"} says a scan is running and no
        network is in reach yet. It is no access point: only a page is given it.
        """
        if self.manager not in ("nmcli", "wpa_cli", "iwctl"):
            raise Refused("native access-point discovery is not available for this manager")
        # An open page asks for a scan. A session's first read waits a moment for it when
        # nothing else is known; a scan still running is said, and a later read has its
        # results. A scan adds and removes results in a burst: read again, a few times,
        # before calling them changed.
        fresh = getattr(self, "observer", None) is not None and not hasattr(self, "looked")
        self.look()
        started, changed = time.monotonic(), 0
        while True:
            rows = self.observed()
            if rows is None:
                changed += 1
                if changed > 5:
                    raise Refused("native access points changed during discovery; refresh the networks")
            else:
                changed = 0
                looking = not any(not row["connected"] for row in rows) and self.looking()
                if not (fresh and looking) or time.monotonic() - started >= 2:
                    return rows + ([{"kind": "looking"}] if looking and page else [])
            time.sleep(.25)

    def look(self):
        """Ask the manager for a fresh scan, at most every half minute.

        The managers scan on their own only while disconnected, so an open page
        asks, as every desktop's does. A scan refused (busy, just done, not
        allowed) leaves the manager's own results: never a failed read.
        """
        if getattr(self, "observer", None) is None or time.monotonic() - getattr(self, "looked", -60) < 30:
            return
        self.looked, self.mark = time.monotonic(), None
        try:
            if self.manager == "nmcli":
                device = str(self.call("/org/freedesktop/NetworkManager", NM, "GetDeviceByIpIface", self.device))
                mark = int(self.get(device, NM + ".Device.Wireless", "LastScan"))
                self.call(device, NM + ".Device.Wireless", "RequestScan", self.dbus.Dictionary({}, signature="sv"))
                self.mark = mark
            elif self.manager == "iwctl":
                self.iwd_device()
                self.call(self.device_path, IWD + ".Station", "Scan")
                self.mark = 0
            else:
                device = str(self.call("/fi/w1/wpa_supplicant1", WPA, "GetInterface", self.device))
                self.mark = 0 if self.call(device, WPA + ".Interface", "Scan") else None
        except Exception:  # whatever the manager answered: the list it already holds is read as before
            pass

    def looking(self):
        """Whether the scan look() asked for is still running, for twenty seconds at most."""
        if getattr(self, "mark", None) is None or time.monotonic() - self.looked > 20:
            return False
        try:
            if self.manager == "nmcli":
                return int(self.get(self.device_path, NM + ".Device.Wireless", "LastScan")) == self.mark
            if self.manager == "iwctl":
                return time.monotonic() - self.looked < .5 or bool(self.iwd_device()[1].get("Scanning"))
            return bool(self.get(self.device_path, WPA + ".Interface", "Scanning"))
        except Exception:
            return False

    def observed(self):
        """One consistent read of the access points, or None when they changed under it."""
        observer = getattr(self, "observer", None)
        before = observer.version() if observer is not None else None
        if str(self.bus.get_name_owner(self.service)) != self.owner:
            raise Refused("the native Wi-Fi service restarted; refresh the networks")
        if self.manager in ("wpa_cli", "iwctl"):
            rows = self.around_wpa(observer) if self.manager == "wpa_cli" else self.around_iwd(observer)
            if observer is not None and before != observer.version():
                return None
            return rows
        self.device_path = str(self.call("/org/freedesktop/NetworkManager", NM, "GetDeviceByIpIface", self.device))
        wireless = NM + ".Device.Wireless"
        permanent = str(self.get(self.device_path, wireless, "PermHwAddress"))
        active = str(self.get(self.device_path, wireless, "ActiveAccessPoint"))
        state = int(self.get(self.device_path, NM + ".Device", "State"))
        paths = self.call(self.device_path, wireless, "GetAllAccessPoints")
        rows = []
        for path in paths:
            # AccessPoint contains public radio data only. Never read network
            # authentication properties or use a display string as an address.
            values = self.call(path, PROPERTIES, "GetAll", NM + ".AccessPoint")
            ssid = bytes(values["Ssid"])
            address = str(values["HwAddress"]).upper()
            if len(ssid) > 32 or not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address):
                raise Refused("native access-point discovery was incomplete", "unconfirmed")
            flags, wpa, rsn = (int(values[key]) for key in ("Flags", "WpaFlags", "RsnFlags"))
            mode = int(values["Mode"])
            security = ("wpa3" if rsn & 0x400 else "wpa2" if rsn & 0x100 else
                        "enterprise" if (wpa | rsn) & 0x200 else
                        "open" if not (flags & 1 or wpa or rsn) else "unsupported")
            modes = (["wpa2"] if rsn & 0x100 else []) + (["wpa3"] if rsn & 0x400 else [])
            if security == "open":
                modes = ["open"]
            row = self.row(path, address, ssid.decode("utf-8", "replace"),
                ssid.decode("utf-8", "replace"), security, [permanent, ssid.hex(), flags, wpa, rsn, mode])
            row.update(id=row["id"].replace("wifi:", "wifi-ap:", 1), kind="access-point",
                       ssid_hex=ssid.hex(), security_modes=modes, strength=max(0, min(100, int(values["Strength"]))),
                       connected=str(path) == active and state == 100,
                       mutable=observer is not None and bool(ssid) and mode == 2
                               and security in ("open", "wpa2", "wpa3"))
            row["why"] = why_not(row["mutable"], bool(ssid), mode == 2, security, observer)
            rows.append(row)
        if observer is not None and before != observer.version():
            return None
        return rows

    def around_wpa(self, observer):
        """wpa_supplicant's BSS objects: SSID, BSSID, signal and key management.

        These are scan results, not network blocks; no network property, which
        can include authentication data, is read here.
        """
        interface = WPA + ".Interface"
        self.device_path = str(self.call("/fi/w1/wpa_supplicant1", WPA, "GetInterface", self.device))
        current = str(self.get(self.device_path, interface, "CurrentBSS"))
        state = str(self.get(self.device_path, interface, "State"))
        rows, gone = [], False
        for path in self.get(self.device_path, interface, "BSSs"):
            try:
                values = self.call(path, PROPERTIES, "GetAll", WPA + ".BSS")
            except Refused:
                # It left the scan results while they were read: not listed.
                gone = True
                continue
            ssid, bssid = bytes(values["SSID"]), bytes(values["BSSID"])
            if len(ssid) > 32 or len(bssid) != 6:
                raise Refused("native access-point discovery was incomplete", "unconfirmed")
            address = ":".join("%02X" % b for b in bssid)
            rsn = sorted(str(k) for k in values.get("RSN", {}).get("KeyMgmt", []))
            wpa = sorted(str(k) for k in values.get("WPA", {}).get("KeyMgmt", []))
            privacy, mode = bool(values.get("Privacy")), str(values.get("Mode", ""))
            modes = (["wpa2"] if {"wpa-psk", "wpa-psk-sha256"} & set(rsn) else []) + (["wpa3"] if "sae" in rsn else [])
            security = ("wpa3" if "sae" in rsn else "wpa2" if modes else
                        "enterprise" if any("eap" in k for k in rsn + wpa) else
                        "open" if not (privacy or rsn or wpa) else "unsupported")
            if security == "open":
                modes = ["open"]
            name = ssid.decode("utf-8", "replace")
            row = self.row(path, address, name, name, security, [self.device, ssid.hex(), privacy, rsn, wpa, mode])
            row.update(id=row["id"].replace("wifi:", "wifi-ap:", 1), kind="access-point",
                       ssid_hex=ssid.hex(), security_modes=modes, key_management=rsn,
                       strength=max(0, min(100, 2 * (int(values.get("Signal", -100)) + 100))),
                       connected=str(path) == current and state == "completed",
                       mutable=observer is not None and bool(ssid) and mode == "infrastructure"
                               and security in ("open", "wpa2", "wpa3"))
            row["why"] = why_not(row["mutable"], bool(ssid), mode == "infrastructure", security, observer)
            rows.append(row)
        if gone:
            self.get(self.device_path, interface, "State")   # a service that ended is an error, not an empty list
        return rows

    def iwd_device(self):
        """iwd's objects and this radio's Device path, Station and address."""
        objects = self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        devices = [str(p) for p, values in objects.items() if values.get(IWD + ".Device", {}).get("Name") == self.device]
        if len(devices) != 1:
            raise Refused("the selected Wi-Fi interface changed; refresh the networks")
        self.device_path = devices[0]
        address = str(objects[self.device_path][IWD + ".Device"].get("Address", "")).upper()
        if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address):
            raise Refused("the native Wi-Fi interface identity is unavailable")
        return objects, objects[self.device_path].get(IWD + ".Station", {}), address

    def around_iwd(self, observer):
        """iwd's networks (one per SSID and security type), strongest first.

        iwd chooses the access point within a network and reports a protected
        personal network as psk, whether it uses WPA2 or WPA3. A network that
        iwd already knows is connected through its saved profile instead.
        """
        objects, station, address = self.iwd_device()
        rows = []
        for path, signal in self.call(self.device_path, IWD + ".Station", "GetOrderedNetworks"):
            network = objects.get(str(path), {}).get(IWD + ".Network")
            if network is None or str(network.get("Device")) != self.device_path:
                raise Refused("native access-point discovery was incomplete", "unconfirmed")
            name, kind = str(network["Name"]), str(network["Type"])
            if not 1 <= len(name.encode("utf-8")) <= 32:
                raise Refused("native access-point discovery was incomplete", "unconfirmed")
            security = {"open": "open", "psk": "psk", "8021x": "enterprise"}.get(kind, "unsupported")
            known = str(network.get("KnownNetwork", "/")) not in ("", "/")
            row = self.row(path, str(path), name, name, security, [address, name.encode("utf-8").hex(), kind])
            row.update(id=row["id"].replace("wifi:", "wifi-ap:", 1), kind="access-point",
                       ssid_hex=name.encode("utf-8").hex(), security_modes=[security], saved=known,
                       strength=max(0, min(100, 2 * (int(signal) // 100 + 100))),
                       connected=str(path) == str(station.get("ConnectedNetwork", "")) and station.get("State") == "connected",
                       mutable=observer is not None and not known and security in ("open", "psk"))
            row["why"] = why_not(row["mutable"] or known, True, True, security, observer)
            rows.append(row)
        return rows

    def interface(self):
        """The observed radio is the target when a hidden SSID is not visible."""
        if self.manager not in ("nmcli", "wpa_cli", "iwctl"):
            raise Refused("native hidden-network configuration is unavailable for this manager")
        observer = getattr(self, "observer", None)
        before = observer.version() if observer is not None else None
        if str(self.bus.get_name_owner(self.service)) != self.owner:
            raise Refused("the native Wi-Fi service restarted; refresh the networks")
        if self.manager == "wpa_cli":
            # wpa_supplicant publishes no permanent address. Its interface
            # object lifetime, watched by the observer, is the radio identity.
            self.device_path = str(self.call("/fi/w1/wpa_supplicant1", WPA, "GetInterface", self.device))
            permanent = self.device
        elif self.manager == "iwctl":
            permanent = self.iwd_device()[2]
        else:
            self.device_path = str(self.call("/org/freedesktop/NetworkManager", NM, "GetDeviceByIpIface", self.device))
            permanent = str(self.get(self.device_path, NM + ".Device.Wireless", "PermHwAddress"))
            if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", permanent):
                raise Refused("the native Wi-Fi interface identity is unavailable")
            permanent = permanent.upper()
        row = self.row(self.device_path, permanent, self.device, "", "", [permanent])
        row.update(id=row["id"].replace("wifi:", "wifi-device:", 1), kind="interface", mutable=observer is not None)
        if observer is not None and before != observer.version():
            raise Refused("the native Wi-Fi interface changed; refresh the networks")
        return row

    def _snapshot(self):
        if str(self.bus.get_name_owner(self.service)) != self.owner:
            raise Refused("the native Wi-Fi service restarted; refresh the networks")
        if self.manager == "nmcli":
            self.device_path = str(self.call("/org/freedesktop/NetworkManager", NM, "GetDeviceByIpIface", self.device))
            permanent = str(self.get(self.device_path, NM + ".Device.Wireless", "PermHwAddress"))
            active = str(self.get(self.device_path, NM + ".Device", "ActiveConnection"))
            active_path = str(self.get(active, NM + ".Connection.Active", "Connection")) if active != "/" else ""
            state = int(self.get(active, NM + ".Connection.Active", "State")) if active != "/" else 0
            paths = self.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections")
            rows, self.denied = [], set()
            for path in paths:
                try:
                    settings = self.call(path, NM + ".Settings.Connection", "GetSettings")
                except Refused as exc:
                    # A denial (status failed): another account's private profile, listed but unreadable here.
                    if exc.status != "failed":
                        raise
                    self.denied.add(str(path))
                    continue
                connection = settings.get("connection", {})
                if connection.get("type") != "802-11-wireless":
                    continue
                if connection.get("interface-name", self.device) not in ("", self.device):
                    continue
                wireless = settings.get("802-11-wireless", {})
                raw_ssid = bytes(wireless.get("ssid", []))
                security = str(settings.get("802-11-wireless-security", {}).get("key-mgmt", "none"))
                row = self.row(path, connection["uuid"], connection["id"], raw_ssid.decode("utf-8", "replace"),
                               security, [raw_ssid.hex(), permanent, str(wireless.get("mode", "infrastructure"))])
                row.update(ssid_hex=raw_ssid.hex(), connected=str(path) == active_path and state == 2,
                           modes={"none": ["open"], "wpa-psk": ["wpa2"], "sae": ["wpa3"], "wpa-eap": ["enterprise"]}.get(security))
                rows.append(row)
            return rows
        if self.manager == "wpa_cli":
            self.device_path = str(self.call("/fi/w1/wpa_supplicant1", WPA, "GetInterface", self.device))
            active = str(self.get(self.device_path, WPA + ".Interface", "CurrentNetwork"))
            state = str(self.get(self.device_path, WPA + ".Interface", "State"))
            rows = []
            # A network block can hold a key. Read only its public list columns.
            for block in self.call(self.device_path, WPA + ".Interface", "ListNetworks"):
                path = self.device_path + "/Networks/" + block["id"]
                row = self.row(path, block["id"], block["name"], block["name"], "native profile",
                               [block["ssid_hex"], block["bssid"]])
                # Its way in is public, as its name is: which access points of that name are this block's.
                ways = set(str(self.call(self.device_path, WPA + ".Interface", "GetNetwork", path, "key_mgmt") or "").split())
                modes = ((["open"] if "NONE" in ways else []) + (["wpa2"] if ways & {"WPA-PSK", "WPA-PSK-SHA256", "FT-PSK"} else [])
                         + (["wpa3"] if ways & {"SAE", "FT-SAE"} else [])
                         + (["enterprise"] if any("EAP" in way or way == "IEEE8021X" for way in ways) else []))
                row.update(ssid_hex=block["ssid_hex"], connected=path == active and state == "completed", modes=modes or None)
                rows.append(row)
            return rows
        objects = self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        devices = [str(p) for p, interfaces in objects.items()
                   if interfaces.get(IWD + ".Device", {}).get("Name") == self.device]
        if len(devices) != 1:
            raise Refused("the selected Wi-Fi interface changed; refresh the networks")
        self.device_path = devices[0]
        station = objects[self.device_path].get(IWD + ".Station", {})
        active = objects.get(station.get("ConnectedNetwork"), {}).get(IWD + ".Network", {}).get("KnownNetwork")
        address = str(objects[self.device_path][IWD + ".Device"].get("Address", ""))
        rows = []
        for path, interfaces in objects.items():
            known = interfaces.get(IWD + ".KnownNetwork")
            if known is None:
                continue
            row = self.row(path, path, known["Name"], known["Name"], known["Type"], [address])
            row.update(ssid_hex=str(known["Name"]).encode("utf-8").hex(),
                       connected=path == active and station.get("State") == "connected",
                       modes={"open": ["open"], "psk": ["psk"], "8021x": ["enterprise"]}.get(str(known["Type"])))
            rows.append(row)
        return rows

    def selected(self, target):
        observer = getattr(self, "observer", None)
        before = observer.version() if observer is not None else None
        rows = ([self.interface()] if isinstance(target, str) and target.startswith("wifi-device:") else
                self.around() if isinstance(target, str) and target.startswith("wifi-ap:") else self.snapshot())
        matches = [r for r in rows if r["id"] == target]
        if len(matches) != 1:
            raise Refused("the selected Wi-Fi profile changed or disappeared; refresh the networks")
        if observer is not None:
            self.selection = (matches[0]["path"], observer.version(matches[0]["path"]))
            if before != observer.version():
                raise Refused("the selected Wi-Fi profile changed; refresh the networks")
        return matches[0]

    def check_selection(self):
        path, version = self.selection
        if self.observer.version(path) != version:
            raise Refused("the selected Wi-Fi profile changed; refresh the networks")

    def act(self, action, target):
        if action not in ("connect", "disconnect", "forget"):
            raise Refused("choose a supported Wi-Fi profile operation")
        row = self.selected(target)
        if row.get("kind") in ("access-point", "interface"):
            raise Refused("a new connection needs the native join operation")
        if not row["mutable"]:
            raise Refused("refresh the networks in a live Wi-Fi session")
        if action == "disconnect" and not row["connected"]:
            raise Refused("the selected profile is no longer connected; refresh the networks")
        # A second authoritative read guards selections held while authorizing.
        row = self.selected(target)
        if action == "disconnect" and not row["connected"]:
            raise Refused("the selected connection changed; refresh the networks")
        receipt = activation = None
        if self.manager != "nmcli":
            receipt = self.standalone(action, row)
        elif action == "forget":
            self.call(row["path"], NM + ".Settings.Connection", "Delete")
        elif action == "connect":
            activation = self.call("/org/freedesktop/NetworkManager", NM, "ActivateConnection",
                      self.dbus.ObjectPath(row["path"]), self.dbus.ObjectPath(self.device_path), self.dbus.ObjectPath("/"))
        else:
            active = self.get(self.device_path, NM + ".Device", "ActiveConnection")
            if str(self.get(active, NM + ".Connection.Active", "Connection")) != row["path"]:
                raise Refused("the selected connection changed; refresh the networks")
            # a property read is a variant, and is sent as one: NetworkManager takes an object path and nothing else
            self.call("/org/freedesktop/NetworkManager", NM, "DeactivateConnection", self.dbus.ObjectPath(str(active)))
        # NetworkManager gives a network 25 seconds, then gives it up: a connect waits for its answer
        deadline = time.monotonic() + (28 if activation else 20)
        while True:
            try:
                current = [r for r in self.snapshot() if r["id"] == target]
            except Refused as exc:
                # NetworkManager removes the old active connection mid-switch, and a read that meets it fails: read
                # again until the deadline, as a join's wait does (v0.192.1). A denied read never comes back.
                if isinstance(exc, Denied) or time.monotonic() >= deadline:
                    raise Refused("Wi-Fi changed, but native readback was unavailable", "unconfirmed") from exc
                time.sleep(.1)
                continue
            if not current and row["path"] in getattr(self, "denied", ()):
                raise Refused("the selected Wi-Fi profile can no longer be read; the change is unconfirmed", "unconfirmed")
            done = not current if action == "forget" else len(current) == 1 and current[0]["connected"] == (action == "connect")
            if done:
                break
            if activation and ended(self, str(activation)):
                raise Refused(UNJOINED)   # NetworkManager then goes back to a network it knows by itself
            if time.monotonic() >= deadline:
                raise Refused("the native Wi-Fi state did not confirm the request", "unconfirmed")
            time.sleep(.1)
        return {"status": "succeeded", "receipt": receipt or {"connect": tr("selected Wi-Fi profile connected"),
                "disconnect": tr("selected Wi-Fi profile disconnected"), "forget": tr("selected Wi-Fi profile removed")}[action]}

    def standalone(self, action, row):
        if getattr(self, "observer", None) is None:
            raise Refused("refresh the networks in a live Wi-Fi session")
        if self.manager == "wpa_cli":
            import wifi_live
            return {"connect": wifi_live.select, "forget": wifi_live.forget, "disconnect": wifi_live.disconnect}[action](self, row)
        if action == "forget":
            self.call(row["path"], IWD + ".KnownNetwork", "Forget")
        elif action == "disconnect":
            self.call(self.device_path, IWD + ".Station", "Disconnect")
        else:
            objects = self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
            choices = [str(p) for p, values in objects.items()
                       if values.get(IWD + ".Network", {}).get("KnownNetwork") == row["path"]
                       and values[IWD + ".Network"].get("Device") == self.device_path]
            if len(choices) != 1:
                raise Refused("the selected Wi-Fi network is unavailable; refresh the networks")
            self.selected(row["id"])
            try:
                self.call(choices[0], IWD + ".Network", "Connect")
            except Refused as exc:
                if exc.native.endswith(".Failed"):
                    raise Refused(UNJOINED) from None   # iwd's answer once the network has turned the connection down
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manager", choices=("nmcli", "wpa_cli", "iwctl"))
    parser.add_argument("device")
    parser.add_argument("action", choices=("list", "around", "interface", "show", "connect", "disconnect", "forget", "join", "hidden", "restore", "show-recovery"))
    parser.add_argument("target", nargs="?")
    parser.add_argument("--ssid")
    parser.add_argument("--security", choices=("open", "wpa2", "wpa3"))
    args = parser.parse_args()
    try:
        if (args.action == "hidden") != (args.ssid is not None and args.security is not None) or (
                args.action != "hidden" and (args.ssid is not None or args.security is not None)):
            raise Refused("hidden-network configuration needs an explicit name and security")
        match = re.fullmatch(r"wifi(?:-ap|-device)?:([0-9a-f]{32}):[0-9a-f]{64}", args.target or "")
        locator = match[1] if match else os.environ.get("SPARK_SHELL_WIFI_SESSION") if args.action in ("list", "around", "interface", "restore", "show-recovery") else None
        if locator:
            from wifi_session import request
            value = {"manager": args.manager, "device": args.device, "action": args.action, "target": args.target}
            if args.action in ("join", "hidden"):
                # Human secure input arrives only on stdin; never accept a
                # credential in argv, the environment or a receipt file.
                password = sys.stdin.buffer.read(4097)
                if len(password) > 4096:
                    raise Refused("the Wi-Fi credential is too large")
                value["password"] = password.removesuffix(b"\n").decode("utf-8")
                if args.action == "hidden":
                    value["network"] = {"name": args.ssid, "security": args.security}
            try:
                result = request(locator, value)
            finally:
                value.pop("password", None)
            print(json.dumps(result))
            return 0 if isinstance(result, list) or "id" in result or result.get("status") == "succeeded" else 1
        if args.action in ("join", "hidden", "restore", "show-recovery"):
            raise Refused("use a live native Wi-Fi session for this operation")
        native = Profiles(args.manager, args.device)
        try:
            result = (native.snapshot() if args.action == "list" else native.around(page=True) if args.action == "around" else
                      native.interface() if args.action == "interface" else
                      native.selected(args.target) if args.action == "show" else native.act(args.action, args.target))
        finally:
            native.close()
        print(json.dumps(result))
        return 0
    except Refused as exc:
        print(json.dumps({"status": exc.status, "receipt": str(exc)}))
        return 1
    except Exception:
        print(json.dumps({"status": "unconfirmed", "receipt": tr("the Wi-Fi networks could not be read")}))   # a page's row, in its words
        return 1


if __name__ == "__main__":
    sys.exit(main())
