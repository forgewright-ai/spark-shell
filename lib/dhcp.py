#!/usr/bin/env python3
"""IPv4 settings for dhcpcd's native, single-interface configuration.

The 10.1, 10.3 and 10.5 control protocols are used by dhcpcd's own clients. Read the
live owner before editing its fixed config path. Root keeps private undo
records; the caller gets only a token. No service is started or replaced.
"""
import fcntl
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import select
import socket
import stat
import struct
import sys
import tempfile
import time

# Also works when invoked by the permission helper with Python isolation. Last on the path: as root, no file
# beside this one stands in for a module of Python's own.
sys.path.append(str(Path(__file__).resolve().parent))
from network import Refused, changes, device_name, reference, selected_device, FIELDS

CONFIG = Path('/etc/dhcpcd.conf')
STATE = Path('/var/lib/spark-shell-network')
SOCKET = '/run/dhcpcd/sock'
READ_SOCKET = '/run/dhcpcd/unpriv.sock'
NATIVE = {'ip_address', 'routers', 'domain_name_servers'}
DEFAULT = dict(zip(FIELDS, ('auto', '', '', '', 'no')))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def interface_identity(device):
    """Kernel namespace and sysfs object incarnation, not a reusable name."""
    device_name(device)
    try:
        folder = Path('/sys/class/net') / device
        before = folder.stat()
        index = (folder / 'ifindex').read_text().strip()
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        namespace = Path('/proc/self/ns/net').stat().st_ino
        after = folder.stat()
        # No ctime: a kernfs inode evicted under memory pressure comes back with a new one.
        incarnation = (before.st_dev, before.st_ino)
        if (incarnation != (after.st_dev, after.st_ino)
                or not index.isdecimal() or not re.fullmatch(r'[0-9a-f-]{36}', boot)):
            raise ValueError()
        return dict(boot=boot, namespace=namespace, index=index, incarnation=list(incarnation))
    except (OSError, ValueError) as exc:
        raise Refused('the native interface identity is unavailable; refresh its settings') from exc


def selection_identity(device, pid):
    try:
        # comm may contain spaces and parentheses; the numeric fields follow
        # its last closing parenthesis. Field 22 is the monotonic start time.
        started = Path('/proc', str(pid), 'stat').read_text().rpartition(') ')[2].split()[19]
        if not started.isdecimal():
            raise ValueError()
        return dict(backend='dhcpcd', pid=pid, started=started, device=interface_identity(device))
    except (PermissionError, FileNotFoundError) as exc:
        # hidepid: /proc shows this account no process of root's, so dhcpcd is there and unseen.
        try:
            Path('/proc/1/stat').read_bytes()
        except OSError:
            raise Refused("this system hides other accounts' processes, so dhcpcd's settings cannot be read here") from exc
        raise Refused('the native network owner changed; refresh its settings') from exc
    except (OSError, ValueError, IndexError) as exc:
        raise Refused('the native network owner changed; refresh its settings') from exc


def revalidate_interface(device, expected):
    if isinstance(expected.get('incarnation'), list):  # an older receipt also holds the ctime
        expected = dict(expected, incarnation=expected['incarnation'][:2])
    if interface_identity(device) != expected:
        raise Refused('the selected native interface changed; refresh its settings')


def revalidate_selection(device, pid, expected):
    owner(device, pid, mutation=True)
    if selection_identity(device, pid) != expected:
        raise Refused('the selected native network owner or interface changed; refresh its settings')


