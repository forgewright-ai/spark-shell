#!/usr/bin/env python3
"""The dialog at a real terminal, against spark-shell's own providers:
python3 test/dialog_pty.py PATH-TO-spark-dialog. A throwaway HOME, a
60 by 40 pty; the home draws its places, words find a palette, Down
moves into the list and Enter sets it, words that name no row light
the ask row and Enter on it asks, Esc closes, and no provider outlives
the window. CI runs it with no
network (unshare -n). Linux and macOS, python3 stdlib only."""
import re
from pathlib import Path
import atexit, fcntl, json, os, pty, select, shlex, shutil, signal, struct, subprocess, sys, tempfile, termios, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SS = os.path.join(REPO, "spark-shell")
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + detail))
    failed += 0 if cond else 1


def main(binary):
    home = tempfile.mkdtemp()
    side = tempfile.mkdtemp()
    for d in ("run", "tmp"):
        os.makedirs(os.path.join(side, d), mode=0o700)
    me = os.getpid()   # a forked child that fails to start leaves the folder to this process
    atexit.register(lambda: os.getpid() == me and shutil.rmtree(home, ignore_errors=True))
    atexit.register(lambda: os.getpid() == me and shutil.rmtree(side, ignore_errors=True))
    os.makedirs(os.path.join(home, ".config", "spark-shell"))
    cfg = os.path.join(home, ".config", "spark-shell", "config")
    with open(cfg, "w") as f:
        f.write("THEME=none\n")
    env = {"HOME": home, "XDG_CONFIG_HOME": home + "/.config", "XDG_STATE_HOME": home + "/.local/state", "XDG_DATA_HOME": home + "/.local/share", "XDG_DATA_DIRS": side + "/apps",
           "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TERM": "xterm-256color", "LANG": "C.UTF-8",
           "HEX_FG": "c0caf5", "HEX_ACCENT": "7aa2f7", "PANEL_BG": "282a38", "PANEL_HI": "373a4b", "PANEL_MUTED": "7b84ae",
           "SPARK_SHELL_PROVIDE_POLL": "1", "SPARK_SHELL_NO_APPLY": "1", "SPARK_SHELL_PTS_DIR": home + "/pts",
           "SPARK_SHELL_ROOT": home + "/sysroot",   # a root of its own: a step that writes a system file never writes this machine's
           # a runtime folder and a temp of their own, beside the home (the home's own list is the test's): with none,
           # spark-shell and the dialog took /tmp/UID-runtime-dir, the session's on the box, and the theme step below
           # wrote nord's look and tide into the home open there (v0.174.2)
           "XDG_RUNTIME_DIR": side + "/run", "TMPDIR": side + "/tmp"}
    argv = [binary, "--provider", SS + " provide theme", "--provider", SS + " provide about", "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    os.kill(pid, signal.SIGWINCH)
    seen = bytearray()

    def read_until(test, secs):
        end = time.time() + secs
        while time.time() < end:
            if test():
                return True
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    seen.extend(os.read(fd, 65536))
                except OSError:
                    break
        return test()

    text = lambda: seen.decode("utf-8", "replace")
    ok(read_until(lambda: "home" in text() and "settings" in text() and "search" in text() and "\u2212" in text() and "\u00d7" in text(), 15),
       "the home draws: its title, Settings, the prompt, minimize and close as the minus and the x", text()[-400:])
    ok("search or ask" not in text(), "with no model to ask the prompt says search alone")
    ok("\x1b]52" not in text(), "the dialog writes no clipboard sequence")
    os.write(fd, b"nord")
    ok(read_until(lambda: "nord" in text(), 5), "typing finds the palette among every row")
    os.write(fd, b"\x1b[B")
    time.sleep(0.3)
    os.write(fd, b"\r")
    def themed():
        with open(cfg) as f:
            return "THEME=nord" in f.read()
    ok(read_until(themed, 15), "Enter on the palette the words found keeps it (#196: C)", text()[-400:])
    # the step is audited when its answer comes, and the answer carries the section's rows (#196,
    # phase 4): wait for the audit line, the state the checks below need, never a fixed time
    audit = os.path.join(home, ".local/state/spark-shell/audit")
    def audited():
        return os.path.exists(audit) and open(audit).read().count("\n") >= 1
    read_until(audited, 15)
    read_until(lambda: False, 0.5)
    ok("nord is on" not in text().lower() and "\u276f theme nord" not in text(), "a pick says nothing: no command above the list, no receipt (#196)", text()[-400:])
    rec = open(audit).read() if os.path.exists(audit) else ""
    ok(rec.count("\n") == 1 and "\ttheme\ttheme_palette\t" in rec and "nord" not in rec and (os.stat(audit).st_mode & 0o777) == 0o600,
       "one audit line, 0600, numbers and names: the tool, never the argument", rec)
    # the workspace place with no sway: it says so in its header, and Esc comes back
    os.write(fd, b"workspace")
    time.sleep(0.5)
    os.write(fd, b"\r")
    ok(read_until(lambda: "desktop" in text()[-3000:], 10), "workspace with no sway says no desktop in its header", text()[-400:])
    os.write(fd, b"\x1b")
    time.sleep(0.5)
    def processes():
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,command="], capture_output=True, text=True, errors="replace").stdout
        return {int(parts[0]): (int(parts[1]), parts[2]) for line in out.splitlines()
                if len(parts := line.split(None, 2)) == 3}
    before = processes()
    descendants = {pid}
    while True:
        added = {p for p, (parent, _) in before.items() if parent in descendants}
        if added <= descendants:
            break
        descendants |= added
    providers = {p for p in descendants if p in before and (SS + " provide") in before[p][1]}
    ok(len(providers) >= 2, "the cleanup check observes this dialog's providers")
    time.sleep(0.3)
    os.write(fd, b"\x1b")   # the receipt is up at the home: the first Esc clears it (#25)
    time.sleep(0.5)
    os.write(fd, b"\x1b")   # the next closes
    status = None
    end = time.time() + 10
    while time.time() < end:
        read_until(lambda: False, 0.2)
        p, st = os.waitpid(pid, os.WNOHANG)
        if p:
            status = st
            break
    ok(status is not None and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, "Esc clears the receipt, the next Esc closes the dialog, exit 0", repr(status))
    # The window closes without waiting for native providers. Observe their
    # cleanup with a bound, not a fixed scheduling delay or unrelated dialogs.
    deadline = time.monotonic() + 5
    while providers & processes().keys() and time.monotonic() < deadline:
        time.sleep(0.1)
    ok(not providers & processes().keys(), "this dialog's providers exit after the window closes")
    busy(binary, env, home)
    keys(binary, env)
    resize(binary, env)
    tasks(binary, env, home)
    apps_meaning(binary, env, home)
    files(binary, env, home)
    undo_key(binary, env, home)
    clicks(binary, env, home)
    help_click(binary, env, home)
    double_click(binary, env, home)
    minimize(binary, env, home)
    if sys.platform.startswith("linux"):
        tools_walk(binary, env, home)
        if os.geteuid() != 0:
            agent_prompt(binary, env, home)
            agent_prompt(binary, env, home, touch=True)
    print("dialog_pty: %d failed" % failed)
    return 1 if failed else 0


def resize(binary, env):
    """Resize redraws even when a launcher leaves SIGWINCH blocked."""
    pid, fd = pty.fork()
    if pid == 0:
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGWINCH})
        os.execve(binary, [binary, "--composer", ""], env)
    screen = Screen()
    cursor_queries = []

    def wait_for(words, seconds=8):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if all(word in screen.text() for word in words):
                return True
            if select.select([fd], [], [], .1)[0]:
                try:
                    data = os.read(fd, 65536)
                    if b"\x1b[6n" in data:
                        cursor_queries.append(True)
                    screen.feed(data)
                except OSError:
                    return False
        return False

    try:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
        assert wait_for(["search"]), "resize fixture did not open"
        os.write(fd, b"resize draft")
        assert wait_for(["resize draft"]), "draft did not appear"
        cursor_queries.clear()
        for _ in range(6):
            screen = Screen(12, 32)
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 12, 32, 0, 0))
            assert wait_for(["Make this window larger"], 2), "shrink did not redraw without a key"
            screen = Screen()
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
            assert wait_for(["resize draft", "Esc", "\u2500"], 2), "restore lost the draft or the frame"
        assert not cursor_queries, "resize queried the cursor while another thread owns terminal input"
        ok(True, "resize redraws without SIGWINCH or keyboard input and retains the draft")
    except AssertionError as error:
        ok(False, "resize redraw", str(error))
    finally:
        os.kill(pid, signal.SIGTERM)
        # Drain the terminal while it restores its modes. A full PTY output
        # buffer can otherwise hold macOS's exit path inside waitpid forever.
        deadline = time.monotonic() + 5
        while os.waitpid(pid, os.WNOHANG)[0] == 0:
            if time.monotonic() >= deadline:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                break
            if select.select([fd], [], [], .1)[0]:
                try:
                    os.read(fd, 65536)
                except OSError:
                    pass
        os.close(fd)


