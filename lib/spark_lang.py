"""The person's words in Python: lang/CODE.po read once, English the key (a message with no entry says itself).

The language is SPARK_UI_LANG (what spark-shell chose and exported), then SPARK_LANG, then the first of LC_ALL,
LC_MESSAGES, LANGUAGE and LANG that names one. The catalog is found in SPARK_LANG_DIR, else lang/ beside this
folder. No gettext and no system locale: the reader takes the subset spark-shell writes (msgid, msgid_plural,
msgstr, msgstr[N], msgctxt (the key CONTEXT|MESSAGE), continued quoted lines, the escapes \\ \" \\n \\t).

    from spark_lang import tr, trn
    raise Refused(tr("the selected volume changed or disappeared; refresh the devices"))
    trn(3, "%s file", "%s files")
"""
import os
import re

_ESC = {"n": "\n", "t": "\t"}


def _unquote(text):
    text = text.strip()
    if text.startswith('"'):
        text = text[1:]
    if text.endswith('"'):
        text = text[:-1]
    return re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), m.group(1)), text)


def parse(text):
    """The .po text as ({msgid: [forms]}, plural rule words)."""
    forms, rule = {}, ""
    entry = {"id": "", "ctx": None, "strs": [], "started": False, "plural": False}
    cur, idx = "", 0

    def flush():
        nonlocal rule
        if entry["started"] and entry["ctx"] is not None:
            entry["id"] = entry["ctx"] + "|" + entry["id"]   # a context: the key is CONTEXT|MESSAGE, as trc asks
        if entry["started"]:
            if entry["id"] == "" and entry["ctx"] is None:
                for line in (entry["strs"][0] if entry["strs"] else "").splitlines():
                    if line.startswith("Plural-Forms:") and "plural=" in line:
                        rule = line.split("plural=", 1)[1].split(";")[0].strip()
            elif entry["strs"] and all(entry["strs"]) and (entry["plural"] or len(entry["strs"]) == 1):
                forms[entry["id"]] = list(entry["strs"])
        entry.update({"id": "", "ctx": None, "strs": [], "started": False, "plural": False})

    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("#"):
            continue
        if not line.strip():
            flush()
        elif line.startswith("msgid_plural "):
            entry["plural"], cur = True, "p"
        elif line.startswith("msgctxt "):
            flush()
            entry["ctx"], cur = _unquote(line[8:]), "c"
        elif line.startswith("msgid "):
            if entry["ctx"] is None:
                flush()
            entry["started"], cur, entry["id"] = True, "i", _unquote(line[6:])
        elif line.startswith("msgstr["):
            close = line.index("] ")
            idx = int(line[7:close])
            entry["strs"].extend([""] * (idx + 1 - len(entry["strs"])))
            entry["strs"][idx] = _unquote(line[close + 2:])
            cur = "s"
        elif line.startswith("msgstr "):
            idx, entry["strs"], cur = 0, [_unquote(line[7:])], "s"
        elif line.startswith('"'):
            if cur == "c":
                entry["ctx"] += _unquote(line)
            elif cur == "i":
                entry["id"] += _unquote(line)
            elif cur == "s" and idx < len(entry["strs"]):
                entry["strs"][idx] += _unquote(line)
    flush()
    return forms, rule


def code():
    for key in ("SPARK_UI_LANG", "SPARK_LANG"):
        if os.environ.get(key):
            return os.environ[key]
    for key in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        for word in os.environ.get(key, "").split(":"):
            word = re.split(r"[.@]", word)[0]
            if re.fullmatch(r"[a-z]{2}_[A-Z]{2}", word) and os.path.isfile(os.path.join(_folder(), word + ".po")):
                return word   # a region with its own catalog (pt_BR); else the bare language (es_MX is es)
            word = word.split("_")[0]
            if word and word not in ("C", "POSIX"):
                return word
    return "en"


SESSION_NAMES = ("LANGUAGE", "LC_MESSAGES")
_SESSION_VALUE = re.compile(r"[A-Za-z0-9_.:@-]+")


def session_env(environ=None):
    """The session's language put in ENVIRON (os.environ by default) for a program started now: the lines of
    $XDG_RUNTIME_DIR/spark-shell.env, which spark-shell writes as the session starts and at a language change
    (src/lang.sh, lang_session): NAME=VALUE, or -NAME for one the system has not set. Only LANGUAGE and LC_MESSAGES are
    taken; nothing changes where there is no file. -> the names changed."""
    environ = os.environ if environ is None else environ
    runtime = environ.get("XDG_RUNTIME_DIR") or ""
    if not os.path.isabs(runtime):
        return []
    try:
        with open(os.path.join(runtime, "spark-shell.env"), encoding="utf-8") as handle:
            lines = handle.read(4096).splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    changed = []
    for line in lines:
        name, sep, value = line.partition("=")
        if line.startswith("-") and line[1:] in SESSION_NAMES:
            if environ.pop(line[1:], None) is not None:
                changed.append(line[1:])
        elif sep and name in SESSION_NAMES and _SESSION_VALUE.fullmatch(value):
            if environ.get(name) != value:
                environ[name] = value
                changed.append(name)
    return changed


def code_ok(lang):
    """A code a catalog can have: a language (es) or a language and its region (pt_BR)."""
    return re.fullmatch(r"[a-z]{2}(_[A-Z]{2})?", lang) is not None


def _folder():
    return os.environ.get("SPARK_LANG_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lang")


_loaded = None


def _catalog():
    global _loaded
    if _loaded is None:
        _loaded = ({}, "")
        lang = code()
        # a root process (the installed network and firewall helpers) speaks English: it reads no catalog a caller's
        # environment could name
        if code_ok(lang) and lang != "en" and not (hasattr(os, "geteuid") and os.geteuid() == 0):
            try:
                with open(os.path.join(_folder(), lang + ".po"), encoding="utf-8") as handle:
                    forms, rule = parse(handle.read())
                if plural_rule(rule):
                    _loaded = (forms, rule)
            except OSError:
                pass
    return _loaded


# The plural rules a catalog may name, the same three in every reader (po2sh.awk, lang.rs): the rule's words without
# spaces or tabs and without one pair of parentheses around them. No rule is n != 1; any other rule leaves the catalog
# unread, so the words stay English.
PLURAL_RULES = {"n!=1": lambda n: int(n != 1), "n>1": lambda n: int(n > 1), "0": lambda n: 0}


def plural_rule(rule):
    """The rule's key in PLURAL_RULES, or None for a rule no reader knows."""
    flat = re.sub(r"[ \t]", "", rule)
    flat = flat[1:-1] if flat[:1] == "(" and flat[-1:] == ")" else flat
    flat = flat or "n!=1"
    return flat if flat in PLURAL_RULES else None


def _index(rule, n):
    return PLURAL_RULES[plural_rule(rule) or "n!=1"](n)


def tr(message):
    """The message in the person's language, or itself."""
    forms, _ = _catalog()
    found = forms.get(message)
    return found[0] if found else message


def trn(n, one, many):
    """A counted message: ONE has %s for the count, MANY is the English plural."""
    forms, rule = _catalog()
    found = forms.get(one)
    if found:
        text = found[min(_index(rule, n), len(found) - 1)]
    else:
        text = one if n == 1 else many
    return text.replace("%s", str(n), 1)
