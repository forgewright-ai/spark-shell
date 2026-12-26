#!/usr/bin/env python3
"""Scan through SANE's scanimage: the scanners it finds, and one at an address a person gives; no system setting changed.

A document is scanned in gray at 300 dpi to a PDF in the documents folder, a photo in color at 300 dpi to a JPEG or a
PNG in the pictures folder, each under scans/ and named by the time, as a screenshot is. A document takes every sheet
a scanner's feeder holds, else one page from the glass. Its pages stay in a private folder of the login (the batch,
under $XDG_RUNTIME_DIR), so that "page" adds more to the same PDF until "save" or "discard" ends it. The PDF is written
here around the JPEGs scanimage gives: scanimage's own PDF (SANE 1.4.0) names a gray page RGB, and a viewer then draws
it three times across a third of the page. Every file is written under a hidden name, read back, and renamed when
whole, so a scan cut short or cancelled leaves the folder as it was.
"""
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
from spark_lang import tr, trn  # noqa: E402

FIND_SECONDS = 9      # SANE asks every backend in turn: about seven seconds on a Void box; the dialog reads for ten
PAGE_SECONDS = 90     # one page at 300 dpi
CALL_SECONDS = 108    # a whole call, its list and the scanner's options included: the dialog stops a step at 120 s
# what the rows' scrubber drops (src/rows.sh SCRUB_UNSEEN), and U+FFFD for bytes that were no UTF-8: a scanner whose
# id holds one is left out, as the id would not come back from a row the same; its name only loses them
UNSEEN = re.compile("[\x00-\x1f\x7f-\x9f­؜ᅟᅠ᠎​-‏ -‮⁠-⁩"
                    "ㅤ﻿ﾠ￹-￻�\U000e0000-\U000e007f]")
KINDS = {
    "document": {"mode": "Gray", "role": "DOCUMENTS", "folder": "documents"},
    "photo": {"mode": "Color", "role": "PICTURES", "folder": "pictures"},
}
PHOTO_SUFFIX = {"jpeg": ".jpg", "png": ".png"}
FEEDER = re.compile(r"adf|feeder", re.I)


class Refused(Exception):
    pass


class Cancelled(Refused):
    pass


class TimedOut(Refused):
    pass


class FeederEmpty(Exception):
    pass


def cancelled(signum, frame):
    raise Cancelled("the scan was cancelled")


