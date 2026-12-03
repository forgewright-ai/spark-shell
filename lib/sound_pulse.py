"""The native PulseAudio client API, on one connection with no autospawn.

The public server cookie identifies the server instance. It is unrelated to
the authentication cookie, which libpulse handles without exposing it here.
Only public device fields cross this adapter; property lists never do.
"""
import ctypes as C
import time


class Failed(Exception):
    pass


class Sample(C.Structure):
    _fields_ = [('format', C.c_int), ('rate', C.c_uint32), ('channels', C.c_uint8)]


class ChannelMap(C.Structure):
    _fields_ = [('channels', C.c_uint8), ('map', C.c_int * 32)]


class Volume(C.Structure):
    _fields_ = [('channels', C.c_uint8), ('values', C.c_uint32 * 32)]


class Server(C.Structure):
    _fields_ = [('user', C.c_char_p), ('host', C.c_char_p), ('version', C.c_char_p),
                ('name', C.c_char_p), ('sample', Sample), ('sink', C.c_char_p),
                ('source', C.c_char_p), ('cookie', C.c_uint32), ('map', ChannelMap)]


class Device(C.Structure):
    # The public sink/source structs share this prefix. For sources, monitor
    # is monitor_of_sink; for sinks it is monitor_source. No later field is read.
    _fields_ = [('name', C.c_char_p), ('index', C.c_uint32), ('description', C.c_char_p),
                ('sample', Sample), ('map', ChannelMap), ('module', C.c_uint32),
                ('volume', Volume), ('mute', C.c_int), ('monitor', C.c_uint32)]


SERVER_CB = C.CFUNCTYPE(None, C.c_void_p, C.POINTER(Server), C.c_void_p)
DEVICE_CB = C.CFUNCTYPE(None, C.c_void_p, C.POINTER(Device), C.c_int, C.c_void_p)
STREAM_CB = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_int, C.c_void_p)
SUCCESS_CB = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_void_p)


def string(value):
    if value is None:
        return ''
    if len(value) > 4096:
        raise Failed('the native audio name is too large')
    return value.decode('utf-8', errors='replace')


