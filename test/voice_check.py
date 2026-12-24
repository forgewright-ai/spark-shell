#!/usr/bin/env python3
"""voice_check.py [--write-known] -- every new or changed message a person reads keeps the voice rule.

    python3 -I test/voice_check.py                 (exit 1 on a finding)
    python3 -I test/voice_check.py --write-known   (writes test/voice.known from what breaks a rule today)

The rule is the "Voice" part of README.md's Contributing section. Its checkable parts are checked here, each by its
number (A is the alphabet line at the rule's top):
  A   English is printable ASCII; a translation uses only its language's letters and marks (LETTERS below)
  2   lowercase: a capital only for a question, or a name or key in test/voice.allow
  3   no final period, at the end of each line of a message
  4   no semicolons
  5   at most one " -- " (one cause, one fix)
  6   no "takes": a usage refusal gives the usage line or its values
  7   the character budget of the message's kind (BUDGETS below)
  10  none of the words in test/voice.never, in any of their forms
  13  no "(s)" plural: msgid_plural with %d
Not checked here: 1, 8, 9, 11, 12, 14, 16 and 17 need a reader; 15 is a check of the code, not of the words; the
dialog half of 5 ("a command in a dialog fix") needs to know where the message shows.

What it reads: the English msgids of lang/es.po (the source text) and their translations in lang/es.po and
lang/pt_BR.po, and the English that no catalog holds yet, as test/lang_leaks.known lists it. For rule 10 alone, under
a prefix in test/voice.known: README.md's prose but its Voice part (readme:), the help spark-shell prints (help:), and
what template/ files print, as string literals (template:PATH:). Not read: CHANGELOG.md (its older entries keep their
words), and anything lang_leaks.py does not find.

The baseline: test/voice.known lists each message that breaks a rule today, with the rules it breaks. A message
not listed must pass. A listed rule that passes now is red too, so the list only shrinks: take the rule off its
line, or the line out when none is left.

Kinds: a budget needs the message's kind, and the kind comes from where the message is used, only where that is
certain (kinds() says how). A message of no known kind has no budget check; the count is printed.
"""
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# rule 7: characters at 70% of what fits at 12 pt in the 602 px window; provisional, one place to change them
BUDGETS = {
    "status row": 53,
    "key bar sentence": 27,
    "row name": 18,
    "row value": 22,
    "key bar word": 7,
    "card title": 22,
    "card body": 50,
    "terminal line": 56,
    "help description": 40,
}

# rule A: the non-ASCII letters and marks a translation may hold, beyond those its English message holds itself
LETTERS = {
    "es": "áéíóúüñ" "ÁÉÍÓÚÜÑ" "¿¡",
    "pt_BR": "áéíóúâêôãõàçü" "ÁÉÍÓÚÂÊÔÃÕÀÇÜ",
}

CATALOG = os.path.join(REPO, "lang", "es.po")
TRANSLATIONS = {"es": os.path.join(REPO, "lang", "es.po"), "pt_BR": os.path.join(REPO, "lang", "pt_BR.po")}
LEAKS = os.path.join(REPO, "test", "lang_leaks.known")
KNOWN = os.path.join(REPO, "test", "voice.known")
ALLOW = os.path.join(REPO, "test", "voice.allow")
NEVER = os.path.join(REPO, "test", "voice.never")
FORMAT = re.compile(r"%[-+ #0-9.]*[sdixfu]")
CODE_MARKS = "ok todo would fetch skip".split()   # src/core.sh row(): the marks a terminal row starts with


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def unescape(s):
    return re.sub(r'\\(.)', lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), s)