def scanimage(*args, seconds):
    try:
        return subprocess.run(["scanimage", *args], stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=seconds, env={**os.environ, "LC_ALL": "C"})
    except FileNotFoundError as exc:
        raise Refused("scanimage, the scanner program of SANE, is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise TimedOut("the scanner did not answer in time") from exc
    except OSError as exc:
        raise Refused("scanimage could not be run") from exc


def status(look=True):
    """The scanners SANE lists, then the ones added by address. With look false (network discovery off) SANE is not
    asked: it looks on the network by itself; the added ones alone."""
    found = listed() if look else []
    ids = {item["id"] for item in found}
    found += [item for item in added() if item["id"] not in ids]
    return {"scanners": found}


def host_of(device):
    """The address in an eSCL device's name (escl:http://192.0.2.40:8080), as a person reads it; none for another."""
    match = re.fullmatch(r"escl:(https?)://([^\s/]+?)(:[0-9]+)?/?", device)
    if not match:
        return ""
    # a port only where it is not the scheme's own: 192.0.2.40 as typed, never 192.0.2.40:80
    return match[2] + ("" if match[3] in (None, {"http": ":80", "https": ":443"}[match[1]]) else match[3])


def listed():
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
    # sane-airscan's eSCL and SANE's own eSCL backend both list a network scanner: the airscan one is kept; an eSCL
    # one airscan did not find over eSCL stays
    airscan = [item["name"].lower() for item in found if item["id"].startswith("airscan:e")]
    # the address a found scanner answers at (its page shows it): its own, else SANE's own eSCL entry's of the very same
    # name, and only where that name has one address
    hosts = {}
    for item in found:
        if host_of(item["id"]):
            hosts.setdefault(item["name"], set()).add(host_of(item["id"]))
    for item in found:
        named = hosts.get(item["name"], set())
        address = host_of(item["id"]) or (next(iter(named)) if len(named) == 1 else "")
        if address:
            item["address"] = address
    found = [item for item in found
             if not (item["id"].startswith("escl:") and any(n.startswith(item["name"].lower()) for n in airscan))]
    # one network scanner found by more than one way (airscan's eSCL and WSD, SANE's own eSCL) is one row: eSCL
    # first (a Debian VM, 2026-12-25, listed one test scanner three times); every scanner the best way finds stays,
    # as two of one name found the same way are two scanners
    def way(item):
        d = item["id"]
        return 0 if d.startswith("airscan:e") else 1 if d.startswith("escl:") else 2 if d.startswith("airscan:") else None
    best = {}
    for item in found:
        if way(item) is not None:
            key = item["name"].lower()
            best[key] = min(best.get(key, way(item)), way(item))
    found = [item for item in found if way(item) is None or best[item["name"].lower()] == way(item)]
    return found


def added_path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "spark-shell" / "scanners.json"


def added():
    """The scanners added by address, kept in the person's own config: never a system file."""
    try:
        kept = json.loads(added_path().read_text())
    except (OSError, ValueError):
        return []
    return [{"id": item["id"], "name": item["name"], "address": host_of(item["id"]), "kept": True} for item in kept if isinstance(kept, list)
            and isinstance(item, dict) and isinstance(item.get("id"), str) and re.fullmatch(r"escl:https?://[^\s/]+", item["id"])
            and isinstance(item.get("name"), str) and not UNSEEN.search(item["id"] + item["name"])]


def addresses(value):
    """A scanner's address as a person types it, a host or an IP address with an optional port, as the eSCL devices to
    try in turn: the port typed over http then https, else http on 80, https on 443, then http on 8080. Anything else
    (a URI, a path) is no scanner's address: None, and nothing is tried."""
    value = value.strip()
    host, port = value, ""
    match = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\](?::([0-9]{1,5}))?", value)
    if match:
        host, port = match[1], match[2] or ""
    elif value.count(":") == 1:
        host, port = value.split(":")
    try:
        ip = ipaddress.ip_address(host)
        host = "[%s]" % ip if ip.version == 6 else str(ip)
    except ValueError:
        if not re.fullmatch(r"(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,62}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,62}[A-Za-z0-9])?)*", host):
            return None
    if port and not (port.isdigit() and 0 < int(port) < 65536):
        return None
    # the port is always in the device name: without one SANE's escl refuses it ("Invalid argument", the VM machine,
    # Debian 13, 2026-12-25). https here does not prove which scanner answers: the backend checks no certificate (a
    # self-signed one was taken without a word), so nothing here says the connection is verified
    if port:
        return ["escl:http://%s:%s" % (host, port), "escl:https://%s:%s" % (host, port)]
    return ["escl:http://%s:80" % host, "escl:https://%s:443" % host, "escl:http://%s:8080" % host]


def add(value):
    """The scanner at an address: the first of its eSCL devices that answers, kept in the person's config. Its result
    says which: added, there (added before), or why not: address (no scanner's address), silent (none answered)."""
    devices = addresses(value)
    if devices is None:
        raise Refused("address")
    there = next((item for item in added() if item["id"] in devices), None)
    if there:
        return {"status": "there", "id": there["id"], "name": there["name"]}
    for device in devices:
        try:
            choices(device)
        except Refused:
            continue
        kept = added() + [{"id": device, "name": value.strip()}]
        path = added_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(kept))
        part.replace(path)
        return {"status": "added", "id": device, "name": value.strip()}
    raise Refused("silent")


