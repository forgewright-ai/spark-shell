"""Native ALSA control handles, pinned to the card that was inspected.

Control names describe elements; nonzero native element IDs address writes.
A held hardware handle is disconnected by the kernel when its card goes away.
It never follows a replacement card that reuses the same number.
"""
from contextlib import contextmanager
import ctypes as C
import errno
import os
from pathlib import Path
import re
import stat
import struct
import sys
import uuid


class Failed(Exception):
    pass


class PollFD(C.Structure):
    _fields_ = [('fd', C.c_int), ('events', C.c_short), ('revents', C.c_short)]


def checked(result):
    if result < 0:
        raise Failed('the native ALSA control is unavailable or changed')
    return result


def string(value):
    if value is None or len(value) > 512:
        raise Failed('the native ALSA identity is incomplete')
    try:
        return value.decode('utf-8')
    except UnicodeError:
        raise Failed('the native ALSA identity cannot be represented') from None


class Library:
    def __init__(self):
        self.lib = C.CDLL('libasound.so.2')
        pointer, integer, uint = C.c_void_p, C.c_int, C.c_uint
        signatures = {
            'snd_ctl_open': (integer, [C.POINTER(pointer), C.c_char_p, integer]),
            'snd_ctl_open_lconf': (integer, [C.POINTER(pointer), C.c_char_p, integer, pointer]),
            'snd_config_top': (integer, [C.POINTER(pointer)]),
            'snd_config_load': (integer, [pointer, pointer]),
            'snd_config_delete': (integer, [pointer]),
            'snd_input_buffer_open': (integer, [C.POINTER(pointer), C.c_char_p, C.c_ssize_t]),
            'snd_input_close': (integer, [pointer]),
            'snd_ctl_close': (integer, [pointer]), 'snd_ctl_type': (integer, [pointer]),
            'snd_ctl_poll_descriptors': (integer, [pointer, C.POINTER(PollFD), uint]),
            'snd_ctl_poll_descriptors_count': (integer, [pointer]),
            'snd_ctl_elem_list': (integer, [pointer, pointer]),
            'snd_ctl_elem_list_alloc_space': (integer, [pointer, uint]),
            'snd_ctl_elem_list_free_space': (None, [pointer]),
            'snd_ctl_elem_list_get_id': (None, [pointer, uint, pointer]),
            'snd_ctl_elem_list_get_count': (uint, [pointer]),
            'snd_ctl_elem_list_get_used': (uint, [pointer]),
            'snd_ctl_elem_info': (integer, [pointer, pointer]),
            'snd_ctl_elem_read': (integer, [pointer, pointer]),
            'snd_ctl_elem_write': (integer, [pointer, pointer]),
            'snd_ctl_subscribe_events': (integer, [pointer, integer]),
            'snd_ctl_read': (integer, [pointer, pointer]),
            'snd_ctl_event_get_type': (integer, [pointer]),
            'snd_ctl_event_elem_get_mask': (uint, [pointer]),
            'snd_ctl_event_elem_get_numid': (uint, [pointer]),
            'snd_ctl_elem_lock': (integer, [pointer, pointer]),
            'snd_ctl_elem_unlock': (integer, [pointer, pointer]),
            'snd_ctl_card_info': (integer, [pointer, pointer]),
            'snd_ctl_card_info_get_card': (integer, [pointer]),
            'snd_ctl_card_info_get_id': (C.c_char_p, [pointer]),
            'snd_ctl_card_info_get_name': (C.c_char_p, [pointer]),
            'snd_ctl_card_info_get_longname': (C.c_char_p, [pointer]),
            'snd_ctl_elem_info_get_type': (integer, [pointer]),
            'snd_ctl_elem_info_get_count': (uint, [pointer]),
            'snd_ctl_elem_info_get_items': (uint, [pointer]),
            'snd_ctl_elem_info_set_item': (None, [pointer, uint]),
            'snd_ctl_elem_info_get_item_name': (C.c_char_p, [pointer]),
            'snd_ctl_elem_info_set_id': (None, [pointer, pointer]),
            'snd_ctl_elem_info_get_id': (None, [pointer, pointer]),
            'snd_ctl_elem_value_set_id': (None, [pointer, pointer]),
            'snd_ctl_elem_value_get_integer': (C.c_long, [pointer, uint]),
            'snd_ctl_elem_value_get_boolean': (integer, [pointer, uint]),
            'snd_ctl_elem_value_get_enumerated': (uint, [pointer, uint]),
            'snd_ctl_elem_value_set_integer': (None, [pointer, uint, C.c_long]),
            'snd_ctl_elem_value_set_boolean': (None, [pointer, uint, C.c_long]),
            'snd_ctl_elem_value_set_enumerated': (None, [pointer, uint, uint]),
        }
        for kind in ('card_info', 'elem_list', 'elem_id', 'elem_info', 'elem_value', 'event'):
            signatures['snd_ctl_' + kind + '_malloc'] = (integer, [C.POINTER(pointer)])
            signatures['snd_ctl_' + kind + '_free'] = (None, [pointer])
        for field in ('numid', 'interface', 'device', 'subdevice', 'index', 'name'):
            value = C.c_char_p if field == 'name' else (integer if field == 'interface' else uint)
            signatures['snd_ctl_elem_id_get_' + field] = (value, [pointer])
            signatures['snd_ctl_elem_id_set_' + field] = (None, [pointer, value])
        for field in ('readable', 'writable', 'inactive', 'user', 'volatile'):
            signatures['snd_ctl_elem_info_is_' + field] = (integer, [pointer])
        for field in ('min', 'max', 'step'):
            signatures['snd_ctl_elem_info_get_' + field] = (C.c_long, [pointer])
        for name, (result, arguments) in signatures.items():
            function = getattr(self.lib, name)
            function.restype, function.argtypes = result, arguments

    def __getattr__(self, name):
        return getattr(self.lib, 'snd_ctl_' + name)

    def hardware(self, handle, index):
        # Opening a name through the user's plugin definitions can start a
        # server or redirect to another card. The selected numeric hardware
        # control has a minimal private definition; native defaults are read
        # separately and never used as mutation addresses.
        config, source = C.c_void_p(), C.c_void_p()
        data = ('ctl.selected { type hw card ' + str(index) + ' }\n').encode('ascii')
        try:
            checked(self.lib.snd_config_top(C.byref(config)))
            checked(self.lib.snd_input_buffer_open(C.byref(source), data, len(data)))
            checked(self.lib.snd_config_load(config, source))
            checked(self.open_lconf(handle, b'selected', 1, config))
        finally:
            if source:
                self.lib.snd_input_close(source)
            if config:
                self.lib.snd_config_delete(config)

    @contextmanager
    def allocated(self, kind):
        value = C.c_void_p()
        checked(getattr(self, kind + '_malloc')(C.byref(value)))
        if not value:
            raise Failed('the native ALSA allocation failed')
        try:
            yield value
        finally:
            getattr(self, kind + '_free')(value)

    def identity(self, value):
        result = {field: getattr(self, 'elem_id_get_' + field)(value)
                  for field in ('numid', 'interface', 'device', 'subdevice', 'index', 'name')}
        result['name'] = string(result['name'])
        if not result['numid']:
            raise Failed('a native ALSA element has no numeric identity')
        return result

    @contextmanager
    def element(self, identity):
        with self.allocated('elem_id') as value:
            for field in ('numid', 'interface', 'device', 'subdevice', 'index', 'name'):
                argument = identity[field].encode('utf-8') if field == 'name' else identity[field]
                getattr(self, 'elem_id_set_' + field)(value, argument)
            yield value


