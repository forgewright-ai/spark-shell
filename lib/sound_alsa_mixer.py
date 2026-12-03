"""ALSA's simple mixer over one observed hardware control handle.

The native class determines which raw controls form each simple element.
Public ADD/INFO callbacks record that association; no driver-name heuristics
or private ALSA structures are used. Card remains the sole event reader.
"""
from contextlib import contextmanager
import ctypes as C
import errno
import signal

from sound_alsa import Failed, checked, string


class Unavailable(Failed):
    """Successful native enumeration found no conventional mixer for a direction."""


Pointer, Integer, Unsigned = C.c_void_p, C.c_int, C.c_uint
ClassEvent = C.CFUNCTYPE(Integer, Pointer, Unsigned, Pointer, Pointer)
MixerEvent = C.CFUNCTYPE(Integer, Pointer, Unsigned, Pointer)
ElementEvent = C.CFUNCTYPE(Integer, Pointer, Unsigned)
REMOVE, ADD, INFO = 0xffffffff, 4, 2


def declare(library):
    signatures = {
        'snd_hctl_open_ctl': (Integer, [C.POINTER(Pointer), Pointer]),
        'snd_hctl_ctl': (Pointer, [Pointer]),
        'snd_hctl_close': (Integer, [Pointer]),
        'snd_hctl_elem_get_numid': (Unsigned, [Pointer]),
        'snd_mixer_open': (Integer, [C.POINTER(Pointer), Integer]),
        'snd_mixer_close': (Integer, [Pointer]),
        'snd_mixer_attach_hctl': (Integer, [Pointer, Pointer]),
        'snd_mixer_selem_register': (Integer, [Pointer, Pointer, C.POINTER(Pointer)]),
        'snd_mixer_class_get_event': (Pointer, [Pointer]),
        'snd_mixer_class_set_event': (Integer, [Pointer, ClassEvent]),
        'snd_mixer_set_callback': (None, [Pointer, MixerEvent]),
        'snd_mixer_elem_set_callback': (None, [Pointer, ElementEvent]),
        'snd_mixer_load': (Integer, [Pointer]),
        'snd_mixer_free': (None, [Pointer]),
        'snd_mixer_first_elem': (Pointer, [Pointer]),
        'snd_mixer_elem_next': (Pointer, [Pointer]),
        'snd_mixer_selem_get_name': (C.c_char_p, [Pointer]),
        'snd_mixer_selem_get_index': (Unsigned, [Pointer]),
        'snd_mixer_selem_is_active': (Integer, [Pointer]),
    }
    for direction in ('playback', 'capture'):
        prefix = 'snd_mixer_selem_'
        for field in ('channel', 'volume', 'switch', 'volume_joined', 'switch_joined'):
            signatures[prefix + 'has_' + direction + '_' + field] = (
                Integer, [Pointer, Integer] if field == 'channel' else [Pointer])
        signatures[prefix + 'get_' + direction + '_volume_range'] = (
            Integer, [Pointer, C.POINTER(C.c_long), C.POINTER(C.c_long)])
        for field, value in (('volume', C.c_long), ('switch', Integer)):
            signatures[prefix + 'get_' + direction + '_' + field] = (
                Integer, [Pointer, Integer, C.POINTER(value)])
            signatures[prefix + 'set_' + direction + '_' + field] = (
                Integer, [Pointer, Integer, value])
            signatures[prefix + 'set_' + direction + '_' + field + '_all'] = (
                Integer, [Pointer, value])
    for name, (result, arguments) in signatures.items():
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments


