#!/usr/bin/env python3
"""MPRIS identity, current-target, privacy and transition contracts."""
import copy
import importlib.util
import os
from pathlib import Path
import signal
import select
import socket
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import skipUnless
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('media', Path(__file__).resolve().parents[1] / 'lib/media.py')
media = importlib.util.module_from_spec(spec)
spec.loader.exec_module(media)


class Native(media.Players):
    def __init__(self):
        self.bus_id, self.deadline, self.cancelled = 'a' * 32, float('inf'), lambda: False
        self.owners = {media.ROOT + '.player.one': ':1.7', media.ROOT + '.player.two': ':1.8'}
        value = {'PlaybackStatus': 'Playing', 'CanControl': True, 'CanPlay': True,
                 'CanPause': True, 'CanGoNext': True, 'CanGoPrevious': True,
                 'Metadata': {'mpris:trackid': '/track/one', 'xesam:title': 'Identical title',
                              'xesam:artist': ['The same artist'], 'xesam:url': 'https://you@example.com/private?token=synthetic-secret',
                              'mpris:artUrl': 'https://example.com/private?token=synthetic-secret'}}
        self.values = {owner: copy.deepcopy(value) for owner in self.owners.values()}
        self.calls, self.writes = [], []
        self.directory = SimpleNamespace(get_dbus_method=lambda *args: lambda **kwargs: list(self.owners))
        self.hook = lambda *args: None
        self.change = True

    def owner(self, name):
        self.check()
        if name not in self.owners:
            raise media.Refused('the selected player disappeared')
        return self.owners[name]

    def call(self, owner, interface, method, *args):
        self.check()
        self.hook(owner, method)
        self.calls.append((owner, interface, method, args))
        if owner not in self.owners.values():
            raise media.Refused('native owner ended', 'unconfirmed')
        if method == 'GetAll':
            return copy.deepcopy(self.values[owner])
        self.writes.append((owner, method))
        if self.change:
            if method in ('Play', 'Pause', 'Stop'):
                self.values[owner]['PlaybackStatus'] = {'Play': 'Playing', 'Pause': 'Paused', 'Stop': 'Stopped'}[method]
            else:
                self.values[owner]['Metadata']['mpris:trackid'] = '/track/two'


