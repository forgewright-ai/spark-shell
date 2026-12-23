#!/usr/bin/env python3
"""The session speaks spark-shell's language: the apps sway starts get LANGUAGE (and LC_MESSAGES where its locale is
installed), spark-shell itself keeps the system's, and a change reaches the apps started after it (src/lang.sh lang_env,
lang_sys_words, lang_session; src/compositor.sh wm_exec; lib/spark_lang.py session_env).

    python3 -I test/session_lang_test.py
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import spark_lang  # noqa: E402

STUBS = r"""
STATE_DIR=$HOME/state; CONFIG=$HOME/config; OS=Linux; MODE=apply
mkdir_private() { mkdir -p "$1"; }
write_whole() { _f=$1; shift; "$@" > "$_f.new" && mv "$_f.new" "$_f"; }
notify_bus() { false; }
. "$REPO/src/lang.sh"
"""


class Shell(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.locales("C\nPOSIX\nen_US.utf8\npt_BR.utf8\n")
        (self.bin / "swaymsg").write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/swaymsg.log"\n')
        (self.bin / "swaymsg").chmod(0o755)
        (self.home / "run").mkdir(mode=0o700)

    def locales(self, listed):
        (self.bin / "locale").write_text("#!/bin/sh\n[ \"$1\" = -a ] && printf '%s' '" + listed + "'\n")
        (self.bin / "locale").chmod(0o755)

    def sh(self, script, ui="", **env):
        (self.home / "config").write_text("LANG_UI=%s\n" % ui if ui else "")
        base = {"PATH": "%s:/usr/bin:/bin" % self.bin, "HOME": str(self.home), "REPO": str(REPO),
                "XDG_RUNTIME_DIR": str(self.home / "run"), "LANG": "en_US.UTF-8"}
        base.update(env)
        done = subprocess.run(["sh", "-c", STUBS + "lang_init\n" + script], env=base, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_a_language_chosen_is_language_and_its_installed_locale(self):
        self.assertEqual(self.sh("lang_env", ui="pt_BR"), "LANGUAGE=pt_BR LC_MESSAGES=pt_BR.UTF-8")
        self.assertEqual(self.sh("lang_env", ui="en", LANGUAGE="pt_BR"), "LANGUAGE=en LC_MESSAGES=en_US.UTF-8")

    def test_a_locale_not_installed_is_never_named(self):
        """es_ES is not in locale -a: LC_MESSAGES stays the system's, or is unset, never a locale that would put the app
        in C."""
        self.assertEqual(self.sh("lang_env", ui="es"), "-u LC_MESSAGES LANGUAGE=es")
        self.assertEqual(self.sh("lang_env", ui="es", LC_MESSAGES="en_US.UTF-8"), "LANGUAGE=es LC_MESSAGES=en_US.UTF-8")
        self.locales("")
        self.assertEqual(self.sh("lang_env", ui="pt_BR"), "-u LC_MESSAGES LANGUAGE=pt_BR")

    def test_auto_gives_back_the_systems_own(self):
        self.assertEqual(self.sh("lang_env"), "-u LANGUAGE -u LC_MESSAGES")
        self.assertEqual(self.sh("lang_env", ui="auto", LANGUAGE="es:en"), "-u LC_MESSAGES LANGUAGE=es:en")
        self.assertEqual(self.sh("lang_env", LANGUAGE="es;rm"), "-u LANGUAGE -u LC_MESSAGES", "a value that is no plain word")

    def test_the_session_keeps_the_systems_for_spark_shell(self):
        said = self.sh("lang_sys_words", ui="pt_BR", LANGUAGE="es")
        self.assertEqual(said, "SPARK_SYS_LOCALE=1 SPARK_SYS_LANGUAGE=es SPARK_SESSION_ENV=LANGUAGE=pt_BR,LC_MESSAGES=pt_BR.UTF-8")

    def test_inside_the_session_spark_shell_runs_in_the_systems_language(self):
        """sway's environment has the chosen language; spark-shell started there puts the system's back, so the tools it
        reads speak as before and auto follows the system, not the session."""
        out = self.sh('printf "%s|%s|%s" "${LANGUAGE-unset}" "${LC_MESSAGES-unset}" "$LANG_NOW"', ui="auto",
                      SPARK_SYS_LOCALE="1", LANGUAGE="pt_BR", LC_MESSAGES="pt_BR.UTF-8", LANG="es_ES.UTF-8")
        self.assertEqual(out, "unset|unset|es")
        out = self.sh('printf "%s" "$LANGUAGE"', SPARK_SYS_LOCALE="1", SPARK_SYS_LANGUAGE="es", LANGUAGE="pt_BR")
        self.assertEqual(out, "es")
        out = self.sh('printf "%s" "$LANGUAGE"', LANGUAGE="pt_BR")
        self.assertEqual(out, "pt_BR", "outside a session spark-shell started, the environment is left as it is")

    def test_a_change_is_written_for_the_apps_started_after_it(self):
        self.sh("lang_session", ui="pt_BR")
        env = self.home / "run" / "spark-shell.env"
        self.assertEqual(env.read_text(), "LANGUAGE=pt_BR\nLC_MESSAGES=pt_BR.UTF-8\n")
        self.sh("lang_session", ui="auto")
        self.assertEqual(env.read_text(), "-LANGUAGE\n-LC_MESSAGES\n")

    def test_wm_exec_adds_the_language_only_after_a_change(self):
        compositor = '. "$REPO/src/compositor.sh"; wm_exec "mousepad note.md"'
        session = "LANGUAGE=pt_BR,LC_MESSAGES=pt_BR.UTF-8"
        self.sh(compositor, ui="pt_BR", SPARK_SESSION_ENV=session)
        self.sh(compositor, ui="es", SPARK_SESSION_ENV=session)
        self.sh(compositor, ui="es")
        log = (self.home / "swaymsg.log").read_text().splitlines()
        self.assertEqual(log, ["-- exec mousepad note.md", "-- exec env -u LC_MESSAGES LANGUAGE=es mousepad note.md",
                               "-- exec mousepad note.md"])


class Python(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run_dir = self.temp.name

    def env(self, text, **given):
        Path(self.run_dir, "spark-shell.env").write_text(text)
        return {"XDG_RUNTIME_DIR": self.run_dir, **given}

    def test_the_file_sets_and_unsets(self):
        environ = self.env("LANGUAGE=es\n-LC_MESSAGES\n", LANGUAGE="pt_BR", LC_MESSAGES="pt_BR.UTF-8", LANG="C.UTF-8")
        self.assertEqual(sorted(spark_lang.session_env(environ)), ["LANGUAGE", "LC_MESSAGES"])
        self.assertEqual(environ, {"XDG_RUNTIME_DIR": self.run_dir, "LANGUAGE": "es", "LANG": "C.UTF-8"})
        self.assertEqual(spark_lang.session_env(environ), [], "the same again changes nothing")

    def test_only_the_two_names_and_plain_values(self):
        environ = self.env("LD_PRELOAD=/tmp/x.so\nLANG=es\nLANGUAGE=es;rm\n-PATH\n", PATH="/bin")
        self.assertEqual(spark_lang.session_env(environ), [])
        self.assertEqual(environ, {"XDG_RUNTIME_DIR": self.run_dir, "PATH": "/bin"})

    def test_no_file_or_no_runtime_folder_is_nothing(self):
        environ = {"XDG_RUNTIME_DIR": self.run_dir, "LANGUAGE": "pt_BR"}
        self.assertEqual(spark_lang.session_env(environ), [])
        self.assertEqual(spark_lang.session_env({"LANGUAGE": "pt_BR"}), [])
        self.assertEqual(spark_lang.session_env({"XDG_RUNTIME_DIR": "relative"}), [])


if __name__ == "__main__":
    unittest.main()
