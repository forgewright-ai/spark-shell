#!/usr/bin/env python3
"""Real iwd saved-profile operations on isolated, disposable simulated radios.

The fixture has a private network namespace, bus, native configuration and
storage. Only explicitly selected mac80211_hwsim radios enter it. No machine
network manager or service is stopped, and original radio management returns.
"""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
sys.path.insert(0, str(REPO / 'test'))
from firewall_permission_native import fence


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, timeout=15).stdout


def until(read, accepts, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            value = read()
            if accepts(value):
                return value
        except Exception:
            pass
        time.sleep(.1)
    raise AssertionError('native iwd fixture did not reach its expected state')


def simulated(name):
    device = Path('/sys/class/net') / name
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,15}', name) or (device / 'device/driver').resolve().name != 'mac80211_hwsim':
        raise RuntimeError('only explicitly selected simulated radios are allowed')
    return device


def inside(parent_net, station, access_point):
    fence()
    if (str(REPO) != '/tmp/repo' or os.readlink('/proc/self/ns/net') == parent_net
            or Path('/proc/1/comm').read_text().strip() != 'bwrap'
            or not all(any(' ' + path + ' ' in line and ' - tmpfs ' in line
                for line in Path('/proc/self/mountinfo').read_text().splitlines()) for path in ('/run', '/var', '/tmp'))):
        raise RuntimeError('the native iwd proof requires its isolated fixture mounts')
    for name in (station, access_point):
        simulated(name)
    import dbus
    from wifi_session import request
    from wifi_profiles import IWD
    base = Path('/tmp/fixture')
    processes = []
    for name in ('config', 'state', 'observer'):
        (base / name).mkdir(mode=0o700)
    (base / 'config/main.conf').write_text('[General]\nUseDefaultInterface=true\nAddressRandomization=disabled\nEnableNetworkConfiguration=false\n')
    password = secrets.token_urlsafe(24)
    profile = '[Security]\nPassphrase=' + password + '\n[Settings]\nAutoConnect=false\n'
    names = [('Arc3 identical', 'open'), ('Arc3 identical', 'psk'), ('arc3 identical', 'open')]
    ap = base / 'ap.conf'
    ap.write_text('interface=' + access_point + '\ndriver=nl80211\nssid=Arc3 identical\nhw_mode=g\nchannel=1\nwpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=' + password + '\n')
    ap.chmod(0o600)
    bus_config = base / 'bus.conf'
    bus_config.write_text('<busconfig><type>system</type><listen>unix:path=/run/dbus/system_bus_socket</listen><auth>EXTERNAL</auth><policy context="default"><allow user="root"/><allow own="*"/><allow send_destination="*"/><allow receive_sender="*"/></policy></busconfig>')
    Path('/run/dbus').mkdir()
    def launch(arguments, **environment):
        process = subprocess.Popen(arguments, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env={**os.environ, **environment})
        processes.append(process)
        return process
    bus = None
    try:
        launch(['dbus-daemon', '--nofork', '--config-file=' + str(bus_config)])
        until(lambda: Path('/run/dbus/system_bus_socket').exists(), bool)
        os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/run/dbus/system_bus_socket'
        bus = dbus.SystemBus(private=True)
        native = subprocess.Popen(['/usr/libexec/iwd', '--interfaces', station], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ,
                'CONFIGURATION_DIRECTORY': str(base / 'config'), 'STATE_DIRECTORY': str(base / 'state')})
        processes.append(native)
        def started():
            if native.poll() is not None:
                # No network profile has been loaded yet. Startup diagnostics
                # cannot contain the synthetic credential created below.
                raise SystemExit('native iwd startup: ' + native.stdout.read(4096).decode(errors='replace'))
            return bus.name_has_owner(IWD)
        until(started, bool)
        def discard():
            while native.stdout.read(8192):
                pass
        threading.Thread(target=discard, daemon=True).start()
        for name, kind in names:
            path = base / 'state' / (name + '.' + kind)
            path.write_text(profile if kind == 'psk' else '[Settings]\nAutoConnect=false\n')
            path.chmod(0o600)
        launch(['hostapd', str(ap)])
        owner = str(bus.get_name_owner(IWD))
        objects = dbus.Interface(bus.get_object(owner, '/'), 'org.freedesktop.DBus.ObjectManager')
        def managed():
            return objects.GetManagedObjects(timeout=3)
        device = until(managed, lambda values: any(v.get(IWD + '.Device', {}).get('Name') == station for v in values.values()))
        device_path, = [str(p) for p, values in device.items() if values.get(IWD + '.Device', {}).get('Name') == station]
        properties = dbus.Interface(bus.get_object(owner, device_path), 'org.freedesktop.DBus.Properties')
        properties.Set(IWD + '.Device', 'Powered', True, timeout=3)
        wireless = dbus.Interface(bus.get_object(owner, device_path), IWD + '.Station')
        try:
            wireless.Scan(timeout=20)
        except dbus.DBusException as error:
            if error.get_dbus_name() != IWD + '.Busy':
                raise
        until(managed, lambda values: any(v.get(IWD + '.Network', {}).get('Name') == 'Arc3 identical' for v in values.values()))
        observer = launch([sys.executable, '-B', str(REPO / 'lib/wifi_session.py'), 'iwctl', station,
            str(base / 'observer'), str(os.getpid())])
        ready = base / 'observer/wifi.session'
        until(lambda: ready.exists(), bool)
        locator = ready.read_text().strip()
        def call(action='list', target=None):
            return request(locator, dict(manager='iwctl', device=station, action=action, target=target))
        def success(action, target):
            result = call(action, target)
            assert result.get('status') == 'succeeded', result
        rows = call()
        assert isinstance(rows, list) and len(rows) == 3 and len({row['id'] for row in rows}) == 3
        assert all(row['mutable'] for row in rows)
        chosen, = [row for row in rows if row['name'] == 'Arc3 identical' and row['security'] == 'open']
        sibling, = [row for row in rows if row['name'] == 'Arc3 identical' and row['security'] == 'psk']
        case, = [row for row in rows if row['name'] == 'arc3 identical']
        originals = {row['id'] for row in rows}
        success('forget', chosen['id'])
        assert {row['id'] for row in call()} == originals - {chosen['id']}
        removed = base / 'state/Arc3 identical.open'
        assert not removed.exists() and (base / 'state/Arc3 identical.psk').read_text() == profile
        removed.write_text('[Settings]\nAutoConnect=false\n'); removed.chmod(0o600)
        rows = until(call, lambda values: isinstance(values, list) and len(values) == 3)
        replacement, = [row for row in rows if row['native'] == chosen['native']]
        assert replacement['id'] != chosen['id']
        assert call('forget', chosen['id'])['status'] == 'failed'
        assert {row['id'] for row in call()} == {replacement['id'], sibling['id'], case['id']}
        success('connect', sibling['id'])
        connected, = [row for row in call() if row['connected']]
        assert connected['id'] == sibling['id']
        success('disconnect', sibling['id'])
        assert not any(row['connected'] for row in call())
        success('connect', sibling['id'])
        success('forget', sibling['id'])
        assert not (base / 'state/Arc3 identical.psk').exists()
        assert {row['id'] for row in call()} == {replacement['id'], case['id']}
        # Move the whole simulated radio out and back. iwd intentionally does
        # not adopt an independently recreated netdev on an existing radio.
        (base / 'hotplug-remove').touch()
        until(lambda: (base / 'hotplug-removed').exists(), bool)
        until(call, lambda value: isinstance(value, dict) and value.get('status') == 'failed')
        assert call('forget', case['id'])['status'] == 'failed'
        assert (base / 'state/arc3 identical.open').exists()
        (base / 'hotplug-return').touch()
        until(lambda: (base / 'hotplug-returned').exists(), bool)
        replaced = until(call, lambda value: isinstance(value, list) and len(value) == 2)
        assert not {row['id'] for row in replaced} & {replacement['id'], case['id']}
        assert call('forget', case['id'])['status'] == 'failed'
        assert (base / 'state/arc3 identical.open').exists()
        assert native.poll() is None
        observer.terminate(); observer.wait(timeout=5)
        assert call()['status'] == 'unconfirmed'
        print('PASS: native iwd exact duplicate/case-collision identities, persisted deletion, identifier reuse refusal, saved WPA2 connect/disconnect/removal, device disappearance/replacement and observer cleanup; simulated radios', flush=True)
    finally:
        if bus is not None:
            bus.close()
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=3)
            if process.stdout is not None:
                process.stdout.close()


