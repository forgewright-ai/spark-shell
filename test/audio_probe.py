#!/usr/bin/env python3
"""Native server discovery under the private audio proof, with no autostart."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

if sys.platform != 'linux' or sys.flags.optimize:
    raise RuntimeError('native audio assertions require Linux and must remain enabled')
repo = Path(__file__).resolve().parents[1]
active_server = os.environ['PULSE_SERVER']
with tempfile.TemporaryDirectory(prefix='spark-audio-probe-') as directory:
    home = Path(directory)
    for name in ('bin', 'run', '.config/pulse', 'proc/asound'):
        (home / name).mkdir(parents=True, mode=0o700)
    marker = home / 'started'
    for name in ('pulseaudio', 'dbus-launch', 'dbus-daemon', 'pactl'):
        path = home / 'bin' / name
        path.write_text('#!/bin/sh\nprintf unexpected >> "$HOME/started"\nexit 1\n')
        path.chmod(0o700)
    for name in ('wpctl', 'amixer'):
        path = home / 'bin' / name
        path.write_text('#!/bin/sh\nexit 1\n')
        path.chmod(0o700)
    (home / 'proc/asound/cards').write_text(' 0 [Fixture]: private fixture\n')
    env = dict(os.environ, HOME=directory, XDG_RUNTIME_DIR=str(home / 'run'),
               XDG_CONFIG_HOME=str(home / '.config'), PATH=str(home / 'bin') + ':' + os.environ['PATH'])
    for key in ('PIPEWIRE_REMOTE', 'PULSE_SERVER', 'PULSE_CLIENTCONFIG', 'PULSE_CONFIG_PATH', 'DISPLAY',
                'DBUS_SESSION_BUS_ADDRESS', 'DBUS_SYSTEM_BUS_ADDRESS'):
        env.pop(key, None)
    config = home / '.config/pulse/client.conf'
    base_config = 'autospawn = yes\ndaemon-binary = ' + str(home / 'bin/pulseaudio') + '\n'
    config.write_text(base_config)
    def probe(extra=None, success=True):
        result = subprocess.run([sys.executable, '-I', str(repo / 'lib/sound.py'), 'pactl', 'probe', 'out'],
                                env=dict(env, **(extra or {})), text=True, capture_output=True, timeout=5)
        assert (result.returncode == 0) == success, (result.returncode, result.stdout)
        assert not marker.exists(), 'discovery started a native service or command'
        return json.loads(result.stdout)
    def selected(extra=None):
        script = '. "$1/src/sound.sh"; bar_timeout() { timeout 3 "$@"; }; BAR_PROC=$HOME/proc; snd_tool'
        result = subprocess.run(['sh', '-c', script, 'audio-probe', str(repo)],
                                env=dict(env, REPO=str(repo), **(extra or {})), text=True, capture_output=True, timeout=5)
        assert result.returncode == 0, result.stderr
        assert not marker.exists()
        return result.stdout.strip()
    assert probe({'PULSE_SERVER': active_server})['status'] == 'available'
    missing = 'unix:' + str(home / 'missing')
    assert probe({'PULSE_SERVER': missing}, success=False)['status'] == 'unconfirmed'
    assert selected({'PULSE_SERVER': missing}) == 'pactl'
    assert selected({'PULSE_SERVER': ''}) == 'pactl'
    assert selected({'PULSE_CLIENTCONFIG': ''}) == 'pactl'
    assert selected({'PIPEWIRE_REMOTE': 'unavailable-fixture'}) == 'wpctl'
    assert selected({'PIPEWIRE_REMOTE': ''}) == 'wpctl'
    config.write_text(base_config + 'default-server = ' + active_server + '\n')
    assert probe()['status'] == 'available'
    assert selected() == 'pactl'
    config.write_text(base_config + 'default-server = ' + missing + '\n')
    assert probe(success=False)['status'] == 'unconfirmed'
    assert selected() == 'pactl'
    config.write_text(base_config)
    assert probe()['status'] == 'absent'
    assert selected() == 'alsa'
    # A reachable server stalled before authentication is not absence.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stalled:
        stalled.bind(str(home / 'stalled'))
        stalled.listen(4)
        config.write_text(base_config + 'default-server = unix:' + str(home / 'stalled') + '\n')
        assert probe(success=False)['status'] == 'unconfirmed'
        assert selected() == 'pactl'
    assert not marker.exists()
print('PASS: native Pulse configuration, unavailable endpoints, bounded stalled authentication and automatic ALSA fallback; no daemon or bus autostart')
