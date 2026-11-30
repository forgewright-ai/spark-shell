#!/usr/bin/env python3
"""Manual provider baseline: isolated HOME, no desktop or privileged tools.

Run this same file against a pristine checkout and the candidate on an idle
machine. RSS includes the whole provider process tree. CPU is sampled from
/proc on Linux; it is reported as unavailable elsewhere. No LLM is called.
"""
import argparse
import json
import os
from pathlib import Path
import select
import statistics
import subprocess
import tempfile
import time


def cpu(tree):
    try:
        ticks = sum(sum(map(int, Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[11:13])) for pid in tree)
        return ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None


def processes(root):
    lines = subprocess.check_output(["ps", "-eo", "pid=,ppid=,rss=,comm="], text=True).splitlines()
    records = {}
    for line in lines:
        pid, parent, rss, name = line.split(None, 3)
        records[int(pid)] = (int(parent), int(rss), name)
    keep = {root}
    while True:
        new = keep | {pid for pid, (parent, _, _) in records.items() if parent in keep}
        if new == keep:
            return {pid: records[pid] for pid in keep if pid in records}
        keep = new


class Client:
    def __init__(self, program, env):
        self.process = subprocess.Popen([str(program), "provide", "notes"], env=env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.counter = 0

    def send(self, method, params):
        self.counter += 1
        self.process.stdin.write(json.dumps(dict(jsonrpc="2.0", id=self.counter, method=method, params=params)) + "\n")
        self.process.stdin.flush()
        while select.select([self.process.stdout], [], [], 10)[0]:
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("provider ended")
            response = json.loads(line)
            if response.get("id") == self.counter:
                return response
        raise TimeoutError("provider did not answer within ten seconds")

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise
        finally:
            self.process.stdout.close()


def describe(items):
    return dict(median=round(statistics.median(items), 2),
                p95=round(sorted(items)[int(.95 * (len(items) - 1))], 2), samples=len(items))


def measure(program, env, count, idle):
    startup, ping, listing, usage = [], [], [], []
    for _ in range(count):
        started = time.perf_counter()
        client = Client(program, env)
        try:
            client.send("initialize", dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="benchmark", version="0")))
            startup.append((time.perf_counter() - started) * 1000)
            client.process.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
            client.process.stdin.flush()
            client.send("ping", {})
            time.sleep(.2)
            tree = processes(client.process.pid)
            before = cpu(tree)
            idle_start = time.monotonic()
            time.sleep(idle)
            after = cpu(tree)
            elapsed = time.monotonic() - idle_start
            usage.append(dict(processes=len(tree), rss_kib=sum(row[1] for row in tree.values()),
                              cpu_percent=None if before is None or after is None else round(100 * (after - before) / elapsed, 3),
                              idle_seconds=round(elapsed, 3), names=sorted(row[2] for row in tree.values())))
            for _ in range(5):
                for method, samples in (("ping", ping), ("tools/list", listing)):
                    start = time.perf_counter()
                    client.send(method, {})
                    samples.append((time.perf_counter() - start) * 1000)
        finally:
            client.close()
    return dict(startup_ms=describe(startup), ping_ms=describe(ping), discovery_ms=describe(listing), idle=usage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--idle-seconds", type=float, default=2)
    args = parser.parse_args()
    if args.samples < 1 or args.idle_seconds <= 0:
        parser.error("samples and idle-seconds must be positive")
    with tempfile.TemporaryDirectory(prefix="spark-shell-measure-") as temp:
        home = Path(temp)
        bins = home / "bin"
        bins.mkdir()
        for name in ("sudo", "doas", "brew", "wpctl", "pactl", "amixer", "systemctl", "dbus-send"):
            path = bins / name
            path.write_text("#!/bin/sh\nexit 1\n")
            path.chmod(0o700)
        (home / "run").mkdir(mode=0o700)
        env = dict(os.environ, HOME=temp, XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(home / "state"),
                   XDG_DATA_HOME=str(home / "data"), XDG_CACHE_HOME=str(home / "cache"), XDG_RUNTIME_DIR=str(home / "run"),
                   PATH=str(bins) + os.pathsep + os.environ["PATH"], SPARK_SHELL_NO_APPLY="1")
        for key in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "SPARK_SHELL_AUTH_FD"):
            env.pop(key, None)
        print(json.dumps(measure(args.program.resolve(), env, args.samples, args.idle_seconds), indent=2))


if __name__ == "__main__":
    main()
