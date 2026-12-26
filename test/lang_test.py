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
# names a translation keeps capitalized as their owners write them: a key's label (the localizer's names of
# 2026-12-23); the rest is lowercase in every language (the owner)
PROPER = {"right Alt", "right Super"}
# messages every language says as English does: auto is the industry word in each (the product review, 2026-12-24)
KEPT = {"auto %s"}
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
    for w in ("wired", "bt", "bt off", "wi-fi", "vol", "mic", "brightness", "kb", "osk", "remind", "mini", "cpu", "temp", "quiet", "new", "media", "notes", "memory", "disk"):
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
BIDI = re.compile("[\u202a-\u202e\u2066-\u2069\u200e\u200f\u061c\u200b\u200c\u200d\ufeff\u00ad\u2028\u2029]")


# The formats with placeholders past %s, %d and %%, each a listed kind: the dates, whose letters are filled by name
# (lang_date, calendar.rs fill_named), and the clock's padded figures, said only by the shell's printf
DATE_FORMATS = {"%A %d %B", "%A %d %B %Y", "%A %e %B", "%A, %B %e", "%a %d %b", "%B %Y", "%d %B %Y", "%d %b", "%e %b %Y"}
PRINTF_FORMATS = {"%d:%02d left", "%d:%02d to full"}


def unsafe(msgid, s):
    """Why a translation cannot stand as a format, or None."""
    if msgid not in DATE_FORMATS | PRINTF_FORMATS and any(p not in ("%s", "%d", "%%") for p in placeholders(s) + placeholders(msgid)):
        return "has a placeholder of another kind than %s, %d and %%"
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
    contexts = set(re.findall(r'^msgctxt "([^"]*)"', text, re.M))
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
    same_ok = {"animation %s %s none, %s", "spark-shell %s", "spark-shell panel: %s", "caps lock"}   # caps lock: the keycap's label
    for msgid, strs in forms.items():
        if strs == [msgid] and msgid not in same_ok and len(re.findall(r"\b[a-z]{3,}\b", re.sub(r"%[A-Za-z]", " ", msgid))) >= 2:
            fail("%s: %r is not translated: its msgstr is the message" % (path, msgid))
    for msgid in KEPT:
        if msgid in forms and forms[msgid] != [msgid]:
            fail("%s: %r is said as English says it, its msgstr: %r" % (path, msgid, forms[msgid]))
    for msgid, strs in forms.items():
        if "msgid_plural" in text and len(strs) > 1 and len(strs) != nplurals:
            fail("%s: %r has %d forms, the header says %d" % (path, msgid, len(strs), nplurals))
        ctx, bar, said = msgid.partition("|")
        said = said if bar and ctx in contexts else msgid   # a context's key: its message
        for s in strs:
            if said[:1].islower() and s[:1].isupper() and msgid not in PROPER:
                fail("%s: %r starts in lowercase and its translation does not: %r" % (path, msgid, s))
            why = unsafe(msgid, s)
            if why:
                fail("%s: the translation of %r %s: %r" % (path, msgid, why, s))
    print("ok    %s: %d messages, %d plural forms, rule %s" % (path, len(forms), nplurals, rule))
    return forms


# Messages no source file says whole, because the code builds them while it runs; each with where it is built
BUILT = {
    "palette  %s": "component/dialog/tests/common.rs preview_facts_are_said_in_the_language: the palette in Spanish and Portuguese",
    "shown at the top of the screen": "src/facts.sh and src/bar.sh: shown, then bar_place_words; the dialog says the line",
    "too short, an app's windows share one icon": "src/sentences.sh: bar:row:pad-height, its apostrophe written \\u0027",
    "standard: the touchpad's default": "src/sentences.sh: touchpad:row:right-click, its apostrophe written \\u0027",
    "landscape 1": "src/art.sh art_label: a theme's own picture by its role, landscape-1 as the wallpapers list says it",
    "landscape 2": "src/art.sh art_label: a theme's own picture by its role, landscape-2 as the wallpapers list says it",
    "ipv4 addressing": "src/vpn.sh: fam and detail, the family before the word",
    "ipv4 routes": "src/vpn.sh: fam and detail, the family before the word",
    "ipv4 routing": "src/vpn.sh: fam and detail, the family before the word",
    "ipv6 addressing": "src/vpn.sh: fam and detail, the family before the word",
    "ipv6 routes": "src/vpn.sh: fam and detail, the family before the word",
    "ipv6 routing": "src/vpn.sh: fam and detail, the family before the word",
}


def source_text():
    """Every shipped source as one lowercase text, as a message may stand in it: Python's adjacent literals and a line
    continued with a backslash joined, Rust's \\u{..} and the escapes undone, a shell quote put back."""
    blob = ""
    for pattern in ("src/*.sh", "src/*/*.sh", "lib/*.py", "component/*/src/**/*.rs", "spark-shell", "template/**/*", "distro/**/*",
                    "config.example", "asset/**/*.json", "gallery/**/*.json"):
        for path in glob.glob(os.path.join(REPO, pattern), recursive=True):
            if os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as handle:
                    blob += handle.read() + "\n"
    blob = re.sub(r"\"\s*\n\s*\"|'\s*\n\s*'", "", blob)
    blob = re.sub(r"\\\n\s*", "", blob)
    said = unrust(blob)
    return (blob + "\n" + said + "\n" + blob.replace("'\\''", "'").replace("'\"'\"'", "'")).lower()


