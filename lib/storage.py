#!/usr/bin/env python3
"""Inspect native block devices and verify bounded UDisks operations.

Labels are presentation only. A selection binds the kernel disk incarnation,
partition and filesystem identity; a reused device path is a new selection.
No secret or native diagnostic is included in an operation receipt. An
encrypted volume's passphrase comes on stdin and goes to UDisks alone.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
from spark_lang import tr  # noqa: E402

ENCRYPTED = "crypto_LUKS"
LVM = "LVM2_member"   # a volume group's member: its volumes are mounted, never the member itself
WRONG_KEY = re.compile(r"operation not permitted|passphrase|no key available", re.I)   # cryptsetup's words for a key that opens no slot


class Refused(Exception):
    def __init__(self, message, status="failed"):
        super().__init__(tr(message))
        self.status = status


def native(*args):
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=20, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused("the native storage service did not answer", "unconfirmed") from exc
    if result.returncode:
        raise Refused("the native storage service refused the request; check permissions and open files")
    return result.stdout


def incarnation(device):
    """diskseq changes when a kernel disk name/major/minor is reused."""
    try:
        name = Path(device).name
        sequence = (Path(os.environ.get("SPARK_SHELL_SYS", "/sys")) / "class/block" / name / "diskseq").read_text().strip()
        boot = (Path(os.environ.get("SPARK_SHELL_PROC", "/proc")) / "sys/kernel/random/boot_id").read_text().strip()
        if not sequence.isdecimal() or not re.fullmatch(r"[0-9a-f-]{36}", boot):
            raise ValueError()
        return boot + ":" + sequence
    except (OSError, ValueError):
        return ""  # inspectable, but no safe mutation on an unidentifiable disk


def identity(kind, values):
    return kind + ":" + hashlib.sha256(json.dumps(values, sort_keys=True,
                                                  separators=(",", ":")).encode()).hexdigest()


def snapshot():
    try:
        data = json.loads(native("lsblk", "--json", "--bytes", "--paths", "--output",
            "NAME,PATH,TYPE,RM,HOTPLUG,SIZE,START,MODEL,VENDOR,LABEL,FSTYPE,MOUNTPOINTS,UUID,PARTUUID,MAJ:MIN,SERIAL,WWN"))
        devices = data["blockdevices"]
        if not isinstance(devices, list):
            raise ValueError()
        result = []
        def visit(node, disk=None, parent=None):
            path = node["path"]
            if not isinstance(path, str) or not re.fullmatch(r"/dev/[A-Za-z0-9_./+-]+", path):
                raise ValueError()
            if node["type"] == "disk":
                disk = node
                disk["incarnation"] = incarnation(path)
            if disk is None:
                return
            if node["type"] == "part" and (not str(node.get("start", "")).isdecimal()):
                raise ValueError()
            disk_fields = [disk.get(key) for key in
                           ("path", "maj:min", "serial", "wwn", "size", "incarnation")]
            drive = identity("drive", disk_fields)
            kind = "drive" if node is disk else "fs"
            target = drive if kind == "drive" else identity("fs", [drive, *[
                node.get(key) for key in ("path", "maj:min", "uuid", "partuuid", "fstype", "size", "start")]])
            mounts = node.get("mountpoints") or []
            if not isinstance(mounts, list) or any(m is not None and not isinstance(m, str) for m in mounts):
                raise ValueError()
            label = node.get("label") or " ".join(str(node.get(k) or "").strip() for k in ("vendor", "model")).strip() or Path(path).name
            row = dict(id=target, drive=drive, parent=parent, kind=kind,
                path=path, label=label, size=int(node.get("size") or 0), uuid=node.get("uuid") or "",
                filesystem=node.get("fstype") or "", mounts=[m for m in mounts if m],
                removable=any(disk.get(k) in (True, 1, "1") for k in ("rm", "hotplug")),
                identifiable=bool(disk["incarnation"]))
            if kind == "drive":
                result.append({**row, "filesystem": "", "mounts": []})
                if row["filesystem"]:
                    whole = identity("fs", [drive, *[node.get(key) for key in
                        ("path", "maj:min", "uuid", "partuuid", "fstype", "size", "start")]])
                    result.append({**row, "kind": "fs", "parent": drive, "id": whole})
                    if row["filesystem"] == ENCRYPTED:
                        target = whole   # what it holds once unlocked is the volume's, not the drive's
            else:
                result.append(row)
            for child in node.get("children") or []:
                visit(child, disk, target)
        for device in devices:
            visit(device)
        if len({r["id"] for r in result}) != len(result):
            raise ValueError()
        return result
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise Refused("native storage discovery was incomplete; refresh the devices", "unconfirmed") from exc


def selected(rows, target):
    matches = [r for r in rows if r["id"] == target]
    if len(matches) != 1:
        raise Refused("the selected volume changed or disappeared; refresh the devices")
    return matches[0]


def mutable(rows, item):
    if not item["identifiable"]:
        raise Refused("the kernel disk identity is unavailable; refresh the devices")
    # UDisks still enforces native policy. Do not detach a system filesystem.
    related = [r for r in rows if r["drive"] == item["drive"]]
    if any(m in ("/", "/boot", "/boot/efi", "/usr", "/var", "/home", "[SWAP]")
           for r in related for m in r["mounts"]):
        raise Refused("this drive holds a system filesystem")


def revalidate(item, mounts=True):
    rows = snapshot()
    current = selected(rows, item["id"])
    mutable(rows, current)
    if mounts and current["mounts"] != item["mounts"]:
        raise Refused("the selected volume's mounts changed; refresh the devices")
    return rows, current


def udisks_objects():
    try:
        import dbus
        bus = dbus.SystemBus()
        owner = bus.activate_name_owner("org.freedesktop.UDisks2")   # started by its bus when no one started it yet
        return dbus.Interface(bus.get_object(owner, "/org/freedesktop/UDisks2"),
                              "org.freedesktop.DBus.ObjectManager").GetManagedObjects(timeout=5)
    except Exception as exc:
        raise Refused("native drive power-off information is unavailable", "unconfirmed") from exc


def udisks_block(objects, path, uuid=None):
    """The one UDisks block object of a device path, and of its UUID when one is given: never a volume that took the path since."""
    found = [name for name, interfaces in objects.items() if "org.freedesktop.UDisks2.Block" in interfaces
             and bytes(interfaces["org.freedesktop.UDisks2.Block"].get("Device", [])).rstrip(b"\0") == os.fsencode(path)
             and (uuid is None or str(interfaces["org.freedesktop.UDisks2.Block"].get("IdUUID", "")) == uuid)]
    if len(found) != 1:
        raise Refused("the selected drive changed in UDisks; refresh the devices")
    return found[0]


@contextmanager
def authentication():
    """An administrator's grant, where native policy asks for one, through the agent the caller arranged: the dialog's or the terminal's."""
    from network import terminal_authentication
    with terminal_authentication():
        yield


