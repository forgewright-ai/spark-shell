#!/usr/bin/env python3
# tests for lib/terminal.py -- plain asserts, standard library only,
# runnable with Apple's /usr/bin/python3. SPARK_SHELL_NO_APPLY=1 on every
# run of the helper: Terminal.app is never touched, and HOME is a throwaway.

import io
import os
import plistlib
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
HELPER = os.path.join(REPO, "lib", "terminal.py")
sys.path.insert(0, os.path.join(REPO, "lib"))
import terminal as tp  # noqa: E402

TMP = tempfile.mkdtemp(prefix="spark-shell-profile-")
passed = 0


def ok(cond, what):
    global passed
    if not cond:
        sys.stderr.write("FAIL %s\n" % what)
        sys.exit(1)
    passed += 1


def helper(*args, **env_extra):
    env = {"PATH": "/usr/bin:/bin", "HOME": TMP, "XDG_CONFIG_HOME": os.path.join(TMP, "config"),
           "SPARK_SHELL_NO_APPLY": "1", "SPARK_SHELL_ROOT": os.path.join(TMP, "sysroot")}   # a root of its own: never this machine's
    env.update(env_extra)
    p = subprocess.run([sys.executable, HELPER] + list(args), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True, env=env, timeout=60)
    return p.returncode, p.stdout, p.stderr


def rgb(h):
    h = h.lstrip("#")
    return "%.6f %.6f %.6f" % tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


# --- every palette in gallery/theme/ reads whole ---------------------------------
themes = sorted(f for f in os.listdir(os.path.join(REPO, "gallery", "theme")) if f.endswith(".env"))
ok(len(themes) == 16, "16 palettes in gallery/theme/, eight dark and eight light, found %d" % len(themes))
for t in themes:
    path = os.path.join(REPO, "gallery", "theme", t)
    with open(path, encoding="utf-8") as f:
        first = f.readline()
    ok(first.startswith("# ") and "http" in first and "(" in first, "%s: the upstream and licence header" % t)
    ok(tp.read_theme(path) is not None, "%s: 20 THEME_* keys, each #rrggbb" % t)

# --- a profile from a sample theme.env ----------------------------------
sample = os.path.join(TMP, "theme.env")
keys = {"THEME_BG": "#282828", "THEME_FG": "#ebdbb2", "THEME_ACCENT": "#fe8019", "THEME_MUTED": "#928374"}
for i in range(16):
    keys["THEME_ANSI_%d" % i] = "#%02x%02x%02x" % (i * 10, 255 - i * 10, i * 5)
with open(sample, "w", encoding="utf-8") as f:
    f.write("# a sample palette\n")
    f.write("".join("%s=%s\n" % kv for kv in keys.items()))

pal = tp.read_theme(sample)
ok(pal == keys, "read_theme returns the 20 keys")
d = tp.profile_dict("spark-shell", pal, "Monaco", 15)
ok(d["name"] == "spark-shell", "the profile is named spark-shell")
ok("keyMapBoundKeys" not in d, "no key map: key bindings are an app's business")
back = tp.read_back(plistlib.dumps(d, fmt=plistlib.FMT_BINARY))
ok(back["BackgroundColor"] == rgb(keys["THEME_BG"]), "background is THEME_BG")
ok(back["TextColor"] == rgb(keys["THEME_FG"]), "text is THEME_FG")
ok(back["CursorColor"] == rgb(keys["THEME_ACCENT"]), "cursor is THEME_ACCENT")
ok(back["SelectionColor"] == rgb(keys["THEME_ANSI_0"]), "selection is ANSI 0")
for i, name in enumerate(tp.ANSI_NAMES):
    ok(back["ANSI%sColor" % name] == rgb(keys["THEME_ANSI_%d" % i]), "ANSI%sColor is slot %d" % (name, i))
ok(back["Font"] == "Monaco 15.0", "the font is Monaco at 15 points, got %s" % back.get("Font"))

# a palette with a key missing, or a word where hex belongs, is refused
bad = os.path.join(TMP, "bad.env")
with open(bad, "w", encoding="utf-8") as f:
    f.write("THEME_BG=#282828\nTHEME_FG=white\n")
ok(tp.read_theme(bad) is None, "an incomplete palette is None")
ok(tp.read_theme(os.path.join(TMP, "missing.env")) is None, "a missing file is None")

# --- apply under SPARK_SHELL_NO_APPLY=1: builds and prints, Terminal untouched
rc, out, err = helper("apply", sample, "Monaco", "15", SPARK_SHELL_MAC_FONTS="Monaco:Menlo-Regular")
ok(rc == 0, "apply exits 0 (stderr: %s)" % err.strip())
ok(len(out.splitlines()) == 1 and "would" in out and "Monaco" in out and "#282828" in out,
   "apply prints one would line: %r" % out)
ok(err == "", "apply is quiet on stderr")
ok(not os.path.exists(os.path.join(TMP, "config", "spark-shell")), "apply wrote nothing under the config dir")

rc, out, err = helper("apply", sample, "NoSuchFace-Regular", "13", SPARK_SHELL_MAC_FONTS="Monaco")
ok(rc == 1 and out == "" and len(err.splitlines()) == 1 and "NoSuchFace-Regular" in err,
   "a face not installed: exit 1, one line on stderr (%d %r %r)" % (rc, out, err))

rc, out, err = helper("apply", os.path.join(TMP, "missing.env"), "Monaco", "13", SPARK_SHELL_MAC_FONTS="Monaco")
ok(rc == 1 and out == "" and len(err.splitlines()) == 1, "an unreadable theme.env: exit 1, one line on stderr")

rc, out, err = helper("apply", sample, "Monaco", "big", SPARK_SHELL_MAC_FONTS="Monaco")
ok(rc == 1 and len(err.splitlines()) == 1, "a size that is not points: exit 1, one line")

