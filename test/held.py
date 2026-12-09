#!/usr/bin/env python3
"""held.py CMD... -- run CMD beside a pipe held open at descriptors 8, 9 and 12,
where a dialog host keeps its three. CI's linux row runs the whole suite under
it, so every start the suite makes is made beside descriptors a starter must
not hand on (#135). Their names are not set: SPARK_SHELL_LIFETIME_FD is a
protocol, not a label (lib/mcp_input.py waits on it), and a host that never
ends is not what the suite's providers are written for. The named case is the
suite's own apart test. CMD's status is this script's; alone, it runs its own
case."""
import os
import subprocess
import sys


def main(argv):
    if not argv:   # its own case, as the gate and CI's lint run it: the child finds a pipe at each of the three
        code = "import os, stat, sys; sys.exit(0 if all(stat.S_ISFIFO(os.fstat(f).st_mode) for f in (8, 9, 12)) else 1)"
        status = main([sys.executable, "-I", "-c", code])
        print("held: a command finds a pipe at 8, 9 and 12" if status == 0 else "  FAIL held: no pipe at 8, 9 or 12 in the command")
        return status
    r, w = os.pipe()
    for fd in (8, 9, 12):
        os.dup2(r, fd)
    try:
        return subprocess.run(argv, pass_fds=(8, 9, 12)).returncode
    except OSError as e:
        sys.stderr.write("held.py: %s: %s\n" % (argv[0], e.strerror))
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