def udisks_call(path, interface, method, *args, uuid=None):
    import dbus
    block = udisks_block(udisks_objects(), path, uuid)
    proxy = dbus.SystemBus().get_object("org.freedesktop.UDisks2", block)
    with authentication():
        return getattr(dbus.Interface(proxy, "org.freedesktop.UDisks2." + interface), method)(*args, timeout=120)


def encrypted(item, method, *args):
    """Unlock or Lock through UDisks; its refusal said in our words, never its own, which may echo what it was given."""
    if not item["uuid"]:
        raise Refused("the encrypted volume has no UUID; use the native tools")
    try:
        return udisks_call(item["path"], "Encrypted", method, *args, {}, uuid=item["uuid"])
    except Refused:
        raise
    except Exception as exc:
        name = getattr(exc, "get_dbus_name", lambda: "")() or ""
        if "NotAuthorized" in name:
            if method == "Unlock":
                raise Refused("the administrator did not allow unlocking this volume") from None
            raise Refused("the administrator did not allow locking this volume") from None
        if method == "Unlock" and WRONG_KEY.search(str(exc)):
            raise Refused("the passphrase did not unlock the volume", "wrong-password") from None
        raise Refused("the native storage service refused the request; check permissions and open files") from None


def ejection_guard(path):
    """UDisks PowerOff can affect every drive with the same SiblingId."""
    objects = udisks_objects()
    block = objects[udisks_block(objects, path)]["org.freedesktop.UDisks2.Block"]
    drive_path = block.get("Drive")
    drive = objects.get(drive_path, {}).get("org.freedesktop.UDisks2.Drive", {})
    if not drive.get("CanPowerOff", False):
        raise Refused("the native drive does not support safe power-off")
    sibling = drive.get("SiblingId", "")
    if sibling and any(p != drive_path and interfaces.get("org.freedesktop.UDisks2.Drive", {}).get("SiblingId") == sibling
                       for p, interfaces in objects.items()):
        raise Refused("powering off this enclosure would affect another drive; disconnect its volumes using native controls")


