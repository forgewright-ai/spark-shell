#!/usr/bin/env python3
"""A root step from its row (src/system.sh system_step, lib/step_root.sh): its terminal window says what it installs
and starts before sudo asks the password, closes by itself when the step ends well and stays open with the error when
not; a refused password and a window closed leave nothing half done and nothing said as done. Every case runs against
stand-ins in a scratch home and a scratch root: no real package, service, network file or sudo."""
import json
import os
import pty
import termios
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
# every case runs in an empty folder and must leave it empty: a provider that writes beside itself (a quote that ends a
# jq program early made the shell redirect "-> the" into a file named the, in the tree, at b0c02085) fails the case
WORK = Path(tempfile.mkdtemp(prefix="steps-cwd."))
os.chdir(WORK)
sys.path.insert(0, str(REPO / "test"))
from mcp_client import Provider  # noqa: E402

# system_step on its own: the desktop answers, and the window it would open is a file the case runs itself
STEP = '''REPO=$1; shift
. "$REPO/src/core.sh"; . "$REPO/src/lang.sh"; . "$REPO/src/system.sh"
wm_up() { :; }
term_run_bare() { printf 'foot %s' "$1"; }
win_exec() { printf '%s\\n' "${1#foot sh }" > "$HOME/window"; }
system_step "$@"
'''
# sudo: -v asks (the password, as the window shows it), refused when the case says so; -n runs what it is given
SUDO = '''#!/bin/sh
if [ "$1" = -v ]; then echo '[sudo] password:'; [ ! -e "$HOME/refuse" ] || exit 1; exit 0; fi
[ "$1" = -n ] && shift
SUDO_USER=${SUDO_USER:-person}; export SUDO_USER   # as sudo says who ran it
echo "$*" >> "$HOME/sudo.log"
exec "$@"
'''


def stub(folder, name, text):
    (folder / name).write_text(text)
    (folder / name).chmod(0o755)


class Home:
    """A scratch home with stand-ins first on PATH."""

    def __init__(self, case):
        self.root = Path(tempfile.mkdtemp(prefix="steps."))
        case.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        case.addCleanup(lambda: case.assertEqual(sorted(os.listdir(WORK)), [], "written in the working folder"))
        self.bins = self.root / "bin"
        self.bins.mkdir()
        (self.root / "native").mkdir()
        stub(self.bins, "sudo", SUDO)
        self.env = {**os.environ, "PATH": f"{self.bins}:{os.environ['PATH']}", "HOME": str(self.root),
                    "XDG_STATE_HOME": str(self.root / "state"), "XDG_CONFIG_HOME": str(self.root / "config"),
                    "SPARK_SHELL_ROOT": str(self.root / "native"), "SPARK_LANG": "en", "SPARK_SHELL_NO_APPLY": "1"}
        for name in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY"):
            self.env.pop(name, None)

    def plan(self, *lines):
        path = self.root / "plan"
        path.write_text("".join(f"{k}\t{v}\n" for k, v in lines))
        return path

    def open(self, step, plan):
        """system_step STEP PLAN -> its line; the window's script is kept to run"""
        run = subprocess.run(["sh", "-c", STEP, "step", str(REPO), step, str(plan)], env=self.env,
                             capture_output=True, text=True, timeout=30)
        return run

    def window(self, stdin="\n", hangup_after=None, tty=None, env=None):
        """the window's script run as foot runs it; HANGUP_AFTER seconds on, the window is closed (a hangup to its group).
        TTY: the keys typed on the window's own terminal (a pty, as foot's), in place of STDIN's pipe"""
        script = (self.root / "window").read_text().strip()
        master = None
        if tty is not None:
            master, slave = pty.openpty()
            # no echo: what is typed is not written back to a master nobody reads, which a closing terminal waits to drain
            attrs = termios.tcgetattr(slave)
            attrs[3] &= ~termios.ECHO
            termios.tcsetattr(slave, termios.TCSANOW, attrs)
            p = subprocess.Popen(["sh", script], env=env or self.env, stdin=slave, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, start_new_session=True)
            os.close(slave)
            os.write(master, tty.encode())
            stdin = None
        else:
            p = subprocess.Popen(["sh", script], env=env or self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            if hangup_after is None:
                out, _ = p.communicate(stdin, timeout=60)
                return p.returncode, out
        finally:
            if master is not None and hangup_after is None:
                os.close(master)
        time.sleep(hangup_after)
        os.killpg(p.pid, signal.SIGHUP)
        out, _ = p.communicate(timeout=10)
        return p.returncode, out

    def failed(self, step):
        return (self.root / "state/spark-shell/system" / f"step.{step}.failed").exists()


class SharedPath(unittest.TestCase):
    def setUp(self):
        self.h = Home(self)
        # the root half, as sudo runs it: a stand-in step_root.sh that says what it was given, then does as the case says
        self.half = self.h.root / "half"
        self.h.env["STEP_HALF"] = str(self.half)
        stub(self.h.bins, "sh", '#!/bin/sh\ncase $1 in */lib/step_root.sh) shift; exec /bin/sh "$STEP_HALF" "$@" ;; esac\nexec /bin/sh "$@"\n')

    def test_words_before_the_password_and_closes_by_itself_on_success(self):
        self.half.write_text('echo "root half $*"\necho @installing network-manager\n')
        run = self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("say", "installs network-manager"),
                                              ("arg", "apt"), ("arg", "network-manager")))
        self.assertEqual((run.returncode, run.stdout.strip()), (0, "opened a terminal: set up wi-fi"), run.stderr)
        code, out = self.h.window(stdin="")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertLess(lines.index("installs network-manager"), lines.index("[sudo] password:"), out)
        self.assertIn("root half wifi apt network-manager", lines)
        self.assertIn("installing network-manager", lines)   # a key said in words, never as @installing
        self.assertNotIn("press Enter to close", out)
        self.assertFalse(self.h.failed("wifi"))

    def test_a_failure_stays_open_with_its_error_and_is_kept_for_the_page(self):
        self.half.write_text('echo "E: unable to locate package"\nexit 100\n')
        self.h.open("printing", self.h.plan(("say", "set up printing"), ("arg", "apt")))
        code, out = self.h.window()
        self.assertNotEqual(code, 0)
        self.assertIn("E: unable to locate package", out)
        self.assertIn("the step stopped: earlier changes stay", out)
        self.assertTrue(out.rstrip().endswith("press Enter to close"), out)
        self.assertTrue(self.h.failed("printing"))

    def test_sudo_refused_changes_nothing_and_says_nothing_done(self):
        (self.h.root / "refuse").touch()
        self.half.write_text('echo ran > "$HOME/ran"\n')
        self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("arg", "apt")))
        code, out = self.h.window()
        self.assertNotEqual(code, 0)
        self.assertIn("sudo refused: nothing was changed", out)
        self.assertFalse((self.h.root / "ran").exists())
        self.assertFalse((self.h.root / "sudo.log").exists())
        self.assertFalse(self.h.failed("wifi"))   # nothing tried: the row stays the step

    def test_a_window_closed_mid_step_cuts_nothing_in_half(self):
        # the root half ignores the hangup, as lib/step_root.sh's first line does, and ends its work
        trap = (REPO / "lib/step_root.sh").read_text().split("\n")
        self.assertIn("trap '' HUP INT QUIT TERM", trap[:12])
        self.half.write_text("trap '' HUP INT QUIT TERM\necho first > \"$HOME/work\"\nsleep 2\necho second >> \"$HOME/work\"\n")
        self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("arg", "apt")))
        self.h.window(hangup_after=1)
        for _ in range(50):
            if (self.h.root / "work").exists() and "second" in (self.h.root / "work").read_text():
                break
            time.sleep(0.1)
        self.assertEqual((self.h.root / "work").read_text().split(), ["first", "second"])
        self.assertFalse(self.h.failed("wifi"))   # nothing said as done or failed: the page reads the machine

    def test_only_literal_steps_and_plain_words_reach_root(self):
        self.half.write_text("echo ran\n")
        run = self.h.open("anything", self.h.plan(("say", "x"), ("arg", "apt")))
        self.assertNotEqual(run.returncode, 0)
        for bad in ("a b", "-x", "a;b", "$(id)", ""):
            run = self.h.open("wifi", self.h.plan(("say", "set up wi-fi"), ("arg", bad)))
            self.assertEqual((run.returncode, run.stdout.strip()), (1, "could not open a terminal"), bad)
        self.assertFalse((self.h.root / "window").exists())

    def test_the_root_half_refuses_what_it_does_not_take(self):
        for args in (["wifi", "a b"], ["nothing"], []):
            run = subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), *args], env=self.h.env,
                                 capture_output=True, text=True, timeout=10)
            self.assertEqual((run.returncode, run.stdout.strip()), (2, "@bad-argument"), args)

