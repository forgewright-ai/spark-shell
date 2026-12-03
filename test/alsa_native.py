#!/usr/bin/env python3
"""ALSA control lifecycle on an owned snd-dummy card in a disposable QEMU VM.

Run as root with --disposable-vm. Never run this fixture on the reference host.
It refuses an existing snd_dummy module, loads its own card, and removes it.
"""
import argparse
import ctypes as C
import errno
import json
from pathlib import Path
import os
import signal
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import sound_alsa as adapter
from sound_alsa_mixer import Mixer
from sound_alsa_recovery import Receipt
from wifi_session import request


def refused(operation):
    try:
        operation()
    except (adapter.Failed, OSError):
        return
    raise AssertionError('a stale or externally changed native control was accepted')


def mixer_checks(first, other):
    """Native simple groups, including an enumeration shared by two inputs."""
    native, lib = first.library, first.library.lib
    lib.snd_ctl_elem_add_boolean.argtypes = [C.c_void_p, C.c_void_p, C.c_uint]
    lib.snd_ctl_elem_add_boolean.restype = C.c_int
    lib.snd_ctl_elem_add_enumerated.argtypes = [C.c_void_p, C.c_void_p, C.c_uint, C.c_uint, C.POINTER(C.c_char_p)]
    lib.snd_ctl_elem_add_enumerated.restype = C.c_int
    names = [('Spark Mix Playback Volume', 2), ('Spark Mix Playback Switch', 1),
             ('Spark Mic Capture Volume', 2), ('Spark Mic Capture Switch', 1),
             ('Spark Line Capture Volume', 2), ('Spark Line Capture Switch', 1), ('Capture Source', 3)]
    ids = {}
    for name, kind in names:
        assert all(c['id']['name'] != name for c in first.controls())
        identity = {'numid': 0, 'interface': 2, 'device': 0, 'subdevice': 0, 'index': 0, 'name': name}
        with native.element(identity) as element:
            if kind == 2:
                adapter.checked(lib.snd_ctl_elem_add_integer(other.handle, element, 2, 0, 100, 1))
            elif kind == 1:
                adapter.checked(lib.snd_ctl_elem_add_boolean(other.handle, element, 2))
            else:
                items = (C.c_char_p * 2)(b'Spark Mic', b'Spark Line')
                adapter.checked(lib.snd_ctl_elem_add_enumerated(other.handle, element, 2, 2, items))
        control = next(c for c in other.controls() if c['id']['name'] == name)
        ids[name] = control['id']['numid']
        with native.element(control['id']) as element:
            adapter.checked(native.elem_unlock(other.handle, element))
    mixer = Mixer(first)
    for key, expected in ((('Spark Mix', 0), names[:2]), (('Spark Mic', 0), names[2:4] + names[-1:]),
                          (('Spark Line', 0), names[4:6] + names[-1:])):
        state = mixer.inspect('out' if key[0] == 'Spark Mix' else 'mic', key)
        assert {c['id']['numid'] for c in state['group']['controls']} == {ids[n] for n, _ in expected}
    before = mixer.inspect('out', ('Spark Mix', 0))
    after = mixer.change(before, 'volume', [37, 73])
    assert after['volume'] == [37, 73] and after['switch'] == before['switch']
    with tempfile.TemporaryDirectory(prefix='spark-alsa-native-') as folder:
        config = Path(folder) / 'alsa.conf'
        config.write_text('ctl.selected { type hw card 28 }\n')
        env = dict(os.environ, ALSA_CONFIG_PATH=str(config))
        result = subprocess.run(['amixer', '-D', 'selected', 'sget', 'Spark Mix'], env=env,
                                capture_output=True, text=True, check=True, timeout=3)
        assert '[37%]' in result.stdout and '[73%]' in result.stdout
    volume = next(c for c in other.controls() if c['id']['numid'] == ids['Spark Mix Playback Volume'])
    with native.element(volume['id']) as element:
        adapter.checked(native.elem_lock(other.handle, element))
        try:
            refused(lambda: mixer.change(after, 'volume', [10, 10]))
        finally:
            adapter.checked(native.elem_unlock(other.handle, element))
    other.write(volume, [37, 73], [55, 66])
    refused(lambda: mixer.change(after, 'volume', [10, 10]))
    assert first.read(first.info(volume['id'])) == [55, 66]

    # The second native channel write is cancelled. The first is observable;
    # no success or automatic rollback is inferred for this partial operation.
    before = mixer.inspect('out', ('Spark Mix', 0))
    checkpoints = []
    def interrupted():
        if checkpoints:
            raise TimeoutError('fixture cancellation between native writes')
    try:
        mixer.change(before, 'volume', [17, 29], interrupted,
                     verified=lambda state, complete: checkpoints.append((state, complete)))
    except TimeoutError:
        pass
    else:
        raise AssertionError('the cancellation was ignored')
    partial = mixer.inspect('out', ('Spark Mix', 0))
    assert partial['volume'] == [17, 66]
    assert checkpoints == [(partial, False)]
    owned = [n for n, (a, b) in enumerate(zip(before['raw'], partial['raw'])) if a != b]
    switch = next(c for c in other.controls() if c['id']['numid'] == ids['Spark Mix Playback Switch'])
    other.write(switch, other.read(switch), [1, 1])
    current = mixer.inspect('out', ('Spark Mix', 0))
    after = mixer.restore(current, before, partial, owned)
    assert after['volume'] == before['volume'] and after['switch'] == [1, 1]
    assert other.read(switch) == [1, 1]  # unrelated external mute survived raw undo
    refused(lambda: mixer.restore(after, before, partial, owned))

    source = next(c for c in other.controls() if c['id']['numid'] == ids['Capture Source'])
    other.write(source, other.read(source), [1, 1])
    line = mixer.inspect('mic', ('Spark Line', 0))
    mic = mixer.inspect('mic', ('Spark Mic', 0))
    active = mixer.change(mic, 'switch', [1, 1])
    assert active['switch'] == [1, 1] and first.read(first.info(source['id'])) == [0, 0]
    refused(lambda: mixer.change(line, 'switch', [1, 1]))
    assert first.read(first.info(source['id'])) == [0, 0]

    # Recover a shared-source selection without replaying a semantic switch.
    # An external edit to this group's unchanged volume is preserved too.
    mic_volume = next(c for c in other.controls() if c['id']['numid'] == ids['Spark Mic Capture Volume'])
    other.write(mic_volume, other.read(mic_volume), [44, 55])
    current = mixer.inspect('mic', ('Spark Mic', 0))
    owned = [n for n, (a, b) in enumerate(zip(mic['raw'], active['raw'])) if a != b]
    assert len(owned) == 2
    checkpoints = []
    try:
        mixer.restore(current, mic, active, owned, interrupted,
                      verified=lambda state, complete: checkpoints.append((state, complete)))
    except TimeoutError:
        pass
    else:
        raise AssertionError('the restore cancellation was ignored')
    partial = mixer.inspect('mic', ('Spark Mic', 0))
    assert checkpoints == [(partial, False)]
    restored = mixer.restore(partial, mic, partial, owned)
    assert restored['volume'] == [44, 55] and other.read(source) == [1, 1]
    for n in owned:
        assert restored['raw'][n] == mic['raw'][n]
    assert other.read(mic_volume) == [44, 55]
    print('PASS: verified checkpoints and interrupted raw recovery preserve unrelated controls and shared sources', flush=True)

    with tempfile.TemporaryDirectory(prefix='spark-alsa-recovery-') as folder:
        receipt = Receipt(folder)
        target = {'backend': 'alsa', 'card': first.identity, 'observer': first.epoch}
        before = mixer.inspect('mic', ('Spark Mic', 0))
        receipt.apply(mixer, target, before, 'volume', [77, 78])
        persisted = Receipt(folder, receipt.token)
        assert persisted.record['status'] == 'succeeded'
        assert len(persisted.record['native']['owned']) == 1
        mic_switch = next(c for c in other.controls() if c['id']['numid'] == ids['Spark Mic Capture Switch'])
        other.write(mic_switch, other.read(mic_switch), [1, 1])
        persisted.restore(mixer, target, mixer.inspect('mic', ('Spark Mic', 0)))
        assert other.read(mic_volume) == [44, 55] and other.read(mic_switch) == [1, 1]
        assert other.read(source) == [1, 1]
        consumed = Receipt(folder, receipt.token)
        assert consumed.record['native']['phase'] == 'restored'
        consumed.restore(mixer, target, mixer.inspect('mic', ('Spark Mic', 0)))
        assert other.read(mic_volume) == [44, 55] and other.read(mic_switch) == [1, 1]
    print('PASS: durable native receipt, external-edit preservation and consumed recovery replay', flush=True)

    # Native INFO/ADD/REMOVE observation survives repeated mixer reloads.
    before = mixer.inspect('out', ('Spark Mix', 0))
    old = next(c for c in before['group']['controls'] if c['id']['numid'] == ids['Spark Mix Playback Switch'])
    with native.element(old['id']) as element:
        adapter.checked(lib.snd_ctl_elem_remove(other.handle, element))
        native.elem_id_set_numid(element, 0)
        adapter.checked(lib.snd_ctl_elem_add_boolean(other.handle, element, 2))
    replacement = next(c for c in other.controls() if c['id']['name'] == old['id']['name'])
    with native.element(replacement['id']) as element:
        adapter.checked(native.elem_unlock(other.handle, element))
    replacement_before = other.read(replacement)
    refused(lambda: mixer.change(before, 'switch', [1, 1]))
    assert other.read(replacement) == replacement_before
    print('PASS: native mixer mapping, balance, shared capture source, locks, partial writes and replacement', flush=True)