def escape(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")


def read_po(path):
    """-> [{"ctxt", "id", "plural", "strs"}], the header left out"""
    entries, cur, field = [], None, None

    def close():
        if cur is not None and cur["id"]:
            entries.append(cur)

    for line in read(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r'^(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?) "(.*)"$', line)
        if m:
            key, text = m.group(1), unescape(m.group(2))
            if key == "msgctxt" or (key == "msgid" and field != "msgctxt"):   # a new entry starts
                close()
                cur = {"ctxt": "", "id": "", "plural": "", "strs": []}
            if key == "msgctxt":
                cur["ctxt"] = text
            elif key == "msgid":
                cur["id"] = text
            elif key == "msgid_plural":
                cur["plural"] = text
            else:
                cur["strs"].append(text)
            field = key
        elif line.startswith('"') and line.endswith('"') and cur is not None:
            text = unescape(line[1:-1])
            if field == "msgctxt":
                cur["ctxt"] += text
            elif field == "msgid":
                cur["id"] += text
            elif field == "msgid_plural":
                cur["plural"] += text
            else:
                cur["strs"][-1] += text
    close()
    return entries


def read_allow(path=ALLOW):
    words = set()
    for line in read(path).splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            words.update(line.split())
    return words


def read_never(path=NEVER):
    """-> [(term, [forms], instead, pattern)]"""
    out = []
    for line in read(path).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        term, rest = [p.strip() for p in line.split(" = ", 1)]
        instead = ""
        if " -> " in rest:
            rest, instead = [p.strip() for p in rest.split(" -> ", 1)]
        forms = [f.strip() for f in rest.split(",") if f.strip()]
        alts = "|".join(r"[ -]".join(re.escape(w) for w in re.split(r"[ -]", f)) for f in sorted(forms, key=len, reverse=True))
        out.append((term, forms, instead, re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % alts, re.I)))
    return out


def verbs():
    """the verbs spark-shell's main takes: `spark-shell VERB ...` in a message is a command"""
    found = set()
    for line in read(os.path.join(REPO, "spark-shell")).splitlines():
        m = re.match(r"^\s+([a-z][a-z|-]*)\) .*(?:cmd_|usage)", line)
        if m:
            found.update(w for w in m.group(1).split("|") if w)
    return found


VERBS = verbs()
COMMAND = re.compile(r"\bspark-shell (?:%s)\b.*?(?=\s--\s|[,;()]|\. |$)" % "|".join(sorted(VERBS)), re.M)
LITERAL = re.compile(
    r"`[^`]*`"                                  # backticks
    r"|(?<!\S)--?[A-Za-z][\w-]*"                 # a flag
    r"|(?<!\S)[~.]?[\w.~-]*/[\w./~*-]*"          # a path: it holds a slash
    r"|(?<!\S)~[\w./-]*"                         # a path under home
    r"|\S*=\S*"                                  # KEY=value
    r"|%[-+ #0-9.]*[sdixfu%]"                    # a placeholder
    r"|\$\{?\w+\}?")                             # a variable


def prose(text):
    """text with its literals blanked: a command (spark-shell and one of its verbs, to the end of the clause), a word
    in backticks, a flag, a path, a KEY=value, a placeholder. What is left is what a person reads as words"""
    return LITERAL.sub(" ", COMMAND.sub(" ", text))


def first_word_allowed(text, allow):
    m = re.match(r"[A-Za-z][\w'+=.-]*", text)
    if not m:
        return False
    word = m.group(0).rstrip(".")
    tries = {word, word.split("+")[0], word.split("=")[0], re.sub(r"'s$", "", word)}
    return bool(tries & allow)


def visible_length(text):
    return len(FORMAT.sub("", text).replace("%%", "%"))


