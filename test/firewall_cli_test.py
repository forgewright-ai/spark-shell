#!/usr/bin/env python3
"""Human terminal commands preserve selection and OS/AI permission separation."""
from pathlib import Path
from array import array
from contextlib import contextmanager
import errno
import json
import os
import pty
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import firewall_cli as cli
from firewall_nft import Refused
import native_agent
import authorization

TARGET = 'firewall:' + 'a' * 64


class NativeAgent(unittest.TestCase):
    def test_registration_backpressure_never_waits_before_its_deadline(self):
        receiver, sender = socket.socketpair(type=socket.SOCK_DGRAM)
        try:
            sender.setblocking(False)
            with self.assertRaises(OSError) as full:
                while True:
                    sender.send(b'x', socket.MSG_DONTWAIT)
            self.assertIn(full.exception.errno, (errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS))
            sender.setblocking(True)
            code = '''import errno,os,sys
os.dup2(int(sys.argv[1]),8)
sys.path.insert(0,sys.argv[2])
import native_agent
native_agent.identity=lambda _: (1,'1')
try:
 with native_agent.registration():
  raise RuntimeError('a full channel unexpectedly registered an agent')
except OSError as error:
 assert error.errno in (errno.EAGAIN,errno.EWOULDBLOCK,errno.ENOBUFS)
 print('bounded')
'''
            result = subprocess.run([sys.executable, '-B', '-I', '-c', code, str(sender.fileno()),
                str(Path(native_agent.__file__).parent)], pass_fds=(sender.fileno(),), capture_output=True, timeout=3)
            self.assertEqual((result.returncode, result.stdout), (0, b'bounded\n'))
        finally:
            sender.close()
            receiver.close()

    def test_full_reply_endpoint_releases_its_agent_without_waiting_for_a_reader(self):
        import network
        ended = threading.Event()
        @contextmanager
        def agent(subject):
            try:
                yield
            finally:
                ended.set()
        broker = native_agent.Broker()
        channel = socket.socket(fileno=os.dup(broker.descriptor))
        receiver, sender = socket.socketpair()
        try:
            sender.setblocking(False)
            with self.assertRaises(BlockingIOError):
                while True:
                    sender.send(b'x' * 4096, socket.MSG_DONTWAIT)
            sender.setblocking(True)
            with patch.object(broker, 'current', return_value=True), patch.object(network, 'terminal_authentication', agent):
                broker.thread = threading.Thread(target=broker.run, daemon=True)
                broker.thread.start()
                channel.sendmsg([b'[1,"1"]'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array('i', [sender.fileno()]))])
                self.assertTrue(ended.wait(2), 'a full reply socket blocked native agent cleanup')
                broker.close()
        finally:
            receiver.close()  # Also releases an incorrect blocking implementation.
            sender.close()
            channel.close()
            broker.close()

    def test_registration_rejects_reused_and_unrelated_process_identities(self):
        broker = native_agent.Broker()
        broker.supervisor, broker.started = 10, '100'
        tree = {10: (2, '100'), 11: (10, '101'), 12: (11, '102'), 13: (1, '103')}
        try:
            with patch.object(native_agent, 'identity', side_effect=lambda pid: tree[pid]):
                self.assertTrue(broker.current(12, '102'))
                self.assertFalse(broker.current(12, 'old'))
                self.assertFalse(broker.current(13, '103'))
                self.assertFalse(broker.current(True, '102'))
                tree[10] = (2, 'reused')
                self.assertFalse(broker.current(12, '102'))
        finally:
            broker.close()

    @unittest.skipUnless(sys.platform == 'linux', 'native process lifetimes need Linux procfs')
    def test_subject_loss_closes_only_its_scoped_native_agent(self):
        import network
        ended = threading.Event()
        @contextmanager
        def agent(subject):
            try:
                yield
            finally:
                ended.set()
        broker = native_agent.Broker()
        program = '''import os,subprocess,sys
code = """import os,sys,time
os.dup2(int(sys.argv[1]),8)
sys.path.insert(0,sys.argv[2])
from native_agent import registration
with registration():
 print('ready',flush=True)
 time.sleep(30)
"""
child=subprocess.Popen([sys.executable,'-B','-I','-c',code,*sys.argv[1:]],pass_fds=(int(sys.argv[1]),))
print(child.pid,flush=True)
child.wait()
'''
        supervisor = subprocess.Popen([sys.executable, '-B', '-I', '-c', program,
            str(broker.descriptor), str(Path(native_agent.__file__).parent)], pass_fds=(broker.descriptor,),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        child = None
        try:
            with patch.object(network, 'terminal_authentication', agent):
                broker.start(supervisor.pid)
                self.assertTrue(select.select([supervisor.stdout], [], [], 5)[0])
                child = int(supervisor.stdout.readline())
                self.assertTrue(select.select([supervisor.stdout], [], [], 5)[0])
                self.assertEqual(supervisor.stdout.readline(), b'ready\n')
                os.kill(child, signal.SIGKILL)
                supervisor.wait(timeout=5)
                child = None
                self.assertTrue(ended.wait(2), 'the subject died but its native agent remained')
                broker.close()
        finally:
            if child is not None:
                try:
                    os.kill(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if supervisor.poll() is None:
                supervisor.kill()
                supervisor.wait()
            broker.close()
            supervisor.stdout.close()
            supervisor.stderr.close()


class Terminal(unittest.TestCase):
    def test_invalid_public_request_never_discovers_or_requests_authorization(self):
        with patch.object(cli, 'invoke') as native, patch.object(cli, 'operation') as operation, patch.object(cli, 'human_call') as human:
            for args in (['enable'], ['enable', 'label'], ['enable', TARGET, 'extra'],
                         ['rule', TARGET, 'new', 'input', 'accept', 'tcp', '-1', ''], ['arbitrary-command', TARGET]):
                with self.subTest(args=args), self.assertRaises(Refused):
                    cli.execute(args)
            native.assert_not_called()
            operation.assert_not_called()
            human.assert_not_called()

    def test_stale_selection_stops_before_the_human_question(self):
        with patch.object(cli, 'operation', side_effect=Refused('stale')), patch.object(cli, 'human_call') as human:
            with self.assertRaises(Refused):
                cli.execute(['enable', TARGET])
            human.assert_not_called()

    def test_exact_public_arguments_cross_one_human_authorization_boundary(self):
        args = ['rule', TARGET, 'b' * 32, 'output', 'drop', 'udp', '53', '']
        expected = {'target': TARGET, 'rule': 'b' * 32, 'direction': 'output', 'verdict': 'drop',
                    'protocol': 'udp', 'port': 53, 'interface': ''}
        with patch.object(cli, 'operation') as operation, patch.object(cli, 'human_call', return_value={'isError': True}) as human:
            self.assertEqual(cli.execute(args), {'isError': True})
            operation.assert_called_once_with('firewall_rule', expected, preflight=True)
            human.assert_called_once_with('firewall', {'name': 'firewall_rule', 'arguments': expected}, model=False)

    def test_dry_run_validates_but_never_authorizes_or_dispatches(self):
        with patch.object(cli, 'operation') as operation, patch.object(cli, 'human_call') as human:
            self.assertEqual(cli.execute(['enable', TARGET], dry_run=True)['status'], 'validated')
            operation.assert_called_once_with('firewall_enable', {'target': TARGET}, preflight=True)
            human.assert_not_called()

    def test_shell_dispatch_and_option_delimiters_preserve_exact_interfaces(self):
        repo = Path(__file__).resolve().parents[1]
        source = (repo / 'spark-shell').read_text()
        body = source[source.index('\nmain() {'):source.rindex('\nmain "$@"')]
        script = body + '\ncmd_firewall() { python3 -c \'import json,sys; print(json.dumps(sys.argv[1:]))\' "$@"; }\nmain "$@"\n'
        for interface in ('--yes', '--dry-run', '--', 'eth0'):
            args = ['rule', TARGET, 'new', 'input', 'accept', 'tcp', '22', '--', interface]
            result = subprocess.run(['sh', '-c', script, 'dispatch', 'firewall', *args], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), args)
            parsed, dry_run = cli.parse(args)
            self.assertFalse(dry_run)
            self.assertEqual(cli.request(parsed)['arguments']['interface'], interface)
        args, dry = cli.parse(['--dry-run', 'enable', TARGET])
        self.assertTrue(dry)
        self.assertEqual(args, ['enable', TARGET])

    def test_killed_authorization_host_stops_delayed_dispatch_with_blocked_signals(self):
        self.assert_stopped_after_loss('caller')

    def test_killed_supervisor_stops_delayed_dispatch_after_request_eof(self):
        self.assert_stopped_after_loss('supervisor')

    @unittest.skipUnless(sys.platform == 'linux' and hasattr(os, 'pidfd_open'), 'Linux caller lifetime')
    def test_killed_original_shell_stops_its_surviving_authorization_worker(self):
        self.assert_stopped_after_loss('owner')

    @unittest.skipUnless(sys.platform == 'linux' and hasattr(os, 'pidfd_open'), 'Linux terminal caller lifetime')
    def test_killed_want_shell_closes_consent_and_authorized_descendants(self):
        for phase in ('before', 'after'):
            with self.subTest(phase=phase):
                self.assert_stopped_after_loss('shell-' + phase)

    @unittest.skipUnless(sys.platform == 'linux' and hasattr(os, 'pidfd_open'), 'Linux caller lifetime')
    def test_owner_monitor_rejects_reused_identity_and_unrelated_process(self):
        parent, started = native_agent.identity(os.getpid())
        with self.assertRaisesRegex(ValueError, 'ancestor'):
            with authorization.owner_lifetime(str(os.getpid()) + ':' + started):
                self.fail('a non-ancestor became a caller')
        _, started = native_agent.identity(parent)
        with self.assertRaisesRegex(ValueError, 'ended'):
            with authorization.owner_lifetime(str(parent) + ':' + str(int(started) + 1)):
                self.fail('a reused process identity became a caller')

    @unittest.skipUnless(sys.platform == 'linux' and hasattr(os, 'pidfd_open'), 'Linux caller lifetime')
    def test_owner_death_during_binding_refuses_before_consent(self):
        parent, _ = native_agent.identity(os.getpid())
        _, started = native_agent.identity(parent)
        reader, writer = os.pipe()
        os.close(writer)
        # The readable descriptor represents an owner that exited between
        # identity discovery and completion of the pidfd binding.
        with patch.object(authorization.os, 'pidfd_open', return_value=reader):
            with self.assertRaisesRegex(ValueError, 'ended'):
                with authorization.owner_lifetime(str(parent) + ':' + started):
                    self.fail('consent started after its owner ended')

    def assert_stopped_after_loss(self, target):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix='firewall-caller-loss-') as directory:
            root = Path(directory)
            (root / 'lib').mkdir()
            (root / 'lib/authorization.py').write_bytes((repo / 'lib/authorization.py').read_bytes())
            (root / 'lib/mcp_input.py').write_bytes((repo / 'lib/mcp_input.py').read_bytes())
            (root / 'lib/native_agent.py').write_bytes((repo / 'lib/native_agent.py').read_bytes())
            (root / 'lib/network.py').write_bytes((repo / 'lib/network.py').read_bytes())
            # A disposable provider verifies the real single-use grant, then
            # delays its harmless fixture write beyond the caller's death.
            program = root / 'spark-shell'
            program.write_text('''#!/usr/bin/env python3
import json,os,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'lib'))
import authorization
root=Path(__file__).parent
read,write=os.pipe()
os.dup2(write,5)
reader=subprocess.Popen([sys.executable,'-B','-I',str(root/'lib/mcp_input.py'),str(root),'65536'],
    pass_fds=(5,int(os.environ['SPARK_SHELL_LIFETIME_FD'])))
os.close(5)
if write != 5:
    os.close(write)
for line in os.fdopen(read):
    if not line.startswith('call '):
        continue
    message=json.loads(line.split(' ',2)[2])
    if message.get('id')==1:
        with authorization.channel() as peer:
            assert authorization.check(peer,{'id':1,**message['params']})
        (root/'authorized').write_text(str(os.getppid()))
        time.sleep(2)
        (root/'dispatched').write_text('unexpected')
        print(json.dumps({'id':1,'result':{'isError':False}}),flush=True)
''')
            program.chmod(0o755)
            if target.startswith('shell-'):
                self.assert_stopped_shell(root, repo, target == 'shell-after')
                return
            script = '''import signal,sys
sys.path.insert(0,sys.argv[1])
import authorization
signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGINT,signal.SIGHUP})
authorization._native_call('firewall',{'name':'firewall_enable','arguments':{'target':sys.argv[2]}},model=False)
'''
            if target == 'owner':
                script = '''import os,signal,sys
sys.path.insert(0,sys.argv[1])
import authorization,native_agent
owner=os.getpid()
started=native_agent.identity(owner)[1]
signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGINT,signal.SIGHUP})
worker=os.fork()
if worker:
 os.waitpid(worker,0)
 sys.exit(0)
def cancelled(*_): raise KeyboardInterrupt()
signal.signal(signal.SIGTERM,cancelled)
signal.pthread_sigmask(signal.SIG_UNBLOCK,{signal.SIGTERM})
with authorization.owner_lifetime(str(owner)+':'+started):
 authorization._native_call('firewall',{'name':'firewall_enable','arguments':{'target':sys.argv[2]}},model=False)
'''
            caller = subprocess.Popen([sys.executable, '-B', '-I', '-c', script, str(root / 'lib'), TARGET],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 5
                while not (root / 'authorized').exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue((root / 'authorized').exists(), 'the exact grant must be consumed before killing its host')
                if target in ('caller', 'owner'):
                    caller.kill()
                else:
                    os.kill(int((root / 'authorized').read_text()), signal.SIGKILL)
                caller.wait(timeout=3)
                time.sleep(2.2)
                self.assertFalse((root / 'dispatched').exists(), 'caller SIGKILL must stop a not-yet-dispatched operation')
            finally:
                if caller.poll() is None:
                    caller.kill()
                    caller.wait()

    def assert_stopped_shell(self, root, repo, approve):
        work = root/'work'
        work.mkdir()
        (work/'plan').write_text('\x1f'.join(['step', 'firewall', 'enable', TARGET, TARGET,
            'firewall_enable', json.dumps({'target': TARGET})]) + '\n')
        script = '''set -eu
. "$1/src/rows.sh"
. "$1/src/ask.sh"
REPO=$2; TMP=$2/work; OS=Linux; US=$(printf '\\037'); PANEL_CROSS='!'; PANEL_TICK='+'
provide_person_clear() { :; }
want_run
'''
        pid, terminal = pty.fork()
        if pid == 0:
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT, signal.SIGHUP})
            # Keep the terminal session leader alive. Killing the original
            # shell must be detected through its pidfd, not a terminal hangup.
            owner = os.fork()
            if owner == 0:
                os.execv('/bin/sh', ['sh', '-c', script, 'terminal-owner-fixture', str(repo), str(root)])
            (root/'owner').write_text(str(owner))
            os.waitpid(owner, 0)
            time.sleep(30)
            os._exit(0)
        status = None
        owner = None
        owner_started = None
        descendants = {}
        def collect():
            frontier = [owner]
            for parent in frontier:
                for entry in Path('/proc').iterdir():
                    if entry.name.isdecimal():
                        try:
                            process_parent, started = native_agent.identity(int(entry.name))
                            if process_parent == parent and int(entry.name) not in descendants:
                                descendants[int(entry.name)] = started
                                frontier.append(int(entry.name))
                        except (OSError, ValueError, IndexError):
                            pass
        def alive():
            for child, started in descendants.items():
                try:
                    if native_agent.identity(child)[1] == started:
                        return True
                except (OSError, ValueError, IndexError):
                    pass
            return False
        try:
            output = b''
            end = time.monotonic() + 10
            while not (root/'owner').exists() and time.monotonic() < end:
                time.sleep(.01)
            owner = int((root/'owner').read_text())
            owner_started = native_agent.identity(owner)[1]
            while b'Type yes:' not in output and time.monotonic() < end:
                if select.select([terminal], [], [], .05)[0]:
                    try:
                        output += os.read(terminal, 8192)
                    except OSError:
                        break
            self.assertIn(b'Type yes:', output, 'the real terminal host must request consent')
            self.assertIn(TARGET.encode(), output)
            if approve:
                os.write(terminal, b'yes\n')
                while not (root/'authorized').exists() and time.monotonic() < end:
                    time.sleep(.02)
                self.assertTrue((root/'authorized').exists(), 'the provider must consume its exact grant')
            collect()
            self.assertTrue(descendants)
            self.assertEqual(native_agent.identity(owner)[1], owner_started)
            os.kill(owner, signal.SIGKILL)
            end = time.monotonic() + 6
            while alive() and time.monotonic() < end:
                time.sleep(.05)
            self.assertFalse(alive(), 'an authorization descendant survived the original want shell')
            time.sleep(2.1)
            self.assertFalse((root/'dispatched').exists(), 'original caller loss allowed delayed native execution')
        finally:
            if owner is not None and owner_started is not None:
                try:
                    if native_agent.identity(owner)[1] == owner_started:
                        os.kill(owner, signal.SIGKILL)
                except (OSError, ValueError, IndexError):
                    pass
            if status is None:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
            for child, started in descendants.items():
                try:
                    if native_agent.identity(child)[1] == started:
                        os.kill(child, signal.SIGKILL)
                except (OSError, ValueError, IndexError):
                    pass
            os.close(terminal)


if __name__ == '__main__':
    unittest.main()