class Contracts(unittest.TestCase):
    def setUp(self):
        self.native = Native()
        self.first, self.second = self.native.snapshot()

    def test_identical_display_names_preserve_unique_native_owners(self):
        self.assertEqual(self.first['title'], self.second['title'])
        self.assertNotEqual(self.first['id'], self.second['id'])
        result = self.native.act('pause', self.second['id'])
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.native.writes, [(':1.8', 'Pause')])
        self.assertEqual(self.native.values[':1.7']['PlaybackStatus'], 'Playing')

    def test_same_name_after_player_or_bus_restart_cannot_reuse_selection(self):
        self.native.owners[media.ROOT + '.player.one'] = ':1.99'
        with self.assertRaises(media.Refused):
            self.native.act('pause', self.first['id'])
        self.native.owners[media.ROOT + '.player.one'] = ':1.7'
        self.native.bus_id = 'b' * 32
        with self.assertRaises(media.Refused):
            self.native.act('pause', self.first['id'])
        self.assertFalse(self.native.writes)

    def test_replacement_between_last_check_and_dispatch_never_retargets_method(self):
        def replace(owner, method):
            if method == 'Pause':
                self.native.owners[media.ROOT + '.player.one'] = ':1.99'
        self.native.hook = replace
        with self.assertRaises(media.Refused):
            self.native.act('pause', self.first['id'])
        self.assertFalse(self.native.writes)
        self.assertEqual(self.native.calls[-1][0], ':1.7')

    def test_change_before_dispatch_refuses_toggle(self):
        reads = 0
        def changed(owner, method):
            nonlocal reads
            if method == 'GetAll':
                reads += 1
                if reads == 2:
                    self.native.values[owner]['PlaybackStatus'] = 'Paused'
        self.native.hook = changed
        with self.assertRaisesRegex(media.Refused, 'changed before dispatch'):
            self.native.act('toggle', self.first['id'])
        self.assertFalse(self.native.writes)

    def test_toggle_dispatches_one_explicit_state_change(self):
        self.native.act('toggle', self.first['id'])
        self.assertEqual(self.native.writes, [(':1.7', 'Pause')])
        self.native.act('toggle', self.first['id'])
        self.assertEqual(self.native.writes[-1], (':1.7', 'Play'))

    def test_readback_confirms_every_supported_operation(self):
        for action in media.ACTIONS:
            with self.subTest(action=action):
                native = Native()
                row = native.snapshot()[0]
                self.assertEqual(native.act(action, row['id'])['status'], 'succeeded')
                self.assertEqual(len(native.writes), 1)

    def test_noop_track_change_is_unconfirmed_and_never_retried(self):
        self.native.change = False
        clock = iter(range(1000))
        with patch.object(media.time, 'monotonic', side_effect=lambda: next(clock)), patch.object(media.time, 'sleep'):
            with self.assertRaises(media.Refused) as caught:
                self.native.act('next', self.first['id'])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(self.native.writes, [(':1.7', 'Next')])

    def test_owner_loss_during_readback_is_unconfirmed(self):
        def removed(owner, method):
            if method == 'GetAll' and self.native.writes:
                del self.native.owners[media.ROOT + '.player.one']
        self.native.hook = removed
        with self.assertRaises(media.Refused) as caught:
            self.native.act('pause', self.first['id'])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(len(self.native.writes), 1)

    def test_same_track_display_update_cannot_confirm_a_skip(self):
        self.native.change = False
        def changed(owner, method):
            if method == 'Next':
                self.native.values[owner]['Metadata']['xesam:title'] = 'Updated live title'
        self.native.hook = changed
        clock = iter(range(1000))
        with patch.object(media.time, 'monotonic', side_effect=lambda: next(clock)), patch.object(media.time, 'sleep'):
            with self.assertRaises(media.Refused) as caught:
                self.native.act('next', self.first['id'])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(self.native.writes, [(':1.7', 'Next')])

    def test_missing_native_track_never_uses_a_title_as_skip_identity(self):
        for track in ('', '/org/mpris/MediaPlayer2/TrackList/NoTrack', 'not/a/track'):
            with self.subTest(track=track):
                self.native.values[':1.7']['Metadata']['mpris:trackid'] = track
                with self.assertRaises(media.Refused):
                    self.native.act('next', self.first['id'])
                self.assertFalse(self.native.writes)

    def test_unsupported_or_changed_capability_never_dispatches(self):
        for key in ('CanControl', 'CanPause'):
            self.native.values[':1.7'][key] = False
            with self.assertRaises(media.Refused):
                self.native.act('pause', self.first['id'])
        self.assertFalse(self.native.writes)

    def test_invalid_operation_or_display_label_is_not_an_authority(self):
        for action, target in [('Quit', self.first['id']), ('pause', 'Identical title'), ('pause', 'player.one')]:
            with self.assertRaises(media.Refused):
                self.native.act(action, target)
        self.assertFalse(self.native.writes)

    def test_cancel_and_deadline_prevent_native_dispatch(self):
        self.native.cancelled = lambda: True
        with self.assertRaises(media.Refused) as caught:
            self.native.act('pause', self.first['id'])
        self.assertEqual(caught.exception.status, 'cancelled')
        self.native.cancelled = lambda: False
        self.native.deadline = 0
        with self.assertRaises(media.Refused):
            self.native.act('pause', self.first['id'])
        self.assertFalse(self.native.writes)

    def test_private_urls_and_control_sequences_never_reach_public_rows(self):
        self.native.values[':1.7']['Metadata']['xesam:title'] = 'Title\x1b\n\t\x00\u202e'
        row = self.native.read(self.first['id'])
        self.assertEqual(row['title'], 'Title')
        self.assertNotIn('synthetic-secret', str(row))
        self.assertNotIn('https://', str(row))

    def test_incomplete_native_state_never_reports_success(self):
        for key, value in [('PlaybackStatus', 'Broken'), ('CanPause', 'true'), ('Metadata', [])]:
            native = Native()
            native.values[':1.7'][key] = value
            with self.subTest(key=key), self.assertRaises(media.Refused):
                native.act('pause', self.first['id'])
            self.assertFalse(native.writes)


