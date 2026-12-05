#!/usr/bin/env python3
"""Hidden SSIDs through real MCP, native authorization and disposable radios."""
import json
import os
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_access_points_native import main
from display_test import Provider
from provider_acceptance import Providers


def exercise(folder, station, namespace, radio):
    from wifi_profiles import Profiles, NM
    import wifi_join

    subprocess.run(["ip", "netns", "exec", namespace, "ip", "address", "add", "192.0.2.1/24", "dev", radio], check=True)
    dhcp = subprocess.Popen(["ip", "netns", "exec", namespace, "dnsmasq", "--no-daemon", "--port=0",
        "--interface=" + radio, "--bind-interfaces", "--dhcp-range=192.0.2.10,192.0.2.50,1h",
        "--dhcp-leasefile=" + str(folder / "leases"), "--no-resolv", "--no-hosts"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    native = Profiles("nmcli", station)
    native.interface()
    before = set(str(p) for p in native.call(wifi_join.ROOT + "/Settings", NM + ".Settings", "ListConnections"))
    case = Providers()
    case.setUp()
    security = os.environ.get("SPARK_SHELL_TEST_WIFI_SECURITY", "wpa2")
    name = "-Arc3 hidden AP" if os.environ.get("SPARK_SHELL_TEST_WIFI_LEADING_DASH") == "1" else "Arc3 hidden AP"
    try:
        config = case.home / "config/spark-shell/config"
        config.parent.mkdir(parents=True)
        config.write_text("DESKTOP=sway\nAI_ACCESS=act\n")
        net = case.home / "sys/class/net"
        net.mkdir(parents=True)
        (net / station).symlink_to(Path("/sys/class/net") / station)
        case.env["SPARK_SHELL_SYS"] = str(case.home / "sys")
        with Provider(case, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            hidden, = [r["tool"] for r in rows if (r.get("tool") or {}).get("name") == "wifi_hidden"]
            arguments = {**hidden["arguments"], "name": name, "security": security}
            if security != "open":
                arguments["password"] = "disposable-radio-key"
            with Provider(case, section="wifi", authorized=False) as untrusted:
                denied = untrusted.call("wifi_hidden", **arguments)
                assert denied.get("isError") or denied.get("error"), denied
                assert wifi_join.current(native)["profile"] == "/"
            if security != "open":
                # a wrong key: the answer names what to check, and the join leaves nothing
                wrong = provider.call("wifi_hidden", **{**arguments, "password": "wrong-disposable-key"})
                # nothing was connected before: no previous connection is named
                told = json.dumps(wrong)
                assert "the hidden network did not connect (check its name and password)" in told, wrong
                assert "previous connection" not in told, wrong
                assert wifi_join.current(native)["profile"] == "/"
                assert set(str(p) for p in native.call(wifi_join.ROOT + "/Settings", NM + ".Settings", "ListConnections")) == before, \
                    "a hidden join with a wrong key left its profile"
            result = provider.call("wifi_hidden", **arguments)
            assert result.get("structuredContent", {}).get("status") == "succeeded", result
            active = wifi_join.current(native)
            assert active["state"] == 2
            public = native.call(active["profile"], wifi_join.SETTINGS, "GetSettings")
            assert bytes(public["802-11-wireless"]["ssid"]) == name.encode()
            if security != "open":
                assert public["802-11-wireless-security"]["key-mgmt"] == ("sae" if security == "wpa3" else "wpa-psk")
            assert public["802-11-wireless"]["hidden"] and "bssid" not in public["802-11-wireless"]
            undo = result["structuredContent"]["undo"]
            restored = provider.call(undo["name"], **undo["arguments"])
            assert restored.get("structuredContent", {}).get("status") == "succeeded", restored
            assert wifi_join.current(native)["profile"] == "/"
            assert "disposable-radio-key" not in json.dumps(result) + json.dumps(restored)
        after = set(str(p) for p in native.call(wifi_join.ROOT + "/Settings", NM + ".Settings", "ListConnections"))
        assert after == before, "hidden join changed another profile"
        for receipt in (case.home / "state/spark-shell/wifi").glob("*.json"):
            assert receipt.stat().st_mode & 0o777 == 0o600
            assert "disposable-radio-key" not in receipt.read_text()
        print("ok: hidden " + security + " MCP, authorization denial, native activation, persistence, credential isolation and undo (simulated radios)")
    finally:
        # Only profiles named in this test's own private receipts are ours.
        for receipt in (case.home / "state/spark-shell/wifi").glob("*.json"):
            identifier = json.loads(receipt.read_text())["uuid"]
            subprocess.run(["nmcli", "connection", "delete", "uuid", identifier],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        dhcp.terminate()
        dhcp.wait(timeout=5)
        case.doCleanups()


if __name__ == "__main__":
    main(exercise, hidden=True)
