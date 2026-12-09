#!/usr/bin/env python3
"""Prove the clipboard's history on a separate headless Sway with this family's own wl-clipboard: off, no watcher; on,
a copy kept; a copy offered with a password manager's hint (the dialog's own clip, as the vault copies) never kept,
which is the guard where wl-paste never says sensitive (wl-clipboard 2.2: Debian 13, Ubuntu 24.04); wl-copy
--sensitive never kept where it has the flag; over 64 KB skipped; the file mode 600; the watcher idle between copies,
started again when it dies; off, no process and no file.

    SPARK_SHELL_DIALOG=PATH  the dialog whose clip makes the hinted copy (the desktop job's build)"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
sys.path.insert(0, str(REPO / "lib"))
from desk import fenced  # noqa: E402  the fence a proof starts behind
import clipboard  # noqa: E402


def wait_for(read, description, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = read()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("timed out: " + description)


def group_of(pid):
    """The processes of a group, alive: pid -> (command, rss in kB, cpu ticks)."""
    found = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
            if fields[0] == "Z" or int(fields[2]) != pid:
                continue
            proc = stat.parent
            rss = next(int(line.split()[1]) for line in (proc / "status").read_text().splitlines() if line.startswith("VmRSS:"))
            found[int(proc.name)] = ((proc / "comm").read_text().strip(), rss, int(fields[11]) + int(fields[12]))
        except (OSError, IndexError, ValueError, StopIteration):
            continue
    return found


def page_ms(env, section):
    """The fastest of three reads of a page's rows, as the dialog reads them from a provider it started: ms, the rows."""
    provider = subprocess.Popen([sys.executable, str(REPO / "test" / "mcp_client.py"), "sh", str(REPO / "spark-shell"), "provide", section],
                                env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def say(message):
        provider.stdin.write(json.dumps(message) + "\n")
        provider.stdin.flush()

    def answer(number):
        for line in provider.stdout:
            if json.loads(line).get("id") == number:
                return json.loads(line)
        raise AssertionError("provide %s ended before answer %d" % (section, number))

    say({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                                     "clientInfo": {"name": "spark-dialog", "version": "1"}}})
    answer(0)
    say({"jsonrpc": "2.0", "method": "notifications/initialized"})
    times = []
    for number in (1, 2, 3):
        started = time.monotonic()
        say({"jsonrpc": "2.0", "id": number, "method": "resources/read", "params": {"uri": "spark-shell://%s/rows" % section}})
        rows = json.loads(answer(number)["result"]["contents"][0]["text"])
        times.append((time.monotonic() - started) * 1000)
    provider.stdin.close()
    provider.wait(timeout=30)
    return min(times), rows


