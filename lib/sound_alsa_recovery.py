"""Verified ALSA checkpoints in the existing sound receipt envelope.

A semantic request is never an observed after-state. The observer reserves
intent before each native dispatch and commits raw readback while native
locks remain held. Recovery owns only controls changed by that operation.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import uuid

from network import save
from sound_alsa import Failed

LIMIT = 2 * 1024 * 1024


class Outcome(Failed):
    def __init__(self, message, status, token):
        super().__init__(message)
        self.status, self.recovery = status, token


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate receipt field')
        result[key] = value
    return result


def durable_directory(folder):
    missing, parent = [], folder
    while not parent.exists():
        if len(missing) >= 64 or parent.is_symlink():
            raise Failed('the sound receipt directory is unavailable')
        missing.append(parent)
        parent = parent.parent

    def sync(path):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    # Retry also covers interruption immediately after a preceding mkdir.
    # Each parent entry is durable before creating its child directory.
    sync(parent.parent)
    for path in reversed(missing):
        path.mkdir(mode=0o700, exist_ok=True)
        found = path.lstat()
        if (not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid()
                or stat.S_IMODE(found.st_mode) != 0o700):
            raise Failed('the private sound receipt directory is unavailable')
        sync(path.parent)


class Receipt:
    def __init__(self, folder, token=None):
        self.folder = Path(folder)
        self.token = uuid.uuid4().hex + uuid.uuid4().hex if token is None else token
        if not isinstance(self.token, str) or not re.fullmatch(r'[0-9a-f]{64}', self.token):
            raise Failed('choose an exact sound recovery receipt')
        durable_directory(self.folder)
        found = self.folder.lstat()
        if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid() or stat.S_IMODE(found.st_mode) != 0o700:
            raise Failed('the private sound receipt directory is unavailable')
        self.identity = found.st_dev, found.st_ino
        self.path, self.observed, self.record = self.folder / (self.token + '.json'), None, None
        self.started = self.active = self.completed = self.storage_failed = False
        self.dispatched, self.previous = False, None
        if token is not None:
            data = self.read()
            self.observed = hashlib.sha256(data).digest()
            try:
                self.record = json.loads(data, object_pairs_hook=no_duplicates)
                self.validate()
            except (TypeError, ValueError, KeyError, IndexError):
                raise Failed('the native sound recovery format is unavailable') from None

    def check_folder(self):
        found = self.folder.lstat()
        if (not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid()
                or stat.S_IMODE(found.st_mode) != 0o700 or (found.st_dev, found.st_ino) != self.identity):
            raise Failed('the sound receipt directory changed')

    def read(self):
        self.check_folder()
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, 'rb') as stream:
            found = os.fstat(stream.fileno())
            if (not stat.S_ISREG(found.st_mode) or found.st_uid != os.getuid()
                    or stat.S_IMODE(found.st_mode) != 0o600 or found.st_size > LIMIT):
                raise Failed('the private sound receipt is unavailable')
            result = stream.read(LIMIT + 1)
            if len(result) > LIMIT:
                raise Failed('the sound receipt exceeds its limit')
        self.check_folder()
        return result

    def commit(self, record):
        try:
            self.store(record)
        except BaseException:
            self.storage_failed = True
            raise
        self.storage_failed = False

    def store(self, record):
        # This is conflict detection under the host's existing sound lock;
        # it is not isolation from a hostile process running as this account.
        self.check_folder()
        if self.observed is None:
            if self.path.exists() or self.path.is_symlink():
                raise Failed('the sound receipt identity was reused')
        elif hashlib.sha256(self.read()).digest() != self.observed:
            raise Failed('the sound receipt changed; preserve it')
        encoded = json.dumps(record, ensure_ascii=True, allow_nan=False).encode()
        if len(encoded) > LIMIT:
            raise Failed('the sound receipt exceeds its limit')
        save(self.folder, self.token, record)
        actual = self.read()
        if actual != encoded:
            raise Failed('the sound receipt commit could not be confirmed')
        self.observed, self.record = hashlib.sha256(actual).digest(), deepcopy(record)

    def validate(self):
        record = self.record
        if (not isinstance(record, dict) or set(record) != {'kind', 'target', 'before', 'after', 'status', 'native'}
                or record['kind'] not in ('sound:out', 'sound:mic')
                or not isinstance(record['target'], dict) or record['target'].get('backend') != 'alsa'
                or record['status'] not in ('succeeded', 'failed', 'cancelled', 'partial', 'unconfirmed')):
            raise ValueError()
        native = record['native']
        if (not isinstance(native, dict) or set(native) != {'version', 'phase', 'dispatching', 'requested', 'owned'}
                or type(native['version']) is not int or native['version'] != 1
                or type(native['dispatching']) is not bool
                or native['phase'] not in ('pending', 'applying', 'partial', 'completed', 'restoring', 'restored')
                or not isinstance(native['requested'], dict) or set(native['requested']) != {'field', 'values'}
                or native['requested']['field'] not in ('volume', 'switch')
                or not isinstance(native['requested']['values'], list)):
            raise ValueError()
        if not isinstance(record['before'], dict) or set(record['before']) != {'alsa'}:
            raise ValueError()
        before = record['before']['alsa']
        self.state(before)
        if record['kind'] != 'sound:' + before['group']['direction']:
            raise ValueError()
        if record['after'] != {}:
            if not isinstance(record['after'], dict) or set(record['after']) != {'alsa'}:
                raise ValueError()
            after = record['after']['alsa']
            self.state(after)
            if after['group'] != before['group']:
                raise ValueError()
        owned = native['owned']
        if (not isinstance(owned, list) or any(type(n) is not int or not 0 <= n < len(before['raw']) for n in owned)
                or owned != sorted(set(owned))):
            raise ValueError()

    @staticmethod
    def state(value):
        if not isinstance(value, dict) or set(value) != {'group', 'raw', 'volume', 'switch'}:
            raise ValueError()
        group = value['group']
        if (not isinstance(group, dict) or not isinstance(group.get('controls'), list)
                or not 1 <= len(group['controls']) <= 4096 or not isinstance(value['raw'], list)
                or len(value['raw']) != len(group['controls'])
                or not isinstance(value['volume'], list) or not isinstance(value['switch'], list)):
            raise ValueError()
        for control, values in zip(group['controls'], value['raw']):
            if (not isinstance(control, dict) or type(control.get('count')) is not int
                    or not 1 <= control['count'] <= 128 or not isinstance(values, list)
                    or len(values) != control['count'] or any(type(v) is not int for v in values)):
                raise ValueError()

    def begin(self, target, before, field, values):
        if self.record is not None:
            raise Failed('this sound receipt already belongs to an operation')
        self.commit({'kind': 'sound:' + before['group']['direction'], 'target': target,
            'before': {'alsa': before}, 'after': {}, 'status': 'unconfirmed',
            'native': {'version': 1, 'phase': 'pending', 'dispatching': False,
                       'requested': {'field': field, 'values': values}, 'owned': []}})

    def intent(self, restoring=False):
        self.previous, self.dispatched = deepcopy(self.record), False
        self.started = self.active = True
        record = deepcopy(self.record)
        record['native'].update(dispatching=True, phase='restoring' if restoring else 'applying')
        record['status'] = 'unconfirmed'
        self.commit(record)

    def dispatch(self):
        # Set immediately before entering native code. A native exception can
        # mean that a write happened, even when no reply was returned.
        self.dispatched = True

    def cancel_intent(self):
        if self.active and not self.dispatched and self.previous is not None:
            # We know no native write followed this intent. Restore only the
            # previous durable checkpoint; never read or mutate audio here.
            self.commit(self.previous)
            self.active = False

    def verified(self, state, complete, restoring=False):
        record = deepcopy(self.record)
        if state['group'] != record['before']['alsa']['group']:
            raise Failed('the sound recovery mapping changed')
        if not restoring:
            changed = {n for n, (a, b) in enumerate(zip(record['before']['alsa']['raw'], state['raw'])) if a != b}
            record['native']['owned'] = sorted(set(record['native']['owned']) | changed)
        record['native'].update(dispatching=False, phase=(
            'restored' if complete else 'restoring') if restoring else ('completed' if complete else 'partial'))
        record['after'] = {'alsa': deepcopy(state)}
        # Native readback is durable before locks are released. Success is
        # reported only after the complete native operation returns as well.
        record['status'] = 'partial' if not complete and record['native']['owned'] else 'unconfirmed'
        self.commit(record)
        self.active, self.completed = False, complete
        self.dispatched, self.previous = False, None

    def finish(self):
        record = deepcopy(self.record)
        record['status'] = 'succeeded'
        self.commit(record)

    def failure(self, error):
        try:
            self.cancel_intent()
        except BaseException:
            pass  # A lost receipt write remains unconfirmed.
        native = self.record['native'] if self.record else {}
        if self.active or self.completed or self.storage_failed and self.started:
            status, message = 'unconfirmed', 'the native sound result could not be fully confirmed; inspect its receipt'
        elif self.started and native.get('owned') and native.get('phase') in ('partial', 'restoring'):
            status, message = 'partial', 'sound changed partially; verified native recovery is available'
        else:
            status = 'cancelled' if isinstance(error, (KeyboardInterrupt, TimeoutError)) or getattr(error, 'status', None) == 'cancelled' else 'failed'
            message = 'the sound operation ended before a native change was confirmed'
        return Outcome(message, status, self.token if self.record else None)

    def apply(self, mixer, target, before, field, values, check=lambda: None):
        self.started = self.active = self.completed = self.storage_failed = False
        self.dispatched, self.previous = False, None
        try:
            check()
            self.begin(target, before, field, values)
            result = mixer.change(before, field, values, check, self.intent, self.verified, self.dispatch)
            self.finish()
            return result
        except BaseException as error:
            raise self.failure(error) from None

    def restore(self, mixer, target, current, check=lambda: None):
        self.started = self.active = self.completed = self.storage_failed = False
        self.dispatched, self.previous = False, None
        record = self.record
        try:
            check()
            if target != record['target'] or current['group'] != record['before']['alsa']['group']:
                raise Failed('the original sound observation ended; refresh the device')
            native = record['native']
            if native['dispatching'] or native['phase'] not in ('partial', 'completed', 'restoring', 'restored') or not record['after']:
                raise Failed('this sound receipt has no verified native after-state')
            if native['phase'] == 'restored':
                # A consumed receipt never writes again, even if later edits
                # happen to reproduce the operation's old after-state.
                if any(current['raw'][n] != record['before']['alsa']['raw'][n] for n in native['owned']):
                    raise Failed('sound changed after recovery; preserve those changes')
                return current
            result = mixer.restore(current, record['before']['alsa'], record['after']['alsa'], native['owned'], check,
                lambda: self.intent(True), lambda state, complete: self.verified(state, complete, True), self.dispatch)
            self.finish()
            return result
        except BaseException as error:
            raise self.failure(error) from None