def connect(path):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(3)
    try:
        sock.connect(path)
        # Linux reports the server's credentials, not a client-supplied PID.
        peer = struct.unpack('3i', sock.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if peer[1] != 0:
            raise Refused('the native network socket is not root owned')
        return sock, peer[0]
    except Exception:
        sock.close()
        raise


def take(sock, count):
    data = b''
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise Refused('dhcpcd closed its native control connection')
        data += part
    return data


def size(sock, limit):
    value = struct.unpack('@N', take(sock, struct.calcsize('@N')))[0]
    if value > limit:
        raise Refused('dhcpcd returned an unsupported control response')
    return value


def block(sock):
    return take(sock, size(sock, 1048576)).decode().rstrip('\0')


def legacy_barrier(sock, expected):
    """Require a native reply after a legacy command, retrying only probes.

    Legacy proxies can discard a version probe read together with --listen
    or -n. A transmit queue becoming empty does not prove recv has returned.
    Retry the harmless probe, never the mutation, until an actual version
    reply confirms that this connection has progressed. This acknowledges
    listener registration, not rebind completion; await_live still requires
    the native interface event. Preserve framing across partial reads and
    ignore complete pre-rebind events on the listener.
    """
    deadline = time.monotonic() + 3
    probe_at = 0
    header = struct.calcsize('@N')
    data, length = bytearray(), None
    while time.monotonic() < deadline:
        now = time.monotonic()
        if now >= probe_at:
            sock.sendall(b'--version\n\0')
            probe_at = now + .1
        if not select.select([sock], [], [], min(.05, max(0, deadline - now)))[0]:
            continue
        part = sock.recv((header if length is None else length) - len(data))
        if not part:
            raise Refused('dhcpcd closed its native control connection')
        data.extend(part)
        if length is None and len(data) == header:
            length = struct.unpack('@N', data)[0]
            if not 1 <= length <= 1048576:
                raise Refused('dhcpcd returned an unsupported control response')
            data.clear()
        elif length is not None and len(data) == length:
            try:
                value = data.decode().rstrip('\0')
            except UnicodeError as exc:
                raise Refused('dhcpcd returned an unsupported control response') from exc
            if value == expected:
                return
            if not all('=' in field for field in value.split('\0')):
                raise Refused('the native network owner changed')
            data.clear()
            length = None
    raise Refused('the native network service did not acknowledge its control request')


def read_socket():
    # 10.5 has one socket with native read/control group authorization.
    return READ_SOCKET if Path(READ_SOCKET).is_socket() else SOCKET


def protocol(sock):
    sock.sendall(b'--version\n\0')
    version = block(sock)
    if not re.fullmatch(r'10\.(1|3|5)\.[0-9]+', version):
        raise Refused('this dhcpcd control version is not supported yet')
    return version


def permission_result(sock):
    if struct.unpack('@i', take(sock, struct.calcsize('@i')))[0] != 0:
        raise Refused('the native network service denied permission')


def query(command):
    sock, pid = connect(read_socket())
    with sock:
        version = protocol(sock)
        if command == '--version':
            return pid, version
        sock.sendall(command.encode() + b'\0')
        if command == '--getinterfaces':
            if version.startswith('10.5.'):
                permission_result(sock)
            result = [dict(x.split('=', 1) for x in block(sock).split('\0')
                           if '=' in x) for _ in range(size(sock, 1024))]
        else:
            result = block(sock)
    return pid, result


def mutation_safe(version):
    return bool(re.fullmatch(r'10\.(1|3)\.[0-9]+', version))


def held(version):
    # one sentence for a refused change; the page shows its two halves, a row each (a row is cut at the window's width)
    return 'a fixed address or DNS is not set from here: dhcpcd ' + version + ' can stop when asked to change'


def require_mutation(version=None):
    """Keep unsafe native control writers out of configuration transactions.

    The 10.5 writer frees a failed socket before its callback frees it again.
    Closing a subscriber (including caller SIGKILL) can terminate the daemon.
    Keep read protocol support separate; a fixed native build needs explicit
    interruption validation before this gate can admit it.
    """
    if version is None:
        _, version = query('--version')
    if not mutation_safe(version):
        raise Refused(held(version), 'failed')


def owner(device, expected=None, mutation=False):
    pid, version = query('--version')
    if not re.fullmatch(r'10\.(1|3|5)\.[0-9]+', version):
        raise Refused('this dhcpcd control version is not supported yet')
    if mutation:
        require_mutation(version)
    config_pid, config = query('--getconfigfile')
    state_pid, rows = query('--getinterfaces')
    if (pid != config_pid or pid != state_pid or
            expected is not None and pid != expected or config != str(CONFIG)):
        raise Refused('the native network owner or config changed')
    rows = [r for r in rows if r.get('interface') == device]
    if not rows:
        raise Refused('dhcpcd does not own this interface')
    return pid, rows


def read_config():
    fd = os.open(CONFIG, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_mode & 0o022 or info.st_nlink != 1 or
                info.st_size > 1048576):
            raise Refused('the native network config needs administrator review')
        return stream.read(), info


def section(text, device):
    """Keep native lines verbatim; refuse ambiguous scopes and special modes."""
    lines = text.splitlines(keepends=True)
    start, end, scope = len(lines), len(lines), None
    settings = DEFAULT.copy()
    found = set()
    for i, line in enumerate(lines):
        words = line.split('#', 1)[0].strip().split(None, 1)
        if not words:
            continue
        key, value = words[0], words[1].strip() if len(words) > 1 else ''
        if key in ('profile', 'ssid', 'fallback', 'include') or '\\' in line:
            raise Refused('use native dhcpcd settings for profiles or special scopes')
        if key == 'interface':
            if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,15}', value):
                raise Refused('use native dhcpcd settings for interface patterns')
            if scope == device:
                end = i
            scope = value
            if scope == device:
                if start != len(lines):
                    raise Refused('the native interface has more than one section')
                start = i
            continue
        if scope not in (None, device):
            continue
        if key in ('noipv4', 'nodhcp', 'inform', 'request', 'arping',
                   'noarp', 'nogateway', 'ipv4only', 'ipv6only', 'nooption'):
            raise Refused('use native dhcpcd settings for this special mode')
        if key == 'nohook' and 'resolv.conf' in value.split(','):
            raise Refused('native DNS hooks are disabled for this connection')
        if key != 'static':
            continue
        field, sep, val = value.partition('=')
        if field not in NATIVE:
            if field in ('ip6_address', 'domain_search', 'domain_name'):
                continue
            raise Refused('use native dhcpcd settings for custom static options')
        if scope is None or not sep or field in found:
            raise Refused('use native dhcpcd settings for shared or repeated IPv4 fields')
        found.add(field)
        if field == 'ip_address':
            settings.update(changes('address', [val, 'none']))
        elif field == 'routers':
            if val:
                settings['ipv4.gateway'] = val
        elif val:
            settings.update(changes('dns', [','.join(val.split())]))
        else:
            raise Refused('use native dhcpcd settings for explicitly disabled DNS')
    if 'routers' in found and settings['ipv4.method'] == 'auto':
        raise Refused('use native dhcpcd settings for custom DHCP routes')
    if settings['ipv4.gateway']:
        changes('address', [settings['ipv4.addresses'], settings['ipv4.gateway']])
    return ''.join(lines[:start]), ''.join(lines[start:end]), ''.join(lines[end:]), settings


