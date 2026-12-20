#!/usr/bin/env python3
"""memory_proof.py GUARD [USER] -- the memory guard under real pressure, in a cgroup of its own.

Run as root, which makes the cgroup; everything in it, the guard and spark-shell run as USER (nobody by default).
A cgroup with memory.max 256 MB and no swap holds two stand-ins, copies of python3 run as sway and foot, each saying
the time twenty times a second and each first in the kernel's own rank (oom_score_adj 1000), so only the keep
list saves them, and a hog that allocates until it is stopped. GUARD, the build to prove, is started by spark-shell
itself (desktop memory start) with spark-shell's own keep list, pointed at that cgroup, and its lines go through
spark-shell to a notify-send stand-in. Three hogs, one after another:

  polite    ends at SIGTERM
  stubborn  takes a little more at SIGTERM, so memory stays under the floor and above half of it, and stays:
            SIGKILL two seconds later
  greedy    ignores SIGTERM and goes on allocating: SIGKILL under half the floor

and a fourth that lets go of its memory at SIGTERM and runs on: memory is back by itself, so it is not killed and
no notification says it was stopped.

For each: the hog is stopped before the cgroup's memory.events counts an oom or an oom_kill, the stand-ins live and
neither is silent for 2 seconds (goal 1), memory is available at the stop and back above the floor within 5 seconds
(goal 2), and the notification is sent within 2 seconds of the stop (goal 3). The guard's resident size at rest is
under 2 MB (goal 4). The timings are printed, and added to $GITHUB_STEP_SUMMARY where there is one.

Where no cgroup can be made (no root, a read-only /sys/fs/cgroup, no memory controller) the proof says skipped
and why, and exits 0; with MEMORY_PROOF_REQUIRED=1, as in CI, skipped is a failure.

  memory_proof.py --hog MANNER CGROUP UID GID       a hog's own process
"""
import os
import pwd
import resource
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CGROUPS = "/sys/fs/cgroup"
LIMIT = 256 * 1024 * 1024
FLOOR = LIMIT // 20
HOG_STEP = 1024 * 1024      # a hog allocates this much
HOG_PAUSE = 1 / 16          # this often: 16 MB a second, a tenth of the floor between two looks of the guard
STUBBORN_MORE = 2            # the steps the stubborn hog takes after SIGTERM: what the kernel then frees of itself does not lift memory above the floor
BEAT = 0.05
SAMPLE = 0.01               # the sampler looks this often
LOCK_LIMIT = 1024 * 1024    # the most a process may lock where the limit is the smallest met (Void's): less than the guard maps
CODE_LEAST_KB = 512         # the guard's code is more than this: locked, it shows in VmLck
MANNERS = ("polite", "stubborn", "greedy")
RELENTING = "relenting"     # the fourth: it lets go at SIGTERM and lives


def become(name, cgroup, uid, gid):
    """This process as the proof wants it: in the cgroup, by that name, the user's and no more root's."""
    with open(os.path.join(cgroup, "cgroup.procs"), "w") as procs:
        procs.write(str(os.getpid()))
    with open("/proc/self/comm", "w") as comm:   # before root is dropped: after it, the file is root's still
        comm.write(name)
    os.setgroups([])
    os.setgid(int(gid))
    os.setuid(int(uid))


def hog(manner, *place):
    become(manner, *place)
    told = []

    def on_term(*_):
        print(time.time(), flush=True)
        if manner == "polite":
            os._exit(0)
        told.append(True)

    signal.signal(signal.SIGTERM, on_term)
    held, more = [], 0
    while True:
        if manner == RELENTING and told:
            held.clear()
        elif manner != "stubborn" or not told or more < STUBBORN_MORE:
            held.append(bytearray(b"x") * HOG_STEP)
            more += bool(told)
        time.sleep(HOG_PAUSE)


class Skipped(Exception):
    pass


