#!/usr/bin/env python3
"""Capture a synthetic Linux catalog for paired planner measurements.

Source a candidate or historical checkout with an empty home and no system
or session bus. All native desktop providers are represented. This measures
the eligible catalog, not installed hardware or native operation latency.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--surface", choices=("desktop", "terminal"), default="desktop")
    args = parser.parse_args()
    repo = args.repo.resolve()
    modules = re.findall(r'^\. "\$REPO/src/([a-z_]+)\.sh"$', (repo / "spark-shell").read_text(), re.M)
    if not modules:
        parser.error("the checkout has no shell modules")
    script = 'REPO=$1\n' + '\n'.join('. "$REPO/src/' + module + '.sh"' for module in modules) + '''
config_load
OS=Linux; DESKTOP=sway
accounts_ai() { echo act; }
lpstat() { :; }
panel_blocks_here() { echo 'lan wifi bt out mic output microphone theme mouse touchpad'; }   # out and mic for a checkout before v0.238
if [ "$2" = terminal ]; then want_tools
else
    for t in $PROVIDE_TOOLS; do
        tool_spec "$t" || continue
        case $_th in *p*) continue ;; esac
        tool_json "$t"
    done | jq -cs '{tools:map(del(.outputSchema))}'
fi
'''
    with tempfile.TemporaryDirectory(prefix="planner-catalog-") as home:
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home + "/config", XDG_STATE_HOME=home + "/state",
                   XDG_DATA_HOME=home + "/data", XDG_CACHE_HOME=home + "/cache", XDG_RUNTIME_DIR=home + "/runtime",
                   DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + home + "/no-bus", DBUS_SESSION_BUS_ADDRESS="unix:path=" + home + "/no-session")
        for key in ("WAYLAND_DISPLAY", "SWAYSOCK", "I3SOCK", "DISPLAY"):
            env.pop(key, None)
        result = subprocess.run(["sh", "-c", script, "catalog", str(repo), args.surface], env=env,
                                text=True, capture_output=True, timeout=30, check=True)
        if result.stderr:
            raise RuntimeError(result.stderr)
        print(json.dumps(json.loads(result.stdout), separators=(",", ":")))


if __name__ == "__main__":
    main()