class PublicContracts(unittest.TestCase):
    def shell(self, body, env):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix='media-contract-') as folder:
            return subprocess.run(['sh', '-c', 'set -eu; REPO=$1; TMP=$2; TAB=$(printf "\\t"); . "$REPO/src/rows.sh"; . "$REPO/src/ask.sh"; ' + body,
                'media-contract', str(repo), folder], env={**os.environ, **env}, text=True, capture_output=True, timeout=10)

    def test_mcp_native_refusals_and_discovery_failures_keep_their_explanations(self):
        import json
        import shlex
        import shutil
        repo = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(repo / 'test'))
        from provider_acceptance import Providers, call, rpc
        fixture = Providers()
        fixture.setUp()
        try:
            home = fixture.home
            binaries = home / 'no-root'
            for name, content in {
                'playerctl': '#!/bin/sh\nexit 0\n',
                'uname': '#!/bin/sh\ncase $1 in -s) echo Linux ;; *) exec ' + shlex.quote(shutil.which('uname')) + ' "$@" ;; esac\n',
                'python3': '#!/bin/sh\ncase $1 in */lib/media.py) exec ' + shlex.join([sys.executable, str(repo / 'test/native_cli_fixture.py')]) +
                    ' "$@" ;; esac\nexec ' + shlex.quote(sys.executable) + ' "$@"\n',
            }.items():
                (binaries / name).write_text(content)
                (binaries / name).chmod(0o700)
            fixture.env.update(DBUS_SYSTEM_BUS_ADDRESS='unix:path=' + str(home / 'no-system'),
                               DBUS_SESSION_BUS_ADDRESS='unix:path=' + str(home / 'no-session'))
            (home / 'players').write_text('mpv\tmpv\tPlaying\t\tTitle\n')
            values = fixture.provider('media', rpc(1, 'resources/read', uri='spark-shell://media/rows'))
            target = json.loads(values[1]['result']['contents'][0]['text'])['rows'][1]['tool']['arguments']['player']
            (home / 'players.owners').write_text('{"mpv":":1.99999998"}')
            refused = fixture.provider('media', call(1, 'media_player', player=target, to='pause'))[1]['result']
            self.assertTrue(refused['isError'])
            self.assertEqual(refused['structuredContent']['status'], 'failed')
            self.assertIn('selected player changed', refused['content'][0]['text'])
            self.assertFalse((home / 'players.asked').exists())
            (home / 'players').write_text('mpv\tmpv\tInvalid\t\tTitle\n')
            values = fixture.provider('media', rpc(1, 'resources/read', uri='spark-shell://media/rows'))
            self.assertIn('native player state is incomplete', values[1]['result']['contents'][0]['text'])
        finally:
            fixture.doCleanups()

    def test_whole_plan_gate_rejects_known_native_failure_without_mutating(self):
        result = self.shell(r'''
HOME=$TMP; export HOME
STATE_DIR=$TMP; . "$REPO/src/media.sh"; . "$REPO/src/undo.sh"
panel_section_ok() { return 0; }
media_here() { return 0; }
media_native() { "$PYTHON" "$REPO/test/native_cli_fixture.py" "$REPO/lib/media.py" "$@"; }
printf 'mpv\tmpv\tPlaying\t\tTrack\n' > "$HOME/players"
printf '{"mpv":{"CanGoNext":false}}' > "$HOME/players.capabilities"
ref=$(media_native list | jq -r '.[0].id')
if want_gate media player "$ref to=next"; then exit 8; fi
[ ! -e "$HOME/players.asked" ]
want_gate media player "$ref to=pause"
[ ! -e "$HOME/players.asked" ]
printf '{"mpv":":1.99999999"}' > "$HOME/players.owners"
if want_gate media player "$ref to=pause"; then exit 9; fi
[ ! -e "$HOME/players.asked" ]
''', {'PYTHON': sys.executable})
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn('does not support this operation', result.stdout)
        self.assertIn('selected player changed', result.stdout)
        self.assertIn(' to=pause', result.stdout)

    def test_titles_keep_literal_backslashes_and_cannot_change_row_structure(self):
        import json
        native = Native()
        values = native.snapshot()[:1]
        values[0]['title'], values[0]['artist'] = r'One\Two|forged|date|suffix|key', ''
        result = self.shell(r'''
STATE_DIR=$TMP; . "$REPO/src/media.sh"
media_here() { return 0; }
media_native() { printf '%s' "$PLAYERS"; }
cut_chars() { cat; }
PANEL_DOT=dot
media_list | media_rows_of bar
''', {'PLAYERS': json.dumps(values)})
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [row.split('\t') for row in result.stdout.splitlines()]
        self.assertEqual(rows[0][1], values[0]['title'])
        self.assertTrue(all(len(row) == 4 for row in rows))
        for row in rows[1:]:
            self.assertEqual(row[3].count('|'), 1)
            self.assertIn(r'One\Two/forged/date/suffix/key', row[3])
            self.assertIn(values[0]['id'], row[2])

    def test_long_native_player_reference_fits_tool_schema_and_validator(self):
        import json
        target = 'media:' + 'a' * 32 + ':1.7:' + media.ROOT + '.' + 'x' * 232
        self.assertGreater(len(target), 256)
        self.assertIsNotNone(media.REFERENCE.fullmatch(target))
        result = self.shell('provide_person_ok() { return 1; }; tool_json media_player; tool_spec media_player; tool_args_bad "$ARGS"',
                            {'ARGS': json.dumps({'player': target, 'to': 'next'})})
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(json.loads(lines[0])['inputSchema']['properties']['player']['maxLength'], 512)
        self.assertEqual(lines[1:], [''])
        for bad in ('x' * 513, target + ' ', target + '\n'):
            result = self.shell('tool_spec media_player; tool_args_bad "$ARGS"', {'ARGS': json.dumps({'player': bad, 'to': 'pause'})})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('512 characters at most', result.stdout)

    def test_terminal_targets_preserve_long_references_and_ambiguous_labels(self):
        first = 'media:' + 'a' * 32 + ':1.7:' + media.ROOT + '.' + 'x' * 232
        second = first.replace(':1.7:', ':1.8:')
        result = self.shell(r'''
panel_brief_sections() { echo media; }
media_list() { printf 'mpv\tPlaying\tIdentical title\t%s\tpause,next\nmpv\tPlaying\tIdentical title\t%s\tpause,next\n' "$FIRST" "$SECOND"; }
want_name_rows > "$TMP/want.names"
cat "$TMP/want.names"
want_target_question media player "$FIRST to=pause" 'pause identical title'
if want_target_question media player "$FIRST to=pause" "pause $FIRST"; then exit 9; fi
want_target_question media player "$FIRST to=pause" "pause $SECOND"
want_target_question media player 'media:stale to=pause' 'pause identical title'
''', {'FIRST': first, 'SECOND': second})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('media_player\t' + first + '\tmpv / Identical title\tplayer', result.stdout)
        self.assertIn('media_player\t' + second + '\tmpv / Identical title\tplayer', result.stdout)
        self.assertEqual(result.stdout.count('which player'), 3, result.stdout)


