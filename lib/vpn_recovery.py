"""Bounded public discovery of private VPN recovery receipts, without writes."""
import os
import heapq
import re
import stat

from vpn import Refused, load as configuration, receipts
from vpn_connections import load as connection
import vpn_creation


def discover(native, folder=None, after=""):
    if not isinstance(after, str) or after and not re.fullmatch(r"[0-9a-f]{32}", after):
        raise Refused("choose a valid VPN recovery page")
    folder = receipts() if folder is None else folder
    rows, invalid = [], False
    try:
        info = folder.lstat()
    except FileNotFoundError:
        return {"rows": [], "complete": True, "unreadable": False, "next": None}
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise Refused("private VPN recovery history is unavailable", "unconfirmed")
    profiles = {row["path"]: row for row in native.snapshot()}
    with os.scandir(folder) as entries:
        def names():
            for entry in entries:
                native.check()  # Cancellation/deadline also bound directory scans.
                if re.fullmatch(r"[0-9a-f]{32}\.json", entry.name) and entry.name[:-5] > after:
                    yield entry.name[:-5]
        # A page holds at most 128 files and 129 names in memory. Native checks
        # and receipt reads are bounded per page. Lexical continuation survives
        # directory iteration order and removals; refresh starts a new scan.
        page = heapq.nsmallest(129, names())
        next_page = page[127] if len(page) > 128 else None
        for token in page[:128]:
            native.check()
            try:
                record = configuration(folder, "vpn-recovery:" + token)
                token = "vpn-recovery:" + token
                available = native.recovery_available
            except Refused:
                try:
                    record = connection(folder, "vpn-connection:" + token)
                    token = "vpn-connection:" + token
                    available = native.connection_recovery_available
                except Refused:
                    try:
                        record = vpn_creation.load(folder, "vpn-created:" + token)
                        token = "vpn-created:" + token
                        available = lambda value: vpn_creation.available(native, value)
                    except Refused:
                        invalid = True
                        continue
            target = record["target"]
            if target is None:
                # Creation intent cannot attribute an object after a lost reply.
                # Offer status only; removal requires a fresh native selection.
                if record["dispatching"] and record["bus"] == native.bus_id and record["owner"] == native.owner:
                    rows.append({"id": token, "name": "unconfirmed VPN creation", "uuid": record["uuid"],
                                 "action": "create", "phase": record["phase"], "available": False})
                continue
            # Completed receipts and former native incarnations are history,
            # never current choices. Failed readback never proves completion.
            profile = profiles.get(target["path"])
            if (token.startswith("vpn-created:") and profile is None and
                record["phase"] != "removed" and record["dispatching"] and
                target["bus"] == native.bus_id and target["owner"] == native.owner):
                # The final removal receipt may have been interrupted after
                # Delete. Offer a no-write verification of the original path;
                # recover() never follows its UUID to a replacement profile.
                rows.append({"id": token, "name": "created VPN profile", "uuid": record["uuid"],
                             "action": "create", "phase": record["phase"], "available": True})
                continue
            if (record["phase"] in ("restored", "recovered", "removed") or not record["dispatching"] or
                target["bus"] != native.bus_id or target["owner"] != native.owner or profile is None or
                profile["uuid"] != target["uuid"] or profile["type"] != target["type"]):
                continue
            now = list(native.observer.version(target["path"]))
            if now[0] == target["lifetime"][0] and now != target["lifetime"]:
                continue
            try:
                eligible = available(record)
            except Refused:
                eligible = False
            # the family a change of addresses, routes or dns was made to, for the page to say which change it undoes
            value = record.get("value")
            family = value.get("family") if isinstance(value, dict) and value.get("family") in (4, 6) else None
            rows.append({"id": token, "name": profile["name"], "uuid": profile["uuid"],
                         "action": record["action"], "phase": record["phase"], "available": eligible, "family": family})
    native.check()
    return {"rows": sorted(rows, key=lambda row: row["id"]), "complete": not (next_page or invalid),
            "unreadable": invalid, "next": next_page}
