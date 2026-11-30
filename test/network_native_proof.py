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
        packets = [{'jsonrpc':'2.0','id':0,'method':'initialize','params':{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'native-proof','version':'0'}}},
                   {'jsonrpc':'2.0','method':'notifications/initialized'},
                   {'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':arguments}}]
        result = subprocess.run(['/tmp/repo/spark-shell','provide','lan'], env=env,
                                input=''.join(json.dumps(p)+'\n' for p in packets), text=True, capture_output=True, timeout=40)
        assert result.returncode == 0, result.stderr
        return next(json.loads(line)['result'] for line in result.stdout.splitlines() if json.loads(line).get('id') == 1)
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
        changed = call('lan_address', {'device':'arc-net','address':'192.0.2.30/24','gateway':'none'})
        assert not changed['isError'], changed
        assert run('nmcli','-g','IP4.ADDRESS','device','show','arc-net') == '192.0.2.30/24'
        undo = changed['structuredContent']['undo']
        restored = call(undo['name'], undo['arguments'])
        assert not restored['isError'], restored
        assert run('nmcli','-g','IP4.ADDRESS','device','show','arc-net') == '192.0.2.20/24'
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
        print(json.dumps({'private_network':True,'cli_address':'192.0.2.20/24','mcp_address':'192.0.2.30/24',
                          'verified_undo':'192.0.2.20/24','external_dns_preserved':'192.0.2.54',
                          'automatic_dns_verified':True,'gateway_removal_verified':True,'result':'passed'}))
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
                   '--chdir','/tmp/work','--setenv','SPARK_PROOF_PARENT_NET',os.readlink('/proc/self/ns/net')]
        if args.native_root:
            command += ['--ro-bind',str(args.native_root.resolve()),'/tmp/native',
                        '--setenv','PATH','/tmp/native/usr/bin:/usr/bin:/bin','--setenv','LD_LIBRARY_PATH','/tmp/native/usr/lib']
        command += ['--','python3','-I','/tmp/repo/test/network_native_proof.py','--inside']
        return subprocess.run(command, timeout=120).returncode


if __name__ == '__main__':
    sys.exit(main())