def unused(forms, text):
    """Messages in a catalog that no source says and BUILT does not list."""
    stale = []
    for m in forms:
        tail = (m.split("|", 1)[-1] if "|" in m else m).lower()
        if tail not in text and tail.replace("\n", "\\n") not in text and m not in BUILT:
            stale.append(m)
    return sorted(stale)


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


FIXTURE = os.path.join(REPO, "test", "lang_fixture")


def fixture():
    """test/lang_fixture/expected.tsv as rows of fields, its escapes undone."""
    esc = {"\\": "\\", "t": "\t", "n": "\n", "r": "\r", "e": "\x1b"}
    rows = []
    for line in read("test/lang_fixture/expected.tsv").split("\n"):
        if line and not line.startswith("#"):
            rows.append([re.sub(r"\\(.)", lambda m: esc[m.group(1)], f) for f in line.split("\t")])
    return rows


def jq_fill():
    """The one fill every jq program defines, and fail on a line that fills a format's arguments one after another."""
    fills = set()
    for path in sorted(glob.glob(os.path.join(REPO, "src", "*.sh"))):
        rel = os.path.relpath(path, REPO)
        for number, line in enumerate(read(rel).splitlines(), 1):
            fills.update(re.findall(r"def fill\(\$a\):[^\n]*", line))
            if re.search(r'sub\("%[sd]"[^\n]*\|\s*sub\("%[sd]"|trf\([^()]*\)\s*\|\s*(?:trf|sub)\(', line):
                fail("%s:%d fills a format's arguments one after another: use fill([...])" % (rel, number))
    if len(fills) != 1:
        fail("the jq programs define fill %d ways: %r" % (len(fills), sorted(fills)))
    return sorted(fills)[0] if fills else ""