def render(old, device, settings):
    return render_edits(old, device, settings)[0]


def render_edits(old, device, settings):
    """Edit only public IPv4 directives; comments and native keys stay put.

    The inverse contains only these validated public directives and offsets.
    Native authentication tokens and even comments never enter a receipt.
    """
    wanted = dict.fromkeys(NATIVE)
    if settings['ipv4.method'] == 'manual':
        wanted.update(ip_address=settings['ipv4.addresses'], routers=settings['ipv4.gateway'])
    if settings['ipv4.ignore-auto-dns'] == 'yes':
        wanted['domain_name_servers'] = settings['ipv4.dns'].replace(',', ' ')
    kept, edits, offset, seen = [], [], 0, set()
    for line in old.splitlines(keepends=True):
        public, marker, comment = line.partition('#')
        words = public.strip().split(None, 1)
        if (len(words) == 2 and words[0] == 'static' and
                words[1].partition('=')[0] in NATIVE):
            field = words[1].partition('=')[0]
            seen.add(field)
            indent = public[:len(public) - len(public.lstrip())]
            value = wanted[field]
            replacement = (indent if marker else '') if value is None else (
                indent + 'static ' + field + '=' + value + (' ' if marker else '\n'))
            if replacement != public:
                edits.append(dict(offset=offset, before=public, after=replacement))
            kept.append(replacement + marker + comment)
        else:
            kept.append(line)
        offset += len(line)
    appended = ''
    if not old:
        appended = 'interface ' + device + '\n'
    for field in ('ip_address', 'routers', 'domain_name_servers'):
        if field not in seen and wanted[field] is not None:
            appended += 'static ' + field + '=' + wanted[field] + '\n'
    if appended:
        if kept and not kept[-1].endswith('\n'):
            appended = '\n' + appended
        edits.append(dict(offset=len(old), before='', after=appended))
        kept.append(appended)
    return ''.join(kept), edits


