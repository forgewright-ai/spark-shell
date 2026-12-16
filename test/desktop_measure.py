#!/usr/bin/env python3
"""Compare desktop costs on Linux in the existing proof's bwrap fence.

Uses installed dependencies and explicit component binaries; installation
means an isolated `spark-shell on`, without package downloads. Responsiveness
is a section request through the CLI until its Wayland title changes, with
visibility checked afterward. This is not a frame-time benchmark. No LLM runs.
"""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'test'))
from desk import Desktop, fenced  # noqa: E402


def usage(desktop):
    samples = []
    for pid in desktop.ours():
        try:
            values = Path('/proc/%d/stat' % pid).read_text().rsplit(') ', 1)[1].split()
            samples.append(((pid, values[19]), sum(map(int, values[11:13])), int(values[21]), Path('/proc/%d/comm' % pid).read_text().strip()))
        except (OSError, ValueError, IndexError):
            pass
    return {'ticks':{v[0]:v[1] for v in samples}, 'rss_kib':sum(v[2] for v in samples)*os.sysconf('SC_PAGE_SIZE')//1024,
            'processes':len(samples), 'names':sorted(v[3] for v in samples)}


def idle(desktop):
    time.sleep(3)
    previous = usage(desktop)['ticks']
    ticks = 0
    start = time.monotonic()
    # Count each process's own CPU, never waited-child time that moves from
    # an exited child to its parent. Sampling can miss very short processes.
    while time.monotonic()-start < 5:
        time.sleep(.05)
        after = usage(desktop)
        for key, value in after['ticks'].items():
            ticks += max(0, value-previous.get(key, 0))
        previous = after['ticks']
    elapsed = time.monotonic()-start
    after.pop('ticks')
    after['sampled_cpu_percent'] = round(100*ticks/os.sysconf('SC_CLK_TCK')/elapsed, 3)
    after['seconds'] = round(elapsed, 3)
    return after


def measure(tree, builds, output):
    fenced(whole=True)
    desktop = Desktop(tree, builds, output, screens=((1440, 1000, 'normal'),))
    run = desktop.sh
    installation = []
    def timed(*argv, **kwargs):
        start = time.monotonic()
        result = run(*argv, **kwargs)
        if tuple(argv[-2:]) == ('terminal', '--yes'):
            installation.append(round(time.monotonic()-start, 3))
        return result
    desktop.sh = timed
    try:
        desktop.start()
        resting = idle(desktop)
        started = time.monotonic()
        desktop.shell('desktop', 'home', 'notes')
        desktop.until(desktop.dialog, 'dialog opens')
        opened = round(1000*(time.monotonic()-started), 2)
        desktop.home_seen()
        changes = []
        for section in ('files', 'notes')*3:
            title = desktop.dialog()['name']
            started = time.monotonic()
            desktop.shell('desktop', 'home', section)
            deadline = time.monotonic()+10
            while (desktop.dialog() or {}).get('name') in (None, title):
                if time.monotonic() >= deadline:
                    raise RuntimeError('section did not change')
                time.sleep(.02)
            changes.append(round(1000*(time.monotonic()-started), 2))
            desktop.home_seen()
        return dict(install_seconds=installation, idle_desktop=resting, dialog_open_ms=opened,
                    section_ms=changes, section_median_ms=statistics.median(changes), idle_dialog=idle(desktop))
    finally:
        desktop.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tree', type=Path)
    for name in ('dialog','bar','winpad','wallpaper'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--inside', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    tree = args.tree.resolve()
    builds = {name:getattr(args, name).resolve() for name in ('dialog','bar','winpad','wallpaper')}
    if args.inside:
        print(json.dumps(measure(tree, builds, args.inside), indent=2))
        return 0
    with tempfile.TemporaryDirectory(prefix='spark-shell-desktop-measure-') as temp:
        command = ['bwrap','--die-with-parent','--new-session','--unshare-pid','--unshare-net','--unshare-ipc','--unshare-uts',
                   '--ro-bind','/','/','--proc','/proc','--dev','/dev','--tmpfs','/run','--tmpfs','/tmp','--tmpfs','/var/tmp','--tmpfs','/home']
        for path in dict.fromkeys([tree, REPO, *builds.values()]):
            command += ['--ro-bind', str(path), str(path)]
        command += ['--bind',temp,temp,'--chdir',temp,'--clearenv','--setenv','PATH','/usr/local/bin:/usr/bin:/bin:/usr/sbin',
                    '--setenv','LANG','C.UTF-8','--setenv','SPARK_SHELL_FENCE','desk',
                    'python3','-I',str(REPO/'test/desktop_measure.py'),str(tree),'--inside',temp+'/desk']
        for name, path in builds.items():
            command += ['--'+name,str(path)]
        return subprocess.run(command, timeout=180).returncode


if __name__ == '__main__':
    sys.exit(main())