def check_text(text, kinds=(), allow=None, never=None):
    """-> {rule: why} for one English message"""
    allow = read_allow() if allow is None else allow
    never = read_never() if never is None else never
    found = {}
    lines = text.split("\n")
    if re.search(r"[^\x20-\x7e\n\t]", text):
        bad = "".join(sorted(set(re.findall(r"[^\x20-\x7e\n\t]", text))))
        found["A"] = "English is plain ASCII: %s is not" % ascii(bad)[1:-1]
    if re.match(r"[A-Z]", text) and not text.rstrip().endswith("?") and not first_word_allowed(text, allow):
        found["2"] = "lowercase: a capital only for a question, a name or a key (test/voice.allow)"
    if any(line.rstrip(" ").endswith(".") for line in lines):
        found["3"] = "no final period"
    words = prose(text)
    if ";" in words:
        found["4"] = "no semicolons: one fact a line"
    if text.count(" -- ") > 1:
        found["5"] = "one cause, then one -- fix"
    if re.search(r"\btakes\b", words, re.I):
        found["6"] = "no \"takes\": an unknown word gets the usage line, a known word its values"
    for kind in kinds:
        cap, have = BUDGETS[kind], visible_length(text)
        if have > cap:
            found["7"] = "over the %s budget, %d of %d characters: drop whole words" % (kind, have, cap)
            break
    hits = []
    for term, _forms, instead, pattern in ([] if text in allow else never):   # a name alone, the day "We", is no word
        m = pattern.search(words)
        if m:
            hits.append("\"%s\"%s" % (m.group(0), " -- say %s" % instead if instead else ""))
    if hits:
        found["10"] = "never say " + ", ".join(hits)
    if re.search(r"\(s\)", words):
        found["13"] = "a count is msgid_plural with %d, never (s)"
    return found


def check_translation(lang, english, translated):
    """-> why, or None: the translation holds only its language's letters and marks, and what its English holds"""
    extra = set(re.findall(r"[^\x20-\x7e\n\t]", translated)) - set(LETTERS[lang]) - set(english)
    if extra:
        return "%s holds only its letters and marks: %s is not one" % (lang, ascii("".join(sorted(extra)))[1:-1])
    return None


# --- kinds: from where a message is used, only where that is certain

def tl_of(token):
    """the msgid a shell word says whole, "$(tl 'words' args)" or "$(tl word)"; None for anything else"""
    m = re.match(r"""^"\$\(tl (?:'([^']*)'|([a-z]+))(?:\s[^()]*)?\)"$""", token)
    return (m.group(1) if m.group(1) is not None else m.group(2)) if m else None


def shell_words(s):
    """the words of a shell command line, quotes and $( ) kept, up to the first ;, |, & or } outside them"""
    out, i, cur, depth, quote = [], 0, "", 0, []
    while i < len(s):
        c = s[i]
        if quote and quote[-1] == "'":
            cur += c
            if c == "'":
                quote.pop()
        elif s.startswith("$(", i):
            cur += "$("
            depth += 1
            quote.append(")")
            i += 2
            continue
        elif c == ")" and quote and quote[-1] == ")":
            cur += c
            quote.pop()
            depth -= 1
        elif c == '"':
            cur += c
            if quote and quote[-1] == '"':
                quote.pop()
            else:
                quote.append('"')
        elif c == "'" and (not quote or quote[-1] == ")"):
            cur += c
            quote.append("'")
        elif c == "\\" and i + 1 < len(s):
            cur += s[i:i + 2]
            i += 2
            continue
        elif not quote and c in " \t":
            if cur:
                out.append(cur)
            cur = ""
        elif not quote and c in ";|&}":
            break
        else:
            cur += c
        i += 1
    if cur:
        out.append(cur)
    return out


def code_lines(path):
    """(function, line) per line of a shell file, comments gone"""
    fn = None
    for line in read(path).splitlines():
        m = re.match(r"^([A-Za-z_]\w*)\(\)\s*[{(]", line)
        if m:
            fn = m.group(1)
        elif line.startswith("}"):
            fn = None
        if line.lstrip().startswith("#"):
            continue
        yield fn, line


