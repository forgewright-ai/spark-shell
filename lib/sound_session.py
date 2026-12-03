#!/usr/bin/env python3
"""Private audio observation, borrowed by CLI and provider operations.

The owner retains native ALSA handles so a later command can validate the
original device incarnation. This is an unprivileged child of its host;
logout, host death and lost observation invalidate old references.
"""
import json
import os
from pathlib import Path
import re
import signal
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sound import Refused, lifetime, public
from sound_alsa import Failed
from sound_alsa_backend import Audio
from sound_alsa_recovery import Outcome
from wifi_session import request, serve_native


class Observation:
    def __init__(self, audio):
        self.audio, self.locator, self.alive = audio, audio.locator, True

    def disconnected(self):
        self.alive = False

    def close(self):
        self.disconnected()
        signal.setitimer(signal.ITIMER_REAL, 3)
        try:
            self.audio.close()
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)


class Executor:
    def __init__(self, audio):
        self.audio, self.lifetime = audio, Observation(audio)
        self.cancelled, self.deadline = lambda: False, float('inf')

    def check(self):
        if not self.lifetime.alive or self.cancelled() or time.monotonic() >= self.deadline:
            raise TimeoutError('the sound request ended')

    def tick(self):
        # Native hardware event reads are nonblocking. The watchdog also
        # bounds device checks and cleanup after a broken kernel response.
        signal.setitimer(signal.ITIMER_REAL, 3)
        try:
            self.audio.poll()
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)

    def dispatch(self, value, cancelled):
        signal.setitimer(signal.ITIMER_REAL, 15)
        self.cancelled, self.deadline = cancelled, time.monotonic() + 10
        try:
            self.check()
            if not isinstance(value, dict) or set(value) != {'action', 'direction', 'target', 'value'}:
                raise Refused('provide a complete sound operation')
            action, direction, target, settings = (value[k] for k in ('action', 'direction', 'target', 'value'))
            if direction not in ('out', 'mic') or action not in ('ping', 'list', 'choice', 'read', 'status', 'prepare', 'change', 'restore'):
                raise Refused('choose a supported sound operation')
            if action in ('ping', 'list'):
                if target is not None or settings is not None:
                    raise Refused('sound discovery takes no target or settings')
            elif action == 'restore':
                if not isinstance(target, str) or not re.fullmatch(r'[0-9a-f]{64}', target) or settings is not None:
                    raise Refused('choose an exact sound recovery receipt')
            elif not isinstance(target, str) or not target or len(target.encode('utf-8')) > 512:
                raise Refused('choose an exact sound device')
            if action in ('prepare', 'change'):
                fields = {'operation', 'value'} | ({'before'} if action == 'change' else set())
                if not isinstance(settings, dict) or set(settings) != fields:
                    raise Refused('provide the complete sound change')
            elif settings is not None:
                raise Refused('this sound operation takes no settings')
            if action == 'ping':
                return {'alive': True}
            if action == 'list':
                return [public(row) for row in self.audio.snapshot(direction, self.check)]
            if action in ('read', 'status'):
                return self.audio.read(direction, target, self.check)
            if action == 'choice':
                row = self.audio.choose(direction, target, self.check)
                return {**self.audio.target(row), 'name': row['name']}
            if action == 'prepare':
                return self.audio.prepare(direction, target, settings['operation'], settings['value'], self.check)
            if action == 'change':
                return self.audio.change(direction, target, settings['operation'], settings['value'], settings['before'], self.check)
            return self.audio.restore(direction, target, self.check)
        except Outcome as error:
            return {'status': error.status, 'message': str(error), 'recovery': error.recovery}
        except Refused as error:
            return {'status': error.status, 'message': str(error)}
        except TimeoutError:
            return {'status': 'cancelled', 'message': 'the sound request ended before a native change'}
        except (Failed, OSError):
            return {'status': 'unconfirmed', 'message': 'the native audio device is unavailable or changed; refresh its state'}
        except Exception:
            return {'status': 'unconfirmed', 'message': 'the native sound result could not be confirmed'}
        finally:
            self.cancelled, self.deadline = lambda: False, float('inf')
            signal.setitimer(signal.ITIMER_REAL, 0)


def main(argv):
    if len(argv) == 4 and argv[0] == 'serve':
        lifetime(int(argv[3]), seconds=0)
        audio = Audio(uuid.uuid4().hex, Path(argv[2]) / 'operations')
        serve_native(Executor(audio), argv[1], int(argv[3]), 'audio', observe_events=False)
        return 0
    lifetime()
    if len(argv) not in (3, 4) or argv[0] != 'call':
        raise Refused('choose a native sound session operation')
    action, direction = argv[1:3]
    target = argv[3] if len(argv) == 4 else None if action in ('ping', 'list') else '@default'
    settings = None
    if action in ('prepare', 'change'):
        payload = sys.stdin.buffer.read(4097)
        if len(payload) > 4096:
            raise Refused('the sound request exceeds its limit')
        settings = json.loads(payload)
    result = request(os.environ.get('SPARK_SHELL_AUDIO_SESSION', ''),
        {'action': action, 'direction': direction, 'target': target, 'value': settings}, 'audio')
    if isinstance(result, dict) and 'receipt' in result:
        result['message'] = result.pop('receipt')
    print(json.dumps(result, ensure_ascii=True))
    return int(isinstance(result, dict) and result.get('status', 'succeeded') != 'succeeded')


if __name__ == '__main__':
    try:
        raise SystemExit(main(sys.argv[1:]))
    except Exception:
        print(json.dumps({'status': 'unconfirmed', 'message': 'the sound observation is unavailable; refresh its state'}))
        raise SystemExit(1) from None