@skipUnless(sys.platform == 'linux' and importlib.util.find_spec('dbus'), 'native Linux session bus binding')
class Lifetime(unittest.TestCase):
    def test_stalled_bus_startup_is_bounded_despite_inherited_signal_state(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted), tempfile.TemporaryDirectory() as folder:
                address = str(Path(folder) / 'bus')
                with socket.socket(socket.AF_UNIX) as listener:
                    listener.bind(address); listener.listen(1); listener.settimeout(3)
                    script = ('import importlib.util,signal,sys; '
                        's=importlib.util.spec_from_file_location("media",sys.argv[1]); '
                        'm=importlib.util.module_from_spec(s); s.loader.exec_module(m); '
                        'signal.signal(signal.SIGALRM,signal.SIG_IGN); signal.signal(signal.SIGTERM,signal.SIG_IGN); '
                        'signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM,signal.SIGTERM}); '
                        'm.lifetime(2); m.Players()')
                    process = subprocess.Popen([sys.executable, '-B', '-I', '-c', script, str(Path(media.__file__))],
                        env={**os.environ, 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=' + address},
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    try:
                        peer, _ = listener.accept()
                        with peer:
                            peer.settimeout(3)
                            self.assertTrue(peer.recv(128), 'the real native bus authentication started')
                            if interrupted:
                                process.terminate()
                            process.wait(timeout=3)
                            self.assertEqual(process.returncode, -signal.SIGTERM if interrupted else -signal.SIGALRM)
                    finally:
                        if process.poll() is None:
                            process.kill()
                        process.wait(timeout=3)

    def test_requesting_host_loss_ends_stalled_native_bus_startup(self):
        with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as listener:
            address = str(Path(folder) / 'bus')
            listener.bind(address); listener.listen(1); listener.settimeout(3)
            child = ('import importlib.util,sys; s=importlib.util.spec_from_file_location("media",sys.argv[1]); '
                     'm=importlib.util.module_from_spec(s); s.loader.exec_module(m); m.lifetime(); m.Players()')
            host = ('import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-B","-I","-c",sys.argv[1],sys.argv[2]],'
                    'stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); '
                    'print(p.pid,flush=True); time.sleep(30)')
            process = subprocess.Popen([sys.executable, '-B', '-I', '-c', host, child, str(Path(media.__file__))],
                env={**os.environ, 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=' + address},
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            pid = descriptor = None
            try:
                pid = int(process.stdout.readline())
                descriptor = os.pidfd_open(pid)
                peer, _ = listener.accept()
                with peer:
                    peer.settimeout(3); self.assertTrue(peer.recv(128))
                    process.kill(); process.wait(timeout=3)
                    def alive():
                        return not select.select([descriptor], [], [], 0)[0]
                    end = time.monotonic() + 2
                    while alive() and time.monotonic() < end:
                        time.sleep(.02)
                    self.assertFalse(alive(), 'a dead requesting host cannot leave a bus reader alive')
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=3); process.stdout.close()
                if descriptor is not None:
                    try:
                        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    os.close(descriptor)


if __name__ == '__main__':
    unittest.main()
