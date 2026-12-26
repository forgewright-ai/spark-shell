#!/usr/bin/env python3
"""several.py N -- the commands on stdin, one a line, N at a time (ci.yml's savers job).

A command's output is printed whole when it ends, with its seconds and what still runs, so a hang is named by the last
line. The failed ones are named at the end, and the exit is 1. A line runs with no shell; what follows a # is a comment.

several.py                its own cases
"""
import concurrent.futures
import shlex
import subprocess
import sys
import threading
import time


def one(words):
    start = time.monotonic()
    try:
        done = subprocess.run(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return done.returncode, done.stdout, time.monotonic() - start
    except OSError as why:
        return 127, ("%s\n" % why).encode(), time.monotonic() - start


def several(lines, wide, out):
    """The commands that failed, by name, in the order they were given."""
    commands = [words for words in (shlex.split(line, comments=True) for line in lines) if words]
    lock, on, bad = threading.Lock(), [], {}

    def run(at):
        name = " ".join(commands[at])
        with lock:
            on.append(name)
        code, said, seconds = one(commands[at])
        with lock:
            on.remove(name)
            if code:
                bad[at] = name
            out.write(b"== %s: %s, %d s%s\n%s" % (name.encode(), b"ok" if not code else b"FAILED, exit %d" % code, seconds,
                      b"; still on: " + ", ".join(on).encode() if on else b"", said if said.endswith(b"\n") or not said else said + b"\n"))
            out.flush()

    with concurrent.futures.ThreadPoolExecutor(wide) as pool:
        for job in [pool.submit(run, at) for at in range(len(commands))]:
            job.result()
    if not commands:
        out.write(b"several: no command on stdin\n")
        return ["nothing"]
    out.write(b"several: %d ran, %d failed%s\n" % (len(commands), len(bad), b": " + "; ".join(bad[at] for at in sorted(bad)).encode() if bad else b""))
    return [bad[at] for at in sorted(bad)]


def self_test():
    import io
    py = shlex.quote(sys.executable) + " -I -c "
    cases = []

    def said(lines, wide=2):
        out = io.BytesIO()
        start = time.monotonic()
        return several(lines, wide, out), out.getvalue().decode(), time.monotonic() - start

    bad, text, _ = said([py + "'print(1)'   # a word", "", "# none", py + "'print(2)'"])
    cases.append(("two that pass, a comment and an empty line", bad == [] and "several: 2 ran, 0 failed\n" in text))
    bad, text, _ = said([py + "'raise SystemExit(3)'", py + "'print(2)'", "/no/such/program"])
    cases.append(("each that failed is named, and the others run", len(bad) == 2 and "FAILED, exit 3" in text and "FAILED, exit 127" in text and "3 ran, 2 failed" in text))
    bad, text, took = said([py + "'import time; time.sleep(1)'"] * 4, 4)
    cases.append(("four side by side", bad == [] and took < 3.5))
    bad, text, _ = said([py + "'import time; time.sleep(1.5); print(9)'", py + "'print(8)'"])
    cases.append(("an output whole, and what still runs named", "8\n== " in text and "still on: " in text.split("8\n")[0]))
    cases.append(("no command is no pass", said([])[0] != []))
    for name, good in cases:
        print("  %s  several: %s" % ("ok " if good else "FAIL", name))
    return 0 if all(good for _, good in cases) else 1


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(self_test())
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or not 1 <= int(sys.argv[1]) <= 16:
        sys.exit(__doc__.strip().splitlines()[0])
    sys.exit(1 if several(sys.stdin, int(sys.argv[1]), sys.stdout.buffer) else 0)