class Cgroup:
    """A cgroup of the proof's own, limited to LIMIT with no swap."""

    def __init__(self):
        self.path = os.path.join(CGROUPS, "spark-guard-proof-%d" % os.getpid())
        if os.geteuid() != 0:
            raise Skipped("not root: a cgroup takes root to make")
        try:
            os.mkdir(self.path)
        except OSError as error:
            raise Skipped("no cgroup can be made under %s: %s" % (CGROUPS, error))
        if not os.path.exists(self.file("memory.max")):
            os.rmdir(self.path)
            raise Skipped("the cgroup has no memory controller (%s/cgroup.subtree_control: %s)" % (CGROUPS, read(CGROUPS + "/cgroup.subtree_control").strip()))
        try:
            self.write("memory.max", LIMIT)
            if os.path.exists(self.file("memory.swap.max")):
                self.write("memory.swap.max", 0)
        except BaseException:
            os.rmdir(self.path)   # nothing is in it yet
            raise

    def file(self, name):
        return os.path.join(self.path, name)

    def write(self, name, value):
        with open(self.file(name), "w") as handle:
            handle.write(str(value))

    def available(self):
        return LIMIT - int(read(self.file("memory.current")))

    def events(self):
        return dict(line.split() for line in read(self.file("memory.events")).splitlines())

    def remove(self):
        for pid in read(self.file("cgroup.procs")).split():
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
        for _ in range(50):
            try:
                os.rmdir(self.path)
                return
            except OSError:
                time.sleep(0.1)


def read(path):
    with open(path) as handle:
        return handle.read()


class Sampler(threading.Thread):
    """The cgroup's available memory, a hundred times a second: (time, bytes)."""

    def __init__(self, cgroup):
        super().__init__(daemon=True)
        self.cgroup, self.samples, self.running = cgroup, [], True

    def run(self):
        while self.running:
            self.samples.append((time.time(), self.cgroup.available()))
            time.sleep(SAMPLE)


class Beats(threading.Thread):
    """The times a stand-in said, read from its pipe."""

    def __init__(self, process):
        super().__init__(daemon=True)
        self.process, self.times = process, []

    def run(self):
        for line in self.process.stdout:
            self.times.append(float(line))

    def longest_silence(self, start, end):
        times = [start] + [t for t in self.times if start <= t <= end] + [end]
        return max(b - a for a, b in zip(times, times[1:]))