def printf_kinds(fn, line, add):
    """row names and values in the row tables: printf FORMAT ARGS whose format is a row's (a mark, then the name; the
    value after the last field's |), or a fact row's (fact, the name, the value)"""
    for m in re.finditer(r"\bprintf (?:-- )?'([^']*)' ", line):
        fmt, args = m.group(1), shell_words(line[m.end():])
        fields = fmt.replace("\\n", "").split("\\t")
        slots, n = {}, 0   # conversion index -> kind
        for f, field in enumerate(fields):
            for conv in re.finditer(r"%%|%[-0-9.]*[sd]", field):
                if conv.group(0) == "%%":
                    continue
                if fields[0] == "fact" and len(fields) == 3:
                    slots[n] = "row name" if f == 1 else "row value" if f == 2 else None
                elif fn and fn.startswith("panel_rows") and fields[0] in ("%s", "-") and len(fields) >= 3:
                    if f == 1 and field == "%s":
                        slots[n] = "row name"
                    elif f == len(fields) - 1 and "|" in field and field.split("|")[-1] == "%s" and conv.start() > field.index("|"):
                        slots[n] = "row value"
                n += 1
        for i, kind in slots.items():
            if kind and i < len(args):
                msgid = tl_of(args[i])
                if msgid is not None:
                    add(msgid, kind, "printf row")


def kinds(catalog_ids):
    """-> {msgid: {kind}} where it is certain:
      status row     the sentences of src/sentences.sh (ROW_SENTENCES, ROW_SENTENCE_STARTS): the line above the keys
      row name/value a printf of a row table in a panel_rows_* function (mark, name, action, section|value) or a fact
                     row (fact, name, value), its argument a whole $(tl ...)
      card title/body notify_send's title and body at its call sites in src/*.sh, each a whole $(tl ...)
      terminal line  row ok|todo|would|fetch|skip PART "...$(tl ...)...": src/core.sh row() prints it to the terminal
      key bar word   the words of key_row::pair("...", &[HintKey...]) in the dialog, as the bar draws them (lowercase),
                     and the msgctxt "hint" messages
    Not derived: key bar sentence, help description (no single call site says them)."""
    out = {}

    def add(msgid, kind, _where):
        if msgid in catalog_ids:
            out.setdefault(msgid, set()).add(kind)

    sentences = read(os.path.join(REPO, "src", "sentences.sh"))
    for m in re.finditer(r'^\s*"[^"]+": "([^"]*)",?$', sentences, re.M):
        add(m.group(1), "status row", "sentences")
    for m in re.finditer(r'\["[^"]*", "([^"]*)"\]', sentences):
        add(m.group(1), "status row", "sentences")
    src = sorted(os.path.join(REPO, "src", f) for f in os.listdir(os.path.join(REPO, "src")) if f.endswith(".sh"))
    for path in src:
        for fn, line in code_lines(path):
            printf_kinds(fn, line, add)
            for m in re.finditer(r"\bnotify_send ", line):
                words = shell_words(line[m.end():])
                if words and words[0] in ("--s1", "--critical", "--replaces"):
                    words = words[1:]   # its ID is the category too: notify_send keeps $1
                if len(words) >= 2:
                    title = tl_of(words[1])
                    if title is not None:
                        add(title, "card title", "notify_send")
                if len(words) >= 3:
                    body = tl_of(words[2])
                    if body is not None:
                        add(body, "card body", "notify_send")
            for m in re.finditer(r"(?:^|[\s;{(&|])row (?:%s) \S+ \"([^\n]*)" % "|".join(CODE_MARKS), line):
                for t in re.finditer(r"\$\(tl '([^']*)'", m.group(1)):
                    add(t.group(1), "terminal line", "row")
    for e in read_po(CATALOG):
        if e["ctxt"] == "hint":
            add(e["id"], "key bar word", "msgctxt hint")
    dialog = os.path.join(REPO, "component", "dialog", "src")
    for root, _dirs, files in os.walk(dialog):
        for f in files:
            if f.endswith(".rs"):
                for m in re.finditer(r'\bpair\(\s*"([^"]+)"\s*,\s*&\[HintKey', read(os.path.join(root, f))):
                    add(m.group(1).lower(), "key bar word", "pair")
    return out


# --- the term check alone (rule 10), over the text outside the catalog: README.md, the help, template/

SHELL_DOTFILES = (".bashrc", ".bash_profile", ".profile", ".zprofile", ".zshrc", "zshrc", "zprofile")


