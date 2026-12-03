#!/usr/bin/env python3
"""Fresh native polkit/PAM with no firewall write, in disposable VMs only.

The real helper receives undo with no managed journal, so it cannot mutate
native policy. Separate namespace proofs exercise actual policy changes.
Fixture credentials stay in private memory and native stdin/TTY; original
credentials, groups, installed source and policy are restored and verified.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import platform
import pwd
import secrets
import stat
import subprocess
import sys
import tempfile
import time
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
sys.path.insert(0, str(REPO / 'test'))
import firewall_root
from firewall_nft import Nft
from firewall_permission_native import fence
from network_auth_native import conversation


def quiet(args, data=None):
    result = subprocess.run(args, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    if result.returncode:
        raise RuntimeError('native fixture setup or restoration failed')


def replace_bytes(target, data, mode, group=0):
    fd, staged = tempfile.mkstemp(prefix='.firewall-fixture-', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fchown(handle.fileno(), 0, group)
            os.fchmod(handle.fileno(), mode)
            os.fsync(handle.fileno())
        os.replace(staged, target)
    finally:
        Path(staged).unlink(missing_ok=True)


def restore_files(previous, applied, created):
    failures = 0
    for target, data in reversed(list(applied.items())):
        try:
            before = previous[target]
            if not target.exists() and not target.is_symlink() and before is None:
                continue
            firewall_root.trusted(target)
            actual = target.read_bytes(), stat.S_IMODE(target.stat().st_mode), target.stat().st_gid
            if actual == before:  # Replacement failed before changing this file.
                continue
            if actual[0] != data:
                raise RuntimeError('preserve an external helper edit')
            if before is None:
                target.unlink()
            else:
                replace_bytes(target, *before)
                restored = target.read_bytes(), stat.S_IMODE(target.stat().st_mode), target.stat().st_gid
                if restored != before:
                    raise RuntimeError('helper restoration did not verify')
        except Exception:
            failures += 1
    for parent in reversed(created):
        try:
            parent.rmdir()
        except OSError:
            failures += 1
    if failures:
        raise RuntimeError('fixture helper cleanup needs review; all independent restorations were attempted, external changes preserved')


@contextmanager
def installed():
    files = [(REPO / 'lib' / (name + '.py'), firewall_root.HELPER.parent / (name + '.py'))
             for name in ('firewall_root', *firewall_root.MODULES)]
    policy = Path('/usr/share/polkit-1/actions/ai.forgewright.spark-shell.firewall.policy')
    files.append((REPO / 'template' / policy.relative_to('/'), policy))
    previous, created, applied = {}, [], {}
    try:
        for source, target in files:
            missing, parent = [], target.parent
            while not parent.exists():
                missing.append(parent)
                parent = parent.parent
            firewall_root.trusted(parent, directory=True)
            for parent in reversed(missing):
                parent.mkdir(mode=0o755)
                created.append(parent)
            if target.exists() or target.is_symlink():
                firewall_root.trusted(target)
                previous[target] = target.read_bytes(), stat.S_IMODE(target.stat().st_mode), target.stat().st_gid
            else:
                previous[target] = None
            data = source.read_bytes()
            applied[target] = data  # Intent precedes the atomic replacement.
            replace_bytes(target, data, 0o755 if target == firewall_root.HELPER else 0o644)
        parent = firewall_root.DIRECTORY.parent
        if not parent.exists():
            firewall_root.trusted(parent.parent, directory=True)
            parent.mkdir(mode=0o755)
            created.append(parent)
        firewall_root.trusted(parent, directory=True)
        firewall_root.installation()
        for _ in range(50):
            result = subprocess.run(['pkaction', '--action-id', 'ai.forgewright.spark-shell.firewall.change'],
                capture_output=True, timeout=3)
            if result.returncode == 0 and b'ai.forgewright.spark-shell.firewall.change' in result.stdout:
                break
            time.sleep(.1)
        else:
            raise RuntimeError('the native policy authority did not load the fixed fixture action')
        yield
    finally:
        restore_files(previous, applied, created)


@contextmanager
def credential(account):
    previous = next(line.split(':') for line in Path('/etc/shadow').read_text().splitlines()
                    if line.split(':')[0] == account.pw_name)
    family = platform.freedesktop_os_release()
    group = 'sudo' if 'debian' in [family.get('ID'), *family.get('ID_LIKE', '').split()] else 'wheel'
    original_group = next(line for line in Path('/etc/group').read_text().splitlines() if line.split(':')[0] == group)
    members = original_group.split(':')[3].split(',')
    added = account.pw_name not in members
    password = secrets.token_urlsafe(32).encode()
    try:
        if added:
            quiet(['gpasswd', '-a', account.pw_name, group])
        quiet(['chpasswd', '-c', 'SHA512'], account.pw_name.encode() + b':' + password + b'\n')
        # PAM itself verifies the credential in each conversation below.
        yield password
    finally:
        operations = [(['chpasswd', '-e'], (account.pw_name + ':' + previous[1] + '\n').encode()),
                      (['chage', '-d', previous[2] or '-1', account.pw_name], None)]
        if added:
            operations.append((['gpasswd', '-d', account.pw_name, group], None))
        failures = 0
        for args, data in operations:
            try:
                quiet(args, data)
            except Exception:
                failures += 1
        try:
            actual = next(line.split(':') for line in Path('/etc/shadow').read_text().splitlines()
                          if line.split(':')[0] == account.pw_name)
            actual_group = next(line for line in Path('/etc/group').read_text().splitlines() if line.split(':')[0] == group)
            if actual != previous or actual_group != original_group:
                failures += 1
        except Exception:
            failures += 1
        if failures:
            raise RuntimeError('fixture credential cleanup needs review; all independent restorations were attempted')


def generation():
    native = Nft()
    try:
        return native.generation()
    finally:
        native.close()


def terminal_authentication(account, password, mode):
    """A simulated old intent exercises real CLI/PAM without native writes."""
    from firewall_identity import Module
    from firewall_journal import Journal
    from firewall_state import Firewall, digest, record
    from firewall_transaction import POLICY_OFF, specification
    native = Nft()
    seeded = None
    try:
        with Module() as module, Journal(firewall_root.DIRECTORY, native.check) as journal:
            assert journal.read() is None, 'preserve any existing recovery record'
            domain = Firewall(journal, native, module, lambda: None)
            observed = domain.observed()
            assert observed['snapshot']['table'] is None, 'preserve the existing native table'
            before = dict(observed['binding'], boot=str(uuid.uuid4()))
            before['state'] = digest(dict(boot=before['boot'], namespace=before['namespace'],
                objects=[], native_rules=[], native_trials={}))
            pending = dict(action='apply', spec=specification(POLICY_OFF, POLICY_OFF), confirmed=False,
                before=before, receipt=secrets.token_hex(32), anchor=None)
            seeded = record(dict(version=1, current=None, pending=pending, last=None))
            journal.save(seeded)
        selected = firewall_root.run(None, lambda: None, sys.modules['firewall_state'])
        assert selected['status'] == 'unresolved'
        code = '''import json,os,pathlib,subprocess,sys,tempfile
with tempfile.TemporaryDirectory(prefix='firewall-cli-pam-') as home:
 os.environ.update(HOME=home,AI_ACCESS='off',SPARK_SHELL_NO_APPLY='1',SPARK_SHELL_ROOT=home+'/root',
                   DBUS_SESSION_BUS_ADDRESS='unix:path='+home+'/no-session',XDG_RUNTIME_DIR=home+'/run')
 for key,name in [('CONFIG','config'),('STATE','state'),('DATA','data'),('CACHE','cache')]:
  os.environ['XDG_'+key+'_HOME']=home+'/'+name
 repo=pathlib.Path(sys.argv[1]).parent
 result=subprocess.run(['sh',str(repo/'spark-shell'),'firewall','reconcile',sys.argv[2]],capture_output=True,timeout=25)
 try:
  output=json.loads(result.stdout)
  verified=result.returncode==0 and output.get('status')=='succeeded' and output.get('phase')=='reconciled'
 except ValueError:
  verified=False
 print('VERIFIED' if verified else 'REFUSED',flush=True)
'''
        conversation(account, selected['reference'], password, mode, code=code,
                     rounds=1, expected_prompts=4 if mode == 'success' else 2, approve=True)
        print('PASS: unprivileged full CLI ' + mode + ', exact human consent, fresh native PAM, AI disabled; simulated prior intent, no native policy write', flush=True)
    finally:
        try:
            if seeded is not None:
                with Module() as module, Journal(firewall_root.DIRECTORY, native.check) as journal:
                    actual = record(journal.read())
                    unchanged = actual == seeded
                    retired = actual['retired']
                    reconciled = (actual['current'] is None and actual['pending'] is None
                        and retired is not None and retired['current'] is None and retired['pending'] == seeded['pending']
                        and actual['last'] == dict(receipt=retired['receipt'], status='reconciled')
                        and Firewall(journal, native, module, lambda: None).observed()['binding'] == retired['absence'])
                    if not (unchanged or reconciled):
                        raise RuntimeError('preserve an external fixture journal change for review')
                    if journal.contents()[1] != journal.observed:
                        raise RuntimeError('the fixture journal changed during cleanup')
                    os.unlink('state.json', dir_fd=journal.folder)
                    os.fsync(journal.folder)
        finally:
            native.close()


def main():
    fence()
    if sys.argv[1:]:
        raise RuntimeError('run the disposable firewall authentication proof without arguments')
    caller = os.environ.get('SUDO_UID', '')
    if not caller.isdecimal() or int(caller) < 1000:
        raise RuntimeError('the firewall authentication proof needs an unprivileged fixture account')
    account = pwd.getpwuid(int(caller))
    if firewall_root.DIRECTORY.exists() or firewall_root.DIRECTORY.is_symlink():
        raise RuntimeError('preserve existing firewall recovery state; use a fresh disposable fixture')
    # No current record means undo cannot dispatch, even if a reference could
    # coincidentally match. This proof never enables a policy on the VM NIC.
    code = '''import signal,sys
sys.path.insert(0,sys.argv[1])
from firewall_client import invoke, Refused
signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM,signal.SIGTERM})
request = dict(action='undo',reference='firewall:'+sys.argv[2],receipt='a'*64,policy=None,seconds=30)
for _ in range(int(sys.argv[3])):
 try:
  invoke(request)
  raise RuntimeError('an absent firewall undo unexpectedly succeeded')
 except Refused as error:
  accepted = error.status == 'failed' and getattr(error,'receipt',None) == request['receipt']
  if not accepted and getattr(error,'receipt',None) is not None:
   raise RuntimeError('refused authorization unexpectedly reached an elevated operation')
  print('VERIFIED' if accepted else 'REFUSED',flush=True)
'''
    before = generation()
    with installed():
        try:
            with credential(account) as password:
                for mode in ('success', 'deny', 'cancel'):
                    conversation(account, hashlib.sha256(os.urandom(32)).hexdigest(), password, mode, code=code)
                    if generation() != before or (firewall_root.DIRECTORY / 'state.json').exists():
                        raise RuntimeError('the authentication proof changed native policy or a managed record')
                    print('PASS: native firewall authentication ' + mode + ', fresh authorization and credential isolation', flush=True)
                for mode in ('success', 'deny', 'cancel'):
                    terminal_authentication(account, password, mode)
                    if generation() != before:
                        raise RuntimeError('the terminal authentication proof changed native policy')
                for mode in ('success', 'deny', 'cancel'):
                    observer_authentication(account, password, mode)
                    if generation() != before or (firewall_root.DIRECTORY / 'state.json').exists():
                        raise RuntimeError('the observer proof changed native policy or a managed record')
        finally:
            if firewall_root.DIRECTORY.exists():
                entries = list(firewall_root.DIRECTORY.iterdir())
                if any(path.name != '.lock' for path in entries):
                    raise RuntimeError('preserve unexpected fixture firewall state for review')
                for path in entries:
                    path.unlink()
                firewall_root.DIRECTORY.rmdir()
    print('PASS: original fixture credentials, administrator membership, helper files and policy restored', flush=True)


def observer_authentication(account, password, mode):
    code = '''import json,os,pathlib,queue,signal,subprocess,sys,tempfile,threading,time
for owned in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT): signal.signal(owned,signal.SIG_IGN)
signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGHUP,signal.SIGINT})
with tempfile.TemporaryDirectory(prefix='firewall-observer-pam-') as home:
 env=dict(os.environ,HOME=home,SPARK_SHELL_NO_APPLY='1',SPARK_SHELL_ROOT=home+'/root',
          DBUS_SESSION_BUS_ADDRESS='unix:path='+home+'/no-session',XDG_RUNTIME_DIR=home+'/run',
          SPARK_SHELL_PROVIDE_POLL='.1')
 for key,name in [('CONFIG','config'),('STATE','state'),('DATA','data'),('CACHE','cache')]: env['XDG_'+key+'_HOME']=home+'/'+name
 repo=pathlib.Path(sys.argv[1]).parent
 process=subprocess.Popen(['sh',str(repo/'spark-shell'),'provide','firewall'],env=env,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
 messages=queue.Queue()
 reader=threading.Thread(target=lambda:[messages.put(json.loads(line)) for line in process.stdout],daemon=True)
 reader.start()
 sequence=0
 def send(method,**params):
  global sequence
  sequence+=1
  process.stdin.write(json.dumps(dict(jsonrpc='2.0',id=sequence,method=method,params=params))+'\\n');process.stdin.flush()
  while True:
   value=messages.get(timeout=20)
   if value.get('id')==sequence:
    assert 'error' not in value
    return value['result']
 try:
  send('initialize',protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='test',version='0'))
  process.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\\n');process.stdin.flush()
  send('tools/list');send('resources/list')
  uri=dict(uri='spark-shell://firewall/rows')
  for _ in range(int(sys.argv[3])):
   send('resources/subscribe',**uri);send('resources/subscribe',**uri)
   states=[]
   for index in range(3):
    deadline=time.monotonic()+20
    while True:
     result=send('resources/read',**uri)
     state=json.loads(result['contents'][0]['text'])['state']
     if state!='native firewall authorization pending': break
     assert time.monotonic()<deadline
     time.sleep(.05)
    states.append(state)
    if index==0: time.sleep(3.2)
   send('resources/unsubscribe',**uri)
   print('VERIFIED' if all(state=='managed policy inactive' for state in states) else 'REFUSED',flush=True)
 finally:
  process.stdin.close()
  process.wait(timeout=10);reader.join(timeout=2);process.stdout.close()
'''
    conversation(account, secrets.token_hex(32), password, mode, code=code)
    print('PASS: native firewall observation ' + mode + ', one fresh PAM authorization per subscription, cached polls, unsubscribe and credential isolation', flush=True)


if __name__ == '__main__':
    main()
