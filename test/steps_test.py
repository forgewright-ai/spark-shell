#!/usr/bin/env python3
"""A root step from its row (src/system.sh system_step, lib/step_root.sh): its terminal window says what it installs
and starts before sudo asks the password, closes by itself when the step ends well and stays open with the error when
not; a refused password and a window closed leave nothing half done and nothing said as done. Every case runs against
stand-ins in a scratch home and a scratch root: no real package, service, network file or sudo."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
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

    def window(self, stdin="\n", hangup_after=None):
        """the window's script run as foot runs it; HANGUP_AFTER seconds on, the window is closed (a hangup to its group)"""
        script = (self.root / "window").read_text().strip()
        p = subprocess.Popen(["sh", script], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, start_new_session=True)
        if hangup_after is None:
            out, _ = p.communicate(stdin, timeout=60)
            return p.returncode, out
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
        self.assertIn("the step stopped there: what it did before stays", out)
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
GETENT = '#!/bin/sh\n[ -e "$HOME/net/names" ]\n'
# apt-get and systemctl: what they were asked, and whether our wired file stood there when the install ran;
# NetworkManager started takes the route where the case says so, and stopped gives it back
APT = """#!/bin/sh
echo "apt-get $* wired=$([ -f "$SPARK_SHELL_ROOT/etc/NetworkManager/conf.d/spark-shell-wired.conf" ] && echo yes || echo no)" >> "$HOME/root.log"
[ ! -e "$HOME/slow" ] || sleep 2
"""
SYSTEMCTL = """#!/bin/sh
echo "systemctl $*" >> "$HOME/root.log"
case "$*" in
    'enable --now NetworkManager') [ ! -e "$HOME/net/takes-route" ] || mv "$HOME/net/route" "$HOME/net/route.kept" ;;
    'disable --now NetworkManager') [ ! -f "$HOME/net/route.kept" ] || mv "$HOME/net/route.kept" "$HOME/net/route" ;;
esac
"""
# id: the account's uid and groups as the case gives them, else this one's
ID = """#!/bin/sh
case "$*" in
    -u) [ -f "$HOME/uid" ] && cat "$HOME/uid" || /usr/bin/id -u ;;
    -nG|-Gn) [ -f "$HOME/groups" ] && cat "$HOME/groups" || echo sudo ;;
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
        for name, text in (("swaymsg", SWAY), ("ip", IP), ("getent", GETENT), ("apt-get", APT), ("systemctl", SYSTEMCTL), ("id", ID)):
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
        (native / "run/systemd/system").mkdir(parents=True)
        (native / "etc/network/interfaces.d").mkdir(parents=True)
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
                      "STEP_SETTLE": "2"})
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
        self.fact("service", "run by another program")

    def test_an_address_is_not(self):
        (self.h.root / "net/addr.wlan0").write_text("3: wlan0    inet 198.51.100.5/24 scope global wlan0\n")
        self.fact("service", "run by another program")

    def test_a_stanza_in_interfaces_d_is_not(self):
        (self.h.root / "native/etc/network/interfaces.d/wlan0").write_text("allow-hotplug wlan0\niface wlan0 inet dhcp\n  wpa-conf /etc/wpa_supplicant/wpa_supplicant.conf\n")
        self.fact("service", "run by ifupdown")

    def test_wpa_supplicant_for_the_interface_is_not(self):
        self.running("wpa_supplicant", "-B", "-i", "wlan0", "-c", "/etc/wpa_supplicant/wpa_supplicant.conf")
        self.fact("service", "run by wpa_supplicant")

    def test_dhcpcd_on_every_interface_is_not_and_one_kept_off_it_is_offered(self):
        self.running("dhcpcd", "-q", "-b")
        self.fact("service", "run by dhcpcd")
        (self.h.root / "native/etc/dhcpcd.conf").write_text("denyinterfaces wlan0\n")
        self.assertEqual(self.row()["id"], "wifi:row:setup")

    def test_another_manager_running_is_not(self):
        self.running("connmand", "-n")
        self.fact("service", "run by connman")

    def test_a_file_that_sets_unmanaged_devices_is_the_fact(self):
        conf = self.h.root / "native/etc/NetworkManager/conf.d"
        conf.mkdir(parents=True)
        (conf / "10-mine.conf").write_text("[keyfile]\nunmanaged-devices=interface-name:eth1\n")
        self.fact("service", "kept off by a setting")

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

    def setup_step(self):
        """wifi_setup from its row: the window it opens, run; -> its exit and what it showed"""
        env = dict(self.h.env)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", "wifi"], env) as p:
            got = p.call("wifi_setup")
        self.assertEqual(got.get("structuredContent"), {"opened": True, "status": "succeeded"}, got)   # a window opened: nothing said as done
        self.assertEqual((self.h.root / "exec.log").read_text().split()[:2], ["foot", "sh"])
        return self.h.window(stdin="\n")

    def test_the_step_writes_our_file_before_the_install_where_another_program_holds_a_wired_link(self):
        self.running("dhcpcd", "eth0")   # dhcpcd on the wired link alone: wi-fi is free, the wired link is not ifupdown's
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        log = (self.h.root / "root.log").read_text()
        self.assertIn("install -y -qq --no-install-recommends network-manager wired=yes", log)
        self.assertIn("systemctl enable --now NetworkManager", log)
        f = self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf"
        self.assertEqual(f.read_text(), "[keyfile]\nunmanaged-devices=type:ethernet\n")
        self.assertEqual(f.stat().st_mode & 0o777, 0o644)
        lines = out.splitlines()
        self.assertLess(lines.index("installs network-manager"), lines.index("[sudo] password:"), out)
        self.assertLess(lines.index("starts NetworkManager, now and at every start"), lines.index("[sudo] password:"), out)

    def test_a_wired_link_of_ifupdown_needs_no_file(self):
        (self.h.root / "native/etc/network/interfaces").write_text("auto eth0\niface eth0 inet dhcp\n")
        code, out = self.setup_step()
        self.assertEqual(code, 0, out)
        self.assertIn("network-manager wired=no", (self.h.root / "root.log").read_text())
        self.assertFalse((self.h.root / "native/etc/NetworkManager/conf.d/spark-shell-wired.conf").exists())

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
        self.h.window(hangup_after=1.5)
        for _ in range(100):
            if "enable --now NetworkManager" in (self.h.root / "root.log").read_text():
                break
            time.sleep(0.1)
        self.assertIn("systemctl enable --now NetworkManager", (self.h.root / "root.log").read_text())

    def test_sudo_refused_installs_nothing(self):
        (self.h.root / "refuse").touch()
        code, out = self.setup_step()
        self.assertNotEqual(code, 0)
        self.assertIn("sudo refused: nothing was changed", out)
        self.assertFalse((self.h.root / "root.log").exists())


if __name__ == "__main__":
    unittest.main()
