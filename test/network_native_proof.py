#!/usr/bin/env python3
"""Native NetworkManager proof in an unprivileged, private network namespace.

Needs Linux, bwrap, ip, dbus-daemon, NetworkManager and nmcli. --native-root
can name an extracted native package tree; no package is installed. The host
filesystem is read only, and /etc, /run and /var are private. No host network
interface or system bus is reachable from the namespace.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'test'))
from mcp_client import Consent


def inside():
    home = Path('/tmp/work/home')
    home.mkdir()
    run_dir = Path('/run/user/0')
    run_dir.mkdir(parents=True, mode=0o700)
    connections = Path('/etc/NetworkManager/system-connections')
    connections.mkdir(parents=True, mode=0o700)
    Path('/var/lib/NetworkManager').mkdir(parents=True)
    Path('/etc/passwd').write_text('root:x:0:0:root:/tmp/work/home:/bin/sh\n')
    Path('/etc/group').write_text('root:x:0:\n')
    Path('/etc/machine-id').write_text('11111111111111111111111111111111\n')
    Path('/etc/resolv.conf').touch()
    Path('/etc/NetworkManager/NetworkManager.conf').write_text(
        '[main]\nplugins=keyfile\nauth-polkit=false\ndhcp=internal\ndns=none\nrc-manager=unmanaged\n'
        '[device]\nmatch-device=interface-name:*\nmanaged=1\n')
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(run_dir),
               XDG_CONFIG_HOME=str(home/'config'), XDG_STATE_HOME=str(home/'state'),
               XDG_DATA_HOME=str(home/'data'), XDG_CACHE_HOME=str(home/'cache'),
               DBUS_SYSTEM_BUS_ADDRESS='unix:path=/run/bus', SPARK_SHELL_NO_APPLY='1')
    for key in ('SWAYSOCK', 'WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SPARK_SHELL_AUTH_FD'):
        env.pop(key, None)
    # The bar lists physical Ethernet only; expose the private dummy as its
    # adapter fixture. All settings and verification still use the real manager.
    interface = home/'sys/class/net/arc-net'
    (interface/'device').mkdir(parents=True)
    (interface/'type').write_text('1\n')
    env['SPARK_SHELL_SYS'] = str(home/'sys')
    children, logs = [], []
    def run(*argv):
        result = subprocess.run(argv, env=env, text=True, capture_output=True, timeout=30)
        assert result.returncode == 0, (argv, result.stdout, result.stderr)
        return result.stdout.strip()
    def start(argv):
        log = open('/tmp/work/process-%d.log' % len(children), 'w+')
        logs.append(log)
        children.append(subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log))
    def call(name, arguments):
        arguments = dict(arguments)
        if 'device' in arguments and not arguments['device'].startswith('net:'):
            arguments['device'] = json.loads(run('/tmp/repo/spark-shell', 'desktop', 'network',
                                                'show', arguments['device']))['target']
        packets = [{'jsonrpc':'2.0','id':0,'method':'initialize','params':{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'native-proof','version':'0'}}},
                   {'jsonrpc':'2.0','method':'notifications/initialized'},
                   {'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':arguments}}]
        consent = Consent()
        process = None
        try:
            consent.approve(1, name, arguments)
            process = consent.spawn(['/tmp/repo/spark-shell','provide','lan'], env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            output, error = process.communicate(''.join(json.dumps(p)+'\n' for p in packets), timeout=40)
            assert process.returncode == 0, error
            packet = next(json.loads(line) for line in output.splitlines() if json.loads(line).get('id') == 1)
            return packet.get('result', {'isError': True, 'error': packet.get('error')})
        finally:
            if process and process.poll() is None:
                process.kill(); process.wait()
            consent.close()
    try:
        run('ip','link','set','lo','up')
        run('ip','link','add','arc-net','type','dummy')
        run('ip','link','set','arc-net','up')
        start(['dbus-daemon','--session','--nofork','--address=unix:path=/run/bus'])
        start(['NetworkManager','--debug','--log-level=INFO'])
        end = time.monotonic()+10
        while time.monotonic() < end:
            ready = subprocess.run(['nmcli','-t','-f','RUNNING','general'], env=env, capture_output=True, text=True, timeout=2)
            if ready.stdout.strip() == 'running':
                break
            time.sleep(.1)
        run('nmcli','--wait','10','con','add','type','dummy','ifname','arc-net','con-name','arc-fixture',
            'ipv4.method','manual','ipv4.addresses','192.0.2.10/24','ipv6.method','disabled')
        run('nmcli','--wait','10','con','up','arc-fixture')
        run('/tmp/repo/spark-shell','desktop','network','address','arc-net','192.0.2.20/24','none','--yes')
        assert run('nmcli','-g','IP4.ADDRESS','device','show','arc-net') == '192.0.2.20/24'
        import dbus
        os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = env['DBUS_SYSTEM_BUS_ADDRESS']
        bus = dbus.SystemBus()
        profile_uuid = run('nmcli','-g','connection.uuid','connection','show','arc-fixture')
        profile_path = dbus.Interface(bus.get_object('org.freedesktop.NetworkManager',
            '/org/freedesktop/NetworkManager/Settings'), 'org.freedesktop.NetworkManager.Settings').GetConnectionByUuid(profile_uuid)
        labelled = dbus.Interface(bus.get_object('org.freedesktop.NetworkManager', profile_path),
                                  'org.freedesktop.NetworkManager.Settings.Connection')
        public = labelled.GetSettings(timeout=5)
        public['ipv4'].pop('addresses', None)
        public['ipv4'].pop('address-labels', None)
        public['ipv4']['address-data'] = dbus.Array([dbus.Dictionary({
            'address': dbus.String('192.0.2.20'), 'prefix': dbus.UInt32(24),
            'label': dbus.String('arc-net:kept')}, signature='sv')], signature='a{sv}')
        labelled.Update2(public, dbus.UInt32(66), dbus.Dictionary({}, signature='sv'), timeout=5)
        observed = labelled.GetSettings(timeout=5)['ipv4']
        label_installed = observed['address-data'][0].get('label') == 'arc-net:kept'
        if not label_installed:
            print('NOTE: this native manager did not retain the address-label fixture; label recovery requires separate native validation', flush=True)
        run('nmcli','device','reapply','arc-net')
        changed = call('lan_address', {'device':'arc-net','address':'192.0.2.30/24','gateway':'none'})
        assert not changed['isError'], changed
        assert run('nmcli','-g','IP4.ADDRESS','device','show','arc-net') == '192.0.2.30/24'
        undo = changed['structuredContent']['undo']
        restored = call(undo['name'], undo['arguments'])
        assert not restored['isError'], restored
        assert run('nmcli','-g','IP4.ADDRESS','device','show','arc-net') == '192.0.2.20/24'
        assert labelled.GetSettings(timeout=5)['ipv4']['address-data'] == observed['address-data']
        run('nmcli','con','modify','arc-fixture','ipv4.dns','192.0.2.53#dns.example','ipv4.ignore-auto-dns','yes')
        run('nmcli','device','reapply','arc-net')
        plain = call('lan_dns', {'device':'arc-net','servers':'192.0.2.54'})
        assert not plain['isError'], plain
        dot_undo = plain['structuredContent']['undo']
        recovered = call(dot_undo['name'], dot_undo['arguments'])
        assert not recovered['isError'], recovered
        assert run('nmcli','-g','ipv4.dns','con','show','arc-fixture') == '192.0.2.53#dns.example'
        changed = call('lan_dns', {'device':'arc-net','servers':'192.0.2.53'})
        assert not changed['isError'], changed
        assert run('nmcli','-g','IP4.DNS','device','show','arc-net') == '192.0.2.53'
        undo = changed['structuredContent']['undo']
        run('nmcli','con','modify','arc-fixture','ipv4.dns','192.0.2.54')
        run('nmcli','device','reapply','arc-net')
        refused = call(undo['name'], undo['arguments'])
        assert refused['isError'], refused
        assert run('nmcli','-g','IP4.DNS','device','show','arc-net') == '192.0.2.54'
        automatic = call('lan_dns', {'device':'arc-net','servers':'auto'})
        assert not automatic['isError'], automatic
        assert run('nmcli','-g','IP4.DNS','device','show','arc-net') == ''
        gateway = call('lan_address', {'device':'arc-net','address':'192.0.2.20/24','gateway':'192.0.2.1'})
        assert not gateway['isError'], gateway
        assert run('nmcli','-g','IP4.GATEWAY','device','show','arc-net') == '192.0.2.1'
        removed = call('lan_address', {'device':'arc-net','address':'192.0.2.20/24','gateway':'none'})
        assert not removed['isError'], removed
        assert run('nmcli','-g','IP4.GATEWAY','device','show','arc-net') == ''
        run('ip','addr','add','198.51.100.20/24','dev','arc-net')
        run('ip','route','add','203.0.113.0/24','dev','arc-net')
        selected = json.loads(run('/tmp/repo/spark-shell','desktop','network','show','arc-net'))
        changed = call('lan_dns', {'device':selected['target'],'servers':'192.0.2.53'})
        assert not changed['isError'], changed
        assert '198.51.100.20/24' in run('ip','-4','addr','show','dev','arc-net')
        assert '203.0.113.0/24' in run('ip','-4','route','show','dev','arc-net')
        undo = changed['structuredContent']['undo']
        run('nmcli','con','delete','uuid',selected['profile'])
        run('nmcli','con','add','type','dummy','ifname','arc-net','con-name','arc-fixture',
            'connection.uuid',selected['profile'],'ipv4.method','manual','ipv4.addresses','192.0.2.20/24',
            'ipv4.dns','192.0.2.53','ipv4.ignore-auto-dns','yes','ipv6.method','disabled')
        run('nmcli','con','up','uuid',selected['profile'])
        assert call(undo['name'], undo['arguments'])['isError'], 'undo accepted a recreated UUID'
        assert call('lan_dns', {'device':selected['target'],'servers':'192.0.2.54'})['isError'], 'stale selection accepted'
        assert run('nmcli','-g','IP4.DNS','device','show','arc-net') == '192.0.2.53'
        # Only this private fixture reads a synthetic native secret. The
        # production adapter must preserve it without ever requesting it.
        import importlib.util
        import dbus
        run('ip','link','add','arc-secret','type','veth','peer','name','arc-peer')
        run('ip','link','set','arc-peer','up')
        run('nmcli','con','add','type','ethernet','ifname','arc-secret','con-name','arc-secret',
            'ipv4.method','manual','ipv4.addresses','198.51.100.10/24','ipv6.method','disabled')
        run('nmcli','con','up','arc-secret')
        os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = env['DBUS_SYSTEM_BUS_ADDRESS']
        spec = importlib.util.spec_from_file_location('native_network', REPO / 'lib/network.py')
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        uuid = adapter.profile('arc-secret')
        target = adapter.identity('arc-secret', uuid)
        bus = dbus.SystemBus()
        connection = dbus.Interface(bus.get_object(target['owner'], target['connection']),
                                    'org.freedesktop.NetworkManager.Settings.Connection')
        public = connection.GetSettings(timeout=5)
        public['802-1x'] = dbus.Dictionary({'eap': dbus.Array(['peap'], signature='s'),
            'identity': 'fixture', 'phase2-auth': 'mschapv2', 'password': 'arc3-fixture-only'}, signature='sv')
        connection.Update2(public, dbus.UInt32(65), dbus.Dictionary({}, signature='sv'), timeout=5)
        before = adapter.read(uuid)
        adapter.write(uuid, {**before, 'ipv4.dns': '192.0.2.53', 'ipv4.ignore-auto-dns': 'yes'}, target, before)
        assert connection.GetSecrets('802-1x', timeout=5)['802-1x']['password'] == 'arc3-fixture-only', 'native secret changed'
        assert 'password' not in connection.GetSettings(timeout=5)['802-1x'], 'public settings exposed a secret'
        before = adapter.read(uuid)
        checked, checks = adapter.revalidate, 0
        def concurrent_edit(*args):
            nonlocal checks
            checks += 1
            checked(*args)
            if checks == 3:
                run('nmcli','con','modify','arc-secret','connection.metered','yes')
        adapter.revalidate = concurrent_edit
        try:
            adapter.write(uuid, {**before, 'ipv4.dns': '192.0.2.54'}, target, before)
            raise AssertionError('an update overwrote a concurrent native edit')
        except adapter.Refused:
            assert run('nmcli','-g','connection.metered','con','show','arc-secret') == 'yes'
            assert adapter.read(uuid) == before
        finally:
            adapter.revalidate = checked
        print(json.dumps({'private_network':True,'cli_address':'192.0.2.20/24','mcp_address':'192.0.2.30/24',
                          'verified_undo':'192.0.2.20/24','external_dns_preserved':'192.0.2.54',
                          'automatic_dns_verified':True,'gateway_removal_verified':True,
                          'external_address_and_route_preserved':True,
                          'native_secret_preserved_without_production_secret_reads':True,
                          'address_label_recovered':label_installed,'concurrent_native_edit_preserved':True,
                          'native_dot_dns_recovered':True,
                          'recreated_uuid_preserved':True,'stale_selection_refused':True,'result':'passed'}))
    except BaseException:
        for log in logs:
            log.flush(); log.seek(0)
            sys.stderr.write(log.read()[-2500:])
        raise
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait()
        for log in logs:
            log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-root', type=Path)
    parser.add_argument('--inside', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside:
        assert Path('/tmp/repo/test/network_native_proof.py').resolve() == Path(__file__).resolve()
        assert os.readlink('/proc/self/ns/net') != os.environ['SPARK_PROOF_PARENT_NET']
        assert any(' /etc ' in line and ' - tmpfs ' in line for line in Path('/proc/self/mountinfo').read_text().splitlines())
        inside()
        return 0
    with tempfile.TemporaryDirectory(prefix='spark-shell-network-native-') as temp:
        command = ['bwrap','--unshare-all','--uid','0','--gid','0','--cap-add','CAP_NET_ADMIN','--cap-add','CAP_NET_RAW',
                   '--die-with-parent','--ro-bind','/','/','--tmpfs','/run','--tmpfs','/etc','--tmpfs','/var','--tmpfs','/tmp',
                   '--proc','/proc','--dev','/dev','--bind',temp,'/tmp/work','--ro-bind',str(REPO),'/tmp/repo',
                   '--chdir','/tmp/work','--setenv','SPARK_PROOF_PARENT_NET',os.readlink('/proc/self/ns/net'),
                   '--setenv','PATH',os.environ['PATH'] + ':/usr/sbin:/sbin']
        if Path('/etc/alternatives').is_dir():
            # Debian's awk is a link through this public package registry.
            command += ['--ro-bind','/etc/alternatives','/etc/alternatives']
        if args.native_root:
            command += ['--ro-bind',str(args.native_root.resolve()),'/tmp/native',
                        '--setenv','PATH','/tmp/native/usr/bin:/tmp/native/usr/sbin:/usr/bin:/usr/sbin:/bin:/sbin','--setenv','LD_LIBRARY_PATH','/tmp/native/usr/lib']
        command += ['--','python3','-I','/tmp/repo/test/network_native_proof.py','--inside']
        return subprocess.run(command, timeout=120).returncode


if __name__ == '__main__':
    sys.exit(main())
