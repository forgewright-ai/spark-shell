"""Operation-scoped OpenVPN credentials for NetworkManager's native agent API.

Only the human host supplies values. Native manager, profile, revision and
secret-storage flags are checked before a value crosses the system bus.
The private agent connection exists only during the authorized activation.
"""
from contextlib import contextmanager
import threading
import time
import sys

from spark_lang import tr
from vpn import NM, ROOT, Refused, kind, settings_digest

AGENT = NM + '.SecretAgent'
PATH = ROOT + '/SecretAgent'
MANAGER = ROOT + '/AgentManager'
FIELDS = {'password': 'password', 'certificate_password': 'cert-pass'}


class Credentials:
    def __init__(self, native, reference, values):
        if not isinstance(values, dict) or set(values) != set(FIELDS):
            raise Refused('complete the private VPN credential form')
        secrets = {}
        for field, key in FIELDS.items():
            value = values[field]
            try:
                length = len(value.encode('utf-8')) if isinstance(value, str) else 1025
            except UnicodeError:
                length = 1025
            if (not isinstance(value, str) or length > 1024
                    or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)):
                raise Refused('a VPN credential must be one line of at most 1024 bytes')
            if value:
                secrets[key] = value
        if not secrets:
            raise Refused('enter a VPN password or certificate password')
        row, active = native.selected_activation(reference)
        if row['type'] != 'openvpn' or active is not None:
            raise Refused('select a disconnected OpenVPN profile for private authentication')
        self.native = native
        self.target = native.binding(row)
        _, settings = native.profile_matches(self.target, unchanged=True)
        data = settings.get('vpn', {}).get('data', {})
        # Supplying a password must not silently move it into a system keyfile.
        # Agent-owned and not-saved native credentials have separate lifetimes.
        if any(str(data.get(key + '-flags', '0')) not in ('1', '2', '3') for key in secrets):
            raise Refused('configure these native VPN credentials as agent-owned or not-saved before private entry')
        self._values, self.closed, self.supplied, self.armed = secrets, False, False, False
        self.delivered = False
        self.recovery = None
        self.lock = threading.Lock()

    def arm(self, target):
        with self.lock:
            if self.closed or target != self.target:
                raise Refused('the VPN activation differs from the authorized credential target')
            self.armed = True

    def close(self):
        with self.lock:
            self.closed = True
            self._values.clear()

    def delivery_complete(self):
        with self.lock:
            return self.delivered

    def get(self, sender, connection, path, setting, hints, flags):
        with self.lock:
            if (self.closed or not self.armed or sender != self.target['owner'] or path != self.target['path']
                    or setting != 'vpn' or not isinstance(connection, dict)
                    or connection.get('connection', {}).get('uuid') != self.target['uuid']
                    or kind(connection) != 'openvpn'
                    or not isinstance(hints, (list, tuple)) or len(hints) > 16
                    or any(not isinstance(hint, str) or len(hint) > 1024
                           or hint not in FIELDS.values() and not hint.startswith('x-vpn-message:') for hint in hints)
                    or not isinstance(flags, int) or flags < 0 or flags & ~7 or flags & 5 != 5):
                raise Refused('the native VPN credential request does not match this authorized activation')
            if self.supplied and flags & 2:
                raise Refused('the native VPN requires fresh human credentials')
            public = {group: {key: value for key, value in fields.items()
                              if (group, key) != ('vpn', 'secrets')}
                      for group, fields in connection.items()}
            if settings_digest(public) != self.target['digest']:
                raise Refused('the native VPN credential request has different connection settings')
        # Native reads can block until their deadline. Cancellation revokes
        # the in-memory grant immediately, including while those reads wait.
        self.native.check()
        # Activation clears NM's secret cache once before asking its agents.
        # Require that exact revision, as Connections.activated_profile does;
        # an additional edit cannot become this authorization's baseline.
        self.native.profile_matches({**self.target, 'version': self.target['version'] + 1}, unchanged=True)
        with self.lock:
            if self.closed:
                raise Refused('this private VPN credential request has ended')
            if self.supplied and flags & 2:
                raise Refused('the native VPN requires fresh human credentials')
            result = self._values.copy()
            self.supplied = True
            return result

    def deliver(self, secrets, reply):
        # CancelGetSecrets revokes even a prepared reply. Only the final bus
        # send holds this lock; native reads never delay cancellation.
        with self.lock:
            if self.closed or self.native.cancelled() or time.monotonic() >= self.native.deadline:
                secrets.clear()
                raise Refused('this private VPN credential request has ended')
            try:
                reply(secrets)
                self.delivered = True
            finally:
                secrets.clear()


