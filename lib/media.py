#!/usr/bin/env python3
"""Observe and control exact MPRIS owners without activating another player.

The session bus identity and unique owner survive display-name collisions,
but never a player or bus restart. Only public display metadata is returned;
URIs, artwork locations and arbitrary native errors stay out of the protocol.
"""
import argparse
import hashlib
import json
import os
import re
import signal
import sys
import time
import unicodedata

ROOT = 'org.mpris.MediaPlayer2'
PLAYER = ROOT + '.Player'
PATH = '/org/mpris/MediaPlayer2'
PROPERTIES = 'org.freedesktop.DBus.Properties'
REFERENCE = re.compile(r'media:([0-9a-f]{32}):([0-9]+\.[0-9]+):(org\.mpris\.MediaPlayer2\.[A-Za-z_-][A-Za-z0-9_.-]{0,231})')
ACTIONS = {'play': ('Play', 'CanPlay', 'Playing'), 'pause': ('Pause', 'CanPause', 'Paused'),
           'stop': ('Stop', 'CanControl', 'Stopped'), 'next': ('Next', 'CanGoNext', None),
           'previous': ('Previous', 'CanGoPrevious', None)}


def lifetime(seconds=12):
    """Kernel limits also bound libdbus authentication before Python resumes."""
    if sys.platform != 'linux':
        raise Refused('native media control requires a Linux desktop session')
    import ctypes
    parent = os.getppid()
    if parent <= 1 or ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise Refused('the requesting media host ended', 'cancelled')
    owned = {signal.SIGALRM, signal.SIGTERM, signal.SIGHUP, signal.SIGINT}
    for number in owned:
        signal.signal(number, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, owned)
    signal.setitimer(signal.ITIMER_REAL, seconds)


class Refused(Exception):
    def __init__(self, message, status='failed'):
        super().__init__(message)
        self.status = status


def text(value, limit=512):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value[:limit] if not unicodedata.category(c).startswith('C'))


