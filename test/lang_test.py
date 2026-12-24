#!/usr/bin/env python3
"""The catalogs hold: every message the source says is in each lang/CODE.po, no msgstr is empty, a translation keeps
its message's placeholders and its plural forms, and the generated shell catalog and the Python reader say the same.

    python3 -I test/lang_test.py
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "lib"))
import spark_lang  # noqa: E402


def read(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as handle:
        return handle.read()


def unrust(text):
    text = re.sub(r"\\u\{([0-9a-fA-F]+)\}", lambda m: chr(int(m.group(1), 16)), text)   # a Rust \u{b7} is the character it names
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


def used():
    """Every message the source says through the catalog: {message: [where]}."""
    found = {}

    def add(msg, where):
        found.setdefault(msg, []).append(where)

    for path in sorted(glob.glob(os.path.join(REPO, "src", "*.sh"))):
        rel = os.path.relpath(path, REPO)
        for number, line in enumerate(read(rel).splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            where = "%s:%d" % (rel, number)
            for m in re.finditer(r"""(?<![-\w])tl '([^']*)'""", line):
                add(m.group(1), where)
            for m in re.finditer(r"""(?<![-\w])tl "([^"$`\\]*)\"""", line):
                add(m.group(1), where)
            for m in re.finditer(r"""\$\(tl ([a-z]+)\)""", line):
                add(m.group(1), where)
            for m in re.finditer(r"""\btln .*?\s'([^']+)' '([^']+)'""", line):
                add(m.group(1), where)
            for m in re.finditer(r"""\blang_date '([^']+)'""", line):   # the format is a message: its order and its words are the language's
                add(m.group(1), where)
    for w in ("lan", "bt", "bt off", "wifi", "out", "mic", "brightness", "kb", "due", "pad", "cpu", "temp", "quiet", "new", "media", "notes", "memory", "disk"):
        add(w, "src/bar.sh bar_word: the words a bar in words draws")
    rust = [p for p in glob.glob(os.path.join(REPO, "component", "*", "src", "**", "*.rs"), recursive=True)]
    for path in sorted(rust) + sorted(glob.glob(os.path.join(REPO, "lib", "*.py"))):
        rel = os.path.relpath(path, REPO)
        if rel.endswith("lang.rs") or rel.endswith("spark_lang.py"):
            continue
        for number, line in enumerate(read(rel).splitlines(), 1):
            where = "%s:%d" % (rel, number)
            for m in re.finditer(r"""\b(?:tr|trf)\("((?:[^"\\]|\\.)*)"[,)]""", line):
                add(unrust(m.group(1)), where)
            for m in re.finditer(r"""\btrn\([^,]+,\s*"((?:[^"\\]|\\.)*)",""", line):
                add(unrust(m.group(1)), where)
    # the sign-in and lock cards: a word the card draws reaches tr() as a value (a note, a const, an
    # if's two words), never as tr("...") alone, so each literal inside tr(), Note::Plain() and Note::Wrong() and each
    # const the card says is a message too
    screens = sorted(glob.glob(os.path.join(REPO, "component", "session", "src", "*.rs"))) + sorted(glob.glob(os.path.join(REPO, "component", "dialog", "src", "login", "*.rs")))
    for path in screens:
        rel = os.path.relpath(path, REPO)
        code = read(rel).split("#[cfg(test)]")[0]
        for m in re.finditer(r"""\b(?:tr|Note::Plain|Note::Wrong)\(""", code):
            depth, i = 1, m.end()
            while depth and i < len(code):
                depth += {"(": 1, ")": -1}.get(code[i], 0)
                i += 1
            for lit in re.findall(r'"((?:[^"\\]|\\.)*)"', code[m.end():i]):
                if re.search(r"[a-z]", lit) and "{" not in lit:
                    add(unrust(lit), "%s:%d" % (rel, code.count("\n", 0, m.start()) + 1))
        for m in re.finditer(r"""^pub const (?:WRONG|CANCELLED|CHECKING|VAULT): &str = "([^"]+)";""", code, re.M):
            add(m.group(1), "%s:%d" % (rel, code.count("\n", 0, m.start()) + 1))
    # the dialog's tables: a place's name and purpose, a setting's name and purpose, a group's heading
    app = read("component/dialog/src/app.rs")
    for m in re.finditer(r"""^\s*(?:name|purpose): "([^"]+)",$""", app, re.M):
        add(m.group(1), "component/dialog/src/app.rs DESTS")
    block = app[app.index("pub const SETTINGS:"):app.index("];", app.index("pub const SETTINGS:"))]
    for m in re.finditer(r"""\("([a-z]+)", "([^"]+)", "([^"]+)"\)""", block):
        add(m.group(2), "component/dialog/src/app.rs SETTINGS")
        add(m.group(3), "component/dialog/src/app.rs SETTINGS")
    group = app[app.index("pub fn setting_group"):app.index("/// What a search from Home finds")]
    for m in re.finditer(r"""=> "([a-z ]+)",""", group):
        add(m.group(1), "component/dialog/src/app.rs setting_group")
    # help's content, data in its own module (#a4-help): every string of its data is said through the catalog where it
    # is drawn; its tests and the README's fixed name are no message
    help_src = read("component/dialog/src/help.rs")
    help_data = help_src[:help_src.index("#[cfg(test)]")]
    for m in re.finditer(r'"([^"\\]*)"', help_data):
        if m.group(1).strip() and m.group(1) not in ("README.md", "general"):
            add(m.group(1), "component/dialog/src/help.rs")
    add("general", "component/dialog/src/help.rs")
    cal = read("component/dialog/src/calendar.rs")
    for m in re.finditer(r"pub const (?:MONTHS|DAYS|WEEKDAYS): \[&str; \d+\] = \[(.*?)\];", cal, re.S):
        for w in re.findall(r'"([^"]+)"', m.group(1)):
            add(w, "component/dialog/src/calendar.rs")
    for w in ("home", "conversation", "about", "model", "view", "places", "reminders", "windows", "layouts", "cancel", "talk", "attach", "session", "loading %s", "%d %B %Y", "today, %s"):
        add(w, "component/dialog/src/app.rs title, window_title and the prompt's controls")   # words written as match arms, said through tr at the end
    add("click the mic", "component/dialog/src/ui.rs")
    add("off", "component/dialog/src/ui.rs")
    add("search or ask", "component/dialog/src/app.rs PLACEHOLDER")
    for w in ("loading the model", "thinking", "loading home", "drawing the waveform"):
        add(w, "component/dialog/src/app.rs the work words")
    add("search", "component/dialog/src/app.rs PLACEHOLDER_SEARCH")
    return found


