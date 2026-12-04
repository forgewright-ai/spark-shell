#!/usr/bin/env python3
"""Native saved-profile deletion and UUID reuse on disposable simulated radios."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]


def virtual():
    """A VM by its firmware's product name, as network_auth_native checks it: runit has no systemd-detect-virt."""
    try:
        product = Path("/sys/class/dmi/id/product_name").read_text()
    except OSError:
        return False
    return any(name in product for name in ("QEMU", "KVM", "Standard PC"))


def main():
    if os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1" or not virtual():
        raise SystemExit("only an explicitly disposable virtual machine")
    if len(sys.argv) != 2:
        raise SystemExit("choose the disposable simulated Wi-Fi interface")
    device = sys.argv[1]
    spec = importlib.util.spec_from_file_location("wifi_profiles", REPO / "lib/wifi_profiles.py")
    wifi = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wifi)
    native = wifi.Profiles("nmcli", device)
    before = {r["native"] for r in native.snapshot()}
    created = []
    def nm(*args):
        subprocess.run(["nmcli", "--wait", "10", *args], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15)
    try:
        for _ in range(2):
            nm("connection", "add", "type", "wifi", "ifname", device, "con-name", "Arc3 identical", "ssid", "Arc3 fixture")
        rows = [r for r in native.snapshot() if r["native"] not in before]
        created.extend(r["native"] for r in rows)
        assert len(rows) == 2 and rows[0]["id"] != rows[1]["id"]
        first, second = rows
        assert native.act("forget", second["id"])["status"] == "succeeded"
        assert first["id"] in {r["id"] for r in native.snapshot()}
        nm("connection", "add", "type", "wifi", "ifname", device, "con-name", "Arc3 identical", "ssid", "Arc3 fixture", "connection.uuid", second["native"])
        replacement = next(r for r in native.snapshot() if r["native"] == second["native"])
        assert replacement["id"] != second["id"]
        try:
            native.act("forget", second["id"])
        except wifi.Refused:
            pass
        else:
            raise AssertionError("stale selection deleted a replacement")
        assert replacement["id"] in {r["id"] for r in native.snapshot()}
        print("ok: native duplicate profiles, verified deletion, UUID reuse and stale-selection refusal (simulated radios)")
    finally:
        for uuid in created:
            subprocess.run(["nmcli", "connection", "delete", "uuid", uuid],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)


if __name__ == "__main__":
    main()
