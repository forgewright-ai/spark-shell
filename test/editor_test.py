#!/usr/bin/env python3
"""The editor: mousepad's look (lib/mousepad_look.py) -- the style scheme from a palette, the desktop entry in the
language, the settings set and handed back -- and what spark-shell wrote for micro before, handed back
(lib/micro_hand_back.py). No mousepad and no gsettings run: a dict stands in for the settings."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import micro_hand_back as micro  # noqa: E402
import mousepad_look as look  # noqa: E402

ANSI = ["#%02x%02x%02x" % (i * 15, 255 - i * 15, 128) for i in range(16)]
SYSTEM = """[Desktop Entry]
Name=Mousepad
Name[pt_BR]=Mousepad
Exec=mousepad %U
Icon=org.xfce.mousepad
DBusActivatable=false
MimeType=text/plain;

[Desktop Action window]
Name=New Window
Exec=mousepad --opening-mode=window
"""


class Store:
    """gsettings as a dict: a missing schema answers None; a key set, by the person or by spark-shell, is chosen, as
    Gio's user value says. refuse: the keys whose set fails; through: the keys whose set lands and still fails
    (a timeout after the write)."""

    def __init__(self, values, chosen=(), refuse=(), through=()):
        self.values, self.user = dict(values), set(chosen)
        self.refuse, self.through = set(refuse), set(through)

    def get(self, schema, key):
        return self.values.get((schema, key))

    def set(self, schema, key, value):
        if (schema, key) not in self.values or key in self.refuse:
            return False
        self.values[(schema, key)] = value
        self.user.add((schema, key))
        return key not in self.through

    def chosen(self, schema, key):
        return (schema, key) in self.user if (schema, key) in self.values else None

    def person(self, schema, key, value):
        self.values[(schema, key)] = value
        self.user.add((schema, key))


def fresh():
    return Store({(look.VIEW, "color-scheme"): "'none'", (look.VIEW, "word-wrap"): "false",
                  (look.GSPELL, "default-language"): "'en_US'", (look.PLUGINS, "enabled-plugins"): "@as []"})


class Scheme(unittest.TestCase):
    def test_the_palette_is_a_style_scheme_of_its_own_colors(self):
        text = look.scheme("#101418", "#e0e4e8", "#88c0d0", "#5c6370", ANSI)
        self.assertIn("rendered by spark-shell", text)
        root = ET.fromstring(text.split("\n", 1)[1])
        self.assertEqual((root.tag, root.get("id")), ("style-scheme", "spark-shell"))
        styles = {s.get("name"): s.attrib for s in root.iter("style")}
        self.assertEqual(styles["text"]["foreground"], "#e0e4e8")
        self.assertEqual(styles["text"]["background"], "#101418")
        self.assertEqual(styles["selection"]["background"], "#88c0d0")
        self.assertEqual(styles["def:string"]["foreground"], ANSI[2])
        self.assertEqual(styles["def:comment"]["foreground"], ANSI[8])
        used = set(re.findall(r"#[0-9a-f]{6}", text))
        given = {"#101418", "#e0e4e8", "#88c0d0", "#5c6370", *ANSI}
        mixed = {look.mix("#101418", "#e0e4e8", 0.06), look.mix("#101418", "#e0e4e8", 0.2)}
        self.assertLessEqual(used, given | mixed, "no color the palette does not give")

    def test_a_color_that_is_not_hex_is_refused(self):
        for bad in ("red", "#12345", "#1234567", "'/><x", ""):
            with self.assertRaises(ValueError):
                look.scheme(bad, "#e0e4e8", "#88c0d0", "#5c6370", ANSI)
        with self.assertRaises(ValueError):
            look.scheme("#101418", "#e0e4e8", "#88c0d0", "#5c6370", ANSI[:15])

    def test_the_command_line_takes_the_sixteen_with_a_comma_after_each(self):
        done = subprocess.run([sys.executable, "-I", str(REPO / "lib/mousepad_look.py"), "scheme", "--bg=#101418",
                               "--fg=#e0e4e8", "--accent=#88c0d0", "--muted=#5c6370", "--ansi=" + "".join(c + "," for c in ANSI)],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('id="spark-shell"', done.stdout)


class Entry(unittest.TestCase):
    def test_language_and_dark_start_each_exec(self):
        text = look.entry(SYSTEM, "pt_BR", True)
        self.assertTrue(text.startswith("# rendered by spark-shell"))
        self.assertIn("Exec=env LANGUAGE=pt_BR GTK_THEME=Adwaita:dark mousepad %U", text)
        self.assertIn("Exec=env LANGUAGE=pt_BR GTK_THEME=Adwaita:dark mousepad --opening-mode=window", text)
        self.assertNotIn("DBusActivatable", text)
        self.assertIn("Name[pt_BR]=Mousepad", text)

    def test_rendered_again_the_words_are_not_doubled_and_the_systems_own_stay(self):
        once = look.entry(SYSTEM.replace("Exec=mousepad %U", "Exec=env FOO=1 mousepad %U"), "es", True)
        twice = look.entry(once, "en", False)
        self.assertIn("Exec=env FOO=1 LANGUAGE=en mousepad %U", twice)
        self.assertEqual(twice.count("# rendered by spark-shell"), 1)

    def test_nothing_asked_is_no_entry_and_a_bad_language_is_refused(self):
        self.assertIsNone(look.entry(SYSTEM, "", False))
        self.assertIn("Exec=env GTK_THEME=Adwaita:dark mousepad %U", look.entry(SYSTEM, "", True))
        with self.assertRaises(ValueError):
            look.entry(SYSTEM, "pt_BR; rm -rf ~", False)


class Settings(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.record = Path(self.temp.name) / "state" / "mousepad.gsettings"

    def test_on_sets_the_scheme_wrap_spelling_and_the_plugin_and_off_puts_each_back(self):
        store = fresh()
        said = look.settings("on", self.record, "pt_BR", store)
        self.assertEqual(len(said), 4)
        self.assertEqual(store.get(look.VIEW, "color-scheme"), "'spark-shell'")
        self.assertEqual(store.get(look.VIEW, "word-wrap"), "true")
        self.assertEqual(store.get(look.GSPELL, "default-language"), "'pt_BR'")
        self.assertEqual(store.get(look.PLUGINS, "enabled-plugins"), "['mousepad-plugin-gspell']")
        self.assertEqual(look.settings("on", self.record, "pt_BR", store), [], "again: nothing to do")
        look.settings("off", self.record, "pt_BR", store)
        self.assertEqual(store.values, fresh().values)
        self.assertFalse(self.record.exists())

    def test_the_desktops_font_and_off_puts_mousepads_back(self):
        store = fresh()
        store.values[(look.VIEW, "use-default-monospace-font")] = "true"
        store.values[(look.VIEW, "font-name")] = "'Monospace 10'"
        before = dict(store.values)
        look.settings("on", self.record, "en", store, "Monaspace Neon:size=13")
        self.assertEqual(store.get(look.VIEW, "font-name"), "'Monaspace Neon 13'")
        self.assertEqual(store.get(look.VIEW, "use-default-monospace-font"), "false")
        look.settings("on", self.record, "en", store, "DejaVu Sans Mono")
        self.assertEqual(store.get(look.VIEW, "font-name"), "'DejaVu Sans Mono 11'", "a new font follows; no size is 11")
        look.settings("off", self.record, "en", store)
        self.assertEqual(store.values, before)
        for bad in ("Mono'; x", ":size=9", ""):
            self.assertIsNone(look.pango_font(bad) if bad else None)

    def test_a_language_change_moves_spelling_and_keeps_the_value_from_before(self):
        store = fresh()
        look.settings("on", self.record, "en", store)
        look.settings("on", self.record, "es", store)
        self.assertEqual(store.get(look.GSPELL, "default-language"), "'es_ES'")
        look.settings("off", self.record, "es", store)
        self.assertEqual(store.get(look.GSPELL, "default-language"), "'en_US'")

    def test_a_setting_changed_by_the_person_is_theirs(self):
        store = fresh()
        look.settings("on", self.record, "en", store)
        store.person(look.VIEW, "color-scheme", "'oblivion'")
        store.person(look.PLUGINS, "enabled-plugins", "['other']")
        look.settings("on", self.record, "en", store)
        self.assertEqual(store.get(look.VIEW, "color-scheme"), "'oblivion'", "on leaves it")
        look.settings("off", self.record, "en", store)
        self.assertEqual(store.get(look.VIEW, "color-scheme"), "'oblivion'", "off leaves it")
        self.assertEqual(store.get(look.VIEW, "word-wrap"), "false")
        self.assertEqual(store.get(look.PLUGINS, "enabled-plugins"), "['other']")

    def test_a_persons_own_scheme_and_font_stay_through_on_a_theme_change_and_an_update(self):
        store = fresh()
        for key, value in (("use-default-monospace-font", "true"), ("font-name", "'Monospace 10'")):
            store.values[(look.VIEW, key)] = value
        store.person(look.VIEW, "color-scheme", "'kate'")
        store.person(look.VIEW, "font-name", "'Iosevka 12'")
        store.person(look.VIEW, "word-wrap", "false")   # the default's own value, chosen: still theirs
        mine = dict(store.values)
        for _ in range(3):   # on, then on again at a theme change, then on after an update
            said = look.settings("on", self.record, "en", store, "Monaspace Neon:size=11")
            self.assertFalse({name for name, _ in said} & {look.VIEW + " color-scheme", look.VIEW + " font-name",
                                                           look.VIEW + " word-wrap", look.VIEW + " use-default-monospace-font"}, said)
        for key in ("color-scheme", "font-name", "word-wrap", "use-default-monospace-font"):
            self.assertEqual(store.get(look.VIEW, key), mine[(look.VIEW, key)], key)
        look.settings("off", self.record, "en", store)
        self.assertEqual(store.get(look.VIEW, "color-scheme"), "'kate'")

    def test_not_known_whether_the_person_set_it_is_left_alone(self):
        class Blind(Store):
            def chosen(self, schema, key):
                return None
        store = Blind(fresh().values)
        self.assertEqual(look.settings("on", self.record, "en", store), [])
        self.assertEqual(store.values, fresh().values)

    def test_each_prior_value_is_kept_before_its_set_and_a_timeout_keeps_it(self):
        store = fresh()
        store.through = {"word-wrap"}   # written, then the call timed out
        store.refuse = {"default-language"}
        look.settings("on", self.record, "pt_BR", store)
        kept = json.loads(self.record.read_text())
        self.assertEqual(kept[look.VIEW + " word-wrap"], {"prior": "false", "wanted": "true"})
        self.assertEqual(kept[look.VIEW + " color-scheme"]["prior"], "'none'")
        store.through, store.refuse = set(), set()
        look.settings("off", self.record, "pt_BR", store)
        self.assertEqual(store.get(look.VIEW, "word-wrap"), "false", "the set that timed out goes back too")
        self.assertEqual(store.get(look.VIEW, "color-scheme"), "'none'")
        self.assertFalse(self.record.exists())

    def test_off_keeps_in_the_record_what_gsettings_refused(self):
        store = fresh()
        look.settings("on", self.record, "en", store)
        store.refuse = {"color-scheme"}
        said = look.settings("off", self.record, "en", store)
        self.assertNotIn(look.VIEW + " color-scheme", {n for n, _ in said})
        self.assertEqual(list(json.loads(self.record.read_text())), [look.VIEW + " color-scheme"])
        store.refuse = set()
        look.settings("off", self.record, "en", store)
        self.assertEqual(store.get(look.VIEW, "color-scheme"), "'none'")
        self.assertFalse(self.record.exists())

    def test_a_trailing_new_line_is_refused(self):
        with self.assertRaises(ValueError):
            look.scheme("#101418\n", "#e0e4e8", "#88c0d0", "#5c6370", ANSI)
        with self.assertRaises(ValueError):
            look.entry(SYSTEM, "pt_BR\n", False)
        self.assertIsNone(look.pango_font("Mono\n:size=9"))

    def test_dry_says_and_changes_nothing_and_no_schema_is_no_change(self):
        store = fresh()
        self.assertEqual(len(look.settings("dry", self.record, "en", store)), 3)   # en_US is the default already
        self.assertEqual(store.values, fresh().values)
        self.assertFalse(self.record.exists())
        self.assertEqual(look.settings("on", self.record, "en", Store({})), [])

    def test_the_running_check_reads_the_process_names(self):
        proc = Path(self.temp.name) / "proc"
        (proc / "12").mkdir(parents=True)
        (proc / "12" / "comm").write_text("foot\n")
        self.assertFalse(look.running(proc))
        (proc / "40").mkdir()
        (proc / "40" / "comm").write_text("mousepad\n")
        self.assertTrue(look.running(proc))


class Micro(unittest.TestCase):
    """An install from before v0.236, with micro set up as on set it up then."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        top = Path(os.path.realpath(self.temp.name))
        self.home, self.state = top / "home", top / "state"
        self.micro = self.home / ".config" / "micro"
        self.settings = self.micro / "settings.json"
        self.plugin = self.micro / "plug" / "sparknotes" / "sparknotes.lua"
        self.spell = self.micro / "plug" / "aspell"
        self.plugin.parent.mkdir(parents=True)
        self.spell.mkdir(parents=True)
        self.state.mkdir()
        self.plugin.write_text("-- sparknotes\n")
        (self.spell / "aspell.lua").write_text("-- aspell\n")
        (self.spell / "LICENSE").write_text("MIT\n")
        (self.state / "micro.aspell").write_text(json.dumps(micro.spell_manifest(self.spell)))
        prose = {"softwrap": True, "wordwrap": True, "ruler": False, "savecursor": True, "saveundo": True,
                 "diffgutter": False, "colorcolumn": 0}
        self.prose = prose
        added = {kind: {"new": True, "keys": list(prose)} for kind in micro.TYPES}
        (self.state / "micro.notes").write_text(json.dumps({"added": added, "plugin": micro.digest(self.plugin.read_bytes())}))

    def run_it(self, act=True):
        return micro.hand_back(self.home, self.state, act)

    def test_what_on_made_goes_whole(self):
        self.settings.write_text(json.dumps({"colorscheme": "spark-shell", **{k: dict(self.prose) for k in micro.TYPES}}))
        (self.state / "micro.settings").write_text("file\n")
        dry = self.run_it(act=False)
        self.assertEqual(len(dry), 4)
        self.assertTrue(self.settings.exists() and self.spell.exists() and self.plugin.exists(), "dry touches nothing")
        self.run_it()
        self.assertFalse(self.settings.exists() or self.spell.exists() or self.plugin.parent.exists())
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), [])
        self.assertTrue(self.micro.is_dir(), "micro's folder stays")
        self.assertEqual(self.run_it(), [], "again: nothing")

    def test_a_file_of_yours_keeps_all_but_what_on_added(self):
        mine = {"tabsize": 2, "ft:markdown": {"ruler": True, "softwrap": True}, "ft:go": {"ruler": True}}
        self.settings.write_text(json.dumps({**mine, "colorscheme": "spark-shell"}))
        (self.state / "micro.settings").write_text("key\n")
        self.run_it()
        self.assertEqual(json.loads(self.settings.read_text()), {"tabsize": 2, "ft:markdown": {"ruler": True}, "ft:go": {"ruler": True}})

    def test_edited_by_hand_and_your_own_colorscheme_stay(self):
        self.settings.write_text(json.dumps({"colorscheme": "monokai"}))
        (self.state / "micro.settings").write_text("key\n")
        self.plugin.write_text("-- mine now\n")
        (self.spell / "aspell.lua").write_text("-- mine\n")
        self.run_it()
        self.assertEqual(json.loads(self.settings.read_text()), {"colorscheme": "monokai"})
        self.assertTrue(self.plugin.exists() and (self.spell / "aspell.lua").exists())
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), [], "the records go: what stays is yours")

    def test_a_private_settings_file_stays_private(self):
        self.settings.write_text(json.dumps({"colorscheme": "spark-shell", "tabsize": 2}))
        os.chmod(self.settings, 0o600)
        (self.state / "micro.settings").write_text("key\n")
        self.run_it()
        self.assertEqual(json.loads(self.settings.read_text()), {"tabsize": 2})
        self.assertEqual(self.settings.stat().st_mode & 0o777, 0o600)

    def test_a_link_is_never_written_through(self):
        target = self.home / "dotfiles.json"
        target.write_text(json.dumps({"colorscheme": "spark-shell"}))
        self.settings.symlink_to(target)
        (self.state / "micro.settings").write_text("file\n")
        self.run_it()
        self.assertEqual(json.loads(target.read_text()), {"colorscheme": "spark-shell"})
        self.assertTrue(self.settings.is_symlink())

    def test_nothing_set_up_is_nothing_said(self):
        for name in ("micro.notes", "micro.aspell"):
            (self.state / name).unlink()
        self.assertEqual(self.run_it(), [])
        self.assertTrue(self.spell.exists() and self.plugin.exists())


if __name__ == "__main__":
    unittest.main()
