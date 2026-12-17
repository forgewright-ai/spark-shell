#!/usr/bin/env python3
"""Draw a sound's picture aside: sound_job.py OUT FILE TOOL...

TOOL draws FILE into a folder of the job's own. The picture is moved to OUT whole or is
not there. However the job ends, its tool ends with it and the folder goes.

This was a shell's job. A stop that came just after the shell forked was taken by the
copy, which still had the shell's own traps: the stop was lost and the tool drew on, or
on Fedora the copy ran for good (three CI rows on 2026-12-17). Here TERM is held from the
first line and read in one place, and the tool starts with it at its default.
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HELD = {signal.SIGTERM, signal.SIGCHLD}


def ready():
    """In the copy that becomes the tool: a stop held since the fork ends it here."""
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, HELD)


def end(tool):
    """The tool gets a moment to end at TERM, then it is killed."""
    tool.terminate()
    until = time.monotonic() + 0.5
    while tool.poll() is None and time.monotonic() < until:
        time.sleep(0.02)
    if tool.poll() is None:
        tool.kill()
    tool.wait()


def main(argv):
    if len(argv) < 4:
        return 2
    signal.pthread_sigmask(signal.SIG_BLOCK, HELD)
    for held in HELD:   # a signal left ignored by the starter would never be read
        signal.signal(held, lambda *_: None)
    out, name, command = argv[1], argv[2], argv[3:]
    folder = tempfile.mkdtemp(prefix="spark-sound.")
    try:
        try:
            tool = subprocess.Popen(
                command + ["--vo-image-outdir=" + folder, "--", name],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=ready,
            )
        except OSError:
            return 127
        while tool.poll() is None:
            if signal.sigwait(HELD) == signal.SIGTERM:
                end(tool)
                return 143
        try:
            # beside OUT first, so that a reader never sees half a picture
            shutil.move(os.path.join(folder, "00000001.png"), out + ".new")
            os.replace(out + ".new", out)
        except OSError:
            return 1
        return 0
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