def remove_added(device):
    """A scanner added by address taken out of the person's config: what is added here is removed here. One found on
    the network is not kept, so there is none to remove."""
    kept = added()
    there = next((item for item in kept if item["id"] == device), None)
    if there is None:
        raise Refused("that scanner is no longer found; look for scanners again")
    path = added_path()
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps([{"id": item["id"], "name": item["name"]} for item in kept if item["id"] != device]))
    part.replace(path)
    return {"receipt": tr("removed %s") % there["name"]}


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
    """The scanner's own words for its modes and sources, and the resolutions it takes, from scanimage --all-options."""
    result = scanimage("--device-name=" + device, "--all-options", seconds=FIND_SECONDS)
    if result.returncode:
        raise Refused("the scanner could not be opened; it may be off or busy")
    modes, dpi, sources = [], [], []
    for line in result.stdout.splitlines():
        match = re.match(r"\s+--mode ([^\[]+?)(?: \[.*\])?$", line)
        if match:
            modes = [m.strip() for m in match[1].split("|") if m.strip()]
        match = re.match(r"\s+--source ([^\[]+?)(?: \[.*\])?$", line)
        if match:
            sources = [s.strip() for s in match[1].split("|") if s.strip()]
        match = re.match(r"\s+--resolution ([0-9]+(?:\.[0-9]+)?)\.\.([0-9]+(?:\.[0-9]+)?)", line)
        if match:   # a range: 300 inside it
            dpi = [max(float(match[1]), min(float(match[2]), 300.0))]
            continue
        match = re.match(r"\s+--resolution ([0-9]+(?:\.[0-9]+)?(?:\|[0-9]+(?:\.[0-9]+)?)*)(?:dpi)?\b", line)
        if match:   # a list: the one nearest 300
            dpi = [float(v) for v in match[1].split("|")]
    return modes, dpi, sources


def pick_mode(modes, kind):
    """Gray for a document, color for a photo, in the scanner's own word for it; None where it names no mode."""
    want = "gray" if kind == "document" else "colo"
    exact = "Gray" if kind == "document" else "Color"
    if exact in modes:
        return exact
    return next((m for m in modes if want in m.lower()), None) if modes else None


def feeder_of(sources):
    """The source that feeds one side of each sheet, in the scanner's word; None where it has no feeder."""
    feeders = [s for s in sources if FEEDER.search(s)]
    return next((s for s in feeders if "duplex" not in s.lower()), feeders[0] if feeders else None)


def glass_of(sources):
    """The source that is no feeder, the glass: "" where the scanner names no source, None where every one feeds."""
    if not sources:
        return ""
    return next((s for s in sources if not FEEDER.search(s)), None)


def jpeg_frame(jpeg):
    """A whole JPEG's width, height and PDF color space (gray or RGB), from its frame header; else ValueError."""
    if jpeg[:2] != b"\xff\xd8" or jpeg[-2:] != b"\xff\xd9":
        raise ValueError("no whole JPEG")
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
            space = {1: b"/DeviceGray", 3: b"/DeviceRGB"}.get(comps)
            if width and height and space:
                return width, height, space
            break
        k += 2 + int.from_bytes(jpeg[k + 2:k + 4], "big")
    raise ValueError("the JPEG names no size or color")


def whole_png(data):
    """True when DATA is a PNG from its signature and header to its end chunk."""
    return data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and data[-8:-4] == b"IEND"


