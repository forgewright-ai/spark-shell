#!/usr/bin/env python3
"""Minimal native readback for display recovery when jq is unavailable."""
import json
import sys


def rows(outputs):
    for output in outputs:
        mode, rect = output.get("current_mode"), output["rect"]
        resolution = ""
        if mode:
            resolution = f'{mode["width"]}x{mode["height"]}'
            if mode.get("refresh", 0) > 0:
                resolution += f'@{mode["refresh"] / 1000:g}Hz'
        yield [output["name"], " ".join(output.get(k) or "Unknown" for k in ("make", "model", "serial")),
               "on" if output.get("active") else "off", resolution, f'{output.get("scale", 1):.4f}'.rstrip("0").rstrip("."),
               *[str(rect[k]) for k in ("x", "y", "width", "height")], output.get("model", ""), output.get("transform", "normal")]


if __name__ == "__main__":
    try:
        for row in rows(json.load(sys.stdin)):
            print("\t".join(str(value).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r") for value in row))
    except (ValueError, TypeError, KeyError):
        sys.exit(1)
