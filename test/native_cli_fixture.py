#!/usr/bin/env python3
"""Run domain adapters against the shell suite's native command fixtures.

This transport belongs only to tests. It never opens the host's D-Bus or
accepts arbitrary commands; the fake controller keeps the suite's state.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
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
    control = HOME / ".local/bin/wpa_cli"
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
    try:
        result = fixture.snapshot() if action == "list" else fixture.selected(target[0]) if action == "show" else fixture.act(action, target[0])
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


def media():
    import hashlib
    import re
    import time
    module = load("media")
    state = HOME / "players"
    owners = HOME / "players.owners"
    tracks = HOME / "players.tracks"
    def rows():
        result = []
        for line in state.read_text().splitlines() if state.exists() else []:
            fields = line.split("\t")
            if len(fields) == 5 and re.fullmatch(r"[A-Za-z_-][A-Za-z0-9_.-]*", fields[0]):
                result.append(fields)
        return result
    def owner(name):
        values = json.loads(owners.read_text()) if owners.exists() else {}
        return values.get(name, ':1.' + str(int(hashlib.sha256(name.encode()).hexdigest()[:6], 16)))
    def directory(method, *args, **kwargs):
        if method == 'ListNames':
            return [module.ROOT + '.' + row[0] for row in rows()]
        if method == 'GetNameOwner' and any(module.ROOT + '.' + row[0] == args[0] for row in rows()):
            return owner(args[0].removeprefix(module.ROOT + '.'))
        raise RuntimeError('fixture owner disappeared')
    def init(self):
        self.cancelled, self.deadline = lambda: False, time.monotonic() + 12
        self.bus_id = 'a' * 32
        self.directory = SimpleNamespace(get_dbus_method=lambda method, interface: lambda *args, **kwargs: directory(method, *args, **kwargs))
        self.bus = SimpleNamespace(close=lambda: None)
    def call(self, selected, interface, method, *args):
        values = rows()
        match = [row for row in values if owner(row[0]) == selected]
        if len(match) != 1:
            raise module.Refused('fixture owner disappeared', 'unconfirmed')
        row, = match
        counters = json.loads(tracks.read_text()) if tracks.exists() else {}
        if method == 'GetAll':
            return {'PlaybackStatus': row[2], 'Metadata': {'xesam:artist': [row[3]], 'xesam:title': row[4],
                'mpris:trackid': '/track/t' + str(counters.get(row[0], 0))},
                **{cap: True for cap in ('CanControl', 'CanPlay', 'CanPause', 'CanGoNext', 'CanGoPrevious')},
                **(json.loads((HOME / 'players.capabilities').read_text()).get(row[0], {}) if (HOME / 'players.capabilities').exists() else {})}
        with (HOME / 'players.asked').open('a') as log:
            log.write('MPRIS --player ' + row[0] + ' ' + method.lower() + '\n')
        if method in ('Play', 'Pause', 'Stop'):
            row[2] = {'Play': 'Playing', 'Pause': 'Paused', 'Stop': 'Stopped'}[method]
            state.write_text(''.join('\t'.join(value) + '\n' for value in values))
        elif method in ('Next', 'Previous'):
            counters[row[0]] = counters.get(row[0], 0) + 1
            tracks.write_text(json.dumps(counters))
        else:
            raise AssertionError('unexpected native media method')
    module.lifetime = lambda: None  # only the fixture transport; native Linux tests exercise the kernel guard
    module.Players.__init__, module.Players.call = init, call
    return module.main()


def sound():
    """Only the WirePlumber transport is fake; domain checks and receipts run unchanged."""
    if sys.argv[1:3] == ['pactl', 'probe']:
        print(json.dumps({'status': 'absent'}))
        return 0
    if sys.argv[1:2] != ['wpctl']:
        print(json.dumps({'status': 'failed', 'message': 'this fixture has no native audio backend'}))
        return 1
    module = load('sound')
    control = Path(shutil.which('wpctl') or '/nonexistent').resolve()
    if not control.is_relative_to(HOME.resolve()):
        raise AssertionError('audio fixture cannot use the host controller')
    policy_file = HOME / 'audio.fixture.policy'
    def native(*args):
        return subprocess.check_output([str(control), *map(str, args)], text=True).strip()
    class Connection:
        def observe(self):
            nodes, values, direction = [], [], None
            for line in native('status').splitlines():
                if 'Sinks:' in line:
                    direction = 'sink'
                elif 'Sources:' in line:
                    direction = 'source'
                elif direction:
                    match = re.search(r'(\d+)\. (.*?)\s*\[vol:', line)
                    if not match:
                        direction = None
                        continue
                    index, name = match.groups()
                    serial = re.search(r'object.serial = "(\d+)"', native('inspect', index))
                    nodes.append({'id': int(index), 'props': {'object.serial': serial[1] if serial else '',
                        'node.name': 'fixture.' + index, 'node.description': name.strip(),
                        'media.class': 'Audio/' + ('Sink' if direction == 'sink' else 'Source')}})
                    if '*' in line:
                        values.append({'key': 'default.audio.' + direction, 'type': 'Spa:String:JSON',
                                       'value': json.dumps({'name': 'fixture.' + index})})
            policies = json.loads(policy_file.read_text()) if policy_file.exists() else {}
            for direction, policy in policies.items():
                if policy.get('configured') is not None:
                    values.append({'key': 'default.configured.audio.' + direction, 'type': 'Spa:String:JSON',
                                   'value': json.dumps(policy['configured'])})
            cookie = int((HOME / 'sound.server').read_text()) if (HOME / 'sound.server').exists() else 12345
            return {'cookie': cookie, 'name': 'fixture-server', 'nodes': nodes,
                    'metadata': [{'id': 7, 'serial': 700, 'values': values}]}
        def volume(self, index):
            value = native('get-volume', index)
            return {'level': float(value.split()[1]), 'channels': [float(value.split()[1])], 'map': ['MONO'], 'muted': int('[MUTED]' in value)}
        def write(self, index, serial, field, value):
            row = next(row for row in self.observe()['nodes'] if row['id'] == index)
            if int(row['props']['object.serial']) != serial:
                raise module.Refused('fixture device was replaced')
            if field == 'channels':
                native('set-volume', '-l', '1.0', index, str(round(value[0] * 100)) + '%')
            else:
                native('set-mute', index, value)
        def policy(self, index, serial, direction, value):
            assert (index, serial) == (7, 700)
            direction = 'sink' if direction == 'out' else 'source'
            before = self.observe()
            policies = json.loads(policy_file.read_text()) if policy_file.exists() else {}
            current = next(json.loads(item['value']) for item in before['metadata'][0]['values']
                           if item['key'] == 'default.audio.' + direction)
            entry = policies.setdefault(direction, {'automatic': current, 'configured': None})
            chosen = value if value is not None else entry['automatic']
            native('set-default', chosen['name'].removeprefix('fixture.'))
            entry['configured'] = value
            policy_file.write_text(json.dumps(policies))
        def close(self):
            pass
    backend = module.PipeWire
    module.PipeWire = lambda: backend(Connection())
    module.lifetime = lambda: None  # native Linux proofs exercise process lifetime
    return module.main()


def main():
    script = sys.argv.pop(1)
    sys.argv[0] = script
    if script.endswith("/lib/sound.py"):
        return sound()
    if script.endswith("/lib/media.py"):
        return media()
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