class Mixer:
    def __init__(self, card):
        self.card, self.native = card, card.library.lib
        self.handle, self.hctl = Pointer(), Pointer()
        self.owner = 'card'
        self.current, self.mapping, self.elements = None, {}, {}
        self.callback_failed = False
        self.callbacks = []
        declare(self.native)
        try:
            checked(self.native.snd_mixer_open(C.byref(self.handle), 0))
            checked(self.native.snd_hctl_open_ctl(C.byref(self.hctl), card.handle))
            self.owner = 'hctl'
            card.release = self.release
            if self.native.snd_hctl_ctl(self.hctl) != card.handle.value:
                raise Failed('the ALSA mixer did not retain the selected control')
            # This nonblocking call consumes HCTL on success and failure.
            # Defer Python signal delivery across the ownership handoff,
            # including the interval immediately before native dispatch.
            blocked = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGALRM})
            try:
                self.owner = 'mixer'
                result = self.native.snd_mixer_attach_hctl(self.handle, self.hctl)
                self.hctl = Pointer()
                if result < 0:
                    card.handle = Pointer()
                    card.observed = False
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, blocked)
            checked(result)
            klass = Pointer()
            checked(self.native.snd_mixer_selem_register(self.handle, None, C.byref(klass)))
            original = self.native.snd_mixer_class_get_event(klass)
            if not original:
                raise Failed('the native simple mixer association is unavailable')
            self.original = ClassEvent(original)
            self.callbacks = [ClassEvent(self.class_event), MixerEvent(self.mixer_event), ElementEvent(self.element_event)]
            self.native.snd_mixer_set_callback(self.handle, self.callbacks[1])
            checked(self.native.snd_mixer_class_set_event(klass, self.callbacks[0]))
        except BaseException:
            # open_ctl initializes its output to NULL on failure. A non-null
            # output can arrive immediately before Python delivers a signal.
            if self.owner == 'card' and self.hctl:
                self.owner = 'hctl'
                card.release = self.release
            if self.owner != 'card':
                card.handle = Pointer()
                card.observed = False
            try:
                self.release(None)
            except BaseException:
                pass  # preserve the initiating failure or cancellation
            raise

    def class_event(self, klass, mask, raw, element):
        previous = self.current
        try:
            self.current = self.native.snd_hctl_elem_get_numid(raw) if mask == ADD else None
            return self.original(klass, mask, raw, element)
        except BaseException:
            self.callback_failed = True
            return -errno.EIO
        finally:
            self.current = previous

    def record(self, element):
        if self.current is None:
            return
        key = (string(self.native.snd_mixer_selem_get_name(element)),
               self.native.snd_mixer_selem_get_index(element))
        if len(self.mapping) >= 4096 and key not in self.mapping:
            raise Failed('the ALSA mixer association exceeds its limit')
        self.mapping.setdefault(key, set()).add(self.current)
        self.elements[key] = element

    def mixer_event(self, _, mask, element):
        try:
            if mask != REMOVE and mask & ADD:
                self.record(element)
                self.native.snd_mixer_elem_set_callback(element, self.callbacks[2])
            return 0
        except BaseException:
            self.callback_failed = True
            return -errno.EIO

    def element_event(self, element, mask):
        try:
            if mask != REMOVE and mask & INFO:
                self.record(element)
            return 0
        except BaseException:
            self.callback_failed = True
            return -errno.EIO

    def reload(self):
        controls = {c['id']['numid']: c for c in self.card.controls()}
        revision = self.card.revision
        self.native.snd_mixer_free(self.handle)
        self.mapping.clear()
        self.elements.clear()
        checked(self.native.snd_mixer_load(self.handle))
        self.card.check()
        self.card.events()
        if self.callback_failed or revision != self.card.revision:
            raise Failed('the native mixer changed during discovery; refresh it')
        # Every offered element must have an observed native association.
        found, element = set(), self.native.snd_mixer_first_elem(self.handle)
        while element:
            key = (string(self.native.snd_mixer_selem_get_name(element)), self.native.snd_mixer_selem_get_index(element))
            if key in found or len(found) >= 4096 or self.elements.get(key) != element or not self.mapping.get(key):
                raise Failed('the native mixer association is incomplete')
            found.add(key)
            if not self.mapping[key].issubset(controls):
                raise Failed('the native mixer contains an unobserved control')
            element = self.native.snd_mixer_elem_next(element)
        if found != set(self.mapping):
            raise Failed('the native mixer association changed')
        return controls

    def describe(self, key, controls, direction):
        native_direction = {'out': 'playback', 'mic': 'capture'}.get(direction)
        if native_direction is None:
            raise Failed('choose output or microphone audio')
        element = self.elements[key]
        def has(field, *args):
            return bool(getattr(self.native, 'snd_mixer_selem_has_' + native_direction + '_' + field)(element, *args))
        channels = [n for n in range(32) if has('channel', n)]
        result = {'name': key[0], 'index': key[1], 'direction': direction,
                  'controls': [controls[n] for n in sorted(self.mapping[key])],
                  'active': bool(self.native.snd_mixer_selem_is_active(element)),
                  'channels': channels, 'volume': has('volume'), 'switch': has('switch'),
                  'volume_joined': has('volume_joined'), 'switch_joined': has('switch_joined')}
        if result['volume']:
            low, high = C.c_long(), C.c_long()
            checked(getattr(self.native, 'snd_mixer_selem_get_' + native_direction + '_volume_range')(element, C.byref(low), C.byref(high)))
            if high.value <= low.value:
                raise Failed('the native mixer volume range is unavailable')
            result['range'] = [low.value, high.value]
        return result

    def inspect(self, direction, key=None):
        controls = self.reload()
        if key is None:
            names = ('Master', 'PCM', 'Speaker', 'Headphone') if direction == 'out' else ('Capture', 'Mic')
            key = next(((name, 0) for name in names if (name, 0) in self.mapping), None)
            if key is None:
                raise Unavailable('this card has no supported native mixer for that direction')
        if key not in self.mapping:
            raise Failed('the selected native ALSA mixer is unavailable')
        group = self.describe(key, controls, direction)
        before = [self.card.read(c) for c in group['controls']]
        controls = self.reload()
        if key not in self.mapping or self.describe(key, controls, direction) != group:
            raise Failed('the selected native mixer changed during inspection')
        element, native_direction = self.elements[key], 'playback' if direction == 'out' else 'capture'
        state = {'group': group, 'raw': before, 'volume': [], 'switch': []}
        for field, value_type in (('volume', C.c_long), ('switch', Integer)):
            if not group[field]:
                continue
            getter = getattr(self.native, 'snd_mixer_selem_get_' + native_direction + '_' + field)
            for channel in group['channels']:
                value = value_type()
                checked(getter(element, channel, C.byref(value)))
                state[field].append(value.value)
        if [self.card.read(c) for c in group['controls']] != before:
            raise Failed('the ALSA mixer values changed during inspection')
        return state

    @contextmanager
    def locked(self, group):
        locked, failed = [], False
        try:
            for control in group['controls']:
                self.card.check()
                if self.card.info(control['id']) != control:
                    raise Failed('the selected ALSA mixer changed before locking')
                if not control['writable'] or control['inactive']:
                    raise Failed('the selected native mixer cannot be changed')
                locked.append(control)
                # A post-grant interruption still attempts unlock. Native
                # ownership prevents releasing another handle's lock.
                with self.card.library.element(control['id']) as identity:
                    checked(self.card.library.elem_lock(self.card.handle, identity))
            yield
        except BaseException:
            failed = True
            raise
        finally:
            cleanup_failed = False
            for control in reversed(locked):
                try:
                    with self.card.library.element(control['id']) as identity:
                        checked(self.card.library.elem_unlock(self.card.handle, identity))
                except BaseException:
                    cleanup_failed = True
            if cleanup_failed and not failed:
                raise Failed('the native ALSA mixer lock release could not be confirmed')

    def change(self, before, field, values, check=lambda: None,
               before_write=lambda: None, verified=lambda state, complete: None, on_dispatch=lambda: None):
        group = before['group']
        if field not in ('volume', 'switch') or not group[field] or not group['active'] or not group['channels']:
            raise Failed('the native mixer does not support that operation')
        low, high = group['range'] if field == 'volume' else (0, 1)
        if (not isinstance(values, list) or len(values) != len(group['channels'])
                or any(type(v) is not int or not low <= v <= high for v in values)
                or group[field + '_joined'] and len(set(values)) != 1):
            raise Failed('the native mixer values are invalid')
        key, direction = (group['name'], group['index']), group['direction']
        with self.locked(group):
            check()
            if self.inspect(direction, key) != before:
                raise Failed('the ALSA mixer changed before apply; preserve its current values')
            if before[field] == values:
                verified(before, True)
                return before
            native_direction = 'playback' if direction == 'out' else 'capture'
            prefix = 'snd_mixer_selem_set_' + native_direction + '_' + field
            expected = before
            writes = [(prefix + '_all', [values[0]])] if len(set(values)) == 1 else [
                (prefix, [channel, value]) for channel, value in zip(group['channels'], values)]
            for function, arguments in writes:
                check()
                self.card.events()
                if any(self.card.info(c['id']) != c for c in group['controls']):
                    raise Failed('the native mixer changed during apply')
                before_write()
                check()  # durable intent can consume the remaining deadline
                if self.inspect(direction, key) != expected:
                    raise Failed('the ALSA mixer changed while recording intent')
                check()
                on_dispatch()
                checked(getattr(self.native, function)(self.elements[key], *arguments))
                # Cancellation is not suppressed to obtain a favorable result.
                # A lost readback leaves dispatch intent without an after-state.
                check()
                after = self.inspect(direction, key)
                check()
                if after['group'] != group:
                    raise Failed('the native mixer changed during verification')
                verified(after, False)
                expected = after
            check()
            after = self.inspect(direction, key)
            check()
            if after != expected:
                raise Failed('the native mixer changed before completion')
            if after['group'] != group or after[field] != values:
                raise Failed('the native ALSA mixer did not confirm the requested values')
            verified(after, True)
            return after

    def restore(self, current, original, applied, owned, check=lambda: None,
                before_write=lambda: None, verified=lambda state, complete: None, on_dispatch=lambda: None):
        """Undo only verified raw changes, preserving other native values.

        `owned` is recorded during apply and never widened by recovery. Raw
        writes avoid replaying simple setters that also rewrite shared enums.
        """
        group = current['group']
        if original['group'] != group or applied['group'] != group:
            raise Failed('the ALSA recovery target changed')
        controls = group['controls']
        if (not isinstance(owned, list) or any(type(n) is not int or not 0 <= n < len(controls) for n in owned)
                or owned != sorted(set(owned))):
            raise Failed('the ALSA recovery ownership is invalid')
        for offset in owned:
            self.card.validate_values(controls[offset], original['raw'][offset])
            if current['raw'][offset] != applied['raw'][offset]:
                raise Failed('the changed ALSA control was edited again; preserve it')
        key, direction = (group['name'], group['index']), group['direction']
        with self.locked(group):
            check()
            if self.inspect(direction, key) != current:
                raise Failed('the ALSA mixer changed before recovery')
            after = current
            expected = {n: list(applied['raw'][n]) for n in owned}
            for offset in owned:
                check()
                wanted = original['raw'][offset]
                if after['raw'][offset] == wanted:
                    continue
                before_write()
                check()
                observed = self.inspect(direction, key)
                if observed['group'] != group or any(observed['raw'][n] != expected[n] for n in owned):
                    raise Failed('the changed ALSA controls were edited before recovery')
                check()
                self.card.write_locked(controls[offset], expected[offset], wanted, check, on_dispatch)
                expected[offset] = list(wanted)
                check()
                after = self.inspect(direction, key)
                check()
                if after['group'] != group or any(after['raw'][n] != expected[n] for n in owned):
                    raise Failed('native ALSA recovery could not be confirmed')
                verified(after, False)
            check()
            after = self.inspect(direction, key)
            check()
            if after['group'] != group or any(after['raw'][n] != original['raw'][n] for n in owned):
                raise Failed('native ALSA recovery changed before completion')
            verified(after, True)
            return after

    def release(self, _):
        # Card.close invokes this once. Keep all Python callback objects alive
        # until native teardown has finished emitting removal notifications.
        handle, hctl, owner = self.handle, self.hctl, self.owner
        self.handle, self.hctl, self.owner = Pointer(), Pointer(), 'closed'
        failed = False
        try:
            if handle:
                self.native.snd_mixer_close(handle)
        except BaseException:
            failed = True
            raise
        finally:
            if owner == 'hctl' and hctl:
                try:
                    self.native.snd_hctl_close(hctl)
                except BaseException:
                    if not failed:
                        raise
