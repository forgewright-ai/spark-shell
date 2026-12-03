#!/usr/bin/env python3
"""ALSA lifetime guards without opening any system audio device."""
from contextlib import contextmanager, nullcontext
from copy import deepcopy
import ctypes as C
import ctypes.util
import errno
import importlib.util
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import skipUnless
from unittest.mock import patch
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('sound_alsa', Path(__file__).resolve().parents[1] / 'lib/sound_alsa.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
with patch.dict(sys.modules, {'sound_alsa': adapter}):
    mixer_spec = importlib.util.spec_from_file_location('sound_alsa_mixer', Path(__file__).resolve().parents[1] / 'lib/sound_alsa_mixer.py')
    mixer = importlib.util.module_from_spec(mixer_spec)
    mixer_spec.loader.exec_module(mixer)
    previous_path = sys.path[:]
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
        recovery_spec = importlib.util.spec_from_file_location('sound_alsa_recovery', Path(__file__).resolve().parents[1] / 'lib/sound_alsa_recovery.py')
        recovery = importlib.util.module_from_spec(recovery_spec)
        recovery_spec.loader.exec_module(recovery)
        with patch.dict(sys.modules, {'sound_alsa_mixer': mixer, 'sound_alsa_recovery': recovery}):
            backend_spec = importlib.util.spec_from_file_location('sound_alsa_backend', Path(__file__).resolve().parents[1] / 'lib/sound_alsa_backend.py')
            backend = importlib.util.module_from_spec(backend_spec)
            backend_spec.loader.exec_module(backend)
            with patch.dict(sys.modules, {'sound_alsa_backend': backend}):
                session_spec = importlib.util.spec_from_file_location('sound_session', Path(__file__).resolve().parents[1] / 'lib/sound_session.py')
                session = importlib.util.module_from_spec(session_spec)
                session_spec.loader.exec_module(session)
    finally:
        sys.path[:] = previous_path


class Native:
    def __init__(self):
        self.queue = []
        self.current = None
        self.unlocked = 0
        self.unlock_error = 0

    @contextmanager
    def allocated(self, _):
        yield object()

    element = allocated

    def read(self, *_):
        if not self.queue:
            return -errno.EAGAIN
        self.current = self.queue.pop(0)
        if isinstance(self.current, BaseException):
            raise self.current
        return self.current[0]

    def event_get_type(self, *_):
        return self.current[1]

    def event_elem_get_mask(self, *_):
        return self.current[2]

    def event_elem_get_numid(self, *_):
        return self.current[3]

    def elem_lock(self, *_):
        return 0

    def elem_unlock(self, *_):
        self.unlocked += 1
        if isinstance(self.unlock_error, BaseException):
            raise self.unlock_error
        return self.unlock_error

    def elem_value_set_id(self, *_):
        pass

    def elem_value_set_boolean(self, *_):
        pass

    def elem_write(self, *_):
        return 0


class Contracts(unittest.TestCase):
    def setUp(self):
        self.native = Native()
        self.card = object.__new__(adapter.Card)
        self.card.library, self.card.handle = self.native, 1
        self.card.epoch, self.card.generations, self.card.revision = 'original', {}, 0
        self.card.observed = True

    def test_values_preserve_identity_but_remove_readd_and_information_expire_it(self):
        self.native.queue = [(1, 0, mask, 11) for mask in (1, 1)]
        self.card.events()
        self.assertEqual(self.card.generations, {})
        self.native.queue = [(1, 0, mask, 11) for mask in (0xffffffff, 4, 2, 8)]
        self.card.events()
        self.assertEqual(self.card.generations, {11: 4})
        self.assertEqual(self.card.revision, 4)

    def test_a_new_unrelated_element_does_not_renew_an_existing_selection(self):
        self.card.generations = {11: 3}
        self.native.queue = [(1, 0, 4, 12)]
        self.card.events()
        self.assertEqual(self.card.generations, {11: 3, 12: 1})

    def test_unknown_masks_invalidate_instead_of_being_ignored(self):
        self.native.queue = [(1, 0, 16, 11)]
        self.card.events()
        self.assertEqual(self.card.generations, {11: 1})

    def test_lost_or_interrupted_observation_cannot_resume_with_equal_metadata(self):
        for event in ((-errno.ENODEV, 0, 0, 0), (0, 0, 0, 0), (1, 9, 1, 11), KeyboardInterrupt()):
            with self.subTest(event=type(event).__name__):
                self.card.observed = True
                self.native.queue = [event]
                with self.assertRaises((adapter.Failed, KeyboardInterrupt)):
                    self.card.events()
                self.assertFalse(self.card.observed)
                self.native.queue = []
                with self.assertRaises(adapter.Failed):
                    self.card.events()

    def test_event_overflow_expires_observation(self):
        self.native.queue = [(1, 0, 1, 11)] * 4096
        with self.assertRaises(adapter.Failed):
            self.card.events()
        self.assertFalse(self.card.observed)

    def test_generation_registry_never_evicts_and_reuses_an_old_selection(self):
        self.card.generations = dict.fromkeys(range(1, 4097), 1)
        self.native.queue = [(1, 0, 4, 4097)]
        with self.assertRaises(adapter.Failed):
            self.card.events()
        self.assertFalse(self.card.observed)
        self.assertEqual(self.card.generations[1], 1)

    def test_unlock_preserves_cancellation_and_original_failure(self):
        control = {'id': {}, 'type': 1, 'count': 1, 'writable': True, 'inactive': False}
        self.card.check = lambda: None
        self.card.info = lambda _: control
        for original in (KeyboardInterrupt(), adapter.Failed('original read failure')):
            def read(_):
                raise original
            self.card.read = read
            for cleanup in (-errno.ENODEV, KeyboardInterrupt()):
                self.native.unlock_error = cleanup
                with self.assertRaises(type(original)) as raised:
                    self.card.write(control, [0], [1])
                self.assertIs(raised.exception, original)
        self.assertEqual(self.native.unlocked, 4)

    def test_unlock_failure_alone_is_not_success(self):
        control = {'id': {}, 'type': 1, 'count': 1, 'writable': True, 'inactive': False}
        self.card.check = lambda: None
        self.card.info = lambda _: control
        values = iter(([0], [1]))
        self.card.read = lambda _: next(values)
        self.native.unlock_error = -errno.ENODEV
        with self.assertRaises(adapter.Failed):
            self.card.write(control, [0], [1])
        self.assertEqual(self.native.unlocked, 1)

    def test_interrupted_lock_grant_is_released_by_raw_and_simple_operations(self):
        control = {'id': {}, 'type': 1, 'count': 1, 'writable': True, 'inactive': False}
        self.card.check = lambda: None
        self.card.info = lambda _: control
        original = KeyboardInterrupt()
        def lock(*_):
            raise original  # the kernel granted it immediately before this signal
        self.native.elem_lock = lock
        simple = object.__new__(mixer.Mixer)
        simple.card = self.card
        def group_lock():
            with simple.locked({'controls': [control]}):
                self.fail('an interrupted acquisition must not dispatch')
        for operation in (lambda: self.card.write(control, [0], [1]), group_lock):
            with self.assertRaises(KeyboardInterrupt) as raised:
                operation()
            self.assertIs(raised.exception, original)
        self.assertEqual(self.native.unlocked, 2)

    def test_consumed_hctl_is_not_closed_twice_after_interrupted_attachment(self):
        for attached in (False, True):
            closed, original = [], KeyboardInterrupt()
            state = {'attached': False}
            def allocate(destination, *_):
                C.cast(destination, C.POINTER(C.c_void_p))[0] = 200
                return 0
            def attach(*_):
                state['attached'] = attached
                if not attached:
                    closed.append(200)
                raise original
            def close_mixer(*_):
                if state['attached']:
                    closed.append(200)
                raise TimeoutError('cleanup interrupted after native close')
            native = SimpleNamespace(snd_mixer_open=allocate, snd_hctl_open_ctl=allocate,
                snd_hctl_ctl=lambda _: 300, snd_mixer_attach_hctl=attach,
                snd_mixer_close=close_mixer, snd_hctl_close=lambda _: closed.append(200))
            card = SimpleNamespace(handle=C.c_void_p(300), observed=True, library=SimpleNamespace(lib=native))
            with patch.object(mixer, 'declare'), self.assertRaises(KeyboardInterrupt) as raised:
                mixer.Mixer(card)
            self.assertIs(raised.exception, original)
            self.assertEqual(closed, [200])
            self.assertFalse(card.handle)
            self.assertFalse(card.observed)

    def test_interrupted_release_cannot_close_the_same_native_pointer_again(self):
        simple, closed = object.__new__(mixer.Mixer), []
        def close_hctl(pointer):
            closed.append(pointer.value)
            raise KeyboardInterrupt()
        simple.native = SimpleNamespace(snd_mixer_close=lambda _: None, snd_hctl_close=close_hctl)
        simple.handle, simple.hctl, simple.owner = C.c_void_p(200), C.c_void_p(400), 'hctl'
        with self.assertRaises(KeyboardInterrupt):
            simple.release(None)
        simple.release(None)
        self.assertEqual(closed, [400])

    def test_interrupted_hctl_allocation_reconciles_its_native_output_pointer(self):
        closed, original = [], KeyboardInterrupt()
        def open_mixer(destination, *_):
            C.cast(destination, C.POINTER(C.c_void_p))[0] = 100
            return 0
        def open_hctl(destination, *_):
            C.cast(destination, C.POINTER(C.c_void_p))[0] = 200
            raise original
        native = SimpleNamespace(snd_mixer_open=open_mixer, snd_hctl_open_ctl=open_hctl,
            snd_mixer_close=lambda p: closed.append(p.value), snd_hctl_close=lambda p: closed.append(p.value))
        card = SimpleNamespace(handle=C.c_void_p(300), observed=True, library=SimpleNamespace(lib=native))
        with patch.object(mixer, 'declare'), self.assertRaises(KeyboardInterrupt) as raised:
            mixer.Mixer(card)
        self.assertIs(raised.exception, original)
        self.assertEqual(closed, [100, 200])
        self.assertFalse(card.handle)
        self.assertFalse(card.observed)

    def recovery_fixture(self):
        controls = [{'id': {'numid': n + 1}, 'type': 2, 'count': 1, 'min': 0, 'max': 100,
                     'writable': True, 'inactive': False} for n in range(2)]
        group = {'name': 'Master', 'index': 0, 'direction': 'out', 'controls': controls,
                 'volume': True, 'switch': False, 'active': True, 'channels': [0, 1],
                 'range': [0, 100], 'volume_joined': False, 'switch_joined': False}
        state = {'group': group, 'raw': [[10], [20]], 'volume': [10, 20], 'switch': []}
        writes = []
        def write(control, before, wanted, check=lambda: None, on_dispatch=lambda: None):
            n = control['id']['numid'] - 1
            self.assertEqual(state['raw'][n], before)
            check()
            on_dispatch()
            writes.append(n)
            state['raw'][n] = list(wanted)
            state['volume'][n] = wanted[0]
        simple = object.__new__(mixer.Mixer)
        simple.card = SimpleNamespace(validate_values=adapter.Card.validate_values, write_locked=write,
            events=lambda: None, info=lambda identity: controls[identity['numid'] - 1])
        simple.elements = {('Master', 0): 123}
        simple.native = SimpleNamespace(snd_mixer_selem_set_playback_volume_all=lambda *_: writes.append('simple') or 0)
        simple.inspect = lambda *_: deepcopy(state)
        simple.locked = lambda _: nullcontext()
        return simple, state, writes

    def test_intent_persistence_cannot_extend_the_native_dispatch_deadline(self):
        for restoring in (False, True):
            simple, state, writes = self.recovery_fixture()
            before, original = deepcopy(state), deepcopy(state)
            original['raw'], original['volume'] = [[0], [0]], [0, 0]
            expired = False
            def intent():
                nonlocal expired
                expired = True
            def check():
                if expired:
                    raise TimeoutError('deadline consumed by durable intent')
            with self.assertRaises(TimeoutError):
                if restoring:
                    simple.restore(before, original, before, [0, 1], check, intent)
                else:
                    simple.change(before, 'volume', [30, 30], check, intent)
            self.assertEqual(writes, [])
            self.assertEqual(state, before)

    def test_restore_never_adopts_an_observed_edit_to_a_pending_owned_control(self):
        simple, state, writes = self.recovery_fixture()
        before, original = deepcopy(state), deepcopy(state)
        original['raw'], original['volume'] = [[0], [0]], [0, 0]
        native_write = simple.card.write_locked
        def write(*args):
            native_write(*args)
            state['raw'][1], state['volume'][1] = [77], 77
        simple.card.write_locked = write
        checkpoints = []
        with self.assertRaises(adapter.Failed):
            simple.restore(before, original, before, [0, 1], verified=lambda value, complete: checkpoints.append(complete))
        self.assertEqual(writes, [0])
        self.assertEqual(state['raw'][1], [77])
        self.assertEqual(checkpoints, [])

    def test_reinspection_cannot_extend_the_native_dispatch_deadline(self):
        for restoring in (False, True):
            simple, state, writes = self.recovery_fixture()
            before, original = deepcopy(state), deepcopy(state)
            original['raw'], original['volume'] = [[0], [0]], [0, 0]
            intended = expired = False
            def intent():
                nonlocal intended
                intended = True
            def inspect(*_):
                nonlocal expired
                expired = intended
                return deepcopy(state)
            def check():
                if expired:
                    raise TimeoutError('native reinspection exhausted the deadline')
            simple.inspect = inspect
            with self.assertRaises(TimeoutError):
                if restoring:
                    simple.restore(before, original, before, [0, 1], check, intent)
                else:
                    simple.change(before, 'volume', [30, 30], check, intent)
            self.assertEqual(writes, [])

    def test_raw_comparison_cannot_extend_the_native_dispatch_deadline(self):
        control = {'id': {}, 'type': 1, 'count': 1, 'writable': True, 'inactive': False}
        expired, writes = False, []
        def read(_):
            nonlocal expired
            expired = True
            return [0]
        def check():
            if expired:
                raise TimeoutError('native comparison exhausted the deadline')
        self.card.read = read
        self.native.elem_write = lambda *_: writes.append(True) or 0
        with self.assertRaises(TimeoutError):
            self.card.write_locked(control, [0], [1], check)
        self.assertEqual(writes, [])

    def test_restore_rechecks_previously_restored_controls_before_completion(self):
        simple, state, writes = self.recovery_fixture()
        before, original = deepcopy(state), deepcopy(state)
        original['raw'], original['volume'] = [[0], [0]], [0, 0]
        native_write = simple.card.write_locked
        def write(*args):
            native_write(*args)
            if len(writes) == 2:
                state['raw'][0], state['volume'][0] = [77], 77
        simple.card.write_locked = write
        checkpoints = []
        with self.assertRaises(adapter.Failed):
            simple.restore(before, original, before, [0, 1], verified=lambda value, complete: checkpoints.append(complete))
        self.assertEqual(writes, [0, 1])
        self.assertEqual(state['raw'][0], [77])
        self.assertEqual(checkpoints, [False])

    @skipUnless(sys.platform == 'linux' and ctypes.util.find_library('asound'), 'native ALSA configuration library is unavailable')
    def test_native_default_configuration_resolves_wrappers_and_preserves_plugin_routes(self):
        cases = [
            ('ctl.default {type empty child {type hw card 28}}\n'
             'pcm.default {type asym playback.pcm {type plug slave.pcm {type hw card 28}} '
             'capture.pcm {type dsnoop slave.pcm {type hw card "Other"}}}',
             [{'kind': 'hardware', 'card': 28}, {'kind': 'hardware', 'card': 28}, {'kind': 'hardware', 'card': 'Other'}]),
            ('ctl.default "selected"\nctl.selected {type hw card 7}\n'
             'pcm.default {type pulse server "unix:/unavailable/spark-test"}',
             [{'kind': 'hardware', 'card': 7}, {'kind': 'plugin', 'plugin': 'pulse'}, {'kind': 'plugin', 'plugin': 'pulse'}]),
        ]
        # A fresh native configuration context per case; no ALSA device or
        # server plugin is opened, even for a configured unavailable Pulse route.
        program = ('import json,sys; sys.path.insert(0,sys.argv[1]); '
                   'from sound_alsa import Library; from sound_alsa_config import Configuration; '
                   'c=Configuration(Library()); '
                   'print(json.dumps([c.route("ctl","out"),c.route("pcm","out"),c.route("pcm","mic")])); c.close()')
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / 'alsa.conf'
            for body, expected in cases:
                config.write_text(body)
                result = subprocess.run([sys.executable, '-I', '-c', program, str(Path(__file__).resolve().parents[1] / 'lib')],
                    env=dict(os.environ, ALSA_CONFIG_PATH=str(config)), capture_output=True, text=True, timeout=3, check=True)
                self.assertEqual(json.loads(result.stdout), expected)

    def test_native_fixture_reconciles_a_lost_module_load_reply(self):
        fixture_spec = importlib.util.spec_from_file_location('alsa_native_fixture', Path(__file__).with_name('alsa_native.py'))
        fixture = importlib.util.module_from_spec(fixture_spec)
        fixture_spec.loader.exec_module(fixture)
        for foreign in (False, True):
            state = {'loaded': False, 'name': None, 'removals': 0}
            def exists(path):
                return str(path) == '/sys/module/snd_dummy' and state['loaded']
            def read(path, *_, **__):
                if str(path) == '/sys/class/dmi/id/product_name':
                    return 'Standard PC (QEMU)'
                if str(path) == '/sys/module/snd_dummy/parameters/id':
                    return 'another-run' if foreign else state['name']
                raise AssertionError('unexpected native path')
            def run(argv, **_):
                if argv[:2] == ['modprobe', 'snd_dummy']:
                    state['name'] = next(word[3:] for word in argv if word.startswith('id='))
                    state['loaded'] = True
                    raise subprocess.TimeoutExpired(argv, 10)
                if argv == ['modprobe', '-r', 'snd_dummy']:
                    state['loaded'] = False
                    state['removals'] += 1
                    return SimpleNamespace(returncode=0)
                raise AssertionError('unexpected native command')
            with self.subTest(foreign=foreign), patch('sys.platform', 'linux'), \
                    patch('sys.argv', ['alsa_native.py', '--disposable-vm']), \
                    patch.object(fixture.os, 'geteuid', return_value=0), \
                    patch.object(Path, 'exists', exists), patch.object(Path, 'read_text', read), \
                    patch.object(fixture.subprocess, 'run', run), \
                    patch.object(fixture.signal, 'signal'), patch.object(fixture.signal, 'alarm'), \
                    patch.object(fixture.adapter, 'Library', side_effect=AssertionError('no native library in this fixture')):
                with self.assertRaises(RuntimeError if foreign else subprocess.TimeoutExpired):
                    fixture.main()
                self.assertEqual(state['removals'], 0 if foreign else 1)
                self.assertEqual(state['loaded'], foreign)


class RecoveryContracts(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.simple, self.state, self.writes = Contracts.recovery_fixture(self)
        # A mapped control that a volume change did not alter belongs to the
        # native editor; receipt ownership must never expand to include it.
        self.state['group']['controls'].append({'id': {'numid': 3}, 'type': 1, 'count': 1,
            'writable': True, 'inactive': False})
        self.state['raw'].append([0])
        self.target = {'backend': 'alsa', 'ref': 'audio:fixture', 'server': 'observed-card'}
        self.receipt = recovery.Receipt(self.folder.name)
        def volume(_, channel, value):
            self.writes.append(channel)
            self.state['raw'][channel] = [value]
            self.state['volume'][channel] = value
            return 0
        def all_volume(_, value):
            volume(None, 0, value)
            volume(None, 1, value)
            return 0
        self.simple.native.snd_mixer_selem_set_playback_volume = volume
        self.simple.native.snd_mixer_selem_set_playback_volume_all = all_volume

    def reload(self):
        return recovery.Receipt(self.folder.name, self.receipt.token)

    def test_durable_native_checkpoints_restore_only_owned_controls_and_consume_undo(self):
        before = deepcopy(self.state)
        observed_while_locked = []
        @contextmanager
        def locked(_):
            try:
                yield
            finally:
                observed_while_locked.append(self.reload().record)
        self.simple.locked = locked
        self.receipt.apply(self.simple, self.target, before, 'volume', [30, 30])
        self.assertEqual(observed_while_locked[-1]['native']['phase'], 'completed')
        self.assertFalse(observed_while_locked[-1]['native']['dispatching'])
        self.assertEqual(observed_while_locked[-1]['after']['alsa'], self.state)
        self.assertEqual(self.reload().record['status'], 'succeeded')
        self.state['raw'][2] = [1]
        self.reload().restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(self.state['raw'], [[10], [20], [1]])
        restored = self.reload()
        self.assertEqual(restored.record['native']['owned'], [0, 1])
        self.assertEqual(restored.record['native']['phase'], 'restored')
        count = len(self.writes)
        restored.restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(len(self.writes), count)
        self.state['raw'][0], self.state['volume'][0] = [30], 30
        with self.assertRaises(recovery.Outcome) as raised:
            self.reload().restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(raised.exception.status, 'failed')
        self.assertEqual(len(self.writes), count)

    def test_pending_semantic_request_is_never_a_verified_after_state(self):
        self.receipt.begin(self.target, deepcopy(self.state), 'volume', [30, 30])
        pending = self.reload()
        self.assertEqual(pending.record['after'], {})
        with self.assertRaises(recovery.Outcome) as raised:
            pending.restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(raised.exception.status, 'failed')
        self.assertEqual(self.writes, [])

    def test_cancelled_between_native_writes_has_durable_partial_recovery(self):
        before = deepcopy(self.state)
        def check():
            if self.receipt.record and self.receipt.record['native']['phase'] == 'partial':
                raise TimeoutError('cancelled between writes')
        with self.assertRaises(recovery.Outcome) as raised:
            self.receipt.apply(self.simple, self.target, before, 'volume', [31, 49], check)
        self.assertEqual(raised.exception.status, 'partial')
        partial = self.reload()
        self.assertEqual(partial.record['native']['owned'], [0])
        self.assertEqual(partial.record['after']['alsa']['raw'], [[31], [20], [0]])
        partial.restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(self.state, before)

    def test_failed_checkpoint_commit_remains_unconfirmed_without_invented_readback(self):
        save, calls = recovery.save, 0
        def failing_save(*args):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise OSError('fixture full disk after native write')
            save(*args)
        with patch.object(recovery, 'save', side_effect=failing_save), self.assertRaises(recovery.Outcome) as raised:
            self.receipt.apply(self.simple, self.target, deepcopy(self.state), 'volume', [30, 30])
        self.assertEqual(raised.exception.status, 'unconfirmed')
        pending = self.reload()
        self.assertTrue(pending.record['native']['dispatching'])
        self.assertEqual(pending.record['after'], {})
        count = len(self.writes)
        with self.assertRaises(recovery.Outcome):
            pending.restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(len(self.writes), count)

    def test_cancelled_second_intent_preserves_the_prior_verified_checkpoint(self):
        before = deepcopy(self.state)
        def check():
            native = self.receipt.record['native'] if self.receipt.record else {}
            if native.get('dispatching') and native.get('owned'):
                raise TimeoutError('cancelled after reserving the second write')
        with self.assertRaises(recovery.Outcome) as raised:
            self.receipt.apply(self.simple, self.target, before, 'volume', [31, 49], check)
        self.assertEqual(raised.exception.status, 'partial')
        partial = self.reload()
        self.assertEqual(partial.record['native']['phase'], 'partial')
        self.assertFalse(partial.record['native']['dispatching'])
        self.assertEqual(self.writes, [0])
        partial.restore(self.simple, self.target, deepcopy(self.state))
        self.assertEqual(self.state, before)

    def test_first_use_directory_entries_are_durable_before_native_dispatch(self):
        folder = Path(self.folder.name) / 'state' / 'operations' / 'sound'
        barriers, real_sync = set(), os.fsync
        def sync(fd):
            found = os.fstat(fd)
            barriers.add((found.st_dev, found.st_ino))
            real_sync(fd)
        def covered(path):
            found = path.stat()
            self.assertIn((found.st_dev, found.st_ino), barriers)
        with patch.object(recovery.os, 'fsync', side_effect=sync):
            receipt = recovery.Receipt(folder)
            for parent in (folder.parent, folder.parent.parent, Path(self.folder.name)):
                covered(parent)
            receipt.apply(self.simple, self.target, deepcopy(self.state), 'volume', [30, 30])
            covered(folder)
        self.assertEqual(recovery.Receipt(folder, receipt.token).record['status'], 'succeeded')

    def test_native_failure_inside_a_setter_cannot_claim_partial_readback(self):
        write = self.simple.native.snd_mixer_selem_set_playback_volume_all
        def interrupted(*args):
            write(*args)
            raise adapter.Failed('native setter interrupted')
        self.simple.native.snd_mixer_selem_set_playback_volume_all = interrupted
        with self.assertRaises(recovery.Outcome) as raised:
            self.receipt.apply(self.simple, self.target, deepcopy(self.state), 'volume', [30, 30])
        self.assertEqual(raised.exception.status, 'unconfirmed')
        self.assertEqual(self.reload().record['after'], {})

    def test_replaced_observer_and_concurrent_receipt_edit_refuse_without_writes(self):
        self.receipt.apply(self.simple, self.target, deepcopy(self.state), 'volume', [30, 30])
        count = len(self.writes)
        with self.assertRaises(recovery.Outcome) as raised:
            self.reload().restore(self.simple, {**self.target, 'server': 'replacement'}, deepcopy(self.state))
        self.assertEqual(raised.exception.status, 'failed')
        self.assertEqual(len(self.writes), count)
        held = self.reload()
        original = held.path.read_bytes()
        held.path.write_bytes(original + b'\n')
        with self.assertRaises(adapter.Failed):
            held.finish()
        self.assertEqual(held.path.read_bytes(), original + b'\n')


class BackendContracts(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.audio = backend.Audio('a' * 32, self.folder.name)
        self.audio.library = object()
        self.available = [1, 2]
        self.audio.discover = lambda: list(self.available)
        self.audio.route = lambda _: {'kind': 'hardware', 'card': 1}
        self.states, self.writes, self.epochs = {}, {}, {1: 0, 2: 0}
        self.labels = {1: 'Desk speakers', 2: 'Desk speakers'}
        self.audio.open = self.open
        self.addCleanup(self.audio.close)

    def open(self, index):
        simple, state, writes = Contracts.recovery_fixture(self)
        epoch = self.epochs[index]
        def check():
            if index not in self.available or self.epochs[index] != epoch:
                raise adapter.Failed('device replaced')
            return {'id': 'Card' + str(index), 'name': self.labels[index]}
        card = SimpleNamespace(identity={'card': index}, epoch=str(index) + ':' + str(epoch),
                               check=check, events=lambda: None, close=lambda: None)
        def volume(_, value):
            writes.append(value)
            state['volume'] = [value, value]
            state['raw'] = [[value], [value]]
            return 0
        simple.native.snd_mixer_selem_set_playback_volume_all = volume
        self.states[index], self.writes[index] = state, writes
        return card, simple

    def test_duplicate_labels_require_exact_live_selection(self):
        with self.assertRaises(backend.Refused):
            self.audio.read('out', 'desk SPEAKERS')
        rows = self.audio.snapshot('out')
        self.assertNotEqual(rows[0]['ref'], rows[1]['ref'])
        row = rows[1]
        plan = self.audio.prepare('out', row['ref'], 'level', 37)
        result = self.audio.change('out', row['ref'], 'level', 37, plan['before'])
        self.assertEqual(result['state']['level'], 37)
        self.assertEqual(self.writes[1], [])
        self.assertEqual(self.writes[2], [37])
        self.audio.restore('out', result['recovery'])
        self.assertEqual(self.states[2]['volume'], [10, 20])

    def test_case_collision_and_malformed_references_cannot_become_labels(self):
        self.labels[2] = 'DESK SPEAKERS'
        for target in ('Desk Speakers', 'id:card:1', 'audio:old-reference'):
            with self.assertRaises(backend.Refused):
                self.audio.read('out', target)
        self.labels[1] = 'AUDIO:old-reference'
        with self.assertRaises(backend.Refused):
            self.audio.read('out', 'AUDIO:old-reference')

    def test_reused_card_number_and_disappearing_device_never_renew_selection(self):
        row = self.audio.snapshot('out')[0]
        plan = self.audio.prepare('out', row['ref'], 'level', 37)
        self.epochs[1] += 1
        with self.assertRaises(backend.Refused):
            self.audio.change('out', row['ref'], 'level', 37, plan['before'])
        self.assertEqual(self.writes[1], [])
        self.assertNotEqual(self.audio.snapshot('out')[0]['ref'], row['ref'])
        self.available.remove(1)
        with self.assertRaises(backend.Refused):
            self.audio.read('out', '@default')
        self.assertEqual(self.writes[2], [])

    def test_external_value_and_default_edits_refuse_before_mutation(self):
        row = self.audio.snapshot('out')[0]
        for edit in ('value', 'route'):
            plan = self.audio.prepare('out', row['ref'], 'level', 37)
            if edit == 'value':
                self.states[1]['volume'][0] = 44
                self.states[1]['raw'][0] = [44]
            else:
                self.audio.route = lambda _: {'kind': 'hardware', 'card': 2}
            with self.assertRaises(backend.Refused):
                self.audio.change('out', row['ref'], 'level', 37, plan['before'])
        self.assertEqual(self.writes[1], [])

    def test_configured_plugin_never_falls_back_to_first_hardware_card(self):
        self.audio.route = lambda _: {'kind': 'plugin', 'plugin': 'pulse'}
        self.assertFalse(any(row['default'] for row in self.audio.snapshot('out')))
        with self.assertRaises(backend.Refused):
            self.audio.prepare('out', '@default', 'level', 37)
        self.audio.route = lambda _: {'kind': 'hardware', 'card': 'Card2'}
        self.assertEqual(self.audio.read('out', '@default')['target']['native_id'], 2)

    def test_invalid_operation_is_rejected_before_receipt_or_native_write(self):
        row = self.audio.snapshot('out')[0]
        for operation, value in (('level', True), ('level', 101), ('muted', 1), ('volume', [20, 20]), ('toggle', 'ignored')):
            with self.assertRaises(backend.Refused):
                self.audio.prepare('out', row['ref'], operation, value)
        self.assertEqual(list(Path(self.folder.name).iterdir()), [])
        self.assertEqual(self.writes[1], [])

    def test_restart_does_not_rebind_recovery_to_equal_native_metadata(self):
        row = self.audio.snapshot('out')[0]
        plan = self.audio.prepare('out', row['ref'], 'level', 37)
        result = self.audio.change('out', row['ref'], 'level', 37, plan['before'])
        self.audio.locator = 'b' * 32
        with self.assertRaises(backend.Refused):
            self.audio.restore('out', result['recovery'])
        self.assertEqual(self.states[1]['volume'], [37, 37])

    def test_failed_discovery_cannot_make_duplicate_names_unique(self):
        rows = self.audio.snapshot('out')
        self.audio.cards[1][1].inspect = lambda *_: (_ for _ in ()).throw(adapter.Failed('readback failed'))
        with self.assertRaises(backend.Refused):
            self.audio.prepare('out', 'Desk speakers', 'level', 37)
        plan = self.audio.prepare('out', rows[1]['ref'], 'level', 37)
        self.audio.change('out', rows[1]['ref'], 'level', 37, plan['before'])
        self.assertEqual(self.writes[1], [])
        self.assertEqual(self.writes[2], [37])

    def test_hotplug_during_inventory_invalidates_alias_resolution(self):
        self.available = [1]
        self.audio.snapshot('out')
        inspect = self.audio.cards[1][1].inspect
        def hotplug(*args):
            self.available = [1, 2]
            return inspect(*args)
        self.audio.cards[1][1].inspect = hotplug
        with self.assertRaises(backend.Refused):
            self.audio.read('out', 'Desk speakers')
        self.assertEqual(self.writes[1], [])

    def test_route_change_during_inspection_and_durable_intent_refuses_dispatch(self):
        row = self.audio.snapshot('out')[0]
        plan = self.audio.prepare('out', row['ref'], 'level', 37)
        native = self.audio.cards[1][1]
        inspect = native.inspect
        def changed_route(*args):
            self.audio.route = lambda _: {'kind': 'hardware', 'card': 2}
            return inspect(*args)
        native.inspect = changed_route
        with self.assertRaises(backend.Refused):
            self.audio.change('out', row['ref'], 'level', 37, plan['before'])
        native.inspect = inspect
        self.audio.route = lambda _: {'kind': 'hardware', 'card': 1}
        store = recovery.Receipt.store
        def changed_after_intent(receipt, record):
            store(receipt, record)
            if record['native']['dispatching']:
                self.audio.route = lambda _: {'kind': 'hardware', 'card': 2}
        with patch.object(recovery.Receipt, 'store', changed_after_intent), self.assertRaises(recovery.Outcome) as result:
            self.audio.change('out', row['ref'], 'level', 37, plan['before'])
        self.assertEqual(result.exception.status, 'failed')
        self.assertEqual(self.writes[1], [])


class SessionContracts(unittest.TestCase):
    open = BackendContracts.open

    def setUp(self):
        BackendContracts.setUp(self)
        self.executor = session.Executor(self.audio)
        self.timer = patch.object(session.signal, 'setitimer').start()
        self.addCleanup(patch.stopall)

    def call(self, action, target=None, value=None, cancelled=lambda: False):
        return self.executor.dispatch({'action': action, 'direction': 'out', 'target': target, 'value': value}, cancelled)

    def test_complete_request_validation_precedes_discovery_and_mutation(self):
        for request in ({}, {'action': 'run', 'direction': 'out', 'target': None, 'value': None},
                        {'action': 'list', 'direction': 'out', 'target': None, 'value': None, 'command': 'ignored'},
                        {'action': 'change', 'direction': 'out', 'target': '@default', 'value': {'operation': 'level', 'value': 30}}):
            self.assertEqual(self.executor.dispatch(request, lambda: False)['status'], 'failed')
        self.assertEqual(self.audio.cards, {})
        self.assertEqual(list(Path(self.folder.name).iterdir()), [])

    def test_ping_does_not_load_native_audio_or_start_a_server(self):
        self.assertEqual(self.call('ping'), {'alive': True})
        self.assertEqual(self.audio.cards, {})

    def test_closed_client_or_owner_cannot_dispatch_native_changes(self):
        self.assertEqual(self.call('list', cancelled=lambda: True)['status'], 'cancelled')
        self.executor.lifetime.disconnected()
        self.assertEqual(self.call('list')['status'], 'cancelled')
        self.assertEqual(self.audio.cards, {})

    def test_shared_session_keeps_exact_preparation_and_guarded_undo(self):
        row = self.call('list')[1]
        plan = self.call('prepare', row['ref'], {'operation': 'level', 'value': 42})
        result = self.call('change', row['ref'], {'operation': 'level', 'value': 42, 'before': plan['before']})
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.writes[1], [])
        self.assertEqual(self.writes[2], [42])
        self.assertEqual(self.call('restore', result['recovery'])['status'], 'succeeded')
        self.assertEqual(self.states[2]['volume'], [10, 20])
        self.assertEqual(self.timer.call_args.args, (session.signal.ITIMER_REAL, 0))

    def test_stalled_native_cleanup_has_an_owned_hard_deadline(self):
        program = ('import signal,sys,time; from types import SimpleNamespace; '
                   'sys.path.insert(0,sys.argv[1]); from sound_session import Observation; '
                   'signal.signal(signal.SIGALRM,signal.SIG_DFL); '
                   'Observation(SimpleNamespace(locator="a"*32,close=lambda:time.sleep(30))).close()')
        result = subprocess.run([sys.executable, '-I', '-c', program, str(Path(__file__).resolve().parents[1] / 'lib')],
                                capture_output=True, timeout=5)
        self.assertEqual(result.returncode, -signal.SIGALRM, result.stderr.decode())


if __name__ == '__main__':
    unittest.main()
