#!/usr/bin/env python3
"""Printers through the configured CUPS service: its queues and jobs, the
printers its own backends find, adding and removing one, a test page and the
account's own printing preferences. CUPS's own authorization decides who may
change a queue; nothing here asks for a password or runs as root."""
import ipaddress
import json
import urllib.parse
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
from urllib.parse import parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
from spark_lang import tr  # noqa: E402


class Refused(Exception):
    pass


ADMIN = tr("needs an administrator")   # CUPS changes printers for its administrators alone: the page's fact (src/printers.sh)
SCHEMES = ("dnssd", "ipp", "ipps", "http", "https", "socket", "lpd", "usb")
IPP = ("ipp", "ipps", "http", "https")
TEST_PAGES = ("/usr/share/cups/data/default-testpage.pdf", "/usr/share/cups/data/testprint")
ADD_SECONDS = 90   # the limit on an add by address
IPP_SECONDS = 10   # one raw printer, in find or add
FOUND_FOR = 300   # seconds a list of found printers stands for the printers there
# a preference, its words and the CUPS options that hold it, the first one a queue has
SETTINGS = (("paper", tr("paper size"), ("PageSize",)),
            ("type", tr("paper type"), ("MediaType",)),
            ("source", tr("paper source"), ("InputSlot",)),
            ("sides", tr("two-sided"), ("Duplex",)),
            ("color", tr("color"), ("ColorModel",)),
            ("quality", tr("quality"), ("cupsPrintQuality",)))
WORDS = {
    "Duplex": {"None": tr("off"), "DuplexNoTumble": tr("long edge"), "DuplexTumble": tr("short edge")},
    "ColorModel": {"RGB": tr("color"), "Gray": tr("grayscale"), "Gray16": tr("grayscale, 16 bit"), "DeviceGray": tr("grayscale, device"),
                   "DeviceRGB": tr("color, device"), "AdobeRGB": tr("Adobe RGB"), "CMYK": tr("CMYK"), "KGray": tr("black only")},
    "cupsPrintQuality": {"Draft": tr("draft"), "Normal": tr("normal"), "High": tr("high")},
    "MediaType": {"Stationery": tr("plain"), "StationeryLightweight": tr("plain, light"), "StationeryHeavyweight": tr("plain, heavy"),
                  "PhotographicGlossy": tr("photo, glossy"), "PhotographicMatte": tr("photo, matte"), "Photographic": tr("photo")},
    "InputSlot": {"Auto": tr("automatic"), "Manual": tr("manual feed")},
}
ALERTS = {"media-empty": tr("out of paper"), "media-needed": tr("out of paper"), "media-jam": tr("paper jam"),
          "marker-supply-low": tr("ink low"), "marker-supply-empty": tr("out of ink"), "toner-low": tr("toner low"),
          "toner-empty": tr("out of toner"), "cover-open": tr("cover open"), "door-open": tr("door open"),
          "offline": tr("offline"), "paused": "", "none": "", "other": ""}


