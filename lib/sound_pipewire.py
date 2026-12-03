"""WirePlumber's native client API on one bounded PipeWire connection.

Use the same mixer plugin as wpctl, including native hardware routes. Holding
the native proxies prevents a recycled global ID from rebinding a write.
WirePlumber 0.4 and 0.5 differ only in core construction and component loading
at this boundary; neither path runs a policy daemon or changes configuration.
"""
import ctypes as C
import json
import math
import time


class Failed(Exception):
    pass


class Value(C.Structure):
    _fields_ = [('type', C.c_size_t), ('data', C.c_uint64 * 2)]


ASYNC = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_void_p)
# Normally cancellation completes during close(). If native teardown stalls,
# keep its callbacks alive and refuse another connection in this helper process.
# This is bounded to one closing connection, never a resident retry service.
_closing = []


def string(value):
    if value is None:
        return ''
    if len(value) > 4096:
        raise Failed('the native audio property is too large')
    return value.decode('utf-8', errors='replace')


class Connection:
    def __init__(self, cancelled=lambda: False, seconds=12):
        if _closing:
            previous = _closing[0]
            previous.close()
            if _closing:
                raise Failed('the previous native audio connection is still closing')
        self.core = self.manager = self.mixer = None
        self.pending = []
        self.deadline, self.cancelled = time.monotonic() + seconds, cancelled
        try:
            try:
                self.wp, self.api = C.CDLL('libwireplumber-0.5.so.0'), '0.5'
            except OSError:
                self.wp, self.api = C.CDLL('libwireplumber-0.4.so.0'), '0.4'
            self.glib, self.objects = C.CDLL('libglib-2.0.so.0'), C.CDLL('libgobject-2.0.so.0')
            self.declare()
            self.wp.wp_init(3)  # PipeWire and SPA types; leave logging ownership alone.
            self.core = self.wp.wp_core_new(*([None] * (3 if self.api == '0.5' else 2)))
            if not self.core or not self.wp.wp_core_connect(self.core):
                raise Failed('the configured PipeWire server is unavailable')
            self.until(lambda: self.wp.wp_core_is_connected(self.core), connecting=True)
            if self.api == '0.5':
                self.async_call(self.wp.wp_core_load_component_finish, lambda cb, cancel:
                    self.wp.wp_core_load_component(self.core, b'libwireplumber-module-mixer-api', b'module', None, None, cancel, cb, None))
            elif not self.wp.wp_core_load_component(self.core, b'libwireplumber-module-mixer-api', b'module', None, None):
                raise Failed('the native audio mixer is unavailable')
            self.mixer = self.wp.wp_plugin_find(self.core, b'mixer-api')
            if not self.mixer:
                raise Failed('the native audio mixer is unavailable')
            self.objects.g_object_set(self.mixer, b'scale', C.c_int(1), C.c_void_p())  # wpctl's cubic scale
            self.async_call(self.wp.wp_object_activate_finish,
                lambda cb, cancel: self.wp.wp_object_activate(self.mixer, 1, cancel, cb, None))
            self.manager = self.wp.wp_object_manager_new()
            for kind, features in ((self.wp.wp_node_get_type(), 17), (self.wp.wp_metadata_get_type(), 0x10001)):
                self.wp.wp_object_manager_add_interest(self.manager, kind, C.c_void_p())
                self.wp.wp_object_manager_request_object_features(self.manager, kind, features)
            self.wp.wp_core_install_object_manager(self.core, self.manager)
            self.until(lambda: self.wp.wp_object_manager_is_installed(self.manager))
            self.sync()
        except (OSError, AttributeError):
            try:
                self.close()
            except BaseException:
                pass  # close retains any callbacks before interruptible work.
            raise Failed('the installed native WirePlumber client is unavailable') from None
        except BaseException:
            try:
                self.close()
            except BaseException:
                pass
            raise

    def declare(self):
        p, u, size, boolean = C.c_void_p, C.c_uint32, C.c_size_t, C.c_int
        signatures = {
            'wp_init': (None, [C.c_int]), 'wp_core_new': (p, [p] * (3 if self.api == '0.5' else 2)),
            'wp_core_connect': (boolean, [p]), 'wp_core_disconnect': (None, [p]),
            'wp_core_is_connected': (boolean, [p]), 'wp_core_get_remote_cookie': (u, [p]),
            'wp_core_get_remote_name': (C.c_char_p, [p]),
            'wp_core_sync': (boolean, [p, p, ASYNC, p]), 'wp_core_sync_finish': (boolean, [p, p, p]),
            'wp_plugin_find': (p, [p, C.c_char_p]),
            'wp_object_activate': (None, [p, u, p, ASYNC, p]), 'wp_object_activate_finish': (boolean, [p, p, p]),
            'wp_object_manager_new': (p, []), 'wp_object_manager_is_installed': (boolean, [p]),
            'wp_object_manager_add_interest': (None, [p, size]),
            'wp_object_manager_request_object_features': (None, [p, size, u]),
            'wp_core_install_object_manager': (None, [p, p]),
            'wp_object_manager_new_filtered_iterator': (p, [p, size]),
            'wp_object_manager_lookup': (p, [p, size]),
            'wp_iterator_next': (boolean, [p, C.POINTER(Value)]), 'wp_iterator_unref': (None, [p]),
            'wp_proxy_get_bound_id': (u, [p]), 'wp_node_get_type': (size, []), 'wp_metadata_get_type': (size, []),
            'wp_pipewire_object_get_property': (C.c_char_p, [p, C.c_char_p]),
            'wp_global_proxy_get_global_properties': (p, [p]),
            'wp_properties_get': (C.c_char_p, [p, C.c_char_p]), 'wp_properties_unref': (None, [p]),
            'wp_metadata_find': (C.c_char_p, [p, u, C.c_char_p, C.POINTER(C.c_char_p)]),
            'wp_metadata_set': (None, [p, u, C.c_char_p, C.c_char_p, C.c_char_p]),
        }
        if self.api == '0.5':
            signatures['wp_core_load_component'] = (None, [p, C.c_char_p, C.c_char_p, p, C.c_char_p, p, ASYNC, p])
            signatures['wp_core_load_component_finish'] = (boolean, [p, p, p])
        else:
            signatures['wp_core_load_component'] = (boolean, [p, C.c_char_p, C.c_char_p, p, p])
        self.gio = C.CDLL('libgio-2.0.so.0')
        for library, definitions in ((self.gio, {
            'g_cancellable_new': (p, []), 'g_cancellable_cancel': (None, [p]),
        }), (self.wp, signatures), (self.objects, {
            'g_object_unref': (None, [p]), 'g_object_set': (None, [p, C.c_char_p]),
            'g_signal_emit_by_name': (None, [p, C.c_char_p]),
            'g_value_get_object': (p, [C.POINTER(Value)]), 'g_value_unset': (None, [C.POINTER(Value)]),
        }), (self.glib, {
            'g_main_context_iteration': (boolean, [p, boolean]),
            'g_variant_lookup_value': (p, [p, C.c_char_p, p]),
            'g_variant_is_of_type': (boolean, [p, C.c_char_p]),
            'g_variant_get_double': (C.c_double, [p]), 'g_variant_get_boolean': (boolean, [p]),
            'g_variant_get_string': (C.c_char_p, [p, p]), 'g_variant_get_variant': (p, [p]),
            'g_variant_n_children': (size, [p]), 'g_variant_get_child_value': (p, [p, size]),
            'g_variant_parse': (p, [p, C.c_char_p, p, p, p]), 'g_variant_unref': (None, [p]),
        })):
            for name, (result, args) in definitions.items():
                function = getattr(library, name)
                function.restype, function.argtypes = result, args

    def check(self, connecting=False):
        if self.cancelled():
            raise Failed('audio work was cancelled')
        if time.monotonic() >= self.deadline:
            raise Failed('the native audio deadline expired')
        if not connecting and not self.wp.wp_core_is_connected(self.core):
            raise Failed('the selected audio connection ended; refresh the devices')

    def until(self, done, connecting=False):
        while True:
            self.check(connecting)
            if done():
                return
            self.glib.g_main_context_iteration(None, False)
            time.sleep(.002)

    def async_call(self, finish, start):
        result = []
        task = {'cancel': self.gio.g_cancellable_new(), 'done': False}
        def complete(obj, answer, unused):
            try:
                result.append(bool(finish(obj, answer, None)))
            except Exception:
                result.append(False)
            finally:
                task['done'] = True
        task['callback'] = ASYNC(complete)
        self.pending.append(task)
        try:
            start(task['callback'], task['cancel'])
            self.until(lambda: task['done'])
            if result != [True]:
                raise Failed('the native audio client did not complete the request')
        finally:
            if task['done']:
                self.objects.g_object_unref(task['cancel'])
                self.pending.remove(task)
            else:
                self.gio.g_cancellable_cancel(task['cancel'])

    def sync(self):
        self.async_call(self.wp.wp_core_sync_finish, lambda cb, cancel: self.wp.wp_core_sync(self.core, cancel, cb, None))

    def lookup(self, kind, index):
        if type(index) is not int or not 0 <= index < 0xffffffff:
            raise Failed('the native audio index is invalid')
        obj = self.wp.wp_object_manager_lookup(self.manager, kind, C.c_int(3),
            C.c_char_p(b'bound-id'), C.c_char_p(b'=u'), C.c_uint32(index), C.c_void_p())
        if not obj:
            raise Failed('the selected native audio object disappeared')
        return obj

    def objects_of(self, kind):
        iterator = self.wp.wp_object_manager_new_filtered_iterator(self.manager, kind, C.c_void_p())
        if not iterator:
            raise Failed('native audio discovery is unavailable')
        try:
            value = Value()
            while self.wp.wp_iterator_next(iterator, C.byref(value)):
                try:
                    yield self.objects.g_value_get_object(C.byref(value))
                finally:
                    self.objects.g_value_unset(C.byref(value))
        finally:
            self.wp.wp_iterator_unref(iterator)

    def serial(self, obj):
        props = self.wp.wp_global_proxy_get_global_properties(obj)
        try:
            return string(self.wp.wp_properties_get(props, b'object.serial'))
        finally:
            self.wp.wp_properties_unref(props)

    def observe(self):
        self.sync()
        result = {'cookie': int(self.wp.wp_core_get_remote_cookie(self.core)),
                  'name': string(self.wp.wp_core_get_remote_name(self.core)), 'nodes': [], 'metadata': []}
        for node in self.objects_of(self.wp.wp_node_get_type()):
            self.check()
            props = {key: string(self.wp.wp_pipewire_object_get_property(node, key.encode()))
                     for key in ('node.name', 'node.description', 'node.nick', 'media.class')}
            props['object.serial'] = self.serial(node)
            if props['media.class'] not in ('Audio/Sink', 'Audio/Source'):
                continue
            if len(result['nodes']) >= 4096:
                raise Failed('native audio discovery exceeded its limit')
            result['nodes'].append({'id': int(self.wp.wp_proxy_get_bound_id(node)), 'props': props})
        for obj in self.objects_of(self.wp.wp_metadata_get_type()):
            self.check()
            props = self.wp.wp_global_proxy_get_global_properties(obj)
            try:
                if string(self.wp.wp_properties_get(props, b'metadata.name')) != 'default':
                    continue
                serial = string(self.wp.wp_properties_get(props, b'object.serial'))
            finally:
                self.wp.wp_properties_unref(props)
            values = []
            for key in ('default.audio.sink', 'default.audio.source', 'default.configured.audio.sink', 'default.configured.audio.source'):
                native_type = C.c_char_p()
                value = self.wp.wp_metadata_find(obj, 0, key.encode(), C.byref(native_type))
                if value is not None:
                    values.append({'key': key, 'type': string(native_type.value), 'value': string(value)})
            result['metadata'].append({'id': int(self.wp.wp_proxy_get_bound_id(obj)), 'serial': serial, 'values': values})
        return result

    def variant_value(self, dictionary, key, kind):
        value = self.glib.g_variant_lookup_value(dictionary, key.encode(), None)
        if not value:
            raise Failed('native audio state is incomplete')
        try:
            if not self.glib.g_variant_is_of_type(value, kind.encode()):
                raise Failed('native audio state is invalid')
            if kind == 'd':
                return float(self.glib.g_variant_get_double(value))
            if kind == 'b':
                return int(self.glib.g_variant_get_boolean(value))
            return string(self.glib.g_variant_get_string(value, None))
        finally:
            self.glib.g_variant_unref(value)

    def volume(self, index):
        self.check()
        value = C.c_void_p()
        self.objects.g_signal_emit_by_name(self.mixer, b'get-volume', C.c_uint32(index), C.byref(value))
        if not value:
            raise Failed('the selected audio device has no native volume control')
        try:
            channels = self.glib.g_variant_lookup_value(value, b'channelVolumes', None)
            if not channels:
                raise Failed('the native audio channels are unavailable')
            try:
                if not self.glib.g_variant_is_of_type(channels, b'a{sv}'):
                    raise Failed('the native audio channels are invalid')
                count = self.glib.g_variant_n_children(channels)
                if not 1 <= count <= 64:
                    raise Failed('the native audio channel count is unsupported')
                levels, names = {}, {}
                for index in range(count):
                    entry = self.glib.g_variant_get_child_value(channels, index)
                    key = self.glib.g_variant_get_child_value(entry, 0)
                    wrapped = self.glib.g_variant_get_child_value(entry, 1)
                    item = self.glib.g_variant_get_variant(wrapped)
                    try:
                        number = string(self.glib.g_variant_get_string(key, None))
                        if number not in {str(n) for n in range(count)} or number in levels:
                            raise Failed('the native audio channel identity is invalid')
                        level = self.variant_value(item, 'volume', 'd')
                        if not math.isfinite(level) or level < 0:
                            raise Failed('the native audio level is invalid')
                        levels[number], names[number] = level, self.variant_value(item, 'channel', 's')
                    finally:
                        for pointer in (item, wrapped, key, entry):
                            self.glib.g_variant_unref(pointer)
                return {'level': self.variant_value(value, 'volume', 'd'),
                        'muted': self.variant_value(value, 'mute', 'b'),
                        'channels': [levels[str(n)] for n in range(count)],
                        'map': [names[str(n)] for n in range(count)]}
            finally:
                self.glib.g_variant_unref(channels)
        finally:
            self.glib.g_variant_unref(value)

    def write(self, index, serial, field, value):
        self.check()
        node = self.lookup(self.wp.wp_node_get_type(), index)
        try:
            if self.serial(node) != str(serial):
                raise Failed('the selected audio device changed')
            if field == 'muted' and type(value) is int and value in (0, 1):
                literal = "{'mute': <" + ('true' if value else 'false') + '>}'
            elif field == 'level' and type(value) in (float, int) and 0 <= value <= 1:
                literal = "{'volume': <" + repr(float(value)) + '>}'
            elif field == 'channels' and isinstance(value, list) and 1 <= len(value) <= 64 and all(
                    type(v) in (float, int) and math.isfinite(v) and 0 <= v <= 256 for v in value):
                literal = "{'channelVolumes': <{" + ','.join(
                    "'" + str(n) + "': <{'volume': <" + repr(float(v)) + '>}> ' for n, v in enumerate(value)) + '}>}'
            else:
                raise Failed('choose a native volume or mute operation')
            variant = self.glib.g_variant_parse(None, literal.encode(), None, None, None)
            if not variant:
                raise Failed('the native audio request is invalid')
            try:
                succeeded = C.c_int()
                # No event-loop dispatch between the identity check and this
                # call. The plugin writes its existing bound native proxy.
                self.objects.g_signal_emit_by_name(self.mixer, b'set-volume', C.c_uint32(index), C.c_void_p(variant), C.byref(succeeded))
                if not succeeded.value:
                    raise Failed('the native audio mixer refused the change')
            finally:
                self.glib.g_variant_unref(variant)
            self.sync()
        finally:
            self.objects.g_object_unref(node)

    def policy(self, index, serial, direction, value):
        self.check()
        if direction not in ('out', 'mic') or (value is not None and (
                not isinstance(value, dict) or set(value) != {'name'} or not isinstance(value['name'], str)
                or not value['name'] or len(value['name']) > 4096)):
            raise Failed('the native audio selection policy is invalid')
        metadata = self.lookup(self.wp.wp_metadata_get_type(), index)
        try:
            props = self.wp.wp_global_proxy_get_global_properties(metadata)
            try:
                if string(self.wp.wp_properties_get(props, b'object.serial')) != str(serial) or string(
                        self.wp.wp_properties_get(props, b'metadata.name')) != 'default':
                    raise Failed('the native audio selection policy changed')
            finally:
                self.wp.wp_properties_unref(props)
            key = b'default.configured.audio.sink' if direction == 'out' else b'default.configured.audio.source'
            payload = json.dumps(value, ensure_ascii=True, separators=(',', ':')).encode() if value is not None else None
            self.wp.wp_metadata_set(metadata, 0, key, b'Spa:String:JSON' if payload is not None else None, payload)
            self.sync()
        finally:
            self.objects.g_object_unref(metadata)

    def close(self):
        if self.pending and self not in _closing:
            _closing.append(self)
        if self.core:
            self.wp.wp_core_disconnect(self.core)
        for task in self.pending:
            self.gio.g_cancellable_cancel(task['cancel'])
        deadline = time.monotonic() + 1
        while any(not task['done'] for task in self.pending) and time.monotonic() < deadline:
            self.glib.g_main_context_iteration(None, False)
            time.sleep(.002)
        if any(not task['done'] for task in self.pending):
            if self not in _closing:
                _closing.append(self)
            return
        completed, self.pending = self.pending, []
        for task in completed:
            self.objects.g_object_unref(task.pop('cancel'))
        # Relinquish each owned pointer before unref. An interrupted close can
        # be retried without unref'ing the same native object twice.
        for field in ('manager', 'mixer', 'core'):
            obj = getattr(self, field)
            setattr(self, field, None)
            if obj:
                self.objects.g_object_unref(obj)
        if self in _closing:
            _closing.remove(self)

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        try:
            self.close()
        except BaseException:
            if not unused or unused[0] is None:
                raise