def placeholders(text):
    """The placeholders in the order they stand: printf, jq's fill and Rust's fill take the arguments by position."""
    return re.findall(PLACEHOLDER, text)


PLACEHOLDER = r"%%|%[-+ #0]*[0-9]*(?:\.[0-9]+)?[sd]|%[A-Za-z]"


# Formats whose placeholders are filled by name, not by position (calendar.rs fill_named, lang_date): a language may move
# them. Every other translation keeps its message's placeholders in their order.
REORDER_OK = {"%A, %B %e"}
# hidden marks: the direction embeddings and isolates, the LRM, RLM and Arabic letter mark, the zero-width space, and the
# line and paragraph separators
BIDI = re.compile("[\u202a-\u202e\u2066-\u2069\u200e\u200f\u061c\u200b\u2028\u2029]")


def unsafe(msgid, s):
    """Why a translation cannot stand as a format, or None."""
    if placeholders(s) != placeholders(msgid) and not (msgid in REORDER_OK and sorted(placeholders(s)) == sorted(placeholders(msgid))):
        return "keeps not its message's placeholders in their order"
    lone = re.compile(r"(?<!%)(?:%%)*%$")
    if placeholders(msgid) and "%" in re.sub(PLACEHOLDER, "", s) or lone.search(s) and not lone.search(msgid):
        return "has a lone %"
    if "\\" in s:
        return "holds a backslash"
    if any((ord(c) < 32 or 127 <= ord(c) < 160) and not (c in "\n\t" and c in msgid) for c in s):
        return "holds a control character"
    if BIDI.search(s):
        return "holds a direction control"
    return None