def conformance():
    """The shell, jq and Python readers say test/lang_fixture/xx.po as expected.tsv says (the Rust reader: cargo test
    --test conformance in component/theme): context, plurals, arguments as they are, a missing message itself."""
    rows = fixture()
    before = len(failures)
    po = os.path.join(FIXTURE, "xx.po")
    cases = [r for r in rows if r[0] in ("get", "fill", "count")]
    # the shell: the generated catalog through src/lang.sh's tl and tln, as spark-shell says it
    argv = []
    for r in cases:
        argv += {"get": lambda: ["get", r[1]], "fill": lambda: ["fill", r[1], str(len(r) - 3)] + r[3:],
                 "count": lambda: ["count", r[1], r[2], r[3]]}[r[0]]()
    with tempfile.TemporaryDirectory() as scratch:
        os.mkdir(os.path.join(scratch, "lang"))   # the catalog beside the generators, as lang/ holds them
        for name, there in (("xx.po", po), ("po2sh.awk", os.path.join(REPO, "lang", "po2sh.awk")), ("po2json.awk", os.path.join(REPO, "lang", "po2json.awk"))):
            with open(there, encoding="utf-8") as src, open(os.path.join(scratch, "lang", name), "w", encoding="utf-8") as dst:
                dst.write(src.read())
        script = ('REPO=$1 STATE_DIR=$2/state CONFIG=$2/none XDG_RUNTIME_DIR=$2 SPARK_LANG=xx; mkdir_private() { mkdir -p "$1"; }\n'
                  '. "$REPO/src/lang.sh"; LANG_DIR=$2/lang; lang_init; shift 2\n'
                  'said() { _f=$1 _k=$2; shift 2; case $_k in 1) tl "$_f" "$1" ;; 2) tl "$_f" "$1" "$2" ;; *) tl "$_f" ;; esac; }\n'
                  'while [ $# -gt 0 ]; do case $1 in\n'
                  '    get) tl "$2"; shift 2 ;;\n'
                  '    fill) said "$2" "$3" "$4" "$5"; _k=$3; shift 3; shift "$_k" ;;\n'
                  '    count) tln "$2" "$3" "$4"; shift 4 ;;\n'
                  'esac; printf "\\036"; done')
        ran = subprocess.run(["sh", "-c", script, "sh", REPO, scratch] + argv, capture_output=True, text=True)
    shell = ran.stdout.split("\036")[:-1]
    if ran.returncode != 0 or len(shell) != len(cases):
        fail("the shell reader stopped: %r" % ran.stderr)
    # jq: the JSON catalog through the programs' tr and fill (jq reads no plural)
    js = subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2json.awk"), po], capture_output=True, text=True, check=True).stdout
    program = "def tr: ($T[0][.] // .); " + jq_fill() + ' .[] | . as $r | if $r[0] == "get" then $r[1] | tr else $r[1] | tr | fill($r[3:]) end'
    ran = subprocess.run(["jq", "-c", "--argjson", "T", "[%s]" % js, program], input=json.dumps([r for r in cases if r[0] != "count"]),
                         capture_output=True, text=True)
    jq = iter(json.loads(x) for x in ran.stdout.splitlines())
    if ran.returncode != 0:
        fail("the jq reader stopped: %r" % ran.stderr)
    # Python: spark_lang, a format filled by Python's own %
    keep = {k: os.environ.get(k) for k in ("SPARK_UI_LANG", "SPARK_LANG_DIR")}
    os.environ.update(SPARK_UI_LANG="xx", SPARK_LANG_DIR=FIXTURE)
    spark_lang._loaded = None
    for i, r in enumerate(cases):
        kind, want = r[0], r[2] if r[0] != "count" else r[4]
        if kind == "get":
            py = spark_lang.tr(r[1])
        elif kind == "fill":
            fmt = spark_lang.tr(r[1])
            conv = re.findall(r"%[sd%]", fmt)
            args = iter(r[3:])
            py = fmt % tuple(int(next(args)) if c == "%d" else next(args) for c in conv if c != "%%")
        else:
            py = spark_lang.trn(int(r[1]), r[2], r[3])
        said = {"shell": shell[i] if i < len(shell) else None, "Python": py}
        if kind != "count":
            said["jq"] = next(jq, None)
        for reader, got in said.items():
            if got != want:
                fail("%s says %r for %s %r, not %r" % (reader, got, kind, r[1:-1] if kind == "count" else r[1:2] + r[3:], want))
    # the plural rules, and a rule no reader takes
    numbers = [int(n) for n in next(r for r in rows if r[0] == "numbers")[1:]]
    with tempfile.TemporaryDirectory() as scratch:
        po2, cat = os.path.join(scratch, "xx.po"), os.path.join(scratch, "xx.sh")
        for r in rows:
            if r[0] not in ("plural", "refused-rule"):
                continue
            with open(po2, "w", encoding="utf-8") as handle:
                handle.write('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=%s;\\n"\n\nmsgid "yes"\nmsgstr "si"\n' % r[1])
            built = subprocess.run(["awk", "-f", os.path.join(REPO, "lang", "po2sh.awk"), po2], capture_output=True, text=True)
            os.environ["SPARK_LANG_DIR"] = scratch
            spark_lang._loaded = None
            if r[0] == "refused-rule":
                if built.returncode == 0 or built.stdout or spark_lang.plural_rule(r[1]) is not None or spark_lang.tr("yes") != "yes":
                    fail("the plural rule %r is taken" % r[1])
                continue
            with open(cat, "w", encoding="utf-8") as handle:
                handle.write(built.stdout)
            got = subprocess.run(["sh", "-c", '. "$1"; shift; for n; do _lplural "$n"; printf "%s " "$_lgpi"; done', "sh", cat]
                                 + [str(n) for n in numbers], capture_output=True, text=True).stdout.split()
            py = [str(spark_lang._index(r[1], n)) for n in numbers]
            if got != r[2:] or py != r[2:] or spark_lang.tr("yes") != "si":
                fail("the plural rule %r: the shell says %r, Python %r, the table %r" % (r[1], got, py, r[2:]))
    spark_lang._loaded = None
    for k, v in keep.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    # the catalog check
    for r in rows:
        if r[0] == "check":
            why = unsafe(r[1], r[2])
            if (why is None) != (r[3] == "-") or r[3] != "-" and r[3] not in why:
                fail("the catalog check says %r of %r for %r, not %r" % (why, r[2], r[1], r[3]))
    if len(failures) == before:
        print("ok    the shell, jq and Python readers say test/lang_fixture as expected.tsv does (%d rows)" % len(rows))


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
    conformance()
    seen = used()
    print("ok    %d messages in the source" % len(seen))
    text, keys = source_text(), {}
    for code in codes:
        forms = check_po(code)
        missing = [m for m in seen if m not in forms]
        for m in missing[:40]:
            fail("lang/%s.po lacks %r (%s)" % (code, m, seen[m][0]))
        if len(missing) > 40:
            fail("lang/%s.po lacks %d more" % (code, len(missing) - 40))
        stale = unused(forms, text)
        for m in stale:
            fail("lang/%s.po: no code says %r: remove it, or list it in BUILT with where it is built" % (code, m))
        if not stale:
            print("ok    lang/%s.po: every message is said by the code" % code)
        keys[code] = set(forms)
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
    for code in codes:   # every catalog holds the same messages: one with a message another lacks says it in English there
        for other in codes:
            for m in sorted(keys.get(code, set()) - keys.get(other, set()))[:40]:
                fail("lang/%s.po has %r and lang/%s.po does not" % (code, m, other))
    for m in BUILT:
        if any(m not in k for k in keys.values()):
            fail("BUILT lists %r and a catalog lacks it" % m)
    if failures:
        print("lang_test: %d failed" % len(failures))
        return 1
    print("lang_test: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