def invert_edits(edits):
    result, shift = [], 0
    for edit in edits:
        result.append(dict(offset=edit['offset'] + shift, before=edit['after'], after=edit['before']))
        shift += len(edit['after']) - len(edit['before'])
    return result


def apply_edits(text, edits):
    result, end = [], 0
    for edit in edits:
        offset, before, after = edit['offset'], edit['before'], edit['after']
        if not isinstance(offset, int) or not end <= offset <= len(text) or text[offset:offset + len(before)] != before:
            raise Refused('native network fields changed since this receipt')
        result.extend((text[end:offset], after))
        end = offset + len(before)
    return ''.join([*result, text[end:]])


def config_identity(info):
    return (info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns,
            info.st_uid, info.st_gid, info.st_mode, info.st_nlink, info.st_size)


def replace_config(before, after, info, guard=lambda: None):
    # Never follow a replacement link or silently overwrite a later native edit.
    current, now = read_config()
    if current != before or config_identity(now) != config_identity(info):
        raise Refused('native network settings changed during apply')
    fd, name = tempfile.mkstemp(prefix='.spark-network-', dir=CONFIG.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            os.fchown(stream.fileno(), info.st_uid, info.st_gid)
            stream.write(after)
            stream.flush()
            os.fsync(stream.fileno())
        current, now = read_config()
        if current != before or config_identity(now) != config_identity(info):
            raise Refused('native network settings changed during apply')
        guard()
        current, now = read_config()
        if current != before or config_identity(now) != config_identity(info):
            raise Refused('native network settings changed during apply')
        os.replace(name, CONFIG)
        directory = os.open(CONFIG.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def rebind(device, pid, target, selected, authorized=lambda: None):
    owner(device, pid, mutation=True)
    server, version = query('--version')
    if server != pid:
        raise Refused('the native network owner changed')
    require_mutation(version)
    listener, server = connect(read_socket())
    try:
        if server != pid:
            raise Refused('the native network owner changed')
        # In 10.5 the first command decides whether a socket can listen.
        # A version query here makes it command-only and silently loses events.
        listener.sendall(b'--listen\n\0')
        if version.startswith('10.5.'):
            permission_result(listener)
        else:
            legacy_barrier(listener, version)
        sock, server = connect(SOCKET)
        with sock:
            if server != pid:
                raise Refused('the native network owner changed')
            if protocol(sock) != version:
                raise Refused('the native network owner changed')
            # The CLI can start a daemon. Address only the existing owner.
            authorized()
            revalidate_interface(device, target)
            revalidate_selection(device, pid, selected)
            sock.sendall(b'dhcpcd\0-n\0' + device.encode() + b'\n\0')
            if version.startswith('10.5.'):
                permission_result(sock)
                if protocol(sock) != version:
                    raise Refused('the native network owner changed')
            else:
                legacy_barrier(sock, version)
        return listener
    except Exception:
        listener.close()
        raise


def live_matches(rows, settings):
    for row in rows:
        if row.get('if_up') != 'true' or not row.get('new_ip_address'):
            continue
        if settings['ipv4.method'] == 'manual':
            address = row['new_ip_address'] + '/' + row.get('new_subnet_cidr', '')
            if address != settings['ipv4.addresses'] or row.get('reason') != 'STATIC':
                continue
            if row.get('new_routers', '') != settings['ipv4.gateway']:
                continue
        elif (not row.get('new_dhcp_server_identifier') or
              row.get('reason') not in ('BOUND', 'RENEW', 'REBIND', 'REBOOT')):
            continue
        if (settings['ipv4.ignore-auto-dns'] == 'yes' and
                row.get('new_domain_name_servers', '').split() !=
                settings['ipv4.dns'].split(',')):
            continue
        return True
    return False


def await_live(device, pid, settings, text, listener):
    deadline = time.monotonic() + 15
    with listener:
        while time.monotonic() < deadline:
            owner(device, pid)
            if read_config()[0] != text:
                raise Refused('native network settings changed during apply')
            if not select.select([listener], [], [], .2)[0]:
                continue
            row = dict(x.split('=', 1) for x in block(listener).split('\0')
                       if '=' in x)
            if row.get('interface') == device and live_matches([row], settings):
                # The event belongs to this apply, including DNS -> automatic.
                if read_config()[0] != text:
                    raise Refused('native network settings changed during apply')
                return
    raise Refused('dhcpcd did not confirm the requested IPv4 settings')


def write_record(token, record):
    fd, name = tempfile.mkstemp(dir=STATE)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, STATE / (token + '.json'))
        directory = os.open(STATE, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def restore_config(before, after, guard=lambda: None):
    """Put the prior bytes back while the file is still this apply's write.

    dhcpcd is not asked: it may be gone. A later edit stays.
    """
    try:
        current, info = read_config()
        if current == after:
            replace_config(after, before, info, guard)
            return
    except OSError as disk:
        raise Refused('apply failed; prior native network settings could not be restored') from disk
    except Refused:
        pass  # the file changed under the write, or needs review
    raise Refused('native network settings changed; inspect them before recovery')


def transaction(device, before, after, old, new, settings, pid, uid, target=None, selected=None, edits=None, token=None, authorized=lambda: None):
    authorized()
    owner(device, pid, mutation=True)
    target = interface_identity(device) if target is None else target
    selected = selection_identity(device, pid) if selected is None else selected
    revalidate_interface(device, target)
    if before == after:
        return {'receipt': 'network settings already match'}
    token = token or hashlib.sha256(os.urandom(32)).hexdigest()
    if not re.fullmatch('[0-9a-f]{64}', token):
        raise Refused('invalid native recovery receipt')
    if edits is None:
        rendered, edits = render_edits(old, device, settings)
        if rendered != new:
            raise Refused('native network recovery fields do not match the change')
    record = dict(device=device, target=target, uid=uid, edits=edits,
                  previous=digest(before), expected=digest(after), ready=False)
    write_record(token, record)
    current, info = read_config()
    if current != before:
        raise Refused('native network settings changed during apply')
    owner(device, pid, mutation=True)
    revalidate_interface(device, target)
    revalidate_selection(device, pid, selected)
    def apply_guard():
        authorized()
        revalidate_selection(device, pid, selected)
    def recovery_guard():
        authorized()
        revalidate_interface(device, target)
    replace_config(before, after, info, apply_guard)
    try:
        revalidate_interface(device, target)
        listener = rebind(device, pid, target, selected, authorized)
        await_live(device, pid, settings, after, listener)
        revalidate_interface(device, target)
    except (OSError, Refused) as exc:
        # The record keeps how far recovery got: restored is the file,
        # live is dhcpcd confirming it.
        record.update(restored=False, live=False)
        try:
            revalidate_interface(device, target)
            restore_config(before, after, recovery_guard)
            record['restored'] = True
            try:
                # dhcpcd may have exited or restarted: take the owner again,
                # with the checks of a first run.
                pid, _ = owner(device)
                recovery_owner = selection_identity(device, pid)
                revalidate_interface(device, target)
                listener = rebind(device, pid, target, recovery_owner, authorized)
                await_live(device, pid, section(before, device)[3], before, listener)
                revalidate_interface(device, target)
            except (OSError, Refused) as recovery:
                raise Refused('prior config restored; native connection recovery is not confirmed') from recovery
            record['live'] = True
            raise Refused('apply failed; prior native network settings restored and confirmed') from exc
        except Refused as recovery:
            if not record['live']:
                recovery.status = 'unconfirmed'
            raise
        finally:
            try:
                write_record(token, record)
            except OSError:
                pass  # the error above still says how far recovery got
    record['ready'] = True
    write_record(token, record)
    receipt = 'native network settings applied to ' + device
    if settings['ipv4.method'] == 'manual' and not settings['ipv4.dns']:
        receipt += '; set DNS explicitly for this static connection'
    return {'receipt': receipt, 'undo': token}


def run(action, device, values, check=False, receipt=None, caller_uid=None, authorized=lambda: None):
    if action == 'show':
        device_name(device)
        pid, _ = owner(device)
        target = selection_identity(device, pid)
        text, _ = read_config()
        owner(device, pid)
        if selection_identity(device, pid) != target:
            raise Refused('the native network owner changed; refresh its settings')
        # the page offers a change only where one can be made: this release's own answer, with its reason
        _, version = query('--version')
        safe = mutation_safe(version)
        return dict(device=device, profile='dhcpcd:' + device,
                    settings=section(text, device)[3], target=reference(device, target),
                    version=version, mutable=safe, **({} if safe else {'why': held(version)}))
    if os.geteuid() != 0 and (not check or action == 'restore'):
        raise Refused('native dhcpcd settings require administrator permission')
    authorized()
    uid = int(os.environ.get('SUDO_UID', os.getuid())) if caller_uid is None else caller_uid
    if type(uid) is not int or not 0 <= uid < 2**32:
        raise Refused('the native authorization caller is invalid')
    require_mutation()
    if not check:
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not check or action == 'restore':
        info = STATE.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise Refused('the native network undo directory needs administrator review')
    lock = nullcontext() if check else os.fdopen(os.open(STATE / 'lock', os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600), 'w')
    with lock as stream:
        if not check:
            fcntl.flock(stream, fcntl.LOCK_EX)
        edits = None
        if receipt is not None and (not re.fullmatch('[0-9a-f]{64}', receipt) or (STATE / (receipt + '.json')).exists()):
            raise Refused('the native recovery receipt is invalid or already used')
        if action == 'restore':
            if values or not re.fullmatch('[0-9a-f]{64}', device):
                raise Refused('choose a network undo receipt')
            try:
                record = json.loads((STATE / (device + '.json')).read_text())
                if record['uid'] != uid or 'edits' not in record or 'previous' not in record:
                    raise ValueError()
            except (OSError, ValueError, KeyError) as exc:
                raise Refused('that native network undo receipt is not available') from exc
            device = device_name(record['device'])
            target = record.get('target')
            if not isinstance(target, dict):
                raise Refused('this older receipt has no native device identity; inspect recovery in the native manager')
            revalidate_interface(device, target)
            pid, _ = owner(device)
            selected = selection_identity(device, pid)
            before, _ = read_config()
            prefix, old, suffix, _ = section(before, device)
            if not record['ready'] and digest(before) == record['previous']:
                revalidate_selection(device, pid, selected)
                if check:
                    return {}
                listener = rebind(device, pid, target, selected, authorized)
                await_live(device, pid, section(before, device)[3], before, listener)
                revalidate_interface(device, target)
                return {'receipt': 'previous native network settings confirmed on ' + device}
            if digest(before) != record['expected']:
                raise Refused('native network settings changed since this receipt; undo leaves them alone')
            edits = invert_edits(record['edits'])
            new = apply_edits(old, edits)
            after = prefix + new + suffix
            if digest(after) != record['previous']:
                raise Refused('the native recovery receipt does not match this configuration')
            settings = section(after, device)[3]
        else:
            if action not in ('address', 'auto', 'dns'):
                raise Refused('network settings take address, auto or dns with their values')
            selection = device
            device = selected_device(selection)
            update = changes(action, values)
            pid, _ = owner(device)
            selected = selection_identity(device, pid)
            if reference(device, selected) != selection:
                raise Refused('the selected native connection changed; refresh its settings')
            target = selected['device']
            before, _ = read_config()
            prefix, old, suffix, previous = section(before, device)
            settings = {**previous, **update}
            if settings == previous:
                return {'receipt': 'network settings already match'}
            new = render(old, device, settings)
            # Native default files normally end in a newline. Do not make an
            # unterminated global line part of an interface declaration.
            if not old and prefix and not prefix.endswith('\n'):
                raise Refused('finish the last native config line before editing')
            after = prefix + new + suffix
        revalidate_selection(device, pid, selected)
        return {} if check else transaction(device, before, after, old, new, settings, pid, uid, target, selected, edits, receipt, authorized)


if __name__ == '__main__':
    try:
        check = sys.argv[1:2] == ['--check']
        if check:
            del sys.argv[1]
        receipt = None
        if sys.argv[1:2] == ['--receipt']:
            if len(sys.argv) < 3:
                raise Refused('native recovery receipt is missing')
            receipt = sys.argv[2]
            del sys.argv[1:3]
        if len(sys.argv) < 3:
            raise Refused('network settings need an action and interface')
        print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3:], check, receipt)))
    except (Refused, OSError, ValueError) as error:
        print(json.dumps({'status': getattr(error, 'status', 'unconfirmed')}))
        print(str(error), file=sys.stderr)
        sys.exit(1)