class Incarnation:
    """A real sysfs node, using kernfs's generation-aware 64-bit inode."""
    def __init__(self, path):
        self.path, self.fd = Path(path), None
        release = re.match(r'^(\d+)\.(\d+)', os.uname().release)
        if (sys.platform != 'linux' or struct.calcsize('P') != 8 or C.sizeof(C.c_long) != 8
                or release is None or tuple(map(int, release.groups())) < (5, 5)):
            raise Failed('ALSA mutation needs a verified 64-bit Linux device lifetime')
        try:
            # /sys/class links to the actual device node. Keep that node open,
            # then compare the class path again; never trust its label or mtime.
            self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            buffer = (C.c_long * 128)()
            libc = C.CDLL(None, use_errno=True)
            libc.fstatfs.argtypes, libc.fstatfs.restype = [C.c_int, C.c_void_p], C.c_int
            if libc.fstatfs(self.fd, buffer) != 0 or buffer[0] != 0x62656572:
                raise Failed('the audio device identity must come from native sysfs')
            found = os.fstat(self.fd)
            self.identity = {'device': found.st_dev, 'inode': found.st_ino}
            self.check()
        except BaseException:
            self.close()
            raise

    def check(self):
        if self.fd is None:
            raise Failed('the native audio observation ended')
        try:
            for found in (os.fstat(self.fd), self.path.stat()):
                if (not stat.S_ISDIR(found.st_mode) or found.st_dev != self.identity['device']
                        or found.st_ino != self.identity['inode'] or not 0 < found.st_ino < 2**64):
                    raise Failed('the audio device was replaced; refresh its state')
        except OSError:
            raise Failed('the audio device disappeared; refresh its state') from None

    def close(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)


