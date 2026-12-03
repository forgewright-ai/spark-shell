"""Resolve native ALSA routing configuration without opening a PCM/plugin.

ALSA expands its own aliases, arguments and card definitions. Only known
routing wrappers lead to a hardware card; an unknown plugin remains explicit
instead of silently choosing the first card. This never opens `default`.
"""
import ctypes as C

from sound_alsa import Failed, checked, string


class Configuration:
    def __init__(self, library):
        self.lib, self.root, self.owned = library.lib, C.c_void_p(), []
        pointer, integer = C.c_void_p, C.c_int
        for name, result, args in (
            ('snd_config_update_ref', integer, [C.POINTER(pointer)]),
            ('snd_config_unref', None, [pointer]),
            ('snd_config_search_definition', integer, [pointer, C.c_char_p, C.c_char_p, C.POINTER(pointer)]),
            ('snd_config_search', integer, [pointer, C.c_char_p, C.POINTER(pointer)]),
            ('snd_config_get_type', integer, [pointer]),
            ('snd_config_get_integer', integer, [pointer, C.POINTER(C.c_long)]),
            ('snd_config_get_string', integer, [pointer, C.POINTER(C.c_char_p)]),
        ):
            function = getattr(self.lib, name)
            function.restype, function.argtypes = result, args
        checked(self.lib.snd_config_update_ref(C.byref(self.root)))

    def definition(self, kind, name):
        if not isinstance(name, str) or not name or len(name.encode('utf-8')) > 512 or '\0' in name:
            raise Failed('the native ALSA route alias is invalid')
        node = C.c_void_p()
        checked(self.lib.snd_config_search_definition(self.root, kind.encode('ascii'), name.encode('utf-8'), C.byref(node)))
        if not node:
            raise Failed('the native ALSA route definition is unavailable')
        self.owned.append(node)
        return node

    def child(self, node, path):
        found = C.c_void_p()
        checked(self.lib.snd_config_search(node, path.encode('ascii'), C.byref(found)))
        if not found:
            raise Failed('the native ALSA route is incomplete')
        return found

    def scalar(self, node):
        kind = self.lib.snd_config_get_type(node)
        if kind == 0:
            value = C.c_long()
            checked(self.lib.snd_config_get_integer(node, C.byref(value)))
            return value.value
        if kind == 3:
            value = C.c_char_p()
            checked(self.lib.snd_config_get_string(node, C.byref(value)))
            return string(value.value)
        raise Failed('the native ALSA route contains an unresolved value')

    def route(self, kind, direction):
        if kind not in ('ctl', 'pcm') or direction not in ('out', 'mic'):
            raise Failed('choose a native audio route and direction')
        node, aliases = self.definition(kind, 'default'), {'default'}
        for _ in range(24):
            if self.lib.snd_config_get_type(node) == 3:
                alias = self.scalar(node)
                if alias in aliases:
                    raise Failed('the native ALSA route has an alias cycle')
                aliases.add(alias)
                node = self.definition(kind, alias)
                continue
            plugin = self.scalar(self.child(node, 'type'))
            if plugin == 'hw':
                card = self.scalar(self.child(node, 'card'))
                if type(card) is int and not 0 <= card <= 255 or type(card) not in (str, int) or card == '':
                    raise Failed('the configured ALSA card is invalid')
                return {'kind': 'hardware', 'card': card}
            if plugin == 'empty':
                node = self.child(node, 'child' if kind == 'ctl' else 'slave.pcm')
            elif kind == 'pcm' and plugin in ('plug', 'dmix', 'dsnoop', 'dshare', 'rate', 'route', 'softvol'):
                node = self.child(node, 'slave.pcm')
            elif kind == 'pcm' and plugin == 'asym':
                node = self.child(node, ('playback' if direction == 'out' else 'capture') + '.pcm')
            else:
                return {'kind': 'plugin', 'plugin': plugin}
        raise Failed('the native ALSA route exceeds its resolution limit')

    def close(self):
        while self.owned:
            self.lib.snd_config_delete(self.owned.pop())
        if self.root:
            root, self.root = self.root, C.c_void_p()
            self.lib.snd_config_unref(root)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
