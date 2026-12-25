#!/usr/bin/env python3
"""The keyboard layouts this machine has, as the input page's layout pick lists them.

  layouts.py LIST LANG LOCALEDIR CHOSEN ACTIVE -> the pick's values as JSON: the layouts you chose first, the one in
                                                 use among them, then every other layout and variant xkb lists, by name

LIST is xkb's rules list (evdev.lst); LANG the page's language (es, pt_BR); LOCALEDIR where the system keeps the
translations of xkb's names (xkeyboard-config.mo); CHOSEN the layouts you chose, a space between, a variant after a
plus (us us+intl); ACTIVE the one in use. A name is the system's own, its first letter lowercase as the page writes
names; the xkb name stands beside it, as the config and the shell say it. "custom", a layout of nobody's, is left out,
and so is a variant whose name the config cannot hold.
"""
import gettext
import json
import re
import sys
import unicodedata

LEFT_OUT = {"custom"}
# the words the config takes (config.sh KB_RE): a variant xkb spells otherwise (de+T3) cannot be chosen, so it is not
# listed
WORD = re.compile(r"^[a-z]{2,10}(\+[a-z0-9_-]{1,24})?$")


def read_list(path):
    """xkb's layouts and variants the config can hold: [(word, name)], a variant's word layout+variant (us+intl)."""
    out = []
    part = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("!"):
                    part = line[1:].strip()
                    continue
                words = line.split(None, 1)
                if len(words) < 2:
                    continue
                if part == "layout":
                    if words[0] not in LEFT_OUT:
                        out.append((words[0], words[1].strip()))
                elif part == "variant":
                    layout, _, name = words[1].partition(":")
                    if name and layout.strip() not in LEFT_OUT:
                        out.append((layout.strip() + "+" + words[0], name.strip()))
    except OSError:
        return []
    return [(w, n) for w, n in out if WORD.match(w)]


def translator(lang, localedir):
    """xkb's names in the language, from the system's own catalogs; English where it has none."""
    langs = [lang] + ([lang.split("_")[0]] if "_" in lang else [])
    for domain in ("xkeyboard-config-2", "xkeyboard-config"):
        try:
            return gettext.translation(domain, localedir or None, languages=langs).gettext
        except (OSError, ValueError):
            continue
    return lambda s: s


def lower_first(name):
    """English (US) -> english (US): lowercase but a country's name, as the language list writes names."""
    return name[:1].lower() + name[1:]


def sort_key(name):
    """árabe among the a's: letters compared without their accents, then case."""
    flat = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
    return (flat.casefold(), name)


def values(path, lang, localedir, chosen, active):
    say = translator(lang, localedir) if lang and lang != "en" else (lambda s: s)
    names = {word: lower_first(say(name)) for word, name in read_list(path)}
    mine = [w for w in chosen.split() if w]
    out = []
    for w in mine:
        out.append({"shown": names.get(w, w), "sent": w, "columns": [w], "group": None,
                    "more": [{"name": "keyboard_remove", "arguments": {"layout": w}, "said": "remove"}] if len(mine) > 1 else []})
    rest = sorted(((n, w) for w, n in names.items() if w not in mine), key=lambda nw: sort_key(nw[0]))
    for name, w in rest:
        out.append({"shown": name, "sent": w, "columns": [w], "group": "" if mine else None})
    at = mine.index(active) if active in mine else 0
    return {"values": out, "at": at}


def main(argv):
    if len(argv) != 5:
        sys.stderr.write("usage: layouts.py LIST LANG LOCALEDIR CHOSEN ACTIVE\n")
        return 64
    print(json.dumps(values(*argv), ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
