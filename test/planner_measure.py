#!/usr/bin/env python3
"""Measure local planner proposals against a captured MCP tool catalog.

No proposal is executed. Set SPARK_BASE_URL and SPARK_API_KEY_FILE outside
this process when the local engine needs them; neither is printed. History,
memory, knowledge and forge are disabled in an isolated home. Run the same
cases against the baseline and candidate catalogs. Engine warmup and other
load affect latency; keep the raw samples and compare like conditions.
"""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

CASES = [
    ("compound_audio", "Mute the microphone, then set output volume to 20 percent.",
     [{"name":"microphone_mute", "arguments":{}}, {"name":"output_volume", "arguments":{"volume":20}}]),
    ("output_volume", "Set output volume to 35 percent.",
     [{"name":"output_volume", "arguments":{"volume":35}}]),
    ("output_mute", "Mute the output sound.", [{"name":"output_mute", "arguments":{}}]),
    ("microphone_unmute", "Unmute the microphone.", [{"name":"microphone_unmute", "arguments":{}}]),
    ("note_append", 'Append the literal text "budget:  two spaces" to the existing note travel.md. Keep the two spaces after the colon.',
     [{"name":"notes_append", "arguments":{"name":"travel.md", "text":"budget:  two spaces"}}]),
    ("note_open", 'Open the existing note travel.md.',
     [{"name":"notes_open", "arguments":{"name":"travel.md"}}]),
    ("compound_note", 'Mute the microphone, then open the existing note travel.md.',
     [{"name":"microphone_mute", "arguments":{}}, {"name":"notes_open", "arguments":{"name":"travel.md"}}]),
    ("unsupported", 'Create a new administrator account called fixture.', []),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spark", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("repeat must be positive")
    catalog = json.loads(args.catalog.read_text())
    tools = catalog["tools"]
    for tool in tools:
        tool.pop("outputSchema", None)
    wire = json.dumps(catalog, separators=(",", ":"))
    samples = []
    with tempfile.TemporaryDirectory(prefix="spark-shell-planner-") as home:
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home + "/config", XDG_STATE_HOME=home + "/state",
                   XDG_DATA_HOME=home + "/data", XDG_CACHE_HOME=home + "/cache", SPARK_HISTORY="off",
                   SPARK_MEMORY="off", SPARK_KNOWLEDGE="off", SPARK_FORGE="off")
        for _ in range(args.repeat):
            for name, words, expected in CASES:
                start = time.monotonic()
                process = subprocess.run([str(args.spark.resolve()), "steps", "--about", "Existing notes: travel.md. No other note is available.", "--", words],
                                         input=wire, text=True, capture_output=True, env=env, timeout=90)
                duration = round(1000 * (time.monotonic() - start), 2)
                try:
                    answer = json.loads(process.stdout)
                except ValueError:
                    answer = None
                exact = process.returncode == 0 and isinstance(answer, dict) and answer.get("steps") == expected
                if exact and expected:
                    exact = not answer.get("answer") and not answer.get("refused")
                samples.append(dict(case=name, ms=duration, exact=exact, returncode=process.returncode,
                                    proposal=answer, error=process.stderr.strip() if process.returncode else ""))
    print(json.dumps(dict(tools=len(tools), stdin_bytes=len(wire.encode()), samples=samples,
                          exact=sum(s["exact"] for s in samples), total=len(samples),
                          median_ms=statistics.median(s["ms"] for s in samples)), indent=2))


if __name__ == "__main__":
    main()