def main():
    fenced()
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    for command in ("sway", "wl-copy", "wl-paste", "setsid"):
        if not shutil.which(command):
            raise SystemExit("missing native tool: " + command)
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog: its clip makes the hinted copy")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        runtime = root / "run"
        runtime.mkdir(mode=0o700)
        env = {**os.environ, "HOME": tmp, "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
               "XDG_DATA_HOME": str(root / "data"), "XDG_RUNTIME_DIR": str(runtime), "WLR_BACKENDS": "headless",
               "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1", "SPARK_SHELL_NO_APPLY": "1"}
        for name in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY"):
            env.pop(name, None)
        settings = root / "config" / "spark-shell"
        settings.mkdir(parents=True)
        (settings / "config").write_text("DESKTOP=sway\nTHEME=none\n")
        history = root / "state" / "spark-shell" / "clipboard"
        pid_file = history.parent / "clipboard.pid"
        (root / "sway.conf").write_text("output HEADLESS-1 mode 1280x720\nxwayland disable\n")
        log = open(root / "sway.log", "w")
        compositor = subprocess.Popen(["sway", "-c", str(root / "sway.conf")], env=env, stdout=log, stderr=log, start_new_session=True)
        keeper = None
        holder = None
        try:
            env["SWAYSOCK"] = str(wait_for(lambda: next(runtime.glob("sway-ipc.*.sock"), None), "Sway socket"))
            env["WAYLAND_DISPLAY"] = wait_for(lambda: next((p.name for p in runtime.glob("wayland-*") if p.is_socket()), None), "Wayland socket")

            def shell(*args):
                return subprocess.run(["sh", str(REPO / "spark-shell"), *args], env=env, capture_output=True, text=True, timeout=60)

            def copy(*args, text):
                subprocess.run(["wl-copy", *args], input=text, text=True, env=env, check=True, timeout=10)

            def kept():
                return clipboard.read(history)

            def fence_copy(word):   # a plain copy after the one under test: once it is kept, the one before was read
                copy(text=word)
                wait_for(lambda: kept()[:1] == [word], "the fence copy %r kept" % word)

            shell("desktop", "clipboard", "start")
            assert not pid_file.exists() and not history.exists(), "off: no watcher, no file"
            print("ok: a fresh install runs no watcher and has no file", flush=True)

            said = shell("home", "clipboard", "on")
            assert said.returncode == 0, said.stdout + said.stderr
            keeper = int(wait_for(lambda: pid_file.exists() and pid_file.read_text().split()[0], "the watcher's pid"))
            copy(text="git status")
            wait_for(lambda: kept() == ["git status"], "a plain copy kept")
            assert history.stat().st_mode & 0o777 == 0o600 and history.parent.stat().st_mode & 0o777 == 0o700
            print("ok: a copy kept, the file mode 600 in a folder of mode 700", flush=True)

            # the holder says held once the clipboard holds it and lets stdout go, as the vault reads it; it holds on
            holder = subprocess.Popen([dialog, "clip", "--for", "30"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True, start_new_session=True)
            holder.stdin.write("hinted-secret")
            holder.stdin.close()
            held = holder.stdout.read()
            assert held.strip() == "held", held
            types = subprocess.run(["wl-paste", "--list-types"], env=env, capture_output=True, text=True, timeout=5).stdout.split()
            assert clipboard.PASSWORD_HINT in types, types
            fence_copy("after the hinted copy")
            assert "hinted-secret" not in kept() and b"hinted-secret" not in history.read_bytes(), kept()
            version = subprocess.run(["wl-copy", "--version"], env=env, capture_output=True, text=True, timeout=5).stdout.split("\n")[0]
            print("ok: the password manager's hint alone keeps a copy out (%s)" % version, flush=True)

            if "--sensitive" in subprocess.run(["wl-copy", "--help"], env=env, capture_output=True, text=True, timeout=5).stdout:
                copy("--sensitive", text="sensitive-secret")
                fence_copy("after the sensitive copy")
                assert b"sensitive-secret" not in history.read_bytes(), kept()
                print("ok: wl-copy --sensitive is never kept", flush=True)
            else:
                print("ok: this wl-copy has no --sensitive: the hint above is the guard here", flush=True)

            copy(text="y" * (clipboard.ENTRY_MAX + 1))
            fence_copy("after the large copy")
            assert all(len(e) <= clipboard.ENTRY_MAX for e in kept())
            assert history.stat().st_mode & 0o777 == 0o600
            print("ok: a copy over 64 KB is skipped; the file is mode 600 after every write", flush=True)

            # at rest: the keeper of the last copy gone first (#150: it was still finishing, and left the group
            # between the two samples); then the watcher's own processes, the same ones in both samples (a watcher
            # that started a new one between them would be no watcher at rest), and no tick more
            wait_for(lambda: {c for c, _, _ in group_of(keeper).values()} <= {"sh", "wl-paste"}, "the last copy's keeper done")
            before = group_of(keeper)
            time.sleep(3)
            after = group_of(keeper)
            rss = sum(r for _, r, _ in after.values())
            both = before.keys() & after.keys()
            assert both and before.keys() == after.keys() and sum(after[p][2] for p in both) == sum(before[p][2] for p in both), (before, after)
            print("ok: the watcher takes no CPU between copies; %d kB resident in %s" % (rss, sorted(c for c, _, _ in after.values())), flush=True)

            paste = next(p for p, (c, _, _) in after.items() if c == "wl-paste")
            os.kill(paste, signal.SIGKILL)
            wait_for(lambda: any(c == "wl-paste" and p != paste for p, (c, _, _) in group_of(keeper).items()), "wl-paste started again")
            fence_copy("after the restart")
            print("ok: a watcher that dies is started again", flush=True)

            for n in range(clipboard.LIMIT + 1):
                clipboard.store(history, "entry %d" % n)
            entries = kept()
            assert len(entries) == clipboard.LIMIT and entries[0] == "entry %d" % clipboard.LIMIT and "entry 0" not in entries
            clipboard_ms, rows = page_ms(env, "clipboard")
            language_ms, _ = page_ms(env, "language")
            assert len(rows["rows"]) == clipboard.LIMIT + 1 and rows["private"], rows
            assert clipboard_ms <= language_ms + 30, (clipboard_ms, language_ms)
            print("ok: the 51st copy drops the oldest; the page of 50 entries reads in %d ms, the language page in %d ms" % (clipboard_ms, language_ms), flush=True)

            # off from a console, as over ssh: no runtime folder, no Wayland; it still finds and ends the watcher
            console = {k: v for k, v in env.items() if k not in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "SWAYSOCK")}
            said = subprocess.run(["sh", str(REPO / "spark-shell"), "home", "clipboard", "off"], env=console,
                                  capture_output=True, text=True, timeout=60)
            assert said.returncode == 0, said.stdout + said.stderr
            wait_for(lambda: not group_of(keeper), "the watcher ended")
            assert not history.exists() and not pid_file.exists() and not list(history.parent.glob(".clipboard.*"))
            keeper = None
            copy(text="after off")
            time.sleep(2)
            assert not history.exists(), "a copy after off is never written"
            print("ok: turned off from a console, no watcher runs, no file is left, and a copy after writes nothing", flush=True)
        except Exception:
            log.flush()
            print((root / "sway.log").read_text()[-4000:])
            raise
        finally:
            if keeper:
                os.killpg(keeper, signal.SIGKILL)
            if holder:
                holder.kill()
                holder.wait()
            compositor.terminate()
            compositor.wait(timeout=5)
            log.close()


if __name__ == "__main__":
    main()