def verify(target, mounted):
    deadline = time.monotonic() + 3
    while True:
        try:
            current = selected(snapshot(), target)
        except Refused as exc:
            raise Refused("storage changed, but its result could not be confirmed", "unconfirmed") from exc
        if bool(current["mounts"]) == mounted:
            return current
        if time.monotonic() >= deadline:
            raise Refused("the native volume state did not confirm the request", "unconfirmed")
        time.sleep(.05)


def cleartext(rows, item):
    """The volume an unlocked encrypted one holds, or None while it is locked."""
    over = [r for r in rows if r["parent"] == item["id"]]
    if len(over) > 1:
        raise Refused("the encrypted volume holds more than one volume; use the native tools")
    return over[0] if over else None


def encrypted_volume(rows, target):
    item = selected(rows, target)
    if item["filesystem"] != ENCRYPTED:
        raise Refused("choose an encrypted volume")
    if not item["removable"]:
        raise Refused("only an encrypted volume on a removable drive is unlocked here")
    mutable(rows, item)
    return item


def settled(target, unlocked):
    """The encrypted volume's state read back: its unlocked volume's row, or None once it is locked."""
    deadline = time.monotonic() + 3
    while True:
        try:
            rows = snapshot()
            clear = cleartext(rows, selected(rows, target))
        except Refused as exc:
            raise Refused("storage changed, but its result could not be confirmed", "unconfirmed") from exc
        if (clear is not None) == unlocked:
            return clear
        if time.monotonic() >= deadline:
            raise Refused("the native volume state did not confirm the request", "unconfirmed")
        time.sleep(.05)


PASSPHRASE = re.compile(r"[^\x00-\x1f\x7f]{0,256}")


def passphrase():
    """The person's passphrase: one line of text on stdin, never an argument, a file or the environment."""
    line = sys.stdin.buffer.readline(4096)
    try:
        text = line.removesuffix(b"\n").decode("utf-8")
    except UnicodeDecodeError:
        text = None   # never printed: the bytes may be the passphrase
    if text is None or not PASSPHRASE.fullmatch(text):
        raise Refused("the passphrase is one line of text, 256 characters at most")
    return text


def unlock(target, secret):
    """Unlock an encrypted volume on a removable drive, then mount what it holds."""
    rows = snapshot()
    item = encrypted_volume(rows, target)
    clear = cleartext(rows, item)
    if clear is None:
        if not secret:
            raise Refused("the volume asks for its passphrase", "needs-password")
        encrypted(item, "Unlock", secret)
        secret = None   # held no longer than the one call; Python cannot zero a string, so this is all it can do
        clear = settled(item["id"], True)
    if clear["filesystem"] == LVM:
        raise Refused("the volume is unlocked; it holds LVM volumes, use the native tools", "partial")
    if not clear["mounts"]:
        mount_transition(clear, True)
    current = verify(clear["id"], True)
    if len(current["mounts"]) != 1:
        raise Refused("the volume has multiple mount points; choose one in the native file manager")
    return {"status": "succeeded", "receipt": tr("volume unlocked and mounted"), "mount": current["mounts"][0]}


def lock(rows, item):
    """Unmount what an encrypted volume holds, then lock it."""
    item = encrypted_volume(rows, item["id"])
    clear = cleartext(rows, item)
    if clear is not None:
        if clear["mounts"]:
            mount_transition(clear, False)
        encrypted(item, "Lock")
        settled(item["id"], False)
    return {"status": "succeeded", "receipt": tr("volume locked")}


