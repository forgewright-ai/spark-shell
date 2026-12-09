#!/usr/bin/env python3
"""Start a program with none of its starter's descriptors: apart.py apart|here CMD...

Every descriptor past 2 is closed, the three names a dialog's host gives its provider
leave the environment, and with the word apart the program leads a session of its own.
The program takes this process's place, so its pid is the one the starter holds.
"""
import os
import sys

NAMES = ("SPARK_SHELL_AUTH_FD", "SPARK_SHELL_AUTH_AGENT_FD", "SPARK_SHELL_LIFETIME_FD")


def main(argv):
    if len(argv) < 3 or argv[1] not in ("apart", "here"):
        return 2
    try:
        held = [int(name) for name in os.listdir("/proc/self/fd" if os.path.isdir("/proc/self/fd") else "/dev/fd")]
    except (OSError, ValueError):
        held = range(3, 4096)
    for fd in held:
        if fd > 2:
            try:
                os.close(fd)
            except OSError:
                pass
    for name in NAMES:
        os.environ.pop(name, None)
    if argv[1] == "apart":
        try:
            os.setsid()
        except OSError:
            pass
    try:
        os.execvp(argv[2], argv[2:])
    except OSError:
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv))
