#!/usr/bin/env python3
"""Every control of home's settings pages set the way home sets it (mcp_client.walk_controls): the rows the provider
emits now, a value beside the one in use sent as component/dialog/src/model.rs sends it, read back from the page read
afresh; a muted row's control refused. A new row is walked with no new case."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
from mcp_client import Provider, walk_controls  # noqa: E402


class Pages(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="home-controls."))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        bins = self.root / "bin"
        bins.mkdir()
        (self.root / "config/spark-shell").mkdir(parents=True)
        (self.root / "data/spark-shell").mkdir(parents=True)
        (self.root / "os-release").write_text("ID=fixture\n")
        (self.root / "proc").mkdir()
        (self.root / "run").mkdir(mode=0o700)
        stubs = {"uname": "echo Linux"}   # the bar's page is Linux's; nothing of this machine's is asked or changed
        for name in ("sudo", "doas", "pkill", "swaymsg", "wpctl", "pactl", "brightnessctl", "nmcli", "bluetoothctl", "playerctl", "upower"):
            stubs[name] = "exit 1"
        for name, text in stubs.items():
            (bins / name).write_text("#!/bin/sh\n" + text + "\n")
            (bins / name).chmod(0o755)
        bar = self.root / "data/spark-shell/spark-bar"   # a spark-bar here, so the page has the modules it draws
        bar.write_text("#!/bin/sh\nexit 0\n")
        bar.chmod(0o755)
        self.env = {**os.environ, "PATH": str(bins) + ":" + os.environ["PATH"], "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
                    "XDG_DATA_HOME": str(self.root / "data"), "XDG_RUNTIME_DIR": str(self.root / "run"),
                    "SPARK_OS_RELEASE": str(self.root / "os-release"), "SPARK_SHELL_ROOT": str(self.root / "native"),
                    "SPARK_SHELL_SYS": str(self.root / "sys"), "SPARK_SHELL_PROC": str(self.root / "proc"),
                    "SPARK_SHELL_PTS_DIR": str(self.root / "pts"), "SPARK_SHELL_NO_APPLY": "1", "SPARK_SHELL_BAR": str(bar)}
        for name in ("WAYLAND_DISPLAY", "SWAYSOCK", "I3SOCK", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
            self.env.pop(name, None)

    def walk(self, section, config):
        (self.root / "config/spark-shell/config").write_text("DESKTOP=sway\n" + config)
        with Provider(["sh", str(REPO / "spark-shell"), "provide", section], self.env) as p:
            return walk_controls(self, p, section)

    def test_every_control_of_the_bar_page_sets_as_home_sets_it(self):
        # minimized windows at an edge, so their rows are live: every place, size, show, switch and module of the page
        done = self.walk("bar", "WINPAD_PLACE=top center\n")
        self.assertTrue({"bar:row:place", "bar:row:pad-width", "bar:row:pad-band"} <= set(done), done)
        self.assertTrue(any(i.startswith("bar:row:module-") for i in done), done)


if __name__ == "__main__":
    unittest.main()
