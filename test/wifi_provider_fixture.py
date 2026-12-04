#!/usr/bin/env python3
"""Persist public fake-radio state between real MCP provider subprocesses."""
import json
import os
from pathlib import Path
import sys

from wifi_join_test import Native, join, wifi


def main():
    path = Path(os.environ["WIFI_JOIN_FIXTURE"])
    state = json.loads(path.read_text())
    native = Native()
    native.owner = native.current_owner = state.get("owner", ":1.7")
    native.observer.epoch = state.get("epoch", "b" * 32)
    native.observer.generations = state.get("generations", {})
    for key in ("profiles", "versions", "active", "activation", "ap", "calls"):
        if key in state:
            setattr(native, key, state[key])
    native.saved = set(state.get("saved", native.saved))
    if "points" in state:
        native.points = {p: {**v, "Ssid": bytes.fromhex(v["Ssid"])} for p, v in state["points"].items()}
    action, target = sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else None
    folder = Path(os.environ["XDG_STATE_HOME"]) / "spark-shell/wifi"
    try:
        if action == "list":
            result = native.snapshot()
        elif action == "around":
            result = native.around()
        elif action == "interface":
            result = native.interface()
        elif action == "show":
            result = native.selected(target)
        elif action in ("join", "hidden"):
            network = None if action == "join" else {"name": next(arg.removeprefix("--ssid=") for arg in sys.argv if arg.startswith("--ssid=")),
                                                     "security": sys.argv[sys.argv.index("--security") + 1]}
            result = join.connect(native, folder, target, sys.stdin.read().removesuffix("\n"), network)
            result["undo"] = "wifi-join:" + result["undo"]
        elif action in ("restore", "show-recovery"):
            token = target.removeprefix("wifi-join:")
            record = join.load(folder, token)
            if action == "show-recovery":
                join.bind(native, record["device"])
                result = {"id": target, "phase": record["phase"]}
            else:
                result = join.recover(native, folder, token, record)
        else:
            result = native.act(action, target)
        print(json.dumps(result))
        return 0
    except wifi.Refused as exc:
        print(json.dumps({"status": exc.status, "receipt": str(exc)}))
        return 1
    finally:
        for key in ("profiles", "versions", "active", "activation", "ap", "calls"):
            state[key] = getattr(native, key)
        state["saved"] = sorted(native.saved)
        state["generations"] = native.observer.generations
        # The fake Native transport deliberately removes psk from GetSettings.
        # Never persist its in-memory credentials or the incoming request.
        path.write_text(json.dumps(state))


if __name__ == "__main__":
    raise SystemExit(main())
