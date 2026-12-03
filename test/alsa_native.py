#!/usr/bin/env python3
"""ALSA control lifecycle on an owned snd-dummy card in a disposable QEMU VM.

Run as root with --disposable-vm. Never run this fixture on the reference host.
It refuses an existing snd_dummy module, loads its own card, and removes it.
"""
import argparse
import ctypes as C
import errno
from pathlib import Path
import os
import signal
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import sound_alsa as adapter


def refused(operation):
    try:
        operation()
    except (adapter.Failed, OSError):
        return
    raise AssertionError('a stale or externally changed native control was accepted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-vm', action='store_true', required=True)
    parser.parse_args()
    if (os.geteuid() != 0 or sys.flags.optimize or sys.platform != 'linux'
            or 'Standard PC' not in Path('/sys/class/dmi/id/product_name').read_text()
            or Path('/sys/module/snd_dummy').exists() or Path('/sys/class/sound/card28').exists()):
        raise RuntimeError('this fixture requires an unused disposable QEMU VM')
    def deadline(*_):
        raise TimeoutError('the native ALSA fixture exceeded its deadline')
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(60)
    attempted, cards, unbind = False, [], None
    name = 'Spark' + uuid.uuid4().hex[:10]
    try:
        attempted = True
        subprocess.run(['modprobe', 'snd_dummy', 'index=28', 'id=' + name, 'enable=1',
                        'pcm_devs=1', 'pcm_substreams=1'], check=True, timeout=10)
        native = adapter.Library()
        first = adapter.Card(native, 28)
        cards.append(first)
        other = adapter.Card(native, 28)
        cards.append(other)
        assert first.check()['id'] == name
        original = first.identity
        exercised = 0
        for control in first.controls():
            if control['id']['name'] not in ('Master Volume', 'Mic Capture Switch'):
                continue
            before = first.read(control)
            refused(lambda: other.read(control))  # equal metadata cannot renew an observation
            wanted = ([1] * len(before) if control['type'] == 1 else
                      [control['min'] + (control['max'] - control['min']) // 3] * len(before))
            first.write(control, before, wanted)
            assert first.read(control) == wanted
            # A second editor's value is preserved when the first still holds
            # an earlier expected state. Restore using the observed value.
            external = [0] * len(before) if control['type'] == 1 else [control['max']] * len(before)
            other.write(other.info(control['id']), wanted, external)
            refused(lambda: first.write(control, wanted, before))
            assert first.read(control) == external
            first.write(control, external, before)
            assert first.read(control) == before
            exercised += 1
        assert exercised == 2
        print('PASS: exact native volume/switch write, readback, recovery and external-edit refusal', flush=True)

        lib = native.lib
        lib.snd_ctl_elem_add_integer.argtypes = [C.c_void_p, C.c_void_p, C.c_uint, C.c_long, C.c_long, C.c_long]
        lib.snd_ctl_elem_add_integer.restype = C.c_int
        lib.snd_ctl_elem_remove.argtypes, lib.snd_ctl_elem_remove.restype = [C.c_void_p, C.c_void_p], C.c_int
        identity = {'numid': 0, 'interface': 2, 'device': 0, 'subdevice': 0,
                    'index': 0, 'name': 'Spark Fixture Volume'}
        with native.element(identity) as element:
            adapter.checked(lib.snd_ctl_elem_add_integer(first.handle, element, 2, 0, 100, 1))
            old = next(c for c in first.controls() if c['id']['name'] == identity['name'])
            with native.element(old['id']) as held:
                # User controls start locked to their creator's open handle.
                assert native.elem_lock(other.handle, held) == -errno.EBUSY
                assert lib.snd_ctl_elem_remove(other.handle, held) == -errno.EBUSY
                refused(lambda: other.write(old, [0, 0], [25, 25]))
                adapter.checked(native.elem_unlock(first.handle, held))
            before = first.read(old)
            first.write(old, before, [44, 33])
            with native.element(old['id']) as held:
                adapter.checked(lib.snd_ctl_elem_remove(other.handle, held))
            adapter.checked(lib.snd_ctl_elem_add_integer(other.handle, element, 2, 0, 100, 1))
            replacement = next(c for c in other.controls() if c['id']['name'] == identity['name'])
            assert replacement['id']['numid'] != old['id']['numid']
            with native.element(replacement['id']) as held:
                adapter.checked(native.elem_unlock(other.handle, held))
            replacement_before = other.read(replacement)
            refused(lambda: first.write(old, [44, 33], [10, 10]))
            assert other.read(replacement) == replacement_before
        print('PASS: other-handle authorization and stale element refusal after identical replacement', flush=True)

        driver = Path('/sys/bus/platform/drivers/snd_dummy')
        devices = [p.name for p in driver.iterdir() if p.is_symlink() and p.name != 'module']
        assert len(devices) == 1
        unbind = subprocess.Popen(['sh', '-c', 'printf %s "$1" > "$2"', 'alsa-fixture', devices[0], str(driver / 'unbind')])
        end = time.monotonic() + 5
        while Path('/sys/class/sound/card28').exists() and time.monotonic() < end:
            time.sleep(.01)
        assert not Path('/sys/class/sound/card28').exists()
        refused(lambda: other.write(replacement, replacement_before, [10, 10]))
        for card in cards:
            card.close()
        cards.clear()
        unbind.wait(timeout=5)
        assert unbind.returncode == 0
        unbind = None
        (driver / 'bind').write_text(devices[0])
        with adapter.Card(native, 28) as current:
            assert current.identity != original
            assert all(current.identity[key] != original[key] for key in ('card', 'control'))
            refused(lambda: first.check())
        print('PASS: disappearing card, disconnected handle and reused card-number lifetime', flush=True)
    finally:
        signal.alarm(0)
        for card in cards:
            card.close()
        if unbind is not None:
            try:
                unbind.wait(timeout=5)
            except subprocess.TimeoutExpired:
                unbind.kill()
                unbind.wait(timeout=5)
        if attempted and Path('/sys/module/snd_dummy').exists():
            # Loading can succeed before modprobe's reply is lost. Native,
            # read-only module parameters prove this run's unique ownership
            # even while unbind temporarily removes the card itself.
            # A rebind can briefly start the guest's native udev/ALSA probe.
            # Wait for that owned fixture card to be released; never force unload.
            end = time.monotonic() + 5
            while True:
                if Path('/sys/module/snd_dummy/parameters/id').read_text().strip().split(',')[0] != name:
                    raise RuntimeError('the dummy module belongs to another run; it is preserved')
                removed = subprocess.run(['modprobe', '-r', 'snd_dummy'], capture_output=True, timeout=2)
                if removed.returncode == 0:
                    break
                if time.monotonic() >= end:
                    raise RuntimeError('the owned dummy module could not be removed')
                time.sleep(.05)
            assert not Path('/sys/module/snd_dummy').exists()
            assert not Path('/sys/class/sound/card28').exists()
            print('PASS: owned dummy module and card removed', flush=True)


if __name__ == '__main__':
    main()
