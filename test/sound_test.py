#!/usr/bin/env python3
"""Audio discovery must bind devices before selection, never after it."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('sound', Path(__file__).resolve().parents[1] / 'lib/sound.py')
sound = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sound)


def node(index, serial, name, title='Same name', kind='Sink'):
    return {'id': index, 'type': 'PipeWire:Interface:Node', 'info': {'props': {
        'object.serial': serial, 'node.name': name, 'node.description': title, 'media.class': 'Audio/' + kind}}}


class PipeWire(unittest.TestCase):
    def setUp(self):
        self.core = {'id': 0, 'type': 'PipeWire:Interface:Core', 'info': {
            'cookie': 12345, 'props': {'core.name': 'configured-server'}}}
        self.metadata = {'id': 7, 'type': 'PipeWire:Interface:Metadata', 'props': {
            'metadata.name': 'default', 'object.serial': 100}, 'metadata': [
                {'subject': 0, 'key': 'default.audio.sink', 'type': 'Spa:String:JSON', 'value': {'name': 'one'}}]}
        self.objects = [self.core, self.metadata, node(11, 200, 'one'), node(12, 201, 'two'), node(13, 202, 'mic', kind='Source')]
        self.calls = []
        parent = self
        class Native:
            def observe(self):
                parent.calls.append('observe')
                return {'cookie': parent.core['info']['cookie'], 'name': parent.core['info']['props']['core.name'],
                    'nodes': [{'id': o['id'], 'props': o['info']['props']} for o in parent.objects if o.get('type') == 'PipeWire:Interface:Node'],
                    'metadata': [{'id': parent.metadata['id'], 'serial': parent.metadata['props']['object.serial'],
                        'values': [dict(key=v['key'], type=v.get('type'), value=json.dumps(v['value'])) for v in parent.metadata['metadata']]}]}
        self.native = sound.PipeWire(Native())

    def test_same_names_and_case_collisions_require_exact_references(self):
        snapshot = self.native.snapshot('out')
        first, second = snapshot['devices']
        self.assertNotEqual(first['ref'], second['ref'])
        self.assertEqual(sound.choose(snapshot, second['ref']), second)
        with self.assertRaises(sound.Refused):
            sound.choose(snapshot, 'same NAME')
        self.objects[3]['info']['props']['node.description'] = 'SAME NAME'
        with self.assertRaises(sound.Refused):
            sound.choose(self.native.snapshot('out'), 'Same name')
        self.assertEqual(self.calls, ['observe'] * 2)

    def test_native_id_reuse_and_server_restart_invalidate_held_selection(self):
        before = self.native.snapshot('out')['devices'][0]
        for change in ('serial', 'cookie'):
            with self.subTest(change=change):
                self.objects[2]['info']['props']['object.serial'] = 200
                self.core['info']['cookie'] = 12345
                if change == 'serial':
                    self.objects[2]['info']['props']['object.serial'] = 300
                else:
                    self.core['info']['cookie'] = 23456
                with self.assertRaises(sound.Refused):
                    sound.choose(self.native.snapshot('out'), before['ref'])

    def test_unplug_and_direction_changes_never_select_another_device(self):
        before = self.native.snapshot('out')['devices'][0]
        self.objects.pop(2)
        with self.assertRaises(sound.Refused):
            sound.choose(self.native.snapshot('out'), before['ref'])
        self.objects.append(node(11, 200, 'one', kind='Source'))
        with self.assertRaises(sound.Refused):
            sound.choose(self.native.snapshot('mic'), before['ref'])

    def test_label_changes_preserve_binding(self):
        before = self.native.snapshot('out')['devices'][0]
        self.objects[2]['info']['props']['node.description'] = 'Renamed by the native settings'
        after = sound.choose(self.native.snapshot('out'), before['ref'])
        self.assertEqual(sound.binding(before), sound.binding(after))
        self.assertNotEqual(before['name'], after['name'])

    def test_serial_is_64_bit_and_invalid_identities_fail_whole_discovery(self):
        self.objects[2]['info']['props']['object.serial'] = str(2 ** 63 + 123)
        self.assertEqual(self.native.snapshot('out')['devices'][0]['serial'], 2 ** 63 + 123)
        for value in (True, -1, 2 ** 64, '1\n', None):
            with self.subTest(value=value):
                self.objects[2]['info']['props']['object.serial'] = value
                with self.assertRaises(sound.Refused):
                    self.native.snapshot('out')

    def test_duplicate_native_ids_and_serials_are_not_silently_collapsed(self):
        self.objects[3]['id'] = 11
        with self.assertRaises(sound.Refused):
            self.native.snapshot('out')
        self.objects[3]['id'] = 12
        self.objects[3]['info']['props']['object.serial'] = 200
        with self.assertRaises(sound.Refused):
            self.native.snapshot('out')

    def test_policy_absence_differs_from_explicit_selection(self):
        automatic = self.native.snapshot('out')
        self.assertTrue(sound.choose(automatic, '@default')['default'])
        self.assertIsNone(automatic['policy'])
        self.metadata['metadata'].append({'subject': 0, 'key': 'default.configured.audio.sink',
            'type': 'Spa:String:JSON', 'value': {'name': 'one'}})
        manual = self.native.snapshot('out')
        self.assertEqual(automatic['devices'], manual['devices'])
        self.assertEqual(manual['policy'], {'name': 'one'})
        self.assertEqual(manual['policy_id'], 100)

    def test_foreign_policy_and_metadata_are_not_exported(self):
        self.metadata['metadata'].append({'subject': 0, 'key': 'arbitrary.metadata',
            'value': {'secret': 'synthetic-secret'}})
        snapshot = self.native.snapshot('out')
        self.assertNotIn('synthetic-secret', json.dumps(snapshot))
        self.metadata['metadata'].append({'subject': 0, 'key': 'default.configured.audio.sink',
            'type': 'Spa:String:JSON', 'value': {'name': 'one', 'unknown': 'synthetic-secret'}})
        with self.assertRaises(sound.Refused):
            self.native.snapshot('out')

    def test_missing_default_is_not_invented(self):
        self.metadata['metadata'].clear()
        snapshot = self.native.snapshot('out')
        self.assertEqual(len(snapshot['devices']), 2)
        with self.assertRaises(sound.Refused):
            sound.choose(snapshot, '@default')

    def test_stale_or_malformed_reference_never_becomes_a_label(self):
        for name in ('audio:' + 'f' * 64, 'audio:broken', 'id:11', 'audio:' + 'f' * 64 + '\n',
                     'AUDIO:' + 'f' * 64, 'Audio:broken', 'ID:11'):
            with self.subTest(name=name):
                self.objects[2]['info']['props']['node.description'] = name
                with self.assertRaises(sound.Refused):
                    sound.choose(self.native.snapshot('out'), name)

    def test_public_metadata_is_bounded_and_has_no_terminal_controls(self):
        self.objects[2]['info']['props'].update({'node.description': '\x1b\n\t\u202ehello' + 'x' * 600,
                                              'private.property': 'synthetic-secret'})
        row = sound.public(self.native.snapshot('out')['devices'][0])
        self.assertTrue(row['name'].startswith('hello'))
        self.assertLessEqual(len(row['name']), 512)
        self.assertNotIn('synthetic-secret', json.dumps(row))
        self.assertNotIn('native_id', row)

    def test_control_only_labels_never_shift_the_selection_fields(self):
        props = self.objects[2]['info']['props']
        props.update({'node.description': '\t\u202e ', 'node.nick': '\x1b\n'})
        row = sound.public(self.native.snapshot('out')['devices'][0])
        self.assertEqual(row['name'], 'one')
        props['node.name'] = '\t\u202e '
        row = sound.public(self.native.snapshot('out')['devices'][0])
        self.assertEqual(row['name'], 'Audio device')

    def test_native_mixer_level_is_not_replaced_by_the_first_channel(self):
        self.native.connection.volume = lambda _: {'level': .805, 'channels': [.4, .805], 'map': ['FL', 'FR'], 'muted': 0}
        state = self.native.state(self.native.snapshot('out')['devices'][0])
        self.assertEqual(state['level'], 81)
        self.assertEqual(state['volume'], {'channels': [.4, .805], 'map': ['FL', 'FR']})


class Pulse:
    endpoint = 'unix:/native/configured-audio'
    def __init__(self):
        self.info = {'cookie': 12345, 'out': 'one', 'mic': 'mic'}
        self.values = [{'native_id': 3, 'native_name': 'one', 'name': 'Same name', 'channels': [65536, 40000],
                        'channel_map': [1, 2], 'muted': 0, 'monitor': False},
                       {'native_id': 4, 'native_name': 'two', 'name': 'Same name', 'channels': [65536],
                        'channel_map': [0], 'muted': 0, 'monitor': False}]
        self.hook = lambda: None
        self.writes = []
        self.applies = True
    def server(self):
        return copy.deepcopy(self.info)
    def devices(self, direction):
        self.hook()
        return copy.deepcopy(self.values)
    def write(self, direction, index, field, value):
        self.writes.append((direction, index, field, value))
        if self.applies:
            row, = [row for row in self.values if row['native_id'] == index]
            row[field] = value
    def select(self, direction, name):
        self.writes.append((direction, name))
        if self.applies:
            self.info[direction] = name


class PulseAudio(unittest.TestCase):
    def setUp(self):
        self.connection = Pulse()
        self.native = sound.PulseAudio(self.connection)

    def test_duplicate_names_still_have_independent_native_indices(self):
        snapshot = self.native.snapshot('out')
        with self.assertRaises(sound.Refused):
            sound.choose(snapshot, 'Same name')
        for row in snapshot['devices']:
            self.assertEqual(sound.choose(snapshot, row['ref'])['native_id'], row['native_id'])
        self.assertEqual(snapshot['devices'][0]['channels'], [65536, 40000])

    def test_control_only_labels_keep_a_nonempty_native_selection_label(self):
        self.connection.values[0]['name'] = '\t\u202e '
        row = sound.public(self.native.snapshot('out')['devices'][0])
        self.assertEqual(row['name'], 'one')
        self.connection.values[0]['native_name'] = '\t\u202e '
        row = sound.public(self.native.snapshot('out')['devices'][0])
        self.assertEqual(row['name'], 'Audio device')

    def test_endpoint_and_server_restart_invalidate_old_indices(self):
        target = self.native.snapshot('out')['devices'][0]['ref']
        self.connection.endpoint = 'unix:/another/configured-audio'
        with self.assertRaises(sound.Refused):
            sound.choose(self.native.snapshot('out'), target)
        self.connection.endpoint = Pulse.endpoint
        self.connection.info['cookie'] = 23456
        with self.assertRaises(sound.Refused):
            sound.choose(self.native.snapshot('out'), target)

    def test_discovery_change_and_duplicate_native_indices_refuse(self):
        self.connection.hook = lambda: self.connection.info.update(cookie=23456)
        with self.assertRaises(sound.Refused):
            self.native.snapshot('out')
        self.connection.hook = lambda: None
        self.connection.values[1]['native_id'] = 3
        with self.assertRaises(sound.Refused):
            self.native.snapshot('out')

    def test_monitor_sources_are_not_microphones_and_defaults_are_native(self):
        self.connection.values[0]['monitor'] = True
        self.connection.values[1]['native_name'] = 'mic'
        snapshot = self.native.snapshot('mic')
        self.assertEqual(len(snapshot['devices']), 1)
        self.assertEqual(sound.choose(snapshot, '@default')['native_id'], 4)


class Operations(unittest.TestCase):
    def setUp(self):
        self.connection = Pulse()
        self.native = sound.PulseAudio(self.connection)
        self.audio = sound.Audio(self.native)
        self.rows = self.native.snapshot('out')['devices']
        self.target = self.rows[0]['ref']

    def test_prepare_is_read_only_and_write_is_bound_to_the_selected_index(self):
        plan = self.audio.prepare('out', self.rows[1]['ref'], 'level', 30)
        self.assertFalse(self.connection.writes)
        result = self.audio.change('out', self.rows[1]['ref'], 'level', 30, plan['before'])
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.connection.writes, [('out', 4, 'channels', [19661])])
        self.assertEqual(self.connection.values[0]['channels'], [65536, 40000])

    def test_external_volume_mute_default_and_server_changes_refuse_before_write(self):
        for field in ('volume', 'mute', 'default', 'cookie'):
            with self.subTest(field=field):
                self.setUp()
                plan = self.audio.prepare('out', self.target, 'level', 30)
                if field == 'volume':
                    self.connection.values[0]['channels'] = [30000, 30000]
                elif field == 'mute':
                    self.connection.values[0]['muted'] = 1
                else:
                    self.connection.info['out' if field == 'default' else 'cookie'] = 'two' if field == 'default' else 99999
                with self.assertRaises(sound.Refused):
                    self.audio.change('out', self.target, 'level', 30, plan['before'])
                self.assertFalse(self.connection.writes)

    def test_change_at_last_snapshot_refuses_before_dispatch(self):
        plan = self.audio.prepare('out', self.target, 'level', 30)
        calls = 0
        def replace():
            nonlocal calls
            calls += 1
            if calls == 2:
                self.connection.values[0]['native_id'] = 44
        self.connection.hook = replace
        with self.assertRaises(sound.Refused):
            self.audio.change('out', self.target, 'level', 30, plan['before'])
        self.assertFalse(self.connection.writes)

    def test_successful_native_exit_without_readback_is_unconfirmed(self):
        plan = self.audio.prepare('out', self.target, 'muted', 1)
        self.connection.applies = False
        with patch.object(sound.time, 'monotonic', side_effect=[10, 14]):
            with self.assertRaises(sound.Refused) as caught:
                self.audio.change('out', self.target, 'muted', 1, plan['before'])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(len(self.connection.writes), 1)

    def test_restore_keeps_channel_balance_and_unrelated_mute(self):
        before = self.audio.read('out', self.target)
        self.audio.change('out', self.target, 'level', 30, before)
        self.connection.values[0]['muted'] = 1
        restore = self.audio.read('out', self.target)
        result = self.audio.change('out', self.target, 'volume', before['state']['volume'], restore)
        self.assertEqual(result['state']['volume']['channels'], [65536, 40000])
        self.assertEqual(result['state']['muted'], 1)

    def test_changed_channel_map_prevents_recovery(self):
        before = self.audio.read('out', self.target)
        self.connection.values[0]['channel_map'] = [2, 1]
        current = self.audio.read('out', self.target)
        with self.assertRaises(sound.Refused):
            self.audio.change('out', self.target, 'volume', before['state']['volume'], current)
        self.assertFalse(self.connection.writes)

    def test_invalid_native_values_never_dispatch(self):
        before = self.audio.read('out', self.target)
        for op, value in (('level', True), ('level', -1), ('level', 101), ('muted', 'toggle'),
                          ('volume', {'channels': [1.5, 2], 'map': [1, 2]}), ('volume', {'channels': [float('nan'), 2], 'map': [1, 2]})):
            with self.subTest(op=op, value=value):
                with self.assertRaises(sound.Refused):
                    self.audio.change('out', self.target, op, value, before)
        self.assertFalse(self.connection.writes)

    def test_route_revalidates_old_and_new_selections_and_policy(self):
        before = self.audio.route('out')
        result = self.audio.select('out', self.rows[1]['ref'], before, {'name': 'two'})
        self.assertEqual(result['route']['selection']['ref'], self.rows[1]['ref'])
        self.assertEqual(self.connection.writes, [('out', 'two')])
        with self.assertRaises(sound.Refused):
            self.audio.select('out', self.target, before, {'name': 'one'})
        self.assertEqual(len(self.connection.writes), 1)

    def test_duplicate_native_policy_names_refuse_even_with_exact_reference(self):
        before = self.audio.route('out')
        self.connection.values[1]['native_name'] = 'one'
        with self.assertRaises(sound.Refused):
            self.audio.select('out', self.rows[1]['ref'], before, {'name': 'one'})
        self.assertFalse(self.connection.writes)

    def test_microphone_selection_recovers_a_native_monitor_default(self):
        self.connection.values[0]['monitor'] = True
        self.connection.info['mic'] = 'one'
        before = self.audio.route('mic')
        snapshot = self.native.snapshot('mic')
        target, = snapshot['devices']
        with self.assertRaises(sound.Refused):
            sound.choose(snapshot, before['selection']['ref'])
        changed = self.audio.select('mic', target['ref'], before, {'name': 'two'})
        restored = self.audio.select('mic', before['selection']['ref'], changed['route'], before['policy'], restore=True)
        self.assertEqual(restored['route'], before)
        self.assertEqual(self.connection.writes, [('mic', 'two'), ('mic', 'one')])

    def test_policy_name_reuse_cannot_redirect_recovery_to_a_replacement(self):
        before = self.audio.route('out')
        changed = self.audio.select('out', self.rows[1]['ref'], before, {'name': 'two'})
        self.connection.values[0]['native_name'] = 'renamed'
        replacement = copy.deepcopy(self.connection.values[0])
        replacement.update(native_id=5, native_name='one')
        self.connection.values.append(replacement)
        with self.assertRaises(sound.Refused):
            self.audio.select('out', before['selection']['ref'], changed['route'], before['policy'], restore=True)
        self.assertEqual(self.connection.writes, [('out', 'two')])


if __name__ == '__main__':
    unittest.main()
