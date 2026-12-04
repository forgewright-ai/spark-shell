"""Human-authorized reuse of native agent-owned OpenVPN credentials.

Use NetworkManager's existing Secret Service attributes, as its native applet
does. No credential is created, unlocked, overwritten or copied to a receipt.
The reader is bounded to one operation and one session-bus service owner.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import time

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from vault import BUS, SERVICE, SVC_I, ITEM_I, PROP_I
from vpn import Refused
from vpn_agent import FIELDS, agent


class Saved:
    """Private worker reader; its caller bounds even libdbus startup."""
    def __init__(self, check, deadline):
        self.check, self.deadline = check, deadline
        self.bus, self.owner, self.session = None, None, None

    def call(self, path, interface, method, *args):
        self.check()
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise Refused('saved VPN credential lookup timed out', 'cancelled')
        try:
            result = self.bus.get_object(self.owner, path, introspect=False).get_dbus_method(method, interface)(
                *args, timeout=min(2, remaining))
        except Exception:
            self.check()
            raise Refused('the native keyring did not complete this private VPN request') from None
        self.check()
        if time.monotonic() >= self.deadline:
            raise Refused('saved VPN credential lookup timed out', 'cancelled')
        return result

    def open(self):
        self.check()
        runtime = os.environ.get('XDG_RUNTIME_DIR', '')
        if not os.environ.get('DBUS_SESSION_BUS_ADDRESS') and not (runtime and os.path.exists(os.path.join(runtime, 'bus'))):
            raise Refused('open the native keyring in this desktop session before using saved VPN credentials')
        try:
            import dbus
            self.bus = dbus.SessionBus(private=True)
            self.bus.set_exit_on_disconnect(False)
            # Bind all subsequent reads to this unique owner. A newly started
            # keyring cannot inherit the current private authorization.
            self.owner = 'org.freedesktop.DBus'
            self.owner = str(self.call('/org/freedesktop/DBus', 'org.freedesktop.DBus', 'GetNameOwner', BUS))
            if not self.owner.startswith(':'):
                raise Refused('the native keyring owner is unavailable')
            response = self.call(SERVICE, SVC_I, 'OpenSession', 'plain', dbus.String('', variant_level=1))
            if len(response) != 2 or response[0] != '' or str(response[1]) == '/':
                raise Refused('the native keyring session is unavailable')
            self.session = response[1]
        except Refused:
            raise
        except Exception:
            raise Refused('the native keyring is unavailable in this desktop session') from None

    def close(self):
        if self.bus is not None:
            bus, self.bus = self.bus, None
            try:
                bus.close()  # Secret Service sessions end with their bus client.
            except Exception:
                raise Refused('the private keyring connection could not be closed', 'unconfirmed') from None
        self.session = None

    def attributes(self, path):
        return self.call(path, PROP_I, 'Get', ITEM_I, 'Attributes')

    def read(self, uuid, key):
        expected = {'connection-uuid': uuid, 'setting-name': 'vpn', 'setting-key': key}
        found = self.call(SERVICE, SVC_I, 'SearchItems', expected)
        if (not isinstance(found, (list, tuple)) or len(found) != 2
                or any(not isinstance(group, (list, tuple)) for group in found)):
            raise Refused('the native keyring returned an invalid VPN selection')
        unlocked, locked = found
        if locked:
            raise Refused('unlock the native keyring before using saved VPN credentials')
        if not unlocked:
            return ''
        if len(unlocked) != 1:
            raise Refused('multiple saved credentials match this VPN; resolve them in the native keyring')
        path = unlocked[0]
        before = self.attributes(path)
        if not isinstance(before, dict) or any(before.get(name) != value for name, value in expected.items()):
            raise Refused('the saved VPN credential changed; refresh before retrying')
        secret = self.call(path, ITEM_I, 'GetSecret', self.session)
        after = self.attributes(path)
        current = self.call(SERVICE, SVC_I, 'SearchItems', expected)
        if before != after or current != found:
            raise Refused('the saved VPN credential changed during private lookup')
        if (not isinstance(secret, (list, tuple)) or len(secret) != 4 or secret[0] != self.session
                or len(secret[1]) or not 1 <= len(secret[2]) <= 1024 or secret[3] != 'text/plain'):
            raise Refused('the native keyring returned an unsupported VPN credential')
        try:
            return bytes(secret[2]).decode('utf-8')
        except (ValueError, TypeError, UnicodeError):
            raise Refused('the saved VPN credential is not supported text') from None


def lookup(uuid, keys, check, deadline):
    """Keep blocking bus authentication outside the provider's lifetime.

    Only public lookup selectors enter stdin. Secret-bearing stdout remains a
    private bounded pipe, following the existing native WireGuard key helper.
    """
    request = {'uuid': uuid, 'keys': list(keys.values())}
    end = min(deadline, time.monotonic() + 10)
    check()
    environment = {key: os.environ[key] for key in ('HOME', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_RUNTIME_DIR') if key in os.environ}
    environment.update(PATH=os.defpath, LANG='C.UTF-8')
    process = subprocess.Popen([sys.executable, '-B', '-I', str(Path(__file__).resolve()), 'read', str(os.getpid())],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True, env=environment)
    data = bytearray()
    try:
        process.stdin.write(json.dumps(request).encode())
        process.stdin.close()
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            ended = False
            while not ended or process.poll() is None:
                check()
                if time.monotonic() >= end:
                    raise Refused('saved VPN credential lookup timed out', 'cancelled')
                if not selector.select(.05):
                    continue
                part = os.read(process.stdout.fileno(), 8192)
                if not part:
                    ended = True
                    selector.unregister(process.stdout)
                else:
                    data.extend(part)
                    if len(data) > 16384:
                        raise Refused('the private keyring reply exceeded its supported size')
        check()
        if time.monotonic() >= end:
            raise Refused('saved VPN credential lookup timed out', 'cancelled')
        response = json.loads(data)
        if (not isinstance(response, dict) or set(response) not in ({'values'}, {'error'})
                or process.returncode not in (0, 1)):
            raise Refused('the private keyring lookup could not be verified')
        if 'error' in response:
            # The fixed child emits only its own static refusals, never bus
            # diagnostics or secret-bearing exception arguments.
            message = response['error']
            if not isinstance(message, str) or len(message) > 256 or not message.isprintable():
                raise Refused('the native keyring could not supply this VPN credential')
            raise Refused(message)
        values = response['values']
        if (process.returncode or not isinstance(values, dict) or set(values) != set(FIELDS)
                or any(not isinstance(value, str) or len(value.encode('utf-8')) > 1024 for value in values.values())):
            raise Refused('the private keyring returned unsupported VPN values')
        return values
    except Refused:
        raise
    except Exception:
        raise Refused('the private keyring lookup could not be verified') from None
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        if not process.stdin.closed:
            process.stdin.close()
        data.clear()


def worker():
    import ctypes
    import resource
    import signal
    if len(sys.argv) != 3 or sys.argv[1] != 'read':
        return 1
    parent = int(sys.argv[2])
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    if parent <= 1 or ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        return 1
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGALRM, signal.SIGTERM, signal.SIGINT, signal.SIGHUP})
    signal.setitimer(signal.ITIMER_REAL, 10)
    request = json.loads(sys.stdin.buffer.read(1025))
    if (not isinstance(request, dict) or set(request) != {'uuid', 'keys'}
            or not isinstance(request['uuid'], str)
            or not re.fullmatch('[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', request['uuid'])
            or not isinstance(request['keys'], list) or not 1 <= len(request['keys']) <= 2
            or any(key not in FIELDS.values() for key in request['keys'])
            or len(set(request['keys'])) != len(request['keys'])):
        return 1
    saved = Saved(lambda: None, time.monotonic() + 10)
    values = dict.fromkeys(FIELDS, '')
    try:
        saved.open()
        for field, key in FIELDS.items():
            if key in request['keys']:
                values[field] = saved.read(request['uuid'], key)
        saved.close()
        print(json.dumps({'values': values}))
        return 0
    except Refused as error:
        print(json.dumps({'error': str(error)}))
        return 1
    finally:
        values.clear()
        saved.close()


@contextmanager
def saved_agent(native, reference):
    row, active = native.selected_activation(reference)
    if row['type'] != 'openvpn' or active is not None:
        raise Refused('select a disconnected OpenVPN profile for saved credential authentication')
    target = native.binding(row)
    _, settings = native.profile_matches(target, unchanged=True)
    data = settings.get('vpn', {}).get('data', {})
    keys = {field: key for field, key in FIELDS.items() if str(data.get(key + '-flags', '0')) == '1'}
    if not keys:
        raise Refused('this VPN has no agent-owned credentials; use private human entry')
    values = dict.fromkeys(FIELDS, '')
    try:
        values = lookup(target['uuid'], keys, native.check, native.deadline)
        native.profile_matches(target, unchanged=True)
        if not any(values.values()):
            raise Refused('no saved credential matches this VPN; use private human entry')
        # The existing one-operation native agent revalidates the original
        # selection and sends values only to its authorized activation.
        with agent(native, reference, values) as credentials:
            if credentials.target != target:
                raise Refused('the VPN changed after private credential lookup')
            values.clear()
            yield credentials
    finally:
        values.clear()


if __name__ == '__main__':
    try:
        sys.exit(worker())
    except Exception:
        sys.exit(1)