def restore_radios(before, spaces, properties):
    # A timed-out move may already have succeeded, including a hotplug move.
    # Reconcile both owned namespaces rather than trusting command replies.
    failures = 0
    for name, state in before.items():
        for space in spaces:
            try:
                run('ip', 'netns', 'exec', space, 'iw', 'phy', state['phy'], 'info')
            except (subprocess.SubprocessError, OSError):
                continue
            try:
                run('ip', 'netns', 'exec', space, 'iw', 'phy', state['phy'], 'set', 'netns', '1')
            except (subprocess.SubprocessError, OSError):
                pass  # Namespace release below also returns its radios.
    for space in reversed(spaces):
        try:
            if Path('/run/netns', space).exists():
                run('ip', 'netns', 'delete', space)
        except (subprocess.SubprocessError, OSError):
            failures += 1
    # Releasing every private namespace precedes management restoration, so
    # even a move whose acknowledgement was lost cannot strand Managed=False.
    for name, state in before.items():
        try:
            until(lambda: (simulated(name) / 'phy80211/name').read_text().strip() == state['phy'], bool)
            native = until(lambda: properties(name), bool)
            native.Set('org.freedesktop.NetworkManager.Device', 'Managed', state['managed'], timeout=3)
            if bool(native.Get('org.freedesktop.NetworkManager.Device', 'Managed', timeout=3)) != state['managed']:
                raise RuntimeError('the original radio management was not restored')
        except Exception:
            failures += 1
    if failures:
        raise RuntimeError('simulated radio fixture cleanup needs review')


