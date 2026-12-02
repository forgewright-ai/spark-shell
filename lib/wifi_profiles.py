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
import subprocess
import sys
import time

NM = "org.freedesktop.NetworkManager"
WPA = "fi.w1.wpa_supplicant1"
IWD = "net.connman.iwd"
PROPERTIES = "org.freedesktop.DBus.Properties"


class Refused(Exception):
    def __init__(self, message, status="failed"):
        super().__init__(message)
        self.status = status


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
            import dbus
            self.dbus = dbus
            self.bus = dbus.SystemBus()
            self.owner = str(self.bus.get_name_owner(self.service))
        except Exception as exc:
            raise Refused("the native Wi-Fi service is unavailable") from exc

    def call(self, path, interface, method, *args):
        try:
            obj = self.bus.get_object(self.owner, path, introspect=False)
            return obj.get_dbus_method(method, interface)(*args, timeout=15)
        except Exception as exc:
            # Native errors and settings can contain private authentication data.
            name = getattr(exc, "get_dbus_name", lambda: "")()
            if name.endswith(("NotAuthorized", "PermissionDenied", "AccessDenied")):
                raise Refused("the native Wi-Fi service denied permission") from exc
            raise Refused("the native Wi-Fi service did not confirm the request", "unconfirmed") from exc

    def get(self, path, interface, name):
        return self.call(path, PROPERTIES, "Get", interface, name)

    def row(self, path, native, name, ssid, security, extra=()):
        return {"id": reference([self.owner, self.device_path, path, native, ssid, security, *extra]),
                "native": str(native), "path": str(path), "name": str(name), "ssid": str(ssid),
                "security": str(security), "connected": False}

    def snapshot(self):
        if str(self.bus.get_name_owner(self.service)) != self.owner:
            raise Refused("the native Wi-Fi service restarted; refresh the networks")
        if self.manager == "nmcli":
            self.device_path = str(self.call("/org/freedesktop/NetworkManager", NM, "GetDeviceByIpIface", self.device))
            permanent = str(self.get(self.device_path, NM + ".Device.Wireless", "PermHwAddress"))
            active = str(self.get(self.device_path, NM + ".Device", "ActiveConnection"))
            active_path = str(self.get(active, NM + ".Connection.Active", "Connection")) if active != "/" else ""
            state = int(self.get(active, NM + ".Connection.Active", "State")) if active != "/" else 0
            paths = self.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections")
            rows = []
            for path in paths:
                settings = self.call(path, NM + ".Settings.Connection", "GetSettings")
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
                row["connected"] = str(path) == active_path and state == 2
                rows.append(row)
            return rows
        if self.manager == "wpa_cli":
            self.device_path = str(self.call("/fi/w1/wpa_supplicant1", WPA, "GetInterface", self.device))
            paths = {str(p) for p in self.get(self.device_path, WPA + ".Interface", "Networks")}
            active = str(self.get(self.device_path, WPA + ".Interface", "CurrentNetwork"))
            state = str(self.get(self.device_path, WPA + ".Interface", "State"))
            try:
                output = subprocess.run(["wpa_cli", "-i", self.device, "list_networks"],
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
                    env={**os.environ, "LC_ALL": "C"}, check=True).stdout
            except (OSError, subprocess.SubprocessError) as exc:
                raise Refused("native Wi-Fi profile discovery failed", "unconfirmed") from exc
            rows = []
            # Network.Properties can include secrets. Read only this public list.
            for line in output.splitlines():
                fields = line.split("\t")
                if len(fields) != 4 or not fields[0].isdecimal():
                    continue
                number, ssid, bssid, _ = fields
                path = self.device_path + "/Networks/" + number
                if path not in paths:
                    raise Refused("native Wi-Fi profiles changed during discovery; refresh the networks")
                row = self.row(path, number, ssid, ssid, "native profile", [bssid])
                row["connected"] = path == active and state == "completed"
                rows.append(row)
            if {r["path"] for r in rows} != paths:
                raise Refused("native Wi-Fi profile discovery was incomplete", "unconfirmed")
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
            row["connected"] = path == active and station.get("State") == "connected"
            rows.append(row)
        return rows

    def selected(self, target):
        matches = [r for r in self.snapshot() if r["id"] == target]
        if len(matches) != 1:
            raise Refused("the selected Wi-Fi profile changed or disappeared; refresh the networks")
        return matches[0]

    def act(self, action, target):
        if action not in ("connect", "disconnect", "forget"):
            raise Refused("choose a supported Wi-Fi profile operation")
        row = self.selected(target)
        if action == "disconnect" and not row["connected"]:
            raise Refused("the selected profile is no longer connected; refresh the networks")
        # A second authoritative read guards selections held while authorizing.
        row = self.selected(target)
        if action == "disconnect" and not row["connected"]:
            raise Refused("the selected connection changed; refresh the networks")
        if self.manager == "nmcli":
            if action == "forget":
                self.call(row["path"], NM + ".Settings.Connection", "Delete")
            elif action == "connect":
                self.call("/org/freedesktop/NetworkManager", NM, "ActivateConnection",
                          self.dbus.ObjectPath(row["path"]), self.dbus.ObjectPath(self.device_path), self.dbus.ObjectPath("/"))
            else:
                active = self.get(self.device_path, NM + ".Device", "ActiveConnection")
                if str(self.get(active, NM + ".Connection.Active", "Connection")) != row["path"]:
                    raise Refused("the selected connection changed; refresh the networks")
                self.call("/org/freedesktop/NetworkManager", NM, "DeactivateConnection", active)
        elif self.manager == "wpa_cli":
            args = [] if action == "disconnect" else [self.dbus.ObjectPath(row["path"])]
            self.call(self.device_path, WPA + ".Interface",
                      {"connect": "SelectNetwork", "disconnect": "Disconnect", "forget": "RemoveNetwork"}[action], *args)
        elif action == "forget":
            self.call(row["path"], IWD + ".KnownNetwork", "Forget")
        elif action == "disconnect":
            self.call(self.device_path, IWD + ".Station", "Disconnect")
        else:
            objects = self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
            paths = [p for p, interfaces in objects.items()
                     if interfaces.get(IWD + ".Network", {}).get("KnownNetwork") == row["path"]
                     and str(interfaces[IWD + ".Network"].get("Device")) == self.device_path]
            if len(paths) != 1:
                raise Refused("that saved network is not uniquely available on this interface")
            self.call(paths[0], IWD + ".Network", "Connect")
        deadline = time.monotonic() + 20
        while True:
            try:
                current = [r for r in self.snapshot() if r["id"] == target]
            except Refused as exc:
                raise Refused("Wi-Fi changed, but native readback was unavailable", "unconfirmed") from exc
            done = not current if action == "forget" else len(current) == 1 and current[0]["connected"] == (action == "connect")
            if done:
                break
            if time.monotonic() >= deadline:
                raise Refused("the native Wi-Fi state did not confirm the request", "unconfirmed")
            time.sleep(.1)
        if action == "forget" and self.manager == "wpa_cli":
            try:
                saved = subprocess.run(["wpa_cli", "-i", self.device, "save_config"], stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=10, check=True)
                if "OK" not in saved.stdout.splitlines():
                    raise ValueError()
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                raise Refused("profile removed from the running manager, but saving the deletion failed", "partial") from exc
        return {"status": "succeeded", "receipt": {"connect": "selected Wi-Fi profile connected",
                "disconnect": "selected Wi-Fi profile disconnected", "forget": "selected Wi-Fi profile removed"}[action]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manager", choices=("nmcli", "wpa_cli", "iwctl"))
    parser.add_argument("device")
    parser.add_argument("action", choices=("list", "connect", "disconnect", "forget"))
    parser.add_argument("target", nargs="?")
    args = parser.parse_args()
    try:
        native = Profiles(args.manager, args.device)
        result = native.snapshot() if args.action == "list" else native.act(args.action, args.target)
        print(json.dumps(result))
        return 0
    except Refused as exc:
        print(json.dumps({"status": exc.status, "receipt": str(exc)}))
        return 1
    except Exception:
        print(json.dumps({"status": "unconfirmed", "receipt": "native Wi-Fi profile discovery was unavailable"}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
