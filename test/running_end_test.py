#!/usr/bin/env python3
"""What ending a program would end, and what a signal is sent to: lib/running.py's plan, signal, left and strays.

The plan's rules are read on a /proc of the test's own, so no process of this machine is named: a program's processes
of yours and all they started; a tree holding another person's process or a kept name is refused whole; the dialog's
own are left out. The signal's two guards need this machine's /proc (Linux): a pid whose start time changed is another
process and is skipped, and a /proc that is not this machine's is never signalled.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from unittest import TestCase, main, skipUnless

REPO = Path(__file__).resolve().parent.parent
RUNNING = REPO / "lib" / "running.py"
LINUX = os.path.isdir("/proc/self")


def run(*argv, text=""):
    return subprocess.run([sys.executable, "-I", str(RUNNING), *argv], input=text, capture_output=True, text=True, timeout=30)


class Plan(TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.proc = Path(self.dir.name) / "proc"
        self.proc.mkdir()
        (self.proc / "stat").write_text("cpu 1 1 1 1\nbtime 1793990000\n")
        self.kept = Path(self.dir.name) / "kept"
        self.kept.write_text("sway\nfoot\nspark-dialog\n")
        self.spared = Path(self.dir.name) / "spared"
        self.spared.write_text("")

    def tearDown(self):
        self.dir.cleanup()

    def process(self, pid, parent, uid, command, start=500):
        base = self.proc / str(pid)
        base.mkdir()
        (base / "stat").write_text("%d (%s) S %d 1 1 0 -1 0 0 0 0 0 5 5 0 0 20 0 1 0 %d 1000 100\n" % (pid, command.split()[0][:15], parent, start))
        (base / "statm").write_text("100 50 10\n")
        (base / "status").write_text("Name:\tx\nUid:\t%d\t%d\t%d\t%d\n" % (uid, uid, uid, uid))
        (base / "cmdline").write_bytes(b"\0".join(word.encode() for word in command.split()) + b"\0")

    def plan(self, name, uid=1000):
        got = run("plan", str(self.proc), name, str(uid), str(self.kept), str(self.spared))
        return got.returncode, got.stdout.strip()

    def test_a_program_is_its_processes_of_yours_and_all_they_started(self):
        self.process(10, 1, 1000, "firefox")
        self.process(11, 10, 1000, "firefox -contentproc", start=510)
        self.process(12, 11, 1000, "crashhelper", start=520)   # another name, started by it: it goes too
        self.process(13, 1, 1000, "firefox", start=530)        # a second window's own process
        self.process(20, 1, 1000, "mpv")                        # another program stays
        self.assertEqual(self.plan("firefox"), (0, "10\t500\tfirefox\n11\t510\tfirefox\n12\t520\tcrashhelper\n13\t530\tfirefox"))

    def test_nothing_of_that_name_is_none(self):
        self.process(10, 1, 1000, "firefox")
        self.assertEqual(self.plan("mpv"), (1, "none"))
        self.assertEqual(self.plan("firefox", uid=1001), (1, "none"), "another person's program was planned")

    def test_a_tree_holding_another_persons_process_is_refused_whole(self):
        self.process(10, 1, 1000, "runner")
        self.process(11, 10, 0, "helper")
        self.assertEqual(self.plan("runner"), (1, "other\t0"))

    def test_a_tree_holding_a_kept_name_is_refused_whole(self):
        self.process(10, 1, 1000, "session")
        self.process(11, 10, 1000, "sway")
        self.assertEqual(self.plan("session"), (1, "kept\tsway"))

    def test_init_and_the_kernels_own_are_never_planned_whoever_asks(self):
        # as CI's containers run it, as root: pid 1 is a program of root's own (a tail there), and init on a machine
        self.process(1, 0, 0, "tail -f /dev/null")
        self.assertEqual(self.plan("tail", uid=0), (1, "init"))
        self.process(40, 2, 0, "kworker")   # a kernel thread's parent is kthreadd, pid 2
        self.assertEqual(self.plan("kworker", uid=0), (1, "init"))
        self.process(50, 1, 0, "sleeper")   # a program root started is still root's to end
        self.assertEqual(self.plan("sleeper", uid=0), (0, "50\t500\tsleeper"))

    def test_the_dialogs_own_processes_are_left_out(self):
        self.process(10, 1, 1000, "python3 /x/lib/home.py")
        self.process(11, 1, 1000, "python3 /y/home.py", start=510)
        self.spared.write_text("10\n")
        self.assertEqual(self.plan("home.py"), (0, "11\t510\thome.py"))
        self.spared.write_text("10\n11\n")
        self.assertEqual(self.plan("home.py"), (1, "spared"))

    def test_a_plan_read_back_never_reaches_init_or_the_kernels_own(self):
        # force signals from a record on disk: whatever it says, init and a kernel thread are never the process planned,
        # root or not (the guard is read on a /proc of the test's own: no signal is sent)
        sys.path.insert(0, str(RUNNING.parent))
        import running
        self.process(1, 0, 0, "tail -f /dev/null")
        self.process(40, 2, 0, "kworker")
        self.process(50, 1, 0, "sleeper")
        self.assertFalse(running.same(str(self.proc), "1", 500, "tail", "0"))
        self.assertFalse(running.same(str(self.proc), "40", 500, "kworker", "0"))
        self.assertTrue(running.same(str(self.proc), "50", 500, "sleeper", "0"))

    def test_what_still_runs_is_the_same_pid_with_the_same_start(self):
        self.process(10, 1, 1000, "firefox", start=500)
        self.process(11, 1, 1000, "firefox", start=777)   # the pid 11 of the plan ended; this is another process now
        left = run("left", str(self.proc), text="10\t500\tfirefox\n11\t510\tfirefox\n12\t520\tfirefox\n")
        self.assertEqual(left.stdout, "10\t500\tfirefox\n")

    def test_strays_are_the_names_processes_the_plan_does_not_hold(self):
        self.process(10, 1, 1000, "firefox")
        self.process(30, 1, 1000, "firefox", start=900)
        self.process(31, 1, 1001, "firefox", start=900)   # another person's is not counted
        self.assertEqual(run("strays", str(self.proc), "firefox", "1000", text="10\t500\tfirefox\n").stdout.strip(), "1")

    def test_a_proc_that_is_not_this_machines_is_never_signalled(self):
        self.process(os.getpid(), 1, os.getuid(), "firefox")   # this very test's pid, named in a /proc of the test's own
        got = run("signal", str(self.proc), "KILL", str(os.getuid()), text="%d\t500\tfirefox\n" % os.getpid())
        self.assertNotEqual(got.returncode, 0)
        self.assertIn("only on this machine's /proc", got.stderr)


@skipUnless(LINUX, "the signal's guard on the start time reads this machine's /proc")
class Signal(TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        script = Path(self.dir.name) / "sleeper.py"
        script.write_text("import time\ntime.sleep(600)\n")
        self.child = subprocess.Popen([sys.executable, "-I", str(script)])
        self.addCleanup(self.end)
        stat = Path("/proc/%d/stat" % self.child.pid).read_text()
        self.start = int(stat[stat.rfind(")") + 2:].split()[19])

    def end(self):
        if self.child.poll() is None:
            self.child.kill()
        self.child.wait()

    def signal(self, word, start=None, name="sleeper.py", uid=None, proc="/proc"):
        text = "%d\t%d\t%s\n" % (self.child.pid, self.start if start is None else start, name)
        return run("signal", proc, word, str(os.getuid() if uid is None else uid), text=text)

    def lives(self):
        time.sleep(0.3)
        return self.child.poll() is None

    def test_a_pid_whose_start_time_changed_is_skipped(self):
        self.assertEqual(self.signal("KILL", start=self.start + 1).stdout.split("\t")[:2], ["0", "1"])
        self.assertTrue(self.lives(), "a pid that is another process now was signalled")

    def test_a_pid_that_is_another_program_now_is_skipped(self):
        # a pid keeps its start time through an exec: the name planned and the name read now differ
        self.assertEqual(self.signal("KILL", name="firefox").stdout.split("\t")[:2], ["0", "1"])
        self.assertTrue(self.lives(), "a pid that runs another program now was signalled")

    def test_a_pid_that_is_another_persons_now_is_skipped(self):
        self.assertEqual(self.signal("KILL", uid=os.getuid() + 1).stdout.split("\t")[:2], ["0", "1"])
        self.assertTrue(self.lives(), "another person's process was signalled")

    def test_the_process_planned_gets_the_signal_through_what_holds_it(self):
        got = self.signal("TERM").stdout.strip().split("\t")
        self.assertEqual(got[:2], ["1", "0"])
        self.assertEqual(got[2], "pidfd" if hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal") else "kill")
        self.assertEqual(self.child.wait(timeout=5), -signal.SIGTERM)


if __name__ == "__main__":
    main()
