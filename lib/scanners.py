#!/usr/bin/env python3
"""Scan one page through SANE's scanimage: the scanners it finds, never a server added or a setting changed.

A document is scanned in gray at 300 dpi to a PDF in the documents folder, a photo in color at 300 dpi to a
JPEG in the pictures folder, each under scans/ and named by the time, as a screenshot is. A document's PDF is
written here around the JPEG scanimage gives: scanimage's own PDF (SANE 1.4.0) names a gray page RGB, and a viewer
then draws it three times across a third of the page. The file is written
under a hidden name and renamed when the scan is whole, so a scan cut short leaves nothing.
"""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

FIND_SECONDS = 9      # SANE asks every backend in turn: about seven seconds on a Void box; the dialog reads for ten
SCAN_SECONDS = 90     # one page at 300 dpi; with a fresh list and the scanner's options it stays under the dialog's 120 a step
# what the rows' scrubber drops (src/rows.sh SCRUB_UNSEEN), and U+FFFD for bytes that were no UTF-8: a scanner whose
# id holds one is left out, as the id would not come back from a row the same; its name only loses them
UNSEEN = re.compile("[\x00-\x1f\x7f-\x9f\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u2028-\u202e\u2060-\u2069"
                    "\u3164\ufeff\uffa0\ufff9-\ufffb\ufffd\U000e0000-\U000e007f]")
KINDS = {
    "document": {"mode": "Gray", "format": "jpeg", "suffix": ".pdf", "role": "DOCUMENTS", "folder": "documents"},
    "photo": {"mode": "Color", "format": "jpeg", "suffix": ".jpg", "role": "PICTURES", "folder": "pictures"},
}


class Refused(Exception):
    pass


