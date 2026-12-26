"""Managed native firewall policy, separate from every other native policy.

Rules are ordered, public predicates. A disabled policy passes this layer;
another native chain may still drop traffic. Compilation only creates new
managed chains and never changes a table belonging to another owner.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import struct
import subprocess
import sys

from firewall_nft import Refused, TABLE
from firewall_readback import rules as native_rules, elements as native_elements

MAX_RULES = 128
READ_GUARD = '''import ctypes,errno,os,signal,stat,sys
parent = int(sys.argv[1])
if os.getppid() != parent or os.stat(sys.argv[2]).st_mode & (stat.S_ISUID | stat.S_ISGID):
    os._exit(125)
try:
    if os.getxattr(sys.argv[2], 'security.capability'):
        os._exit(125)
except OSError as error:
    if error.errno not in (errno.ENODATA, errno.EOPNOTSUPP):
        os._exit(125)
lib = ctypes.CDLL(None, use_errno=True)
lib.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
lib.prctl.restype = ctypes.c_int
if lib.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
    os._exit(125)
signal.signal(signal.SIGALRM, signal.SIG_DFL)
signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGALRM})
signal.alarm(5)
os.execv(sys.argv[2], sys.argv[2:])
'''


def validate(policy):
    # 'discovery' is network discovery's switch, stored only while it is on (a missing key is off): the helper fills it
    # in, never a caller (firewall_root.arguments refuses it), and its rule is a built-in one (compile_policy)
    if (not isinstance(policy, dict) or set(policy) - {'discovery'} != {'enabled', 'inbound', 'outbound', 'rules'}
            or 'discovery' in policy and policy['discovery'] is not True
            or type(policy['enabled']) is not bool or policy['inbound'] not in ('accept', 'drop')
            or policy['outbound'] not in ('accept', 'drop') or not isinstance(policy['rules'], list)
            or len(policy['rules']) > MAX_RULES):
        raise Refused('provide a complete, bounded managed firewall policy')
    seen = set()
    for rule in policy['rules']:
        if (not isinstance(rule, dict) or set(rule) != {'id', 'direction', 'verdict', 'protocol', 'port', 'interface'}
                or not isinstance(rule['id'], str) or not re.fullmatch(r'[0-9a-f]{32}', rule['id'])
                or rule['id'] in seen or rule['direction'] not in ('input', 'output')
                or rule['verdict'] not in ('accept', 'drop')
                or rule['protocol'] not in ('any', 'tcp', 'udp', 'icmp', 'icmpv6')):
            raise Refused('each firewall rule needs a unique identity and supported traffic predicate')
        seen.add(rule['id'])
        port, interface = rule['port'], rule['interface']
        if port is not None and (rule['protocol'] not in ('tcp', 'udp') or type(port) is not int or not 1 <= port <= 65535):
            raise Refused('choose a valid TCP or UDP firewall port')
        if interface is not None and (not isinstance(interface, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,15}', interface)):
            raise Refused('choose an exact interface name or all interfaces')
    return copy.deepcopy(policy)


def discovery(policy, on):
    """POLICY with network discovery's key as ON: stored only when it is on."""
    policy = {key: value for key, value in policy.items() if key != 'discovery'}
    if on:
        policy['discovery'] = True
    return policy


def compile_policy(native, revision, policy):
    """Whole-plan validation precedes the first native message allocation."""
    policy = validate(policy)
    if not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{32}', revision):
        raise Refused('the managed firewall revision is invalid')
    commands = []
    for direction, default, suffix in (('input', 'inbound', 'i'), ('output', 'outbound', 'o')):
        chain = 'c_' + revision + '_' + suffix
        commands.append(native.chain(chain))
        if policy['enabled']:
            for rule in policy['rules']:
                if rule['direction'] == direction:
                    commands.append(native.filter(chain, **{key: value for key, value in rule.items() if key != 'id'}))
            # These explicit defaults follow user rules. An authorized drop
            # can therefore affect established traffic and must be trialled.
            commands.extend((native.established(chain),
                native.filter(chain, 'accept', interface='lo', direction=direction),
                native.filter(chain, 'accept', protocol='icmp', direction=direction),
                native.filter(chain, 'accept', protocol='icmpv6', direction=direction),
                native.dhcp_client(chain, 4, direction), native.dhcp_client(chain, 6, direction)))
            if policy.get('discovery'):   # after the person's rules, so a drop of theirs wins, and before the default
                commands.extend((native.mdns(chain, 4, direction), native.mdns(chain, 6, direction)))
        commands.append(native.filter(chain, policy[default] if policy['enabled'] else 'accept'))
    return commands


