#!/usr/bin/env python3
"""The keep of an exhibition as a job (lib/archive_job.py): `spark-shell theme keep NAME`, how far it is, and its stop.

Nothing is fetched or checked here: the command a person types does both. How far it is comes from what stands in the
exhibitions' folder: the works in place, and what was fetched of the next one.
"""
import os
import shutil
import signal
import subprocess
import time

import archive

LOOK_EVERY = 0.5   # seconds between two looks at how far it is


def size_of(folder):
    total = 0
    for top, _, files in os.walk(folder):
        for name in files:
            try:
                total += os.lstat(os.path.join(top, name)).st_size
            except OSError:
                pass   # put in place between the two looks
    return total


def so_far(folder, sizes):
    """Bytes here of the works asked for: {NAME: BYTES}, each whole once it is in place."""
    done = sum(size for work, size in sizes.items() if os.path.isdir(os.path.join(folder, 'works', work)))
    new = os.path.join(folder, '.new')   # the next one: what git fetched of it, then its files written out
    coming = next((work for work in sizes if os.path.isdir(os.path.join(new, work))), None)
    return done + min(sizes[coming], max(size_of(os.path.join(new, 'fetch.git')), size_of(os.path.join(new, coming)))) if coming else done


def removed(folder):
    """What a stopped keep was writing, gone: git may still be ending, and write once more."""
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        time.sleep(0.05)
        if not os.path.isdir(folder):
            return


def keep(command, name, folder, works, progress):
    """Run it to its end. WORKS are its WORK:BYTES not here yet. A refusal carries the command's own last line."""
    sizes = {work: int(size) for work, _, size in (w.partition(':') for w in works)}
    total = sum(sizes.values())
    done = 0   # it never goes back: between two works, one is neither coming nor in place
    with subprocess.Popen(['sh', command, 'theme', 'keep', name], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace') as run:
        try:
            while True:
                try:
                    said = run.communicate(timeout=LOOK_EVERY)[0]
                    break
                except subprocess.TimeoutExpired:
                    done = max(done, so_far(folder, sizes))
                    progress(done, total)
            if run.returncode != 0:
                progress(done, total)   # a stop ends the command too: one whose error Python dropped is taken here, not said as a failure
        except BaseException:
            # a stop: the whole group, git with it, since the session's end signals this process alone; then what it was writing goes
            os.killpg(os.getpgrp(), signal.SIGTERM)
            run.wait()
            removed(os.path.join(folder, '.new'))
            raise
    if run.returncode != 0:
        last = (said.strip().splitlines() or ['it ended without finishing'])[-1]
        raise archive.Refused('%s', last.partition(': ')[2] if last.startswith('spark-shell') else last)
    progress(total, total)
    return {'made': '', 'files': len(sizes)}