# sway: it answers, an exec is a window whose script the case runs itself, and the window's event follows
SWAY = """#!/bin/sh
case "$*" in
    '-t get_version') echo '{"human_readable": "stand-in"}' ;;
    *subscribe*) echo '{"success": true}'; sleep 0.5; echo '{"change":"new"}' ;;
    '-- exec '*) shift 2; echo "$*" >> "$HOME/exec.log"; printf '%s\\n' "${*#foot sh }" > "$HOME/window"; echo '[{"success": true}]' ;;
    *) echo '[]' ;;
esac
"""
# the machine's network as the step reads it: ip from files, a name that resolves while names/ is there
IP = """#!/bin/sh
case "$*" in
    '-o addr show dev '*) i=$5; [ -f "$HOME/net/addr.$i" ] && cat "$HOME/net/addr.$i"; exit 0 ;;
    'route show default') [ ! -f "$HOME/net/route" ] || cat "$HOME/net/route"; exit 0 ;;
esac
exit 0
"""
# NetworkManager as the step and the page read it: running once the step started it; its wi-fi device usable, or
# "unavailable" where the case says so (no supplicant, no firmware)
NMCLI = """#!/bin/sh
[ -e "$HOME/nm-running" ] || exit 1
st=disconnected; [ ! -e "$HOME/wifi-unavailable" ] || st=unavailable
case "$*" in
    '-t -f RUNNING general') echo running ;;
    'radio wifi') echo enabled ;;
    '-g GENERAL.NM-MANAGED device show '*) echo yes ;;
    '-t -f TYPE,STATE device') printf 'ethernet:unmanaged\nwifi:%s\n' "$st" ;;
    '-t -f DEVICE,STATE device') printf 'eth0:unmanaged\nwlan0:%s\n' "$st" ;;
esac
exit 0
"""
GETENT = '#!/bin/sh\n[ -e "$HOME/net/names" ] && ! grep -q broken "$SPARK_SHELL_ROOT/etc/resolv.conf" 2>/dev/null\n'
# apt-get and systemctl: what they were asked, and whether our wired file stood there when the install ran;
# NetworkManager started takes the route where the case says so, and stopped gives it back
APT = """#!/bin/sh
for a; do echo "<$a>"; done > "$HOME/apt.args"
echo "apt-get $* wired=$([ -f "$SPARK_SHELL_ROOT/etc/NetworkManager/conf.d/spark-shell-wired.conf" ] && echo yes || echo no)" >> "$HOME/root.log"
[ ! -e "$HOME/slow" ] || sleep 2
# Debian's package starts the service it installs; the case's install then fails
if [ -e "$HOME/apt-starts-nm" ]; then systemctl enable --now NetworkManager; exit 100; fi
[ ! -e "$HOME/cupsd-after" ] || cp "$HOME/cupsd-after" "$SPARK_SHELL_ROOT/etc/cups/cupsd.conf"
"""
SYSTEMCTL = """#!/bin/sh
echo "systemctl $*" >> "$HOME/root.log"
case "$*" in
    'enable --now NetworkManager') touch "$HOME/nm-running"; [ ! -e "$HOME/net/takes-route" ] || mv "$HOME/net/route" "$HOME/net/route.kept"
        [ ! -e "$HOME/net/takes-route-later" ] || ( sleep 3; mv "$HOME/net/route" "$HOME/net/route.kept" ) </dev/null >/dev/null 2>&1 &
        [ ! -e "$HOME/net/takes-names" ] || { rm -f "$SPARK_SHELL_ROOT/etc/resolv.conf"; printf '# Generated by NetworkManager\nnameserver broken\n' > "$SPARK_SHELL_ROOT/etc/resolv.conf"; } ;;
    'disable --now NetworkManager') rm -f "$HOME/nm-running"; [ ! -f "$HOME/net/route.kept" ] || mv "$HOME/net/route.kept" "$HOME/net/route" ;;
esac
"""
# id: the account's uid and groups as the case gives them, else this one's
ID = """#!/bin/sh
case "$*" in
    -u) [ -f "$HOME/uid" ] && cat "$HOME/uid" || /usr/bin/id -u ;;
    -nG|-Gn|"-nG "*) [ -f "$HOME/groups" ] && cat "$HOME/groups" || echo sudo ;;
    *) exec /usr/bin/id "$@" ;;
esac
"""
ROWS_BAD = ("spark-shell ", "sudo ", "run:")


