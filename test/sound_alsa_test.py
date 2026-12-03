#!/usr/bin/env python3
"""ALSA lifetime guards without opening any system audio device."""
from contextlib import contextmanager
import errno
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('sound_alsa', Path(__file__).resolve().parents[1] / 'lib/sound_alsa.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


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