def native_read(native, arguments):
    """Fixed passive inventories, bounded even after the requesting host dies."""
    if arguments == ['firewalld-owner']:
        program, limit = 'dbus-send', 4096
        command = ['--system', '--print-reply', '--reply-timeout=1500', '--dest=org.freedesktop.DBus',
                   '/org/freedesktop/DBus', 'org.freedesktop.DBus.NameHasOwner',
                   'string:org.fedoraproject.FirewallD1']
    elif arguments in (['tables'], ['chains'], ['table', 'inet', TABLE]):
        program, limit = 'nft', 4 * 1024 * 1024
        command = ['--json', '--stateless', 'list', *arguments]
    else:
        raise Refused('choose a supported native firewall inventory')
    executable = shutil.which(program, path='/usr/sbin:/usr/bin:/sbin:/bin')
    if executable is None:
        raise Refused('the native firewall inventory command is unavailable')
    native.check()
    try:
        # The fixed child owns both bounds, including after its caller is
        # killed. Its alarm survives exec; no shell or caller program is used.
        process = subprocess.Popen([sys.executable, '-B', '-I', '-c', READ_GUARD, str(os.getpid()),
            executable, *command],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'})
    except OSError:
        raise Refused('the native firewall inventory could not start') from None
    data = bytearray()
    try:
        while True:
            native.check()
            if not select.select([process.stdout], [], [], .05)[0]:
                continue
            part = os.read(process.stdout.fileno(), 65536)
            if not part:
                break
            data.extend(part)
            if len(data) > limit:
                raise Refused('native firewall discovery exceeded its supported size')
        while process.poll() is None:
            native.check()
            try:
                process.wait(timeout=.05)
            except subprocess.TimeoutExpired:
                pass
        if process.returncode:
            raise Refused('the native firewall state could not be read')
        return bytes(data)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        process.stdout.close()


def native_json(native, arguments):
    """Bounded nftables discovery; stderr never becomes public data."""
    if arguments not in (['tables'], ['chains'], ['table', 'inet', TABLE]):
        raise Refused('choose a supported native firewall inventory')
    data = native_read(native, arguments)
    try:
        document = json.loads(data)
        if not isinstance(document, dict) or not isinstance(document.get('nftables'), list):
            raise ValueError()
        return document['nftables']
    except (ValueError, TypeError, RecursionError):
        raise Refused('the native firewall returned an invalid snapshot') from None


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def snapshot(native):
    """Public state at one generation within a boot and network namespace.

    Foreign policies are inventoried, never copied into a managed change.
    This fingerprint is NOT a reusable selection or timer identity: native
    JSON rounds timeouts and cannot reveal deletion/reinsertion or a module
    reload. The operation layer must add an observed native lifetime before
    exposing references or authorizing mutations and recovery.
    """
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', boot):
        raise Refused('the native firewall boot identity is unavailable')
    try:
        cookie = struct.unpack('=Q', native.socket.getsockopt(socket.SOL_SOCKET, 71, 8))[0]  # SO_NETNS_COOKIE
    except (OSError, struct.error):
        raise Refused('the kernel cannot bind this firewall network namespace') from None
    if not cookie:
        raise Refused('the kernel firewall namespace identity is unavailable')
    before = native.generation()
    tables = [row['table'] for row in native_json(native, ['tables']) if isinstance(row, dict) and 'table' in row]
    selected = [row for row in tables if row.get('family') == 'inet' and row.get('name') == TABLE]
    if len(selected) > 1:
        raise Refused('the native firewall table identity is ambiguous')
    owned = native_json(native, ['table', 'inet', TABLE]) if selected else []
    rules = native_rules(native) if selected else []
    trials, live_trials = {}, {}
    for row in owned:
        if isinstance(row, dict) and isinstance(row.get('set'), dict):
            selector = row['set'].get('name')
            if isinstance(selector, str) and re.fullmatch('s_[0-9a-f]{32}', selector):
                live_trials[selector] = native_elements(native, selector)
                trials[selector] = [{'timeout_ms': value['timeout_ms']} for value in live_trials[selector]]
    chains = [row['chain'] for row in native_json(native, ['chains']) if isinstance(row, dict) and 'chain' in row]
    if before != native.generation():
        raise Refused('native firewall policy changed during discovery; refresh its state')
    objects = [row for row in owned if not isinstance(row, dict) or 'metainfo' not in row]
    # A live element's remaining lifetime is volatile. Its key and configured
    # timeout remain in the fingerprint; expiry removes the element entirely.
    def stable(value):
        if isinstance(value, dict):
            return {key: stable(item) for key, item in value.items() if key != 'expires'}
        if isinstance(value, list):
            return [stable(item) for item in value]
        return value
    identity = {'boot': boot, 'namespace': cookie, 'objects': stable(objects), 'native_rules': rules, 'native_trials': trials}
    return {'generation': before, 'identity': identity, 'fingerprint': digest(identity),
            'table': selected[0] if selected else None, 'objects': objects, 'live_trials': live_trials,
            'other_tables': [row for row in tables if row not in selected],
            'other_chains': [row for row in chains if row.get('family') != 'inet' or row.get('table') != TABLE]}