def scanimage(*args, seconds):
    try:
        return subprocess.run(["scanimage", *args], stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=seconds, env={**os.environ, "LC_ALL": "C"})
    except FileNotFoundError as exc:
        raise Refused("scanimage, the scanner program of SANE, is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise Refused("the scanner did not answer in time") from exc
    except OSError as exc:
        raise Refused("scanimage could not be run") from exc


def status():
    # each scanner opens with a mark made new for this call: a name a network scanner gives itself cannot hold it,
    # so no name can start a scanner of its own, as one naming SANE's net backend and another host would
    mark = secrets.token_hex(8) + "\t"
    result = scanimage("--formatted-device-list=" + mark + "%d\t%v\t%m%n", seconds=FIND_SECONDS)
    if result.returncode:
        raise Refused("the scanners could not be listed")
    found = []
    for record in result.stdout.split(mark)[1:]:
        parts = record[:-1].split("\t") if record.endswith("\n") else []
        if len(parts) != 3 or not parts[0] or UNSEEN.search(parts[0]):
            continue
        device, vendor, model = parts[0], UNSEEN.sub("", parts[1]), UNSEEN.sub("", parts[2])
        # a webcam is no scanner; SANE's video backend lists one as a device too
        if device.startswith("v4l:"):
            continue
        name = model.strip() or device
        if vendor.strip() and vendor.strip() not in ("eSCL", "WSD", "Noname") and not name.lower().startswith(vendor.strip().lower()):
            name = vendor.strip() + " " + name
        found.append({"id": device, "name": name})
    # sane-airscan and SANE's own eSCL backend both list a network scanner: the airscan one is kept, as it
    # speaks eSCL and WSD alike; an eSCL one airscan did not find stays
    airscan = [item["name"].lower() for item in found if item["id"].startswith("airscan:")]
    found = [item for item in found
             if not (item["id"].startswith("escl:") and any(n.startswith(item["name"].lower()) for n in airscan))]
    return {"scanners": found}


def user_dir(role, fallback):
    """The folder of a role from user-dirs.dirs, a path under the home alone; else ~/fallback."""
    home = Path.home()
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
    try:
        for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
            match = re.fullmatch(r'XDG_%s_DIR="\$HOME/([^"$\\`]+)"' % role, line.strip())
            if match and not UNSEEN.search(match[1]) and all(p and not p.startswith(".") for p in match[1].split("/")):
                return home / match[1]
    except OSError:
        pass
    return home / fallback


def choices(device):
    """The scanner's own words for its modes and the resolutions it takes, from scanimage --all-options."""
    result = scanimage("--device-name=" + device, "--all-options", seconds=FIND_SECONDS)
    if result.returncode:
        raise Refused("the scanner could not be opened; it may be off or busy")
    modes, dpi = [], []
    for line in result.stdout.splitlines():
        match = re.match(r"\s+--mode ([^\[]+?)(?: \[.*\])?$", line)
        if match:
            modes = [m.strip() for m in match[1].split("|") if m.strip()]
        match = re.match(r"\s+--resolution ([0-9]+(?:\.[0-9]+)?)\.\.([0-9]+(?:\.[0-9]+)?)", line)
        if match:   # a range: 300 inside it
            dpi = [max(float(match[1]), min(float(match[2]), 300.0))]
            continue
        match = re.match(r"\s+--resolution ([0-9]+(?:\.[0-9]+)?(?:\|[0-9]+(?:\.[0-9]+)?)*)(?:dpi)?\b", line)
        if match:   # a list: the one nearest 300
            dpi = [float(v) for v in match[1].split("|")]
    return modes, dpi


def pick_mode(modes, kind):
    """Gray for a document, color for a photo, in the scanner's own word for it; None where it names no mode."""
    want = "gray" if kind == "document" else "colo"
    exact = "Gray" if kind == "document" else "Color"
    if exact in modes:
        return exact
    return next((m for m in modes if want in m.lower()), None) if modes else None


def pdf_of_jpeg(jpeg, dpi):
    """A one-page PDF holding the JPEG as it is, at DPI, in the JPEG's own color space: gray or RGB."""
    if jpeg[:2] != b"\xff\xd8":
        raise ValueError("no JPEG")
    width = height = comps = None
    k = 2
    while k + 4 <= len(jpeg) and jpeg[k] == 0xFF:
        marker = jpeg[k + 1]
        if marker == 0xFF:   # a fill byte
            k += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            k += 2
            continue
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and k + 10 <= len(jpeg):
            height, width, comps = int.from_bytes(jpeg[k + 5:k + 7], "big"), int.from_bytes(jpeg[k + 7:k + 9], "big"), jpeg[k + 9]
            break
        k += 2 + int.from_bytes(jpeg[k + 2:k + 4], "big")
    space = {1: b"/DeviceGray", 3: b"/DeviceRGB"}.get(comps)
    if not (width and height and space):
        raise ValueError("the JPEG names no size or color")
    w, h = width * 72 / dpi, height * 72 / dpi
    draw = b"q %.2f 0 0 %.2f 0 0 cm /Im0 Do Q" % (w, h)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>"
        % (w, h),
        b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s /BitsPerComponent 8 /Filter /DCTDecode"
        b" /Length %d >>\nstream\n" % (width, height, space, len(jpeg)) + jpeg + b"\nendstream",
        b"<< /Length %d >>\nstream\n" % len(draw) + draw + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def known():
    """The scanners a scan may use: the list the rows showed (SCANNERS_KNOWN, kept five minutes), else asked anew.
    Only a listed one is opened: SANE's net backend would reach any host a device name named."""
    path = os.environ.get("SCANNERS_KNOWN")
    if path:
        try:
            at, _, listed = Path(path).read_text().partition("\n")
            if 0 <= time.time() - int(at) < 300:
                return json.loads(listed)["scanners"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return status()["scanners"]


def scan(kind, device):
    spec = KINDS[kind]
    scanner = next((item for item in known() if isinstance(item, dict) and item.get("id") == device), None)
    if not scanner:
        raise Refused("that scanner is no longer found; look for scanners again")
    modes, dpi = choices(device)
    mode = pick_mode(modes, kind)
    if modes and not mode:
        raise Refused("the scanner cannot scan in %s" % ("gray" if kind == "document" else "color"))
    resolution = min(dpi, key=lambda v: abs(v - 300)) if dpi else None
    folder = user_dir(spec["role"], spec["folder"]) / "scans"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Refused("the folder %s could not be made" % folder) from exc
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    target = folder / (stamp + spec["suffix"])
    n = 2
    while target.exists():
        target = folder / ("%s-%d%s" % (stamp, n, spec["suffix"]))
        n += 1
    part = folder / ("." + target.name + ".part")
    try:
        args = ["--device-name=" + device]
        if mode:
            args += ["--mode", mode]
        if resolution:
            args += ["--resolution", "%g" % resolution]
        result = scanimage(*args, "--format=" + spec["format"], "--output-file=" + str(part), seconds=SCAN_SECONDS)
        if result.returncode or not part.is_file() or part.stat().st_size == 0:
            if "busy" in (result.stderr or "").lower():
                raise Refused("the scanner is busy; try again when it is done")
            raise Refused("the scanner did not finish the scan")
        if spec["suffix"] == ".pdf":
            try:
                part.write_bytes(pdf_of_jpeg(part.read_bytes(), resolution or 300))
            except ValueError as exc:
                raise Refused("the scanner's page could not be read") from exc
        os.replace(part, target)
    finally:   # scanimage writes PART.part itself and renames it when the page is whole
        for left in (part, part.with_name(part.name + ".part")):
            try:
                left.unlink()
            except OSError:
                pass
    shown = str(target).replace(str(Path.home()), "~", 1)
    return {"receipt": "scanned to " + shown, "path": str(target)}


def main():
    try:
        if sys.argv[1:] == ["status"]:
            result = status()
        elif len(sys.argv) == 3 and sys.argv[1] in KINDS:
            result = scan(sys.argv[1], sys.argv[2])
        else:
            raise Refused("scanners take status, or document or photo and a scanner")
        print(json.dumps(result))
        return 0
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
