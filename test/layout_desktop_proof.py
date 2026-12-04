#!/usr/bin/env python3
"""Prove terminal minimums and screens edge to edge with a separate headless Sway and real foot."""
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
from desk import fenced  # noqa: E402  the fence a proof starts behind


def wait_for(read, description):
    for _ in range(100):
        value = read()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("timed out: " + description)


def running(group):   # a process of the group alive; a zombie no container's first process reaps is not
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            state, _, pgrp = stat.read_text().rsplit(")", 1)[1].split()[:3]
        except (OSError, IndexError, ValueError):
            continue
        if state != "Z" and int(pgrp) == group:
            return True
    return False


def main():
    fenced()
    for command in ("sway", "swaymsg", "foot", "python3"):
        if not shutil.which(command):
            raise SystemExit("missing native tool: " + command)
    children = []
    groups = []   # each spark-shell the proof starts leads a group: the watcher's pipeline and the refit a change leaves behind
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        runtime = root / "run"
        runtime.mkdir(mode=0o700)
        env = {**os.environ, "HOME": tmp, "XDG_CONFIG_HOME": tmp,
               "XDG_RUNTIME_DIR": str(runtime), "WLR_BACKENDS": "headless",
               "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1"}
        for name in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY"):
            env.pop(name, None)
        config = root / "sway.conf"
        config.write_text('output HEADLESS-1 mode 1280x720\nxwayland disable\n'
                          'for_window [app_id="proof-target"] floating enable, resize set 300 200\n'
                          'for_window [app_id="proof-sibling"] floating enable, resize set 400 300\n')
        settings = root / "spark-shell"
        settings.mkdir()
        (settings / "config").write_text("DESKTOP=sway\nTHEME=none\n")
        env.update(XDG_DATA_HOME=str(root / "data"), XDG_STATE_HOME=str(root / "state"),
                   SPARK_SHELL_NO_APPLY="1", SPARK_SHELL_PTS_DIR=str(root / "ptys"), SPARK_SHELL_ROOT=str(root / "sysroot"))
        log = open(root / "sway.log", "w")
        watcher = None
        compositor = subprocess.Popen(["sway", "-c", str(config)], env=env,
                                      stdout=log, stderr=log, start_new_session=True)
        try:
            env["SWAYSOCK"] = str(wait_for(lambda: next(runtime.glob("sway-ipc.*.sock"), None), "Sway socket"))
            env["WAYLAND_DISPLAY"] = wait_for(lambda: next((p.name for p in runtime.glob("wayland-*") if p.is_socket()), None), "Wayland socket")

            def sway(*args):
                return json.loads(subprocess.check_output(["swaymsg", *args], env=env, timeout=5))

            def window(app):
                def find(tree):
                    if tree.get("app_id") == app:
                        return tree
                    for node in tree.get("nodes", []) + tree.get("floating_nodes", []):
                        found = find(node)
                        if found:
                            return found
                    return None
                return find(sway("-t", "get_tree"))

            def settled(app):   # the window once its size stays: foot takes whole cells a moment after it is in the tree
                last = wait_for(lambda: window(app), app)
                for _ in range(50):
                    time.sleep(0.2)
                    now = window(app)
                    if now["rect"] == last["rect"]:
                        return now
                    last = now
                raise AssertionError(app + " never came to rest")

            def call(name, ident):
                packets = [
                    {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
                        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo":{"name":"test","version":"0"}}},
                    {"jsonrpc":"2.0","method":"notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                        "name": name, "arguments": {"name": str(ident)}}},
                ]
                process = subprocess.run([str(REPO / "spark-shell"), "provide", "window"], env=env,
                                         input="".join(json.dumps(p) + "\n" for p in packets),
                                         capture_output=True, text=True, timeout=20)
                assert process.returncode == 0, "native window provider failed"
                response = next(p for line in process.stdout.splitlines()
                                if (p := json.loads(line)).get("id") == 1)
                result = response["result"]
                assert result["isError"] is False, "native window operation was refused"
                assert result["structuredContent"]["effect"]["id"] == str(ident)
                return result

            for scale in (1, 1.25):
                sway("output", "HEADLESS-1", "scale", str(scale))
                sibling = subprocess.Popen(["foot", "--app-id", "proof-sibling", "sleep", "30"], env=env, stdout=log, stderr=log)
                children.append(sibling)
                before = settled("proof-sibling")
                lease = root / "lease"
                result = root / "cells.json"
                lease.write_text("wait\n")
                result.unlink(missing_ok=True)
                app = "import os,json,time; from pathlib import Path; Path('" + str(result) + "').write_text(json.dumps(list(os.get_terminal_size(0)))); time.sleep(30)"
                target = subprocess.Popen(["foot", "--app-id", "proof-target", "python3", str(REPO / "lib/layout.py"), str(lease), "80", "24", "python3", "-c", app], env=env, stdout=log, stderr=log)
                children.append(target)
                wait_for(lambda: window("proof-target"), "target")
                lease.write_text("ready\n")
                wait_for(lambda: result.exists(), "app launch after resize")
                columns, rows = json.loads(result.read_text())
                assert columns >= 80 and rows >= 24, (columns, rows)
                assert window("proof-sibling")["rect"] == before["rect"], "another window was resized"
                print(f"ok: real foot at scale {scale}: {columns}x{rows}, fullscreen={window('proof-target')['fullscreen_mode']}, sibling unchanged", flush=True)
                ident = window("proof-target")["id"]
                call("window_focus", before["id"])
                assert window("proof-sibling")["focused"], "native focus did not move"
                call("window_close", ident)
                wait_for(lambda: not window("proof-target"), "only target window closed")
                assert window("proof-sibling")["id"] == before["id"], "another window was closed"
                print(f"ok: native provider focus and close at scale {scale}: exact container, sibling intact", flush=True)
                for child in (target, sibling):
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=5)
                wait_for(lambda: not window("proof-target") and not window("proof-sibling"), "windows closed")

            # the screens, edge to edge on a real sway: off and on, a scale, a place, a drag and an unplug the watcher alone sees
            def at():
                return {o["name"]: (o["rect"]["x"], o["rect"]["y"], o["rect"]["width"], o["rect"]["height"])
                        for o in sway("-t", "get_outputs") if o["active"]}

            def edge_to_edge():   # the top-left at 0,0, none over another, each touching another
                where = at()
                rects = list(where.values())
                assert min(r[0] for r in rects) == 0 and min(r[1] for r in rects) == 0, where
                for i, a in enumerate(rects):
                    others = rects[:i] + rects[i + 1:]
                    assert not any(a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3] for b in others), ("over", where)
                    assert not others or any((a[0] in (b[0] + b[2], b[0] - a[2]) and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])
                                             or (a[1] in (b[1] + b[3], b[1] - a[3]) and a[0] < b[0] + b[2] and b[0] < a[0] + a[2]) for b in others), ("apart", where)
                return where

            def tidy():   # edge_to_edge, for a wait
                try:
                    return edge_to_edge()
                except AssertionError:
                    return None

            def screen(*words):
                done = subprocess.Popen([str(REPO / "spark-shell"), "desktop", "screen", *words], env=env, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
                groups.append(done.pid)
                out, err = done.communicate(timeout=60)
                assert done.returncode == 0, (words, out, err)

            sway("output", "HEADLESS-1", "scale", "1")
            sway("create_output"); sway("create_output")
            sway("output", "HEADLESS-2", "mode", "1920x1080"); sway("output", "HEADLESS-3", "mode", "1024x768")
            watcher = subprocess.Popen([str(REPO / "spark-shell"), "desktop", "screen", "--watch"], env=env,
                                       stdout=log, stderr=log, start_new_session=True)
            children.append(watcher)
            groups.append(watcher.pid)
            wait_for(lambda: len(at()) == 3 and tidy(), "three screens edge to edge")
            before = at()
            screen("HEADLESS-2", "off")
            assert at()["HEADLESS-3"][0] == before["HEADLESS-2"][0], edge_to_edge()
            screen("HEADLESS-2", "on")
            assert at() == before, (at(), before)
            screen("HEADLESS-1", "scale", "2")
            assert at()["HEADLESS-2"][0] == 640, edge_to_edge()
            screen("HEADLESS-1", "scale", "1")
            screen("HEADLESS-3", "above", "HEADLESS-2")
            assert at()["HEADLESS-3"][1] + 768 == at()["HEADLESS-2"][1] and at()["HEADLESS-3"][0] == at()["HEADLESS-2"][0], edge_to_edge()
            screen("HEADLESS-3", "left-of", "HEADLESS-1")
            assert at()["HEADLESS-3"][0] == 0, edge_to_edge()
            screen("HEADLESS-1", "position", "5000", "40")
            edge_to_edge()
            sway("output", "HEADLESS-1", "unplug")
            wait_for(lambda: "HEADLESS-1" not in at() and tidy(), "the watcher closing the gap an unplug left")
            assert watcher.poll() is None, "the watcher ended"
            print("ok: screens edge to edge on a real sway: off and on, scale, above, left of, a drag, an unplug", flush=True)
        except Exception:
            log.flush()
            print((root / "sway.log").read_text()[-5000:])
            for path in root.glob("lease*"):
                print(path.name + ": " + path.read_text())
            if "SWAYSOCK" in env:
                print(subprocess.check_output(["swaymsg", "-t", "get_tree"], env=env, text=True)[-8000:])
            raise
        finally:
            if watcher and watcher.poll() is None:
                os.killpg(watcher.pid, signal.SIGKILL)   # its leader not yet reaped: the group is still its own
            deadline = time.monotonic() + 10
            while any(running(g) for g in groups) and time.monotonic() < deadline:   # a refit ends 1.5 s after its change
                time.sleep(0.1)
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait()
            compositor.terminate()
            compositor.wait(timeout=5)
            log.close()


if __name__ == "__main__":
    main()
