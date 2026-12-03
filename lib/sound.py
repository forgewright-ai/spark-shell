#!/usr/bin/env python3
"""Exact native audio selections, shared by the shell's existing operations.

Display names are never mutation addresses. References bind the native server
instance, device incarnation and direction at discovery, before a person or
planner selects a row. PipeWire policy and the effective default are separate.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sys
import time
import math
import unicodedata


class Refused(Exception):
    def __init__(self, message, status='failed'):
        super().__init__(message)
        self.status = status


def text(value):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value[:512] if not unicodedata.category(c).startswith('C')).strip()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def integer(value, bits=32):
    if type(value) is int and 0 <= value < 2 ** bits:
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,20}', value) and int(value) < 2 ** bits:
        return int(value)
    raise Refused('the native audio identity is incomplete', 'unconfirmed')


def lifetime(parent=None, seconds=15):
    if sys.platform != 'linux':
        raise Refused('native audio control requires Linux')
    parent = os.getppid() if parent is None else parent
    if parent <= 1 or ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise Refused('the requesting audio host ended', 'cancelled')
    signals = {signal.SIGALRM, signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
    for number in signals:
        signal.signal(number, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, signals)
    signal.setitimer(signal.ITIMER_REAL, seconds)


class PipeWire:
    backend = 'wpctl'

    def __init__(self, connection=None):
        if connection is None:
            import sound_pipewire
            connection = sound_pipewire.Connection()
        self.connection = connection

    def snapshot(self, direction):
        kind = {'out': 'Sink', 'mic': 'Source'}.get(direction)
        if not kind:
            raise Refused('choose output or microphone audio')
        try:
            observed = self.connection.observe()
            cookie = integer(observed['cookie'])
            core_name = observed['name']
            if not isinstance(core_name, str) or not core_name or len(core_name) > 4096:
                raise ValueError()
            server = digest([self.backend, cookie, core_name])
            metadata = observed['metadata']
            if len(metadata) > 1:
                raise ValueError()
            key = 'audio.' + kind.lower()
            policy, effective, policy_id, policy_native_id = None, None, None, None
            if metadata:
                policy_id = integer(metadata[0]['serial'], 64)
                policy_native_id = integer(metadata[0]['id'])
                values = {}
                for item in metadata[0]['values']:
                    if item.get('key') not in ('default.' + key, 'default.configured.' + key):
                        continue
                    if item['key'] in values or item.get('type') != 'Spa:String:JSON':
                        raise ValueError()
                    value = json.loads(item['value'])
                    if not isinstance(value, dict) or set(value) != {'name'} or not isinstance(value.get('name'), str) or not value['name'] or len(value['name']) > 4096:
                        raise ValueError()
                    # Unknown native fields are not copied into receipts. Refuse
                    # unsupported policy; other directions/history stay native.
                    values[item['key']] = value
                effective = values.get('default.' + key, {}).get('name')
                policy = values.get('default.configured.' + key)
            rows = []
            for obj in observed['nodes']:
                props = obj['props']
                if props.get('media.class') != 'Audio/' + kind:
                    continue
                native_id = integer(obj['id'])
                serial = integer(props['object.serial'], 64)
                name = props['node.name']
                if not isinstance(name, str) or not name or len(name) > 4096:
                    raise ValueError()
                rows.append({'ref': 'audio:' + digest([server, direction, native_id, serial]),
                    'backend': self.backend, 'server': server, 'direction': direction,
                    'native_id': native_id, 'serial': serial, 'native_name': name,
                    'name': text(props.get('node.description')) or text(props.get('node.nick')) or text(name) or 'Audio device',
                    'default': name == effective})
            if len({row['native_id'] for row in rows}) != len(rows) or len({row['serial'] for row in rows}) != len(rows):
                raise ValueError()
            return {'devices': rows, 'routing_devices': rows, 'server': server, 'policy': policy, 'policy_id': policy_id, 'policy_native_id': policy_native_id}
        except (KeyError, TypeError, ValueError):
            raise Refused('native PipeWire discovery is incomplete; refresh the devices', 'unconfirmed') from None

    def close(self):
        self.connection.close()

    def state(self, row):
        value = self.connection.volume(row['native_id'])
        channels = value['channels']
        level = value['level']
        if (type(level) not in (int, float) or not math.isfinite(level) or level < 0 or not channels
                or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in channels)):
            raise Refused('the native audio volume is incomplete', 'unconfirmed')
        return {'level': int(level * 100 + .5), 'muted': value['muted'],
                'volume': {'channels': channels, 'map': value['map']}}

    def volume(self, state, level):
        return {'channels': [level / 100] * len(state['volume']['channels']), 'map': state['volume']['map']}

    def write(self, row, field, value):
        self.connection.write(row['native_id'], row['serial'], 'channels' if field == 'volume' else field,
                              value['channels'] if field == 'volume' else value)

    def select(self, snapshot, direction, policy):
        if snapshot['policy_id'] is None:
            raise Refused('the native audio selection policy is unavailable')
        self.connection.policy(snapshot['policy_native_id'], snapshot['policy_id'], direction, policy)

    @staticmethod
    def equal_volume(left, right):
        return (left.get('map') == right.get('map') and len(left.get('channels', [])) == len(right.get('channels', []))
                and all(abs(a - b) <= 0.0100001 for a, b in zip(left['channels'], right['channels'])))


class PulseAudio:
    backend = 'pactl'

    def __init__(self, connection=None):
        if connection is None:
            import sound_pulse
            connection = sound_pulse.Connection()
        self.connection = connection

    def snapshot(self, direction):
        if direction not in ('out', 'mic'):
            raise Refused('choose output or microphone audio')
        before = self.connection.server()
        server = digest([self.backend, self.connection.endpoint, integer(before['cookie'])])
        rows = []
        for device in self.connection.devices(direction):
            index = integer(device['native_id'])
            rows.append({**device, 'ref': 'audio:' + digest([server, direction, index]),
                'name': text(device['name']) or text(device['native_name']) or 'Audio device', 'backend': self.backend,
                'server': server, 'direction': direction, 'serial': index,
                'default': device['native_name'] == before[direction]})
        after = self.connection.server()
        if before != after or len({row['native_id'] for row in rows}) != len(rows):
            raise Refused('native audio discovery changed; refresh the devices', 'unconfirmed')
        # Sink monitors are not microphones offered for normal selection. The
        # native default can still be a monitor; keep its identity privately so
        # selecting a microphone can guard and restore that prior native policy.
        return {'devices': [row for row in rows if not row['monitor']], 'routing_devices': rows,
                'server': server, 'policy': {'name': before[direction]}, 'policy_id': None}

    def close(self):
        self.connection.close()

    def state(self, row):
        return {'level': round(row['channels'][0] * 100 / 65536), 'muted': row['muted'],
                'volume': {'channels': row['channels'], 'map': row['channel_map']}}

    def volume(self, state, level):
        return {'channels': [round(level * 65536 / 100)] * len(state['volume']['channels']), 'map': state['volume']['map']}

    def write(self, row, field, value):
        self.connection.write(row['direction'], row['native_id'], 'channels' if field == 'volume' else field,
                              value['channels'] if field == 'volume' else value)

    def select(self, snapshot, direction, policy):
        if not isinstance(policy, dict) or set(policy) != {'name'}:
            raise Refused('the native PulseAudio selection policy is unavailable')
        self.connection.select(direction, policy['name'])

    @staticmethod
    def equal_volume(left, right):
        return (left.get('map') == right.get('map') and len(left.get('channels', [])) == len(right.get('channels', []))
                and all(abs(a - b) <= 655.36 for a, b in zip(left['channels'], right['channels'])))


def choose(snapshot, value):
    rows = snapshot['devices']
    if value == '@default':
        matches = [row for row in rows if row['default']]
    elif isinstance(value, str) and value.casefold().startswith(('audio:', 'id:')):
        # Malformed, stale and old address-only references never become labels.
        matches = [row for row in rows if row['ref'] == value] if re.fullmatch(r'audio:[0-9a-f]{64}', value) else []
    elif isinstance(value, str) and value:
        matches = [row for row in rows if row['name'].casefold() == value.casefold()]
    else:
        matches = []
    if len(matches) != 1:
        raise Refused('the audio selection is missing, stale or ambiguous; refresh the devices')
    return matches[0]


def binding(row):
    """Labels can change without replacing the selected native object."""
    return {key: row[key] for key in ('ref', 'backend', 'server', 'direction', 'native_id', 'serial')}


def public(row):
    return {'ref': row['ref'], 'name': row['name'], 'default': row['default'], 'backend': row['backend']}


class Audio:
    def __init__(self, backend):
        self.native = backend
        self.dispatched = False

    def read(self, direction, target):
        snapshot = self.native.snapshot(direction)
        row = choose(snapshot, target)
        return {'target': binding(row), 'name': row['name'], 'state': self.native.state(row),
                'default': row['default']}

    def expected(self, state, operation, value):
        if operation == 'adjust' and type(value) is int and -100 <= value <= 100:
            operation, value = 'level', max(0, min(100, state['level'] + value))
        if operation == 'toggle':
            operation, value = 'muted', 1 - state['muted']
        if operation == 'level' and type(value) is int and 0 <= value <= 100:
            return 'volume', self.native.volume(state, value)
        if operation == 'muted' and type(value) is int and value in (0, 1):
            return 'muted', value
        if operation == 'volume' and isinstance(value, dict) and set(value) == {'channels', 'map'}:
            if value['map'] != state['volume']['map'] or not isinstance(value['channels'], list) or len(value['channels']) != len(state['volume']['channels']):
                raise Refused('the native audio channels changed; recovery is unavailable')
            # Native adapters impose their own exact numeric representation.
            if not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in value['channels']):
                raise Refused('the native audio recovery volume is invalid')
            if self.native.backend == 'pactl' and any(type(v) is not int or v > 0x7fffffff for v in value['channels']):
                raise Refused('the native PulseAudio recovery volume is invalid')
            if self.native.backend == 'wpctl' and any(v > 256 for v in value['channels']):
                raise Refused('the native PipeWire recovery volume is invalid')
            return 'volume', value
        raise Refused('choose a volume from 0 to 100 or an explicit mute state')

    def prepare(self, direction, target, operation, value):
        before = self.read(direction, target)
        field, expected = self.expected(before['state'], operation, value)
        return {'before': before, 'field': field, 'expected': expected}

    def change(self, direction, target, operation, value, expected):
        if not re.fullmatch(r'audio:[0-9a-f]{64}', target):
            raise Refused('select the exact native audio device before changing it')
        before = self.read(direction, target)
        if any(before.get(key) != expected.get(key) for key in ('target', 'state', 'default')):
            raise Refused('sound changed before apply; refresh the audio device')
        field, wanted = self.expected(before['state'], operation, value)
        # The last native snapshot synchronizes the held connection. The native
        # adapter dispatches to that same connection/proxy without reconnecting.
        snapshot = self.native.snapshot(direction)
        row = choose(snapshot, target)
        if binding(row) != before['target'] or self.native.state(row) != before['state'] or row['default'] != before['default']:
            raise Refused('sound changed before apply; refresh the audio device')
        self.dispatched = True
        self.native.write(row, field, wanted)
        deadline = time.monotonic() + 3
        while True:
            after = self.read(direction, target)
            matches = self.native.equal_volume(after['state'][field], wanted) if field == 'volume' else after['state'][field] == wanted
            if matches:
                return {'status': 'succeeded', 'target': after['target'], 'name': after['name'], 'state': after['state'], 'field': field}
            if time.monotonic() >= deadline:
                message = ('audio is at ' + str(after['state']['level']) + '%; the requested volume was not confirmed'
                           if field == 'volume' else 'the audio system did not confirm the requested mute state')
                raise Refused(message, 'unconfirmed')
            time.sleep(.05)

    def route(self, direction):
        snapshot = self.native.snapshot(direction)
        selected = choose({'devices': snapshot['routing_devices']}, '@default')
        return {'selection': binding(selected), 'name': selected['name'], 'policy': snapshot['policy'],
                'policy_id': snapshot['policy_id'], 'server': snapshot['server']}

    def select(self, direction, target, expected, policy, restore=False):
        if not re.fullmatch(r'audio:[0-9a-f]{64}', target):
            raise Refused('select the exact native audio device before changing it')
        before = self.route(direction)
        if any(before.get(key) != expected.get(key) for key in ('selection', 'policy', 'policy_id', 'server')):
            raise Refused('the audio selection changed; preserve the native changes')
        snapshot = self.native.snapshot(direction)
        routing = {'devices': snapshot['routing_devices']}
        row = choose(routing if restore else snapshot, target)
        selected = choose(routing, '@default')
        if binding(selected) != before['selection'] or snapshot['server'] != before['server'] or snapshot['policy_id'] != before['policy_id'] or snapshot['policy'] != before['policy']:
            raise Refused('the audio selection changed before apply')
        if sum(r['native_name'] == row['native_name'] for r in snapshot['routing_devices']) != 1:
            raise Refused('the native selection policy cannot distinguish these device names')
        if not restore:
            if policy != {'name': row['native_name']}:
                raise Refused('the requested native audio selection does not match the selected device')
        elif policy is not None and (not isinstance(policy, dict) or set(policy) != {'name'} or not isinstance(policy['name'], str)):
            raise Refused('the audio recovery policy is invalid')
        elif policy is not None and policy['name'] != row['native_name']:
            if self.native.backend == 'pactl' or any(r['native_name'] == policy['name'] for r in snapshot['routing_devices']):
                raise Refused('the previous audio policy would select a different device; preserve the native changes')
        self.dispatched = True
        self.native.select(snapshot, direction, policy)
        deadline = time.monotonic() + 3
        while True:
            after = self.route(direction)
            if after['selection'] == binding(row) and after['policy'] == policy and after['policy_id'] == before['policy_id']:
                return {'status': 'succeeded', 'route': after}
            if time.monotonic() >= deadline:
                raise Refused('the selected audio device could not be confirmed', 'unconfirmed')
            time.sleep(.05)


def main():
    lifetime()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import sound_pulse
    import sound_pipewire
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backend', choices=('wpctl', 'pactl'))
    parser.add_argument('action', choices=('probe', 'list', 'choice', 'snapshot', 'read', 'status', 'prepare', 'change', 'route', 'select'))
    parser.add_argument('direction', choices=('out', 'mic'))
    parser.add_argument('target', nargs='?', default='@default')
    args = parser.parse_args()
    native_audio = controller = None
    try:
        if args.action == 'probe':
            if args.backend != 'pactl':
                raise Refused('this native backend has no discovery probe')
            # The short probe has no need for NOFAIL's optional D-Bus tracker.
            # Explicit unavailable addresses prevent bus autolaunch in this
            # child only; native audio configuration and credentials stay native.
            os.environ['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path=/dev/null'
            os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/dev/null'
            signal.setitimer(signal.ITIMER_REAL, 3)  # includes synchronous native configuration/X11 work
            with sound_pulse.Connection(seconds=2, probe=True) as connection:
                print(json.dumps({'status': 'available' if connection.available else 'absent'}))
            return 0
        native_audio = PipeWire() if args.backend == 'wpctl' else PulseAudio()
        controller = Audio(native_audio)
        if args.action in ('list', 'choice', 'snapshot'):
            snapshot = native_audio.snapshot(args.direction)
            if args.action == 'list':
                result = [public(row) for row in snapshot['devices']]
            elif args.action == 'choice':
                row = choose(snapshot, args.target)
                result = {**binding(row), 'name': row['name'], 'native_name': row['native_name']}
            else:
                result = snapshot
        elif args.action in ('read', 'status'):
            result = controller.read(args.direction, args.target)
            if args.action == 'status' and args.backend == 'pactl':
                result['live'] = native_audio.connection.recording()
        elif args.action == 'route':
            result = controller.route(args.direction)
        else:
            payload = sys.stdin.buffer.read(65537)
            if len(payload) > 65536:
                raise Refused('the audio request exceeds its limit')
            try:
                request = json.loads(payload)
                if not isinstance(request, dict):
                    raise ValueError()
                if args.action == 'prepare':
                    result = controller.prepare(args.direction, args.target, request['operation'], request['value'])
                else:
                    if not isinstance(request.get('before'), dict):
                        raise ValueError()
                    if args.action == 'change':
                        result = controller.change(args.direction, args.target, request['operation'], request['value'], request['before'])
                    else:
                        if type(request.get('restore', False)) is not bool:
                            raise ValueError()
                        result = controller.select(args.direction, args.target, request['before'], request['policy'], request.get('restore', False))
            except (ValueError, TypeError, KeyError):
                raise Refused('the audio request is invalid') from None
        print(json.dumps(result, separators=(',', ':'), ensure_ascii=True))
        return 0
    except (Refused, sound_pulse.Failed, sound_pipewire.Failed) as error:
        status = 'unconfirmed' if controller is not None and controller.dispatched else getattr(error, 'status', 'unconfirmed')
        print(json.dumps({'status': status, 'message': str(error)}))
        return 1
    except Exception:
        print(json.dumps({'status': 'unconfirmed', 'message': 'the native audio operation could not be confirmed'}))
        return 1
    finally:
        if native_audio is not None:
            native_audio.close()


if __name__ == '__main__':
    raise SystemExit(main())