class Wifi(unittest.TestCase):
    """The wi-fi page where no wi-fi service answers: what holds the interface decides the one row"""

    def setUp(self):
        h = self.h = Home(self)
        for name in ("nmcli", "iwctl", "wpa_cli", "rfkill", "networkctl", "pkill", "dbus-send", "usermod"):
            stub(h.bins, name, "#!/bin/sh\nexit 1\n")
        stub(h.bins, "timeout", '#!/bin/sh\nshift\nexec "$@"\n')
        stub(h.bins, "uname", '#!/bin/sh\ncase "$*" in -s|"") echo Linux ;; *) exec /usr/bin/uname "$@" ;; esac\n')   # wi-fi's page is Linux's
        for name, text in (("swaymsg", SWAY), ("ip", IP), ("getent", GETENT), ("apt-get", APT), ("systemctl", SYSTEMCTL), ("id", ID), ("nmcli", NMCLI)):
            stub(h.bins, name, text)
        sysfs, self.proc, native = h.root / "sys", h.root / "proc", h.root / "native"
        for iface, wireless, state in (("wlan0", True, "down"), ("eth0", False, "up")):
            d = sysfs / "class/net" / iface
            (d / "device").mkdir(parents=True)
            (d / "type").write_text("1\n")
            (d / "operstate").write_text(state + "\n")
            if wireless:
                (d / "wireless").mkdir()
        self.proc.mkdir()
        (self.proc / "1").mkdir()
        (self.proc / "1/comm").write_text("systemd\n")
        (self.proc / "1/cmdline").write_bytes(b"/sbin/init\0")
        (native / "run/systemd/system").mkdir(parents=True)
        (native / "etc/network/interfaces.d").mkdir(parents=True)
        (native / "etc/resolv.conf").write_text("nameserver 192.0.2.53\n")
        (native / "etc/network/interfaces").write_text("source /etc/network/interfaces.d/*\nauto lo\niface lo inet loopback\n")
        net = h.root / "net"
        net.mkdir()
        (net / "addr.eth0").write_text("2: eth0    inet 192.0.2.20/24 brd 192.0.2.255 scope global eth0\n")
        (net / "route").write_text("default via 192.0.2.1 dev eth0\n")
        (net / "names").touch()
        (h.root / "os-release").write_text("ID=debian\n")
        self.running("wpa_supplicant", "-u", "-s", "-O", "/run/wpa_supplicant")   # Debian's, installed and idle: dbus waits for a manager
        h.env.update({"SPARK_SHELL_SYS": str(sysfs), "SPARK_SHELL_PROC": str(self.proc), "SPARK_OS_RELEASE": str(h.root / "os-release"),
                      "SWAYSOCK": str(h.root / "sway.sock"), "XDG_RUNTIME_DIR": str(h.root / "run"), "XDG_DATA_HOME": str(h.root / "data"),
                      "STEP_SETTLE": "2", "STEP_WHOLE": "0"})
        (h.root / "run").mkdir(mode=0o700)
        (h.root / "config/spark-shell").mkdir(parents=True)
        (h.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")

    def running(self, *argv):
        pid = str(100 + len(list(self.proc.iterdir())))
        (self.proc / pid).mkdir()
        (self.proc / pid / "comm").write_text(argv[0][:15] + "\n")
        (self.proc / pid / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")

    def row(self, lang="en"):
        env = dict(self.h.env, SPARK_LANG=lang)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], env) as p:
            rows = p.rows("wifi")
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def fact(self, key, value):
        r = self.row()
        self.assertEqual((r["id"], r.get("row_kind"), r["tool"], r["text"], r["columns"]), ("wifi:row:" + key, "fact", None, "wi-fi", [value]), r)

    def test_installed_and_idle_is_offered_as_a_step(self):
        r = self.row()
        self.assertEqual((r["id"], r.get("row_kind"), r["text"]), ("wifi:row:setup", "does", "set up wi-fi"), r)
        self.assertEqual((r["tool"]["name"], r["tool"]["arguments"], r["tool"].get("said")), ("wifi_setup", {}, "set up"), r)

    def test_associated_is_not(self):
        (self.h.root / "sys/class/net/wlan0/operstate").write_text("up\n")
        self.fact("service", "managed by another program")

    def test_an_address_is_not(self):
        (self.h.root / "net/addr.wlan0").write_text("3: wlan0    inet 198.51.100.5/24 scope global wlan0\n")
        self.fact("service", "managed by another program")

    def test_a_stanza_in_interfaces_d_is_not(self):
        (self.h.root / "native/etc/network/interfaces.d/wlan0").write_text("allow-hotplug wlan0\niface wlan0 inet dhcp\n  wpa-conf /etc/wpa_supplicant/wpa_supplicant.conf\n")
        self.fact("service", "managed by ifupdown")

    def test_wpa_supplicant_for_the_interface_is_not(self):
        self.running("wpa_supplicant", "-B", "-i", "wlan0", "-c", "/etc/wpa_supplicant/wpa_supplicant.conf")
        self.fact("service", "managed by wpa_supplicant")

    def test_dhcpcd_on_every_interface_is_not_and_one_kept_off_it_is_offered(self):
        self.running("dhcpcd", "-q", "-b")
        self.fact("service", "managed by dhcpcd")
        (self.h.root / "native/etc/dhcpcd.conf").write_text("denyinterfaces wlan0\n")
        self.assertEqual(self.row()["id"], "wifi:row:setup")

    def test_systemd_networkd_on_the_wi_fi_interface_shows_by_its_short_name_within_30_letters(self):
        self.running("systemd-network")
        stub(self.h.bins, "networkctl", '#!/bin/sh\nprintf \'IDX LINK TYPE OPERATIONAL SETUP\\n  2 eth0 ether routable configured\\n  3 wlan0 wlan off configured\\n\'\n')
        self.fact("service", "managed by networkd")
        r = self.row("pt_BR")
        self.assertEqual(r["columns"], ["gerenciado por networkd"], r)
        self.assertLessEqual(len(r["columns"][0]), 30)

    def test_another_manager_running_is_not(self):
        self.running("connmand", "-n")
        self.fact("service", "managed by connman")

    def test_a_file_that_sets_unmanaged_devices_is_the_fact(self):
        conf = self.h.root / "native/etc/NetworkManager/conf.d"
        conf.mkdir(parents=True)
        (conf / "10-mine.conf").write_text("[keyfile]\nunmanaged-devices=interface-name:eth1\n")
        self.fact("service", "excluded by a setting")

    def test_a_family_not_on_the_list_is_the_fact(self):
        (self.h.root / "os-release").write_text("ID=fedora\n")
        self.fact("service", "no wi-fi service is running")

    def test_an_account_that_is_no_administrator_is_told_so(self):
        (self.h.root / "uid").write_text("1000\n")
        (self.h.root / "groups").write_text("users audio\n")
        self.fact("power", "needs an administrator")

    def test_no_row_names_a_command_in_any_language(self):
        states = [lambda: None, lambda: (self.h.root / "sys/class/net/wlan0/operstate").write_text("up\n"),
                  lambda: (self.h.root / "os-release").write_text("ID=arch\n")]
        for make in states:
            make()
            for lang in ("en", "es", "pt_BR"):
                r = self.row(lang)
                said = " ".join([r["text"], *r["columns"]])
                self.assertFalse([b for b in ROWS_BAD if b in said], (lang, said))
                self.assertNotIn("NetworkManager", r["text"])   # the old row that installed it is gone

    def open_window(self):
        """wifi_setup from its row, as one Enter on it sends it: a terminal window opens, and nothing is said as done"""
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], dict(self.h.env)) as p:
            got = p.call("wifi_setup")
        self.assertEqual(got.get("structuredContent"), {"opened": True, "status": "succeeded"}, got)
        self.assertEqual((self.h.root / "exec.log").read_text().split()[:2], ["foot", "sh"])

    def setup_step(self, typed="yes\n\n"):
        """the window wifi_setup opens, run with TYPED on its own terminal; -> its exit and what it showed"""
        self.open_window()
        return self.h.window(tty=typed)

    def assert_nothing_installed(self, out):
        self.assertIn("wi-fi is not set up without a typed yes", out)
        self.assertFalse((self.h.root / "root.log").exists(), out)
        self.assertFalse((self.h.root / "sudo.log").exists(), out)
        self.assertFalse((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists())

    def test_one_enter_opens_the_terminal_with_no_question_before_it(self):
        tools = {}
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], dict(self.h.env)) as p:
            for t in p.ask("tools/list")["result"]["tools"]:
                tools[t["name"]] = t
        t = tools["wifi_setup"]
        # no destructive hint: the dialog asks no question and no typed yes of its own (the window asks it)
        self.assertEqual((t["annotations"]["destructiveHint"], t["_meta"]), (False, {"spark-shell/opens": True, "spark-shell/person": True}), t)
        self.open_window()
        self.assertFalse((self.h.root / "root.log").exists())   # opening it starts nothing

    def test_a_model_or_mcp_caller_cannot_start_it(self):
        import mcp_client
        kept = mcp_client.PROTECTED
        mcp_client.PROTECTED = kept - {"wifi_setup"}   # no local person's grant: what a model or another MCP client sends
        try:
            with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], dict(self.h.env)) as p:
                got = p.ask("tools/call", {"name": "wifi_setup", "arguments": {}})
        finally:
            mcp_client.PROTECTED = kept
        self.assertIn("requires local human authorization", got["error"]["message"], got)
        self.assertFalse((self.h.root / "exec.log").exists())
        self.assertFalse((self.h.root / "window").exists())

    def test_a_typed_yes_comes_before_the_password(self):
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("type yes to set up wi-fi: "), out.index("[sudo] password:"), out)

    def test_the_prompt_the_word_and_the_refusal_agree_in_each_language(self):
        for lang, prompt, word, no, refusal in (
                ("pt_BR", "digite sim para configurar o wi-fi: ", "sim", "não", "o wi-fi não é configurado sem digitar sim"),
                ("es", "escribe sí para configurar el wi-fi: ", "sí", "no", "el wi-fi no se configura sin escribir sí")):
            self.h.env["SPARK_LANG"] = lang
            (self.h.root / "root.log").unlink(missing_ok=True)
            (self.h.root / "nm-running").unlink(missing_ok=True)   # the language before started it: the step stands again
            code, out = self.setup_step(no + "\n\n")
            self.assertIn(prompt, out)
            self.assertIn(refusal, out)
            self.assertFalse((self.h.root / "root.log").exists(), out)
            code, out = self.setup_step(word + "\n\n")
            self.assertEqual(code, 0, out)
            self.assertIn("enable --now NetworkManager", (self.h.root / "root.log").read_text())

    def test_no_and_an_empty_answer_install_nothing(self):
        for typed in ("no\n\n", "\n\n"):
            (self.h.root / "exec.log").unlink(missing_ok=True)
            code, out = self.setup_step(typed)
            self.assertNotEqual(code, 0, out)
            self.assert_nothing_installed(out)
            self.assertNotIn("[sudo] password:", out)

    def test_a_sudo_that_asks_nothing_still_waits_for_the_typed_yes(self):
        stub(self.h.bins, "sudo", '#!/bin/sh\n[ "$1" = -v ] && exit 0\n[ "$1" = -n ] && shift\necho "$*" >> "$HOME/sudo.log"\nexec "$@"\n')   # NOPASSWD
        code, out = self.setup_step("no\n\n")
        self.assertNotEqual(code, 0, out)
        self.assert_nothing_installed(out)
        code, out = self.setup_step("yes\n\n")
        self.assertEqual(code, 0, out)
        self.assertIn("enable --now NetworkManager", (self.h.root / "root.log").read_text())

    def test_a_piped_yes_installs_nothing(self):
        self.open_window()
        code, out = self.h.window(stdin="yes\n\n")   # not the window's own terminal
        self.assertNotEqual(code, 0, out)
        self.assert_nothing_installed(out)

    def test_yes_from_the_command_or_the_environment_never_stands_for_it(self):
        env = dict(self.h.env, YES="1", SPARK_SHELL_YES="1")
        for how in ({"stdin": ""}, {"tty": "\n\n"}):
            run = subprocess.run(["sh", str(REPO / "spark-shell"), "desktop", "network", "setup", "--yes"], env=env,
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)   # it opens the window and asks nothing here
            self.assertFalse((self.h.root / "root.log").exists())
            code, out = self.h.window(env=env, **how)
            self.assertNotEqual(code, 0, out)
            self.assert_nothing_installed(out)

    def test_the_step_writes_our_file_before_the_install_where_another_program_holds_a_wired_link(self):
        self.running("dhcpcd", "eth0")   # dhcpcd on the wired link alone: wi-fi is free, the wired link is not ifupdown's
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        log = (self.h.root / "root.log").read_text()
        self.assertIn("install -y -qq --no-install-recommends network-manager wpasupplicant wired=yes", log)
        self.assertIn("systemctl enable --now NetworkManager", log)
        f = self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf"
        self.assertEqual(f.read_text(), "[keyfile]\nunmanaged-devices=type:ethernet\n")
        self.assertEqual(f.stat().st_mode & 0o777, 0o644)
        lines = out.splitlines()
        self.assertLess(lines.index("installs network-manager wpasupplicant"), lines.index("type yes to set up wi-fi: [sudo] password:"), out)
        self.assertLess(lines.index("starts NetworkManager now and with the computer"), lines.index("type yes to set up wi-fi: [sudo] password:"), out)

    def test_the_two_packages_reach_apt_as_two_words_and_the_window_names_both(self):
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        args = (self.h.root / "apt.args").read_text().split("\n")
        self.assertEqual(args[-3:], ["<network-manager>", "<wpasupplicant>", ""], args)
        self.assertLess(out.index("installs network-manager wpasupplicant"), out.index("[sudo] password:"), out)

    def test_a_bad_word_among_the_packages_ends_before_our_file_or_apt(self):
        self.running("dhcpcd", "eth0")
        for bad in ("x;id", "a b", "-o", "$(id)", ""):
            run = subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), "wifi", "apt", "systemd", "yes", "localhost", "network-manager", bad],
                                 env=self.h.env, capture_output=True, text=True, timeout=10)
            self.assertEqual((run.returncode, run.stdout.strip()), (2, "@bad-argument"), bad)
            self.assertFalse((self.h.root / "root.log").exists(), bad)
            self.assertFalse((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists(), bad)
        run = subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), "wifi", "apt", "systemd", "yes", "localhost"],
                             env=self.h.env, capture_output=True, text=True, timeout=10)
        self.assertEqual((run.returncode, run.stdout.strip()), (2, "@bad-argument"), "no package")

    def test_wi_fi_that_stays_unavailable_is_said_and_not_undone_and_the_page_shows_the_fact(self):
        self.running("dhcpcd", "eth0")
        (self.h.root / "wifi-unavailable").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0, out)
        self.assertIn("NetworkManager runs, but wi-fi is not available", out)
        log = (self.h.root / "root.log").read_text()
        self.assertNotIn("disable --now NetworkManager", log)   # the wired side is whole: nothing undone
        self.assertTrue((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists())
        self.radio_and_unavailable()   # NetworkManager holds it now: the fact, never the step again

    def radio_and_unavailable(self, lang="en"):
        """the radio's switch first, then the fact: two rows, so a page open stays open"""
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], dict(self.h.env, SPARK_LANG=lang)) as p:
            rows = p.rows("wifi")
        self.assertEqual(len(rows), 2, rows)
        self.assertEqual((rows[0].get("row_kind"), rows[0]["switch"]["on"] if rows[0].get("switch") else None), ("switch", True), rows[0])
        self.assertEqual((rows[1].get("row_kind"), rows[1]["tool"], rows[1]["columns"]), ("fact", None, ["not available" if lang == "en" else "indisponível"]), rows[1])

    def test_radio_on_and_the_device_unavailable_gives_the_switch_and_the_fact(self):
        (self.h.root / "nm-running").touch()   # NetworkManager runs; its supplicant has not answered yet
        (self.h.root / "wifi-unavailable").touch()
        self.radio_and_unavailable()
        self.radio_and_unavailable("pt_BR")

    def test_a_wired_link_of_ifupdown_has_our_file_too(self):
        (self.h.root / "native/etc/network/interfaces").write_text("auto eth0\niface eth0 inet dhcp\n")
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        self.assertIn("network-manager wpasupplicant wired=yes", (self.h.root / "root.log").read_text())
        self.assertTrue((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists())

    def test_a_wired_link_of_networkd_has_our_file_too(self):
        self.running("systemd-network")
        stub(self.h.bins, "networkctl", '#!/bin/sh\nprintf \'IDX LINK TYPE OPERATIONAL SETUP\\n  2 eth0 ether routable configured\\n  3 wlan0 wlan off unmanaged\\n\'\n')
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        self.assertIn("network-manager wpasupplicant wired=yes", (self.h.root / "root.log").read_text())

    def test_a_route_lost_three_seconds_after_the_start_is_undone(self):
        self.h.env["STEP_WHOLE"] = "6"
        (self.h.root / "net/takes-route-later").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0, out)
        self.assertIn("lost: the default route through 192.0.2.1", out)
        self.assertIn("systemctl disable --now NetworkManager", (self.h.root / "root.log").read_text())

    def test_names_lost_through_resolv_conf_come_back(self):
        (self.h.root / "net/takes-names").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0, out)
        self.assertIn("lost: name lookup (deb.debian.org)", out)
        self.assertEqual((self.h.root / "native/etc/resolv.conf").read_text(), "nameserver 192.0.2.53\n")
        self.assertIn("the network is back as it was: NetworkManager is installed and off", out)

    def test_an_install_that_starts_the_service_then_fails_is_undone(self):
        (self.h.root / "apt-starts-nm").touch()
        (self.h.root / "net/takes-route").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0, out)
        log = (self.h.root / "root.log").read_text()
        self.assertIn("systemctl disable --now NetworkManager", log)
        self.assertFalse((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists())
        self.assertIn("the network is back as it was\n", out)
        self.assertNotIn("NetworkManager is installed and off", out)
        self.assertTrue(self.h.failed("wifi"))

    def test_pid_1_that_cannot_be_read_is_held(self):
        shutil.rmtree(self.h.root / "proc/1")   # hidepid: other accounts' processes are not listed
        self.fact("service", "managed by another program")

    def test_a_lost_route_is_undone(self):
        self.running("dhcpcd", "eth0")
        (self.h.root / "net/takes-route").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0)
        log = (self.h.root / "root.log").read_text()
        self.assertIn("systemctl disable --now NetworkManager", log)
        self.assertFalse((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists())
        self.assertIn("lost: the default route through 192.0.2.1", out)
        self.assertIn("the network is back as it was: NetworkManager is installed and off", out)
        self.assertTrue(self.h.failed("wifi"))

    def test_a_window_closed_during_the_install_still_ends_the_step_whole(self):
        (self.h.root / "slow").touch()
        env = dict(self.h.env)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], env) as p:
            p.call("wifi_setup")
        self.h.window(tty="yes\n", hangup_after=1.5)
        for _ in range(100):
            log = self.h.root / "root.log"
            if log.exists() and "enable --now NetworkManager" in log.read_text():
                break
            time.sleep(0.1)
        self.assertIn("systemctl enable --now NetworkManager", (self.h.root / "root.log").read_text())

    def test_sudo_refused_installs_nothing(self):
        (self.h.root / "refuse").touch()
        code, out = self.setup_step("yes\n\n")
        self.assertNotEqual(code, 0)
        self.assertIn("sudo refused: nothing was changed", out)
        self.assertFalse((self.h.root / "root.log").exists())