class Card:
    def __init__(self, library, index):
        self.library, self.index = library, index
        self.handle = C.c_void_p()
        self.release = library.close
        self.nodes = []
        self.epoch, self.generations, self.revision = uuid.uuid4().hex, {}, 0
        self.observed = False
        if type(index) is not int or not 0 <= index <= 255:
            raise Failed('the native ALSA card number is invalid')
        try:
            for name in ('card' + str(index), 'controlC' + str(index)):
                self.nodes.append(Incarnation('/sys/class/sound/' + name))
            library.hardware(C.byref(self.handle), index)
            if library.type(self.handle) != 0 or library.poll_descriptors_count(self.handle) != 1:
                raise Failed('the selected ALSA control is not a native hardware handle')
            self.descriptor = PollFD()
            if library.poll_descriptors(self.handle, C.byref(self.descriptor), 1) != 1:
                raise Failed('the native ALSA descriptor is unavailable')
            boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', boot):
                raise Failed('the native audio boot identity is unavailable')
            self.identity = {'boot': boot, 'card': self.nodes[0].identity, 'control': self.nodes[1].identity}
            self.check()
            # numid is a wrapping native counter, not an eternal incarnation.
            # Subscribe before enumeration and retain this handle throughout the
            # selection. A fresh handle always starts a different observation.
            checked(library.subscribe_events(self.handle, 1))
            self.observed = True
        except BaseException:
            self.close()
            raise

    def check(self):
        if not self.handle:
            raise Failed('the native ALSA handle ended')
        for node in self.nodes:
            node.check()
        found = os.fstat(self.descriptor.fd)
        device = self.nodes[1].path.joinpath('dev').read_text().strip()
        if not stat.S_ISCHR(found.st_mode) or device != str(os.major(found.st_rdev)) + ':' + str(os.minor(found.st_rdev)):
            raise Failed('the ALSA handle does not belong to the inspected device')
        with self.library.allocated('card_info') as info:
            checked(self.library.card_info(self.handle, info))
            if self.library.card_info_get_card(info) != self.index:
                raise Failed('the ALSA handle names a different card')
            return {field: string(getattr(self.library, 'card_info_get_' + field)(info))
                    for field in ('id', 'name', 'longname')}

    def events(self):
        if not self.observed or not self.handle:
            raise Failed('the ALSA element observation ended; refresh the devices')
        native = self.library
        try:
            with native.allocated('event') as event:
                for _ in range(4096):
                    result = native.read(self.handle, event)
                    if result == -errno.EAGAIN:
                        return
                    checked(result)
                    if result == 0 or native.event_get_type(event) != 0:
                        raise Failed('native ALSA event observation could not be confirmed')
                    mask, number = native.event_elem_get_mask(event), native.event_elem_get_numid(event)
                    # Value changes preserve identity. ADD/REMOVE/INFO/TLV and
                    # unknown future masks invalidate the held element reference.
                    if mask & ~1:
                        if not number or number not in self.generations and len(self.generations) >= 4096:
                            raise Failed('native ALSA observation exceeded its limit')
                        self.generations[number] = self.generations.get(number, 0) + 1
                        self.revision += 1
                raise Failed('native ALSA events exceeded their limit')
        except BaseException:
            self.observed = False
            raise

    def info(self, identity):
        self.events()
        generation = self.generations.get(identity['numid'], 0)
        native = self.library
        with native.element(identity) as element, native.allocated('elem_info') as info:
            native.elem_info_set_id(info, element)
            checked(native.elem_info(self.handle, info))
            native.elem_info_get_id(info, element)
            current = native.identity(element)
            if current != identity:
                raise Failed('the native ALSA element identity changed')
            result = {'id': current, 'epoch': self.epoch, 'generation': generation,
                      'type': native.elem_info_get_type(info), 'count': native.elem_info_get_count(info)}
            for field in ('readable', 'writable', 'inactive', 'user', 'volatile'):
                result[field] = bool(getattr(native, 'elem_info_is_' + field)(info))
            if result['type'] == 2:
                for field in ('min', 'max', 'step'):
                    result[field] = getattr(native, 'elem_info_get_' + field)(info)
            elif result['type'] == 3:
                count = native.elem_info_get_items(info)
                if not 0 < count <= 256:
                    raise Failed('the native ALSA enumeration exceeds its limit')
                result['items'] = []
                for item in range(count):
                    native.elem_info_set_item(info, item)
                    checked(native.elem_info(self.handle, info))
                    result['items'].append(string(native.elem_info_get_item_name(info)))
            self.events()
            if self.generations.get(identity['numid'], 0) != generation:
                raise Failed('the ALSA element changed during discovery')
            return result

    def controls(self):
        self.check()
        self.events()
        revision = self.revision
        native, result = self.library, []
        with native.allocated('elem_list') as listing, native.allocated('elem_id') as identity:
            checked(native.elem_list(self.handle, listing))
            count = native.elem_list_get_count(listing)
            if count > 4096:
                raise Failed('the ALSA control list exceeds its limit')
            if count:
                checked(native.elem_list_alloc_space(listing, count))
                try:
                    checked(native.elem_list(self.handle, listing))
                    if native.elem_list_get_count(listing) != count or native.elem_list_get_used(listing) != count:
                        raise Failed('the ALSA controls changed during discovery')
                    for offset in range(count):
                        native.elem_list_get_id(listing, offset, identity)
                        result.append(self.info(native.identity(identity)))
                finally:
                    native.elem_list_free_space(listing)
        self.check()
        self.events()
        if revision != self.revision:
            raise Failed('the ALSA controls changed during discovery')
        return result

    def read(self, control):
        if (control['type'] not in (1, 2, 3) or not 1 <= control['count'] <= 128
                or not control['readable'] or control['inactive']):
            raise Failed('the native ALSA control cannot be read')
        self.check()
        if self.info(control['id']) != control:
            raise Failed('the native ALSA control capabilities changed')
        native = self.library
        with native.element(control['id']) as identity, native.allocated('elem_value') as value:
            native.elem_value_set_id(value, identity)
            checked(native.elem_read(self.handle, value))
            read = getattr(native, 'elem_value_get_' + {1: 'boolean', 2: 'integer', 3: 'enumerated'}[control['type']])
            result = [read(value, channel) for channel in range(control['count'])]
        self.check()
        if self.info(control['id']) != control:
            raise Failed('the ALSA element changed during readback')
        return result

    @staticmethod
    def validate_values(control, wanted):
        if (not control['writable'] or control['inactive'] or control['type'] not in (1, 2, 3)
                or not 1 <= control['count'] <= 128 or len(wanted) != control['count']):
            raise Failed('the native ALSA control cannot be changed')
        low, high = ((0, 1) if control['type'] == 1 else
                     (0, len(control['items']) - 1) if control['type'] == 3 else (control['min'], control['max']))
        if any(type(value) is not int or not low <= value <= high for value in wanted):
            raise Failed('the requested native ALSA value is invalid')

    def write_locked(self, control, before, wanted, check=lambda: None, on_dispatch=lambda: None):
        """Write under the caller's held element/group lock; never unlock it."""
        self.validate_values(control, wanted)
        check()
        if self.read(control) != before:
            raise Failed('the audio control changed before apply; refresh it')
        native = self.library
        with native.element(control['id']) as identity, native.allocated('elem_value') as value:
            native.elem_value_set_id(value, identity)
            write = getattr(native, 'elem_value_set_' + {1: 'boolean', 2: 'integer', 3: 'enumerated'}[control['type']])
            for channel, number in enumerate(wanted):
                write(value, channel, number)
            check()
            on_dispatch()
            checked(native.elem_write(self.handle, value))
        check()
        if self.read(control) != wanted:
            raise Failed('the ALSA control did not confirm the requested values')

    def write(self, control, before, wanted):
        self.validate_values(control, wanted)
        native = self.library
        with native.element(control['id']) as identity:
            self.check()
            if self.info(control['id']) != control:
                raise Failed('the native ALSA selection changed before locking')
            failed = False
            try:
                # Cancellation can arrive after the kernel grants the lock,
                # before ctypes returns. Cleanup covers that interval too.
                checked(native.elem_lock(self.handle, identity))
                # Locks belong to this open handle. They preserve other userspace
                # writes and prevent removal/replacement of a user control until
                # readback; driver removal still fails through the native handle.
                self.write_locked(control, before, wanted)
            except BaseException:
                failed = True
                raise
            finally:
                try:
                    checked(native.elem_unlock(self.handle, identity))
                except BaseException:
                    if not failed:
                        raise

    def close(self):
        self.observed = False
        if self.handle:
            handle, self.handle = self.handle, C.c_void_p()
            self.release(handle)
        for node in self.nodes:
            node.close()
        self.nodes = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
