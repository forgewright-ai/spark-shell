#!/usr/bin/env python3
"""lang_leaks.py [--rendered|--source] [--en-only] [--lang=CODE] -- every person-visible English string the catalog does not
cover yet; CODE is the catalog to check (es when not given, pt_BR, ...).

Run: python3 -I test/lang_leaks.py          (prints each file's leaks, then totals; exit 0)
     python3 -I test/lang_leaks.py --source --known test/lang_leaks.known   (exit 1 on a leak the list does not hold)
     python3 -I test/lang_leaks.py --quiet  (totals only)

Two parts.
  rendered  The spark-shell providers (`spark-shell provide SECTION`, the dialog's pages) run in a scratch HOME,
            once with LANG_UI=en and once with LANG_UI=es, each section's rows and every sub-page it links. A string
            is covered when it differs between the runs (tl did it) or is an exact msgid of lang/es.po with a
            translation (the dialog's model.rs hook does it). A leak is any other visible string with an English
            word of two letters or more that test/lang_leaks.allow does not name (names, numbers, paths, devices).
  source    String literals that read as prose, are not a msgid of lang/es.po, and sit outside tr()/trc()/trf()/trn()/tl/tln/spark_lang.tr:
            Rust (component/{dialog,session,keyboard,bar,winpad}/src, outside #[cfg(test)]), Python (lib/*.py: Refused(...),
            raise X("..."), and a "receipt" value, which only tr() covers, as it does all of apps.py), sh (src/*.sh and template/login's sh: echo/printf/row text).

What it cannot see: text built from pieces (format!("{} {}", a, b) counts its literal only), words that come from
a command's own output, jq text that reaches the person through a variable, strings in JSON/templates/.desktop
files, text the dialog draws from data it reads at run time, and any sh text whose quote spans lines. Rendered
text depends on the machine's own hardware (a scratch HOME hides the person's files, not the box's devices).
The allowlist is one line each: `=EXACT -- why` or `re:REGEX -- why` (regex is searched, not anchored).
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ALLOW = REPO / "test" / "lang_leaks.allow"
LANG = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--lang=")), "es")
PO = REPO / "lang" / (LANG + ".po")

sys.path.insert(0, str(REPO / "lib"))
from spark_lang import parse as parse_po  # noqa: E402

WORD = re.compile(r"[A-Za-z]{2,}")
PROSE = re.compile(r"^[A-Za-z][A-Za-z'.,:;!?%()/&-]*(?: [A-Za-z0-9'.,:;!?%()/&{}$\\-]+)+$")
PROSE_SH = re.compile(r"^[A-Za-z@][A-Za-z'.,:;!?%()/&@-]*(?: [A-Za-z0-9'.,:;!?%()/&{}$@\\-]+)+$")   # a sh line with a variable in it: @ stands for it   # two words or more
UI_WORDS = set("""ok cancel close back open off on yes no settings home apps files search save delete remove apply next done
retry quit lock restart sleep rename add edit copy paste share undo redo help about update install connect disconnect
forget pair join scan allow deny continue skip reset enable disable never locked unlocked ready shell desktop""".split())
# the sign-in and lock cards draw what they are handed: there a literal that is a msgid is no cover
# (tr() must say it), and one word is enough. The product's name and the signs' drawing names (Sign::name) are no words
SCREEN_FILES = {"component/session/src/card.rs"}
SCREEN_NAMES = {"spark", "lock", "finger", "token", "card"}
# keys of a provider's JSON whose strings are not read by the person: ids, tool names, uris, colors
SKIP_KEYS = {"id", "sign", "tool", "look", "children", "chip", "uri", "short", "arguments", "name", "mimeType", "key", "kind",
             "members", "page", "types", "type", "icon", "app", "exec", "path", "color", "palette", "value", "values", "keys", "step", "steps", "id_"}


def load_allow():
    exact, rx = set(), []
    if not ALLOW.exists():
        return exact, rx
    for n, line in enumerate(ALLOW.read_text().splitlines(), 1):
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        pat, _, why = line.partition(" -- ")
        if not why.strip():
            sys.exit(f"{ALLOW.name}:{n}: every line needs ` -- reason`")
        if pat.startswith("="):
            exact.add(pat[1:])
        elif pat.startswith("re:"):
            rx.append(re.compile(pat[3:]))
        else:
            sys.exit(f"{ALLOW.name}:{n}: start with = or re:")
    return exact, rx


EXACT, REGEX = load_allow()
FORMS, _RULE = parse_po(PO.read_text(encoding="utf-8"))


def allowed(s):
    """On the allowlist, or already a catalog message (a literal that is a msgid is translated where it is shown)."""
    return s in EXACT or s in FORMS or any(r.search(s) for r in REGEX)


def named(s):
    """On the allowlist: a name, a number, a path."""
    return s in EXACT or any(r.search(s) for r in REGEX)


def has_english(s):
    return bool(WORD.search(re.sub(r"%[sd]|\{[^}]*\}|\$\w+|\\[nt]", " ", s)))


# ---------------------------------------------------------------- rendered

SECTIONS = None


def sections():
    text = (REPO / "src" / "rows.sh").read_text()
    return re.search(r'^PROVIDE_SECTIONS="([^"]*)"', text, re.M).group(1).split()


def talk(sec, uris, lang, home):
    """The resources `uris` of one provider as {uri: json}, the provider run in a scratch HOME in `lang`."""
    cfg = Path(home) / ".config" / "spark-shell"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "config").write_text(f"LANG_UI={lang}\n")
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "leaks", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    for i, u in enumerate(uris, 1):
        msgs.append({"jsonrpc": "2.0", "id": i, "method": "resources/read", "params": {"uri": u}})
    msgs.append({"jsonrpc": "2.0", "id": 900, "method": "tools/list"})
    env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
           "SPARK_LANG": lang, "LANG": "C", "XDG_CONFIG_HOME": home + "/.config", "XDG_STATE_HOME": home + "/.local/state",
           "XDG_DATA_HOME": home + "/.local/share", "XDG_CACHE_HOME": home + "/.cache"}
    try:
        p = subprocess.run(["sh", str(REPO / "spark-shell"), "provide", sec], input="".join(json.dumps(m) + "\n" for m in msgs),
                           capture_output=True, text=True, timeout=90, env=env, cwd=home)
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ""
        out = out.decode() if isinstance(out, bytes) else out
    else:
        out = p.stdout
    got = {}
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        i = d.get("id")
        res = d.get("result") or {}
        if isinstance(i, int) and 1 <= i <= len(uris) and res.get("contents"):
            try:
                got[uris[i - 1]] = json.loads(res["contents"][0]["text"])
            except (ValueError, KeyError):
                pass
        elif i == 900:
            got["tools"] = res.get("tools", [])
    return got


def strings(node, field="", out=None):
    """Every visible string of a rows document as (field, text)."""
    out = [] if out is None else out
    if isinstance(node, str):
        if field and node.strip():
            out.append((field, node))
    elif isinstance(node, list):
        for x in node:
            strings(x, field, out)
    elif isinstance(node, dict):
        for k, v in node.items():
            if k in SKIP_KEYS:
                continue
            strings(v, k, out)
    return out


def children(doc):
    return [r["children"] for r in doc.get("rows", []) if isinstance(r, dict) and isinstance(r.get("children"), str)]


def walk(sec, lang, home, depth=2):
    pages = {}
    todo = [f"spark-shell://{sec}/rows"]
    for _ in range(depth):
        got = talk(sec, todo, lang, home)
        nxt = []
        for u, doc in got.items():
            if u == "tools" or u in pages:
                continue
            pages[u] = doc
            nxt += [c for c in children(doc) if c not in pages][:12]
        if "tools" in got:
            pages["tools"] = got["tools"]
        todo = nxt[:12]
        if not todo:
            break
    return pages


def tool_strings(tools):
    out = []
    for t in tools:
        if t.get("title"):
            out.append(("tool title", t["title"]))
        for a in (t.get("_meta") or {}).get("spark-shell/ask", []) if isinstance(t.get("_meta"), dict) else []:
            if isinstance(a, dict) and a.get("label"):
                out.append(("ask", a["label"]))
    return out


def rendered():
    """-> {section: [(field, text)]} the leaks of the rendered pages."""
    leaks = defaultdict(list)
    for sec in sections():
        pages = {}
        for lang in ("en", LANG):
            home = tempfile.mkdtemp(prefix="leaks-", dir=os.environ.get("TMPDIR"))
            try:
                pages[lang] = walk(sec, lang, home)
            finally:
                subprocess.run(["rm", "-rf", home], check=False)
        es_all = {s for u, d in pages[LANG].items() if u != "tools" for _, s in strings(d)}
        seen = set()
        for u, d in pages["en"].items():
            for field, s in (strings(d) if u != "tools" else []):
                if s in seen:
                    continue
                seen.add(s)
                if s not in es_all or s in FORMS:      # changed by tl, or a catalog message the dialog turns
                    continue
                if allowed(s) or not has_english(s):
                    continue
                leaks[f"provide {sec}"].append((field, s))
    return leaks


# ---------------------------------------------------------------- source

COVER_CALLS = {"tr", "trc", "trf", "trn", "tl", "tln", "tr_n"}
QUIET_CALLS = {"assert", "assert_eq", "assert_ne", "debug_assert", "debug_assert_eq", "panic", "expect", "unreachable", "eprintln", "eprint",
               "arg", "args", "contains", "starts_with", "ends_with", "strip_prefix", "strip_suffix", "split", "splitn", "rsplit", "split_once",
               "rsplit_once", "find", "rfind", "replace", "get", "env", "var", "join", "insert", "remove", "eq", "ne", "from_str", "env_var",
               "open", "read_to_string", "write", "create", "Command", "new", "from", "push", "matches", "trim_start_matches", "trim_end_matches",
               "trim_matches", "extend", "entry", "pointer", "log", "audit", "warn", "debug", "trace", "unwrap_or_else_log", "concat", "include_str",
               "println", "print", "writeln", "dbg", "json", "vec", "with_context", "context", "starts", "regex", "parse", "contains_key", "unwrap_or",
               "unwrap_or_default", "or"}


def prose_like(s, rx=None):
    t = re.sub(r"\{[^}]*\}|%[sd]|%\d*[sd]", "@", s).strip()
    if len(t) < 3 or "_" in t or "::" in t or "--" in t or t.startswith(("/", "-", ".", "~", "#", "$", "http")) or "=" in t:
        return False
    if not re.search(r"[a-z]", t):
        return False
    if (rx or PROSE).match(t) and len(t.split()) >= 2:
        words = [w for w in t.split() if re.fullmatch(r"[a-z][a-z'.,:;!?()/&-]+", w)]
        return len(words) >= 2
    return t.lower() in UI_WORDS and t.islower()


def rust_tokens(src):
    """Yield (kind, text, line, depthinfo) for strings and the structure the checker needs; comments and chars skipped."""
    i, n, line = 0, len(src), 1
    toks = []
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
        elif src.startswith("/*", i):
            d = 1
            i += 2
            while i < n and d:
                if src.startswith("/*", i):
                    d += 1
                    i += 2
                elif src.startswith("*/", i):
                    d -= 1
                    i += 2
                else:
                    line += src[i] == "\n"
                    i += 1
        elif c == "r" and re.match(r'r#*"', src[i:i + 8]) and not (i and (src[i - 1].isalnum() or src[i - 1] == "_")):
            m = re.match(r'r(#*)"', src[i:])
            end = '"' + m.group(1)
            j = src.index(end, i + len(m.group(0)))
            toks.append(("str", src[i + len(m.group(0)):j], line))
            line += src.count("\n", i, j)
            i = j + len(end)
        elif c == '"':
            j, buf, start = i + 1, [], line
            while src[j] != '"':
                if src[j] == "\\":
                    nx = src[j + 1]
                    if nx == "\n":
                        j += 2
                        line += 1
                        while src[j] in " \t\n":
                            line += src[j] == "\n"
                            j += 1
                        continue
                    buf.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\", "'": "'"}.get(nx, "?" if nx == "u" else nx))
                    j += 2
                    if nx == "u":
                        j = src.index("}", j) + 1
                        buf[-1] = "?"
                    continue
                if src[j] == "\n":
                    line += 1
                buf.append(src[j])
                j += 1
            toks.append(("str", "".join(buf), start))
            i = j + 1
        elif c == "'":
            m = re.match(r"'(\\.[^']*|[^\\'])'", src[i:])
            if m:
                i += len(m.group(0))
            else:
                i += 1
        elif c.isalpha() or c == "_":
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*!?", src[i:])
            toks.append(("id", m.group(0), line))
            i += len(m.group(0))
        elif c in "()[]{}":
            toks.append((c, c, line))
            i += 1
        elif c in "=>!|<&":
            toks.append(("op", c, line))
            i += 1
        else:
            i += 1
    return toks


def rust_leaks(path):
    toks = rust_tokens(path.read_text(encoding="utf-8"))
    strict = str(path.relative_to(REPO)) in SCREEN_FILES
    out = []
    stack = []          # frames: (open char, callee name or "")
    skip_until = None   # brace depth at which a #[cfg(test)] module ends
    depth = 0
    i = 0
    while i < len(toks):
        k, t, ln = toks[i]
        if k == "id" and t == "cfg" and i >= 2 and toks[i - 1][1] == "[" and i + 2 < len(toks) and toks[i + 1][1] == "(" and toks[i + 2][1] == "test":
            # #[cfg(test)] item: skip to the matching brace of the next { (or the next ;)
            j = i
            while j < len(toks) and toks[j][0] not in "{;":
                j += 1
            if j < len(toks) and toks[j][0] == "{":
                d = 0
                while j < len(toks):
                    d += toks[j][0] == "{"
                    d -= toks[j][0] == "}"
                    j += 1
                    if d == 0:
                        break
            i = j
            continue
        if k in "([{":
            callee = toks[i - 1][1].rstrip("!") if i and toks[i - 1][0] == "id" else ""
            stack.append((k, callee))
        elif k in ")]}":
            if stack:
                stack.pop()
        elif k == "str":
            nxt = toks[i + 1] if i + 1 < len(toks) else ("", "", 0)
            prv = toks[i - 1] if i else ("", "", 0)
            names = {c for o, c in stack if c}
            if ((prose_like(t) or strict and re.fullmatch(r"[a-z][a-z .'-]*[a-z.]", t)) and not (names & COVER_CALLS) and not (stack and stack[-1][1] in QUIET_CALLS and stack[-1][0] == "(")
                    and not (names & {"assert", "assert_eq", "assert_ne", "debug_assert", "panic", "expect", "unreachable", "eprintln", "eprint", "include_str", "concat"})
                    and nxt[1] not in ("=", "|") and prv[1] not in ("=", "!") and not (prv[0] == "op" and nxt[1] == ">")
                    and not (named(t) or t in SCREEN_NAMES if strict else allowed(t))):
                out.append((ln, t))
        i += 1
    return out


def source_rust():
    res = {}
    for d in ("dialog", "session", "keyboard", "bar", "winpad"):
        for p in sorted((REPO / "component" / d / "src").rglob("*.rs")):
            found = rust_leaks(p)
            if found:
                res[(d, str(p.relative_to(REPO)))] = found
    return res


HELPERS = {"dhcp.py"}   # run as root with no catalog, it says English: network.py says its receipt again in the language
DIRECT = {"apps.py", "launch_watch.py"}   # the dialog draws their words as they come: only tr() covers them, a msgid alone does not


def py_leaks(path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return []
    parents = {}
    for node in ast.walk(tree):
        for c in ast.iter_child_nodes(node):
            parents[c] = node
    out = []

    def covered(n):
        while n in parents:
            n = parents[n]
            if isinstance(n, ast.Call):
                f = n.func
                name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
                if name in ("tr", "trn", "_"):
                    return True
        return False

    def texts(expr):
        for n in ast.walk(expr):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and not (direct and n.value in FORMS and covered(n)):
                yield n.lineno, n.value

    seen, direct = set(), path.name in DIRECT
    for node in ast.walk(tree):
        exprs, said = [], []
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name in ("Refused", "Rejected", "Denied", "PermissionRefused", "DeviceFailure") and node.args:
                exprs = node.args[:1]
        elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
            exprs = node.exc.args[:1]
        elif isinstance(node, ast.Dict) and path.name not in HELPERS:
            said = [v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant) and k.value == "receipt"]
        for e in exprs:
            if covered(e):
                continue
            for ln, s in texts(e):
                if (ln, s) not in seen and prose_like(s) and not (named(s) if direct else allowed(s)):
                    seen.add((ln, s))
                    out.append((ln, s))
        for e in said:
            # a receipt is printed as it is: no step after it reads the catalog, so a msgid alone does not cover it
            keys = {id(k) for d in ast.walk(e) if isinstance(d, ast.Dict) for k in d.keys}   # a table's keys are not said
            for n in ast.walk(e):
                if (isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in keys and (n.lineno, n.value) not in seen
                        and prose_like(n.value) and not covered(n) and not named(n.value)):
                    seen.add((n.lineno, n.value))
                    out.append((n.lineno, n.value))
    return sorted(out)


def source_python():
    res = {}
    for p in sorted((REPO / "lib").glob("*.py")):
        found = py_leaks(p)
        if found:
            res[str(p.relative_to(REPO))] = found
    return res


SH_SAY = re.compile(r"""(?:^|[;&|({]|\bthen\b|\belse\b|\bdo\b)\s*(?:echo|printf|say|row|refuse\w*|rpc_error|provide_refuse)\b""")
SH_LIT = re.compile(r'''"((?:[^"\\]|\\.)*)"|'([^']*)\'''')


def sh_dq(text):
    """TEXT starts with a double quote: its inner text up to the closing quote, a $( ) or ${ } inside kept whole; None when it never closes."""
    i = 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == '"':
            return text[1:i]
        if c == "$" and text[i + 1:i + 2] == "(":
            depth, i = 1, i + 2
            while i < len(text) and depth:
                depth += (text[i] == "(") - (text[i] == ")")
                i += 1
            continue
        if c == "$" and text[i + 1:i + 2] == "{":
            j = text.find("}", i)
            i = len(text) if j < 0 else j + 1
            continue
        i += 1
    return None


def pieces_covered(s):
    """A provider row or a tab-separated receipt: every piece between \\t and \\n is a catalog message, a protocol word or has no English
    (the dialog's hook says the catalog's pieces; the row's kind and a command column are not words). A section row
    (ICON, TEXT, ACTION, GROUP: it starts with %s or -) has its words in the second column only; the rest is what a click sends."""
    pieces = []
    for rec in s.split("\\n"):
        cols = rec.split("\\t")
        if len(cols) >= 3 and cols[0] in ("%s", "-"):
            cols = cols[1:2]
        pieces += [c for c in cols if c.strip()]
    if len(pieces) < 2 and "\\t" not in s:
        return False
    return all(allowed(p) or not has_english(p) for p in pieces)


# The rows of on, off and check (#514): the helper, then where its status word, label and words stand among its arguments.
# row and chk translate the status word and the label themselves (contexts status and part); the words are the call's own
ROW_ARGS = {"row": ("kind", "label", "text"), "ok": ("label", "text"), "skip": ("label", "text"), "need": ("label", "text"),
            "fetching": ("label", "text"), "write_failed": ("label", "text"), "chk": ("label", "status", "text", "remedy"),
            "warn_wrap": ("label", "text"), "packages_stop": ("text",), "seat_root": ("verb", "text"), "root_sudo_once": ("text",),
            "root_ready": ("label",)}
ROW_CALL = re.compile(r"(?:^|[;&|({)!]|\b(?:then|else|do|if|elif|while|until)\b)\s*(%s)(?=[ \t])" % "|".join(ROW_ARGS))
CHK_STATUS = {"ok": "ok", "warn": "warn", "fail": "FAIL"}
REMEDY_COMMAND = re.compile(r"^spark-shell( [a-z0-9][a-z0-9+-]*)+( \([^)]*\))?$")   # a command: never translated
LABEL_WORD = re.compile(r"^[a-z][a-z0-9 -]*$")


def sh_args(code, i):
    """The words of a call from I on, to the end of the command: ('q', TEXT) quoted, ('w', TEXT) bare."""
    out = []
    while True:
        while i < len(code) and code[i] in " \t":
            i += 1
        if i >= len(code) or code[i] in ";|&)<>":
            return out
        if code[i] == '"':
            s = sh_dq(code[i:])
            if s is None:
                return out
            out.append(("q", s))
            i += len(s) + 2
        elif code[i] == "'":
            j = code.find("'", i + 1)
            if j < 0:
                return out
            out.append(("q", code[i + 1:j]))
            i = j + 1
        else:
            j = i
            while j < len(code) and code[j] not in " \t;|&)<>":
                if code[j] == "$" and code[j + 1:j + 2] == "(":
                    depth, j = 1, j + 2
                    while j < len(code) and depth:
                        depth += (code[j] == "(") - (code[j] == ")")
                        j += 1
                    continue
                if code[j] in "\"'":
                    k = code.find(code[j], j + 1)
                    j = len(code) if k < 0 else k + 1
                    continue
                j += 1
            out.append(("w", code[i:j]))
            i = j


def row_words(s):
    """S has an English word a person reads: values ($x, $(...), %s) and paths, names with digits or dots left out."""
    t = re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$[A-Za-z_0-9]+|\$[*@#?!]|\\[nt]|%[sd]", " ", s)
    words = [w.strip("(),.:;!?'\"") for w in t.split()]
    return any(re.fullmatch(r"[A-Za-z][a-z]+(?:[-'][a-z]+)*", w) for w in words)


def row_literal(tok):
    """The literal a word holds, or None when a value makes it."""
    kind, s = tok
    return s if "$" not in s and "`" not in s and (kind == "q" or not re.search(r"[\"'\\]", s)) else None


def row_leaks(code):
    """The words of the rows' helpers a catalog does not say: a status word with no status| entry, a label with no part|
    entry, and the words of a row that are not through tl (a command as a remedy aside)."""
    out = []
    for m in ROW_CALL.finditer(code):
        name = m.group(1)
        args = sh_args(code, m.end())
        roles = ROW_ARGS[name]
        if args and args[0][1].rstrip(")]},") in ("else", "end", "then", "and", "or"):
            continue   # jq's own row (src/screen.sh, src/accounts.sh's "| row end]"), not the helper
        if name == "warn_wrap":
            roles = ("label",) + ("text",) * max(0, len(args) - 1)
        if name == "chk" and args and args[0][1] == "-t":   # chk -t: its detail is a catalog message, which must be there
            args = args[1:]
            if len(args) > 2 and args[2][0] == "q" and args[2][1] not in FORMS:
                out.append(args[2][1])
            args = args[:2] + [("w", "$")] + args[3:]
        for role, tok in zip(roles, args):
            if role in ("text", "remedy"):
                lit = tok[1]
                if tok[0] == "w" and "$" in lit or role == "remedy" and REMEDY_COMMAND.match(lit):
                    continue   # a bare value, or a command
                if row_words(lit) and not named(lit):
                    out.append(lit)
                continue
            s = row_literal(tok)
            if not s:
                continue
            if role == "kind" and ("status|" + s) not in FORMS:
                out.append("status|" + s)
            elif role == "status" and s in CHK_STATUS and ("status|" + CHK_STATUS[s]) not in FORMS:
                out.append("status|" + CHK_STATUS[s])
            elif role == "label" and LABEL_WORD.match(s) and ("part|" + s) not in FORMS:
                out.append("part|" + s)
    return out


def sh_leaks(path):
    out = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        code = drop_calls(re.sub(r"\s#\s.*$", "", line) if " #" in line else line)
        out += [(n, s) for s in row_leaks(code)]
        # refuse_in AREA "TEXT": the area is a bare word between the command and its words
        for m in re.finditer(r"\b(echo|printf|say|refuse\w*|rpc_error|provide_refuse)\b((?:\s+-[-\w]+)*)(?:\s+[a-z][a-z0-9_-]*(?=\s+[\"']))?\s+(?=(?P<arg>[\"'].*))", code):
            arg = m.group("arg")
            if arg[0] == '"':
                s = sh_dq(arg)
            else:
                lit = SH_LIT.match(arg)
                s = lit.group(2) if lit else None
            if s is None:
                continue
            if m.group(1) == "printf" and s in ("%s", "%s\\n", "%s\n"):
                continue
            t = re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$[A-Za-z_0-9]+|\$[*@#?!]|\\[nt]|%[sd]", " @ ", re.sub(r"^-\\t", "", s))   # $* and $@ are a variable's words too   # a section row's icon column "-" is no word
            t = " ".join(t.split())
            if prose_like(t, PROSE_SH) and not allowed(s) and not allowed(t) and not pieces_covered(s):
                out.append((n, s))
    return out


SH_FUNC = re.compile(r"^([a-z_][a-z0-9_]*)\(\)\s*(?:\{(?:([^\n]*\})[ \t]*(?:#[^\n]*)?$|(.*?)^\})|\((.*?)^\))", re.M | re.S)   # one line, to its closing brace, or a ( ) body


def record_leaks(paths):
    """check's record is English (#514): a chk whose words come from a function that says them through tl (itself or one it
    calls), or from a variable set from one in the same function, outside in_english. FILE -> [(line, 'record: NAME')]."""
    bodies = {}
    for p in paths:
        for m in SH_FUNC.finditer(p.read_text(encoding="utf-8")):
            bodies[m.group(1)] = m.group(2) or m.group(3) or m.group(4)
    says = {f for f, b in bodies.items() if re.search(r"\$\(tln? |\btln? ['\"]|\blang_(?:num|date)\b", b)}   # the words, or a number's mark
    says |= {"tl", "tln", "lang_num", "lang_date"}
    calls = {f: set(re.findall(r"\$\(([a-z_][a-z0-9_]*)\b", b)) - {f} for f, b in bodies.items()}
    for _ in range(3):   # a function that calls one that says
        says |= {f for f, c in calls.items() if c & says}
    out = defaultdict(list)
    for p in paths:
        text = p.read_text(encoding="utf-8")
        for m in SH_FUNC.finditer(text):
            first = text.count("\n", 0, m.start()) + 1
            tainted = set()
            for k, line in enumerate(m.group(0).splitlines()):
                code = re.sub(r"\s#\s.*$", "", line)
                for v, f in re.findall(r"\b(_?[A-Za-z][A-Za-z0-9_]*)=\$\(([a-z_][a-z0-9_]*)", code):
                    if f in says:
                        tainted.add(v)
                if not re.search(r"(?:^|[;&|({)!]|\b(?:then|else|do)\b)\s*chk\s", code):
                    continue
                said = [f for f in re.findall(r"\$\(([a-z_][a-z0-9_]*)", code[code.index("chk"):]) if f in says]
                said += [v for v in tainted if re.search(r"\$\{?%s\b" % v, code[code.index("chk"):])]
                for name in said:
                    out[str(p.relative_to(REPO))].append((first + k, "record: " + name))
    return out


def source_sh():
    res = {}
    login = [p for p in sorted((REPO / "template" / "login").iterdir()) if p.read_bytes()[:9] == b"#!/bin/sh" or p.name == "device"]   # the login screen's own sh
    for p in sorted((REPO / "src").glob("*.sh")) + login:
        found = sh_leaks(p)
        if found:
            res[str(p.relative_to(REPO))] = found
    for f, found in record_leaks(sorted((REPO / "src").glob("*.sh"))).items():   # never on the known list: a new one fails
        res.setdefault(f, []).extend(found)
    return res


def drop_calls(code):
    """CODE with every $(tl ...) and $(tln ...) gone: what those say is the catalog's."""
    out, i = [], 0
    while i < len(code):
        m = re.compile(r"\$\(tln? ").match(code, i)
        if not m:
            out.append(code[i])
            i += 1
            continue
        depth, j = 1, m.end()
        while j < len(code) and depth:
            depth += (code[j] == "(") - (code[j] == ")")
            j += 1
        i = j
    return "".join(out)


BAR_LINE = re.compile(r"\b(?:bar_fact\w*|bar_block|bar_vital)\b|\b_(?:btl|bvl|pdl|nl|aut)=")


def bar_leaks(path):
    """What the bar draws that sh sends: a word of a bar in words (k_NAME=WORD, bar_sign's second argument, which bar_sign says
    through bar_word and the catalog) and a label's literal, outside tl/tln."""
    text = path.read_text(encoding="utf-8")
    via_word = re.search(r"^bar_sign\(\).*\bbar_word\b", text, re.M) is not None
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        code = drop_calls(re.sub(r"\s#\s.*$", "", line))
        if re.match(r"bar_sign\(\)", code):
            continue
        for m in re.finditer(r"\bk_\w+=(?:'([^']*)'|(\w+))", code):
            w = m.group(1) or m.group(2)
            if not via_word and w not in EXACT:
                out.append((n, w))
        for m in re.finditer(r"\bbar_sign\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s+([a-z][a-z-]*)\b", code):
            if not via_word and m.group(1) not in EXACT:
                out.append((n, m.group(1)))
        for m in re.finditer(r"\bbar_vital\s+\w+\s+\S+\s+([a-z]+)\b", code):
            if not via_word and m.group(1) not in EXACT:
                out.append((n, m.group(1)))
        if BAR_LINE.search(code):
            for m in SH_LIT.finditer(code):
                lit = m.group(1) if m.group(1) is not None else m.group(2)
                t = " ".join(re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$[A-Za-z_0-9]+|%[sd]", " @ ", lit).split())
                if prose_like(t) and lit not in EXACT and not any(r.search(lit) for r in REGEX):
                    out.append((n, lit))
    return out


def source_bar():
    res = {}
    p = REPO / "src" / "bar.sh"
    found = bar_leaks(p)
    if found:
        res[str(p.relative_to(REPO))] = found
    return res


# ---------------------------------------------------------------- report

def report(title, groups, quiet):
    total = 0
    print(f"== {title}")
    for key in sorted(groups, key=lambda k: (-len(groups[k]), str(k))):
        items = groups[key]
        total += len(items)
        label = key if isinstance(key, str) else key[1]
        print(f"{label}: {len(items)}")
        if not quiet:
            for it in items:
                if len(it) == 2 and isinstance(it[0], int):
                    print(f"  {it[0]}: {it[1]}")
                else:
                    print(f"  [{it[0]}] {it[1]}")
    print(f"-- {title}: {total}")
    return total


def main():
    argv = sys.argv[1:]
    quiet = "--quiet" in argv
    only = [a for a in argv if a in ("--rendered", "--source")]
    totals, per_file = {}, defaultdict(int)
    if not only or "--rendered" in only:
        groups = rendered()
        totals["sh rendered"] = report("rendered text (providers, en vs %s)" % LANG, groups, quiet)
        for k, v in groups.items():
            per_file[k] += len(v)
    if not only or "--source" in only:
        sh = source_sh()
        totals["sh source"] = report("sh source literals", sh, quiet)
        bar = source_bar()
        totals["sh bar"] = report("the bar's words and labels (src/bar.sh)", bar, quiet)
        rs = source_rust()
        for d in ("dialog", "session", "keyboard", "bar", "winpad"):
            totals[f"Rust {d}"] = report(f"Rust literals, component/{d}", {k: v for k, v in rs.items() if k[0] == d}, quiet)
        py = source_python()
        totals["Python"] = report("Python messages", py, quiet)
        for g in (sh, bar, py):
            for k, v in g.items():
                per_file[k] += len(v)
        for k, v in rs.items():
            per_file[k[1]] += len(v)
    print("== totals")
    for k, v in totals.items():
        print(f"  {k}: {v}")
    print(f"  total: {sum(totals.values())}")
    print("== most leaks, by file")
    for k, v in sorted(per_file.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {v:4d}  {k}")
    # the ratchet (#a5-leak-check): --known FILE lists today's leaks, a file and its words a line; one not there fails the
    # run, so no new English reaches a person; one there that is gone is said, to take off the list as it is translated
    known_at = next((argv[i + 1] for i, a in enumerate(argv) if a == "--known" and i + 1 < len(argv)), None)
    if known_at:
        found = set()
        if not only or "--source" in only:
            for g in (sh, bar, py):
                for k, v in g.items():
                    found |= {"%s\t%s" % (k, t) for _, t in v}
            for (_, f), v in rs.items():
                found |= {"%s\t%s" % (f, t) for _, t in v}
        if "--write-known" in argv:
            try:   # its head of comments kept
                head = [l + "\n" for l in Path(known_at).read_text(encoding="utf-8").splitlines() if l.startswith("#")]
            except OSError:
                head = []
            Path(known_at).write_text("".join(head) + "".join(sorted(x + "\n" for x in found)), encoding="utf-8")
            print("lang_leaks: %d known leaks written to %s" % (len(found), known_at))
            return 0
        known = {l for l in Path(known_at).read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")}
        new, gone = sorted(found - known), sorted(known - found)
        for x in gone:
            print("gone, take it off %s: %s" % (known_at, x.replace("\t", ": ")))
        for x in new:
            print("NEW ENGLISH: %s" % x.replace("\t", ": "))
        if new:
            print("lang_leaks: %d new leaks: put the words through tl, or name why in test/lang_leaks.allow" % len(new))
            return 1
        print("lang_leaks: no new leak; %d English strings left to translate (%d known, %d gone from the list)" % (len(found), len(known), len(gone)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