def readme_lines(text):
    """README.md's prose lines: not a fenced or indented code block, not the Voice part, which quotes the words"""
    out, fence, voice = [], False, False
    for line in text.splitlines():
        if line.startswith("```"):
            fence = not fence
            continue
        if line.startswith("#"):
            voice = line.strip() == "### Voice"
        if fence or voice or not line.strip() or line.startswith(("    ", "\t")):
            continue
        out.append(line.strip())
    return out


def help_lines(text):
    """the help spark-shell prints, as its usage() reads it: line 2 to the one before "# The one interface", the
    "# " taken off"""
    lines = text.splitlines()[1:]
    for i, line in enumerate(lines):
        if line.startswith("# The one interface"):
            lines = lines[:max(i - 1, 0)]
            break
    return [s for s in (re.sub(r"^# ?", "", line).strip() for line in lines) if s]


def template_texts(path, text):
    """what a template file prints to a person, as string literals only: telling prose from code in shell is unsound,
    so a shell file (a #! sh line, or a shell's dotfile) gives the quoted words of its echo and printf calls and of the
    helpers it defines that print their arguments ("$*", "$1", "$@"), $( ) and escapes blanked; a polkit policy gives
    its <message> and <description>, the words of its password prompt"""
    if path.endswith(".policy"):
        return [m.group(1).strip() for m in re.finditer(r"<(?:message|description)>([^<]*)</", text)]
    first = text.split("\n", 1)[0]
    if not (os.path.basename(path) in SHELL_DOTFILES or (first.startswith("#!") and re.search(r"\b(sh|bash|zsh|dash)\b", first))):
        return []
    helpers = set(re.findall(r'(?m)^\s*([A-Za-z_]\w*)\(\)\s*\{[^\n]*\b(?:printf|echo)\b[^\n]*"\$[*1@]"', text))
    call = re.compile(r"(?:^|[\s;{(&|])(?:echo|printf|%s)\s" % "|".join(sorted(helpers) or ["echo"]))
    out = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        for m in call.finditer(line):
            for word in shell_words(line[m.end():]):
                if word[:1] not in "'\"":
                    continue
                lit = re.sub(r"\$\((?:[^()]|\([^()]*\))*\)", " ", word[1:-1])
                lit = re.sub(r"\\(?:[0-7]{1,3}|e)\S*|\\n|\\t", " ", lit).strip()
                if re.search(r"[A-Za-z]{2}", lit):
                    out.append(lit)
    return out


def other_texts():
    """-> {key: text}: README.md's lines, the help's lines, each template literal, under their source's prefix"""
    out = {}
    for line in readme_lines(read(os.path.join(REPO, "README.md"))):
        out[("", "readme:" + line)] = line
    for line in help_lines(read(os.path.join(REPO, "spark-shell"))):
        out[("", "help:" + line)] = line
    for root, _dirs, files in os.walk(os.path.join(REPO, "template")):
        for f in sorted(files):
            path = os.path.join(root, f)
            rel = os.path.relpath(path, REPO)
            try:
                text = read(path)
            except (UnicodeDecodeError, OSError):
                continue
            for lit in template_texts(rel, text):
                out[("", "template:%s:%s" % (rel[len("template/"):], lit))] = lit
    return out


def term_found(texts, never):
    """-> {key: {"10": why}} for texts {key: text}"""
    found = {}
    for key, text in texts.items():
        why = check_text(text, (), set(), never).get("10")
        if why:
            found[key] = {"10": why}
    return found


# --- the run

def english():
    """-> {key: [texts]} and the keys' sources; key = (context, msgid)"""
    texts, where = {}, {}
    for e in read_po(CATALOG):
        key = (e["ctxt"], e["id"])
        texts[key] = [e["id"]] + ([e["plural"]] if e["plural"] else [])
        where[key] = "lang/es.po"
    if os.path.exists(LEAKS):
        for line in read(LEAKS).splitlines():
            if line.startswith("#") or "\t" not in line:
                continue
            path, text = line.split("\t", 1)
            key = ("", text)
            if key not in texts:
                texts[key] = [text]
                where[key] = path
    return texts, where