# CUPS's client: answers once its service started (cups-up), else as a scheduler that is not running
LPSTAT = """#!/bin/sh
if [ -e "$HOME/cups-up" ]; then [ "$1" != -r ] || { [ "${LC_ALL:-}" = C ] && echo 'scheduler is running' || echo 'el planificador está en ejecución'; }; exit 0; fi
echo 'lpstat: scheduler is not running' >&2; [ "$1" = -r ] && echo 'scheduler is not running'; exit 1
"""
PRINT_SYSTEMCTL = """#!/bin/sh
echo "systemctl $*" >> "$HOME/root.log"
[ "$*" != 'enable --now cups' ] || [ -e "$HOME/cups-mute" ] || touch "$HOME/cups-up"
"""


def without(folder, names):
    """FOLDER: every program of PATH but NAMES, a link each: a machine where those are not installed"""
    folder.mkdir()
    for d in os.environ["PATH"].split(os.pathsep):
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            if name in names or (folder / name).exists():
                continue
            path = os.path.join(d, name)
            if os.access(path, os.X_OK) and not os.path.isdir(path):
                (folder / name).symlink_to(path)


class Printing(unittest.TestCase):
    """The printing and scanners pages with no CUPS: the step set up printing, and the facts beside it"""

    def setUp(self):
        h = self.h = Home(self)
        machine = h.root / "machine"
        without(machine, {"lpstat", "lpadmin", "lpinfo", "lpoptions", "lp", "cancel", "cupsenable", "cupsdisable", "cupsaccept", "scanimage",
                          "sudo", "swaymsg", "apt-get", "systemctl", "id", "uname", "timeout", "sv", "usermod", "gpasswd", "adduser"})
        h.env["PATH"] = f"{h.bins}:{machine}"
        stub(h.bins, "timeout", '#!/bin/sh\nshift\nexec "$@"\n')
        stub(h.bins, "uname", '#!/bin/sh\ncase "$*" in -s|"") echo Linux ;; *) exec /usr/bin/uname "$@" ;; esac\n')
        for name, text in (("swaymsg", SWAY), ("apt-get", APT), ("systemctl", PRINT_SYSTEMCTL), ("id", ID)):
            stub(h.bins, name, text)
        for name in ("usermod", "gpasswd", "adduser"):   # no group is changed: a call is a mark the case finds
            stub(h.bins, name, f'#!/bin/sh\necho "{name} $*" >> "$HOME/groups.log"\n')
        native = h.root / "native"
        (native / "run/systemd/system").mkdir(parents=True)
        (native / "etc/cups").mkdir(parents=True)
        (native / "etc/cups/cupsd.conf").write_text("LogLevel warn\nListen localhost:631\nListen /run/cups/cups.sock\nBrowsing No\n")
        (native / "etc/cups/cups-files.conf").write_text("SystemGroup sys root wheel\n")   # Arch's and Fedora's: wheel may add
        (h.root / "groups").write_text("sudo wheel\n")
        (h.root / "os-release").write_text("ID=debian\n")
        (h.root / "run").mkdir(mode=0o700)
        (h.root / "config/spark-shell").mkdir(parents=True)
        (h.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        h.env.update({"SPARK_OS_RELEASE": str(h.root / "os-release"), "SWAYSOCK": str(h.root / "sway.sock"),
                      "XDG_RUNTIME_DIR": str(h.root / "run"), "XDG_DATA_HOME": str(h.root / "data"), "STEP_SETTLE": "2",
                      "SPARK_SHELL_SYS": str(h.root / "sys"), "SPARK_SHELL_PROC": str(h.root / "proc")})

    def cups_installed(self):
        stub(self.h.bins, "lpstat", LPSTAT)

    def rows(self, section="printers", lang="en"):
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], dict(self.h.env, SPARK_LANG=lang)) as p:
            return p.rows(section)

    def add_page(self):
        """printing's add a device, as its link opens it"""
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "printers"], self.h.env) as p:
            got = p.ask("resources/read", {"uri": "spark-shell://printers/rows/add"})
        return json.loads(got["result"]["contents"][0]["text"])

    def step_row(self, r, key):
        self.assertEqual((r["id"], r.get("row_kind"), r["text"]), (key, "does", "set up printing"), r)
        self.assertEqual((r["tool"]["name"], r["tool"]["arguments"], r["tool"].get("said")), ("printers_setup", {}, "set up"), r)

    def fact(self, r, key, text, value):
        self.assertEqual((r["id"], r.get("row_kind"), r["tool"], r["text"], r["columns"]), (key, "fact", None, text, [value]), r)

    def test_no_cups_is_the_step(self):
        rows = self.rows()
        self.assertEqual(len(rows), 1, rows)
        self.step_row(rows[0], "printers:setup")

    def test_cups_not_answering_is_the_step_and_the_fact_once_the_step_failed(self):
        self.cups_installed()
        self.step_row(self.rows()[0], "printers:setup")
        failed = self.h.root / "state/spark-shell/system/step.printing.failed"
        failed.parent.mkdir(parents=True, exist_ok=True)
        failed.write_text("1\n")
        rows = self.rows()
        self.fact(rows[0], "printers:why", "printers", "cups unavailable: start or reconnect to cups")   # Enter never loops on it
        (self.h.root / "cups-up").touch()
        self.rows()
        self.assertFalse(failed.exists())   # CUPS answers: the next silence is a step again

    def test_an_account_that_is_no_administrator_is_told_so(self):
        (self.h.root / "uid").write_text("1000\n")
        (self.h.root / "groups").write_text("users\n")
        self.fact(self.rows()[0], "printers:why", "printers", "needs an administrator")

    def test_cups_saying_no_to_this_account_is_the_fact_on_add_a_device(self):
        self.cups_installed()
        (self.h.root / "cups-up").touch()
        (self.h.root / "run/spark-shell-printers.admin").touch()
        add = [r for r in self.rows() if r["id"] == "printers:add"]
        self.assertEqual([(r["text"], r["children"]) for r in add], [("add a device", "spark-shell://printers/rows/add")])
        page = self.add_page()   # the fact stands on the page the link opens, with add by address lit
        self.fact(page["rows"][0], "printers:admin", "printers", "needs an administrator")
        self.assertEqual(page["opens_on"], "printers:address")

    def test_a_family_not_on_the_list_is_the_fact(self):
        (self.h.root / "os-release").write_text("ID=alpine\n")
        rows = self.rows()
        self.assertEqual((rows[0]["id"], rows[0].get("row_kind"), rows[0]["tool"]), ("printers:why", "fact", None), rows)

    def test_no_scanner_tool_and_no_cups_leaves_the_step_to_the_printers_row(self):
        self.assertEqual(self.rows("scanners"), [])   # printing's page is then the printers' one row

    def test_no_scanner_tool_is_printings_step_on_the_scanners_page(self):
        self.cups_installed()
        rows = self.rows("scanners")
        self.assertEqual(len(rows), 1, rows)
        self.step_row(rows[0], "scanners:row:setup")
        (self.h.root / "uid").write_text("1000\n")
        (self.h.root / "groups").write_text("users\n")
        self.fact(self.rows("scanners")[0], "scanners:row:why", "scanners", "needs an administrator")

    def test_no_row_names_a_command_in_any_language(self):
        for make in (lambda: None, self.cups_installed):
            make()
            for section in ("printers", "scanners"):
                for lang in ("en", "es", "pt_BR"):
                    for r in self.rows(section, lang):
                        said = " ".join([r["text"], *r["columns"]])
                        self.assertFalse([b for b in ROWS_BAD if b in said], (section, lang, said))

    def setup_step(self, section="printers", typed="yes\n\n\n"):
        """the window printers_setup opens, run with TYPED on its own terminal: the yes, then Enter where it waits"""
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.h.env) as p:
            got = p.call("printers_setup")
        self.assertEqual(got.get("structuredContent"), {"opened": True, "status": "succeeded"}, got)
        self.cups_installed()   # the install puts CUPS's client there
        return self.h.window(tty=typed)

    def test_one_enter_a_typed_yes_and_one_password_give_add_a_device(self):
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        log = (self.h.root / "root.log").read_text()
        self.assertIn("install -y -qq --no-install-recommends cups sane-utils sane-airscan", log)
        self.assertIn("systemctl disable --now cups-browsed", log)
        self.assertIn("systemctl enable --now cups", log)
        self.assertFalse((self.h.root / "groups.log").exists())   # no group is changed
        lines = out.splitlines()
        self.assertLess(lines.index("installs cups sane-utils sane-airscan"), lines.index("type yes to set up printing: [sudo] password:"), out)
        self.assertLess(lines.index("starts cups now and with the computer"), lines.index("type yes to set up printing: [sudo] password:"), out)
        self.assertIn("add a device", [r["text"] for r in self.rows()])

    def lpadmin(self, system_group="root lpadmin"):
        """Debian's CUPS after its install: the group lpadmin, and cups-files.conf giving printing to SYSTEM_GROUP"""
        (self.h.root / "native/etc/group").write_text("root:x:0:\nsudo:x:27:person\nlpadmin:x:120:\n")
        (self.h.root / "native/etc/cups/cups-files.conf").write_text("SystemGroup %s\n" % system_group)

    def test_the_step_adds_the_person_who_ran_it_to_lpadmin_alone(self):
        self.lpadmin()
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.h.root / "groups.log").read_text(), "usermod -aG lpadmin person\n")   # no other group
        said = "adds you to the lpadmin group: you can add and remove printers without a password"
        self.assertLess(out.index(said), out.index("[sudo] password:"), out)
        self.assertIn("you are in the lpadmin group: you can add and remove printers without a password", out)
        self.assertEqual((self.h.root / "native/etc/cups/cups-files.conf").read_text(), "SystemGroup root lpadmin\n")

    def test_a_system_group_without_lpadmin_joins_nothing_and_says_who_adds_where_none_holds_the_person(self):
        for group, mine, line in (("sys root wheel", "sudo wheel", False), ("sys root wheel", "sudo", True), ("lpadmin sys root", "sudo", True)):
            (self.h.root / "cups-up").unlink(missing_ok=True)   # the step before started CUPS: it stands again silent
            for kept in [*self.h.root.rglob("printers.status*"), *self.h.root.rglob("step.printing.failed")]:
                kept.unlink()
            self.lpadmin(group)
            if group.startswith("lpadmin"):   # Void's, its group missing: never sys or root for a person
                (self.h.root / "native/etc/group").write_text("root:x:0:\nsudo:x:27:person\n")
            (self.h.root / "groups").write_text(mine + "\n")
            code, out = self.setup_step()
            self.assertEqual(code, 0, out)   # CUPS is set up: the step ends well
            self.assertFalse((self.h.root / "groups.log").exists(), group)
            said = "CUPS is set up, but only an administrator can add printers on this computer"
            self.assertEqual(said in out, line, (group, mine, out))
            if line:   # the window waits for it to be read
                self.assertLess(out.index(said), out.rindex("press Enter to close"), out)

    def test_a_family_whose_cups_lets_root_alone_add_has_no_step_and_one_fact(self):
        (self.h.root / "os-release").write_text('ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"\n')
        rows = self.rows()
        self.assertEqual(len(rows), 1, rows)
        self.fact(rows[0], "printers:why", "printers", "not set up from here")
        self.assertEqual(self.rows("scanners"), [])   # printing's page is that one fact, which the settings list carries
        self.assertEqual(self.rows(lang="pt_BR")[0]["columns"], ["não se configura por aqui"])
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "printers"], self.h.env) as p:
            got = p.call("printers_setup")
        self.assertNotEqual(got.get("structuredContent", {}).get("status"), "succeeded", got)
        self.assertFalse((self.h.root / "exec.log").exists())   # no window: nothing installed

    def test_runit_s_service_is_started_once_its_supervise_folder_is_there(self):
        sv = self.h.root / "native/etc/sv/cupsd"
        sv.mkdir(parents=True)
        stub(self.h.bins, "xbps-install", '#!/bin/sh\necho "xbps-install $*" >> "$HOME/root.log"\n')
        # sv answers only once runsvdir has made the folder, a second or two after the link
        stub(self.h.bins, "sv", '#!/bin/sh\n[ -e "$SPARK_SHELL_ROOT/etc/sv/cupsd/supervise/control" ] || { echo "fail: unable to open supervise/control" >&2; exit 1; }\n'
                                'echo "sv $*" >> "$HOME/root.log"; touch "$HOME/cups-up"\n')
        self.cups_installed()
        late = subprocess.Popen(["/bin/sh", "-c", 'sleep 2; mkdir -p "$1/supervise"; : > "$1/supervise/control"', "late", str(sv)])
        try:
            run = subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), "printing", "xbps", "runit", "cups", "cups-filters"],
                                 env=self.h.env, capture_output=True, text=True, timeout=30)
        finally:
            late.wait()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("sv up", (self.h.root / "root.log").read_text())

    def test_runit_s_service_never_picked_up_fails_after_its_seconds(self):
        (self.h.root / "native/etc/sv/cupsd").mkdir(parents=True)
        stub(self.h.bins, "xbps-install", '#!/bin/sh\necho "xbps-install $*" >> "$HOME/root.log"\n')
        stub(self.h.bins, "sv", '#!/bin/sh\n[ -e "$SPARK_SHELL_ROOT/etc/sv/cupsd/supervise/control" ] || { echo "fail: unable to open supervise/control" >&2; exit 1; }\n')
        start = time.monotonic()
        run = subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), "printing", "xbps", "runit", "cups", "cups-filters"],
                             env=dict(self.h.env, STEP_RUNIT="2"), capture_output=True, text=True, timeout=30)
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertLess(time.monotonic() - start, 10)
        self.assertIn("@starting cupsd", run.stdout)

    def test_no_typed_yes_runs_no_sudo_and_changes_nothing(self):
        self.lpadmin()
        for typed in ("no\n\n", "\n\n"):
            code, out = self.setup_step(typed=typed)
            self.assertNotEqual(code, 0, out)
            self.assertIn("printing is not set up without a typed yes", out)
            self.assertNotIn("[sudo] password:", out)
            for log in ("root.log", "sudo.log", "groups.log"):
                self.assertFalse((self.h.root / log).exists(), (typed, log, out))

    def test_the_lpadmin_line_comes_before_the_prompt_and_a_yes_goes_on(self):
        self.lpadmin()
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        said = "adds you to the lpadmin group: you can add and remove printers without a password"
        self.assertLess(out.index(said), out.index("type yes to set up printing: "), out)
        self.assertLess(out.index("type yes to set up printing: "), out.index("[sudo] password:"), out)
        self.assertIn("usermod -aG lpadmin person", (self.h.root / "groups.log").read_text())

    def test_the_prompt_the_word_and_the_refusal_agree_in_each_language(self):
        for lang, prompt, word, refusal in (
                ("pt_BR", "digite sim para configurar a impressão: ", "sim", "a impressão não é configurada sem digitar sim"),
                ("es", "escribe sí para configurar la impresión: ", "sí", "la impresión no se configura sin escribir sí")):
            self.h.env["SPARK_LANG"] = lang
            for kept in [*self.h.root.rglob("root.log"), *self.h.root.rglob("cups-up"), *self.h.root.rglob("printers.status*"),
                         *self.h.root.rglob("step.printing.failed")]:
                kept.unlink()
            code, out = self.setup_step(typed="no\n\n")
            self.assertIn(prompt, out)
            self.assertIn(refusal, out)
            self.assertFalse((self.h.root / "root.log").exists(), out)
            code, out = self.setup_step(typed=word + "\n\n\n")
            self.assertEqual(code, 0, out)
            self.assertIn("systemctl enable --now cups", (self.h.root / "root.log").read_text())

    def test_a_failed_join_is_said_and_cups_stays(self):
        self.lpadmin()
        stub(self.h.bins, "usermod", '#!/bin/sh\necho "usermod $*" >> "$HOME/groups.log"\nexit 6\n')
        code, out = self.setup_step()
        self.assertNotEqual(code, 0, out)
        self.assertIn("you could not be added to the lpadmin group: CUPS stays set up", out)
        log = (self.h.root / "root.log").read_text()
        self.assertIn("systemctl enable --now cups", log)
        self.assertNotIn("disable --now cups\n", log)

    def test_cups_no_kept_for_the_session_is_asked_again_once_the_step_ends_well(self):
        kept = self.h.root / "run/spark-shell-printers.admin"
        kept.touch()
        self.cups_installed()
        (self.h.root / "cups-up").touch()   # CUPS answers, and said no to this account earlier in the session
        self.assertIn("needs an administrator", [c for r in self.add_page()["rows"] for c in r["columns"]])
        (self.h.root / "cups-up").unlink()   # CUPS stopped later in the session: the step stands again
        for cached in self.h.root.rglob("printers.status*"):   # its ten seconds' answer forgotten, as time does
            cached.unlink()
        self.lpadmin()
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        self.assertFalse(kept.exists())
        self.assertNotIn("needs an administrator", [c for r in self.add_page()["rows"] for c in r["columns"]])

    def test_the_step_from_the_scanners_page(self):
        self.cups_installed()   # CUPS there but silent: the scanners page holds the step beside the printers'
        code, out = self.setup_step("scanners")
        self.assertEqual(code, 0, out)
        self.assertIn("systemctl enable --now cups", (self.h.root / "root.log").read_text())

    def test_printing_listens_on_this_computer_only(self):
        conf = self.h.root / "native/etc/cups/cupsd.conf"
        check = lambda: subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), "cups-local"], env=self.h.env, timeout=10).returncode
        self.assertEqual(check(), 0)
        conf.write_text("Listen localhost:631\nSSLListen [::1]:631\nListen /run/cups/cups.sock\n")
        self.assertEqual(check(), 0)
        for listener in ("Port 631", "SSLPort 443", "Listen 0.0.0.0:631", "Listen *:631", "Listen 192.0.2.4:631", "SSLListen 0.0.0.0:443", "SSLListen *:631"):
            conf.write_text("Listen localhost:631\n" + listener + "\n")
            self.assertEqual(check(), 1, listener)
        # the package's own cupsd.conf listens on the network: CUPS is not started, nor what starts it on demand
        conf.unlink()
        (self.h.root / "cupsd-after").write_text("Port 631\n")
        code, out = self.setup_step()
        self.assertNotEqual(code, 0)
        self.assertIn("CUPS is set to listen on the network: it is not started", out)
        log = (self.h.root / "root.log").read_text()
        for unit in ("cups", "cups.socket", "cups.path"):
            self.assertIn(f"systemctl disable --now {unit}\n", log)
        self.assertNotIn("enable --now cups", log)
        self.assertTrue(self.h.failed("printing"))

    def test_a_cupsd_conf_of_the_persons_own_that_listens_on_the_network_changes_nothing(self):
        (self.h.root / "native/etc/cups/cupsd.conf").write_text("Port 631\nBrowsing Yes\n")
        code, out = self.setup_step()
        self.assertNotEqual(code, 0)
        self.assertIn("CUPS is set to listen on the network: it is not started", out)
        self.assertFalse((self.h.root / "root.log").exists())   # nothing installed, nothing stopped

    def test_cups_answering_in_another_language_is_still_an_answer(self):
        self.h.env["LANG"] = "es_ES.UTF-8"   # sudo passes the language on; CUPS translates its line
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)

    def test_cups_still_silent_after_the_step_fails_and_becomes_the_fact(self):
        (self.h.root / "cups-mute").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0)
        self.assertIn("CUPS does not answer", out)
        self.assertEqual(self.rows()[0]["id"], "printers:why")