def session_checks():
    """Real private transport and retained native handles across CLI calls."""
    with tempfile.TemporaryDirectory(prefix='spark-alsa-session-') as folder:
        root = Path(folder)
        config = root / 'alsa.conf'
        config.write_text('ctl.default {type hw card 28}\npcm.default {type hw card 28}\n')
        environment = {**os.environ, 'ALSA_CONFIG_PATH': str(config)}
        program = Path(__file__).resolve().parents[1] / 'lib/sound_session.py'
        def start():
            (root / 'audio.session').unlink(missing_ok=True)
            child = subprocess.Popen([sys.executable, '-I', str(program), 'serve', folder, folder, str(os.getpid())],
                env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                until = time.monotonic() + 5
                while not (root / 'audio.session').exists() and child.poll() is None and time.monotonic() < until:
                    time.sleep(.02)
                assert child.poll() is None and (root / 'audio.session').exists()
                return child, (root / 'audio.session').read_text().strip()
            except BaseException:
                child.terminate()
                child.wait(timeout=5)
                raise
        def call(locator, action, target=None, settings=None):
            return request(locator, {'action': action, 'direction': 'out', 'target': target, 'value': settings}, 'audio')
        child, locator = start()
        try:
            assert call(locator, 'ping') == {'alive': True}
            rows = call(locator, 'list')
            selected = next(row for row in rows if row['default'])
            reference = selected['ref']
            before = call(locator, 'read', reference)
            plan = call(locator, 'prepare', reference, {'operation': 'level', 'value': 42})
            changed = call(locator, 'change', reference, {'operation': 'level', 'value': 42, 'before': plan['before']})
            assert changed['status'] == 'succeeded', changed
            assert changed['state']['level'] == 42
            assert call(locator, 'read', reference)['state']['level'] == 42
            restored = call(locator, 'restore', changed['recovery'])
            assert restored['status'] == 'succeeded' and restored['state'] == before['state'], restored
            client = subprocess.run([sys.executable, '-I', str(program), 'call', 'read', 'out', reference],
                env={**environment, 'SPARK_SHELL_AUDIO_SESSION': locator}, capture_output=True, text=True, timeout=5, check=True)
            assert json.loads(client.stdout)['target'] == before['target']
        finally:
            child.terminate()
            child.wait(timeout=5)
        assert call(locator, 'ping')['status'] == 'unconfirmed'
        child, replacement = start()
        try:
            assert replacement != locator
            assert call(replacement, 'read', reference)['status'] == 'failed'
            assert call(replacement, 'restore', changed['recovery'])['status'] == 'failed'
        finally:
            child.terminate()
            child.wait(timeout=5)
    print('PASS: native audio session discovery, separate CLI reads, verified change/undo and restart refusal', flush=True)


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

        session_checks()
        mixer_checks(first, other)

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