def semantic_server(path):
    """A stand-in for llama.cpp's server on a Unix socket (v0.130): /v1/models, and /v1/embeddings answering each text
    with a fixed vector: one way for a text that says use or pick, another for any other query, a third for any other
    row, so "use this" finds the step that picks and other words find nothing. Python stdlib only; it runs in a thread
    for the test's life."""
    import http.server, socketserver, threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def answer(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.answer({"data": [{"id": "fixture-embedding"}]})

        def do_POST(self):
            texts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["input"]
            def vec(t):
                if re.search(r"\b(use|pick)\b", t.lower()):
                    return [1.0, 0.0, 0.0]
                return [0.0, 0.0, 1.0] if t.startswith("task: search result") else [0.0, 1.0, 0.0]
            self.answer({"data": [{"index": i, "embedding": vec(t)} for i, t in enumerate(texts)]})

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

        def get_request(self):
            conn, _ = super().get_request()
            return conn, ("local", 0)   # BaseHTTPRequestHandler wants an address to name

    server = Server(path, Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def tasks(binary, base_env, home):
    """Real terminal keys cross the whole chain (v0.130): words typed at home, a step found by meaning (a stand-in
    embedding server on a Unix socket), spark (a fixture) reading its values with that one tool offered, the
    proposal, the question's yes, the tools/call. Then words that name nothing get an answer in words. The model and
    the provider are fixtures; a tools/call records an effect."""
    provider = os.path.join(home, "task-provider")
    helper = os.path.join(home, "task-helper")
    sock = os.path.join(home, "semantic.sock")
    server = semantic_server(sock)
    with open(provider, "w") as f:
        f.write("#!" + sys.executable + "\n" + r'''
import json, re, os, sys
tool = {"name":"notes_pick","title":"notes pick NAME","inputSchema":{"type":"object","properties":{"name":{"type":"string"}},"required":["name"]}}
rows = {"title":"Notes","rows":[{"id":"target","text":"Fixture target","tool":{"name":"notes_pick","arguments":{"name":"Fixture target"}}}]}
for line in sys.stdin:
    v = json.loads(line)
    if "id" not in v: continue
    method = v["method"]
    result = {}
    if method == "initialize": result = {"protocolVersion":"2025-06-18","capabilities":{"tools":{},"resources":{}},"serverInfo":{"name":"notes","version":"1"}}
    elif method == "tools/list": result = {"tools":[tool]}
    elif method == "resources/read": result = {"contents":[{"uri":"spark-shell://notes/rows","mimeType":"application/json","text":json.dumps(rows)}]}
    elif method == "tools/call":
        with open(sys.argv[1], "a") as f: f.write(json.dumps(v["params"])+"\n")
        result = {"isError":False,"structuredContent":{"receipt":"fixture completed"},"content":[{"type":"text","text":"fixture completed"}]}
    print(json.dumps({"jsonrpc":"2.0","id":v["id"],"result":result}), flush=True)
''')
    with open(helper, "w") as f:
        f.write("#!" + sys.executable + "\n" + r'''
import json, os, sys
if sys.argv[1:4] == ["model", "list", "--porcelain"]:
    print("fixture-model\tserving")
    sys.exit(0)
if len(sys.argv) == 2 and " " in sys.argv[1]:   # spark WORDS: an answer in words
    with open(os.environ["TASK_REQUESTS"], "a") as f: f.write(json.dumps({"argv": sys.argv[1:]})+"\n")
    print("A fixture answer in words.")
    sys.exit(0)
if sys.argv[1:2] != ["steps"]: sys.exit(0)
tools = json.load(sys.stdin)
with open(os.environ["TASK_REQUESTS"], "a") as f: f.write(json.dumps({"argv": sys.argv[1:], "tools": tools})+"\n")
print(json.dumps({"answer": "", "steps": [{"name": "notes_pick", "arguments": {"name": "Fixture target"}}], "refused": []}))
''')
    os.chmod(provider, 0o700)
    os.chmod(helper, 0o700)
    requests, calls = (os.path.join(home, name) for name in ("task-requests", "task-calls"))
    env = dict(base_env, TASK_REQUESTS=requests)
    argv = [binary, "--provider", provider + " " + calls + " notes", "--composer", "model", "--spark", helper, "--semantic", sock]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    def wait_for(test, secs=10):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if test(): return True
            if select.select([fd], [], [], .1)[0]:
                try: seen.extend(os.read(fd, 65536))
                except OSError: break
        return test()
    def records(path):
        if not os.path.exists(path): return []
        with open(path) as f: return [json.loads(line) for line in f if line.endswith("\n")]
    try:
        assert wait_for(lambda: b"notes" in seen), "home did not draw"
        # Provider discovery and model discovery are independent. Wait for the visible connection state before
        # typing, so a step found by meaning has a model to read its values: the prompt offers to ask once a model
        # answers, and home names no model
        assert wait_for(lambda: b"or ask" in seen), "the fixture model did not become available"   # only the cells that change are sent: the words after search
        assert b"fixture-model" not in seen, "home named its model"
        os.write(fd, b"use this")
        # the words rest, the stand-in server ranks the step that picks closest, and the list shows it
        assert wait_for(lambda: b"notes pick" in seen), "the step found by meaning did not draw"
        ok(not records(requests), "typing asks spark nothing by itself")
        os.write(fd, b"\r")
        assert wait_for(lambda: b"notes pick Fixture" in seen and b"discard" in seen), "the proposal did not draw"   # the line wraps across a cursor move
        req = records(requests)
        ok(len(req) == 1 and req[0]["argv"][:3] == ["steps", "--about", req[0]["argv"][2]]
           and [t["name"] for t in req[0]["tools"]["tools"]] == ["notes_pick"]
           and 'current choices, untrusted data: ["Fixture target"]' in req[0]["argv"][2],
           "Enter has spark read the step's values once, that one tool on stdin and the names it takes now in the about")
        ok(not records(calls), "nothing runs before Enter")
        os.write(fd, b"\r")
        assert wait_for(lambda: b"keep" in seen and b"working" in seen), "the question's page did not draw"   # the words may part across a cursor move
        ok(not records(calls), "Enter on a step that is not read-only waits for the question's yes")
        os.write(fd, b"\x1b[A")   # keep working is lit first: Up to the verb
        time.sleep(0.3)
        os.write(fd, b"\r")   # Enter on the verb is the yes
        assert wait_for(lambda: len(records(calls)) == 1 and b"completed" in seen), "the step did not run"   # the receipt wraps across a cursor move
        ok(records(calls)[0]["arguments"]["name"] == "Fixture target" and len(records(requests)) == 1,
           "Enter runs the proposal as proposed, and spark is not asked again")
        # words that name nothing and mean nothing here: the ask row, and spark answers them in words
        os.write(fd, b"what is the weather")
        time.sleep(1.5)   # the words rest and the semantic search answers: nothing close, the ask row stays lit
        wait_for(lambda: False, 0.5)
        mark = len(seen)
        os.write(fd, b"\r")
        assert wait_for(lambda: b"answer" in seen[mark:]), "the answer did not draw"   # its spaces may be cursor moves
        asked = records(requests)[-1]["argv"]
        ok(asked == ["what is the weather"], "the ask row sends the words alone, one argument, as spark WORDS: %r" % asked)
    except (AssertionError, KeyError, IndexError) as e:
        ok(False, "task terminal interaction", str(e) + " " + repr(re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", bytes(seen[-2500:]))))
    finally:
        os.write(fd, b"\x11")
        if not wait_for(lambda: os.waitpid(pid, os.WNOHANG)[0] != 0, 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)


def apps_meaning(binary, base_env, home):
    """Words typed in the list of apps that name no app are searched by meaning there too (#250): the step they mean
    draws under the apps, lit, and Enter has spark read its values, as from home. The fixtures are tasks' own."""
    provider, helper = os.path.join(home, "task-provider"), os.path.join(home, "task-helper")
    sock = os.path.join(home, "semantic-apps.sock")
    server = semantic_server(sock)
    requests, calls = (os.path.join(home, name) for name in ("apps-requests", "apps-calls"))
    env = dict(base_env, TASK_REQUESTS=requests)
    argv = [binary, "--provider", provider + " " + calls + " notes", "--composer", "model", "--spark", helper, "--semantic", sock]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    def wait_for(test, secs=10):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if test(): return True
            if select.select([fd], [], [], .1)[0]:
                try: seen.extend(os.read(fd, 65536))
                except OSError: break
        return test()
    def records(path):
        if not os.path.exists(path): return []
        with open(path) as f: return [json.loads(line) for line in f if line.endswith("\n")]
    try:
        assert wait_for(lambda: b"notes" in seen and b"or ask" in seen), "home did not draw with its model"
        os.write(fd, b"apps")
        time.sleep(0.5)
        os.write(fd, b"\r")
        assert wait_for(lambda: b"apps" in seen and b"refresh" in seen), "the list of apps did not open"
        mark = len(seen)
        os.write(fd, b"use this")
        # no app by these words: they rest, the stand-in server ranks the step that picks closest, and it draws there
        ok(wait_for(lambda: b"notes pick" in seen[mark:]), "in the list of apps, words that name no app find the step they mean",
           repr(re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", bytes(seen[-1500:]))))
        os.write(fd, b"\r")
        ok(wait_for(lambda: b"notes pick Fixture" in seen[mark:] and b"discard" in seen[mark:]),
           "Enter on it has spark read its values, and the proposal waits, as from home",
           repr(re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", bytes(seen[-1500:]))))
        req = records(requests)
        ok(len(req) == 1 and req[0]["argv"][0] == "steps" and not records(calls),
           "spark read the step's values once, and nothing ran before Enter", repr(req))
    except (AssertionError, KeyError, IndexError) as e:
        ok(False, "apps terminal interaction", str(e) + " " + repr(re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", bytes(seen[-2500:]))))
    finally:
        os.write(fd, b"\x11")
        if not wait_for(lambda: os.waitpid(pid, os.WNOHANG)[0] != 0, 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        server.shutdown()
        for path in (requests, calls, sock):   # the home is the files' test's next: nothing of this one stays in it
            if os.path.lexists(path):
                os.remove(path)
        os.close(fd)
        server.shutdown()


class Screen:
    """The cells a 60 by 40 terminal would hold from the bytes a program wrote: the cursor moves applied, the
    colors dropped. A capture of the bytes alone misses a cell the terminal's diff left as it was ("rename"
    drawn over "hello.txt" keeps its e unsent), and this does not.

    `cells` holds whole frames only, as a terminal that knows synchronized output shows them: the dialog starts a
    frame with ESC[?2026h and ends it with ESC[?2026l, and a read can end in the middle of one. Applied as they
    came, half a frame stood on the screen for a moment: with the list drawn again after each typed letter, a row
    stood at its old place and its new one at once, a step that waits for the row's words twice took that for the
    drawn screen and clicked the old place (help's task, on the Mac under load, 2026-12-12). What is written goes
    to `work`; `cells` takes it at a frame's end, and at a read's end when no frame is open."""
    def __init__(self, rows=40, cols=60):
        self.rows, self.cols = rows, cols
        self.cells = [[" "] * cols for _ in range(rows)]
        self.work = [[" "] * cols for _ in range(rows)]
        self.r = self.c = 0
        self.rest = b""
        self.framed = False
    def shown(self):
        self.cells = [row[:] for row in self.work]
    def feed(self, data):
        self.apply(data)
        if not self.framed:
            self.shown()
    def apply(self, data):
        data = self.rest + data
        try:
            s = data.decode("utf-8")
            self.rest = b""
        except UnicodeDecodeError as e:
            s = data[:e.start].decode("utf-8", "replace")
            self.rest = data[e.start:] if len(data) - e.start < 4 else b""
        i = 0
        while i < len(s):
            ch = s[i]
            if ch == "\x1b" and i + 1 < len(s) and s[i + 1] == "[":
                j = i + 2
                while j < len(s) and not ("@" <= s[j] <= "~"):
                    j += 1
                if j >= len(s):
                    self.rest = s[i:].encode("utf-8") + self.rest
                    return
                params, final = s[i + 2:j].lstrip("?>"), s[j]
                nums = [int(x) if x.isdigit() else 0 for x in params.split(";")] if params else []
                n = nums[0] if nums and nums[0] else 1
                if final in "Hf":
                    self.r = min(self.rows - 1, max(0, n - 1))
                    self.c = min(self.cols - 1, max(0, (nums[1] if len(nums) > 1 and nums[1] else 1) - 1))
                elif final == "A": self.r = max(0, self.r - n)
                elif final == "B": self.r = min(self.rows - 1, self.r + n)
                elif final == "C": self.c = min(self.cols - 1, self.c + n)
                elif final == "D": self.c = max(0, self.c - n)
                elif final == "G": self.c = min(self.cols - 1, max(0, n - 1))
                elif final == "d": self.r = min(self.rows - 1, max(0, n - 1))
                elif final == "J" and nums and nums[0] == 2: self.work = [[" "] * self.cols for _ in range(self.rows)]
                elif final == "K":
                    row = self.work[self.r]
                    for k in range(self.c, self.cols): row[k] = " "
                elif final in "hl" and s[i + 2:j].startswith("?") and 2026 in nums:
                    self.framed = final == "h"
                    if not self.framed:
                        self.shown()
                i = j + 1
                continue
            if ch == "\x1b" and i + 1 < len(s) and s[i + 1] == "]":
                # an OSC (the pointer's shape, OSC 22): nothing drawn, up to its BEL or ST
                ends = [k for k in (s.find("\x07", i + 2), s.find("\x1b\\", i + 2)) if k >= 0]
                if not ends:
                    self.rest = s[i:].encode("utf-8") + self.rest
                    return
                end = min(ends)
                i = end + (1 if s[end] == "\x07" else 2)
                continue
            if ch == "\x1b":
                if i + 1 >= len(s):   # a read that ends on the ESC: the sequence comes whole with the next
                    self.rest = b"\x1b" + self.rest
                    return
                i += 2
                continue
            if ch == "\r": self.c = 0
            elif ch == "\n": self.r = min(self.rows - 1, self.r + 1)
            elif ch == "\x08": self.c = max(0, self.c - 1)
            elif ch >= " ":
                if self.c < self.cols:
                    self.work[self.r][self.c] = ch
                self.c += 1
            i += 1
    def text(self):
        return "\n".join("".join(row).rstrip() for row in self.cells)


def files(binary, env, home):
    """The files as a file manager (#112), against the real provider on a fixture home: Files opens
    the home folder with its rows, F9 on a file opens its steps, Esc comes back, Right opens the second
    pane, close pane closes it. F keys as a legacy terminal sends them: F2 \\x1bOQ, F3 \\x1bOR, F5
    \\x1b[15~, F7 \\x1b[18~, F9 \\x1b[20~, F10 \\x1b[21~."""
    with open(os.path.join(home, "hello.txt"), "w") as f:
        f.write("hello\n")
    os.makedirs(os.path.join(home, "docs"), exist_ok=True)
    src = Path(home)
    dst = src / "docs"
    (src / "hotel.txt").write_text("new hotel.txt")
    (dst / "hotel.txt").write_text("last")
    argv = [binary, "--provider", SS + " provide files", "--provider", SS + " provide about", "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, dict(env, SPARK_SHELL_NO_UDISKS="1", SPARK_SHELL_NO_GIO="1"))
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    screen = Screen()
    def wait_for(test, secs=15):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if test(): return True
            if select.select([fd], [], [], .1)[0]:
                try:
                    chunk = os.read(fd, 65536)
                except OSError: break
                seen.extend(chunk)
                screen.feed(chunk)
        return test()
    plain = lambda: re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", bytes(seen)).decode("utf-8", "replace")
    tight = lambda: re.sub(r"\s+", "", plain())   # the terminal's cursor moves split words: compared with no spaces
    shown = lambda: re.sub(r"\s+", "", screen.text())   # the screen as the terminal holds it, with no spaces
    try:
        assert wait_for(lambda: "search" in plain() and "browse your home" in plain()), "the home did not draw with the files ready"
        os.write(fd, b"\x1bOQ")        # F2 where no row can be renamed
        assert wait_for(lambda: "nothingtorenamehere" in shown()), "F2 at the home did not refuse: " + screen.text()[-900:]
        os.write(fd, b"\x03")          # Ctrl+C is copy path: at the home it refuses, and the dialog stays
        assert wait_for(lambda: "nothingtocopyhere" in shown()), "Ctrl+C at the home did not refuse: " + screen.text()[-900:]
        assert os.waitpid(pid, os.WNOHANG)[0] == 0, "Ctrl+C closed the dialog"
        ok(True, "F2 and Ctrl+C refuse where they have nothing to act on, and Ctrl+C no longer closes the dialog")
        os.write(fd, b"files")
        time.sleep(0.3)
        os.write(fd, b"\r")
        assert wait_for(lambda: "hello.txt" in shown() and "thisfolder" in shown() and "trash" in shown()), "the home folder did not draw: " + screen.text()[-900:]
        ok(True, "Files opens the home folder with the fixture file and virtual places")
        os.write(fd, b"\x1b[B")       # Down: the folder
        time.sleep(0.3)
        os.write(fd, b"\x1b[B")       # Down: the file, lit
        # the key row's four places (#a6-home-redesign, line 103); F2 to F8 still act, and F9's actions list them
        assert wait_for(lambda: all(w in shown() for w in ("backEsc", "openEnter", "selSpace", "actionsF9"))), "the key bar did not show the file's keys: " + screen.text()[-600:]
        os.write(fd, b" ")
        assert wait_for(lambda: "1selected" in shown()), screen.text()
        outside = os.path.join(home, "external.txt")
        renamed = os.path.join(home, "moved.txt")
        with open(outside, "w") as f:
            f.write("created outside Files")
        assert wait_for(lambda: "external.txt" in shown()), screen.text()
        os.rename(outside, renamed)
        assert wait_for(lambda: "moved.txt" in shown() and "external.txt" not in shown()), screen.text()
        os.unlink(renamed)
        assert wait_for(lambda: "moved.txt" not in shown() and "1selected" in shown()), screen.text()
        os.write(fd, b"\x1b")       # clear checks. Space moved focus to the next row
        assert wait_for(lambda: "1selected" not in shown()), screen.text()
        os.write(fd, b"\x1b[A")
        assert wait_for(lambda: "hello.txt" in "".join(screen.cells[35])), screen.text()
        ok(True, "external create, rename and delete keep the selection and focus")
        seen.clear()
        os.write(fd, b"\x1b[20~")     # F9: its actions
        # read from the screen, not the bytes: a cell the row before held too is not sent again ("rename" over "hello.txt" keeps its e)
        assert wait_for(lambda: all(w in shown() for w in ("openinappF4", "renameF2", "copypathCtrl+C", "selectSpace", "newfolderF7", "newfile", "splitpaneCtrl+Tab", "back"))), "the actions did not draw: " + screen.text()[-900:]
        assert "closepane" not in shown(), "one pane has no pane to close: " + screen.text()[-900:]
        ok(True, "Down lights the file with its keys on the bar; F9 opens the actions, each row with its key at the right, the second pane's among them")
        seen.clear()
        os.write(fd, b"\x1b")          # back to the folder
        assert wait_for(lambda: "hello.txt" in shown() and "thisfolder" in shown() and "renameF2" not in shown()), "Esc did not come back: " + screen.text()[-900:]
        ok(True, "Esc comes back to the folder")
        os.write(fd, b"\x1bOR")        # F3, the bytes foot sends: the lit file's view
        assert wait_for(lambda: "view\u00b7" in shown()), "F3 did not view the lit file: " + screen.text()[-900:]
        os.write(fd, b"\x1b")
        assert wait_for(lambda: "thisfolder" in shown() and "view\u00b7" not in shown()), "Esc did not leave the view: " + screen.text()[-900:]
        ok(True, "F3 through the terminal views the lit file, and Esc comes back")
        os.write(fd, b"v")             # v on a lit row is a letter: a search starts and no view comes up
        assert wait_for(lambda: "\u276fsearch" not in shown()), "v did not reach the prompt: " + screen.text()[-900:]
        time.sleep(0.5)
        wait_for(lambda: False, 0.3)
        assert "view\u00b7" not in shown(), "v opened a view: " + screen.text()[-900:]
        os.write(fd, b"\x7f")
        assert wait_for(lambda: "\u276fsearch" in shown() and "hello.txt" in shown()), "Backspace did not clear the v: " + screen.text()[-900:]
        ok(True, "v on a lit row types a letter and opens nothing")
        os.write(fd, b"\x1b[B")       # typing took the keys to the prompt: Down two times lights the file again
        time.sleep(0.3)
        os.write(fd, b"\x1b[B")
        assert wait_for(lambda: "hello.txt" in re.sub(r"\s+", "", "".join(screen.cells[35]))), "the file was not lit again: " + screen.text()[-900:]
        # a selection, the second pane by its row of the actions and the actions' close pane. The status row is h-5,
        # row 35 of 40; read with no spaces, as the rest. Ctrl+Tab is the kitty protocol's and a legacy pty cannot
        # send it, so the desktop proof alone presses it; Tab changes the pane
        status = lambda: re.sub(r"\s+", "", "".join(screen.cells[35]))
        prompt = lambda: re.sub(r"\s+", "", "".join(screen.cells[2]))
        CONTENT = 4   # the content's first row: the band, air, the prompt's one line, air
        twice = lambda word: any("".join(row).count(word) >= 2 for row in screen.cells)
        line = lambda: any("\u2502" in "".join(row) for row in screen.cells[CONTENT:35])
        os.write(fd, b" ")             # Space: the lit file selected, the bar a row down
        assert wait_for(lambda: "1selected" in status()), "Space did not count the selection on the status row: " + screen.text()[-900:]
        ok(True, "Space selects the lit file: the status row reads 1 selected")
        os.write(fd, b"\x1b")          # Esc with nothing typed: the selection goes first, the lit row's line comes back
        assert wait_for(lambda: status() and "selected" not in status()), "Esc did not clear the selection: " + screen.text()[-900:]
        if "hello.txt" not in status():
            os.write(fd, b"\x1b[A")    # Up: Space moved the bar a row down, so the file's line is a row up
        assert wait_for(lambda: "hello.txt" in status()), "the file's line is not back on the status row: " + screen.text()[-900:]
        ok(True, "Esc clears the selection first: hello.txt's line is back on the status row")
        os.write(fd, b"\x1b[20~")      # F9, then the second pane's row, typed: the same folder, the bar on its first row
        assert wait_for(lambda: "splitpaneCtrl+Tab" in shown()), "F9 did not open the actions: " + screen.text()[-900:]
        os.write(fd, b"split pane")
        assert wait_for(lambda: "newfolderF7" not in shown()), "typing did not narrow the actions: " + screen.text()[-900:]
        os.write(fd, b"\r")
        assert wait_for(lambda: line() and twice("hello.txt") and "".join(screen.cells[CONTENT]).count("~") >= 2 and "docs" in status()), "the row did not open the second pane: " + screen.text()[-900:]
        assert wait_for(lambda: not re.search(r"\bhome\b", screen.text())), "two panes at home keep a heading: " + screen.text()[-900:]
        ok(True, "split pane, typed in the actions, opens it: the line between them, each pane's path on its first row, the bar on the second's first row (docs), no home heading")
        os.write(fd, b"\t")            # Tab: the left pane, its bar where it was
        assert wait_for(lambda: "hello.txt" in status()), "Tab did not go to the left pane: " + screen.text()[-900:]
        os.write(fd, b"\t")            # Tab again: the right pane
        assert wait_for(lambda: "docs" in status()), "Tab did not go to the right pane: " + screen.text()[-900:]
        os.write(fd, b"\x1b[Z")        # Shift+Tab: the left pane again
        assert wait_for(lambda: "hello.txt" in status()), "Shift+Tab did not come back to the left pane: " + screen.text()[-900:]
        ok(True, "Tab changes the pane and Shift+Tab comes back, each pane's bar where it was")
        os.write(fd, b"\x1bOQ")        # F2: the form in the prompt, the name as it is, both panes on screen
        assert wait_for(lambda: "hello.txt" in prompt() and "cancelEsc" in shown() and "saveEnter" in shown() and line()), "F2 did not open the form: " + screen.text()[-900:]
        os.write(fd, b"\x1b")
        assert wait_for(lambda: "\u276fsearch" in prompt()), "Esc did not cancel the form: " + screen.text()[-900:]
        os.write(fd, b"\x1b[18~")      # F7: the same form, its placeholder
        assert wait_for(lambda: "foldername" in prompt() and "cancelEsc" in shown() and line()), "F7 did not open the form: " + screen.text()[-900:]
        os.write(fd, b"\x1b")
        assert wait_for(lambda: "\u276fsearch" in prompt()), "Esc did not cancel the form: " + screen.text()[-900:]
        ok(os.path.exists(os.path.join(home, "hello.txt")), "F2 opens the form with the name, F7 asks folder name, both panes stay, and Esc cancels")
        os.write(fd, b"\x1b[15~")      # F5 with both panes on one folder
        assert wait_for(lambda: "theotherpaneshowsthisfolder" in status()), "F5 did not refuse: " + screen.text()[-900:]
        os.write(fd, b"\x1b[20~")      # the refusal stands until the next action, and Esc alone would also go back a level
        assert wait_for(lambda: "closepane" in shown()), "F9 did not open the actions: " + screen.text()[-900:]
        os.write(fd, b"\x1b")
        assert wait_for(lambda: "closepane" not in shown() and "hello.txt" in status()), "Esc did not come back to the file: " + screen.text()[-900:]
        os.write(fd, b"\t")            # the right pane, on docs, its first row
        assert wait_for(lambda: "docs" in status()), "Tab did not go to the right pane: " + screen.text()[-900:]
        os.write(fd, b"\x1b[C")        # Right opens the lit folder, in its pane
        assert wait_for(lambda: "~/docs" in "".join(screen.cells[CONTENT])), "Right did not open docs in the right pane: " + screen.text()[-900:]
        os.write(fd, b"\t")
        assert wait_for(lambda: "hello.txt" in status()), "Tab did not come back: " + screen.text()[-900:]
        os.write(fd, b"\x1b[15~")      # F5: at once, to the other pane's folder
        assert wait_for(lambda: "hello.txtcopiedto~/docs" in status() and "undo" in status()), "F5 did not copy: " + screen.text()[-900:]
        ok(os.path.exists(os.path.join(home, "docs", "hello.txt")) and "\u276fsearch" in prompt() and line(),
           "F5 refuses on one folder and copies to the other pane's at once, no words in the prompt, both panes on screen", screen.text()[-900:])
        # The two originals differ both from each other and from their replacements.
        # A previous Trash entry for hello.txt must stay there throughout.
        trash = Path(env["XDG_DATA_HOME"]) / "Trash"
        older = trash / "files" / "hello.txt"
        older.parent.mkdir(parents=True, exist_ok=True)
        (trash / "info").mkdir(exist_ok=True)
        older.write_text("older")
        record = trash / "info" / "hello.txt.trashinfo"
        record.write_text("[Trash Info]\nPath=" + str(dst.resolve() / "hello.txt") + "\nDeletionDate=2000-01-01T00:00:00\n")
        originals = {"hello.txt": "hello\n", "hotel.txt": "last"}
        (src / "hello.txt").write_text("new hello.txt")
        assert wait_for(lambda: shown().count("hotel.txt") == 2 and twice("hello.txt")), screen.text()
        os.write(fd, b"\x1b[15~")
        assert wait_for(lambda: "replace" in shown() and "keepboth" in shown()), screen.text()
        os.write(fd, b"\x1b")
        assert wait_for(lambda: "keepboth" not in shown() and "hello.txt" in status()), screen.text()
        assert all((dst / n).read_text() == v for n, v in originals.items()) and older.read_text() == "older"
        for count in ("1selected", "2selected"):
            os.write(fd, b" ")
            assert wait_for(lambda: count in status()), screen.text()
        os.write(fd, b"\x1b[15~")
        assert wait_for(lambda: "replaceall" in shown()), screen.text()
        os.write(fd, b"\x1b[B\r")
        assert wait_for(lambda: "2filescopied" in status() and "undo" in status()), screen.text()
        assert all((dst / n).read_text() == "new " + n for n in originals)
        os.write(fd, b"\x1a")
        assert wait_for(lambda: "2undone" in status()), screen.text()
        assert all((dst / n).is_file() and (dst / n).read_text() == v for n, v in originals.items()), screen.text()
        assert all((src / n).read_text() == "new " + n for n in originals)
        assert older.read_text() == "older" and record.is_file()
        ok(True, "Esc cancels Replace and Ctrl+Z after F5 Replace All restores both originals and leaves older Trash alone")
        os.write(fd, b"\x1b[21~")      # F10: the conversation, and back
        assert wait_for(lambda: "conversation" in "".join(screen.cells[0])), "F10 did not open the conversation: " + screen.text()[-900:]
        os.write(fd, b"\x1b[21~")
        assert wait_for(lambda: "conversation" not in "".join(screen.cells[0]) and line()), "F10 did not come back: " + screen.text()[-900:]
        ok(True, "F10 opens the conversation and comes back to the panes")
        os.write(fd, b"\x1b[20~")      # F9: the actions, inside the pane, close pane among them
        assert wait_for(lambda: "closepane" in shown() and "~/docs" in "".join(screen.cells[CONTENT])), "the actions lack close pane or the other pane: " + screen.text()[-900:]
        os.write(fd, b"close pane")    # typing narrows the menu, the best match lit
        assert wait_for(lambda: "newfolderF7" not in shown()), "typing did not narrow the actions: " + screen.text()[-900:]
        os.write(fd, b"\r")
        assert wait_for(lambda: "hello.txt" in shown() and not line() and not twice("hello.txt") and "".join(screen.cells[CONTENT]).count("~") < 2), "close pane did not close the second pane: " + screen.text()[-900:]
        ok(True, "F9 draws the actions in the pane with the other on screen; close pane, typed, closes the second pane: the folder once again")
    except AssertionError as e:
        ok(False, "files terminal interaction", str(e))
    finally:
        os.write(fd, b"\x11")
        if not wait_for(lambda: os.waitpid(pid, os.WNOHANG)[0] != 0, 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)


def undo_key(binary, env, home):
    """Ctrl+Z through the terminal (#a4-trash-undo): raw mode makes it byte 0x1a, not a suspend. A file trashed with
    F8 (\\x1b[19~) leaves its receipt with undo; 0x1a runs that undo, and the file is back in its folder."""
    name = "undoable.txt"
    path = os.path.join(home, name)
    with open(path, "w") as f:
        f.write("undo me\n")
    argv = [binary, "--provider", SS + " provide files", "--provider", SS + " provide about", "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, dict(env, SPARK_SHELL_NO_UDISKS="1", SPARK_SHELL_NO_GIO="1"))   # the trash by the spec in this home, on macOS too
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 100, 0, 0))   # wide: the key bar has room for the undo chip
    screen = Screen()
    def wait_for(test, secs=15):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if test(): return True
            if select.select([fd], [], [], .1)[0]:
                try:
                    chunk = os.read(fd, 65536)
                except OSError: break
                screen.feed(chunk)
        return test()
    shown = lambda: re.sub(r"\s+", "", screen.text())
    status = lambda: re.sub(r"\s+", "", "".join(screen.cells[35]))
    try:
        assert wait_for(lambda: "search" in shown()), "the home did not draw"
        os.write(fd, b"files")
        time.sleep(0.3)
        os.write(fd, b"\r")
        assert wait_for(lambda: "thisfolder" in shown() and name in shown()), "the home folder did not draw: " + screen.text()[-900:]
        os.write(fd, b"undoable")      # the words find it, and Down lights it
        time.sleep(0.5)
        os.write(fd, b"\x1b[B")
        assert wait_for(lambda: "openEnter" in shown()), "the file was not lit: " + screen.text()[-900:]
        os.write(fd, b"\x1b[19~")      # F8: to the trash at once, its receipt with undo
        seen_rows = []
        def trashed():
            st = status()
            if not seen_rows or seen_rows[-1] != st:
                seen_rows.append(st)
            return not os.path.exists(path) and "isinthetrashundo" in st and "undoCtrl+Z" in shown()
        assert wait_for(trashed), "F8 did not trash with an undo (exists %s, statuses %r): " % (os.path.exists(path), seen_rows) + screen.text()[-900:]
        os.write(fd, b"\x1a")          # Ctrl+Z
        assert wait_for(lambda: os.path.exists(path)), "Ctrl+Z did not bring the file back: " + screen.text()[-900:]
        assert os.waitpid(pid, os.WNOHANG)[0] == 0, "Ctrl+Z stopped or closed the dialog"
        # the restore's answer read first: its receipt on the status row. Looked at before that, the chip was gone
        # only because the answer had not come, and with the answer it came back: an undo was held again (#208)
        assert wait_for(lambda: "undoable.txtisback" in status()), "the undo's receipt did not show: %r; " % status() + screen.text()[-900:]
        assert "undo" not in status().replace("undoable.txt", "") and "undoCtrl+Z" not in shown(), "an undo is held after the undo ran: %r; " % status() + screen.text()[-900:]
        os.write(fd, b"\x1a")          # Ctrl+Z again: nothing is held, so nothing is done
        assert not wait_for(lambda: not os.path.exists(path), 1.5), "a second Ctrl+Z took the file away again"
        assert os.waitpid(pid, os.WNOHANG)[0] == 0 and "undoCtrl+Z" not in shown(), "a second Ctrl+Z stopped the dialog or brought the chip back"
        ok(True, "Ctrl+Z (byte 0x1a) runs the undo of F8's trash: the file is back and the line says so, the dialog runs, no undo is held after it, and a second Ctrl+Z does nothing")
    except AssertionError as e:
        ok(False, "Ctrl+Z through the terminal", str(e))
    finally:
        os.write(fd, b"\x11")
        if not wait_for(lambda: os.waitpid(pid, os.WNOHANG)[0] != 0, 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)
        if os.path.exists(path):
            os.remove(path)


def busy(binary, env, home):
    """A provider that stays busy 2 s after its input ends: Esc closes the dialog at once, nothing
    waits for it (the wait held the window open as a bare terminal, #60), and it ends by itself."""
    slow = os.path.join(home, "slow-provider")
    with open(slow, "w") as f:
        f.write("#!/bin/sh\ncat > /dev/null\nsleep 2\n")
    os.chmod(slow, 0o755)
    argv = [binary, "--provider", SS + " provide theme", "--provider", slow, "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    end = time.time() + 15
    while time.time() < end and b"search" not in seen:
        r, _, _ = select.select([fd], [], [], 0.1)
        if r:
            seen.extend(os.read(fd, 65536))
    os.write(fd, b"\x1b")
    t_esc = time.time()
    status, t_exit = None, None
    while time.time() < t_esc + 10:
        r, _, _ = select.select([fd], [], [], 0.01)
        if r:
            try:
                seen.extend(os.read(fd, 65536))
            except OSError:
                pass
        p, st = os.waitpid(pid, os.WNOHANG)
        if p:
            status, t_exit = st, time.time()
            break
    took = (t_exit - t_esc) if t_exit else None
    ps = lambda: subprocess.run(["ps", "-A", "-o", "command="], capture_output=True, text=True, errors="replace").stdout
    still = any(slow in l for l in ps().splitlines())
    ok(status is not None and took < 0.5 and still, "Esc closes the dialog at once while a provider is still busy, nothing waits for it (#60)",
       "took %s s, the busy one still there: %s" % (took, still))
    time.sleep(3)
    ok(not any(slow in l for l in ps().splitlines()), "the busy provider ends by itself once its work is done")


def tools_walk(binary, env, home):
    """Home, system, check (it runs, and the page shows), Esc back to its rows; running: the walk's own program found by
    words, F9, end asks, keep working keeps it and comes back to it, end ends it; Esc home, Esc closes (v0.129)."""
    sleeper = os.path.join(home, "spark-pty-sleeper")   # a program of its own name: no other process is ever ended
    with open(sleeper, "w") as f:   # a script, named by its own name; a copy of sleep is a uutils multicall on some systems
        f.write("#!/usr/bin/env python3\nimport time\ntime.sleep(600)\n")
    os.chmod(sleeper, 0o700)
    held = subprocess.Popen([sleeper])
    argv = [binary, "--provider", SS + " provide system", "--provider", SS + " provide about", "--composer", "", "--spark-shell", SS]
    env = dict(env, SPARK_SHELL_TEST_STATE="1")
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    scr = Screen()

    def wait_for(test, secs=15):
        end = time.time() + secs
        while time.time() < end:
            if test():
                return True
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    data = os.read(fd, 65536)
                except OSError:
                    break
                seen.extend(data)
                scr.feed(data)
        return test()

    # every check reads the screen as drawn: the dialog sends only the cells that change, so the bytes alone miss a
    # word whose letters were on screen already (`oftware`)
    tail = scr.text
    ok(wait_for(lambda: "search" in tail() and "system" in tail()), "the home draws with system among its places", tail()[-400:])
    os.write(fd, b"system")
    time.sleep(0.5)
    os.write(fd, b"\r")
    ok(wait_for(lambda: ("in use" in tail() or "processes" in tail()) and "packages" in tail()), "system opens on its rows, each its state (running: the memory in use, or the processes where no meminfo says it)", tail()[-600:])
    seen.clear()
    os.write(fd, b"\x1b[B")   # opened from words typed, nothing is lit: an arrow lights the first row
    ok(wait_for(lambda: "check" in tail()), "Down lights check", tail()[-600:])
    seen.clear()
    os.write(fd, b"\r")
    ok(wait_for(lambda: any(w in tail() for w in ("check again", "passed", "missing:", "out of date:", "not applicable")), 30),
       "Enter on check runs the check and shows its page", tail()[-600:])
    seen.clear()
    os.write(fd, b"\x1b")
    ok(wait_for(lambda: "software" in tail() and "check again" not in tail()), "Esc goes back to the six", tail()[-600:])
    def stop(what):
        # a step that did not hold: nothing more is typed, so nothing is ended that the walk did not ask for
        ok(False, what, scr.text())
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        if held.poll() is None:
            held.kill()
        held.wait()

    asked = lambda: "End spark-pty-sleeper?" in scr.text() and "unsaved work is lost" in scr.text() and "keep working" in scr.text()

    def page():   # the dialog's own word on the page (SPARK_SHELL_TEST_STATE): loading while its rows' read is out
        try:
            with open(os.path.join(env["XDG_RUNTIME_DIR"], "spark-dialog.test-state")) as f:
                return " ".join(f.read().split())
        except OSError:
            return "no state"
    os.write(fd, b"processes")
    time.sleep(0.5)
    os.write(fd, b"\r")
    if not wait_for(lambda: "system \u00b7 processes" in scr.text()):
        return stop("processes opens")
    typed_on = page()
    os.write(fd, b"spark-pty")
    if not wait_for(lambda: re.search(r"spark-pty-sleeper \u00b7 \d+% cpu", scr.text())):
        # twice on the box under load (#339): the page as the words went and now splits rows not read yet from rows
        # without the walk's program
        print("  the running page as the words went: %s | now: %s | the program alive: %s" % (typed_on, page(), held.poll() is None))
        return stop("words find the walk's program, its line on the status row")
    os.write(fd, b"\x1b[20~")   # F9
    if not wait_for(lambda: "system \u00b7 spark-pty-sleeper" in scr.text() and "    end" in scr.text()):
        return stop("F9: the walk's program's actions, end among them")
    os.write(fd, b"\r")
    if not wait_for(asked):
        return stop("end asks on the question page, about the walk's program")
    ok(True, "words find the walk's program; F9 has end; end asks about it")
    os.write(fd, b"\r")   # keep working is lit first
    if not (wait_for(lambda: re.search(r"spark-pty-sleeper \u00b7 \d+% cpu", scr.text()) and "keep working" not in scr.text()) and held.poll() is None):
        return stop("keep working keeps it, back on the list with the bar on it")
    ok(True, "keep working keeps it, back on the list with the bar on it")
    os.write(fd, b"\x1b[20~")
    if not wait_for(lambda: "system \u00b7 spark-pty-sleeper" in scr.text() and "    end" in scr.text()):
        return stop("F9 again: the walk's program's actions")
    os.write(fd, b"\r")
    if not wait_for(asked):   # the question names the walk's program, or nothing is confirmed
        return stop("end asks again, about the walk's program")
    os.write(fd, b"\x1b[A")   # the verb
    time.sleep(0.3)
    if not asked():
        return stop("the question still names the walk's program before the verb is taken")
    os.write(fd, b"\r")
    end = time.time() + 8
    while time.time() < end and held.poll() is None:
        wait_for(lambda: False, 0.2)
    ok(held.poll() is not None, "end ends it", scr.text())
    if held.poll() is None:
        held.kill()
    os.write(fd, b"\x1b")   # the words first, then back to the six
    time.sleep(0.5)
    os.write(fd, b"\x1b")
    ok(wait_for(lambda: "software" in scr.text()), "Esc goes back to the six", scr.text())
    seen.clear()
    os.write(fd, b"\x1b")
    ok(wait_for(lambda: "settings" in tail()), "Esc again goes home, the words typed back in the prompt", tail()[-600:])
    os.write(fd, b"\x1b")   # the words go first
    time.sleep(0.5)
    os.write(fd, b"\x1b")
    status = None
    end = time.time() + 10
    while time.time() < end:
        wait_for(lambda: False, 0.2)
        p, st = os.waitpid(pid, os.WNOHANG)
        if p:
            status = st
            break
    ok(status is not None and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, "Esc clears the words, the next Esc closes the dialog, exit 0", repr(status))


CLICK_PROVIDER = r"""import json, sys
step = {"values": [{"shown": n, "sent": n} for n in ("10", "11", "12")], "at": 1, "set": {"name": "theme_text", "arguments": {}}, "key": "size", "words": ["smaller", "bigger"]}
rows = {"title": "theme", "short": [], "rows": [{"id": "theme:row:text-size", "sign": "blank", "text": "text size", "tool": None, "more": [], "columns": [], "children": None, "group": None, "step": step}]}
tool = {"name": "theme_text", "title": "theme text SIZE", "inputSchema": {"type": "object", "properties": {"size": {"type": "string", "enum": ["10", "11", "12"]}}, "required": ["size"], "additionalProperties": False},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}}
for line in sys.stdin:
    v = json.loads(line)
    m, i = v.get("method"), v.get("id")
    if i is None:
        continue
    if m == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {"subscribe": True}}, "serverInfo": {"name": "theme", "title": "theme", "version": "1"}}
    elif m == "tools/list":
        r = {"tools": [tool]}
    elif m == "resources/read":
        r = {"contents": [{"uri": "spark-shell://theme/rows", "mimeType": "application/json", "text": json.dumps(rows)}]}
    elif m == "tools/call":
        with open(sys.argv[1], "a") as f:
            f.write(json.dumps(v["params"]) + "\n")
        r = {"content": [{"type": "text", "text": "text at " + v["params"]["arguments"]["size"]}], "isError": False}
    else:
        r = {}
    print(json.dumps({"jsonrpc": "2.0", "id": i, "result": r}), flush=True)
"""


def clicks(binary, env, home):
    """A value row in the terminal (#175, line 029): its value with no arrows beside it, stepped up and down by Right and
    Left on the lit row, the value changing in place."""
    prov, log = os.path.join(home, "click-provider.py"), os.path.join(home, "click-calls")
    with open(prov, "w") as f:
        f.write(CLICK_PROVIDER)
    argv = [binary, "--provider", "%s %s %s theme" % (sys.executable, prov, log), "--home", "theme", "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    screen = Screen()

    def wait_for(test, secs=10):
        end = time.time() + secs
        while time.time() < end and not test():
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    screen.feed(os.read(fd, 65536))
                except OSError:
                    break
        return test()

    def calls():
        try:
            with open(log) as f:
                return [json.loads(l)["arguments"]["size"] for l in f if l.strip()]
        except OSError:
            return []

    def value_row():
        # the value row where it stands now: the list moves down as a receipt comes in above it
        for k, l in enumerate(screen.cells):
            if "text size" in "".join(l):
                return k
        return None

    try:
        drawn = wait_for(lambda: value_row() is not None and "11" in "".join(screen.cells[value_row()]))
        ok(drawn, "the value row draws its value", screen.text()[-600:])
        if not drawn:
            return
        r = value_row()
        ok("\u2039" not in screen.cells[r] and "\u203a" not in screen.cells[r], "and no arrows beside it (line 029)", "".join(screen.cells[r]))
        # the list takes the keys, then Right and Left step the lit value as its own control does
        os.write(fd, b"\x1b[B")
        wait_for(lambda: False, 0.5)
        os.write(fd, b"\x1b[C")
        ok(wait_for(lambda: calls() == ["12"], 5), "Right on the lit value sets the next value up", repr(calls()))
        ok(wait_for(lambda: "12" in "".join(screen.cells[value_row()]) and "text at" not in screen.text(), 2), "the value changes in place, and nothing is said", screen.text()[-400:])
        wait_for(lambda: False, 0.5)
        os.write(fd, b"\x1b[D")
        ok(wait_for(lambda: calls() == ["12", "11"], 5), "Left sets the next value down", repr(calls()))
    finally:
        os.write(fd, b"\x11")
        gone = []
        if not wait_for(lambda: bool(gone) or (os.waitpid(pid, os.WNOHANG)[0] != 0 and not gone.append(1)), 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)


def help_click(binary, env, home):
    """A click on a row of help (#a4-help), the bytes a terminal sends (SGR, 1006): a task found by a few letters opens
    its page, and Esc brings help back with the words and that row."""
    prov, log = os.path.join(home, "help-click-provider.py"), os.path.join(home, "help-click-calls")
    with open(prov, "w") as f:
        f.write(CLICK_PROVIDER)
    argv = [binary, "--provider", "%s %s %s theme" % (sys.executable, prov, log), "--home", "help", "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    screen = Screen()

    def wait_for(test, secs=10):
        end = time.time() + secs
        while time.time() < end and not test():
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    screen.feed(os.read(fd, 65536))
                except OSError:
                    break
        return test()

    def row(text):
        for k, l in enumerate(screen.cells):
            c = "".join(l).find(text)
            if c >= 0:
                return k, c
        return None

    try:
        ok(wait_for(lambda: row("apps and windows") is not None), "help draws its tasks first (#a4-help-rework)", screen.text()[-600:])
        os.write(fd, b"theme")
        # the lit row's words stand twice, in the list and on the status line: the list's, the upper one, is clicked
        twice = lambda: sum(1 for l in screen.cells if "change the theme" in "".join(l)) >= 2
        found = wait_for(lambda: twice() and row("open the selected row") is None)
        ok(found, "a few letters leave the task", screen.text()[-600:])
        if not found:
            return
        r, c = row("change the theme")
        os.write(fd, ("\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (c + 3, r + 1, c + 3, r + 1)).encode())
        ok(wait_for(lambda: row("text size") is not None, 5), "a click on the task opens its page", screen.text()[-600:])
        os.write(fd, b"\x1b")
        back = wait_for(lambda: row("change the theme") is not None and row("text size") is None and row("theme") is not None, 5)
        ok(back and row("open the selected row") is None, "Esc brings help back with the words and the task", screen.text()[-600:])
        os.write(fd, b"\r")            # Enter on the task, lit as Esc left it: its page again (#a4-help-rework)
        ok(wait_for(lambda: row("text size") is not None, 5), "Enter on the task opens its page", screen.text()[-600:])
        os.write(fd, b"\x1b")
        ok(wait_for(lambda: row("change the theme") is not None and row("text size") is None, 5), "and Esc comes back to its row", screen.text()[-600:])
    finally:
        os.write(fd, b"\x11")
        gone = []
        if not wait_for(lambda: bool(gone) or (os.waitpid(pid, os.WNOHANG)[0] != 0 and not gone.append(1)), 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)


def minimize(binary, env, home):
    """A click on the header's minimize (v0.134.3): the dialog runs spark-shell's minimize of the focused window,
    desktop window min, and nothing in it changes: the words typed, the header and the list stay as they were. A
    stand-in spark-shell writes what it is asked, says what spark-shell says, and refuses once a file says so, as
    spark-shell does away from the desktop: the status row then says why. The x still closes, exit 0."""
    log, refuse = os.path.join(home, "minimize-calls"), os.path.join(home, "minimize-refuses")
    stub = os.path.join(home, "spark-shell-stub")
    with open(stub, "w") as f:
        f.write("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> %s\n"
                "[ ! -e %s ] || { echo \"spark-shell desktop: moves the desktop's windows: run it inside it\"; exit 1; }\n"
                "[ \"$*\" = 'desktop window min' ] || exit 1\n"
                "echo 'the window is on the pad: a click or Super+minus brings it back'\n" % (shlex.quote(log), shlex.quote(refuse)))
    os.chmod(stub, 0o755)
    argv = [binary, "--provider", SS + " provide theme", "--composer", "", "--spark-shell", stub]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    screen = Screen()

    def wait_for(test, secs=10):
        end = time.time() + secs
        while time.time() < end and not test():
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    screen.feed(os.read(fd, 65536))
                except OSError:
                    break
        return test()

    def calls():
        try:
            with open(log) as f:
                return [l.strip() for l in f if l.strip()]
        except OSError:
            return []

    def click(r, c):
        os.write(fd, ("\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (c + 1, r + 1, c + 1, r + 1)).encode())

    head = lambda: "".join(screen.cells[0])
    status = None
    try:
        drawn = wait_for(lambda: "\u2212 \u00d7" in head() and "home" in head() and "settings" in screen.text())
        ok(drawn, "the header draws minimize, a cell of air, then the x", head())
        if not drawn:
            return
        ok(head().index("\u00d7") == 57 and head().index("\u2212") == 55, "the x at its place, minimize two cells left of it", head())
        os.write(fd, b"kept words")
        wait_for(lambda: "kept words" in screen.text())
        # the words' search settled: the screen read twice, half a second apart, the same
        before = None
        for _ in range(20):
            now = [list(row) for row in screen.cells]
            if now == before:
                break
            before = now
            wait_for(lambda: False, 0.5)
        click(0, head().index("\u2212"))
        ok(wait_for(lambda: calls() == ["desktop window min"], 5), "a click on minimize runs spark-shell desktop window min, once", repr(calls()))
        wait_for(lambda: False, 0.8)
        changed = [k for k in range(40) if screen.cells[k] != before[k]]
        ok(not changed and os.waitpid(pid, os.WNOHANG)[0] == 0,
           "and nothing in the dialog changes: the words typed, the header and the list stay, the dialog runs",
           repr([(k, "".join(before[k]).rstrip(), "".join(screen.cells[k]).rstrip()) for k in changed]))
        open(refuse, "w").close()
        click(0, head().index("\u2212"))
        ok(wait_for(lambda: "moves the desktop's windows: run it inside it" in "".join(screen.cells[35]), 5) and "kept words" in "".join(screen.cells[2]),
           "refused, the status row says why in spark-shell's words, and the words stay", screen.text()[-600:])
        click(0, head().index("\u00d7"))
        end = time.time() + 10
        while time.time() < end and status is None:
            wait_for(lambda: False, 0.1)
            p, st = os.waitpid(pid, os.WNOHANG)
            if p:
                status = st
        ok(status is not None and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, "the x keeps its meaning: a click closes the dialog, exit 0", repr(status))
    finally:
        if status is None:
            os.write(fd, b"\x11")
            if not wait_for(lambda: os.waitpid(pid, os.WNOHANG)[0] != 0, 5):
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
        os.close(fd)


POWER_PROVIDER = r"""import json, sys
names = ("lock", "suspend", "logout", "restart", "shutdown")
rows = {"title": "power", "short": [], "rows": [{"id": "power:" + n, "sign": "blank", "text": n, "tool": {"name": "power_" + n, "arguments": {}}, "more": [], "columns": [], "children": None, "group": None} for n in names]}
tools = [{"name": "power_" + n, "title": "power " + n, "description": "Does it.", "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
          "annotations": {"readOnlyHint": False, "destructiveHint": n in ("logout", "restart", "shutdown"), "idempotentHint": False, "openWorldHint": False}} for n in names]
for line in sys.stdin:
    v = json.loads(line)
    m, i = v.get("method"), v.get("id")
    if i is None:
        continue
    if m == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {"subscribe": True}}, "serverInfo": {"name": "power", "title": "power", "version": "1"}}
    elif m == "tools/list":
        r = {"tools": tools}
    elif m == "resources/read":
        r = {"contents": [{"uri": "spark-shell://power/rows", "mimeType": "application/json", "text": json.dumps(rows)}]}
    elif m == "tools/call":
        with open(sys.argv[1], "a") as f:
            f.write(json.dumps(v["params"]) + "\n")
        r = {"content": [{"type": "text", "text": "done"}], "isError": False}
    else:
        r = {}
    print(json.dumps({"jsonrpc": "2.0", "id": i, "result": r}), flush=True)
"""


def double_click(binary, env, home):
    """A double click on restart, as a terminal sends it: the first click opens the question, the page is drawn, and the
    second lands on what stands under the pointer now, the verb's row (v0.129.3). A stand-in provider: nothing here can
    restart anything. The second click answers nothing; a click that comes later is a person's answer."""
    prov, log = os.path.join(home, "power-provider.py"), os.path.join(home, "power-calls")
    with open(prov, "w") as f:
        f.write(POWER_PROVIDER)
    argv = [binary, "--provider", "%s %s %s power" % (sys.executable, prov, log), "--home", "power", "--composer", "", "--spark-shell", SS]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    screen = Screen()

    def wait_for(test, secs=10):
        end = time.time() + secs
        while time.time() < end and not test():
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    screen.feed(os.read(fd, 65536))
                except OSError:
                    break
        return test()

    def calls():
        try:
            with open(log) as f:
                return [json.loads(l)["name"] for l in f if l.strip()]
        except OSError:
            return []

    def spot():
        for k, l in enumerate(screen.cells):
            t = "".join(l)
            if "restart" in t:
                return k, t.index("restart") + 2
        return None

    press = lambda r, c: ("\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (c + 1, r + 1, c + 1, r + 1))
    try:
        drawn = wait_for(lambda: spot() is not None and "shutdown" in screen.text())
        ok(drawn, "the power rows draw", screen.text()[-600:])
        if not drawn:
            return
        r, c = spot()
        os.write(fd, (press(r, c) + press(r, c)).encode())
        ok(wait_for(lambda: "keep working" in screen.text(), 5), "the first click of a double click opens the question", screen.text()[-400:])
        wait_for(lambda: False, 1)
        ok(calls() == [] and "keep working" in screen.text(), "the second click answers nothing: the question stands, nothing ran", repr(calls()))
        os.write(fd, press(r, c).encode())
        ok(wait_for(lambda: calls() == ["power_restart"], 5), "a click that comes later is an answer", repr(calls()))
    finally:
        os.write(fd, b"\x11")
        gone = []
        if not wait_for(lambda: bool(gone) or (os.waitpid(pid, os.WNOHANG)[0] != 0 and not gone.append(1)), 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)


def agent_prompt(binary, base_env, home, touch=False):
    """A provider's privileged change asks for the administrator password (review finding A1). The dialog hands
    its terminal to polkit's agent (a stand-in pkttyagent here) for the provider's own process, only after the
    person's step: the agent is the terminal's foreground in its cooked mode, the password typed reaches it and
    never the dialog, and the dialog draws again after. A registration before any step is refused.
    touch: every step a tap, the bytes a terminal sends for a finger (foot sends a touch as the left button), and
    no key but the password's: typing it needs a keyboard until the on-screen keyboard (A3.2)."""
    tag = (lambda w: w + ", by touch") if touch else (lambda w: w)
    log, answered = os.path.join(home, "agent-log"), os.path.join(home, "agent-answered")
    for path in (log, answered):
        if os.path.exists(path):
            os.unlink(path)
    fixture = os.path.join(home, "vault-provider.py")
    with open(fixture, "w") as f:
        f.write(r"""
import json, os, sys, time
sys.path.insert(0, sys.argv[2])
from native_agent import registration
log, answered = sys.argv[1], sys.argv[3]
def note(**k):
    with open(log, "a") as f: f.write(json.dumps(k) + "\n")
def asks():
    try:
        with registration():
            end = time.time() + 20   # as pkexec would: its answer comes from the agent
            while time.time() < end and not os.path.exists(answered): time.sleep(.05)
            return "registered"
    except (OSError, ValueError) as e:
        return "refused"
note(early=asks(), pid=os.getpid())
tool = {"name":"vault_open","title":"vault open","inputSchema":{"type":"object","properties":{}},"_meta":{"spark-shell/approval":True}}   # as a privileged change is
rows = {"title":"Notes","rows":[{"id":"open","text":"Fixture vault","tool":{"name":"vault_open","arguments":{}}}]}
for line in sys.stdin:
    v = json.loads(line)
    if "id" not in v: continue
    m, result = v["method"], {}
    if m == "initialize": result = {"protocolVersion":"2025-06-18","capabilities":{"tools":{},"resources":{}},"serverInfo":{"name":"notes","version":"1"}}
    elif m == "tools/list": result = {"tools":[tool]}
    elif m == "resources/read": result = {"contents":[{"uri":"spark-shell://notes/rows","mimeType":"application/json","text":json.dumps(rows)}]}
    elif m == "tools/call":
        note(call=asks())
        result = {"isError":False,"structuredContent":{"receipt":"vault opened"},"content":[{"type":"text","text":"vault opened"}]}
    print(json.dumps({"jsonrpc":"2.0","id":v["id"],"result":result}), flush=True)
""")
    # the provider is a shell that runs the process asking, as spark-shell provide does: a descendant, not itself
    provider = os.path.join(home, "vault-provider")
    with open(provider, "w") as f:
        f.write('#!/bin/sh\n"%s" "%s" "$1" "%s" "%s"\n' % (sys.executable, fixture, os.path.join(REPO, "lib"), answered))
    bin_dir = os.path.join(home, "agent-bin")
    os.makedirs(bin_dir, exist_ok=True)
    agent = os.path.join(bin_dir, "pkttyagent")
    with open(agent, "w") as f:
        f.write("#!" + sys.executable + "\n" + r"""
import json, os, sys, termios, time
a = sys.argv[1:]
os.close(int(a[a.index("--notify-fd") + 1]))   # registered
mode = termios.tcgetattr(0)
quiet = termios.tcgetattr(0)
quiet[3] &= ~termios.ECHO
termios.tcsetattr(0, termios.TCSANOW, quiet)
os.write(1, b"Password: ")
line = b""
while not line.endswith(b"\n"):
    got = os.read(0, 1)
    if not got: break
    line += got
termios.tcsetattr(0, termios.TCSANOW, mode)
with open(os.environ["AGENT_LOG"], "a") as f:
    f.write(json.dumps({"process": a[a.index("--process") + 1], "foreground": os.tcgetpgrp(0) == os.getpgrp(),
                        "cooked": bool(mode[3] & termios.ICANON), "line": line.decode().strip()}) + "\n")
open(os.environ["AGENT_ANSWERED"], "w").close()
time.sleep(30)   # until the dialog ends it
""")
    for path in (provider, agent):
        os.chmod(path, 0o700)
    env = dict(base_env, PATH=bin_dir + ":" + base_env["PATH"], AGENT_LOG=log, AGENT_ANSWERED=answered)
    argv = [binary, "--provider", provider + " " + log + " notes", "--composer", "", "--spark-shell", SS]   # a home place's name
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    scr = Screen()
    def wait_for(test, secs=10):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if test(): return True
            if select.select([fd], [], [], .1)[0]:
                try: data = os.read(fd, 65536)
                except OSError: break
                seen.extend(data)
                scr.feed(data)
        return test()
    def records():
        if not os.path.exists(log): return []
        with open(log) as f: return [json.loads(line) for line in f if line.endswith("\n")]
    def where(text, below=0):
        for r, line in enumerate(scr.cells):
            c = "".join(line).find(text)
            if r >= below and c >= 0:
                return r, c
        return None
    def tap(text, below=0):
        at = where(text, below)
        assert at, "nothing to tap: " + text
        os.write(fd, ("\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (at[1] + 2, at[0] + 1, at[1] + 2, at[0] + 1)).encode())
    try:
        assert wait_for(lambda: "notes" in scr.text() and "search" in scr.text()), "home did not draw"
        assert wait_for(lambda: any("early" in r for r in records())), "the provider did not start"
        if touch:
            tap("notes", 1)   # the place on home, below the band
        else:
            os.write(fd, b"notes")
            time.sleep(0.5)
            at_enter = scr.text()[-500:]   # the found rows drawn yet or not: an Enter before them is the question (#314)
            os.write(fd, b"\r")
        # notes' own page, its back on the header with the fixture's row: home's search for "notes" lists that row too,
        # and once the keys below went to home before Enter had opened the page (#314, #315's record: home, with notes typed in its search)
        assert wait_for(lambda: "Fixture vault" in scr.text() and "\u2039 back" in scr.text()), "notes did not open on the fixture's row" + (
            "" if touch else " | the screen as Enter went: %r | now: %r" % (at_enter, scr.text()[-500:]))
        if touch:
            time.sleep(0.5)   # past a double tap's time: the row's tap is its own
            tap("Fixture vault")
            if not wait_for(lambda: b"Password: " in seen or "keep working" in scr.text(), 1.5):
                tap("Fixture vault")   # an object's row: the first tap lights it, a second runs it
                time.sleep(0.15)
                tap("Fixture vault")
        else:
            # opened from words typed, nothing is lit: an arrow lights the first row. Twice since notes became files
            # (v0.222) the page stood on notes with no row after these keys, and nothing said why (#314): the screen
            # and the status row, which reads the lit row's line, are kept right after each key, so a failure shows
            # whether the light went with a redraw, which a person would hit too, or the keys came before the row
            os.write(fd, b"\x1b[B")
            time.sleep(0.3)
            after_down = (scr.text()[-500:], "".join(scr.cells[35]).strip())
            os.write(fd, b"\r")
            time.sleep(0.3)
            after_enter = (scr.text()[-500:], "".join(scr.cells[35]).strip())
        if wait_for(lambda: b"Password: " in seen or "keep working" in scr.text(), 5) and b"Password: " not in seen:
            if touch:
                time.sleep(0.6)   # a tap within a double tap's time of the question is ignored (v0.129.3)
                r, _ = where("keep working")
                verb = next((k for k in range(r - 1, 0, -1) if "".join(scr.cells[k]).strip()), None)
                assert verb is not None, "no verb above keep working"
                c = len("".join(scr.cells[verb])) - len("".join(scr.cells[verb]).lstrip())
                os.write(fd, ("\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (c + 2, verb + 1, c + 2, verb + 1)).encode())
            else:
                os.write(fd, b"\x1b[A")   # keep working is lit first: Up to the verb, Enter is the yes
                time.sleep(0.3)
                os.write(fd, b"\r")
        assert wait_for(lambda: b"Password: " in seen, 10), "the agent did not prompt" + (
            "" if touch else " | after Down, status row %r, screen %r | after Enter, status row %r, screen %r"
            % (after_down[1], after_down[0], after_enter[1], after_enter[0]))
        handed = len(seen)
        os.write(fd, b"fixture-secret\r")
        assert wait_for(lambda: any("call" in r for r in records()), 15), "the step did not end"
        # the whole frame is drawn again over the prompt's lines: a section's step ends back on its list
        ok(wait_for(lambda: b"\x1b[?1049h" in seen[handed:] and "Fixture vault" in scr.text() and "Password" not in scr.text()),
           tag("the dialog takes its screen back and draws its list again"), scr.text()[-600:])
        if touch:
            time.sleep(0.5)
            tap("notes", 0)   # the header's place name: back a level, home
            ok(wait_for(lambda: "search" in scr.text() and "settings" in scr.text() and "Fixture vault" not in scr.text()),
               tag("and takes taps again: the header goes home"), scr.text()[-600:])
        else:
            os.write(fd, b"\x1b")
            ok(wait_for(lambda: "pages" in scr.text() and "close  Esc" in scr.text()), tag("and reads keys again: Esc goes home"), scr.text()[-600:])
        said = [r for r in records() if "process" in r]
        notes = {k: r[k] for r in records() for k in ("early", "call", "pid") if k in r}
        ok(notes.get("early") == "refused", tag("a registration before any step of the person's gets no prompt"), repr(notes))
        ok(notes.get("call") == "registered" and len(said) == 1 and said[0]["process"].split(",")[0] == str(notes.get("pid")),
           tag("the person's step gets polkit's agent once, for the provider's own process"), repr((notes, said)))
        ok(said and said[0]["foreground"] and said[0]["cooked"] and said[0]["line"] == "fixture-secret",
           tag("the agent is the terminal's foreground, in its cooked mode, and reads the password typed"), repr(said))
        ok(b"fixture-secret" not in seen, tag("the password is never echoed nor drawn by the dialog"))
        ok(b"\x1b[?1049l" in seen[:handed], tag("the dialog leaves its screen for the prompt"))
    except (AssertionError, KeyError, IndexError, ValueError) as e:
        ok(False, tag("the password prompt at the dialog's terminal"), str(e) + " " + scr.text()[-800:] + " " + repr(records()))
    finally:
        os.write(fd, b"\x11")
        if not wait_for(lambda: os.waitpid(pid, os.WNOHANG)[0] != 0, 5):
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
    ps = subprocess.run(["ps", "-A", "-o", "command="], capture_output=True, text=True, errors="replace").stdout
    ok(agent not in ps, tag("no agent outlives its prompt"))


def keys(binary, env):
    """A terminal that speaks the kitty keyboard protocol, as foot does: it
    answers the dialog's question, the dialog asks for flags 1 and 2 (the
    second tells a held key from a press), and Shift+Enter comes as CSI
    13;2u. A new line and a pasted one go into the draft; nothing is sent."""
    argv = [binary, "--provider", SS + " provide theme", "--composer", "", "--spark-shell", "/nonexistent/spark-shell"]
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(binary, argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 60, 0, 0))
    seen = bytearray()
    answered = False
    end = time.time() + 15
    while time.time() < end and b"search" not in seen:
        r, _, _ = select.select([fd], [], [], 0.1)
        if r:
            seen.extend(os.read(fd, 65536))
        if not answered and b"\x1b[?u" in seen:
            os.write(fd, b"\x1b[?0u\x1b[?62;22c")   # the flags now, then the device attributes: foot's answer
            answered = True
    ok(answered and b"\x1b[>3u" in seen, "the dialog asks for the kitty keyboard protocol and turns it on where it is answered", repr(bytes(seen[-200:])))
    os.write(fd, b"one")
    os.write(fd, b"\x1b[13;2u")                     # Shift+Enter, as foot sends it
    os.write(fd, b"two")
    os.write(fd, b"\x1b[200~three\nfour\x1b[201~")  # a bracketed paste with a newline in it
    end = time.time() + 5
    while time.time() < end and not (b"twothree" in seen and b"four" in seen):
        r, _, _ = select.select([fd], [], [], 0.1)
        if r:
            seen.extend(os.read(fd, 65536))
    text = seen.decode("utf-8", "replace")
    # three lines in the draft (one, twothree, four): the prompt stays two rows, the last two shown, the arrow
    # saying a line sits above (#196)
    ok("twothree" in text and "four" in text and "\u2191" in text and "No such file" not in text and "not found" not in text,
       "Shift+Enter starts a new line and a pasted newline stays in the draft: nothing was sent", text[-400:])
    os.write(fd, b"\x11")
    status = None
    end = time.time() + 10
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.1)
        if r:
            try:
                seen.extend(os.read(fd, 65536))
            except OSError:
                pass
        p, st = os.waitpid(pid, os.WNOHANG)
        if p:
            status = st
            break
    ok(status is not None and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 130 and b"\x1b[<1u" in seen,
       "Ctrl+Q closes it with a signal's 130, and the protocol is turned off again on the way out", repr(status))


if __name__ == "__main__":
    sys.exit(main(os.path.abspath(sys.argv[1])))
