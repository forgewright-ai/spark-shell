#!/usr/bin/env python3
"""What spark-shell wrote for micro before v0.236, handed back (lib/micro_hand_back.py)."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import micro_hand_back as micro  # noqa: E402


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
