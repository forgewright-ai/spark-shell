#!/usr/bin/env python3
"""MPRIS controls against two real mpv instances on a private session bus.

Synthetic local audio and mpv's null audio/video outputs never reach hardware.
This is native application evidence, not physical audio evidence.
"""
import json
import ctypes
import os
from pathlib import Path
import subprocess
import signal
import sys
import tempfile
import time
import wave

REPO = Path(__file__).resolve().parents[1]


def until(read, accepts, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = read()
        if accepts(result):
            return result
        time.sleep(.1)
    raise AssertionError('native media did not reach the expected state')


def main():
    if sys.flags.optimize or sys.platform != 'linux':
        raise RuntimeError('native media assertions must remain enabled')
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        raise RuntimeError('supply the installed native mpv MPRIS plugin')
    plugin = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix='spark-media-') as folder:
        base = Path(folder)
        for name in ('run', 'config', 'state', 'cache', 'data'):
            (base / name).mkdir(mode=0o700)
        env = {**os.environ, 'HOME': folder, 'XDG_RUNTIME_DIR': str(base / 'run'),
               'XDG_CONFIG_HOME': str(base / 'config'), 'XDG_STATE_HOME': str(base / 'state'),
               'XDG_CACHE_HOME': str(base / 'cache'), 'XDG_DATA_HOME': str(base / 'data'),
               'SPARK_SHELL_NO_APPLY': '1', 'TMPDIR': folder,
               'DBUS_SESSION_BUS_ADDRESS': 'unix:path=' + str(base / 'bus'),
               'DBUS_SYSTEM_BUS_ADDRESS': 'unix:path=' + str(base / 'no-system'),
               'PULSE_SERVER': 'unix:' + str(base / 'no-pulse'), 'PIPEWIRE_REMOTE': str(base / 'no-pipewire')}
        for name in ('DISPLAY', 'WAYLAND_DISPLAY', 'SWAYSOCK', 'I3SOCK'):
            env.pop(name, None)
        paths = []
        for name in ('one', 'two'):
            path = base / (name + '.wav')
            with wave.open(str(path), 'wb') as output:
                output.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
                output.writeframes(b'\0\0' * 8000 * 120)
            paths.append(str(path))
        children = []
        parent, libc = os.getpid(), ctypes.CDLL(None, use_errno=True)
        def child_lifetime():
            if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
                os._exit(1)
            owned = {signal.SIGALRM, signal.SIGTERM, signal.SIGHUP, signal.SIGINT}
            for number in owned:
                signal.signal(number, signal.SIG_DFL)
            signal.pthread_sigmask(signal.SIG_UNBLOCK, owned)
            signal.setitimer(signal.ITIMER_REAL, 120)
        def launch(args):
            process = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=child_lifetime)
            children.append(process)
            return process
        def players():
            return cli('list')
        def cli(*args, succeeds=True):
            result = subprocess.run([sys.executable, '-B', '-I', str(REPO / 'lib/media.py'), *args],
                env=env, stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=15)
            assert (result.returncode == 0) == succeeds, (args[0], result.returncode, result.stdout, result.stderr)
            return json.loads(result.stdout)
        def player():
            return launch(['mpv', '--no-config', '--load-scripts=no', '--script=' + plugin,
                '--ao=null', '--vo=null', '--pause=yes', '--idle=yes', '--keep-open=yes',
                '--force-media-title=Identical title', '--', *paths])
        def provider(method, params):
            messages = [dict(jsonrpc='2.0', id=0, method='initialize', params=dict(protocolVersion='2025-06-18',
                capabilities={}, clientInfo=dict(name='native-media-proof', version='1'))),
                dict(jsonrpc='2.0', method='notifications/initialized'),
                dict(jsonrpc='2.0', id=1, method=method, params=params)]
            result = subprocess.run([str(REPO / 'spark-shell'), 'provide', 'media'], env=env, text=True,
                input=''.join(json.dumps(m) + '\n' for m in messages), capture_output=True, timeout=30)
            assert result.returncode == 0, result.stderr
            response, = [json.loads(line)['result'] for line in result.stdout.splitlines() if json.loads(line).get('id') == 1]
            return response
        def mcp(target, action, succeeds=True):
            response = provider('tools/call', dict(name='media_player', arguments=dict(player=target, to=action)))
            assert bool(response.get('isError')) != succeeds, response
            if not succeeds:
                assert response['structuredContent']['status'] == 'failed' and response['structuredContent']['receipt']
            return response
        try:
            launch(['dbus-daemon', '--session', '--nofork', '--address=' + env['DBUS_SESSION_BUS_ADDRESS']])
            until(lambda: (base / 'bus').exists(), bool)
            one, two = player(), player()
            rows = until(players, lambda rows: len(rows) == 2 and all(r['state'] == 'Paused' for r in rows))
            first, second = rows
            resource = provider('resources/read', {'uri': 'spark-shell://media/rows'})
            controls = json.loads(resource['contents'][0]['text'])['rows']
            tools = [row['tool'] for row in controls if row['tool'] is not None]
            assert {tool['arguments']['player'] for tool in tools} == {first['id'], second['id']}
            assert all(tool['name'] == 'media_player' for tool in tools)
            assert len({row['id'] for row in controls}) == len(controls)
            assert first['id'] != second['id'] and first['title'] == second['title']
            assert cli('play', second['id'])['status'] == 'succeeded'
            assert cli('show', first['id'])['state'] == 'Paused'
            mcp(second['id'], 'pause')
            assert cli('show', second['id'])['state'] == 'Paused'
            mcp(second['id'], 'play')
            assert cli('show', first['id'])['state'] == 'Paused'
            assert cli('pause', second['id'])['state'] == 'Paused'
            mcp(second['id'], 'toggle')
            assert cli('show', second['id'])['state'] == 'Playing'
            assert cli('next', second['id'])['status'] == 'succeeded'
            assert cli('previous', second['id'])['status'] == 'succeeded'
            mcp(second['id'], 'next'); mcp(second['id'], 'previous'); mcp(second['id'], 'stop')
            assert cli('show', second['id'])['state'] == 'Stopped'
            import dbus
            bus = dbus.bus.BusConnection(env['DBUS_SESSION_BUS_ADDRESS'])
            try:
                pid = int(bus.call_blocking('org.freedesktop.DBus', '/org/freedesktop/DBus',
                    'org.freedesktop.DBus', 'GetConnectionUnixProcessID', 's', (':' + first['id'].split(':')[2],), timeout=3))
            finally:
                bus.close()
            assert pid in (one.pid, two.pid)
            owner_process = one if pid == one.pid else two
            owner_process.terminate(); owner_process.wait(timeout=5)
            assert cli('pause', first['id'], succeeds=False)['status'] == 'failed'
            mcp(first['id'], 'pause', succeeds=False)
            player()
            replaced = until(players, lambda values: len(values) == 2)
            assert first['id'] not in {row['id'] for row in replaced}
            assert cli('pause', first['id'], succeeds=False)['status'] == 'failed'
            print('PASS: native mpv duplicate titles, exact-player CLI/MCP controls, play/pause/toggle/next/previous/stop, replacement refusal and private-session cleanup; synthetic audio, null outputs', flush=True)
        finally:
            for process in reversed(children):
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=3)


if __name__ == '__main__':
    main()
