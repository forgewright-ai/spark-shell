#!/usr/bin/env python3
"""voice_check_test.py -- test/voice_check.py's own cases: each rule with a message that passes and one that fails,
every form in test/voice.never, the literals that are no prose, and the baseline (a new offender fails, a listed one
passes, a fixed one still listed fails, a gone one still listed fails).

    python3 -I test/voice_check_test.py
"""
import importlib.util
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("voice_check", os.path.join(REPO, "test", "voice_check.py"))
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)

ALLOW, NEVER = vc.read_allow(), vc.read_never()
failures = []


def rules(text, kinds=()):
    return set(vc.check_text(text, kinds, ALLOW, NEVER))


def case(name, got, want):
    if got != want:
        failures.append("%s: got %r, want %r" % (name, got, want))


# each rule: (rule, a message that passes, one that fails, kinds)
PAIRS = [
    ("A", "loading", "loading\u2026", ()),
    ("2", "turn on Bluetooth", "Turn on Bluetooth", ()),
    ("2", "Turn Bluetooth on?", "Battery at %s percent", ()),
    ("2", "Wi-Fi is off", "The screen did not lock", ()),
    ("2", "Ctrl+Alt+F2 opens a console", "Nothing to do", ()),
    ("3", "could not save the login screen", "could not save system appearance.", ()),
    ("3", "two lines\nand the last", "first line.\nsecond line", ()),
    ("4", "desktop updated", "desktop updated; system unchanged", ()),
    ("5", "no lock screen -- finish setup", "no lock screen -- finish setup -- or run it", ()),
    ("6", "display idle: 0 to 999 minutes, 0 for never", "display idle takes minutes", ()),
    ("7", "rename", "the name of the row is long", ("row name",)),
    ("7", "selects", "selected", ("key bar word",)),
    ("7", "Battery at %s percent", "Battery at %s percent: plug in", ("card title",)),
    ("10", "open the file", "launch the file", ()),
    ("10", "users log in here", "users signed in here", ()),
    ("10", "mpv uses your theme", "mpv wears your theme", ()),
    ("13", "crashed %d times", "crashed %d time(s)", ()),
]
for rule, good, bad, kinds in PAIRS:
    case("rule %s passes %r" % (rule, good), rule in rules(good, kinds), False)
    case("rule %s fails %r" % (rule, bad), rule in rules(bad, kinds), True)

# every form of every never-say term is found, as written, capitalized and with its space as a hyphen
for term, forms, _instead, _pattern in NEVER:
    for form in forms:
        for said in (form, form.capitalize(), form.replace(" ", "-")):
            case("never %r finds %r" % (term, said), "10" in rules("then %s here" % said), True)
# the inflections the miss of the sign-in rename left behind, by name
for said in ("sign in", "sign-in", "signs in", "signed in", "signing in", "sign out", "sign-out", "signed out",
             "signing out", "launch", "launches", "launched", "launching"):
    case("never finds %r" % said, "10" in rules("you %s now" % said), True)
# a whole word only
for said in ("adjust", "hour", "touchpad", "wearable", "split", "panelling"):
    case("no never-say in %r" % said, "10" in rules("the %s" % said), False)

# literals are no prose: a spark-shell command, backticks, a flag, a path, KEY=value
for text in ("not set up -- run spark-shell dialog", "type `launch; go` to start", "use --just-now",
             "the file ~/.config/our/pad.env", "PAD=lit is set"):
    case("literal in %r" % text, rules(text) & {"4", "10"}, set())
case("prose beside a command still counts", rules("run spark-shell panel, we said") & {"10"}, {"10"})
case("a lone name is no word", rules("We"), set())

# the budget counts what a person sees: a placeholder is not counted
case("placeholders are not counted", vc.visible_length("%s at %d%%"), 5)