failures = []
plural_rule = spark_lang.plural_rule


def fail(text):
    failures.append(text)
    print("FAIL", text)


def check_po(code):
    path = os.path.join("lang", code + ".po")
    text = read(path)
    forms, rule = spark_lang.parse(text)
    header = re.search(r'"Plural-Forms: nplurals=(\d+);', text)
    if not header:
        fail("%s has no Plural-Forms header" % path)
        return forms
    nplurals = int(header.group(1))
    if plural_rule(rule) is None:
        fail("%s: the plural rule %r is not one the readers know (n != 1, n > 1, 0)" % (path, rule))
    # help's README is a fixed name in the code (#a4-help): no catalog entry names it, so a translation cannot point
    # the row elsewhere
    if "README.md" in text:
        fail("%s names README.md: help's README path is the code's, never a catalog's" % path)
    for number, line in enumerate(text.split("\n"), 1):
        if BIDI.search(line) or any(ord(c) < 32 and c != "\t" or ord(c) == 127 for c in line):
            fail("%s:%d holds a control character or a direction control" % (path, number))
    lines = text.splitlines()
    # a msgid twice under one msgctxt (#169): a later change could edit one copy and leave the other. Read from the
    # lines, as parse() drops msgctxt: continued lines joined, a plural keyed on its msgid, obsolete "#~" entries skipped
    seen, twice, ctxt, msgid, part, start = {}, 0, "", None, None, 0
    for i, line in enumerate(lines + [""], 1):
        if line.startswith("#"):
            continue
        if line.startswith('"') and part is not None:
            if part == "c":
                ctxt += spark_lang._unquote(line)
            else:
                msgid += spark_lang._unquote(line)
            continue
        if msgid is not None:   # the msgid ends here: key it once, as the readers key it (CONTEXT|MESSAGE)
            key = ctxt + "|" + msgid if ctxt else msgid
            if key in seen and msgid != "":
                twice += 1
                fail("%s: msgid %r appears twice%s (lines %d and %d): one reader would take the first, another the last"
                     % (path, msgid, " under msgctxt %r" % ctxt if ctxt else "", seen[key], start))
            seen.setdefault(key, start)
            ctxt, msgid = "", None
        part = None
        if line.startswith("msgctxt "):
            ctxt, part = spark_lang._unquote(line[8:]), "c"
        elif line.startswith("msgid "):
            msgid, part, start = spark_lang._unquote(line[6:]), "i", i
    if not twice:
        print("ok    %s: no msgid twice under one msgctxt (%d entries)" % (path, len(seen)))
    # an empty msgstr: `msgstr ""` with no quoted line after it, under a message that is not the header
    current = ""
    for i, line in enumerate(lines):
        if line.startswith("msgid "):
            current = unrust(line[7:-1])
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if re.match(r'^msgstr(\[\d+\])? ""$', line) and not following.startswith('"') and current != "":
            fail("%s: empty msgstr for %r" % (path, current))
    # a translation that is its message word for word, two English words or more: left untranslated;
    # these few are command words and names, the same in every language
    same_ok = {"animation %s %s none, %s", "pad band %s %s %s%s", "pad view %s %s %s%s", "spark-shell %s", "spark-shell panel: %s"}
    for msgid, strs in forms.items():
        if strs == [msgid] and msgid not in same_ok and len(re.findall(r"\b[a-z]{3,}\b", re.sub(r"%[A-Za-z]", " ", msgid))) >= 2:
            fail("%s: %r is not translated: its msgstr is the message" % (path, msgid))
    for msgid, strs in forms.items():
        if "msgid_plural" in text and len(strs) > 1 and len(strs) != nplurals:
            fail("%s: %r has %d forms, the header says %d" % (path, msgid, len(strs), nplurals))
        for s in strs:
            if msgid[:1].islower() and s[:1].isupper():
                fail("%s: %r starts in lowercase and its translation does not: %r" % (path, msgid, s))
            why = unsafe(msgid, s)
            if why:
                fail("%s: the translation of %r %s: %r" % (path, msgid, why, s))
    print("ok    %s: %d messages, %d plural forms, rule %s" % (path, len(forms), nplurals, rule))
    return forms