# network discovery's stand-ins: the service runs while avahi-up is there; every call is a line of a log, the reads
# (is-active, pgrep) apart from what the root half does
AVAHI_SYSTEMCTL = """#!/bin/sh
case "$*" in
    'is-active -q avahi-daemon.service') echo "systemctl $*" >> "$HOME/reads.log"; [ -e "$HOME/avahi-up" ]; exit ;;
    'is-active -q avahi-daemon.socket') echo "systemctl $*" >> "$HOME/reads.log"; [ -e "$HOME/avahi-up" ] || [ -e "$HOME/socket-up" ]; exit ;;
    'is-active avahi-daemon.service') echo "systemctl $*" >> "$HOME/reads.log"   # systemd's own word, as the pages read it
        if [ -e "$HOME/avahi-unread" ]; then exit 1; elif [ -e "$HOME/avahi-up" ]; then echo active; else echo inactive; exit 3; fi; exit ;;
    'is-active avahi-daemon.socket') echo "systemctl $*" >> "$HOME/reads.log"
        if [ -e "$HOME/avahi-unread" ]; then exit 1; elif [ -e "$HOME/avahi-up" ] || [ -e "$HOME/socket-up" ]; then echo active; else echo inactive; exit 3; fi; exit ;;
esac
echo "systemctl $*" >> "$HOME/root.log"
case "$*" in
    'restart avahi-daemon.service') [ -e "$HOME/avahi-mute" ] || touch "$HOME/avahi-up" ;;
    'disable --now avahi-daemon.socket avahi-daemon.service') [ -e "$HOME/avahi-stuck" ] || rm -f "$HOME/avahi-up" "$HOME/socket-up" ;;
esac
exit 0
"""
PGREP = '#!/bin/sh\necho "pgrep $*" >> "$HOME/reads.log"\n[ "$*" = "-x avahi-daemon" ] && [ -e "$HOME/avahi-up" ]\n'
# a package manager: says what it was asked and whether our drop-in stood before it (a package that starts the service
# at install starts it on our file)
PKG = """#!/bin/sh
echo "$(basename "$0") $* dropin=$([ -f "$SPARK_SHELL_ROOT/etc/systemd/system/avahi-daemon.service.d/spark-shell.conf" ] && echo yes || echo no)" >> "$HOME/root.log"
[ ! -e "$HOME/install-fails" ] || exit 100
"""
# our firewall's helper as the step meets it: fw-status says its answer, fw-old an older helper that knows no discovery
FIREWALL = """#!/bin/sh
echo "firewall $*" >> "$HOME/root.log"
if [ -e "$HOME/fw-old" ]; then echo '{"status":"failed"}'; echo 'choose a fixed firewall status or change operation' >&2; exit 1; fi
s=$(cat "$HOME/fw-status" 2>/dev/null || echo confirmed)
case "$*" in *check) [ "$s" != confirmed ] || s=ready ;; esac
[ "$s" != failed ] || { echo '{"status":"failed"}'; exit 1; }
printf '{"status":"%s"}\\n' "$s"
"""
FAMILIES = {"debian": ("ID=debian\n", "apt-get", "install -y -qq --no-install-recommends avahi-daemon"),
            "ubuntu": ("ID=ubuntu\nID_LIKE=debian\n", "apt-get", "install -y -qq --no-install-recommends avahi-daemon"),
            "arch": ("ID=arch\n", "pacman", "-S --needed --noconfirm avahi"),
            "fedora": ("ID=fedora\n", "dnf", "install -y --setopt=install_weak_deps=False avahi"),
            "opensuse": ('ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"\n', "zypper", "--non-interactive install --no-recommends avahi")}