def main():
    fence()
    if len(sys.argv) == 5 and sys.argv[1] == '--inside':
        inside(*sys.argv[2:]); return
    if len(sys.argv) != 3 or sys.argv[1] == sys.argv[2]:
        raise RuntimeError('choose two unused simulated Wi-Fi interfaces')
    import dbus
    radios = sys.argv[1:]
    namespace = 'spark-iwd-' + uuid.uuid4().hex[:16]
    holding = namespace + '-absent'
    bus = dbus.SystemBus(private=True)
    owner = bus.get_name_owner('org.freedesktop.NetworkManager')
    native = dbus.Interface(bus.get_object(owner, '/org/freedesktop/NetworkManager'), 'org.freedesktop.NetworkManager')
    before, spaces = {}, []
    def properties(name):
        return dbus.Interface(bus.get_object(owner, native.GetDeviceByIpIface(name, timeout=3)), 'org.freedesktop.DBus.Properties')
    for name in radios:
        device = simulated(name)
        prop = properties(name)
        if prop.Get('org.freedesktop.NetworkManager.Device', 'ActiveConnection', timeout=3) != '/':
            raise RuntimeError('preserve a connected simulated radio')
        before[name] = dict(phy=(device / 'phy80211/name').read_text().strip(),
            managed=bool(prop.Get('org.freedesktop.NetworkManager.Device', 'Managed', timeout=3)))
    try:
        spaces.append(namespace)
        run('ip', 'netns', 'add', namespace)
        spaces.append(holding)
        run('ip', 'netns', 'add', holding)
        with tempfile.TemporaryDirectory(prefix='wifi-iwd-', dir='/var/tmp') as folder:
            for name in radios:
                properties(name).Set('org.freedesktop.NetworkManager.Device', 'Managed', False, timeout=3)
                run('iw', 'phy', before[name]['phy'], 'set', 'netns', 'name', namespace)
            command = ['ip', 'netns', 'exec', namespace, 'bwrap', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
                '--die-with-parent', '--cap-drop', 'ALL', '--cap-add', 'CAP_NET_ADMIN', '--cap-add', 'CAP_NET_RAW',
                '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/var', '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
                '--dir', '/var/tmp',
                '--dev-bind', '/dev/rfkill', '/dev/rfkill',
                '--bind', folder, '/tmp/fixture', '--ro-bind', str(REPO), '/tmp/repo', '--',
                sys.executable, '-B', '-I', '/tmp/repo/test/wifi_iwd_native.py', '--inside', os.readlink('/proc/self/ns/net'), *radios]
            process = subprocess.Popen(command)
            try:
                deadline = time.monotonic() + 120
                while process.poll() is None:
                    if time.monotonic() > deadline:
                        raise RuntimeError('the isolated iwd proof timed out')
                    path = Path(folder)
                    station = radios[0]
                    if (path / 'hotplug-remove').exists() and not (path / 'hotplug-removed').exists():
                        run('ip', 'netns', 'exec', namespace, 'iw', 'phy', before[station]['phy'], 'set', 'netns', 'name', holding)
                        (path / 'hotplug-removed').touch()
                    if (path / 'hotplug-return').exists() and not (path / 'hotplug-returned').exists():
                        run('ip', 'netns', 'exec', holding, 'iw', 'phy', before[station]['phy'], 'set', 'netns', 'name', namespace)
                        (path / 'hotplug-returned').touch()
                    time.sleep(.05)
                if process.returncode:
                    raise RuntimeError('the isolated iwd proof failed')
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
    finally:
        try:
            restore_radios(before, spaces, properties)
        finally:
            bus.close()


if __name__ == '__main__':
    main()