def unused(forms):
    """Messages in a catalog that no source file says in any form: a warning only (provider rows and tables reach the catalog by text)."""
    blob = ""
    for pattern in ("src/*.sh", "src/*/*.sh", "lib/*.py", "component/*/src/**/*.rs", "bin/*"):
        for path in glob.glob(os.path.join(REPO, pattern), recursive=True):
            if os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as handle:
                    blob += handle.read()
    blob = unrust(blob) + blob + blob.replace("'\\''", "'")
    stale = []
    for m in forms:
        tail = m.split("|", 1)[-1] if "|" in m else m
        if tail not in blob and m not in blob and tail.replace("\n", "\\n") not in blob:
            stale.append(m)
    return sorted(stale)


def one_line_names():
    """The names of the touchpad's settings, as its page writes them, and AI access on accounts."""
    rows = re.search(r"panel_rows_touchpad\(\) \{\n.*\n(.*)\n", read("src/sections.sh")).group(1)
    names = re.findall(r"-\\t([^\\|]+)\\tshow", rows)
    assert len(names) >= 7, rows
    names += ["a model answers", "week starts on"]
    return names + ["AI access"]


def po_text(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


HOSTILE = ["it's", "'; touch MARK; '", "$(touch MARK)", "`touch MARK`", "a ;; *) touch MARK ;;", "x) touch MARK ;;",
           "two\nlines $(touch MARK)", "ends in a backslash \\", "\\", "%s \"q\" $HOME ${HOME} \\$(touch MARK)", "*", "\t[a-z]?"]


def generators():
    """po2sh.awk and po2json.awk carry hostile messages as data, and refuse a plural rule the readers do not know."""
    with tempfile.TemporaryDirectory() as scratch:
        mark = os.path.join(scratch, "ran")
        entries = [(h.replace("MARK", mark), "es " + h.replace("MARK", mark)) for h in HOSTILE]
        body = 'msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=(n > 1);\\n"\n\n'
        for m, t in entries:
            body += "msgid %s\nmsgstr %s\n\n" % (po_text(m), po_text(t))
        plural = "%s thing " + entries[1][0]
        body += "msgid %s\nmsgid_plural %s\nmsgstr[0] %s\nmsgstr[1] %s\n" % (po_text(plural), po_text("many"), po_text(entries[2][1]), po_text(entries[3][1]))
        po = os.path.join(scratch, "xx.po")
        with open(po, "w", encoding="utf-8") as handle:
            handle.write(body)
        forms = spark_lang.parse(body)[0]
        sh = subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2sh.awk"), po], capture_output=True, text=True, check=True).stdout
        cat = os.path.join(scratch, "xx.sh")
        with open(cat, "w", encoding="utf-8") as handle:
            handle.write(sh)
        bad = 0
        for m, t in entries:
            got = subprocess.run(["sh", "-c", '. "$1" && _tr "$2" && printf "%s" "$_lgt"', "sh", cat, m], capture_output=True, text=True).stdout
            if got != t or forms.get(m) != [t]:
                bad += 1
                fail("po2sh.awk says %r for %r, the reader %r, the .po %r" % (got, m, forms.get(m), t))
        got = subprocess.run(["sh", "-c", '. "$1" && _trn "$2" && _lplural 1 && printf "%s|%s|%s|" "$_lgpi" "$_lgp0" "$_lgp1" && _lplural 2 && printf "%s" "$_lgpi"',
                              "sh", cat, plural], capture_output=True, text=True).stdout
        if got != "0|%s|%s|1" % (entries[2][1], entries[3][1]):
            bad += 1
            fail("po2sh.awk's plural of a hostile entry is %r" % got)
        js = subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2json.awk"), po], capture_output=True, text=True, check=True).stdout
        if json.loads(js) != {m: t for m, t in entries}:
            bad += 1
            fail("po2json.awk's object is not the .po's: %r" % js)
        if os.path.exists(mark):
            bad += 1
            fail("a generated catalog ran a command from a message")
        if not bad:
            print("ok    po2sh.awk and po2json.awk keep %d hostile messages as data" % len(entries))
        for rule in ("n != 1", "(n > 1)", "0", " ( n!=1 ) "):
            with open(po, "w", encoding="utf-8") as handle:
                handle.write('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=%s;\\n"\n' % rule)
            ran = subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2sh.awk"), po], capture_output=True, text=True)
            if ran.returncode != 0 or plural_rule(rule) is None:
                fail("the plural rule %r is refused" % rule)
        for rule in ("$(touch %s)" % mark, "n != 1 $(touch %s)" % mark, "`touch %s`" % mark, "n%10==1", "n!=1)) ; touch " + mark + " ; ((1", "n==1?0:1", "1", "((n!=1))", "(n!=1"):
            with open(po, "w", encoding="utf-8") as handle:
                handle.write('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=%s;\\n"\n' % rule)
            ran = subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2sh.awk"), po], capture_output=True, text=True)
            if ran.returncode == 0 or ran.stdout or plural_rule(rule) is not None:
                fail("the plural rule %r is taken: %r" % (rule, ran.stdout))
        if os.path.exists(mark):
            fail("a plural rule ran a command")
        print("ok    po2sh.awk takes only the plural rules n != 1, n > 1 and 0")


ODD_ARGS = ["cafe %s", "100%", "%d", "back\\", "it's \"q\"", "two\nlines", "%s%s", "%"]


PLURAL_NUMBERS = (0, 1, 2, 5, 21, 101)
PLURAL_FORMS = {"n != 1": (1, 0, 1, 1, 1, 1), "(n > 1)": (0, 0, 1, 1, 1, 1), "0": (0, 0, 0, 0, 0, 0), "": (1, 0, 1, 1, 1, 1)}


def plurals():
    """The three plural rules, and no rule as n != 1, give the same form for the same numbers in the shell and Python
    (lang.rs has the same table in its tests; jq reads no plural)."""
    bad = 0
    with tempfile.TemporaryDirectory() as scratch:
        po, cat = os.path.join(scratch, "xx.po"), os.path.join(scratch, "xx.sh")
        for rule, want in PLURAL_FORMS.items():
            with open(po, "w", encoding="utf-8") as handle:
                handle.write('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=%s;\\n"\n' % rule)
            with open(cat, "w", encoding="utf-8") as handle:
                subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2sh.awk"), po], stdout=handle, check=True)
            shell = subprocess.run(["sh", "-c", '. "$1"; shift; for n; do _lplural "$n"; printf "%s " "$_lgpi"; done', "sh", cat]
                                   + [str(n) for n in PLURAL_NUMBERS], capture_output=True, text=True).stdout.split()
            python = [spark_lang._index(rule, n) for n in PLURAL_NUMBERS]
            if [int(x) for x in shell] != list(want) or python != list(want) or plural_rule(rule) is None:
                bad += 1
                fail("the plural rule %r: the shell says %r, Python %r, the contract %r" % (rule, shell, python, want))
        # a rule no reader knows: Python reads no catalog, as the shell builds none
        with open(po, "w", encoding="utf-8") as handle:
            handle.write('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=n%%10==1;\\n"\n\nmsgid "yes"\nmsgstr "si"\n')
        keep = {k: os.environ.get(k) for k in ("SPARK_UI_LANG", "SPARK_LANG_DIR")}
        os.environ.update(SPARK_UI_LANG="xx", SPARK_LANG_DIR=scratch)
        spark_lang._loaded = None
        if spark_lang.tr("yes") != "yes":
            bad += 1
            fail("Python reads a catalog whose plural rule no reader knows")
        spark_lang._loaded = None
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    if not bad:
        print("ok    the plural rules give the same forms for %s in the shell and Python; another rule is no catalog" % (PLURAL_NUMBERS,))


def one_pass():
    """Every reader fills a format's arguments in one pass: an argument holding %s, %d, %, a backslash, a quote or a
    newline comes out as it is and never takes the next one's place."""
    bad = 0
    fills = set()
    for path in sorted(glob.glob(os.path.join(REPO, "src", "*.sh"))):
        rel = os.path.relpath(path, REPO)
        for number, line in enumerate(read(rel).splitlines(), 1):
            fills.update(re.findall(r"def fill\(\$a\):[^\n]*", line))
            if re.search(r'sub\("%[sd]"[^\n]*\|\s*sub\("%[sd]"|trf\([^()]*\)\s*\|\s*(?:trf|sub)\(', line):
                bad += 1
                fail("%s:%d fills a format's arguments one after another: use fill([...])" % (rel, number))
    if len(fills) != 1:
        bad += 1
        fail("the jq programs define fill %d ways: %r" % (len(fills), sorted(fills)))
    pairs = [(a, b) for a in ODD_ARGS for b in ODD_ARGS]
    if fills:
        program = fills.pop() + ' .[] | . as [$a, $b] | "%s joined %s" | fill([$a, $b])'
        ran = subprocess.run(["jq", "-c", program], input=json.dumps(pairs), capture_output=True, text=True)
        got = [json.loads(x) for x in ran.stdout.splitlines()]
        if ran.returncode != 0 or got != ["%s joined %s" % p for p in pairs]:
            bad += 1
            fail("jq's fill: %r" % (ran.stderr or got[:4]))
    with tempfile.TemporaryDirectory() as scratch:
        script = ("REPO=$1 STATE_DIR=$2/state CONFIG=$2/none XDG_RUNTIME_DIR=$2 SPARK_LANG=es; mkdir_private() { mkdir -p \"$1\"; }\n"
                  ". \"$REPO/src/lang.sh\"; lang_init; shift 2\n"
                  "while [ $# -gt 0 ]; do tl '%s, %s' \"$1\" \"$2\"; printf '\\036'; tln 2 'added %s page to %s' 'added %s pages to %s' \"$1\"; printf '\\036'; shift 2; done")
        args = [x for p in pairs for x in p]
        ran = subprocess.run(["sh", "-c", script, "sh", REPO, scratch] + args, capture_output=True, text=True)
        said = ran.stdout.split("\036")
        pages = spark_lang.parse(read("lang/es.po"))[0]["added %s page to %s"][1]
        want = [w for a, b in pairs for w in ("%s, %s" % (a, b), pages % ("2", a))]
        if ran.returncode != 0 or said[:-1] != want:
            bad += 1
            fail("the shell's tl and tln: %r" % (ran.stderr or [(g, w) for g, w in zip(said, want) if g != w][:3]))
    if not bad:
        print("ok    jq's fill and the shell's tl keep %d pairs of odd arguments as they are" % len(pairs))


def refusals():
    """The checks refuse what a translation must never be."""
    bad = [("%s joined %s", "%s se unió a %s", None), ("%s of %s", "de %s, %s", None), ("%s of %s", "%2$s de %1$s", "order"),
           ("%s at %d", "%d en %s", "order"), ("%s done", "%s hecho 50%", "lone"), ("%s done", "%s 50% hecho", "lone"), ("done", "hecho %", "lone"), ("at 50%", "a 50%", None),
           ("%s done 50%%", "%s hecho 50%%", None), ("%d:%02d left", "quedan %d:%02d", None), ("%d:%02d left", "quedan %d:%2d", "order"), ("%s done", "\\033[2J%s", "backslash"), ("%s done", "%s\\", "backslash"),
           ("done", "hecho\\n", "backslash"), ("done", "he\x1bcho", "control"), ("done", "he\rcho", "control"),
           ("done", "he\ncho", "control"), ("a\nb", "c\nd", None), ("%s done", "%s \u202ehecho", "direction"),
           ("done", "\u2066hecho\u2069", "direction"),
           ("done", "he\u200echo", "direction"), ("done", "he\u200fcho", "direction"), ("done", "he\u061ccho", "direction"),
           ("done", "he\u200bcho", "direction"), ("done", "he\u2028cho", "direction"), ("done", "he\u2029cho", "direction"), ("%A, %B %e", "%A, %e de %B", None), ("%d %B %Y", "%B %d %Y", "order")]
    wrong = 0
    for msgid, s, want in bad:
        why = unsafe(msgid, s)
        if (why is None) != (want is None) or want and want not in why:
            wrong += 1
            fail("the catalog check says %r of %r for %r, not %r" % (why, s, msgid, want))
    if not wrong:
        print("ok    the catalog check refuses %d unsafe translations and takes the rest" % sum(1 for b in bad if b[2]))


def main():
    if "--missing" in sys.argv:   # the messages a catalog lacks, as .po entries to translate
        forms = spark_lang.parse(read("lang/es.po"))[0]
        for m, where in sorted(used().items()):
            if m not in forms:
                print('# %s\nmsgid "%s"\nmsgstr ""\n' % (where[0], m.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")))
        return 0
    codes = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(REPO, "lang", "*.po")))
    if "es" not in codes:
        fail("lang/es.po is missing")
    generators()
    plurals()
    one_pass()
    refusals()
    seen = used()
    print("ok    %d messages in the source" % len(seen))
    for code in codes:
        forms = check_po(code)
        missing = [m for m in seen if m not in forms]
        for m in missing[:40]:
            fail("lang/%s.po lacks %r (%s)" % (code, m, seen[m][0]))
        if len(missing) > 40:
            fail("lang/%s.po lacks %d more" % (code, len(missing) - 40))
        stale = unused(forms)
        for m in stale[:40]:
            print("warn  lang/%s.po: unused msgid %r" % (code, m))
        if len(stale) > 40:
            print("warn  lang/%s.po: %d more unused msgids" % (code, len(stale) - 40))
        # the generated shell catalog says what the Python reader says
        with tempfile.TemporaryDirectory() as scratch:
            out = os.path.join(scratch, code + ".sh")
            with open(out, "w", encoding="utf-8") as handle:
                subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2sh.awk"), os.path.join(REPO, "lang", code + ".po")], stdout=handle, check=True)
            probes = [m for m in sorted(forms) if "\n" not in m and len(forms[m]) == 1][:60]
            script = ". '%s'\n" % out
            for m in probes:
                quoted = "'" + m.replace("'", "'\\''") + "'"
                script += "_tr %s || echo MISSING; printf '%%s\\n' \"$_lgt\"\n" % quoted
            ran = subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=True).stdout.split("\n")
            for i, m in enumerate(probes):
                if ran[i] != forms[m][0]:
                    fail("lang/%s.po: the shell catalog says %r for %r, the reader says %r" % (code, ran[i], m, forms[m][0]))
            plural = [m for m in forms if len(forms[m]) > 1]
            for m in plural:
                quoted = "'" + m.replace("'", "'\\''") + "'"
                got = subprocess.run(["sh", "-c", ". '%s'; _trn %s && _lplural 1 && echo $_lgpi && _lplural 5 && echo $_lgpi && echo \"$_lgp0|$_lgp1\"" % (out, quoted)],
                                     capture_output=True, text=True, check=True).stdout.split()
                if got[:2] != ["0", "1"] or got[2] != "%s|%s" % (forms[m][0], forms[m][1]) and "|".join(forms[m][:2]) not in " ".join(got[2:]):
                    fail("lang/%s.po: the shell catalog's plural of %r is %r" % (code, m, got))
        # a name beside its value stands on one line in the window: 16 cells at the text's usual size (scene/choice.rs)
        for m in one_line_names():
            said = forms.get(m, [m])[0]
            if len(m) > 16 or len(said) > 16:
                fail("lang/%s.po: %r is %r, past the 16 letters a name has beside its value" % (code, m, said))
    if failures:
        print("lang_test: %d failed" % len(failures))
        return 1
    print("lang_test: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
