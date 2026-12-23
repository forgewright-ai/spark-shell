#!/usr/bin/env python3
"""The clock's settings: the time zones this machine has, and a typed date or time read as the stamp a setter takes.

  clock.py zones ROOT FORMAT CURRENT   -> the zones as JSON rows, CURRENT checked, each with the time there (12|24)
  clock.py when date|time VALUE FORMAT -> "YYYY-MM-DD HH:MM:SS", the part not typed taken from now; exit 2 for a value
                                          of the wrong shape, 3 for one that is no day or no time
"""
import datetime as dt
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

ZONE = re.compile(r"^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$")


class Refused(Exception):
    """A typed value refused: code 2 its shape, 3 no such day or time."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def is_zone(base, name):
    """A zone is a name under zoneinfo whose file starts as tzdata's own (TZif)."""
    if not ZONE.match(name) or ".." in name:
        return False
    try:
        with open(os.path.join(base, name), "rb") as f:
            return f.read(4) == b"TZif"
    except OSError:
        return False


def zone_names(root, current=""):
    """Every zone tzdata lists (zone.tab, one a country, and zone1970.tab), UTC and the one in use; the files under
    zoneinfo where neither list is there. Sorted, UTC first."""
    base = os.path.join(root or "/", "usr/share/zoneinfo")
    names = set()
    listed = False
    for tab in ("zone1970.tab", "zone.tab"):
        try:
            with open(os.path.join(base, tab), encoding="utf-8") as f:
                listed = True
                for line in f:
                    parts = line.split("\t")
                    if line.startswith("#") or len(parts) < 3:
                        continue
                    names.add(parts[2].strip())
        except OSError:
            continue
    if not listed:
        for top, dirs, files in os.walk(base):
            rel = os.path.relpath(top, base)
            dirs[:] = [d for d in dirs if d not in ("posix", "right") and not d.startswith(".")]
            for f in files:
                names.add(f if rel == "." else rel + "/" + f)
    names.update(["UTC", current])
    zones = [n for n in names if n and is_zone(base, n)]
    return sorted(zones, key=lambda n: (n != "UTC", n.lower()))


def clock_text(when, fmt):
    """The time as the bar says it: 14:05, or 2:05 PM."""
    if fmt == "12":
        return when.strftime("%I:%M %p").lstrip("0")
    return when.strftime("%H:%M")


def zone_rows(root, fmt, current, now=None):
    """The zones as rows: the city its words (Sao Paulo), the region its group (America), the time there beside it,
    the one in use checked; the zone's own name is what a search finds and what the step sends."""
    base = os.path.join(root or "/", "usr/share/zoneinfo")
    now = now or dt.datetime.now(dt.timezone.utc)
    rows = []
    for name in zone_names(root, current):
        region, _, city = name.rpartition("/")
        try:
            with open(os.path.join(base, name), "rb") as f:
                there = clock_text(now.astimezone(ZoneInfo.from_file(f)), fmt)
        except Exception:   # a zone file zoneinfo cannot read (cut short, a newer format): listed with no time beside it
            there = ""
        on = name == current
        rows.append({"id": "clock:zone:" + name, "sign": "check" if on else "blank", "text": city.replace("_", " "),
                     "also": name, "group": region.replace("_", " ") or None, "columns": [there] if there else [],
                     "tool": None if on else {"name": "clock_zone", "arguments": {"zone": name}},
                     "more": [], "children": None, "back": True})
    return rows


def parse_date(text):
    """2026-12-23 (or with slashes) -> (y, m, d)."""
    m = re.fullmatch(r"\s*(\d{4})[-/](\d{1,2})[-/](\d{1,2})\s*", text)
    if not m:
        raise Refused(2)
    y, mo, d = (int(g) for g in m.groups())
    if not 1970 <= y <= 2099:
        raise Refused(3)
    try:
        dt.date(y, mo, d)
    except ValueError:
        raise Refused(3) from None
    return y, mo, d


def parse_time(text, fmt):
    """14:05, 14:05:30, or 2:05 pm (am, pm, a.m., p.m.; a 12 hour clock asks for one) -> (h, m, s)."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(?:([ap])\.?\s*m\.?)?\s*", text, re.IGNORECASE)
    if not m:
        raise Refused(2)
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    half = (m.group(4) or "").lower()
    if fmt == "12" and not half:
        raise Refused(2)
    if mi > 59 or s > 59:
        raise Refused(3)
    if half:
        if not 1 <= h <= 12:
            raise Refused(3)
        h = h % 12 + (12 if half == "p" else 0)
    elif h > 23:
        raise Refused(3)
    return h, mi, s


def when(kind, text, fmt, now=None):
    """The stamp a setter takes: the date typed at the time it is now, or the time typed on today's date."""
    now = now or dt.datetime.now()
    if kind == "date":
        y, mo, d = parse_date(text)
        h, mi, s = now.hour, now.minute, now.second
    elif kind == "time":
        y, mo, d = now.year, now.month, now.day
        h, mi, s = parse_time(text, fmt)
    else:
        raise Refused(2)
    return "%04d-%02d-%02d %02d:%02d:%02d" % (y, mo, d, h, mi, s)


def main(argv):
    if len(argv) == 4 and argv[0] == "zones":
        print(json.dumps(zone_rows(argv[1], argv[2], argv[3]), separators=(",", ":")))
        return 0
    if len(argv) == 4 and argv[0] == "when":
        try:
            print(when(argv[1], argv[2], argv[3]))
        except Refused as r:
            return r.code
        return 0
    sys.stderr.write("usage: clock.py zones ROOT FORMAT CURRENT | when date|time VALUE FORMAT\n")
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
