#!/usr/bin/env python3
"""The clipboard's history (lib/clipboard.py): what is kept, where, for how long, what is left out, who reads it.
No compositor: wl-paste is a stand-in on PATH that answers from files the test writes."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import clipboard  # noqa: E402

STAND_IN = """#!/bin/sh
# the types asked a second time answer types.2 when the test wrote one: a clipboard that changed between the reads
case "$*" in
    --list-types)
        [ ! -e "$PASTE_DIR/types.fails" ] || exit 1
        if [ -e "$PASTE_DIR/types.asked" ] && [ -e "$PASTE_DIR/types.2" ]; then cat "$PASTE_DIR/types.2"; else cat "$PASTE_DIR/types"; fi
        : > "$PASTE_DIR/types.asked" ;;
    *) cat "$PASTE_DIR/text" ;;
esac
"""


class Kept(unittest.TestCase):
    def test_newest_first_and_a_copy_again_goes_to_the_top(self):
        self.assertEqual(clipboard.added(["b", "a"], "c"), ["c", "b", "a"])
        self.assertEqual(clipboard.added(["b", "a"], "a"), ["a", "b"])

    def test_entry_fifty_one_drops_the_oldest(self):
        entries = [str(n) for n in range(50, 0, -1)]
        kept = clipboard.added(entries, "51")
        self.assertEqual(len(kept), clipboard.LIMIT)
        self.assertEqual(kept[0], "51")
        self.assertNotIn("1", kept)


class LeftOut(unittest.TestCase):
    def keeps(self, data, state="data", types=("text/plain",), now=None, after=None):
        reads = [list(types), list(types) if after is None else after]
        return clipboard.keepable(data, state, reads, data if now is None else now)

    def test_a_plain_copy_is_kept(self):
        self.assertTrue(self.keeps(b"ls -la"))

    def test_a_copy_marked_sensitive_is_never_kept(self):
        self.assertFalse(self.keeps(b"secret", state="sensitive"))

    def test_the_password_manager_hint_alone_is_enough(self):
        # wl-clipboard 2.2.1 (Debian 13, Ubuntu 24.04) says data, never sensitive: the type is the guard there
        self.assertFalse(self.keeps(b"secret", types=("text/plain", clipboard.PASSWORD_HINT)))

    def test_an_empty_clipboard_keeps_nothing(self):
        self.assertFalse(self.keeps(b"", state="nil"))
        self.assertFalse(self.keeps(b"  \n\t"))

    def test_over_64_kb_is_skipped(self):
        self.assertTrue(self.keeps(b"x" * clipboard.ENTRY_MAX))
        self.assertFalse(self.keeps(b"x" * (clipboard.ENTRY_MAX + 1)))

    def test_not_text_is_skipped(self):
        self.assertFalse(self.keeps(b"\xff\xfe"))
        self.assertFalse(self.keeps(b"a\x00b"))

    def test_a_copy_that_changed_before_its_types_were_read_is_skipped(self):
        # the types belong to whatever holds the clipboard now: they speak for this copy only if it is still there
        self.assertFalse(self.keeps(b"secret", now=b"something else"))
        self.assertFalse(self.keeps(b"secret", now=b""))

    def test_types_that_could_not_be_read_keep_nothing(self):
        self.assertFalse(clipboard.keepable(b"secret", None, [None, ["text/plain"]], b"secret"))
        self.assertFalse(clipboard.keepable(b"secret", None, [["text/plain"], None], b"secret"))

    def test_a_hint_read_after_the_text_keeps_it_out(self):
        # hinted, plain, hinted again within milliseconds: the first types read saw the plain copy, the text the
        # second hinted one; the types read after the text see the hint
        self.assertFalse(self.keeps(b"hunter2", state=None, types=("text/plain", "UTF8_STRING"),
                                    after=["text/plain", "UTF8_STRING", clipboard.PASSWORD_HINT]))


class Stored(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "state" / "spark-shell"
        self.path = self.folder / "clipboard"

    def tearDown(self):
        self.tmp.cleanup()

    def mode(self, path):
        return stat.S_IMODE(os.stat(path).st_mode)

    def id_of(self, text):
        return next(r["tool"]["arguments"]["id"] for r in clipboard.rows(self.path, True)["rows"] if r["text"] == text)

    def test_the_file_is_mode_600_in_a_private_folder_after_every_write(self):
        clipboard.store(self.path, "one")
        self.assertEqual(self.mode(self.path), 0o600)
        self.assertEqual(self.mode(self.folder), 0o700)
        os.chmod(self.path, 0o644)
        clipboard.store(self.path, "two")
        self.assertEqual(self.mode(self.path), 0o600)
        self.assertEqual(clipboard.read(self.path), ["two", "one"])

    def test_the_file_starts_with_its_version_and_leaves_no_temporary_beside_it(self):
        clipboard.store(self.path, "one")
        self.assertTrue(self.path.read_bytes().startswith(clipboard.FORMAT))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["clipboard"])

    def test_a_file_of_another_format_reads_as_empty(self):
        self.folder.mkdir(parents=True)
        self.path.write_bytes(b"something else\x00one")
        self.assertEqual(clipboard.read(self.path), [])

    def test_a_link_in_its_place_is_not_read(self):
        self.folder.mkdir(parents=True)
        target = Path(self.tmp.name) / "elsewhere"
        target.write_bytes(clipboard.FORMAT + b"planted")
        self.path.symlink_to(target)
        self.assertEqual(clipboard.read(self.path), [])

    def test_remove_and_clear_leave_a_receipt_that_restores_them(self):
        for text in ("a", "b", "c"):
            clipboard.store(self.path, text)
        receipt = Path(self.tmp.name) / "receipt.1"
        self.assertTrue(clipboard.remove(self.path, self.id_of("b"), receipt))
        self.assertEqual(clipboard.read(self.path), ["c", "a"])
        self.assertEqual(self.mode(receipt), 0o600)
        clipboard.store(self.path, "d")   # a copy made since stays on top
        clipboard.restore(self.path, receipt)
        self.assertEqual(clipboard.read(self.path), ["d", "c", "b", "a"])
        self.assertFalse(receipt.exists(), "a receipt is spent once")
        receipt = Path(self.tmp.name) / "receipt.2"
        clipboard.clear(self.path, receipt)
        self.assertEqual(clipboard.read(self.path), [])
        clipboard.restore(self.path, receipt)
        self.assertEqual(clipboard.read(self.path), ["d", "c", "b", "a"])

    def test_remove_of_an_entry_that_is_gone_says_so(self):
        clipboard.store(self.path, "a")
        self.assertFalse(clipboard.remove(self.path, "0000000000000000", Path(self.tmp.name) / "receipt"))

    def test_forget_leaves_no_file(self):
        clipboard.store(self.path, "a")
        (self.folder / ".clipboard.left").write_bytes(clipboard.FORMAT + b"a write stopped half way")
        clipboard.forget(self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.folder.glob(".clipboard.*")), [], "a write stopped half way leaves no copy behind")
        clipboard.forget(self.path)   # twice is no error

    def test_restoring_an_older_receipt_brings_back_only_what_it_took(self):
        for text in ("a", "b", "c"):
            clipboard.store(self.path, text)
        first, second = Path(self.tmp.name) / "receipt.1", Path(self.tmp.name) / "receipt.2"
        clipboard.remove(self.path, self.id_of("a"), first)
        clipboard.remove(self.path, self.id_of("b"), second)
        clipboard.restore(self.path, first)
        self.assertEqual(clipboard.read(self.path), ["c", "a"], "b, removed later, stays removed")

    def test_ids_are_the_files_own_and_a_removed_entrys_id_names_nothing_after(self):
        other = self.folder / "other"
        clipboard.store(self.path, "hunter2")
        clipboard.store(other, "hunter2")
        mine = self.id_of("hunter2")
        self.assertNotEqual(mine, next(r["id"] for r in clipboard.rows(other, True)["rows"]).split(":")[-1])
        self.assertNotIn(mine, (clipboard.entry_id("hunter2", b""), __import__("hashlib").sha256(b"hunter2").hexdigest()[:16]))
        clipboard.store(self.path, "ls")
        clipboard.remove(self.path, mine, Path(self.tmp.name) / "receipt")
        clipboard.store(self.path, "hunter2")
        self.assertNotEqual(self.id_of("hunter2"), mine, "a remove takes the key its ids were made with")


class Rows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "clipboard"

    def tearDown(self):
        self.tmp.cleanup()

    def test_off_says_where_it_turns_on(self):
        rows = clipboard.rows(self.path, False)
        self.assertTrue(rows["private"])
        self.assertEqual([r["text"] for r in rows["rows"]], ["clipboard history is off: settings > home window turns it on"])

    def test_empty(self):
        self.assertEqual([r["text"] for r in clipboard.rows(self.path, True)["rows"]], ["nothing copied yet"])

    def test_one_line_each_newest_first_then_clear(self):
        clipboard.store(self.path, "first\nsecond line")
        clipboard.store(self.path, "  ls   -la ")
        rows = clipboard.rows(self.path, True)["rows"]
        self.assertEqual([r["text"] for r in rows], ["ls -la", "first second line", "clear history"])
        entry = rows[0]
        key, _ = clipboard.load(self.path)
        self.assertEqual(entry["tool"], {"name": "clipboard_copy", "arguments": {"id": clipboard.entry_id("  ls   -la ", key)}})
        self.assertEqual(entry["delete"], {"name": "clipboard_remove", "arguments": {"id": clipboard.entry_id("  ls   -la ", key)}})
        self.assertEqual(entry["more"][0]["said"], "remove")
        self.assertEqual(rows[-1]["tool"], {"name": "clipboard_clear", "arguments": {}})

    def test_a_long_entry_is_cut_on_its_row(self):
        clipboard.store(self.path, "y" * 1000)
        self.assertEqual(len(clipboard.rows(self.path, True)["rows"][0]["text"]), clipboard.ROW_CHARS)


class Reader(unittest.TestCase):
    """keep, as wl-paste --watch runs it: the copy on stdin, its state in CLIPBOARD_STATE."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.path = root / "state" / "clipboard"
        self.paste = root / "paste"
        self.paste.mkdir()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        (bin_dir / "wl-paste").write_text(STAND_IN)
        (bin_dir / "wl-paste").chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "PASTE_DIR": str(self.paste)}
        self.config = root / "config"
        self.config.write_text("DESKTOP=sway\nCLIPBOARD_HISTORY=yes\n")

    def tearDown(self):
        self.tmp.cleanup()

    def copied(self, text, types="text/plain;charset=utf-8\n", state="data", then=None):
        (self.paste / "types").write_text(types)
        (self.paste / "text").write_text(text)
        (self.paste / "types.asked").unlink(missing_ok=True)
        if then is not None:
            (self.paste / "types.2").write_text(then)
        env = {**self.env, "CLIPBOARD_STATE": state} if state else self.env
        subprocess.run([sys.executable, "-I", str(REPO / "lib/clipboard.py"), "keep", str(self.path), str(self.config)],
                       input=text.encode(), env=env, check=True, timeout=10)
        return clipboard.read(self.path)

    def test_a_copy_is_kept(self):
        self.assertEqual(self.copied("git status"), ["git status"])

    def test_wl_copy_sensitive_is_left_out(self):
        self.assertEqual(self.copied("secret", types="text/plain\nx-kde-passwordManagerHint\n", state="sensitive"), [])

    def test_the_mime_hint_alone_is_left_out(self):
        self.assertEqual(self.copied("secret", types="text/plain\nx-kde-passwordManagerHint\n"), [])
        self.assertFalse(self.path.exists(), "nothing written for a copy left out")

    def test_types_that_cannot_be_read_keep_nothing(self):
        (self.paste / "types.fails").write_text("")
        self.assertEqual(self.copied("secret", state=None), [])

    def test_a_hint_that_shows_after_the_text_is_read_keeps_it_out(self):
        self.assertEqual(self.copied("hunter2", types="text/plain\n", state=None, then="text/plain\nx-kde-passwordManagerHint\n"), [])

    def test_off_in_the_config_keeps_nothing_whoever_runs_the_reader(self):
        for words in ("CLIPBOARD_HISTORY=no\n", "DESKTOP=sway\n", "CLIPBOARD_HISTORY=yes\nCLIPBOARD_HISTORY=no\n"):
            self.config.write_text(words)
            self.assertEqual(self.copied("git status"), [], words)
        self.config.unlink()
        self.assertEqual(self.copied("git status"), [], "no config: off")
        self.config.write_text('CLIPBOARD_HISTORY="yes"\n')
        self.assertEqual(self.copied("git status"), ["git status"])


class CommandLine(unittest.TestCase):
    def test_rows_print_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, "-I", str(REPO / "lib/clipboard.py"), "rows", str(Path(tmp) / "c"), "on"],
                                 capture_output=True, text=True, check=True, timeout=10).stdout
            self.assertEqual(json.loads(out)["title"], "clipboard")


if __name__ == "__main__":
    unittest.main()
