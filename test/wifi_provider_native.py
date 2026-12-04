#!/usr/bin/env python3
"""Real provider lifetime, terminal authorization and restart on a simulated radio."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
import authorization
from display_test import Provider
from provider_acceptance import Providers
from wifi_session import endpoint


def main():
    if (os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1"
            or Path("/sys/class/dmi/id/sys_vendor").read_text().strip() != "QEMU"):
        raise SystemExit("only an explicitly disposable virtual machine")
    if len(sys.argv) != 2:
        raise SystemExit("choose one simulated Wi-Fi interface")
    device = sys.argv[1]
    assert (Path("/sys/class/net") / device / "device/driver").resolve().name == "mac80211_hwsim"
    def nm(*args):
        return subprocess.check_output(["nmcli", "--wait", "10", *args], text=True, stderr=subprocess.DEVNULL, timeout=15).strip()
    assert nm("-g", "GENERAL.NM-MANAGED", "device", "show", device) == "yes"
    before = set(nm("-g", "UUID", "connection", "show").splitlines())
    created = []
    case = Providers()
    case.setUp()
    try:
        for _ in range(2):
            nm("connection", "add", "type", "wifi", "ifname", device, "con-name", "Arc3 provider duplicate",
               "ssid", "Arc3 provider fixture", "connection.autoconnect", "no")
        created = list(set(nm("-g", "UUID", "connection", "show").splitlines()) - before)
        assert len(created) == 2
        config = case.home / "config/spark-shell/config"
        config.parent.mkdir(parents=True)
        config.write_text("DESKTOP=sway\nAI_ACCESS=act\n")
        net = case.home / "sys/class/net"
        net.mkdir(parents=True)
        case.env["SPARK_SHELL_SYS"] = str(case.home / "sys")
        def choices(provider):
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            return [r["tool"]["arguments"]["name"] for r in rows
                    if r["text"].startswith("Arc3 provider duplicate") and (r.get("tool") or {}).get("name") == "wifi_connect"]
        with Provider(case, section="wifi") as provider:
            assert choices(provider) == [], "fixture unexpectedly exposed a radio before hotplug"
            (net / device).symlink_to(Path("/sys/class/net") / device)
            targets = choices(provider)
            assert len(targets) == 2 and all(re.fullmatch(r"wifi:[0-9a-f]{32}:[0-9a-f]{64}", t) for t in targets), targets
            with patch.dict(os.environ, case.env, clear=True):   # the provider's runtime folder
                original_socket = endpoint(targets[0].split(":")[1])
            # _native_call creates a separate authorized provider. The selected
            # lifetime must remain the original observer's, even after consent.
            with patch.dict(os.environ, case.env, clear=True):
                result = authorization._native_call("wifi", {"name": "wifi_forget", "arguments": {"name": targets[1]}})
            assert result["structuredContent"]["status"] == "succeeded", result
            assert choices(provider) == [targets[0]], "terminal approval changed another profile"
            service = (["systemctl", "restart", "NetworkManager"] if Path("/run/systemd/system").is_dir()
                       else ["sv", "-w", "15", "restart", "/var/service/NetworkManager"])
            subprocess.run(service, check=True, timeout=20, stdout=subprocess.DEVNULL)
            fresh = []
            for _ in range(30):
                fresh = choices(provider)
                if fresh and fresh != [targets[0]]:
                    break
                time.sleep(.2)
            assert len(fresh) == 1 and fresh[0] != targets[0], fresh
            result = provider.call("wifi_forget", name=targets[0])
            assert result.get("isError") or result.get("error"), result
            assert choices(provider) == fresh, "stale pre-restart reference mutated the current profile"
            with patch.dict(os.environ, case.env, clear=True):
                restarted_socket = endpoint(fresh[0].split(":")[1])
        assert not original_socket.exists() and not restarted_socket.exists(), "provider cleanup left its observer socket"
        print("ok: native provider hotplug, terminal exact authorization, service restart, stale refusal and cleanup (simulated radio)")
    finally:
        case.doCleanups()
        for uuid in created:
            subprocess.run(["nmcli", "connection", "delete", "uuid", uuid], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=15)


if __name__ == "__main__":
    main()