def findings():
    """-> ({key: {rule: why}}, the keys that exist, (known kinds, no kind))"""
    allow, never = read_allow(), read_never()
    texts, _where = english()
    ids = {k[1] for k in texts}
    kind_of = kinds(ids)
    found = {}
    for key, variants in texts.items():
        ks = sorted(kind_of.get(key[1], ())) if key[1] in kind_of else ()
        for t in variants:
            for rule, why in check_text(t, ks, allow, never).items():
                found.setdefault(key, {}).setdefault(rule, why)
    keys = set(texts)
    for lang, path in TRANSLATIONS.items():
        for e in read_po(path):
            key = (e["ctxt"], e["id"])
            keys.add(key)
            for s in e["strs"]:
                why = check_translation(lang, e["id"] + e["plural"], s)
                if why:
                    found.setdefault(key, {}).setdefault("A:" + lang, why)
    others = other_texts()
    keys |= set(others)
    found.update(term_found(others, never))
    known_kind = sum(1 for k in texts if k[1] in kind_of)
    return found, keys, (known_kind, len(texts) - known_kind)


def rule_order(r):
    head = r.split(":")[0]
    return (0 if head == "A" else int(head), r)


def read_known(path=KNOWN):
    """-> {key: {rule}}"""
    known = {}
    if not os.path.exists(path):
        return known
    for line in read(path).splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        ctxt = parts[2] if len(parts) > 2 else ""
        known[(unescape(ctxt), unescape(parts[1]))] = set(parts[0].split(","))
    return known


def compare(found, keys, known):
    """-> the finding lines: a rule broken and not listed, a listed one that passes now, a listed message gone"""
    out = []
    for key in sorted(set(found) | set(known), key=lambda k: (k[1], k[0])):
        name = '"%s"%s' % (escape(key[1]), " (%s)" % key[0] if key[0] else "")
        have, listed = found.get(key, {}), known.get(key, set())
        if key in known and key not in keys:
            out.append("%s: gone -- delete its line in test/voice.known" % name)
            continue
        for rule in sorted(set(have) - listed, key=rule_order):
            out.append("%s rule %s: %s" % (name, rule, have[rule]))
        for rule in sorted(listed - set(have), key=rule_order):
            out.append("%s rule %s: passes now -- take %s off its line in test/voice.known" % (name, rule, rule))
    return out


def write_known(found, path=KNOWN):
    lines = [
        "# test/voice.known -- the messages that break the voice rule today, a message a line: its rules, a tab, the",
        "# msgid (\\n, \\t and \\\\ escaped), and a tab and its msgctxt when it has one. The list only shrinks: a new",
        "# message passes, and a listed rule that passes now is red until its line loses it. Written by:",
        "#   python3 -I test/voice_check.py --write-known",
    ]
    for key in sorted(found, key=lambda k: (k[1], k[0])):
        rules = ",".join(sorted(found[key], key=rule_order))
        lines.append("%s\t%s%s" % (rules, escape(key[1]), "\t" + escape(key[0]) if key[0] else ""))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def tally(found):
    counts = {}
    for rules in found.values():
        for r in rules:
            counts[r] = counts.get(r, 0) + 1
    return ", ".join("%s: %d" % (r, counts[r]) for r in sorted(counts, key=rule_order))


def main(argv):
    found, keys, (with_kind, without) = findings()
    if "--write-known" in argv:
        write_known(found)
        print("voice_check: %d messages written to test/voice.known (%s)" % (len(found), tally(found)))
        return 0
    known = read_known()
    out = compare(found, keys, known)
    for line in out:
        print(line)
    print("voice_check: %d messages have a known kind and a budget, %d have none" % (with_kind, without))
    if out:
        print("voice_check: %d findings: rewrite the message to the rule (README.md, Voice), or take a passing rule off test/voice.known" % len(out))
        return 1
    print("voice_check: ok (%d listed in test/voice.known)" % len(known))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