def pdf_of_pages(pages, dpi):
    """A PDF of the JPEGs as they are, one page each, at DPI, each in its own color space."""
    kids = b" ".join(b"%d 0 R" % (3 + 3 * n) for n in range(len(pages)))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages))]
    for n, jpeg in enumerate(pages):
        width, height, space = jpeg_frame(jpeg)
        w, h = width * 72 / dpi, height * 72 / dpi
        draw = b"q %.2f 0 0 %.2f 0 0 cm /Im0 Do Q" % (w, h)
        objects += [
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /XObject << /Im0 %d 0 R >> >>"
            b" /Contents %d 0 R >>" % (w, h, 4 + 3 * n, 5 + 3 * n),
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


def page_count(pdf):
    """The pages a PDF written here holds; 0 when it is not whole."""
    if not (pdf.startswith(b"%PDF-") and pdf.endswith(b"%%EOF\n")):
        return 0
    return len(re.findall(rb"/Type /Page\b(?!s)", pdf))


def known():
    """The scanners a scan may use: the list the rows showed (SCANNERS_KNOWN, kept five minutes), else asked anew.
    Only a listed one is opened: SANE's net backend would reach any host a device name named."""
    path = os.environ.get("SCANNERS_KNOWN")
    if path:
        try:
            at, _, listed = Path(path).read_text().partition("\n")
            if 0 <= time.time() - int(at) < 300:
                return json.loads(listed)["scanners"] + added()
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return status(look=os.environ.get("SCANNERS_LOOK") != "0")["scanners"]


def prepare(kind, device):
    """What a scan on DEVICE asks of it: a listed scanner alone, in the mode KIND needs, at the resolution nearest 300."""
    if not any(isinstance(item, dict) and item.get("id") == device for item in known()):
        raise Refused("that scanner is no longer found; look for scanners again")
    modes, dpi, sources = choices(device)
    mode = pick_mode(modes, kind)
    if modes and not mode:
        raise Refused("the scanner cannot scan in %s" % ("gray" if kind == "document" else "color"))
    return {"device": device, "mode": mode, "resolution": min(dpi, key=lambda v: abs(v - 300)) if dpi else None,
            "feeder": feeder_of(sources), "glass": glass_of(sources)}


def remove(*paths):
    for path in paths:
        try:
            path.unlink()
        except OSError:
            pass


def scan_page(setup, image_format, out, source, seconds):
    """One page to OUT, from SOURCE where it names one. scanimage writes OUT.part and renames it when whole."""
    args = ["--device-name=" + setup["device"]]
    if setup["mode"]:
        args += ["--mode", setup["mode"]]
    if setup["resolution"]:
        args += ["--resolution", "%g" % setup["resolution"]]
    if source:
        args += ["--source", source]
    try:
        result = scanimage(*args, "--format=" + image_format, "--output-file=" + str(out), seconds=max(1, seconds))
        if result.returncode or not out.is_file() or out.stat().st_size == 0:
            said = (result.stderr or "").lower()
            if "busy" in said:
                raise Refused("the scanner is busy; try again when it is done")
            raise Refused("the scanner did not finish the scan")
    except BaseException:
        remove(out, out.with_name(out.name + ".part"))
        raise


def checked_jpeg(page):
    try:
        jpeg_frame(page.read_bytes())
    except ValueError as exc:
        remove(page)
        raise Refused("the scanner's page could not be read") from exc


def page_name(number):
    return "page-%04d.jpg" % number


def drop_pages(folder, first):
    """Every page from FIRST on goes, and any page scanimage left half written."""
    for left in folder.glob("page-*"):
        number = left.name[len("page-"):len("page-0000")]
        if left.name.endswith(".part") or not number.isdigit() or int(number) >= first:
            remove(left)


def whole_pages(folder, first):
    """The whole pages from FIRST on, in order, up to the first one missing or cut; the pages after it go."""
    pages = []
    while whole_jpeg_file(folder / page_name(first + len(pages))):
        pages.append(folder / page_name(first + len(pages)))
    drop_pages(folder, first + len(pages))
    return pages


def whole_jpeg_file(path):
    try:
        return whole_jpeg(path.read_bytes())
    except OSError:
        return False


def feed(setup, folder, first, deadline):
    """Every sheet the feeder holds, in one scanimage run, as pages from FIRST on: (pages, stopped). A run that fails or
    meets the call's end keeps its whole pages and says it stopped; FeederEmpty when it scanned none for want of paper."""
    args = ["--device-name=" + setup["device"], "--source", setup["feeder"]]
    if setup["mode"]:
        args += ["--mode", setup["mode"]]
    if setup["resolution"]:
        args += ["--resolution", "%g" % setup["resolution"]]
    said, stopped = "", True
    try:
        result = scanimage(*args, "--format=jpeg", "--batch=" + str(folder / "page-%04d.jpg"), "--batch-start=%d" % first,
                           seconds=max(1, deadline - time.monotonic()))
        said, stopped = (result.stderr or "").lower(), bool(result.returncode)
    except TimedOut:
        pass
    pages = whole_pages(folder, first)
    if pages:
        return pages, stopped
    if "out of documents" in said or "no documents" in said:
        raise FeederEmpty()
    raise Refused("the scanner is busy; try again when it is done" if "busy" in said else "the scanner did not finish the scan")


def scan_pages(setup, folder, first, deadline):
    """A press's pages into FOLDER, numbered from FIRST: (pages, stopped). Every sheet the feeder holds, else one page
    from the glass; stopped when the feeder stopped before it was empty."""
    if setup["feeder"]:
        try:
            return feed(setup, folder, first, deadline)
        except FeederEmpty:
            if setup["glass"] is None:
                raise Refused("the feeder is empty") from None
    page = folder / page_name(first)
    scan_page(setup, "jpeg", page, setup["glass"], min(PAGE_SECONDS, deadline - time.monotonic()))
    checked_jpeg(page)
    return [page], False


def scans_folder(kind):
    spec = KINDS[kind]
    folder = user_dir(spec["role"], spec["folder"]) / "scans"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Refused("the folder %s could not be made" % folder) from exc
    return folder


def new_target(folder, suffix):
    """A name by the time that no file has: a second scan in the same second keeps the first."""
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    target = folder / (stamp + suffix)
    n = 2
    while target.exists():
        target = folder / ("%s-%d%s" % (stamp, n, suffix))
        n += 1
    return target


def shown(path):
    return str(path).replace(str(Path.home()), "~", 1)


def photo(device, image_format, deadline):
    setup = prepare("photo", device)
    target = new_target(scans_folder("photo"), PHOTO_SUFFIX[image_format])
    part = target.with_name("." + target.name + ".part")
    try:
        scan_page(setup, image_format, part, None, min(PAGE_SECONDS, deadline - time.monotonic()))
        data = part.read_bytes()
        if not (whole_png(data) if image_format == "png" else whole_jpeg(data)):
            raise Refused("the scanner's page could not be read")
        os.replace(part, target)
    finally:
        remove(part)
    return {"receipt": tr("scanned to %s") % shown(target), "path": str(target)}


def whole_jpeg(data):
    try:
        return bool(jpeg_frame(data))
    except ValueError:
        return False


# --- the batch: the document being scanned, its pages in a private folder of the login

def batch_folder():
    """The batch's folder, under the login's own runtime folder; None where there is none, and a document is one press."""
    run = os.environ.get("XDG_RUNTIME_DIR")
    return Path(run) / "spark-shell" / "scan" if run else None


def write_document(pages, target, dpi):
    """The pages as one PDF at TARGET: written under a hidden name, its pages counted back, then renamed."""
    part = target.with_name("." + target.name + ".part")
    try:
        try:
            part.write_bytes(pdf_of_pages([p.read_bytes() for p in pages], dpi))
        except (OSError, ValueError) as exc:
            raise Refused("the document could not be written") from exc
        if page_count(part.read_bytes()) != len(pages):
            raise Refused("the document could not be written whole")
        os.replace(part, target)
    finally:
        remove(part)
    return target.stat()


def mark_of(stat):
    return [stat.st_size, stat.st_mtime_ns]


def save_batch(folder, batch):
    (folder / "batch.json").write_text(json.dumps(batch))


def open_batch():
    """The batch whose document is as it was written; a batch whose document is gone or changed is dropped."""
    folder = batch_folder()
    if not folder:
        return None, None
    try:
        batch = json.loads((folder / "batch.json").read_text())
        if mark_of(Path(batch["path"]).stat()) == batch["mark"]:
            return folder, batch
    except (OSError, ValueError, KeyError, TypeError):
        pass
    shutil.rmtree(folder, ignore_errors=True)
    return None, None


def document(device, deadline):
    """A new document: its first press of pages to a PDF. The batch before it ends, its PDF whole already."""
    setup = prepare("document", device)
    target = new_target(scans_folder("document"), ".pdf")
    folder = batch_folder()
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
        folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.mkdir(mode=0o700)
    else:
        folder = Path(os.environ.get("TMPDIR") or "/tmp") / ("spark-shell-scan-" + secrets.token_hex(8))
        folder.mkdir(mode=0o700)
    try:
        pages, stopped = scan_pages(setup, folder, 1, deadline)
        stat = write_document(pages, target, setup["resolution"] or 300)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    if batch_folder():
        save_batch(folder, {"scanner": device, "path": str(target), "mark": mark_of(stat), "dpi": setup["resolution"] or 300,
                            "pages": [p.name for p in pages]})
    else:
        shutil.rmtree(folder, ignore_errors=True)
    words = "scanned to " if len(pages) == 1 else "scanned %d pages to " % len(pages)
    return {"receipt": words + shown(target) + stopped_words(stopped), "path": str(target), "pages": len(pages)}


def stopped_words(stopped):
    return tr("; the feeder stopped there: put the sheets left back and add a page") if stopped else ""


def add_pages(device, deadline):
    """The next press of pages, added to the batch's document; a page that fails or is cancelled adds nothing."""
    folder, batch = open_batch()
    if not batch:
        raise Refused("no document is being scanned; scan a document first")
    if batch["scanner"] != device:
        raise Refused("the document is being scanned on another scanner")
    setup = prepare("document", device)
    target = Path(batch["path"])
    first = len(batch["pages"]) + 1
    try:
        new, stopped = scan_pages(setup, folder, first, deadline)
        pages = [folder / name for name in batch["pages"]] + new
        stat = write_document(pages, target, batch["dpi"])
    except BaseException:
        drop_pages(folder, first)
        raise
    batch.update(pages=[p.name for p in pages], mark=mark_of(stat))
    save_batch(folder, batch)
    added = trn(len(new), "added %s page to %s", "added %s pages to %s") % shown(target)
    return {"receipt": tr("%s, %s in all") % (added, len(pages)) + stopped_words(stopped), "path": str(target), "pages": len(pages)}


def save():
    folder, batch = open_batch()
    if not batch:
        raise Refused("no document is being scanned")
    shutil.rmtree(folder, ignore_errors=True)
    count = len(batch["pages"])
    return {"receipt": tr("saved %s, %s") % (shown(batch["path"]), trn(count, "%s page", "%s pages")), "path": batch["path"]}


def trash(path):
    """PATH to the trash, as Files moves it; Refused when gio cannot."""
    try:
        done = subprocess.run(["gio", "trash", "--", str(path)], stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused("the document could not be moved to the trash") from exc
    if done.returncode:
        raise Refused("the document could not be moved to the trash")


def discard():
    folder, batch = open_batch()
    if not batch:
        raise Refused("no document is being scanned")
    trash(batch["path"])
    shutil.rmtree(folder, ignore_errors=True)
    return {"receipt": tr("moved %s to the trash") % shown(batch["path"])}


def batch_state():
    """The batch the rows show: its scanner and its pages so far; empty when none is open."""
    _, batch = open_batch()
    return {"scanner": batch["scanner"], "pages": len(batch["pages"])} if batch else {}


def act(args, deadline):
    if args == ["status"]:
        return status()
    if args == ["status", "added"]:
        return status(look=False)
    if len(args) == 2 and args[0] == "add":
        return add(args[1])
    if len(args) == 2 and args[0] == "remove":
        return remove_added(args[1])
    if args == ["batch"]:
        return batch_state()
    if args == ["save"]:
        return save()
    if args == ["discard"]:
        return discard()
    if len(args) == 2 and args[0] == "document":
        return document(args[1], deadline)
    if len(args) == 2 and args[0] == "page":
        return add_pages(args[1], deadline)
    if len(args) in (2, 3) and args[0] == "photo" and (args[2:] or ["jpeg"])[0] in PHOTO_SUFFIX:
        return photo(args[1], (args[2:] or ["jpeg"])[0], deadline)
    raise Refused("scanners take status, batch, save, discard, or document, page or photo and a scanner")


def main():
    deadline = time.monotonic() + CALL_SECONDS
    signal.signal(signal.SIGTERM, cancelled)   # a cancelled step: what this scan made goes, what was before stays
    try:
        print(json.dumps(act(sys.argv[1:], deadline)))
        return 0
    except KeyboardInterrupt:
        print("the scan was cancelled", file=sys.stderr)
        return 1
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