def native(program, *args, seconds=5):
    # CUPS's administrative tools live in sbin, which an account's PATH may leave out (Debian)
    path = shutil.which(program, path=os.environ.get("PATH", "") + os.pathsep + "/usr/sbin" + os.pathsep + "/sbin")
    if not path:
        raise Refused(tr("the native CUPS tools are not installed"))
    # an empty LPDEST or PRINTER still counts to CUPS, as a printer with no name
    env = {key: value for key, value in os.environ.items() if value or key not in ("LPDEST", "PRINTER")}
    try:
        # a session of its own: with no terminal, CUPS cannot stop to ask a password on one
        result = subprocess.run([path, *args], stdin=subprocess.DEVNULL, text=True, capture_output=True,
                                timeout=seconds, env={**env, "LC_ALL": "C"}, start_new_session=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(tr("the native print service did not answer")) from exc
    if result.returncode:
        said = (result.stdout + result.stderr).lower()
        if program == "lpstat" and "operation not supported" in said:
            raise Refused(tr("CUPS unsupported: use OS printer settings"))
        if program == "lpstat" and "scheduler is not running" in said:
            raise Refused(tr("CUPS unavailable: start or reconnect to CUPS"))
        if program == "lpstat" and any(phrase in said for phrase in ("no destinations added", "no system default destination")):
            return ""
        if any(phrase in said for phrase in ("forbidden", "not authorized", "unauthorized", "not-authorized")):
            raise Refused(ADMIN)
        raise Refused(tr("the native print service refused the request; check its service and permissions"))
    return result.stdout


def queue_name(value):
    return bool(re.fullmatch(r"[^\s/#\x00-\x1f\x7f-][^\s/#\x00-\x1f\x7f]{0,126}", value))


def clean(text):
    return re.sub(r"[\x00-\x1f\x7f]", "", text).strip()


def alert_words(keywords):
    said = []
    for keyword in keywords:
        word = ALERTS.get(re.sub(r"-(warning|error|report)$", "", keyword))
        if word is None:
            word = re.sub(r"-(warning|error|report)$", "", keyword).replace("-", " ")
        if word and word not in said:
            said.append(word)
    return said


def attributes(queue):
    """A queue's model and supply levels from CUPS; none where it cannot say."""
    try:
        line = native("lpoptions", "-p", queue).strip()
        pairs = dict(word.partition("=")[::2] for word in shlex.split(line))
    except (Refused, ValueError):
        return {"model": "", "levels": []}
    names = [clean(name) for name in pairs.get("marker-names", "").split(",") if name]
    levels = []
    for name, level in zip(names, pairs.get("marker-levels", "").split(",")):
        try:
            number = int(level)
        except ValueError:
            continue
        levels.append({"name": name, "level": number if 0 <= number <= 100 else None})
    return {"model": clean(pairs.get("printer-make-and-model", "")), "levels": levels}


def status():
    queues, current = [], None
    for line in native("lpstat", "-l", "-p").splitlines():
        top = re.match(r"printer (\S+) (.*)", line)
        if top:
            current = None
            if queue_name(top[1]):
                words = top[2]
                current = {"name": top[1], "enabled": not words.startswith("disabled"),
                           "state": "paused" if words.startswith("disabled") else "printing" if words.startswith("now printing") else "idle",
                           "description": "", "location": "", "alerts": [], "fault": False}
                queues.append(current)
            continue
        field = re.match(r"\t(Description|Location|Alerts):(.*)", line)
        if current is not None and field:
            if field[1] == "Alerts":
                current["alerts"] = alert_words(field[2].split())
                # an error stops printing; a warning such as low ink does not
                current["fault"] = any(word.endswith("-error") or word.startswith(("media-empty", "media-jam", "offline"))
                                       for word in field[2].split())
            else:
                current[field[1].lower()] = clean(field[2])
    for queue in queues:
        queue.update(attributes(queue["name"]))
    try:
        devices = {name: uri for uri, name in queue_uris().items()}
    except Refused:
        devices = {}
    for queue in queues:   # where it prints, as a person reads it: its page's address fact (none for usb)
        queue["address"] = shown_address(devices.get(queue["name"], ""))
    default = native("lpstat", "-d").strip().partition(": ")[2]
    jobs = []
    # No document names, device URIs or jobs owned by another person.
    for line in native("lpstat", "-W", "not-completed", "-u").splitlines():
        words = line.split()
        if words and re.fullmatch(r".+-[0-9]+", words[0]):
            queue, _, number = words[0].rpartition("-")
            if any(item["name"] == queue for item in queues):
                jobs.append({"id": words[0], "queue": queue, "number": number})
    return {"queues": queues, "default": default, "jobs": jobs}


def shown_address(uri):
    """A device URI's address: the host and port of a network one, the decoded service address of one found by name,
    none for USB or anything else. Words from the network are cleaned as any foreign text is."""
    match = re.match(r"(ipps?|https?|socket|lpd|dnssd)://([^/?#]*)", uri)
    if not match:
        return ""
    return clean(urllib.parse.unquote(match[2]))[:120]   # one found by name keeps its ._ipp._tcp.local: the address CUPS uses


def queue_uris():
    uris = {}
    for line in native("lpstat", "-v").splitlines():
        match = re.match(r"device for (\S+): (\S+)$", line)
        if match:
            uris[match[2]] = match[1]
    return uris


def uri_ok(uri):
    # no account or password in an address: it would show in CUPS's lists and logs
    return bool(re.fullmatch(r"(%s)://[^\s@\x00-\x1f\x7f]{1,1000}" % "|".join(SCHEMES), uri))


def rank(uri):
    """Which of one printer's ways in to show: IPP found on the network first, then IPP, USB, then a raw port."""
    scheme = uri.split(":", 1)[0]
    if scheme == "dnssd":
        return 0 if re.search(r"\._ipps?\._tcp", uri) else 3
    return {"ipp": 1, "ipps": 1, "http": 1, "https": 1, "usb": 2}.get(scheme, 3)


def numeric_host(uri):
    """The host of a URI where it is an IP address, its port kept where it names one; else empty."""
    match = re.match(r"[a-z]+://(?:\[([0-9A-Fa-f:.]+)\]|([0-9.]+))(:[0-9]+)?(?:[/?#]|$)", uri)
    if not match:
        return ""
    try:
        host = ipaddress.ip_address(match[1] or match[2])
    except ValueError:
        return ""
    return ("[%s]" % host if host.version == 6 and match[3] else str(host)) + (match[3] or "")


def proof(uri, device_id):
    """What proves which device an entry is, wherever it was found: a UUID or a serial in its address or its IEEE 1284
    device ID. A model proves none."""
    # the query alone: an address from the network may hold a bracket no URL parser takes, and one odd entry must
    # not end the list
    query = parse_qs(uri.partition("?")[2])
    keys = {"uuid:" + v.lower() for v in query.get("uuid", []) if v}
    keys |= {"serial:" + v.lower() for v in query.get("serial", []) if v}
    match = re.search(r"(?:^|;)\s*(?:SN|SERN|SERIALNUMBER):([^;]+)", device_id, re.I)
    if match and match[1].strip():
        keys.add("serial:" + match[1].strip().lower())
    return keys


def discover(check_raw=False):
    """The printers CUPS's backends find, on the network and on USB: one row a printer."""
    devices, current = [], None
    for line in native("lpinfo", "-l", "-v", "--timeout", "5", seconds=40).splitlines():
        match = re.match(r"Device: uri = (.*)", line)
        if match:
            current = {"uri": match[1].strip()}
            devices.append(current)
            continue
        match = re.match(r"\s+(class|info|make-and-model|device-id) = (.*)", line)
        if current is not None and match:
            current[match[1]] = clean(match[2])
    added = queue_uris()
    models = {queue["model"].lower(): queue["name"] for queue in status()["queues"] if queue["model"]}
    groups = []   # [what joins entries, entries]: one printer each
    for device in devices:
        uri = device["uri"]
        if not uri_ok(uri):
            continue
        model = device.get("make-and-model", "")
        model = "" if model.lower() == "unknown" else model
        name = re.sub(r" \(driverless\)$", "", device.get("info", "")) or model
        if not name:
            continue
        # one printer found by more than one way on the network (dnssd's IPP and its raw port, the driverless backend,
        # SNMP) is one row: those entries that share a model or a name are one printer (a Debian VM, 2026-12-25, listed
        # one twice). A USB printer joins one only by a serial or UUID both give: a model cannot tell one printer on
        # USB and the network from two of one model, and a row too many beats a printer nobody can pick
        keys = proof(uri, device.get("device-id", ""))
        if not uri.startswith("usb:"):
            keys |= {"net:" + name.lower(), "net:" + model.lower()} - {"net:"}
        joined = [group for group in groups if keys & group[0]]
        group = [keys.union(*(g[0] for g in joined)), [entry for g in joined for entry in g[1]]]
        groups = [g for g in groups if all(g is not j for j in joined)] + [group]
        group[1].append({"uri": uri, "name": name, "model": model,
                         "kind": "usb" if uri.startswith("usb:") else "network",
                         "driverless": rank(uri) <= 1, "rank": rank(uri),
                         "added": added.get(uri, ""), "like": models.get(model.lower(), "") if model else ""})
    seen = {i: g[1] for i, g in enumerate(groups)}
    printers, uris = [], set()
    drivers = deadline = None
    for group in seen.values():
        best = min(item["rank"] for item in group)
        for item in group:
            if item["rank"] == best and item["uri"] not in uris:
                uris.add(item["uri"])
                del item["rank"]
                if check_raw and not item["added"] and item["uri"].startswith("socket://"):
                    if deadline is None:
                        try:
                            drivers = installed_drivers()
                        except Refused:
                            pass   # without the list, leave every raw entry as found
                        deadline = time.monotonic() + 30   # shared by all IPP checks in this find
                    left = deadline - time.monotonic()
                    if left > 0 and drivers is not None and not drivers_for(item["model"] or item["name"], drivers):
                        ipp = raw_ipp(item["uri"], min(IPP_SECONDS, left))
                        if ipp:
                            if ipp in uris:
                                continue
                            uris.add(ipp)
                            item.update(uri=ipp, driverless=True, added=added.get(ipp, ""))
                        else:
                            item["needs_driver"] = True
                # where the printer answers, numeric, from its own address alone: the add question says it, never a
                # service's ._ipp._tcp.local name (the designer, 2026-12-25), nor another entry's of the same name
                at = numeric_host(item["uri"])
                printers.append(dict(item, at=at) if at else item)
    printers.sort(key=lambda item: (bool(item["added"]), item["name"].lower()))
    return {"printers": printers}


def found(look=True):
    """The list the rows showed (PRINTERS_FOUND, kept five minutes), else looked for anew; none when told not to look."""
    path = os.environ.get("PRINTERS_FOUND")
    if path:
        try:
            at, _, listed = Path(path).read_text().partition("\n")
            if 0 <= time.time() - int(at) < FOUND_FOR:
                return json.loads(listed)["printers"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return discover()["printers"] if look else []


def address(value):
    """A printer's address as a person types it: a URI, or a host that prints over IPP."""
    if uri_ok(value):
        return value
    try:
        ip = ipaddress.ip_address(value)
        return "ipp://%s/ipp/print" % (("[%s]" % ip) if ip.version == 6 else ip)
    except ValueError:
        pass
    if re.fullmatch(r"(?=.{1,253}(:|$))[A-Za-z0-9]([A-Za-z0-9-]{0,62}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,62}[A-Za-z0-9])?)*(:[0-9]{1,5})?", value):
        return "ipp://%s/ipp/print" % value
    raise Refused(tr("address: an ip address such as 192.0.2.20, or a uri"))


def raw_ipp(uri, seconds=IPP_SECONDS):
    """Ask this raw entry alone for IPP printer attributes. Never reuse the raw port, path or query."""
    match = re.fullmatch(r"socket://(?:\[([0-9A-Fa-f:.]+)\]|([A-Za-z0-9.-]+))(?::[0-9]{1,5})?(?:[/?#].*)?", uri)
    if not match:
        return ""
    try:
        ipp = address(str(ipaddress.IPv6Address(match[1])) if match[1] else match[2])
    except (ValueError, Refused):
        return ""
    host = urllib.parse.urlsplit(ipp).netloc

    # IPP Get-Printer-Attributes, request 1. Only the printer name is needed. No print job or queue.
    def attribute(tag, key, value):
        return bytes([tag]) + len(key).to_bytes(2, "big") + key + len(value).to_bytes(2, "big") + value

    request = (b"\x02\x00\x00\x0b\x00\x00\x00\x01\x01"
               + attribute(0x47, b"attributes-charset", b"utf-8")
               + attribute(0x48, b"attributes-natural-language", b"en")
               + attribute(0x45, b"printer-uri", ipp.encode("ascii"))
               + attribute(0x44, b"requested-attributes", b"printer-name") + b"\x03")
    # No curl config, proxy, globbing or redirects. A redirect is not an answer from this printer.
    try:
        result = subprocess.run(["curl", "--disable", "--silent", "--globoff", "--noproxy", "*", "--proto", "=http",
                                 "--connect-timeout", "3", "--max-time", str(IPP_SECONDS),
                                 "--max-redirs", "0", "--max-filesize", "65536", "--header", "Content-Type: application/ipp",
                                 "--data-binary", "@-", "--write-out", "\n%{http_code} %{content_type}",
                                 "http://%s:631/ipp/print" % host],
                                input=request, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=seconds)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    reply, _, status = result.stdout.rpartition(b"\n")
    if result.returncode or status.partition(b";")[0].lower() != b"200 application/ipp":
        return ""
    # Successful IPP status, the same request ID, and the requested printer attribute.
    if (reply[:1] not in (b"\x01", b"\x02") or reply[2:3] != b"\x00" or reply[4:9] != request[4:9]
            or b"\x00\x0cprinter-name" not in reply[9:] or not reply.endswith(b"\x03")):
        return ""
    return ipp


def installed_drivers():
    drivers = []
    for line in native("lpinfo", "-m", seconds=30).splitlines():
        ppd, _, words = line.partition(" ")
        if ppd:
            drivers.append((ppd, words))
    return drivers


def drivers_for(model, drivers=None):
    """The installed drivers made for this model: every word of its name in theirs."""
    want = [word for word in re.findall(r"[a-z0-9]+", model.lower()) if word not in ("series", "printer")]
    if not want:
        return []
    matched = []
    if drivers is None:
        drivers = installed_drivers()
    for ppd, words in drivers:
        if ppd == "everywhere" or ppd.startswith("driverless:") or "ipp everywhere" in words.lower():
            continue
        have = set(re.findall(r"[a-z0-9]+", words.lower()))
        if all(word in have for word in want):
            matched.append((("recommended" not in words.lower()), ppd))
    return [ppd for _, ppd in sorted(matched)]


def name_for(text, taken):
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_-")[:40] or "printer"
    name, n = base, 2
    while name.lower() in taken:
        name, n = "%s_%d" % (base, n), n + 1
    return name


def add(value, name="", driver=""):
    uri = address(value)
    scheme = uri.split(":", 1)[0]
    # an IPP address prints driverless whether it was found or typed: it waits for no look around
    listed = next((item for item in found(look=scheme not in IPP) if item["uri"] == uri), None)
    configured = queue_uris()
    if uri in configured:
        raise Refused(tr("that printer is added already, as %s") % configured[uri])
    if driver:
        if driver not in {ppd for ppd, _ in installed_drivers()}:
            raise Refused(tr("that driver is not installed here"))
        model = driver
    elif (listed and listed["driverless"]) or (listed is None and scheme in IPP):
        model = "everywhere"
    elif listed:
        matched = drivers_for(listed["model"] or listed["name"])
        if matched:
            model = matched[0]
        else:
            # A direct add or a list kept before the check. Use the same CUPS path as add by address.
            uri = "" if listed.get("needs_driver") else raw_ipp(uri)
            if not uri:
                raise Refused(tr("needs a driver"))
            if uri in configured:
                raise Refused(tr("that printer is added already, as %s") % configured[uri])
            model = "everywhere"
    else:
        raise Refused(tr("a printer at a socket, lpd or USB address needs its driver: look for printers and pick it from the list"))
    queues = {queue["name"].lower() for queue in status()["queues"]}
    if name:
        if not queue_name(name):
            raise Refused(tr("a printer's name is up to 127 letters, digits, - or _, with no space, slash or #"))
        if name.lower() in queues:
            raise Refused(tr("a printer named %s is there already") % name)
    else:
        name = name_for(listed["name"] if listed else re.sub(r"^[a-z]+://\[?([^]/:]+).*", r"\1", uri), queues)
    first = not queues   # the first printer added is the default
    # -E after -p enables the queue; it is never shared on the network
    args = ["-p", name, "-E", "-v", uri, "-m", model, "-o", "printer-is-shared=false"]
    if listed:
        args += ["-D", listed["name"]]
    made = name.lower() not in queues   # checked above: a queue there before this call is never this add's to remove

    def failed(reason):
        """A failed add leaves no queue it made: lpadmin -x on the name only this call took. Its reason said once,
        and a removal that fails said after it."""
        if not made:
            return Refused(reason)
        try:
            there = any(queue["name"] == name for queue in status()["queues"])
        except Refused:
            there = None   # the queues could not be read: try the removal, but never say a queue was made
        if there is False:
            return Refused(reason)
        try:
            native("lpadmin", "-x", name, seconds=30)
        except Refused as exc:
            if there:
                return Refused("%s; %s" % (reason, tr("the queue %s it made could not be removed: %s") % (name, exc)))
        return Refused(reason)
    try:
        native("lpadmin", *args, seconds=ADD_SECONDS)
    except Refused as exc:
        if str(exc) == ADMIN or model != "everywhere":
            raise failed(str(exc)) from exc
        raise failed(tr("the printer did not answer as a driverless printer; check that it is on, or add it from the list")) from exc
    try:
        listed_now = any(queue["name"] == name for queue in status()["queues"])
    except Refused as exc:
        raise failed(str(exc)) from exc
    if not listed_now:
        raise failed(tr("CUPS did not list the new printer, so the add is not confirmed"))
    # one name everywhere a person sees it: the list's, else the name the printer gives, else the address as typed. The
    # queue's own name (192_0_2_20) is CUPS's and never shown where one of those stands
    shown = listed["name"] if listed else ""
    if not listed:
        shown = attributes(name)["model"] or str(value).strip()
        try:
            native("lpadmin", "-p", name, "-D", shown, seconds=30)
        except Refused:
            shown = name
    if first:
        try:
            native("lpadmin", "-d", name, seconds=30)
        except Refused:
            pass
    return {"receipt": tr("added %s") % shown, "name": name}


def queue_of(target, current=None):
    current = current or status()
    queue = next((item for item in current["queues"] if item["name"] == target), None)
    if not queue:
        raise Refused(tr("that printer is not in the configured native queues"))
    return queue


def remove(target):
    queue_of(target)
    native("lpadmin", "-x", target, seconds=30)
    after = status()
    if any(item["name"] == target for item in after["queues"]):
        raise Refused(tr("CUPS still lists that printer; the removal is not confirmed"))
    if len(after["queues"]) == 1 and not after["default"]:   # one printer left: it is the default
        try:
            native("lpadmin", "-d", after["queues"][0]["name"], seconds=30)
        except Refused:
            pass
    return {"receipt": tr("removed %s") % target}


def test_page(target):
    queue = queue_of(target)
    page = next((path for path in (os.environ.get("SPARK_SHELL_TEST_PAGE", ""),) + TEST_PAGES if path and os.path.isfile(path)), None)
    if not page:
        raise Refused(tr("this CUPS has no test page to print"))
    out = native("lp", "-d", target, "-t", "test page", page, seconds=20)
    match = re.search(r"request id is (\S+)", out)
    if not match:
        raise Refused(tr("CUPS gave the test page no job number, so it is not confirmed"))
    if not queue["enabled"]:
        return {"receipt": tr("test page sent to paused %s as job %s, it waits") % (target, match[1])}
    return {"receipt": tr("test page sent to %s as job %s") % (target, match[1])}


def shown(key, value):
    if value in WORDS.get(key, {}):
        return WORDS[key][value]
    if key == "PageSize":
        return re.sub(r"^Env(?=[A-Z0-9])", "envelope ", value)
    value = re.sub(r"^[Cc]om\.[a-z]+(?=[A-Z])", "", value)
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", value).lower()


def options(target):
    """The account's printing preferences for one queue: those its driver offers, each with its choices."""
    queue_of(target)
    offered = {}
    for line in native("lpoptions", "-p", target, "-l").splitlines():
        match = re.match(r"([^/:\s]+)(?:/[^:]*)?:\s*(.*)", line)
        if not match:
            continue
        values, now = [], ""
        for word in match[2].split():
            if word.startswith("*"):
                word = now = word[1:]
            if word and not word.startswith("Custom.") and re.fullmatch(r"[A-Za-z0-9_.+-]{1,64}", word):
                values.append(word)
        offered[match[1]] = (values, now)
    settings = []
    for setting, label, keys in SETTINGS:
        key = next((key for key in keys if key in offered), None)
        if key and offered[key][0]:
            values, now = offered[key]
            # the dialog takes a name of 32 bytes at most and drops a setting with a longer one: such a name is left out
            kept = [{"sent": value, "shown": shown(key, value)} for value in values]
            kept = [item for item in kept if len(item["sent"]) <= 32 and len(item["shown"].encode()) <= 32]
            if kept:
                settings.append({"setting": setting, "label": label, "key": key, "now": now, "values": kept})
    return {"name": target, "settings": settings}


def option(target, setting, value):
    entry = next((item for item in options(target)["settings"] if item["setting"] == setting), None)
    if not entry:
        raise Refused(tr("%s offers no %s setting") % (target, setting))
    choice = next((item for item in entry["values"] if item["sent"] == value), None)
    if not choice:
        raise Refused(tr("%s offers no %s %s") % (target, entry["label"], value))
    said = tr("%s: %s %s") % (target, entry["label"], choice["shown"])
    if entry["now"] == value:
        return {"receipt": tr("%s already") % said}
    native("lpoptions", "-p", target, "-o", "%s=%s" % (entry["key"], value))
    after = next((item for item in options(target)["settings"] if item["setting"] == setting), None)
    if not after or after["now"] != value:
        raise Refused(tr("CUPS did not keep the new %s") % entry["label"])
    return {"receipt": said}


def act(action, target, extras=None):
    extras = extras or {}
    if action == "add":
        return add(target, extras.get("name", ""), extras.get("driver", ""))
    if action == "option":
        return option(target, extras.get("setting", ""), extras.get("value", ""))
    current = status()
    if action == "cancel":
        job = next((item for item in current["jobs"] if item["id"] == target), None)
        if not job:
            raise Refused(tr("that job is no longer in your native print queue"))
        native("cancel", job["number"])
        if any(item["id"] == target for item in status()["jobs"]):
            raise Refused(tr("the print service still lists that job; cancellation is not confirmed"))
        return {"receipt": tr("cancelled print job %s") % target}
    queue = queue_of(target, current)
    if action == "remove":
        return remove(target)
    if action == "test":
        return test_page(target)
    if action == "default":
        if os.environ.get("LPDEST") or os.environ.get("PRINTER"):
            raise Refused(tr("a printer environment override is active; change it before choosing a default"))
        if current["default"] == target:
            return {"receipt": tr("%s is already the default printer") % target}
        native("lpoptions", "-d", target)
        if status()["default"] != target:
            raise Refused(tr("the native service did not report the chosen default printer"))
        return {"receipt": tr("default printer is %s") % target}
    if action in ("pause", "resume"):
        enabled = action == "resume"
        if queue["enabled"] == enabled:
            return {"receipt": (tr("%s is already enabled") if enabled else tr("%s is already paused")) % target}
        native("cupsenable" if enabled else "cupsdisable", target)
        after = next((item for item in status()["queues"] if item["name"] == target), None)
        if not after or after["enabled"] != enabled:
            raise Refused(tr("the native service did not confirm the printer state"))
        return {"receipt": (tr("enabled %s") if enabled else tr("paused %s")) % target}
    raise Refused(tr("printers take add, remove, test, option, default, pause, resume or cancel"))


def main():
    args = sys.argv[1:]
    try:
        if args == ["status"]:
            result = status()
        elif args in (["find"], ["look"]):
            result = discover(check_raw=args == ["look"])
        elif len(args) == 2 and args[0] == "options":
            result = options(args[1])
        elif len(args) == 2:
            # the panel's step: its target, then KEY=VALUE extras, one word each
            target, *rest = args[1].split(" ")
            extras = {}
            for word in rest:
                key, sep, value = word.partition("=")
                if not sep or key not in ("name", "driver", "setting", "value") or key in extras:
                    raise Refused(tr("printers take a printer, a job or an address, then name=, driver=, setting= or value="))
                extras[key] = value
            result = act(args[0], target, extras)
        else:
            raise Refused(tr("printers take status, find, options NAME, or an action and its target"))
        print(json.dumps(result))
        return 0
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
