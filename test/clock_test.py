#!/usr/bin/env python3
# tests for lib/clock.py -- plain asserts, standard library only: the zones a machine lists, what a row of one says,
# and a typed date or time read, or refused with the code the shell turns into words.

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
CLOCK = os.path.join(REPO, "lib", "clock.py")
sys.path.insert(0, os.path.join(REPO, "lib"))
import clock  # noqa: E402

passed = 0


def ok(cond, what):
    global passed
    if not cond:
        sys.stderr.write("FAIL %s\n" % what)
        sys.exit(1)
    passed += 1


def refused(f, code):
    try:
        f()
    except clock.Refused as r:
        return r.code == code
    return False


def zone_file(base, name, utc_offset_hours=0):
    """A real TZif file: a fixed-offset zone written as tzdata writes version 2 data, no transitions."""
    path = os.path.join(base, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    off = utc_offset_hours * 3600
    head = b"TZif2" + b"\0" * 15
    counts = (0).to_bytes(4, "big") * 3 + (0).to_bytes(4, "big") + (1).to_bytes(4, "big") + (4).to_bytes(4, "big")
    body = off.to_bytes(4, "big", signed=True) + b"\0\0" + b"ABC\0"
    v1 = head + counts + body
    with open(path, "wb") as f:
        f.write(v1 + v1 + b"\n<ABC>" + str(-utc_offset_hours).encode() + b"\n")


root = tempfile.mkdtemp(prefix="clock-test.")
try:
    base = os.path.join(root, "usr/share/zoneinfo")
    zone_file(base, "UTC")
    zone_file(base, "Europe/Lisbon", 0)
    zone_file(base, "America/Sao_Paulo", -3)
    zone_file(base, "Europe/Oslo", 1)
    zone_file(base, "Asia/Tokyo", 9)
    zone_file(base, "posix/Asia/Tokyo", 9)
    with open(os.path.join(base, "zone1970.tab"), "w") as f:
        f.write("# comment\nPT\t+3843-00908\tEurope/Lisbon\nBR\t-2332-04637\tAmerica/Sao_Paulo\tS & SE Brazil\n"
                "JP\t+353916+1394441\tAsia/Tokyo\nXX\t+0000+00000\tNowhere/Gone\n")
    with open(os.path.join(base, "zone.tab"), "w") as f:
        f.write("NO\t+5955+01045\tEurope/Oslo\n")

    # the source: both lists of tzdata, UTC first, a name with no zone file left out, the one in use kept
    names = clock.zone_names(root)
    ok(names == ["UTC", "America/Sao_Paulo", "Asia/Tokyo", "Europe/Lisbon", "Europe/Oslo"], "zones from both tabs: %s" % names)
    zone_file(base, "Etc/GMT+3", -3)
    ok("Etc/GMT+3" in clock.zone_names(root, "Etc/GMT+3"), "the zone in use is listed though no tab has it")
    ok("../etc/passwd" not in clock.zone_names(root, "../etc/passwd"), "a path is never a zone")

    # no tab: the files under zoneinfo, without posix/ and right/, and only tzdata's own files
    for tab in ("zone1970.tab", "zone.tab"):
        os.remove(os.path.join(base, tab))
    with open(os.path.join(base, "iso3166.tab"), "w") as f:
        f.write("PT\tPortugal\n")
    walked = clock.zone_names(root)
    ok("Asia/Tokyo" in walked and "posix/Asia/Tokyo" not in walked and "iso3166.tab" not in walked, "walked: %s" % walked)
    ok(clock.zone_names(os.path.join(root, "none")) == [], "a machine with no tzdata lists none")

    # the rows: the city its words, the region its group, the time there, the current checked with no step
    now = dt.datetime(2026, 12, 23, 14, 5, tzinfo=dt.timezone.utc)
    rows = {r["also"]: r for r in clock.zone_rows(root, "24", "Europe/Lisbon", now)}
    sp = rows["America/Sao_Paulo"]
    ok(sp["text"] == "Sao Paulo" and sp["group"] == "America" and sp["columns"] == ["11:05"], "sao paulo row: %s" % sp)
    ok(sp["tool"] == {"name": "clock_zone", "arguments": {"zone": "America/Sao_Paulo"}} and sp["sign"] == "blank" and sp["back"], "a zone's step")
    li = rows["Europe/Lisbon"]
    ok(li["sign"] == "check" and li["tool"] is None, "the zone in use is checked and has no step")
    ok(rows["UTC"]["group"] is None and rows["UTC"]["text"] == "UTC", "UTC stands alone")
    ok(clock.zone_rows(root, "12", "", now)[0]["columns"] == ["2:05 PM"], "a 12 hour clock's time there")
    ok(rows["Asia/Tokyo"]["columns"] == ["23:05"], "tokyo's time")

    # a zone file zoneinfo cannot read is still listed, with no time beside it
    with open(os.path.join(base, "Etc/Short"), "wb") as f:
        f.write(b"TZif")
    short = {r["also"]: r for r in clock.zone_rows(root, "24", "Etc/Short", now)}["Etc/Short"]
    ok(short["columns"] == [] and short["sign"] == "check", "a short zone file: %s" % short)

    # the command line, as the shell calls it
    out = subprocess.run([sys.executable, "-I", CLOCK, "zones", root, "24", "UTC"], capture_output=True, text=True, check=True).stdout
    ok(json.loads(out)[0]["id"] == "clock:zone:UTC", "zones from the command line")
finally:
    shutil.rmtree(root)

# a date: ISO, or with slashes; the wrong shape is 2, no such day is 3
ok(clock.parse_date("2026-12-23") == (2026, 12, 23) and clock.parse_date(" 2027/1/5 ") == (2027, 1, 5), "dates read")
for bad in ("", "23/12/2026", "12-23", "tomorrow", "2026-12-23 10:00"):
    ok(refused(lambda: clock.parse_date(bad), 2), "date shape refused: %r" % bad)
for bad in ("2026-02-30", "2026-13-01", "2026-00-10", "1969-12-31", "2100-01-01"):
    ok(refused(lambda: clock.parse_date(bad), 3), "no such date: %r" % bad)
ok(clock.parse_date("2028-02-29") == (2028, 2, 29), "a leap day")

# a time: 24 hours takes 14:05 and an am or pm too; 12 hours asks for one
ok(clock.parse_time("14:05", "24") == (14, 5, 0) and clock.parse_time("9:07:30", "24") == (9, 7, 30), "24 hour times")
ok(clock.parse_time("2:05 pm", "12") == (14, 5, 0) and clock.parse_time("12:00 AM", "12") == (0, 0, 0), "12 hour times")
ok(clock.parse_time("12:30pm", "12") == (12, 30, 0) and clock.parse_time("7:15 a.m.", "12") == (7, 15, 0), "noon and a.m.")
ok(clock.parse_time("2:05 pm", "24") == (14, 5, 0), "am or pm on a 24 hour clock")
for bad, fmt in (("14:05", "12"), ("2 pm", "12"), ("1405", "24"), ("", "24"), ("noon", "12")):
    ok(refused(lambda: clock.parse_time(bad, fmt), 2), "time shape refused: %r %s" % (bad, fmt))
for bad, fmt in (("24:00", "24"), ("13:00 pm", "12"), ("0:30 am", "12"), ("10:60", "24"), ("10:00:61", "24")):
    ok(refused(lambda: clock.parse_time(bad, fmt), 3), "no such time: %r %s" % (bad, fmt))

# the stamp: the part not typed comes from now
now = dt.datetime(2026, 12, 23, 14, 5, 9)
ok(clock.when("date", "2027-01-02", "24", now) == "2027-01-02 14:05:09", "a date keeps the time")
ok(clock.when("time", "8:30 am", "12", now) == "2026-12-23 08:30:00", "a time keeps the date")
for args, code in ((["when", "date", "2026-02-30", "24"], 3), (["when", "time", "14:05", "12"], 2), (["when", "time", "14:05", "24"], 0)):
    rc = subprocess.run([sys.executable, "-I", CLOCK] + args, capture_output=True, text=True).returncode
    ok(rc == code, "exit %s for %s, got %s" % (code, args, rc))

print("clock_test: %d ok" % passed)