@contextmanager
def agent(native, reference, values):
    """Register on a separate bus connection so cancellation always unregisters."""
    import dbus
    import dbus.service
    from gi.repository import GLib
    credentials = Credentials(native, reference, values)
    bus = endpoint = None
    busy = threading.Lock()
    workers = []

    class NoSecrets(dbus.DBusException):
        _dbus_error_name = AGENT + '.NoSecrets'

    class Endpoint(dbus.service.Object):
        @dbus.service.method(AGENT, in_signature='a{sa{sv}}osasu',
                             out_signature='a{sa{sv}}', sender_keyword='sender',
                             async_callbacks=('reply', 'error'))
        def GetSecrets(self, connection, connection_path, setting_name, hints, flags, reply, error, sender=None):
            if sender != credentials.target['owner']:
                error(NoSecrets('this private VPN credential request is unavailable'))
                return
            if not busy.acquire(blocking=False):
                error(NoSecrets('a private VPN credential request is already pending'))
                return
            def answer():
                try:
                    secrets = credentials.get(sender, connection, connection_path, setting_name, hints, flags)
                    credentials.deliver(secrets, lambda value: reply(dbus.Dictionary({'vpn': dbus.Dictionary({
                        'secrets': dbus.Dictionary(value, signature='ss')}, signature='sv')}, signature='sa{sv}')))
                except Exception:
                    try:
                        error(NoSecrets('the private VPN credential request was refused'))
                    except Exception:
                        pass  # A closed private bus cannot receive a reply.
                finally:
                    busy.release()
            worker = threading.Thread(target=answer, daemon=True)
            workers[:] = [pending for pending in workers if pending.is_alive()]
            workers.append(worker)
            worker.start()

        @dbus.service.method(AGENT, in_signature='os', sender_keyword='sender')
        def CancelGetSecrets(self, connection_path, setting_name, sender=None):
            if sender != credentials.target['owner']:
                raise NoSecrets('only the selected native manager may cancel credential entry')
            if connection_path == credentials.target['path'] and setting_name == 'vpn':
                credentials.close()

        @dbus.service.method(AGENT, in_signature='a{sa{sv}}o', sender_keyword='sender')
        def SaveSecrets(self, connection, connection_path, sender=None):
            # This one-shot grant never adopts credentials supplied by another
            # application and never stores an authentication token implicitly.
            raise NoSecrets('credential storage needs a separate human request')

        @dbus.service.method(AGENT, in_signature='a{sa{sv}}o', sender_keyword='sender')
        def DeleteSecrets(self, connection, connection_path, sender=None):
            raise NoSecrets('credential removal needs a separate human request')

    try:
        native.check()
        bus = dbus.SystemBus(private=True)
        bus.set_exit_on_disconnect(False)
        if str(bus.get_name_owner(NM)) != native.owner:
            raise Refused('the native VPN manager changed before credential entry')
        endpoint = Endpoint(bus, PATH)
        manager = bus.get_object(native.owner, MANAGER, introspect=False)
        manager.get_dbus_method('RegisterWithCapabilities', NM + '.AgentManager')(
            'ai.forgewright.spark-shell.vpn', dbus.UInt32(1), timeout=5)
        native.profile_matches(credentials.target, unchanged=True)
        yield credentials
    except Refused:
        raise
    except Exception:
        raise Refused('the native VPN credential agent could not complete authentication', 'unconfirmed') from None
    finally:
        pending = sys.exc_info()[1]
        credentials.close()
        cleanup_failed = False
        if bus is not None:
            closed, errors = threading.Event(), []
            def disconnect():
                try:
                    if endpoint is not None:
                        endpoint.remove_from_connection()
                except Exception:
                    errors.append(True)
                finally:
                    try:
                        bus.close()  # AgentManager unregisters on connection loss.
                    except Exception:
                        errors.append(True)
                    closed.set()
                return False
            # D-Bus dispatch and object teardown share the GLib thread. Closing
            # from the operation worker can invalidate a pending signal callback.
            try:
                GLib.idle_add(disconnect)
                cleanup_failed = not closed.wait(5) or bool(errors)
            except Exception:
                cleanup_failed = True
        for worker in workers:
            worker.join(timeout=.1)
        if cleanup_failed:
            message = 'the native VPN credential agent cleanup is unconfirmed'
            if isinstance(pending, Refused):
                pending.args = (str(pending) + '; ' + tr(message),)
                pending.status = 'unconfirmed'
            elif pending is None:
                failure = Refused(message, 'unconfirmed')
                if credentials.recovery:
                    failure.recovery = credentials.recovery
                raise failure