class Connection:
    def __init__(self, cancelled=lambda: False, seconds=12, probe=False):
        self.loop = self.context = None
        self.available = False
        self.deadline, self.cancelled = time.monotonic() + seconds, cancelled
        try:
            self.lib = C.CDLL('libpulse.so.0')
            self.declare()
            self.loop = self.lib.pa_mainloop_new()
            if not self.loop:
                raise Failed('the native audio loop is unavailable')
            self.context = self.lib.pa_context_new(self.lib.pa_mainloop_get_api(self.loop), b'spark-shell')
            if not self.context:
                raise Failed('the configured PulseAudio server is unavailable')
            connected = self.lib.pa_context_connect(self.context, None, 3 if probe else 1, None)
            if probe:
                # NOFAIL distinguishes exhausted automatic discovery from a
                # failed explicitly configured server, using the native parser.
                # Observe only after an iteration: CONNECTING is published
                # before the first socket is allocated inside connect().
                while True:
                    self.check(connecting=True)
                    result = C.c_int()
                    if self.lib.pa_mainloop_iterate(self.loop, 0, C.byref(result)) < 0:
                        raise Failed('native audio discovery could not be confirmed')
                    self.check(connecting=True)
                    state = self.lib.pa_context_get_state(self.context)
                    if state == 4:
                        break
                    if state == 1 and self.lib.pa_context_is_pending(self.context) == 0:
                        return
                    time.sleep(.002)
            elif connected < 0:
                raise Failed('the configured PulseAudio server is unavailable')
            # PA_CONTEXT_NOAUTOSPAWN=1; libpulse retains its native configuration,
            # remote-server selection and credential handling.
            self.until(lambda: self.lib.pa_context_get_state(self.context) == 4, connecting=True)
            self.endpoint = string(self.lib.pa_context_get_server(self.context))
            if not self.endpoint:
                raise Failed('the connected audio endpoint is unavailable')
            self.available = True
        except (OSError, AttributeError):
            self.close()
            raise Failed('the native PulseAudio client is unavailable') from None
        except BaseException:
            self.close()
            raise

    def declare(self):
        pointer = C.c_void_p
        signatures = {
            'pa_mainloop_new': (pointer, []), 'pa_mainloop_free': (None, [pointer]),
            'pa_mainloop_get_api': (pointer, [pointer]),
            'pa_mainloop_iterate': (C.c_int, [pointer, C.c_int, C.POINTER(C.c_int)]),
            'pa_context_new': (pointer, [pointer, C.c_char_p]),
            'pa_context_connect': (C.c_int, [pointer, C.c_char_p, C.c_int, pointer]),
            'pa_context_disconnect': (None, [pointer]), 'pa_context_unref': (None, [pointer]),
            'pa_context_get_state': (C.c_int, [pointer]), 'pa_context_get_server': (C.c_char_p, [pointer]),
            'pa_context_is_pending': (C.c_int, [pointer]),
            'pa_context_get_server_info': (pointer, [pointer, SERVER_CB, pointer]),
            'pa_context_get_source_output_info_list': (pointer, [pointer, STREAM_CB, pointer]),
            'pa_operation_get_state': (C.c_int, [pointer]), 'pa_operation_cancel': (None, [pointer]),
            'pa_operation_unref': (None, [pointer]),
        }
        for kind in ('sink', 'source'):
            signatures.update({
                'pa_context_get_' + kind + '_info_list': (pointer, [pointer, DEVICE_CB, pointer]),
                'pa_context_set_' + kind + '_volume_by_index': (pointer, [pointer, C.c_uint32, C.POINTER(Volume), SUCCESS_CB, pointer]),
                'pa_context_set_' + kind + '_mute_by_index': (pointer, [pointer, C.c_uint32, C.c_int, SUCCESS_CB, pointer]),
                'pa_context_set_default_' + kind: (pointer, [pointer, C.c_char_p, SUCCESS_CB, pointer]),
            })
        for name, (result, args) in signatures.items():
            function = getattr(self.lib, name)
            function.restype, function.argtypes = result, args

    def check(self, connecting=False):
        if self.cancelled():
            raise Failed('audio work was cancelled')
        if time.monotonic() >= self.deadline:
            raise Failed('the native audio deadline expired')
        state = self.lib.pa_context_get_state(self.context)
        if state >= 5 or (not connecting and state != 4):
            raise Failed('the selected audio connection ended; refresh the devices')

    def until(self, done, connecting=False):
        while True:
            self.check(connecting)
            if done():
                return
            result = C.c_int()
            if self.lib.pa_mainloop_iterate(self.loop, 0, C.byref(result)) < 0:
                raise Failed('the native audio connection ended')
            time.sleep(.002)

    def operation(self, operation):
        if not operation:
            raise Failed('the native audio server refused the request')
        try:
            self.until(lambda: self.lib.pa_operation_get_state(operation) != 0)
            if self.lib.pa_operation_get_state(operation) != 1:
                raise Failed('the native audio request was not completed')
        finally:
            self.lib.pa_operation_cancel(operation)
            self.lib.pa_operation_unref(operation)

    def server(self):
        result, errors = [], []
        def receive(context, value, unused):
            try:
                if not value:
                    raise Failed('the native audio server identity is unavailable')
                info = value.contents
                result.append({'cookie': int(info.cookie), 'out': string(info.sink), 'mic': string(info.source)})
            except Exception as error:
                errors.append(error)
        callback = SERVER_CB(receive)
        self.check()
        self.operation(self.lib.pa_context_get_server_info(self.context, callback, None))
        if errors or len(result) != 1:
            raise Failed('the native audio server identity is unavailable')
        return result[0]

    def devices(self, direction):
        kind = self.kind(direction)
        values, errors, ended = [], [], []
        def receive(context, value, end, unused):
            try:
                if end:
                    ended.append(end)
                    return
                if not value or len(values) >= 4096:
                    raise Failed('native audio discovery is incomplete')
                info = value.contents
                count = int(info.volume.channels)
                if not 1 <= count <= 32 or count != info.map.channels or info.mute not in (0, 1):
                    raise Failed('native audio capabilities are incomplete')
                values.append({'native_id': int(info.index), 'native_name': string(info.name),
                    'name': string(info.description), 'channels': list(info.volume.values[:count]),
                    'channel_map': list(info.map.map[:count]), 'muted': int(info.mute),
                    'monitor': direction == 'mic' and info.monitor != 0xffffffff})
            except Exception as error:
                errors.append(error)
        callback = DEVICE_CB(receive)
        self.check()
        self.operation(getattr(self.lib, 'pa_context_get_' + kind + '_info_list')(self.context, callback, None))
        if errors or ended != [1]:
            raise Failed('native audio discovery is incomplete')
        return values

    def recording(self):
        # Only presence is needed by the microphone indicator. Stream metadata
        # and client properties never cross this boundary.
        found, ended = [False], []
        def receive(context, value, end, unused):
            if end:
                ended.append(end)
            elif value:
                found[0] = True
        callback = STREAM_CB(receive)
        self.check()
        self.operation(self.lib.pa_context_get_source_output_info_list(self.context, callback, None))
        if ended != [1]:
            raise Failed('native microphone activity could not be read')
        return found[0]

    @staticmethod
    def kind(direction):
        if direction not in ('out', 'mic'):
            raise Failed('choose output or microphone audio')
        return 'sink' if direction == 'out' else 'source'

    def write(self, direction, index, field, value):
        kind = self.kind(direction)
        success = []
        callback = SUCCESS_CB(lambda context, ok, unused: success.append(bool(ok)))
        self.check()
        if type(index) is not int or not 0 <= index < 0xffffffff:
            raise Failed('the native audio index is invalid')
        if field == 'channels':
            if not isinstance(value, list) or not 1 <= len(value) <= 32 or any(type(v) is not int or not 0 <= v <= 0x7fffffff for v in value):
                raise Failed('the native audio volume is invalid')
            volume = Volume(len(value), (C.c_uint32 * 32)(*value))
            operation = getattr(self.lib, 'pa_context_set_' + kind + '_volume_by_index')(self.context, index, C.byref(volume), callback, None)
        elif field == 'muted' and type(value) is int and value in (0, 1):
            operation = getattr(self.lib, 'pa_context_set_' + kind + '_mute_by_index')(self.context, index, value, callback, None)
        else:
            raise Failed('choose a native audio volume or mute operation')
        self.operation(operation)
        if success != [True]:
            raise Failed('the native audio server refused the change')

    def select(self, direction, native_name):
        kind = self.kind(direction)
        if not isinstance(native_name, str) or not native_name or len(native_name) > 4096 or '\0' in native_name:
            raise Failed('the native audio name is invalid')
        success = []
        callback = SUCCESS_CB(lambda context, ok, unused: success.append(bool(ok)))
        self.check()
        self.operation(getattr(self.lib, 'pa_context_set_default_' + kind)(self.context, native_name.encode(), callback, None))
        if success != [True]:
            raise Failed('the native audio server refused the selection')

    def close(self):
        if self.context:
            self.lib.pa_context_disconnect(self.context)
            self.lib.pa_context_unref(self.context)
            self.context = None
        if self.loop:
            self.lib.pa_mainloop_free(self.loop)
            self.loop = None

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        self.close()