class Proof:
    def __init__(self, guard, user):
        self.guard, self.user = os.path.abspath(guard), pwd.getpwnam(user)
        self.cgroup = Cgroup()
        try:
            self.home = tempfile.mkdtemp(prefix="spark-guard-proof-")
            os.chown(self.home, self.user.pw_uid, self.user.pw_gid)
        except BaseException:
            self.cgroup.remove()   # close() never runs for a proof that was not made: its cgroup goes here
            raise
        self.failures, self.lines, self.children, self.guard_pid = [], [], [], None

    def hog(self, manner):
        """A hog: it puts itself in the cgroup, takes its name and becomes USER (become)."""
        words = ["--hog", manner, self.cgroup.path, str(self.user.pw_uid), str(self.user.pw_gid)]
        child = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), *words], stdout=subprocess.PIPE, text=True)
        self.children.append(child)
        return child

    def stand_in(self, name):
        """A part of the desktop: a copy of python3 by that name, so the file it runs has the name too, USER's, in
        the cgroup, the first the kernel would end. It starts no process of its own. The copy is in the folder on
        the guard's PATH: a file of a kept name is kept only in a place of USER's programs or the system's."""
        os.makedirs(os.path.join(self.home, "bin"), exist_ok=True)
        copy = os.path.join(self.home, "bin", name)
        shutil.copy(os.path.realpath(sys.executable), copy)
        os.chmod(copy, 0o755)
        beat = "import time\nwhile True:\n    print(time.time(), flush=True)\n    time.sleep(%s)\n" % BEAT
        child = subprocess.Popen([copy, "-S", "-c", beat], stdout=subprocess.PIPE, text=True, user=self.user.pw_uid, group=self.user.pw_gid, extra_groups=[],
                                 env={"PYTHONHOME": "%s:%s" % (sys.base_prefix, sys.base_exec_prefix)})   # the copy finds the library of the one it was
        self.cgroup.write("cgroup.procs", child.pid)
        with open("/proc/%d/oom_score_adj" % child.pid, "w") as adj:
            adj.write("1000")
        self.children.append(child)
        return child

    def start_guard(self):
        """spark-shell's own start, in a scratch home, with a wrapper that points GUARD at the cgroup."""
        bin_dir, run_dir = os.path.join(self.home, "bin"), os.path.join(self.home, "run")
        os.makedirs(bin_dir, exist_ok=True)
        os.makedirs(run_dir, mode=0o700)
        self.notices = os.path.join(self.home, "notices")
        script(os.path.join(bin_dir, "spark-guard"), 'exec "%s" --cgroup "%s" "$@"' % (self.guard, self.cgroup.path))
        script(os.path.join(bin_dir, "notify-send"), '{ date +%%s.%%N; printf "%%s|" "$@"; echo; } >> "%s"' % self.notices)
        for root, _, files in os.walk(self.home):
            for entry in [root] + [os.path.join(root, name) for name in files]:
                os.chown(entry, self.user.pw_uid, self.user.pw_gid)
        env = {"HOME": self.home, "XDG_RUNTIME_DIR": run_dir, "WAYLAND_DISPLAY": "proof", "LANG": "C", "PATH": bin_dir + ":" + os.environ["PATH"],
               "SPARK_SHELL_GUARD": os.path.join(bin_dir, "spark-guard"), "SPARK_SHELL_ROOT": os.path.join(self.home, "root")}   # a root of its own: nothing here reaches the machine's
        shell = subprocess.Popen([os.path.join(REPO, "spark-shell"), "desktop", "memory", "start"], env=env, cwd=self.home, user=self.user.pw_uid, group=self.user.pw_gid, extra_groups=[],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_MEMLOCK, (LOCK_LIMIT, LOCK_LIMIT)))
        self.children.append(shell)
        pid_file = os.path.join(run_dir, "spark-shell-guard.pid")
        for _ in range(100):
            if os.path.exists(pid_file) and read(pid_file).strip() and read("/proc/%s/comm" % read(pid_file).strip()).strip() == "spark-guard":
                return int(read(pid_file))
            time.sleep(0.1)
        raise SystemExit("memory_proof: FAIL spark-shell desktop memory start left no guard running in 10 seconds")

    def check(self, held, words):
        self.lines.append(("ok    " if held else "FAIL  ") + words)
        if not held:
            self.failures.append(words)

    def resident_at_rest(self, pid):
        time.sleep(2)
        status = dict(line.split(":", 1) for line in read("/proc/%d/status" % pid).splitlines())
        kb, locked = int(status["VmRSS"].split()[0]), int(status["VmLck"].split()[0])
        self.check(kb < 2048 and CODE_LEAST_KB <= locked <= LOCK_LIMIT // 1024,
                   "goal 4: the guard holds %d kB resident at rest (under 2048); under a limit of %d kB locked, its code is locked in, %d kB" % (kb, LOCK_LIMIT // 1024, locked))

    def round(self, manner, sampler, beats):
        notices_before = notice_times(self.notices)
        start = time.time()
        child = self.hog(manner)
        try:
            child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.check(False, "%s: stopped within 60 seconds" % manner)
            child.kill()
            return
        ended = time.time()
        told = child.stdout.read().split()
        stop = float(told[0]) if told else ended
        time.sleep(2.5)   # the notification, and memory's way back, have their time
        events = self.cgroup.events()
        self.check(bool(told), "%s: the guard sent SIGTERM first" % manner)
        self.check(events.get("oom", "0") == "0" and events.get("oom_kill", "0") == "0", "%s: stopped before the kernel's own killer (memory.events: oom %s, oom_kill %s)" % (manner, events.get("oom"), events.get("oom_kill")))
        self.check_ending(manner, child.returncode, ended - stop)
        silence = max(beat.longest_silence(start, ended + 1) for beat in beats)
        self.check(all(beat.process.poll() is None for beat in beats) and silence < 2, "%s, goal 1: sway and foot live, the longest silence %.0f ms (under 2000)" % (manner, silence * 1000))
        window = [(t, free) for t, free in sampler.samples if start <= t]
        at_stop = [free for t, free in window if t <= stop][-1]
        under = [t for t, free in window if free < FLOOR]
        back = next((t for t, free in window if under and t > under[0] and free >= FLOOR), None)
        # no look of the sampler under the floor: the guard saw it there and the program was gone between two looks
        took = "under %.0f" % (SAMPLE * 1000) if not under else "?" if back is None else "%.0f" % ((back - under[0]) * 1000)
        self.check(at_stop > 0 and window[-1][1] >= FLOOR and (not under or (back is not None and back - under[0] < 5)),
                   "%s, goal 2: %.1f MB available at the stop (floor %.1f), back above the floor in %s ms (under 5000)" % (manner, at_stop / 1048576, FLOOR / 1048576, took))
        new = notice_times(self.notices)[len(notices_before):]
        self.check(len(new) == 1 and -0.05 <= new[0][0] - ended < 2 and "Stopped %s to keep the desktop running." % manner in new[0][1] and "|-u|critical|" in new[0][1],
                   "%s, goal 3: one critical notification %s ms after the program was gone (under 2000, and not before it): %s" % (manner, "?" if not new else "%.0f" % ((new[0][0] - ended) * 1000), new[0][1] if new else "none"))

    def round_of_one_that_lives(self):
        """The hog that lets go at SIGTERM: asked once, alive past the two seconds, and never said to be stopped."""
        notices_before = notice_times(self.notices)
        child = self.hog(RELENTING)
        told = select.select([child.stdout], [], [], 60)[0] and child.stdout.readline().strip()
        if not told:
            self.check(False, "%s: asked to stop within 60 seconds" % RELENTING)
            return
        time.sleep(4.5)   # past the two seconds a program has, and the two a kill would take
        events = self.cgroup.events()
        new = notice_times(self.notices)[len(notices_before):]
        self.check(child.poll() is None and events.get("oom_kill", "0") == "0", "%s: it let go of its memory at SIGTERM and lives, not killed (exit %s)" % (RELENTING, child.poll()))
        self.check(not new, "%s: no notification says it was stopped (%s)" % (RELENTING, new[0][1] if new else "none"))

    def check_ending(self, manner, code, took):
        if manner == "polite":
            self.check(code == 0, "polite: ended by itself at SIGTERM, %.0f ms after it" % (took * 1000))
        elif manner == "stubborn":
            self.check(code == -signal.SIGKILL and 1.8 <= took <= 3.5, "stubborn: SIGKILL %.0f ms after SIGTERM (two seconds)" % (took * 1000))
        else:
            self.check(code == -signal.SIGKILL and took < 1.8, "greedy: SIGKILL %.0f ms after SIGTERM, under half the floor (before two seconds)" % (took * 1000))

    def run(self):
        sampler = Sampler(self.cgroup)
        sampler.start()
        beats = [Beats(self.stand_in(name)) for name in ("sway", "foot")]
        for beat in beats:
            beat.start()
        self.guard_pid = guard_pid = self.start_guard()
        self.resident_at_rest(guard_pid)
        for manner in MANNERS:
            self.round(manner, sampler, beats)
            time.sleep(11)   # past the ten seconds in which stops are one notification
        self.round_of_one_that_lives()
        self.check(read("/proc/%d/comm" % guard_pid).strip() == "spark-guard", "the guard runs on after the four")
        sampler.running = False

    def close(self):
        if self.guard_pid and os.path.exists("/proc/%d" % self.guard_pid) and read("/proc/%d/comm" % self.guard_pid).strip() == "spark-guard":
            os.kill(self.guard_pid, signal.SIGTERM)   # spark-shell's pipe ends with it
        for child in self.children:
            if child.poll() is None:
                child.kill()
        self.cgroup.remove()
        shutil.rmtree(self.home, ignore_errors=True)


def script(path, line):
    with open(path, "w") as handle:
        handle.write("#!/bin/sh\n%s\n" % line)
    os.chmod(path, 0o755)


def notice_times(path):
    """-> [(time, the notify-send words)] of the stand-in's log: a line of time, then a line of words."""
    lines = read(path).splitlines() if os.path.exists(path) else []
    return [(float(lines[i]), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]


def main(argv):
    if argv[:1] == ["--hog"]:
        hog(*argv[1:])
    if not argv:
        raise SystemExit(__doc__)
    try:
        proof = Proof(argv[0], argv[1] if len(argv) > 1 else "nobody")
    except Skipped as why:
        print("memory_proof: skipped: %s" % why)
        return 1 if os.environ.get("MEMORY_PROOF_REQUIRED") == "1" else 0
    try:
        proof.run()
    finally:
        proof.close()
    report = "\n".join(proof.lines)
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as handle:
            handle.write("memory guard under a 256 MB cgroup, %s:\n\n```\n%s\n```\n" % (os.environ.get("FAMILY", "here"), report))
    print("memory_proof: %s" % ("FAIL, %d" % len(proof.failures) if proof.failures else "ok"))
    return 1 if proof.failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
