#!/usr/bin/env python3
"""Native audio proof using private PipeWire, D-Bus and policy daemons.

Run on Linux with PipeWire and WirePlumber 0.5 installed. The policy-only
profile discovers no hardware. No daemon or configuration is left behind.
The optional argument selects a checkout's spark-shell executable.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import signal
import sys
import tempfile
import time
import wave

if sys.platform != 'linux' or sys.flags.optimize:
    raise RuntimeError('native audio assertions require Linux and must remain enabled')

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("program", nargs="?", type=Path, default=Path(__file__).resolve().parents[1] / "spark-shell")
parser.add_argument("--spark", type=Path, help="also execute a compound request through this local planner, then undo it")
args = parser.parse_args()
program = str(args.program.resolve())
with tempfile.TemporaryDirectory(prefix='spark-shell-audio-native-') as temp:
    home = Path(temp)
    for name in ('run', 'config', 'state', 'data', 'cache', 'bin'):
        (home / name).mkdir(mode=0o700)
    for name in ('sudo', 'doas'):
        path = home / 'bin' / name
        path.write_text('#!/bin/sh\nexit 1\n')
        path.chmod(0o700)
    env = dict(os.environ, HOME=temp, XDG_RUNTIME_DIR=str(home/'run'), XDG_CONFIG_HOME=str(home/'config'),
               XDG_STATE_HOME=str(home/'state'), XDG_DATA_HOME=str(home/'data'), XDG_CACHE_HOME=str(home/'cache'),
               PATH=str(home/'bin')+':'+os.environ['PATH'], PIPEWIRE_REMOTE='pipewire-0', SPARK_SHELL_NO_APPLY='1',
               PIPEWIRE_CONFIG_DIR='/usr/share/pipewire', WIREPLUMBER_CONFIG_DIR='/usr/share/wireplumber',
               DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(home/'no-system-bus'), PULSE_SERVER='unix:'+str(home/'no-pulse'))
    for name in ('SWAYSOCK', 'WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SPARK_SHELL_AUTH_FD', 'PIPEWIRE_CONFIG_NAME', 'PIPEWIRE_CONFIG_PREFIX', 'WIREPLUMBER_CONFIG_NAME'):
        env.pop(name, None)
    children = []
    logs = []
    parent, libc = os.getpid(), ctypes.CDLL(None, use_errno=True)
    def child_lifetime():
        if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
            os._exit(1)
        owned = {signal.SIGALRM, signal.SIGTERM, signal.SIGHUP, signal.SIGINT}
        for number in owned:
            signal.signal(number, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, owned)
        signal.setitimer(signal.ITIMER_REAL, 120)
    def start(argv):
        log = open(home / ('process-%d.log' % len(children)), 'w+')
        logs.append(log)
        child = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, preexec_fn=child_lifetime)
        children.append(child)
        return child
    def run(*argv):
        result = subprocess.run(argv, env=env, text=True, capture_output=True, timeout=20)
        if result.returncode:
            raise AssertionError((argv, result.returncode, result.stdout, result.stderr))
        return result.stdout
    def call(name, arguments, section='out'):
        packets = [{'jsonrpc':'2.0','id':0,'method':'initialize','params':{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'native-proof','version':'0'}}},
                   {'jsonrpc':'2.0','method':'notifications/initialized'},
                   {'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':arguments}}]
        proc = subprocess.run([program,'provide',section], env=env, input=''.join(json.dumps(x)+'\n' for x in packets), text=True, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        return next(json.loads(line)['result'] for line in proc.stdout.splitlines() if json.loads(line).get('id') == 1)
    def audio(backend, action, target=None, payload=None, succeeds=True, direction='out'):
        command = [sys.executable, '-I', str(Path(program).parent/'lib/sound.py'), backend, action, direction]
        if target is not None:
            command.append(target)
        result = subprocess.run(command, env=env, text=True, input=json.dumps(payload) if payload is not None else '',
                                capture_output=True, timeout=18)
        observed = None
        if (result.returncode == 0) != succeeds and action == 'change':
            observed = audio(backend, 'read', target, direction=direction)
        assert (result.returncode == 0) == succeeds, (backend, action, result.returncode, result.stdout, result.stderr, observed)
        return json.loads(result.stdout)
    def initialize_node(serial):
        # PipeWire 1.4.2's uninitialized converter omits Props notifications
        # (#4610, fixed in 1.4.10). Initialize this exact private null sink with
        # finite synthetic silence; production readback remains unchanged.
        silence = home/'silence.wav'
        with wave.open(str(silence), 'wb') as output:
            output.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
            output.writeframes(bytes(48000 * 4))
        run('pw-play', '--target', str(serial), '-P', '{ node.dont-fallback=true node.dont-reconnect=true }', str(silence))
    try:
        start(['dbus-daemon','--session','--nofork','--address=unix:path='+str(home/'bus')])
        env['DBUS_SESSION_BUS_ADDRESS']='unix:path='+str(home/'bus')
        start(['pipewire'])
        end=time.monotonic()+10
        while not (home/'run/pipewire-0').exists() and time.monotonic()<end:
            time.sleep(.05)
        assert (home/'run/pipewire-0').exists(), 'private PipeWire did not start'
        start(['wireplumber','--profile','policy'])
        run('pw-cli','create-node','adapter','{ factory.name=support.null-audio-sink node.name=arc-fixture node.description="Arc Fixture" media.class=Audio/Sink object.linger=true session.suspend-timeout-seconds=0 audio.position=[ FL FR ] }')
        end=time.monotonic()+10
        while 'arc-fixture' not in run('wpctl','status','-n') and time.monotonic()<end:
            time.sleep(.1)
        status=run('wpctl','status')
        assert 'Arc Fixture' in status, status
        node = next(obj for obj in json.loads(run('pw-dump'))
                    if obj.get('info', {}).get('props', {}).get('node.name') == 'arc-fixture')
        initialize_node(node['info']['props']['object.serial'])
        initial=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@').strip()
        end=time.monotonic()+5
        while not initial.startswith('Volume:') and time.monotonic()<end:
            time.sleep(.1)
            initial=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@').strip()
        assert initial.startswith('Volume:'), 'the private default sink did not become readable'
        print(run(sys.executable, '-I', str(Path(__file__).resolve().with_name('audio_lifetime.py'))).strip())
        run(program,'panel','out','level','45')
        assert '0.45' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        result=call('out_level',{'level':30})
        assert not result['isError'], result
        undo=result['structuredContent']['undo']
        result=call(undo['name'],undo['arguments'])
        assert not result['isError'],result
        assert '0.45' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        changed=call('out_level',{'level':30})
        undo=changed['structuredContent']['undo']
        run('wpctl','set-volume','@DEFAULT_AUDIO_SINK@','55%')
        refused=call(undo['name'],undo['arguments'])
        assert refused['isError'],refused
        assert '0.55' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        start(['pipewire-pulse'])
        env['PULSE_SERVER'] = 'unix:' + str(home/'run/pulse/native')
        end = time.monotonic() + 10
        while not (home/'run/pulse/native').exists() and time.monotonic() < end:
            time.sleep(.05)
        assert (home/'run/pulse/native').exists()
        print(run(sys.executable, '-I', str(Path(__file__).resolve().with_name('audio_probe.py'))).strip())
        run('pw-cli', 'create-node', 'adapter', '{ factory.name=support.null-audio-sink node.name=arc-second node.description="Arc Fixture" media.class=Audio/Sink object.linger=true session.suspend-timeout-seconds=0 audio.position=[ FL FR ] }')
        second = next(obj for obj in json.loads(run('pw-dump'))
                      if obj.get('info', {}).get('props', {}).get('node.name') == 'arc-second')
        initialize_node(second['info']['props']['object.serial'])
        for backend in ('wpctl', 'pactl'):
            print('native audio backend: ' + backend, flush=True)
            rows = audio(backend, 'list')
            assert len(rows) == 2 and rows[0]['name'] == rows[1]['name']
            selected, = [row for row in rows if not row['default']]
            target = selected['ref']
            before = audio(backend, 'read', target)
            plan = audio(backend, 'prepare', target, {'operation': 'level', 'value': 37})
            changed = audio(backend, 'change', target, {'operation': 'level', 'value': 37, 'before': plan['before']})
            assert changed['state']['level'] == 37 and changed['status'] == 'succeeded'
            muted = audio(backend, 'change', target, {'operation': 'muted', 'value': 1, 'before': audio(backend, 'read', target)})
            assert muted['state']['muted'] == 1
            restored = audio(backend, 'change', target, {'operation': 'volume', 'value': before['state']['volume'],
                                                        'before': audio(backend, 'read', target)})
            assert restored['state']['level'] == before['state']['level'] and restored['state']['muted'] == 1
            audio(backend, 'change', target, {'operation': 'muted', 'value': before['state']['muted'],
                                            'before': audio(backend, 'read', target)})
            route = audio(backend, 'route')
            choice = audio(backend, 'choice', target)
            picked = audio(backend, 'select', target, {'before': route, 'policy': {'name': choice['native_name']}})
            assert picked['route']['selection']['ref'] == target
            back = audio(backend, 'select', route['selection']['ref'], {'before': picked['route'], 'policy': route['policy'], 'restore': True})
            assert back['route']['selection'] == route['selection'] and back['route']['policy'] == route['policy']
            remote = env.pop('PIPEWIRE_REMOTE') if backend == 'pactl' else None
            try:
                changed = call('out_use', {'name': target})
                assert not changed['isError'], changed
                assert audio(backend, 'route')['selection']['ref'] == target
                undo = changed['structuredContent']['undo']
                restored = call(undo['name'], undo['arguments'])
                assert not restored['isError'], restored
                assert audio(backend, 'route')['selection'] == route['selection']
                changed = call('out_level', {'level': 33})
                assert not changed['isError'], changed
                assert audio(backend, 'read')['state']['level'] == 33
                undo = changed['structuredContent']['undo']
                assert not call(undo['name'], undo['arguments'])['isError']
            finally:
                if remote is not None:
                    env['PIPEWIRE_REMOTE'] = remote
        old = next(row for row in audio('wpctl', 'snapshot')['devices'] if row['native_id'] == second['id'])
        run('pw-cli', 'destroy', str(second['id']))
        refused = audio('wpctl', 'read', old['ref'], succeeds=False)
        assert refused['status'] == 'failed'
        print('PASS: native PipeWire/PulseAudio duplicate labels, exact references, independent volume/mute, channel recovery, selection policy restoration and unplug refusal; synthetic null devices')
        saved_env = dict(env)
        env.pop('PIPEWIRE_REMOTE')
        env['PULSE_SERVER'] = 'unix:' + str(home/'pulse-direct')
        try:
            start(['pulseaudio', '-n', '--daemonize=no', '--exit-idle-time=-1', '--use-pid-file=no', '--disable-shm=yes',
                '--load=module-native-protocol-unix socket=' + str(home/'pulse-direct') + ' auth-anonymous=true',
                '--load=module-null-sink sink_name=one sink_properties=device.description=SameName',
                '--load=module-null-sink sink_name=two sink_properties=device.description=SameName',
                '--load=module-null-source source_name=microphone description=FixtureMic'])
            end = time.monotonic() + 10
            while not (home/'pulse-direct').exists() and time.monotonic() < end:
                time.sleep(.05)
            assert (home/'pulse-direct').exists(), 'the private PulseAudio daemon did not start'
            rows = audio('pactl', 'list')
            assert len(rows) == 2 and rows[0]['name'] == rows[1]['name']
            target = next(row['ref'] for row in rows if not row['default'])
            before = audio('pactl', 'route')
            changed = call('out_use', {'name': target})
            assert not changed['isError'], changed
            assert audio('pactl', 'route')['selection']['ref'] == target
            undo = changed['structuredContent']['undo']
            assert not call(undo['name'], undo['arguments'])['isError']
            assert audio('pactl', 'route')['selection'] == before['selection']
            run('pactl', 'set-default-source', 'one.monitor')
            mic_before = audio('pactl', 'route', direction='mic')
            microphone, = audio('pactl', 'list', direction='mic')
            picked_mic = call('mic_use', {'name': microphone['ref']}, 'mic')
            assert not picked_mic['isError'], picked_mic
            for direction in ('out', 'mic'):
                before = audio('pactl', 'read', direction=direction)
                changed = call(direction + '_level', {'level': 41}, direction)
                assert not changed['isError'], changed
                assert audio('pactl', 'read', direction=direction)['state']['level'] == 41
                muted = call(direction + '_mute', {}, direction)
                assert not muted['isError'], muted
                undo = changed['structuredContent']['undo']
                assert not call(undo['name'], undo['arguments'], direction)['isError']
                observed = audio('pactl', 'read', direction=direction)['state']
                assert observed['level'] == before['state']['level'] and observed['muted'] == 1
                undo = muted['structuredContent']['undo']
                assert not call(undo['name'], undo['arguments'], direction)['isError']
            assert not audio('pactl', 'status', direction='mic')['live']
            recording = start(['parec', '--device=microphone', '--raw'])
            end = time.monotonic() + 5
            while not audio('pactl', 'status', direction='mic')['live'] and time.monotonic() < end:
                time.sleep(.05)
            assert audio('pactl', 'status', direction='mic')['live']
            recording.terminate(); recording.wait(timeout=5)
            assert not audio('pactl', 'status', direction='mic')['live']
            undo = picked_mic['structuredContent']['undo']
            assert not call(undo['name'], undo['arguments'], 'mic')['isError']
            assert audio('pactl', 'route', direction='mic') == mic_before
            print('PASS: separate native PulseAudio daemon, exact MCP output/microphone controls, recording indicator and monitor-default recovery; synthetic null devices')
        finally:
            env.clear(); env.update(saved_env)
        if args.spark:
            env.update(PATH=str(args.spark.resolve().parent)+':'+env['PATH'], SPARK_HISTORY='off',
                       SPARK_MEMORY='off', SPARK_KNOWLEDGE='off', SPARK_FORGE='off')
            run(program,'want','Set output volume to 35 percent, then mute the output sound.')
            observed=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
            assert '0.35' in observed and '[MUTED]' in observed, observed
            run(program,'panel','undo','all')
            restored=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
            assert '0.55' in restored and '[MUTED]' not in restored, restored
        print(json.dumps({'private_runtime':True,'hardware_monitoring':False,'initial':initial,'cli_level':45,'mcp_level':30,'verified_undo':45,'external_level_preserved':55,'local_planner_execution_and_undo':bool(args.spark),'result':'passed'}))
    except BaseException:
        for log in logs:
            log.flush(); log.seek(0)
            sys.stderr.write(log.read()[-2500:])
        raise
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait()
        for log in logs:
            log.close()
