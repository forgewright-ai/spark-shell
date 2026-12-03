#!/usr/bin/env python3
"""Real firewalld/UFW coexistence in disposable private namespaces only.

Debian exercises nft-backed UFW; Void exercises legacy UFW. Configuration,
bus, daemons, policy and journals are private. These are simulated results.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
sys.path.insert(0, str(REPO / 'test'))
from firewall_permission_native import fence


def run(*arguments):
    return subprocess.run(arguments, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15).stdout


def inside(parent_net, parent_pid):
    fence()
    mounts = [line.split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
    if (str(Path(__file__)) != '/tmp/repo/test/firewall_owners_native.py'
            or os.readlink('/proc/self/ns/net') == parent_net
            or os.readlink('/proc/self/ns/pid') == parent_pid
            or Path('/proc/1/comm').read_text().strip() != 'bwrap'
            or not all(any(fields[4] == name and fields[fields.index('-') + 1] == 'tmpfs' for fields in mounts)
                       for name in ('/run', '/tmp', '/var', '/etc/firewalld', '/etc/ufw'))
            or not any(fields[4] == '/tmp/native-config' and 'ro' in fields[5].split(',') for fields in mounts)):
        raise RuntimeError('the owner proof needs its private namespaces')
    for name in ('firewalld', 'ufw'):
        shutil.copytree('/tmp/native-config/' + name, '/etc/' + name, dirs_exist_ok=True)
    from firewall_nft import Nft, Refused
    from firewall import snapshot
    from firewall_owners import evidence
    from firewall_identity import Module
    from firewall_journal import Journal
    from firewall_state import Firewall
    from firewall_transaction import POLICY_OFF

    def files():
        return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                for directory in ('/etc/firewalld', '/etc/ufw')
                for path in Path(directory).rglob('*') if path.is_file()}

    def foreign():
        values = json.loads(run('nft', '--json', '--stateless', 'list', 'ruleset'))['nftables']
        nft = [value for value in values if 'metainfo' not in value
                and not any(item.get('table', item.get('name')) == 'spark_shell'
                    for item in value.values() if isinstance(item, dict))]
        # The installed native frontend selects nft or legacy. Saved rules
        # exclude volatile counters/timestamps but retain every policy predicate.
        iptables = [re.sub(r'\[[0-9]+:[0-9]+\]', '[counters]', '\n'.join(
            line for line in run(command).decode().splitlines() if not line.startswith('#')))
            for command in ('iptables-save', 'ip6tables-save')]
        return nft, iptables

    def managed():
        with NftContext(Nft) as native, Module() as module, Journal(Path('/var/lib/spark-firewall-proof'), native.check) as journal:
            domain = Firewall(journal, native, module, lambda: None)
            selected = domain.select()
            assert selected['policy'] == POLICY_OFF and selected['snapshot']['table'] is not None
            assert domain.state['current']['confirmed'] and not selected.get('unresolved')

    def blocked():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            receiver.bind(('127.0.0.1', 39007)); receiver.settimeout(.15)
            sender.sendto(b'fixture', ('127.0.0.1', 39007))
            try:
                receiver.recv(16)
            except TimeoutError:
                return True
            return False

    Path('/run/dbus').mkdir()
    Path('/var/log').mkdir(parents=True)
    Path('/var/lib').mkdir(exist_ok=True)
    with open('/tmp/system-bus.log', 'ab') as log:
        bus = subprocess.Popen(['dbus-daemon', '--system', '--nofork', '--nopidfile', '--print-address=1'],
                               stdout=subprocess.PIPE, stderr=log)
    daemon = None
    try:
        assert select.select([bus.stdout], [], [], 5)[0] and bus.stdout.readline().startswith(b'unix:'), 'private system bus did not start'
        run('ip', 'link', 'set', 'lo', 'up')
        assert not blocked(), 'positive local UDP control failed before any filtering'
        run('nft', 'add', 'table', 'inet', 'fixture_foreign')
        run('nft', 'add', 'chain', 'inet', 'fixture_foreign', 'input',
            '{ type filter hook input priority -50; policy accept; }')
        run('nft', 'add', 'rule', 'inet', 'fixture_foreign', 'input', 'udp', 'dport', '39007', 'drop')
        with NftContext(Nft) as native:
            assert evidence(native, snapshot(native))['firewalld']['service'] == 'absent'
        Path('/etc/firewalld/firewalld.conf').write_text('FirewallBackend=nftables\n')

        def start():
            with open('/tmp/firewalld.log', 'ab') as log:
                process = subprocess.Popen(['firewalld', '--nofork', '--nopid', '--log-target=console'],
                                           stdout=subprocess.DEVNULL, stderr=log)
            try:
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    assert process.poll() is None, Path('/tmp/firewalld.log').read_text()[-2000:]
                    with NftContext(Nft) as native:
                        try:
                            value = evidence(native, snapshot(native))
                        except Refused:
                            value = None  # Startup writes invalidate a snapshot; retry only this fixture read.
                        if value and value['firewalld']['service'] == 'present' and value['firewalld']['nft_table'] == 'observed':
                            return process
                    time.sleep(.05)
                raise AssertionError('real firewalld did not expose its native owner and table')
            except BaseException:
                if process.poll() is None: process.terminate()
                process.wait(timeout=5)
                raise

        daemon = start()
        run('ufw', '--force', 'enable')
        backend = run('iptables', '--version').decode().strip()
        with NftContext(Nft) as native:
            value = evidence(native, snapshot(native))
            if value['firewalld']['service'] == 'unknown':
                probe = subprocess.run(['dbus-send', '--system', '--print-reply', '--reply-timeout=1500',
                    '--dest=org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus.NameHasOwner',
                    'string:org.fedoraproject.FirewallD1'], capture_output=True, timeout=3)
                print('private bus read failed:', probe.returncode, probe.stdout, probe.stderr, bus.poll(),
                      Path('/tmp/system-bus.log').read_text()[-2000:], flush=True)
            assert value['firewalld'] == {'service': 'present', 'configured_backend': 'nftables', 'nft_table': 'observed'}, (value, daemon.poll(), Path('/tmp/firewalld.log').read_text()[-2000:])
            assert value['ufw']['configured_enabled'] == 'yes'
            if 'nf_tables' in backend:
                assert value['ufw']['ipv4_chains'] == value['ufw']['ipv6_chains'] == 'complete'
            else:
                assert value['legacy']['ipv4_filter_table'] == value['legacy']['ipv6_filter_table'] == 'observed'
                assert value['ufw']['ipv4_chains'] == value['ufw']['ipv6_chains'] == 'not-observed'
        before_files, before_policy = files(), foreign()
        assert blocked(), 'foreign native drop was not active before Spark changes'
        with NftContext(Nft) as native, Module() as module, Journal(Path('/var/lib/spark-firewall-proof'), native.check) as journal:
            domain = Firewall(journal, native, module, lambda: None)
            candidate = dict(POLICY_OFF, enabled=True)
            domain.change('apply', domain.select()['reference'], '1' * 64, candidate, 15)
            assert foreign() == before_policy and blocked(), 'Spark accept bypassed or changed a foreign policy'
            domain.change('cancel', domain.select()['reference'], '2' * 64)
            assert foreign() == before_policy and blocked(), 'Spark recovery changed foreign filtering'
            domain.change('apply', domain.select()['reference'], '3' * 64, candidate, 15)
            domain.change('confirm', domain.select()['reference'], '4' * 64)
            domain.change('apply', domain.select()['reference'], '5' * 64, POLICY_OFF, 15)
            domain.change('confirm', domain.select()['reference'], '6' * 64)
            assert foreign() == before_policy and blocked(), 'disabling Spark changed a native policy'
        assert files() == before_files, 'Spark changed a native manager configuration'
        assert run('firewall-cmd', '--reload').strip() == b'success', 'the native manager did not confirm reload'
        managed()
        with NftContext(Nft) as native:
            assert evidence(native, snapshot(native))['firewalld']['service'] == 'present'
        daemon.terminate(); daemon.wait(timeout=8); daemon = None
        managed()
        with NftContext(Nft) as native:
            assert evidence(native, snapshot(native))['firewalld']['service'] == 'absent'
        daemon = start()
        managed()
        with NftContext(Nft) as native:
            assert evidence(native, snapshot(native))['firewalld']['service'] == 'present'
        assert blocked() and files() == before_files
        print(json.dumps({'result': 'passed', 'simulated_native': True, 'iptables': backend,
              'checks': ['real firewalld and UFW coexistence', 'passive service presence and restart',
                         'configured state distinct from kernel objects', 'foreign drop survives Spark accept and disable',
                         'guarded recovery preserves nft and both iptables families',
                         'manager reload and restart preserve verified managed policy and configuration']}))
    finally:
        for process in (daemon, bus):
            if process is None:
                continue
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill(); process.wait()
            for stream in (process.stdout, process.stderr):
                if stream is not None: stream.close()


class NftContext:
    def __init__(self, factory):
        self.native = factory(seconds=40)
    def __enter__(self):
        return self.native
    def __exit__(self, *_):
        self.native.close()


def main():
    fence()
    if len(sys.argv) == 4 and sys.argv[1] == '--inside':
        inside(sys.argv[2], sys.argv[3])
        return 0
    if sys.argv[1:]:
        raise RuntimeError('run the isolated native owner proof without arguments')
    with tempfile.TemporaryDirectory(prefix='firewall-owners-', dir='/var/tmp') as directory:
        stage = Path(directory)
        for name in ('firewalld', 'ufw'):
            shutil.copytree('/etc/' + name, stage / name, symlinks=True)
        command = ['bwrap', '--unshare-net', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
            '--die-with-parent', '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/tmp', '--tmpfs', '/var',
            '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/etc/firewalld', '--tmpfs', '/etc/ufw',
            '--ro-bind', str(stage), '/tmp/native-config', '--ro-bind', str(REPO), '/tmp/repo',
            '--setenv', 'PATH', '/usr/sbin:/usr/bin:/sbin:/bin',
            '--', 'python3', '-B', '-I', '/tmp/repo/test/firewall_owners_native.py', '--inside',
            os.readlink('/proc/self/ns/net'), os.readlink('/proc/self/ns/pid')]
        return subprocess.run(command, timeout=100).returncode


if __name__ == '__main__':
    sys.exit(main())
