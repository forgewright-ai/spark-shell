#!/usr/bin/env python3
# tests for lib/layouts.py -- plain asserts, standard library only: the layout pick's values from a made xkb list and
# a made catalog of its names in Portuguese.

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LAYOUTS = os.path.join(REPO, "lib", "layouts.py")
sys.path.insert(0, os.path.join(REPO, "lib"))
import layouts  # noqa: E402

passed = 0


def ok(cond, what):
    global passed
    if not cond:
        sys.stderr.write("FAIL %s\n" % what)
        sys.exit(1)
    passed += 1


def mo(path, pairs):
    """A gettext catalog holding pairs, as msgfmt writes one, its header saying UTF-8."""
    pairs = dict(pairs, **{"": "Content-Type: text/plain; charset=UTF-8\n"})
    keys = sorted(pairs)
    ids = b"".join(k.encode() + b"\0" for k in keys)
    strs = b"".join(pairs[k].encode() + b"\0" for k in keys)
    n = len(keys)
    start = 7 * 4 + 16 * n
    oi, ti, at = [], [], 0
    for k in keys:
        oi += [len(k.encode()), start + at]
        at += len(k.encode()) + 1
    at = 0
    for k in keys:
        ti += [len(pairs[k].encode()), start + len(ids) + at]
        at += len(pairs[k].encode()) + 1
    head = struct.pack("Iiiiiii", 0x950412DE, 0, n, 7 * 4, 7 * 4 + 8 * n, 0, 0)
    with open(path, "wb") as f:
        f.write(head + struct.pack("%di" % (2 * n), *oi) + struct.pack("%di" % (2 * n), *ti) + ids + strs)


root = tempfile.mkdtemp()
try:
    lst = os.path.join(root, "evdev.lst")
    with open(lst, "w") as f:
        f.write("! model\n  pc105           Generic 105-key PC\n\n! layout\n  us              English (US)\n  br              Portuguese (Brazil)\n"
                "  ara             Arabic\n  de              German\n  custom          A user-defined custom Layout\n\n"
                "! variant\n  intl            us: English (US, intl., with dead keys)\n  T3              de: German (T3)\n\n! option\n  grp:x  y\n")
    loc = os.path.join(root, "locale", "pt_BR", "LC_MESSAGES")
    os.makedirs(loc)
    mo(os.path.join(loc, "xkeyboard-config.mo"), {"English (US)": "Inglês (EUA)", "Portuguese (Brazil)": "Português (Brasil)", "Arabic": "Árabe", "German": "Alemão"})
    locale = os.path.join(root, "locale")

    got = layouts.values(lst, "pt_BR", locale, "us br", "br")
    shown = [v["shown"] for v in got["values"]]
    ok(shown == ["inglês (EUA)", "português (Brasil)", "alemão", "árabe", "english (US, intl., with dead keys)"],
       "chosen first, then by name with accents set aside, the first letter lowercase: %s" % shown)
    ok(got["values"][got["at"]]["sent"] == "br", "the one in use is the pick's at")
    ok(all(v["columns"] == [v["sent"]] for v in got["values"]), "the xkb name beside each")
    ok(got["values"][0]["more"] == [{"name": "keyboard_remove", "arguments": {"layout": "us"}, "said": "remove"}], "a chosen one is removed from the list")
    ok(got["values"][2]["group"] == "" and got["values"][1]["group"] is None, "the rest stand apart from the chosen")
    sent = [v["sent"] for v in got["values"]]
    ok("custom" not in sent and "de+T3" not in sent and "us+intl" in sent, "custom and a variant the config cannot hold are left out: %s" % sent)

    one = layouts.values(lst, "en", locale, "us", "us")
    ok(one["values"][0]["more"] == [] and one["values"][0]["shown"] == "english (US)", "the only layout cannot be removed; English as xkb says it")
    ok(layouts.values(os.path.join(root, "none"), "en", locale, "us", "us")["values"] == [{"shown": "us", "sent": "us", "columns": ["us"], "group": None, "more": []}],
       "no list: the chosen ones by their xkb names")

    out = subprocess.run([sys.executable, "-I", LAYOUTS, lst, "es", locale, "us", "us"], capture_output=True, text=True, check=True).stdout
    ok(len(json.loads(out)["values"]) == 5, "from the command line, English where the language has no catalog")
finally:
    shutil.rmtree(root)

print("layouts_test: %d ok" % passed)