class Players:
    def __init__(self, cancelled=lambda: False):
        self.cancelled, self.deadline = cancelled, time.monotonic() + 12
        try:
            import dbus
            if not os.environ.get('DBUS_SESSION_BUS_ADDRESS') and not (
                    os.environ.get('XDG_RUNTIME_DIR') and os.path.exists(os.path.join(os.environ['XDG_RUNTIME_DIR'], 'bus'))):
                raise Refused('the native desktop media session is unavailable')
            self.bus = dbus.SessionBus(private=True)
            self.bus.set_exit_on_disconnect(False)
            self.directory = self.bus.get_object('org.freedesktop.DBus', '/org/freedesktop/DBus', introspect=False)
            self.bus_id = str(self.directory.get_dbus_method('GetId', 'org.freedesktop.DBus')(timeout=2))
            if not re.fullmatch('[0-9a-f]{32}', self.bus_id):
                raise ValueError()
        except Exception:
            raise Refused('the native media session is unavailable', 'unconfirmed') from None

    def check(self):
        if self.cancelled():
            raise Refused('media work was cancelled; refresh the player', 'cancelled')
        if time.monotonic() >= self.deadline:
            raise Refused('the native media deadline expired; refresh the player', 'unconfirmed')

    def call(self, owner, interface, method, *args):
        self.check()
        try:
            obj = self.bus.get_object(owner, PATH, introspect=False)
            result = obj.get_dbus_method(method, interface)(*args, timeout=min(2, self.deadline - time.monotonic()))
        except Exception as error:
            name = getattr(error, 'get_dbus_name', lambda: '')()
            if name.endswith(('AccessDenied', 'NotAuthorized', 'AuthFailed')):
                raise Refused('the native player denied permission') from None
            raise Refused('the native player did not confirm the request', 'unconfirmed') from None
        self.check()
        return result

    def owner(self, name):
        self.check()
        try:
            owner = str(self.directory.get_dbus_method('GetNameOwner', 'org.freedesktop.DBus')(
                name, timeout=min(2, self.deadline - time.monotonic())))
        except Exception:
            raise Refused('the selected player disappeared; refresh the players') from None
        if not re.fullmatch(r':[0-9]+\.[0-9]+', owner):
            raise Refused('the native player identity is unavailable', 'unconfirmed')
        return owner

    def bind(self, target):
        match = REFERENCE.fullmatch(target) if isinstance(target, str) else None
        if not match or match[1] != self.bus_id or self.owner(match[3]) != ':' + match[2]:
            raise Refused('the selected player changed; refresh the players')
        return ':' + match[2], match[3]

    def read(self, target):
        owner, name = self.bind(target)
        values = self.call(owner, PROPERTIES, 'GetAll', PLAYER)
        if not isinstance(values, dict) or values.get('PlaybackStatus') not in ('Playing', 'Paused', 'Stopped'):
            raise Refused('the native player state is incomplete', 'unconfirmed')
        metadata = values.get('Metadata', {})
        if not isinstance(metadata, dict):
            raise Refused('the native player metadata is incomplete', 'unconfirmed')
        title = text(metadata.get('xesam:title'))
        artists = metadata.get('xesam:artist', [])
        artist = ', '.join(filter(None, (text(a, 128) for a in artists[:8]))) if isinstance(artists, (list, tuple)) else ''
        track = metadata.get('mpris:trackid', '')
        if not isinstance(track, str) or len(track) > 1024:
            raise Refused('the native track identity is unavailable', 'unconfirmed')
        # Display metadata can change during the same track. Only the native
        # track identifier can verify a skip; never infer it from a new title.
        track = (hashlib.sha256(track.encode()).hexdigest()
                 if re.fullmatch(r'/(?:[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*)?', track)
                 and track != '/org/mpris/MediaPlayer2/TrackList/NoTrack' else None)
        capabilities = {}
        for key in ('CanControl', 'CanPlay', 'CanPause', 'CanGoNext', 'CanGoPrevious'):
            if values.get(key) not in (True, False):
                raise Refused('the native player capabilities are incomplete', 'unconfirmed')
            capabilities[key] = bool(values[key])
        self.bind(target)
        return {'id': target, 'name': name.removeprefix(ROOT + '.'), 'state': str(values['PlaybackStatus']),
                'title': title, 'artist': artist, 'track': track, 'capabilities': capabilities}

    def snapshot(self):
        self.check()
        try:
            names = self.directory.get_dbus_method('ListNames', 'org.freedesktop.DBus')(timeout=2)
        except Exception:
            raise Refused('native media discovery was unavailable', 'unconfirmed') from None
        rows = []
        for name in sorted(str(n) for n in names if str(n).startswith(ROOT + '.')):
            self.check()
            owner = self.owner(name)
            target = 'media:' + self.bus_id + ':' + owner[1:] + ':' + name
            if not REFERENCE.fullmatch(target):
                raise Refused('a native player identity is unsupported', 'unconfirmed')
            rows.append(self.read(target))
        return rows

    def prepare(self, action, target):
        """Read-only whole-plan validation, shared with immediate execution."""
        if action not in (*ACTIONS, 'toggle'):
            raise Refused('choose a supported media operation')
        before = self.read(target)
        if action == 'toggle':
            action = 'pause' if before['state'] == 'Playing' else 'play'
        _, capability, expected = ACTIONS[action]
        if not before['capabilities']['CanControl'] or not before['capabilities'][capability]:
            raise Refused('the selected player does not support this operation')
        if expected is None and before['track'] is None:
            raise Refused('the current native track identity is unavailable; refresh the player')
        return action, before

    def act(self, action, target):
        action, before = self.prepare(action, target)
        method, _, expected = ACTIONS[action]
        current = self.read(target)
        if current != before:
            raise Refused('the native player changed before dispatch; refresh its state')
        owner, _ = self.bind(target)
        # Dispatch only to the pinned unique owner, never the reusable name.
        self.call(owner, PLAYER, method)
        end = min(self.deadline, time.monotonic() + 3)
        while True:
            try:
                after = self.read(target)
            except Refused:
                raise Refused('media changed, but native readback was unavailable', 'unconfirmed') from None
            confirmed = (after['state'] == expected if expected else
                         after['track'] is not None and after['track'] != before['track']
                         or before['state'] != 'Stopped' and after['state'] == 'Stopped')
            if confirmed:
                return {'status': 'succeeded', 'receipt': 'selected player ' + action + ' verified',
                        'player': target, 'state': after['state']}
            if time.monotonic() >= end:
                raise Refused('the requested media transition was not confirmed', 'unconfirmed')
            time.sleep(.05)

    def close(self):
        self.bus.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('list', 'show', 'check', *ACTIONS, 'toggle'))
    parser.add_argument('target', nargs='?')
    parser.add_argument('operation', nargs='?', choices=(*ACTIONS, 'toggle'))
    args = parser.parse_args()
    native = None
    try:
        if (args.action == 'list') != (args.target is None) or (args.action == 'check') != (args.operation is not None):
            raise Refused('select an exact player for this operation')
        lifetime()
        native = Players()
        if args.action == 'check':
            action, _ = native.prepare(args.operation, args.target)
            result = {'status': 'succeeded', 'player': args.target, 'action': action}
        else:
            result = native.snapshot() if args.action == 'list' else native.read(args.target) if args.action == 'show' else native.act(args.action, args.target)
        print(json.dumps(result))
        return 0
    except Refused as error:
        print(json.dumps({'status': error.status, 'receipt': str(error)}))
        return 1
    except Exception:
        print(json.dumps({'status': 'unconfirmed', 'receipt': 'the native media result is unavailable'}))
        return 1
    finally:
        if native is not None:
            native.close()


if __name__ == '__main__':
    sys.exit(main())
