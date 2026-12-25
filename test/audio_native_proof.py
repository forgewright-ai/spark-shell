#!/usr/bin/env python3
"""Manual native audio proof using private PipeWire, D-Bus and policy daemons.

Run on Linux with PipeWire and WirePlumber 0.5 installed. The policy-only
profile discovers no hardware, and SPARK_SHELL_PROC hides the machine's ALSA
cards, so nothing here reaches a real device. No daemon or configuration is
left behind.
The optional argument selects a checkout's spark-shell executable.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time


def mounts_under(root, mountinfo):
    """(mount point, type) of each mount inside ROOT in /proc/self/mountinfo's text, deepest first."""
    root = root.rstrip('/') + '/'
    found = []
    for line in mountinfo.splitlines():
        fields = line.split(' ')
        if '-' not in fields[6:] or len(fields) < 5:
            continue
        point = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), fields[4])
        if point.startswith(root):
            found.append((point, fields[fields.index('-', 6) + 1]))
    return sorted(found, key=lambda m: m[0].count('/'), reverse=True)


def unmount_own(root):
    """Lazily unmount the FUSE mounts left inside ROOT, and only there (#377): gvfsd, started on the private bus,
    mounts gvfs-fuse in the private runtime folder, and once the bus ends that mount is dead (Errno 107) and stops
    the folder's removal. Each is said, so a run's log shows what was left."""
    try:
        with open('/proc/self/mountinfo') as f:
            text = f.read()
    except OSError:
        return
    tool = shutil.which('fusermount3') or shutil.which('fusermount')
    for point, kind in mounts_under(root, text):
        if tool and kind.startswith('fuse'):
            done = subprocess.run([tool, '-uz', point], capture_output=True, text=True).returncode == 0
            sys.stderr.write('audio proof: %s its own %s mount %s\n' % ('unmounted' if done else 'could not unmount', kind, point))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("program", nargs="?", type=Path, default=Path(__file__).resolve().parents[1] / "spark-shell")
