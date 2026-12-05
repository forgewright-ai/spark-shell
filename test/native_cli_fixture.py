#!/usr/bin/env python3
"""Run domain adapters against the shell suite's native command fixtures.

This transport belongs only to tests. It never opens the host's D-Bus or
accepts arbitrary commands; the fake controller keeps the suite's state.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
HOME = Path(os.environ["HOME"])


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "lib" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bluetooth():
    module = load("bluetooth")
    controller = HOME / ".local/bin/bluetoothctl"
    def native(*args):
        return subprocess.check_output([str(controller), *args], text=True).strip()
    def init(self):
        if subprocess.run([str(HOME / ".local/bin/dbus-send")], stdout=subprocess.DEVNULL).returncode:
            raise module.DeviceFailure("the native Bluetooth service is unavailable")
        self.owner, self.bus_id = ":1.7", "a" * 32
        self.bus = SimpleNamespace(get_name_owner=lambda _: self.owner)
        self.dbus = SimpleNamespace(ObjectPath=str, Boolean=bool)
    def objects():
        values = native("show").splitlines()
        if not values or not values[0].startswith("Controller "):
            return {}
        address = values[0].split()[1]
        adapter = "/org/bluez/hci0"
        result = {adapter: {"org.bluez.Adapter1": {"Address": address, "Alias": "fixture adapter",
                                                   "Powered": any("Powered: yes" in line for line in values)}}}
        paired = {line.split()[1] for line in native("devices", "Paired").splitlines()}
        connected = {line.split()[1] for line in native("devices", "Connected").splitlines()}
        for line in native("devices").splitlines():
            _, addr, name = line.split(" ", 2)
            path = adapter + "/dev_" + addr.replace(":", "_")
            result[path] = {"org.bluez.Device1": {"Address": addr, "AddressType": "public", "Adapter": adapter,
                "Alias": name, "Paired": addr in paired, "Trusted": addr in paired, "Connected": addr in connected}}
        return result
    def call(self, path, interface, method, *args):
        if method == "GetManagedObjects":
            return objects()
        if method == "Set":
            if args[1] == "Powered":
                native("power", "on" if args[2] else "off")
            return None
        if method in ("StartDiscovery", "StopDiscovery"):
            return None
        chosen = str(args[0]) if method == "RemoveDevice" else path
        address = chosen.rsplit("/dev_", 1)[1].replace("_", ":")
        native({"Connect": "connect", "Disconnect": "disconnect", "RemoveDevice": "remove"}[method], address)
    module.Devices.__init__, module.Devices.call = init, call
    return module.main()


def wifi():
    manager, device, action, *target = sys.argv[1:]
    if manager == "nmcli":
        return wifi_network_manager(device, action, target)
    # The shell suite's legacy wpa profiles remain discoverable but read-only.
    # Mutations with lifetime observers are covered by the provider/native tests.
    if manager != "wpa_cli":
        print("[]" if action == "list" else json.dumps({"status": "failed", "receipt": "no saved fixture profile"}))
        return 0 if action == "list" else 1
    sys.path.insert(0, str(REPO / "test"))
    from wifi_profiles_test import NativeFixture
    fixture = NativeFixture(manager)
    control = shutil.which("wpa_cli") or HOME / ".local/bin/wpa_cli"   # where the tree's own PATH finds it: the fixture home, or the system's sbin
    output = subprocess.check_output([str(control), "-i", device, "list_networks"], text=True)
    fixture.entries = []
    for line in output.splitlines():
        fields = line.split("\t")
        if len(fields) == 4 and fields[0].isdecimal():
            number, name, bssid, _ = fields
            fixture.entries.append({"path": "/device/1/Networks/" + number, "uuid": number,
                                    "name": name, "ssid": name.encode(), "bssid": bssid})
    selected = (HOME / "wpa.sel").read_text().strip() if (HOME / "wpa.sel").exists() else "0"
    fixture.active = "" if (HOME / "wpa.down").exists() else "/device/1/Networks/" + selected
    # What the radio sees, from the same stand-in's scan results: public columns only.
    points, current = {}, "/"
    status = subprocess.check_output([str(control), "-i", device, "status"], text=True)
    joined = next((line[6:].upper() for line in status.splitlines() if line.startswith("bssid=")), "")
    for line in subprocess.check_output([str(control), "-i", device, "scan_results"], text=True).splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) == 5:
            address, _, signal, flags, name = fields
            path = "/device/1/BSSs/" + str(len(points))
            points[path] = {"SSID": name.encode(), "BSSID": bytes.fromhex(address.replace(":", "")), "Signal": int(signal),
                            "Privacy": "WPA" in flags or "WEP" in flags, "Mode": "infrastructure",
                            "RSN": {"KeyMgmt": ["wpa-psk"]} if "WPA2-PSK" in flags else {}, "WPA": {}}
            if address.upper() == joined:
                current = path
    get, call = fixture.get, fixture.call
    fixture.get = lambda path, interface, name: (list(points) if name == "BSSs" else current if name == "CurrentBSS"
                                                 else get(path, interface, name))
    fixture.call = lambda path, interface, method, *args: (dict(points[path]) if method == "GetAll" and path in points
                                                           else call(path, interface, method, *args))
    try:
        result = (fixture.snapshot() if action == "list" else fixture.around() if action == "around"
                  else fixture.selected(target[0]) if action == "show" else fixture.act(action, target[0]))
        print(json.dumps(result))
        return 0
    except Exception as exc:
        print(json.dumps({"status": getattr(exc, "status", "failed"), "receipt": str(exc)}))
        return 1


def wifi_network_manager(device, action, arguments):
    """Run the actual domain transaction against a persisted native fixture.

    Only the fake D-Bus transport is replaced. Selections, validation,
    persistence, recovery and receipt generation use production code.
    """
    sys.path.insert(0, str(REPO / "test"))
    from wifi_join_test import Native, wifi, wifi_session

    class ShellNative(Native):
        def call(self, path, interface, method, *args):
            if method == "AddConnection2":
                password = args[0].get("802-11-wireless-security", {}).get("psk")
                if password == "wrong":
                    raise wifi.Refused("the native Wi-Fi service denied permission")
            if method in ("AddConnection2", "Update2", "ActivateConnection", "DeactivateConnection", "Delete"):
                with (HOME / "wifi.mutations").open("a") as log:
                    # No native settings or credentials in the fixture's log.
                    log.write(json.dumps({"method": method, "path": str(path)}) + "\n")
            return super().call(path, interface, method, *args)

    native = ShellNative()
    native.device = device
    native.observer.epoch = "b" * 32
    state_file = HOME / "wifi.native.json"
    fields = ("profiles", "versions", "active", "ap", "activation")
    if state_file.exists():
        state = json.loads(state_file.read_text())
        for key in fields:
            setattr(native, key, state[key])
        native.saved = set(state["saved"])
        native.observer.generations = state["generations"]
    else:
        native.profiles = {"/profile/" + name: {
            "connection": {"uuid": "fixture-" + name, "id": label, "type": "802-11-wireless"},
            "802-11-wireless": {"ssid": list(label.encode())}}
            for name, label in (("previous", "home"), ("old", "old"))}
        native.versions = {path: 1 for path in native.profiles}
        native.saved = set(native.profiles)
        native.ap = "/ap/0"
    points = HOME / "wifi.points.json"
    observations = json.loads(points.read_text()) if points.exists() else [
        {"name": "home", "security": "wpa2", "strength": 75},
        {"name": "cafe", "security": "wpa2", "strength": 50},
        {"name": "open", "security": "open", "strength": 25}]
    native.points = {"/ap/" + str(i): {"Ssid": list(row["name"].encode()),
        "HwAddress": "02:00:00:00:00:%02X" % i, "Flags": int(row["security"] != "open"),
        "WpaFlags": 0, "RsnFlags": {"open": 0, "wpa2": 0x100, "wpa3": 0x400}[row["security"]],
        "Mode": 2, "Strength": row["strength"]} for i, row in enumerate(observations)}
    request = {"manager": "nmcli", "device": device, "action": action,
               "target": arguments[0] if arguments else None}
    if action in ("join", "hidden"):
        request["password"] = sys.stdin.read().removesuffix("\n")
        if action == "hidden":
            request["network"] = {"name": arguments[1].removeprefix("--ssid="), "security": arguments[3]}
    try:
        result = wifi_session.Executor(native, native.observer).dispatch(request, lambda: False)
        print(json.dumps(result))
        return 0
    except Exception as exc:
        print(json.dumps({"status": getattr(exc, "status", "failed"), "receipt": str(exc)}))
        return 1
    finally:
        state = {key: getattr(native, key) for key in fields}
        state.update(saved=sorted(native.saved), generations=native.observer.generations)
        state_file.write_text(json.dumps(state))
        native.observer.close()


def storage():
    module = load("storage")
    sys.path.insert(0, str(REPO / "test"))
    from storage_test import udisks_fixture
    module.udisks_objects = lambda: udisks_fixture(json.loads((HOME / "lsblk.json").read_text())["blockdevices"])
    return module.main()


def main():
    script = sys.argv.pop(1)
    sys.argv[0] = script
    if script.endswith("/lib/bluetooth.py"):
        return bluetooth()
    if script.endswith("/lib/wifi_profiles.py"):
        return wifi()
    if script.endswith("/lib/storage.py"):
        return storage()
    # The isolated shell suite never starts a real native bus observer.
    if script.endswith("/lib/wifi_session.py"):
        return 1
    raise SystemExit("not a native shell fixture adapter")


if __name__ == "__main__":
    raise SystemExit(main())