class Discovery(unittest.TestCase):
    """Network discovery's step: on and off, each in its terminal window with a typed yes, the root half on our own
    settings file, both systemd units named at off, our firewall's rule after the service on and before it off"""

    def setUp(self):
        h = self.h = Home(self)
        machine = h.root / "machine"
        without(machine, {"sudo", "swaymsg", "apt-get", "pacman", "dnf", "zypper", "xbps-install", "systemctl", "sv", "pgrep", "id",
                          "uname", "timeout", "lpstat", "lpinfo", "scanimage", "avahi-browse", "avahi-daemon"})
        h.env["PATH"] = f"{h.bins}:{machine}"
        stub(h.bins, "timeout", '#!/bin/sh\nshift\nexec "$@"\n')
        stub(h.bins, "uname", '#!/bin/sh\ncase "$*" in -s|"") echo Linux ;; *) exec /usr/bin/uname "$@" ;; esac\n')
        for name, text in (("swaymsg", SWAY), ("systemctl", AVAHI_SYSTEMCTL), ("pgrep", PGREP), ("id", ID)):
            stub(h.bins, name, text)
        for name in ("apt-get", "pacman", "dnf", "zypper", "xbps-install"):   # every family's tool a stand-in: none reaches the machine
            stub(h.bins, name, PKG)
        native = self.native = h.root / "native"
        (native / "run/systemd/system").mkdir(parents=True)
        helper = native / "usr/libexec/spark-shell/firewall"
        helper.mkdir(parents=True)
        stub(helper, "firewall_root.py", FIREWALL)
        (h.root / "os-release").write_text("ID=debian\n")
        (h.root / "run").mkdir(mode=0o700)
        (h.root / "config/spark-shell").mkdir(parents=True)
        (h.root / "config/spark-shell/config").write_text("DESKTOP=sway\n")
        h.env.update({"SPARK_OS_RELEASE": str(h.root / "os-release"), "SWAYSOCK": str(h.root / "sway.sock"),
                      "XDG_RUNTIME_DIR": str(h.root / "run"), "XDG_DATA_HOME": str(h.root / "data"), "STEP_SETTLE": "2"})

    def log(self, name="root.log"):
        path = self.h.root / name
        return path.read_text().splitlines() if path.exists() else []

    def window(self, tool, typed="yes\n\n\n", lang="en", section="printers"):
        """the window TOOL opens from SECTION's page, run with TYPED on its own terminal: the yes, then Enter where it waits"""
        (self.h.root / "window").unlink(missing_ok=True)
        env = dict(self.h.env, SPARK_LANG=lang)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], env) as p:
            got = p.call(tool)
        self.assertEqual(got.get("structuredContent"), {"opened": True, "status": "succeeded"}, got)
        return self.h.window(tty=typed, env=env)

    def on(self, **kw):
        return self.window("printers_discovery_on", **kw)

    def off(self, **kw):
        return self.window("printers_discovery_off", **kw)

    def half(self, *args):
        return subprocess.run(["/bin/sh", str(REPO / "lib/step_root.sh"), "discovery", *args], env=self.h.env,
                              capture_output=True, text=True, timeout=30)

    def test_on_says_what_it_does_before_the_prompt_then_installs_on_our_file_and_adds_the_rule(self):
        code, out = self.on()
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        prompt = "type yes to turn on network discovery: [sudo] password:"
        said = ["turn on network discovery", "installs avahi-daemon", "starts avahi-daemon now and with the computer",
                "looks for printers and scanners on the network", "this computer's name is not shown on the network",
                "while on, listens on every network this computer joins"]
        self.assertEqual([l for l in lines if l in said], said, out)   # in this order
        self.assertLess(lines.index(said[-1]), lines.index(prompt), out)
        log = self.log()
        self.assertEqual(log[0], "firewall discovery on check")   # what the firewall would meet, before anything
        self.assertIn("apt-get install -y -qq --no-install-recommends avahi-daemon dropin=yes", log)   # the drop-in stood first
        self.assertLess(log.index("systemctl restart avahi-daemon.service"), log.index("firewall discovery on"))   # service, then rule
        self.assertIn("systemctl enable avahi-daemon.socket avahi-daemon.service", log)
        conf = (self.native / "etc/spark-shell/avahi-daemon.conf").read_text().splitlines()
        for line in ("disable-publishing=yes", "disable-user-service-publishing=yes", "enable-wide-area=no", "enable-reflector=no"):
            self.assertIn(line, conf)
        self.assertEqual((self.native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").read_text(),
                         "[Service]\nExecStart=\nExecStart=/usr/sbin/avahi-daemon -s -f /etc/spark-shell/avahi-daemon.conf\n")
        self.assertNotIn("press Enter to close", out)
        self.assertFalse(self.h.failed("discovery"))

    def test_off_names_both_units_stops_the_service_first_and_removes_only_our_files(self):
        self.on()
        (self.h.root / "root.log").unlink()
        code, out = self.off()
        self.assertEqual(code, 0, out)
        log = self.log()
        # the service, then the rule: off always works, the rule after it (the security reviewer, 2026-12-25)
        stop = log.index("systemctl disable --now avahi-daemon.socket avahi-daemon.service")
        self.assertEqual(log[stop + 1:][-2:], ["firewall discovery off check", "firewall discovery off"], log)
        self.assertFalse((self.native / "etc/spark-shell/avahi-daemon.conf").exists())
        self.assertFalse((self.native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").exists())
        self.assertFalse((self.h.root / "avahi-up").exists())
        lines = out.splitlines()
        prompt = "type yes to turn off network discovery: [sudo] password:"
        said = ["turn off network discovery", "stops avahi-daemon, also after a restart",
                "scanners on the network are no longer listed", "what was added by address keeps working"]
        self.assertEqual([l for l in lines if l in said], said, out)
        self.assertLess(lines.index(said[-1]), lines.index(prompt), out)

    def test_off_names_each_printer_added_from_the_network_s_list_and_no_usb_one(self):
        self.on()
        stub(self.h.bins, "lpstat", '#!/bin/sh\n[ "$*" = -v ] || exit 0\nprintf "%s\\n" "device for Office_Jet: dnssd://Office%20Jet._ipp._tcp.local/?uuid=1" '
                                    '"device for Hall: ipp://hall.local:631/ipp/print" "device for Desk: usb://HP/Desk?serial=1" "device for Lab: ipp://192.0.2.7/ipp/print"\n')
        code, out = self.off()
        self.assertEqual(code, 0, out)
        for name, named in (("Office_Jet", True), ("Hall", True), ("Desk", False), ("Lab", False)):
            self.assertEqual("%s stops printing: it was added from the list" % name in out, named, (name, out))

    def test_no_typed_yes_runs_no_sudo_and_changes_nothing(self):
        for typed in ("no\n\n", "\n\n"):
            for tool, refusal in (("printers_discovery_on", "network discovery is not turned on without a typed yes"),
                                  ("printers_discovery_off", "network discovery is not turned off without a typed yes")):
                (self.h.root / "avahi-up").unlink(missing_ok=True)   # off for on's window, on for off's
                if tool.endswith("off"):
                    (self.h.root / "avahi-up").touch()
                code, out = self.window(tool, typed=typed)
                self.assertNotEqual(code, 0, out)
                self.assertIn(refusal, out)
                self.assertNotIn("[sudo] password:", out)
                for log in ("root.log", "sudo.log"):
                    self.assertFalse((self.h.root / log).exists(), (typed, tool, log, out))

    def test_the_prompt_the_word_and_the_refusal_agree_in_each_language(self):
        for lang, prompt, word, refusal in (
                ("pt_BR", "digite sim para ativar a descoberta de rede: ", "sim", "a descoberta de rede não é ativada sem digitar sim"),
                ("es", "escribe sí para activar la detección de redes: ", "sí", "la detección de redes no se activa sin escribir sí")):
            for kept in self.h.root.rglob("root.log"):
                kept.unlink()
            code, out = self.on(typed="no\n\n", lang=lang)
            self.assertIn(prompt, out)
            self.assertIn(refusal, out)
            self.assertFalse((self.h.root / "root.log").exists(), out)
            code, out = self.on(typed=word + "\n\n\n", lang=lang)
            self.assertEqual(code, 0, out)
            self.assertIn("systemctl restart avahi-daemon.service", self.log())
            self.half("off", "systemd")
            (self.h.root / "avahi-up").unlink(missing_ok=True)

    def test_a_model_or_mcp_caller_cannot_turn_it_on_or_off(self):
        import mcp_client
        kept = mcp_client.PROTECTED
        for tool in ("printers_discovery_on", "printers_discovery_off"):
            mcp_client.PROTECTED = kept - {tool}   # no local person's grant: what a model or another MCP client sends
            try:
                with Provider(["sh", str(REPO / "spark-shell"), "provide", "printers"], dict(self.h.env)) as p:
                    got = p.ask("tools/call", {"name": tool, "arguments": {}})
                    listed = {t["name"]: t for t in p.ask("tools/list")["result"]["tools"]}
            finally:
                mcp_client.PROTECTED = kept
            self.assertIn("requires local human authorization", got["error"]["message"], got)
            self.assertEqual(listed[tool]["_meta"], {"spark-shell/opens": True, "spark-shell/person": True})
            self.assertEqual(listed[tool]["inputSchema"].get("properties", {}), {}, tool)   # no argument
        self.assertFalse((self.h.root / "exec.log").exists())
        self.assertFalse((self.h.root / "window").exists())

    def test_a_person_s_own_avahi_daemon_conf_is_the_same_byte_for_byte_after_on_and_off(self):
        own = self.native / "etc/avahi/avahi-daemon.conf"
        own.parent.mkdir(parents=True)
        mine = b"[server]\nhost-name=mine\n# edited by me\n[publish]\npublish-workstation=yes\n"
        own.write_bytes(mine)
        self.assertEqual(self.half("on", "apt", "systemd", "avahi-daemon").returncode, 0)
        self.assertEqual(own.read_bytes(), mine)
        self.assertEqual(self.half("off", "systemd").returncode, 0)
        self.assertEqual(own.read_bytes(), mine)

    def test_an_older_firewall_helper_changes_nothing_on(self):
        (self.h.root / "fw-old").touch()
        run = self.half("on", "apt", "systemd", "avahi-daemon")
        self.assertEqual((run.returncode, run.stdout.split()), (1, ["@discovery-helper-old", "@discovery-run-desktop"]))
        self.assertEqual([l for l in self.log() if not l.startswith("firewall")], [])
        self.assertFalse((self.native / "etc/spark-shell").exists())
        code, out = self.on()
        self.assertIn("firewall helper out of date: nothing was changed\nrun spark-shell on desktop", out)

    def test_a_firewall_change_pending_changes_nothing_and_says_where_to_finish_it(self):
        for status, said in (("left", ["@discovery-pending", "@discovery-finish"]), ("changed", ["@discovery-pending"])):
            (self.h.root / "fw-status").write_text(status)
            run = self.half("on", "apt", "systemd", "avahi-daemon")
            self.assertEqual((run.returncode, run.stdout.split()), (1, said), status)
            self.assertEqual([l for l in self.log() if not l.startswith("firewall")], [], status)   # checked before anything
        code, out = self.on()
        self.assertIn("a firewall change is pending: nothing was changed", out)

    def test_off_works_whatever_the_firewall_s_state(self):
        # the reviewer, 2026-12-25: off always works: a firewall change pending or changed, a helper out of date or silent.
        # The service stops and is disabled; a rule the helper cannot take out stays, and the receipt says so
        for state in ("left", "changed", "old", "silent"):
            for name in ("fw-status", "fw-old"):
                (self.h.root / name).unlink(missing_ok=True)
            if state == "old":
                (self.h.root / "fw-old").touch()
            else:
                (self.h.root / "fw-status").write_text("failed" if state == "silent" else state)
            (self.h.root / "root.log").unlink(missing_ok=True)
            (self.h.root / "avahi-up").touch()
            code, out = self.off()
            self.assertEqual(code, 0, (state, out))
            self.assertIn("systemctl disable --now avahi-daemon.socket avahi-daemon.service", self.log(), state)
            self.assertFalse((self.h.root / "avahi-up").exists(), state)
            self.assertIn("network discovery stopped: the firewall rule stays", out, state)
            self.assertFalse(self.switch("printers", "spark-shell://printers/rows/add")[0]["switch"]["on"], state)

    def test_its_own_state_unread_is_a_fact_on_both_pages_and_asks_nothing(self):
        # systemd answers neither active nor inactive: the row says so, and is no switch; reading asks for no password
        (self.h.root / "avahi-unread").touch()
        for section, uri in (("printers", "spark-shell://printers/rows/add"), ("firewall", "spark-shell://firewall/rows")):
            row, under = self.switch(section, uri)
            self.assertEqual((row.get("row_kind"), row["columns"], row.get("switch")), ("fact", ["not read"], None), section)
            self.assertNotIn("this computer's name is shown on the network", [r["text"] for r in under], section)
        self.assertEqual([l for l in self.log() if not l.startswith("systemctl is-active")], [], "nothing but reads")
        self.assertFalse((self.h.root / "sudo.log").exists())

    def test_a_rule_that_fails_puts_the_service_back_off(self):
        (self.h.root / "fw-status").write_text("failed")
        # the check passes (the helper knows the rule), the change does not
        stub(self.native / "usr/libexec/spark-shell/firewall", "firewall_root.py",
             FIREWALL.replace('[ "$s" != failed ]', 'case "$*" in *check) s=ready ;; esac; [ "$s" != failed ]'))
        run = self.half("on", "apt", "systemd", "avahi-daemon")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertEqual(run.stdout.split()[-1], "@discovery-back")
        log = self.log()
        self.assertLess(log.index("firewall discovery on"), log.index("systemctl disable --now avahi-daemon.socket avahi-daemon.service"))
        self.assertFalse((self.h.root / "avahi-up").exists())
        self.assertFalse((self.native / "etc/spark-shell/avahi-daemon.conf").exists())
        self.assertFalse((self.native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").exists())

    def test_a_service_that_does_not_start_or_an_install_that_fails_puts_everything_back(self):
        for mark, said in (("avahi-mute", ["@starting avahi-daemon", "@discovery-silent avahi-daemon", "@discovery-back"]),
                           ("install-fails", ["@discovery-back"])):
            (self.h.root / mark).touch()
            run = self.half("on", "apt", "systemd", "avahi-daemon")
            self.assertEqual(run.returncode, 1, run.stdout)
            self.assertEqual([l for l in run.stdout.split("\n") if l.startswith("@") and not l.startswith("@installing")], said, mark)
            self.assertIn("systemctl disable --now avahi-daemon.socket avahi-daemon.service", self.log())
            self.assertFalse((self.native / "etc/spark-shell/avahi-daemon.conf").exists(), mark)
            self.assertNotIn("firewall discovery on", self.log())   # no rule for a service that is not there
            (self.h.root / mark).unlink()
            (self.h.root / "root.log").unlink()

    def test_off_with_a_rule_that_cannot_go_still_stops_the_service_and_says_the_rule_stays(self):
        self.half("on", "apt", "systemd", "avahi-daemon")
        (self.h.root / "fw-status").write_text("left")
        run = self.half("off", "systemd")
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertIn("@discovery-rule-left", run.stdout.split("\n"))
        self.assertIn("systemctl disable --now avahi-daemon.socket avahi-daemon.service", self.log())
        self.assertFalse((self.h.root / "avahi-up").exists())

    def test_a_settings_file_of_ours_someone_changed_is_moved_aside_and_said_so_nothing_reads_as_on(self):
        self.half("on", "apt", "systemd", "avahi-daemon")
        conf = self.native / "etc/spark-shell/avahi-daemon.conf"
        mine = conf.read_text() + "# mine\n"
        conf.write_text(mine)
        run = self.half("off", "systemd")
        self.assertEqual(run.returncode, 0, run.stdout)
        lines = run.stdout.split("\n")
        self.assertIn("@discovery-kept /etc/spark-shell/avahi-daemon.conf", lines)
        self.assertIn("@discovery-kept-as /etc/spark-shell/avahi-daemon.conf.kept", lines)
        self.assertFalse(conf.exists())   # the firewall helper's switch (lib/firewall_root.py discovery_on) reads off
        self.assertEqual((conf.parent / "avahi-daemon.conf.kept").read_text(), mine)
        self.assertFalse((self.native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf").exists())

    def test_a_changed_drop_in_is_moved_aside_so_it_cannot_start_avahi_on_a_missing_file(self):
        self.half("on", "apt", "systemd", "avahi-daemon")
        dropin = self.native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf"
        dropin.write_text(dropin.read_text() + "Restart=always\n")
        run = self.half("off", "systemd")
        lines = run.stdout.split("\n")
        self.assertIn("@discovery-kept /etc/systemd/system/avahi-daemon.service.d/spark-shell.conf", lines)
        self.assertIn("@discovery-kept-as /etc/systemd/system/avahi-daemon.service.d/spark-shell.conf.kept", lines)
        self.assertEqual([p.name for p in dropin.parent.iterdir()], ["spark-shell.conf.kept"])   # systemd reads *.conf alone
        self.assertFalse((self.native / "etc/spark-shell/avahi-daemon.conf").exists())

    def test_an_older_kept_file_is_never_written_over(self):
        conf = self.native / "etc/spark-shell/avahi-daemon.conf"
        for n, mark in ((1, "# first\n"), (2, "# second\n")):
            self.half("on", "apt", "systemd", "avahi-daemon")
            conf.write_text(conf.read_text() + mark)
            run = self.half("off", "systemd")
            self.assertIn("@discovery-kept-as /etc/spark-shell/avahi-daemon.conf" + (".kept" if n == 1 else ".kept.2"), run.stdout.split("\n"))
        self.assertTrue((conf.parent / "avahi-daemon.conf.kept").read_text().endswith("# first\n"))
        self.assertTrue((conf.parent / "avahi-daemon.conf.kept.2").read_text().endswith("# second\n"))

    def test_off_that_cannot_stop_the_service_says_it_did_not_stop_and_is_still_on(self):
        self.half("on", "apt", "systemd", "avahi-daemon")
        (self.h.root / "avahi-stuck").touch()
        run = self.half("off", "systemd")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertEqual(run.stdout.split("\n")[-3:], ["@discovery-stuck avahi-daemon", "@discovery-still-on", ""])
        self.assertNotIn("@discovery-silent", run.stdout)

    def test_the_system_s_own_socket_alone_active_is_theirs_and_not_touched(self):
        (self.h.root / "socket-up").touch()
        run = self.half("on", "apt", "systemd", "avahi-daemon")
        self.assertEqual((run.returncode, run.stdout.split()), (1, ["@discovery-theirs"]))
        self.assertEqual([l for l in self.log() if not l.startswith("firewall")], [])
        self.assertFalse((self.native / "etc/spark-shell/avahi-daemon.conf").exists())

    def test_a_discovery_service_that_runs_already_is_not_touched(self):
        (self.h.root / "avahi-up").touch()
        run = self.half("on", "apt", "systemd", "avahi-daemon")
        self.assertEqual((run.returncode, run.stdout.split()), (1, ["@discovery-theirs"]))
        self.assertEqual([l for l in self.log() if not l.startswith("firewall")], [])

    def test_each_systemd_family_installs_its_own_package_with_its_own_tool(self):
        for family, (release, tool, args) in FAMILIES.items():
            (self.h.root / "os-release").write_text(release)
            for kept in self.h.root.rglob("root.log"):
                kept.unlink()
            code, out = self.on()
            self.assertEqual(code, 0, (family, out))
            self.assertIn(f"{tool} {args} dropin=yes", self.log(), family)
            code, out = self.off()
            self.assertEqual(code, 0, (family, out))

    def runit(self):
        """Void: runit, xbps, dbus's own service folder; sv up starts what its link names"""
        shutil.rmtree(self.native / "run/systemd")
        (self.native / "etc/runit").mkdir(parents=True)
        (self.native / "etc/sv/dbus").mkdir(parents=True)
        (self.h.root / "os-release").write_text("ID=void\n")
        stub(self.h.bins, "sv", '#!/bin/sh\necho "sv $*" >> "$HOME/root.log"\ncase "$*" in "up "*spark-shell-avahi) touch "$HOME/avahi-up" ;; "down "*) rm -f "$HOME/avahi-up" ;; esac\nexit 0\n')
        self.h.env["STEP_RUNIT"] = "0"

    def test_void_starts_our_own_service_folder_on_our_file_and_off_takes_it_away(self):
        self.runit()
        code, out = self.on()
        self.assertEqual(code, 0, out)
        log = self.log()
        self.assertIn("xbps-install -Sy avahi dropin=no", log)
        self.assertLess(log.index("sv up %s/var/service/dbus" % self.native), log.index("sv up %s/var/service/spark-shell-avahi" % self.native))
        run = self.native / "etc/sv/spark-shell-avahi/run"
        self.assertEqual(run.read_text(), "#!/bin/sh\nsv check dbus >/dev/null || exit 1\nexec /usr/bin/avahi-daemon -s -f /etc/spark-shell/avahi-daemon.conf\n")
        for path in (run, self.native / "etc/spark-shell/avahi-daemon.conf"):
            self.assertEqual(path.stat().st_mode & 0o022, 0, path)   # not writable by others
        self.assertTrue(os.path.islink(self.native / "var/service/spark-shell-avahi"))
        self.assertFalse((self.native / "var/service/avahi-daemon").exists())   # the package's own is never linked
        code, out = self.off()
        self.assertEqual(code, 0, (out, self.log()))
        self.assertFalse(os.path.lexists(self.native / "var/service/spark-shell-avahi"))
        self.assertFalse((self.native / "etc/sv/spark-shell-avahi").exists())
        self.assertFalse((self.native / "etc/spark-shell/avahi-daemon.conf").exists())

    def test_void_a_changed_run_file_is_moved_aside_and_the_folder_link_is_gone(self):
        self.runit()
        code, out = self.on()
        self.assertEqual(code, 0, out)
        run = self.native / "etc/sv/spark-shell-avahi/run"
        run.write_text(run.read_text() + "# mine\n")
        half = self.half("off", "runit")
        self.assertIn("@discovery-kept-as /etc/sv/spark-shell-avahi/run.kept", half.stdout.split("\n"))
        self.assertFalse(run.exists())
        self.assertTrue((run.parent / "run.kept").exists())
        self.assertFalse(os.path.lexists(self.native / "var/service/spark-shell-avahi"))

    def test_void_with_the_person_s_own_service_linked_starts_nothing_and_changes_nothing(self):
        self.runit()
        (self.native / "var/service").mkdir(parents=True)
        os.symlink("/etc/sv/avahi-daemon", self.native / "var/service/avahi-daemon")
        run = self.half("on", "xbps", "runit", "avahi")
        self.assertEqual((run.returncode, run.stdout.split()), (1, ["@discovery-theirs"]))
        self.assertEqual([l for l in self.log() if not l.startswith("firewall")], [])
        self.assertTrue(os.path.islink(self.native / "var/service/avahi-daemon"))
        self.assertFalse((self.native / "etc/sv/spark-shell-avahi").exists())

    def switch(self, section, uri):
        """the switch row of SECTION's page at URI, read afresh, and the row under it"""
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.h.env) as p:
            got = p.ask("resources/read", {"uri": uri})
            self.assertIn("result", got, got)
            rows = json.loads(got["result"]["contents"][0]["text"])["rows"]
        at = next(i for i, r in enumerate(rows) if r["id"] == section + ":discovery")
        return rows[at], rows[at + 1:at + 2]

    def test_control_walk_the_switch_on_the_add_page_and_on_network_reads_the_service(self):
        for section, uri in (("printers", "spark-shell://printers/rows/add"), ("firewall", "spark-shell://firewall/rows")):
            row, _ = self.switch(section, uri)
            self.assertEqual((row["text"], row["row_kind"], row["switch"]["on"], row["group"]), ("network discovery", "switch", False, ""), section)
            code, out = self.window(row["switch"]["turn_on"]["name"], section=section)
            self.assertEqual(code, 0, out)
            row, under = self.switch(section, uri)
            self.assertTrue(row["switch"]["on"], section)
            self.assertNotIn("this computer's name is shown on the network", [r["text"] for r in under], "ours: no line under it")
            code, out = self.window(row["switch"]["turn_off"]["name"], section=section)
            self.assertEqual(code, 0, out)
            self.assertFalse(self.switch(section, uri)[0]["switch"]["on"], section)
            (self.h.root / "root.log").unlink(missing_ok=True)

    def test_a_window_closed_without_a_yes_leaves_the_switch_as_it_was(self):
        code, out = self.on(typed="no\n\n")
        self.assertNotEqual(code, 0, out)
        self.assertFalse(self.switch("printers", "spark-shell://printers/rows/add")[0]["switch"]["on"])

    def test_the_system_s_own_service_reads_on_with_its_line_under_the_switch_on_both_pages(self):
        (self.h.root / "avahi-up").touch()
        for section, uri in (("printers", "spark-shell://printers/rows/add"), ("firewall", "spark-shell://firewall/rows")):
            row, under = self.switch(section, uri)
            self.assertTrue(row["switch"]["on"], section)
            self.assertEqual([(r["text"], r.get("muted")) for r in under], [("this computer's name is shown on the network", True)], section)

    def stale(self, tool):
        """TOOL called while the machine already reads what it asks: its answer, with no window opened"""
        (self.h.root / "window").unlink(missing_ok=True)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "printers"], self.h.env) as p:
            got = p.call(tool)
        self.assertFalse((self.h.root / "window").exists(), got)
        self.assertEqual(self.log(), [])
        return got["structuredContent"]

    def test_on_asked_while_ours_runs_says_it_is_on_and_opens_no_window(self):
        (self.h.root / "avahi-up").touch()
        dropin = self.native / "etc/systemd/system/avahi-daemon.service.d/spark-shell.conf"
        dropin.parent.mkdir(parents=True)
        dropin.write_text("x\n")
        self.assertEqual(self.stale("printers_discovery_on"), {"status": "failed", "receipt": "network discovery is already on"})

    def test_on_asked_while_the_system_s_own_runs_says_it_is_on_and_opens_no_window(self):
        (self.h.root / "avahi-up").touch()
        self.assertEqual(self.stale("printers_discovery_on"), {"status": "failed", "receipt": "network discovery is already on"})

    def test_off_asked_while_off_says_it_is_off_and_opens_no_window(self):
        self.assertEqual(self.stale("printers_discovery_off"), {"status": "failed", "receipt": "network discovery is already off"})

    def test_the_root_half_refuses_what_it_does_not_take(self):
        for args in (["sideways"], ["on", "apt"], ["on", "apt", "upstart", "avahi"], ["off"], ["off", "systemd", "more"], ["on", "apt", "systemd", "a;b"]):
            run = self.half(*args)
            self.assertEqual((run.returncode, run.stdout.strip()), (2, "@bad-argument"), args)
        self.assertEqual(self.log(), [])


if __name__ == "__main__":
    unittest.main()