parser.add_argument("--spark", type=Path, help="also execute a compound request through this local planner, then undo it")
args = parser.parse_args()
program = str(args.program.resolve())
with tempfile.TemporaryDirectory(prefix='spark-shell-audio-native-') as temp:
    home = Path(temp)
    for name in ('run', 'config', 'state', 'data', 'cache', 'bin', 'proc'):
        (home / name).mkdir(mode=0o700)
    for name in ('sudo', 'doas'):
        path = home / 'bin' / name
        path.write_text('#!/bin/sh\nexit 1\n')
        path.chmod(0o700)
    env = dict(os.environ, HOME=temp, XDG_RUNTIME_DIR=str(home/'run'), XDG_CONFIG_HOME=str(home/'config'),
               XDG_STATE_HOME=str(home/'state'), XDG_DATA_HOME=str(home/'data'), XDG_CACHE_HOME=str(home/'cache'),
               PATH=str(home/'bin')+':'+os.environ['PATH'], PIPEWIRE_REMOTE='pipewire-0', SPARK_SHELL_NO_APPLY='1',
               PIPEWIRE_CONFIG_DIR='/usr/share/pipewire', WIREPLUMBER_CONFIG_DIR='/usr/share/wireplumber',
               DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(home/'no-system-bus'), PULSE_SERVER='unix:'+str(home/'no-pulse'), SPARK_SHELL_PROC=str(home/'proc'))
    for name in ('SWAYSOCK', 'WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SPARK_SHELL_AUTH_FD', 'PIPEWIRE_CONFIG_NAME', 'PIPEWIRE_CONFIG_PREFIX', 'WIREPLUMBER_CONFIG_NAME'):
        env.pop(name, None)
    children = []
    logs = []
    def start(argv):
        log = open(home / ('process-%d.log' % len(children)), 'w+')
        logs.append(log)
        child = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        children.append(child)
        return child
    def run(*argv):
        result = subprocess.run(argv, env=env, text=True, capture_output=True, timeout=20)
        if result.returncode:
            raise AssertionError((argv, result.returncode, result.stdout, result.stderr))
        return result.stdout
    def call(name, arguments):
        packets = [{'jsonrpc':'2.0','id':0,'method':'initialize','params':{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'native-proof','version':'0'}}},
                   {'jsonrpc':'2.0','method':'notifications/initialized'},
                   {'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':arguments}}]
        proc = subprocess.run([program,'provide','output'], env=env, input=''.join(json.dumps(x)+'\n' for x in packets), text=True, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        return next(json.loads(line)['result'] for line in proc.stdout.splitlines() if json.loads(line).get('id') == 1)
    try:
        start(['dbus-daemon','--session','--nofork','--address=unix:path='+str(home/'bus')])
        env['DBUS_SESSION_BUS_ADDRESS']='unix:path='+str(home/'bus')
        start(['pipewire'])
        end=time.monotonic()+10
        while not (home/'run/pipewire-0').exists() and time.monotonic()<end:
            time.sleep(.05)
        assert (home/'run/pipewire-0').exists(), 'private PipeWire did not start'
        start(['wireplumber','--profile','policy'])
        run('pw-cli','create-node','adapter','{ factory.name=support.null-audio-sink node.name=arc-fixture node.description="Arc Fixture" media.class=Audio/Sink object.linger=true audio.position=[ FL FR ] }')
        end=time.monotonic()+10
        while 'arc-fixture' not in run('wpctl','status','-n') and time.monotonic()<end:
            time.sleep(.1)
        status=run('wpctl','status')
        assert 'Arc Fixture' in status, status
        before=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@').strip()
        end=time.monotonic()+5
        while not before.startswith('Volume:') and time.monotonic()<end:
            time.sleep(.1)
            before=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@').strip()
        assert before.startswith('Volume:'), 'the private default sink did not become readable'
        run(program,'panel','output','volume','45')
        assert '0.45' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        result=call('output_volume',{'volume':30})
        assert not result['isError'], result
        undo=result['structuredContent']['undo']
        result=call(undo['name'],undo['arguments'])
        assert not result['isError'],result
        assert '0.45' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        changed=call('output_volume',{'volume':30})
        undo=changed['structuredContent']['undo']
        run('wpctl','set-volume','@DEFAULT_AUDIO_SINK@','55%')
        refused=call(undo['name'],undo['arguments'])
        assert refused['isError'],refused
        assert '0.55' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        if args.spark:   # while the fixture plays at 55%: the steps below leave none
            env.update(PATH=str(args.spark.resolve().parent)+':'+env['PATH'], SPARK_HISTORY='off',
                       SPARK_MEMORY='off', SPARK_KNOWLEDGE='off', SPARK_FORGE='off')
            run(program,'want','Set output volume to 35 percent, then mute the output sound.')
            observed=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
            assert '0.35' in observed and '[MUTED]' in observed, observed
            run(program,'panel','undo','all')
            restored=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
            assert '0.55' in restored and '[MUTED]' not in restored, restored
        # the page's steps, as the volume keys take them
        page=run(program,'panel','output')
        assert 'output     louder\toutput adjust 5' in page and 'output     quieter\toutput adjust -5' in page, page
        assert run(program,'panel','output','adjust','5').strip()=='output volume 60%'
        # a level another mixer set above 100: a step up keeps it, a step down lowers it
        run('wpctl','set-volume','@DEFAULT_AUDIO_SINK@','1.2')
        run(program,'bar','volume','up')
        assert '1.20' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        run(program,'bar','volume','down')
        assert '1.15' in run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@')
        # a second output: picked from the list by the row's own tool, and taken back by its receipt
        run('pw-cli','create-node','adapter','{ factory.name=support.null-audio-sink node.name=arc-phones node.description="Arc Phones" media.class=Audio/Sink object.linger=true audio.position=[ FL FR ] }')
        end=time.monotonic()+10
        while 'Arc Phones' not in run(program,'panel','output') and time.monotonic()<end:
            time.sleep(.1)
        row=next(line for line in run(program,'panel','output').splitlines() if line.startswith('○') and 'Arc Phones' in line)
        picked=call('output_use',{'name':row.split('\toutput use ')[1]})
        assert not picked['isError'], picked
        assert '* ' in next(line for line in run('wpctl','status').splitlines() if 'Arc Phones' in line), run('wpctl','status')
        back=call(picked['structuredContent']['undo']['name'],picked['structuredContent']['undo']['arguments'])
        assert not back['isError'], back
        assert '* ' in next(line for line in run('wpctl','status').splitlines() if 'Arc Fixture' in line), run('wpctl','status')
        # what records: a stream on the mic shows on its page while it runs
        run('pw-cli','create-node','adapter','{ factory.name=support.null-audio-sink node.name=arc-mic node.description="Arc Mic" media.class=Audio/Source/Virtual object.linger=true audio.position=[ FL FR ] }')
        end=time.monotonic()+10
        while 'Arc Mic' not in run(program,'panel','microphone') and time.monotonic()<end:
            time.sleep(.1)
        recorder=start(['pw-record','--target','arc-mic','/dev/null'])
        end=time.monotonic()+10
        while 'recording' not in run(program,'panel','microphone') and time.monotonic()<end:
            time.sleep(.1)
        assert 'recording' in run(program,'panel','microphone'), run(program,'panel','microphone')
        recorder.terminate(); recorder.wait(timeout=5)
        # unplugged: the default goes to what is left, and with nothing left, Dummy Output is no device to pick
        ids={o['info']['props'].get('node.name'):o['id'] for o in json.loads(run('pw-dump')) if o.get('type')=='PipeWire:Interface:Node'}
        run('pw-cli','destroy',str(ids['arc-fixture']))
        end=time.monotonic()+10
        while 'Arc Fixture' in run(program,'panel','output') and time.monotonic()<end:
            time.sleep(.1)
        assert run(program,'panel','output').splitlines()[0].startswith('output     Arc Phones'), run(program,'panel','output')
        run('pw-cli','destroy',str(ids['arc-phones']))
        end=time.monotonic()+10
        while 'Arc Phones' in run(program,'panel','output') and time.monotonic()<end:
            time.sleep(.1)
        assert run(program,'panel','output').splitlines()==['output     no device','  output     no output device\toutput show'], run(program,'panel','output')
        assert subprocess.run([program,'bar','volume','up'],env=env,capture_output=True,timeout=20).returncode!=0
        print(json.dumps({'private_runtime':True,'hardware_monitoring':False,'initial':before,'cli_level':45,'mcp_level':30,'verified_undo':45,'external_level_preserved':55,'page_steps':True,'above_100_kept':True,'output_picked_and_undone':True,'recording_seen':True,'unplug_and_dummy':True,'local_planner_execution_and_undo':bool(args.spark),'result':'passed'}))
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
        unmount_own(os.path.realpath(temp))