# translations: their letters, and what their English holds
case("es letters pass", vc.check_translation("es", "turn on?", "\u00bfactivar ma\u00f1ana?"), None)
case("es guillemets fail", vc.check_translation("es", "the name", "el \u00abnombre\u00bb") is not None, True)
case("pt_BR letters pass", vc.check_translation("pt_BR", "action", "a\u00e7\u00e3o"), None)
case("pt_BR inverted mark fails", vc.check_translation("pt_BR", "on?", "\u00bfligar?") is not None, True)
case("the English's own mark passes", vc.check_translation("pt_BR", "none \u00b7 more", "nada \u00b7 mais"), None)

# the baseline
found = {("", "new bad."): {"3": "no final period"}, ("", "Listed bad"): {"2": "lowercase"}}
keys = {("", "new bad."), ("", "Listed bad"), ("", "fixed now")}
known = {("", "Listed bad"): {"2"}, ("", "fixed now"): {"3"}, ("", "gone message"): {"4"}}
out = vc.compare(found, keys, known)
case("a new offender fails", any(line.startswith('"new bad." rule 3:') for line in out), True)
case("a listed offender passes", any(line.startswith('"Listed bad"') for line in out), False)
case("a fixed one still listed fails", any(line.startswith('"fixed now" rule 3: passes now') for line in out), True)
case("a gone one still listed fails", any(line.startswith('"gone message": gone') for line in out), True)
case("a listed one breaking a new rule fails",
     vc.compare({("", "x"): {"2": "a", "3": "b"}}, {("", "x")}, {("", "x"): {"2"}}) == ['"x" rule 3: b'], True)

# the baseline file reads back what it writes
scratch = os.path.join(os.environ.get("TMPDIR", "/tmp"), "voice_check_test.known")
vc.write_known({("hint", "put\tback\n"): {"2": "", "A:es": ""}, ("", "a\\b"): {"10": ""}}, scratch)
case("the baseline round trip", vc.read_known(scratch), {("hint", "put\tback\n"): {"2", "A:es"}, ("", "a\\b"): {"10"}})
os.remove(scratch)

# the term check outside the catalog: each source, a planted hit fails and a listed one passes
README = "intro\n\n```\nlaunch it\n```\n    we said in code\nThe app launches here.\n\n### Voice\n\nNever say launch.\n## Next\n"
HELP = "#!/bin/sh\n# spark-shell -- a desktop\n#   spark-shell on   the desktop, as we sign in\n#   spark-shell panel   a command\n#\n# The one interface\n"
SHELL = "#!/bin/sh\nno() { printf 'x: %s\\n' \"$*\" >&2; exit 1; }\n# a comment we keep\nno \"$1 is signed in now\"\n" \
        "printf '\\033[?25h'\nx=launch\n"
POLICY = "<action><message>Sign in to change it</message><description>Read status</description></action>"
case("readme prose only", vc.readme_lines(README), ["intro", "The app launches here.", "## Next"])
case("help as usage prints it", vc.help_lines(HELP),
     ["spark-shell -- a desktop", "spark-shell on   the desktop, as we sign in", "spark-shell panel   a command"])
case("template shell literals", vc.template_texts("usr/x", SHELL), ["$1 is signed in now"])
case("template policy words", vc.template_texts("a.policy", POLICY), ["Sign in to change it", "Read status"])
case("template data file", vc.template_texts("a.conf", "echo 'we launch'\n"), [])
for source, lines in (("readme", vc.readme_lines(README)), ("help", vc.help_lines(HELP)),
                      ("template:usr/x", vc.template_texts("usr/x", SHELL)),
                      ("template:a.policy", vc.template_texts("a.policy", POLICY))):
    texts = {("", "%s:%s" % (source, t)): t for t in lines}
    hit = vc.term_found(texts, NEVER)
    case("%s: a planted hit is found" % source, len(hit), 1)
    case("%s: a new hit fails" % source, len(vc.compare(hit, set(texts), {})), 1)
    case("%s: a listed hit passes" % source, vc.compare(hit, set(texts), {k: {"10"} for k in hit}), [])

# the tree as it is passes
found, keys, _counts = vc.findings()
case("the tree keeps test/voice.known", vc.compare(found, keys, vc.read_known()), [])

for line in failures:
    print("FAIL " + line)
if failures:
    print("voice_check_test: %d failed" % len(failures))
    sys.exit(1)
print("voice_check_test: ok")