def mount_transition(item, mounted):
    try:
        native("udisksctl", "mount" if mounted else "unmount", "--block-device", item["path"], "--no-user-interaction")
    except Refused as exc:
        try:
            current = selected(snapshot(), item["id"])
        except Refused as readback:
            raise Refused("the native mount request failed and its effect could not be confirmed", "unconfirmed") from readback
        if bool(current["mounts"]) != mounted:
            raise exc
        return current  # the native exit status failed, but its effect is verified
    return verify(item["id"], mounted)


def act(action, target):
    if action not in ("mount", "open", "unmount", "eject", "lock"):
        raise Refused("storage takes mount, open, unmount, eject or lock")
    rows = snapshot()
    item = selected(rows, target)
    mutable(rows, item)
    if action == "lock":
        return lock(rows, item)
    if action == "eject":
        if item["kind"] != "drive":
            raise Refused("choose the drive's exact identity to eject it")
        ejection_guard(item["path"])
        original = {r["id"] for r in rows if r["drive"] == target}
        children = [r for r in rows if r["drive"] == target and r["mounts"]]
        completed = 0
        try:
            for child in reversed(children):
                now, current = revalidate(child)
                if {r["id"] for r in now if r["drive"] == target} != original:
                    raise Refused("the drive's partitions changed; refresh the devices")
                ejection_guard(item["path"])
                mount_transition(current, False)
                completed += 1
            now = snapshot()
            for volume in [r for r in now if r["drive"] == target and r["filesystem"] == ENCRYPTED and cleartext(now, r)]:
                original.discard(cleartext(now, volume)["id"])
                encrypted(volume, "Lock")
                settled(volume["id"], False)
                completed += 1
            now, current = revalidate(item, mounts=False)
            if {r["id"] for r in now if r["drive"] == target} != original or any(
                    r["mounts"] for r in now if r["drive"] == target):
                raise Refused("the drive changed during ejection; refresh the devices")
            ejection_guard(current["path"])
            try:
                native("udisksctl", "power-off", "--block-device", current["path"], "--no-user-interaction")
            except Refused as exc:
                try:
                    present = any(r["id"] == target or r["path"] == item["path"] for r in snapshot())
                except Refused as readback:
                    raise Refused("power-off failed and its effect could not be confirmed", "unconfirmed") from readback
                if present:
                    raise exc
        except Refused as exc:
            if completed and exc.status == "failed":
                raise Refused("some volumes were unmounted; drive ejection did not complete", "partial") from exc
            raise
        try:
            after = snapshot()
        except Refused as exc:
            raise Refused("power-off was requested, but ejection could not be confirmed", "unconfirmed") from exc
        if any(r["id"] == target or r["path"] == item["path"] for r in after):
            raise Refused("power-off was requested, but the device is still present; refresh the devices", "unconfirmed")
        return {"status": "succeeded", "receipt": tr("drive ejection confirmed")}
    if not item["filesystem"] or item["filesystem"] == ENCRYPTED:
        raise Refused("choose an unlocked native filesystem")
    if item["filesystem"] == LVM:
        raise Refused("this volume holds LVM volumes; use the native tools")
    mounted = action != "unmount"
    if bool(item["mounts"]) != mounted:
        _, item = revalidate(item)
        mount_transition(item, mounted)
    current = verify(target, mounted)
    result = {"status": "succeeded", "receipt": tr("volume mounted") if mounted else tr("volume unmounted")}
    if action == "open":
        if len(current["mounts"]) != 1:
            raise Refused("the volume has multiple mount points; choose one in the native file manager")
        result["mount"] = current["mounts"][0]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "mount", "open", "unmount", "eject", "unlock", "lock"))
    parser.add_argument("target", nargs="?")
    args = parser.parse_args()
    try:
        if args.action == "list":
            value = snapshot()
        elif args.action == "unlock":
            value = unlock(args.target, passphrase())
        else:
            value = act(args.action, args.target)
        print(json.dumps(value))
        return 0
    except Refused as exc:
        print(json.dumps({"status": exc.status, "receipt": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
