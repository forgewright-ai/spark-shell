#!/usr/bin/env python3
"""ALSA lifetime guards without opening any system audio device."""
from contextlib import contextmanager
import ctypes as C
import ctypes.util
import errno
import importlib.util
import json
import os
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


if __name__ == '__main__':
    unittest.main()