rc, out, err = helper("apply", sample)
ok(rc == 2 and "usage" in err, "apply without FACE SIZE: the usage, exit 2")

# --- remove under SPARK_SHELL_NO_APPLY=1 --------------------------------
rc, out, err = helper("remove")
ok(rc == 0 and len(out.splitlines()) == 1 and "would" in out and "Basic" in out,
   "remove prints one would line: %r" % out)
ok(not os.path.exists(os.path.join(TMP, "config", "spark-shell")), "remove wrote nothing under the config dir")

# --- fonts and has-font -------------------------------------------------
rc, out, err = helper("fonts", SPARK_SHELL_MAC_FONTS="Monaco:FiraCode-Regular:NotMono")
ok(rc == 0 and out.split() == ["Monaco", "FiraCode-Regular"], "fonts lists the installed MAC_MONO faces in order: %r" % out)
rc, out, err = helper("has-font", "Monaco", SPARK_SHELL_MAC_FONTS="Monaco")
ok(rc == 0, "has-font Monaco: exit 0")
rc, out, err = helper("has-font", "Hack-Regular", SPARK_SHELL_MAC_FONTS="Monaco")
ok(rc == 1, "has-font Hack-Regular, not installed: exit 1")

# the real lookups run (Spotlight on a Mac), whatever they find
rc, out, err = helper("fonts")
ok(rc == 0, "fonts runs without the seam")
if sys.platform == "darwin":
    ok("Menlo-Regular" in out.split(), "every Mac ships Menlo-Regular")
    rc, out, err = helper("has-font", "Menlo-Regular")
    ok(rc == 0, "has-font Menlo-Regular: exit 0 on a Mac")
rc, out, err = helper("has-font", "NoSuchFace-Regular")
ok(rc in (0, 1), "has-font runs without the seam")
if sys.platform == "darwin":
    # a face just put in ~/Library/Fonts counts before Spotlight has it (spark-shell on, Monaspace Neon)
    os.makedirs(os.path.join(TMP, "Library", "Fonts"), exist_ok=True)
    open(os.path.join(TMP, "Library", "Fonts", "SparkTestMono-Regular.otf"), "wb").close()
    rc, out, err = helper("has-font", "SparkTestMono-Regular")
    ok(rc == 0, "has-font: a file of the face's name in ~/Library/Fonts is installed")

rc, out, err = helper("has-profile")
ok(rc in (0, 1) and out == "", "has-profile runs, exit 0 or 1, nothing printed (%d %r)" % (rc, out))

# --- our names: exact, never a prefix -----------------------------------
# in process, with the preferences faked: Terminal.app is never touched
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "names")
os.makedirs(os.path.join(TMP, "names", "spark", "themes"))
open(os.path.join(TMP, "names", "spark", "themes", "yours.env"), "w").close()
names = tp.our_names()
for k in ("spark-shell", "spark-shell 1", "spark-nord", "spark-gruvbox-dark 2", "spark-yours"):
    ok(tp._ours(k, names), "%s is ours" % k)
for k in ("sparkle", "spark", "spark-mine", "spark-shell-old", "spark-nord x", "Basic"):
    ok(not tp._ours(k, names), "%s is not ours" % k)
seen = {}
tp._terminal_prefs = lambda path: {"Window Settings": {"spark-shell": {}, "spark-nord 1": {}, "sparkle": {}, "Basic": {}},
                                   "Default Window Settings": "spark-shell", "Startup Window Settings": "sparkle"}
tp._import_prefs = lambda prefs, path: seen.update(prefs) or True
gone, written = tp.remove_profiles()
ok(written and gone == ["spark-nord 1", "spark-shell"], "remove_profiles takes ours: %r" % gone)
ok(sorted(seen["Window Settings"]) == ["Basic", "sparkle"], "sparkle and Basic stay: %r" % seen["Window Settings"])
ok(seen["Default Window Settings"] == "Basic" and seen["Startup Window Settings"] == "sparkle",
   "the default falls back to Basic, a startup of yours stays")
tp._import_prefs = lambda prefs, path: False
saved = (tp.IS_MAC, os.environ.pop("SPARK_SHELL_NO_APPLY", None))
tp.IS_MAC = True
# a Mac, no SPARK_SHELL_NO_APPLY, HOME a scratch folder: Terminal.app's preferences are the account's whatever HOME says,
# so nothing is written, and the line says why (2026-12-17: a run in a builder's scratch home wrote the owner's profile)
real_home = tp.in_own_home
tp.in_own_home = lambda: False
wrote = []
was_import = tp._import_prefs
tp._import_prefs = lambda prefs, path: wrote.append(path) or True
out = io.StringIO()
sys.stdout, keep = out, sys.stdout
rc = tp.cmd_remove()
sys.stdout = keep
ok(rc == 0 and not wrote and "is not this account's home, so Terminal.app was not touched" in out.getvalue(),
   "a Mac run in another home writes nothing and says why: %r" % out.getvalue())
tp._import_prefs = was_import
tp.in_own_home = lambda: True   # the account's own home: the write below is tried
sys.stderr, said = io.StringIO(), sys.stderr
rc = tp.cmd_remove()
sys.stderr, said = said, sys.stderr.getvalue()
ok(rc == 1 and "could not write" in said, "remove exits 1, and says so, when the preferences could not be written")
tp.IS_MAC = saved[0]
tp.in_own_home = real_home
if saved[1] is not None:
    os.environ["SPARK_SHELL_NO_APPLY"] = saved[1]

rc, out, err = helper("nonsense")
ok(rc == 2 and "usage" in err, "an unknown verb: the usage, exit 2")

print("terminal_test: %d passed" % passed)
