#!/usr/bin/env python3
"""mpv in the theme (lib/mpv_look.py): the options from a palette, the marked blocks written and taken away, a
person's own options and files kept, and the OSC's text at 4.5:1 on every bundled palette. No mpv runs."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import mpv_look as look  # noqa: E402

DARK = dict(bg="#1e1e2e", fg="#cdd6f4", accent="#cba6f7", muted="#6c7086")
OSC = "script-opts/osc.conf"


def palettes():
    """-> [(name, bg, fg, accent, muted)] of every bundled palette (gallery/theme, gallery/core)."""
    out = []
    for file in sorted(REPO.glob("gallery/theme/*.env")) + sorted(REPO.glob("gallery/core/*/palette.env")):
        text = file.read_text(encoding="utf-8")
        got = [re.search(rf"^THEME_{k}=(#[0-9A-Fa-f]{{6}})", text, re.M).group(1) for k in ("BG", "FG", "ACCENT", "MUTED")]
        out.append((file.parent.name if file.name == "palette.env" else file.stem, *got))
    return out


class Render(unittest.TestCase):
    def test_the_palette_as_mpv_s_options(self):
        got = look.options(**DARK)
        osc, conf = dict(got[OSC]), dict(got["mpv.conf"])
        self.assertEqual(osc["background_color"], "#1e1e2e")
        self.assertEqual(osc["timecode_color"], "#cdd6f4")
        self.assertEqual(osc["held_element_color"], "#cba6f7")
        self.assertEqual(osc["boxalpha"], "20")
        self.assertEqual(conf, {"osd-color": "#cdd6f4", "osd-outline-color": "#1e1e2e", "osd-back-color": "#1e1e2e",
                                "background-color": "#1e1e2e"})

    def test_only_options_mpv_0_40_has(self):
        """The OSC options of DOCS/man/osc.rst in mpv 0.39 and 0.40; mpv.conf's from options.rst (0.38, 0.39)."""
        osc_040 = {"boxalpha", "background_color", "timecode_color", "title_color", "time_pos_color",
                   "time_pos_outline_color", "buttons_color", "top_buttons_color", "small_buttonsL_color",
                   "small_buttonsR_color", "held_element_color"}
        got = look.options(**DARK)
        self.assertLessEqual({k for k, _ in got[OSC]}, osc_040)
        self.assertLessEqual({k for k, _ in got["mpv.conf"]}, {"osd-color", "osd-outline-color", "osd-back-color",
                                                               "background-color"})

    def test_a_color_that_is_not_hex_is_refused(self):
        with self.assertRaises(ValueError):
            look.options(**{**DARK, "fg": "red"})

    def test_text_that_would_not_read_falls_back_to_black_or_white(self):
        osc = dict(look.options(bg="#777777", fg="#888888", accent="#808080", muted="#7a7a7a")[OSC])
        self.assertIn(osc["timecode_color"], ("#000000", "#ffffff"))

    def test_osc_text_reads_on_every_bundled_palette(self):
        """The OSC's text and its held element at 4.5:1 on its box, the box over a black and over a white frame."""
        bundled = palettes()
        self.assertGreaterEqual(len(bundled), 30)
        self.assertAlmostEqual(look.contrast("#000000", "#ffffff"), 21.0)
        for name, bg, fg, accent, muted in bundled:
            osc = dict(look.options(bg, fg, accent, muted)[OSC])
            self.assertEqual(osc["timecode_color"], fg.lower(), f"{name}: the theme's own text reads")
            for key in ("timecode_color", "title_color", "time_pos_color", "buttons_color", "top_buttons_color",
                        "small_buttonsL_color", "small_buttonsR_color", "held_element_color"):
                for ground in look.grounds(osc["background_color"]):
                    ratio = look.contrast(osc[key], ground)
                    self.assertGreaterEqual(ratio, 4.5, f"{name}: {key} on {ground}: {ratio:.2f}")
            conf = dict(look.options(bg, fg, accent, muted)["mpv.conf"])
            self.assertGreaterEqual(look.contrast(conf["osd-color"], conf["osd-back-color"]), 4.5, name)


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="mpv-look-"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.pairs = look.options(**DARK)

    def text(self, rel):
        return (self.dir / rel).read_text(encoding="utf-8")

    def test_on_writes_both_blocks_and_off_removes_them(self):
        said = look.apply("on", self.dir, self.pairs)
        self.assertEqual(sorted(w for _, w in said), ["written", "written"])
        conf = self.text("mpv.conf")
        self.assertTrue(conf.startswith(look.BEGIN + "\n"))
        self.assertIn('osd-color="#cdd6f4"\n', conf)   # quoted: mpv.conf ends a bare value at '#'
        self.assertIn("background_color=#1e1e2e\n", self.text(OSC))
        self.assertEqual(look.apply("on", self.dir, self.pairs), [], "a second on changes nothing")
        said = look.apply("off", self.dir, self.pairs)
        self.assertEqual(sorted(w for _, w in said), ["removed", "removed"])
        self.assertFalse((self.dir / "mpv.conf").exists() or (self.dir / OSC).exists())

    def test_a_0600_crlf_file_comes_back_byte_for_byte_with_its_mode(self):
        mine = b"# mine\r\nvolume=50\r\n"
        conf = self.dir / "mpv.conf"
        conf.write_bytes(mine)
        conf.chmod(0o600)
        look.apply("on", self.dir, self.pairs)
        self.assertEqual(conf.stat().st_mode & 0o777, 0o600, "on keeps the file's own mode")
        self.assertTrue(conf.read_bytes().endswith(mine))
        look.apply("off", self.dir, self.pairs)
        self.assertEqual(conf.read_bytes(), mine)
        self.assertEqual(conf.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.dir / OSC).exists(), False)

    def test_a_new_file_is_0644(self):
        look.apply("on", self.dir, self.pairs)
        self.assertEqual((self.dir / "mpv.conf").stat().st_mode & 0o777, 0o644)

    def test_a_latin_1_file_round_trips_and_stops_nothing(self):
        mine = "# caf\xe9\nvolume=50\n".encode("latin-1")
        conf = self.dir / "mpv.conf"
        conf.write_bytes(mine)
        said = look.apply("on", self.dir, self.pairs)
        self.assertEqual(sorted(w for _, w in said), ["written", "written"])
        self.assertTrue(conf.read_bytes().endswith(mine))
        look.apply("off", self.dir, self.pairs)
        self.assertEqual(conf.read_bytes(), mine)

    def test_a_person_s_own_lines_and_options_stay(self):
        mine = "# mine\nosd-color='#ff0000'\nvolume=50\n[big]\nosd-font-size=60\n"
        (self.dir / "mpv.conf").write_text(mine, encoding="utf-8")
        look.apply("on", self.dir, self.pairs)
        conf = self.text("mpv.conf")
        self.assertTrue(conf.endswith(mine), "the person's lines follow the block, as they were")
        block = conf[:-len(mine)]
        self.assertNotIn("osd-color", block, "an option the person set stays out of the block")
        self.assertIn('osd-back-color="#1e1e2e"', block)
        look.apply("off", self.dir, self.pairs)
        self.assertEqual(self.text("mpv.conf"), mine)

    def test_an_old_name_counts_as_the_person_s(self):
        (self.dir / "mpv.conf").write_text("osd-border-color=0.0/1.0\n", encoding="utf-8")
        look.apply("on", self.dir, self.pairs)
        self.assertNotIn("osd-outline-color", self.text("mpv.conf"))

    def test_every_option_the_person_s_writes_no_block(self):
        mine = "".join(f"{k}={v}\n" for k, v in self.pairs[OSC])
        (self.dir / "script-opts").mkdir()
        (self.dir / OSC).write_text(mine, encoding="utf-8")
        look.apply("on", self.dir, self.pairs)
        self.assertEqual(self.text(OSC), mine)

    def test_a_new_palette_replaces_the_block(self):
        look.apply("on", self.dir, self.pairs)
        look.apply("on", self.dir, look.options(bg="#eff1f5", fg="#4c4f69", accent="#8839ef", muted="#9ca0b0"))
        conf = self.text("mpv.conf")
        self.assertEqual(conf.count(look.BEGIN), 1)
        self.assertIn('background-color="#eff1f5"', conf)

    def test_a_linked_file_is_left_alone(self):
        target = self.dir / "elsewhere.conf"
        target.write_text("volume=50\n", encoding="utf-8")
        (self.dir / "mpv.conf").symlink_to(target)
        said = look.apply("on", self.dir, self.pairs)
        self.assertEqual([str(p) for p, _ in said], [str(self.dir / OSC)])
        self.assertEqual(target.read_text(encoding="utf-8"), "volume=50\n")

    def test_a_block_without_its_end_is_left_whole(self):
        broken = look.BEGIN + "\nvolume=50\n"
        (self.dir / "mpv.conf").write_text(broken, encoding="utf-8")
        look.apply("off", self.dir, self.pairs)
        self.assertEqual(self.text("mpv.conf"), broken)

    def test_dry_says_and_writes_nothing(self):
        said = look.apply("dry", self.dir, self.pairs)
        self.assertEqual(len(said), 2)
        self.assertFalse((self.dir / "mpv.conf").exists())
        look.apply("on", self.dir, self.pairs)
        self.assertEqual(len(look.apply("dry-off", self.dir, self.pairs)), 2)
        self.assertTrue((self.dir / "mpv.conf").exists())

    def test_the_command_line(self):
        run = subprocess.run([sys.executable, "-I", str(REPO / "lib/mpv_look.py"), "on", str(self.dir),
                              *(f"--{k}={v}" for k, v in DARK.items())], capture_output=True, text=True, check=True)
        self.assertEqual(sorted(line.split("\t")[1] for line in run.stdout.splitlines()), ["written", "written"])
        bad = subprocess.run([sys.executable, "-I", str(REPO / "lib/mpv_look.py"), "on", str(self.dir), "--bg=#12"],
                             capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)


class Running(unittest.TestCase):
    def test_the_running_check_reads_the_process_names(self):
        with tempfile.TemporaryDirectory() as temp:
            proc = Path(temp) / "proc"
            (proc / "12").mkdir(parents=True)
            (proc / "12" / "comm").write_text("mpvpaper\n")
            self.assertFalse(look.running(proc))
            (proc / "40").mkdir()
            (proc / "40" / "comm").write_text("mpv\n")
            self.assertTrue(look.running(proc))


if __name__ == "__main__":
    unittest.main()
