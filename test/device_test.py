#!/usr/bin/env python3
"""The machine's sign-in look: the root step's checks, the person's picture checks, a work's picture made a PNG.
No root, no desktop: the helper's commit runs on a folder in a scratch home."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]


def tiny_png(width=1, height=1):
    """A valid PNG of one gray row per line, for the device's picture checks."""
    import struct
    import zlib
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\x80" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Device(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="device-test-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        mask = os.umask(0o022)   # the login folder is root's, made 0755: a runner's umask 002 would make it group-writable
        self.addCleanup(os.umask, mask)

    def test_the_approved_palettes_are_the_shipped_ones(self):
        import json
        import runpy
        palettes = runpy.run_path(str(REPO / "template/login/apply.py"))["PALETTES"].strip().splitlines()
        sections = json.loads((REPO / "gallery/core/curation.json").read_text())["sections"]
        self.assertEqual([line.split()[0] for line in palettes], [key for section in sections[:2] for key in section["works"]])
        for row in palettes:
            name, *colors = row.split()
            self.assertEqual(len(colors), 11)
            palette = dict(line.split("=", 1) for line in (REPO / f"gallery/theme/{name}.env").read_text().splitlines()
                           if line.startswith("THEME_"))
            self.assertEqual(colors[:7], [palette["THEME_" + k].lstrip("#") for k in
                                          ("BG", "FG", "ACCENT", "MUTED", "ANSI_1", "ANSI_2", "ANSI_3")])
        # the person's side reads the same list from the root step
        shown = subprocess.check_output(["sh", "-c", 'REPO=$1; eval "$(sed -n "/^device_palettes() {/p" "$1/src/login.sh")"; device_palettes',
                                         "sh", str(REPO)], text=True).splitlines()
        self.assertEqual(shown, palettes)

    def test_a_reviewed_work_set_before_keeps_its_look_and_none_is_set_again(self):
        # theme.KEY, written by v0.235: the greeter still shows it, by its shape and its picture's digest
        import runpy
        helper = runpy.run_path(str(REPO / "template/login/apply.py"))
        commit = helper["commit"]
        folder = self.home / "root/etc/spark-shell/login"
        folder.mkdir(parents=True)
        shutil.copy(REPO / "template/login/apply.py", folder / "apply.py")
        art = (REPO / "gallery/wallpaper/fjord.png").read_bytes()
        digest = hashlib.sha256(art).hexdigest()
        (folder / f"{digest}.png").write_bytes(art)
        nord = next(line for line in helper["PALETTES"].splitlines() if line.startswith("nord ")).split(" ", 1)[1]
        state = folder / "appearance"
        state.write_text(f"theme.nord {nord} {digest}\n")
        read = lambda: subprocess.check_output(["sh", "-ec", '. "$1"; device_read "$2"; echo "$DEVICE_CHOICE $DEVICE_ART $HEX_BG"', "sh",
                                                str(REPO / "template/login/device"), str(folder)], text=True).split()
        self.assertEqual(read(), ["theme.nord", str(folder / f"{digest}.png"), "2e3440"])
        (folder / f"{digest}.png").write_bytes(b"bad picture")
        self.assertEqual(read()[0], "none")
        (folder / f"{digest}.png").write_bytes(art)
        state.write_text(f"theme.nord {nord} -\n")   # a reviewed work had its picture
        self.assertEqual(read()[0], "none")
        state.write_text(f"theme.nord {nord} {digest}\n")
        # no new theme.KEY: root refuses it, with or without its picture, and the record stays
        version = hashlib.sha256(state.read_bytes()).hexdigest()
        for data in (art, b""):
            with self.assertRaises(ValueError):
                commit(folder, "theme.nord", version, data)
        self.assertEqual(read()[0], "theme.nord")
        # nor does the person's side stage one
        stage = subprocess.run(["sh", "-c", 'REPO=$1; . "$1/template/login/device"; for f in device_palettes device_stage; do '
                                'eval "$(awk -v f="$f() " \'index($0, f) == 1 { p = 1 } p { print } p && /^}/ { exit }\' "$1/src/login.sh")"; done; '
                                'device_stage "$2"', "sh", str(REPO), "theme.nord"])
        self.assertNotEqual(stage.returncode, 0)

    def test_device_commit_is_data_only_bounded_and_atomic(self):
        import hashlib
        import runpy
        helper = runpy.run_path(str(REPO / "template/login/apply.py"))
        commit = helper["commit"]
        folder = self.home / "root/etc/spark-shell/login"
        folder.mkdir(parents=True)
        shutil.copy(REPO / "template/login/apply.py", folder / "apply.py")   # the reader matches colors.KEY to its palettes
        state = folder / "appearance"
        digest = lambda data: hashlib.sha256(data).hexdigest()
        version = digest(b"")
        commit(folder, "colors.nord", version, b"")
        before = state.read_bytes()
        self.assertEqual(before.split()[0], b"colors.nord")
        self.assertEqual(before.split()[-1], b"-")

        def read_choice():
            return subprocess.check_output(
                ["sh", "-ec", '. "$1"; device_read "$2"; echo "$DEVICE_CHOICE"', "sh",
                 str(REPO / "template/login/device"), str(folder)], text=True,
            ).strip()

        self.assertEqual(read_choice(), "colors.nord")
        for bad in (before + before, before.replace(b"2e3440", b"ffffff", 1),
                    before.replace(b"colors.nord", b"colors.not-installed")):
            state.write_bytes(bad)
            self.assertEqual(read_choice(), "none")
        state.write_bytes(before)
        with self.assertRaises(ValueError):
            commit(folder, "none", version, b"")   # another admin already changed it
        version = digest(before)
        art = (REPO / "gallery/wallpaper/fjord.png").read_bytes()
        for key, data in (("theme.nord", art), ("theme.nord", b""), ("colors.nord", art), ("colors.unknown", b""),
                          ("colors.none", b""), ("theme.none", b""), ("colors../escape", b""), ("colors.nord\n", b""),
                          ("none", b"x"), ("colors.$(id)", b""), ("nord", b""), ("", b"")):
            with self.assertRaises((ValueError, StopIteration)):
                commit(folder, key, version, data)
        with patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                commit(folder, "colors.dracula", version, b"")
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["appearance", "apply.py"])
        commit(folder, "colors.dracula", version, b"")
        self.assertEqual(state.read_bytes().split()[0], b"colors.dracula")
        self.assertEqual(read_choice(), "colors.dracula")
        commit(folder, "none", digest(state.read_bytes()), b"")
        self.assertEqual(state.read_text(), f"none {helper['NONE']} -\n")
        # an administrator's own theme: a strict name, eleven checked colors, a bounded PNG or none
        own = " ".join(before.decode().split()[1:12])
        picture = tiny_png(4, 2)
        commit(folder, "own.mine", digest(state.read_bytes()), picture, own)
        self.assertEqual(state.read_text(), f"own.mine {own} {digest(picture)}\n")
        self.assertEqual((folder / (digest(picture) + ".png")).read_bytes(), picture)
        self.assertEqual(read_choice(), "own.mine")
        commit(folder, "own.atlas-awakening", digest(state.read_bytes()), b"", own)
        self.assertEqual(state.read_text().split()[-1], "-")
        self.assertEqual(read_choice(), "own.atlas-awakening")
        version = digest(state.read_bytes())
        kept = state.read_bytes()
        for key, data, colors in (("own.a.b", b"", own), ("own.", b"", own), ("own." + "a"*41, b"", own), ("own.$(id)", b"", own),
                                  ("own.mine", b"", None), ("own.mine", b"", own.upper()), ("own.mine", b"", own.rsplit(" ", 1)[0]),
                                  ("own.mine", b"", "#" + own), ("own.mine", b"", own + "\nx"), ("colors.nord", b"", own),
                                  ("own.mine", b"GIF89a" + b"x"*64, own), ("own.mine", picture + b"x"*16777216, own),
                                  ("own.mine", tiny_png(3841, 1), own), ("own.mine", tiny_png(3000, 3000), own)):
            with self.assertRaises((ValueError, StopIteration)):
                commit(folder, key, version, data, colors)
        self.assertEqual(state.read_bytes(), kept)
        for bad in (kept.replace(b"own.atlas-awakening", b"own.a/b"), kept.replace(own.encode()[:6], b"zzzzzz", 1)):
            state.write_bytes(bad)
            self.assertEqual(read_choice(), "none")
        state.write_bytes(kept.replace(b" -\n", b" " + b"0"*64 + b"\n"))   # a picture the folder does not hold
        self.assertEqual(read_choice(), "none")
        state.write_bytes(kept)
        original = state.read_bytes()
        state.rename(folder / "elsewhere")
        state.symlink_to(folder / "elsewhere")
        with self.assertRaises(ValueError):
            commit(folder, "colors.nord", digest(original), b"")
        self.assertEqual(state.read_bytes(), original)

    def test_device_picture_is_a_bounded_png_never_through_a_link(self):
        def picture(path):
            copy = self.home / "copy.png"
            copy.unlink(missing_ok=True)
            ok = subprocess.run(["sh", "-c", 'eval "$(sed -n "$4" "$1")"; device_picture "$2" "$3"', "sh",
                                 str(REPO / "src/login.sh"), str(path), str(copy), "/^device_picture() {/,/^}/p"]).returncode == 0
            self.assertEqual(ok, copy.exists())
            return ok
        good = self.home / "good.png"
        good.write_bytes(tiny_png(4, 2))
        self.assertTrue(picture(good))
        link = self.home / "link.png"
        link.symlink_to(good)
        big = self.home / "big.png"
        big.write_bytes(tiny_png(4, 2) + b"x" * 16777216)
        wide = self.home / "wide.png"
        wide.write_bytes(tiny_png(3841, 1))
        jpeg = REPO / "gallery/core/atlas-awakening/atlas-awakening-landscape-1.jpg"
        for bad in (link, big, wide, jpeg, self.home, self.home / "missing.png"):
            self.assertFalse(picture(bad), bad)

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert draws the PNG")
    def test_a_cinematic_work_keeps_its_picture(self):
        import runpy
        home = self.home / "home"
        (home / "tmp").mkdir(parents=True)
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(home / "state"))
        stage = r'''REPO=$1; CORE_DIR=$REPO/gallery/core; EXHIBITION_DIR=$HOME/ex; TMP=$HOME/tmp
. "$REPO/src/palette.sh"; . "$REPO/src/look.sh"
mkdir_state() { mkdir -p "$@"; }; files_tool() { "$@"; }
for f in device_stage_own device_own_png device_picture; do
    eval "$(awk -v f="$f() " 'index($0, f) == 1 { p = 1 } p { print } p && /^}/ { exit }' "$REPO/src/login.sh")"
done
device_stage_own "$2" && printf '%s\n%s\n' "$DEVICE_ART" "$HEX_BG $HEX_FG $HEX_ACCENT $HEX_MUTED $HEX_ANSI_1 $HEX_ANSI_2 $HEX_ANSI_3 $PANEL_BG $PANEL_HI $PANEL_BAND $PANEL_MUTED"'''
        art, colors = subprocess.check_output(["sh", "-c", stage, "sh", str(REPO), "atlas-awakening"], env=env, text=True,
                                              timeout=120).splitlines()
        picture = Path(art).read_bytes()
        self.assertEqual(picture[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual((int.from_bytes(picture[16:20], "big"), int.from_bytes(picture[20:24], "big")), (3840, 2160))
        self.assertLessEqual(len(picture), 16777216)
        folder = self.home / "login"
        folder.mkdir()
        shutil.copy(REPO / "template/login/apply.py", folder / "apply.py")   # installed beside the record, as on a machine
        commit = runpy.run_path(str(REPO / "template/login/apply.py"))["commit"]
        commit(folder, "own.atlas-awakening", hashlib.sha256(b"").hexdigest(), picture, colors)
        digest = hashlib.sha256(picture).hexdigest()
        self.assertEqual((folder / "appearance").read_text(), f"own.atlas-awakening {colors} {digest}\n")
        self.assertEqual((folder / f"{digest}.png").read_bytes(), picture)
        read = subprocess.check_output(["sh", "-ec", '. "$1"; device_read "$2"; echo "$DEVICE_CHOICE $DEVICE_ART"', "sh",
                                        str(REPO / "template/login/device"), str(folder)], text=True).split()
        self.assertEqual(read, ["own.atlas-awakening", str(folder / f"{digest}.png")])
        # a picture put back with an older date is drawn again, not taken from the cache
        mine = home / "config/spark-shell/themes/mine"
        mine.mkdir(parents=True)
        shutil.copy(REPO / "gallery/theme/nord.env", mine / "palette.env")
        (mine / "look.env").write_text("FORMAT=2\nPICTURE=p.jpg\n")
        shutil.copy(REPO / "gallery/core/atlas-awakening/atlas-awakening-landscape-1.jpg", mine / "p.jpg")
        stage_mine = stage.replace(". \"$REPO/src/palette.sh\";", 'CONFIG_DIR=$HOME/config/spark-shell; . "$REPO/src/palette.sh";')
        first = Path(subprocess.check_output(["sh", "-c", stage_mine, "sh", str(REPO), "mine"], env=env, text=True, timeout=120).split()[0]).read_bytes()
        when = (mine / "p.jpg").stat().st_mtime - 86400
        shutil.copy(REPO / "gallery/core/mars-conquest/mars-conquest-landscape-1.jpg", mine / "p.jpg")
        os.utime(mine / "p.jpg", (when, when))
        second = Path(subprocess.check_output(["sh", "-c", stage_mine, "sh", str(REPO), "mine"], env=env, text=True, timeout=120).split()[0]).read_bytes()
        self.assertNotEqual(hashlib.sha256(first).digest(), hashlib.sha256(second).digest())

    def test_only_the_picture_in_use_and_the_one_before_stay(self):
        import runpy
        commit = runpy.run_path(str(REPO / "template/login/apply.py"))["commit"]
        folder = self.home / "login"
        folder.mkdir()
        (folder / "notes.png").write_bytes(b"not a picture of ours")
        own = next(line for line in runpy.run_path(str(REPO / "template/login/apply.py"))["PALETTES"].splitlines() if line.startswith("nord ")).split(" ", 1)[1]
        pictures = [tiny_png(n, 1) for n in (1, 2, 3)]
        for picture in pictures:
            commit(folder, "own.mine", hashlib.sha256((folder / "appearance").read_bytes() if (folder / "appearance").exists() else b"").hexdigest(),
                   picture, own)
        kept = sorted(p.name for p in folder.glob("*.png"))
        self.assertEqual(kept, sorted([hashlib.sha256(p).hexdigest() + ".png" for p in pictures[1:]] + ["notes.png"]))
        commit(folder, "colors.nord", hashlib.sha256((folder / "appearance").read_bytes()).hexdigest(), b"")
        self.assertEqual(sorted(p.name for p in folder.glob("*.png")), sorted([hashlib.sha256(pictures[2]).hexdigest() + ".png", "notes.png"]))

    def test_a_palette_whose_text_does_not_read_is_refused(self):
        import runpy
        helper = runpy.run_path(str(REPO / "template/login/apply.py"))
        commit, unreadable = helper["commit"], helper["Unreadable"]
        folder = self.home / "login"
        folder.mkdir()

        def mix(a, b, p):   # panel_load's hex_mix: the cards' ground is the text 9 percent into the ground
            return "".join("%02x" % (int(a[i:i + 2], 16) + int((int(b[i:i + 2], 16) - int(a[i:i + 2], 16)) * p / 100)) for i in (0, 2, 4))
        walked = 0
        for path in sorted(list((REPO / "gallery/theme").glob("*.env")) + list((REPO / "gallery/core").glob("*/palette.env"))):
            keys = dict(line.split("=", 1) for line in path.read_text().splitlines() if line.startswith("THEME_"))
            bg, fg = (keys["THEME_" + k].strip('"#').lower() for k in ("BG", "FG"))
            roles = [bg, fg] + ["808080"] * 5 + [mix(bg, fg, 9)] + ["808080"] * 3
            state = folder / "appearance"
            commit(folder, "own.walk", hashlib.sha256(state.read_bytes() if state.exists() else b"").hexdigest(), b"", " ".join(roles))
            walked += 1
        self.assertGreater(walked, 30)
        version = hashlib.sha256((folder / "appearance").read_bytes()).hexdigest()
        for roles in (["777777"] * 11, ["ffffff", "eeeeee"] + ["000000"] * 9, ["000000", "ffffff"] + ["000000"] * 5 + ["f0f0f0"] + ["000000"] * 3):
            with self.assertRaises(unreadable):
                commit(folder, "own.flat", version, b"", " ".join(roles))


if __name__ == "__main__":
    unittest.main()
