"""Networks on wpa_supplicant: join one, choose a saved one, forget one, undo a join.

A join adds one network block, tagged with a random public id_str while it is
this join's alone, and pinned to the chosen access point until that is the one
associated. Then the block is the network's: any of its access points.
Choosing a block makes the service disable the others in its memory. They are
enabled again once the chosen one is connected, and the chosen block's priority
is raised above theirs, or the next scan would move to whichever the service
rates first.
The service writes its whole file from memory. A change is saved only where the
file takes changes (update_config) and memory equals the file: untouched since
the service read it, last written by this code, or read again first.
A request that is cancelled, or runs out of time, puts back what it changed. One
that could not (its process was killed) leaves a note: memory then holds its
half, and the file is read again before anything is written to it.
"""
import errno
import fnmatch
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
from network import save  # noqa: E402
from wifi_profiles import PROPERTIES, WPA, Refused, Rejected, restored  # noqa: E402
from spark_lang import tr  # noqa: E402

ROOT = "/fi/w1/wpa_supplicant1"
INTERFACE = WPA + ".Interface"
STEADY = ("completed", "disconnected", "inactive", "scanning")
OPTIONS = "bcCDefgGiImoOpP"   # wpa_supplicant's options that take a value
PROC = "/proc"
KEYS_FOLDER = "/etc/wpa_supplicant"   # the service's own folder: the one spark-shell on gives a default ACL
ACL = "system.posix_acl_default"
# u::rwx,g::---,o::---, as the kernel keeps it: a file made in the folder is its owner's alone, whatever the maker's umask
OWNER_ONLY = bytes.fromhex("02000000" "01000700ffffffff" "04000000ffffffff" "20000000ffffffff")
KEPT = tr("selected Wi-Fi network connected and saved")
# A change that was not written to the service's file, with why: a whole sentence each, as a catalog holds them.
FIXED, CHANGED, HIDDEN, OPENS = "fixed", "changed", "hidden", "opens"
UNKEPT = {   # a join
    FIXED: tr("selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, as its file takes no changes"),
    CHANGED: tr("selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, as its file was changed outside"),
    HIDDEN: tr("selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, as its file cannot be looked at"),
    OPENS: tr("selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, "
              "as saving could open its file of keys to other accounts")}
UNFORGOTTEN = {   # a forget
    FIXED: tr("selected Wi-Fi profile removed until wpa_supplicant restarts, as its file takes no changes"),
    CHANGED: tr("selected Wi-Fi profile removed until wpa_supplicant restarts, as its file was changed outside"),
    HIDDEN: tr("selected Wi-Fi profile removed until wpa_supplicant restarts, as its file cannot be looked at"),
    OPENS: tr("selected Wi-Fi profile removed until wpa_supplicant restarts, as saving could open its file of keys to other accounts")}


def request(native, method, *args):
    return native.call(native.device_path, INTERFACE, method, *args)


def networks(native):
    """Network blocks by object path: the public list columns only."""
    return {native.device_path + "/Networks/" + b["id"]: {"ssid": b["ssid_hex"], "bssid": b["bssid"], "enabled": b["enabled"]}
            for b in request(native, "ListNetworks")}


def owned(native, record):
    """The created block while it is provably this join's: its marker, or once
    saved without one, its unbroken lifetime in this session and its name."""
    path = record.get("path")
    listed = networks(native)
    if not path:
        # The request that made the block ended before its answer was kept: the marker,
        # the first field the block was given, is all that names it.
        return next((made for made in listed
                     if str(request(native, "GetNetwork", made, "id_str") or "").strip('"') == record["marker"]), None)
    if path not in listed:
        return None
    marker = str(request(native, "GetNetwork", path, "id_str") or "").strip('"')
    if marker:
        return path if marker == record["marker"] else None
    lifetime = record.get("lifetime")
    if (lifetime and native.observer.epoch == lifetime[0] and list(native.observer.version(path)) == lifetime
            and listed[path]["ssid"] == record["ssid_hex"]):
        return path
    return None


def device(native):
    return {"bus": native.bus_id, "owner": native.owner, "interface": native.device,
            "path": str(native.call(ROOT, WPA, "GetInterface", native.device))}


def bind(native, expected):
    if str(native.bus.get_name_owner(native.service)) != native.owner or device(native) != expected:
        raise Refused("the native Wi-Fi interface changed; recovery needs a current selection", "unconfirmed")


def state(native):
    return (str(native.get(native.device_path, INTERFACE, "State")),
            str(native.get(native.device_path, INTERFACE, "CurrentNetwork")))


def block(native, row, password, marker):
    """Explicit key management and access point; credentials only in this one request."""
    dbus = native.dbus
    values = {"ssid": dbus.ByteArray(bytes.fromhex(row["ssid_hex"])), "id_str": marker,
              "scan_ssid": dbus.Int32(1 if row["kind"] == "hidden" else 0)}
    if row["kind"] == "access-point":
        values["bssid"] = row["native"].lower()
    if row["security"] == "open":
        values["key_mgmt"] = "NONE"
    else:
        # An access point that takes the key with SHA-256 alone is not matched by WPA-PSK: both are named for it.
        psk = "WPA-PSK WPA-PSK-SHA256" if "wpa-psk-sha256" in row.get("key_management", ()) else "WPA-PSK"
        values.update(proto="RSN", key_mgmt="SAE" if row["security"] == "wpa3" else psk,
                      ieee80211w=dbus.Int32(2 if row["security"] == "wpa3" else 1))
        if row["security"] == "wpa3":
            # CCMP alone for the group's traffic, all that SAE allows. The service's own list holds TKIP too, and with it
            # an access point that sends Transition Disable makes the service drop TKIP from the block and write its
            # file again by itself: this network's key in it, under the service's umask, whatever was decided here.
            # One that proves its own key (SAE-PK) and says so in that element makes the service write as well. Only
            # turning that proof off would stop it here, and the proof is worth more: the folder's ACL keeps such a
            # file closed (keys), and where none is set check names the file once every account reads it.
            values.update(sae_password=password, group="CCMP")
        elif len(password) == 64:
            # A byte array is written as unquoted hex: the raw 256-bit key.
            values["psk"] = dbus.ByteArray(bytes.fromhex(password))
        else:
            values["psk"] = password
    return dbus.Dictionary(values, signature="sv")


def associated(native, record):
    """The current BSS has the requested SSID, AP or security, by readback."""
    bss = str(native.get(native.device_path, INTERFACE, "CurrentBSS"))
    if bss == "/":
        return False
    values = native.call(bss, PROPERTIES, "GetAll", WPA + ".BSS")
    if bytes(values["SSID"]).hex() != record["ssid_hex"]:
        return False
    if record["access_point"] is not None:
        return ":".join("%02X" % b for b in bytes(values["BSSID"])) == record["access_point"]
    rsn = {str(k) for k in values.get("RSN", {}).get("KeyMgmt", [])}
    return {"open": not (rsn or values.get("WPA", {}).get("KeyMgmt") or values.get("Privacy")),
            "wpa2": bool({"wpa-psk", "wpa-psk-sha256"} & rsn), "wpa3": "sae" in rsn}[record["security"]]


def wait_connected(native, path, record=None):
    """Until PATH is the connected block; with RECORD, on the access point it names."""
    deadline = time.monotonic() + 25
    while True:
        now, network = state(native)
        if now == "completed" and network == path:
            if record is not None and not associated(native, record):
                raise Refused("a different access point became active", "unconfirmed")
            return
        if now == "completed" and network != path:
            raise Refused("another native network became active", "unconfirmed")
        if any(b["paused"] for b in request(native, "ListNetworks") if native.device_path + "/Networks/" + b["id"] == path):
            # The service sets a block aside after the network turns it down.
            raise Rejected("the network did not accept the connection", "failed")
        if time.monotonic() >= deadline:
            raise Refused("the selected native Wi-Fi connection was not confirmed", "unconfirmed")
        time.sleep(.1)


def roots(entry):
    """True for a process that is root's own, by the four user ids the kernel tells.

    All four: a program that runs as root for an account that names it (sudo, through a link of that name)
    keeps the account's real id while its command runs, as sudo 1.9.16 was seen to.
    """
    try:
        for line in Path(entry, "status").read_bytes().splitlines():
            if line.startswith(b"Uid:"):
                return line.split()[1:] == [b"0"] * 4
    except OSError:
        pass
    return False


def services(device):
    """{FILE: [PID...]}: the running services that read FILE for DEVICE, by their command lines.

    A process is any account's to name and to give words: only root's own is the
    service. Another account's is not believed about a file, nor about there being one.
    """
    found = {}
    try:
        entries = [e.path for e in os.scandir(PROC) if e.name.isdigit()]
    except OSError:
        return found
    for entry in entries:
        try:
            # bytes: a name need not be text
            if Path(entry, "comm").read_bytes().strip() != b"wpa_supplicant" or not roots(entry):
                continue
            words = [w.decode("utf-8", "replace") for w in Path(entry, "cmdline").read_bytes().split(b"\0")[1:]]
        except OSError:
            continue
        # -N starts another interface's options; -M those of every interface whose name matches a pattern
        groups, at = [{}], 0
        while at < len(words):
            word = words[at]
            at += 1
            if not word.startswith("-") or word.startswith("--"):
                continue
            for n, letter in enumerate(word[1:], 2):
                if letter in "MN":
                    groups.append({"match": letter == "M"})
                elif letter in OPTIONS:
                    value = word[n:]
                    if not value and at < len(words):
                        value = words[at]
                        at += 1
                    groups[-1].setdefault(letter, []).append(value)
                    break
        for group in groups:
            names, files = group.get("i", []), group.get("c", [])
            fits = fnmatch.fnmatchcase if group.get("match") else (lambda name, given: name == given)
            if (len(files) == 1 and files[0].startswith("/")
                    and (device is None or not names or any(fits(device, name) for name in names))):
                found.setdefault(files[0], []).append(int(os.path.basename(entry)))
    return found


def config_file(device):
    """The file the running service read for DEVICE; None when that is not plain."""
    found = services(device)
    return next(iter(found)) if len(found) == 1 else None


def umask_of(pid):
    """A process's umask, or None where the kernel does not say (before Linux 4.7)."""
    try:
        for line in Path(PROC, str(pid), "status").read_text().splitlines():
            if line.startswith("Umask:"):
                return int(line.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    return None


def group_of(pid):
    """The group a file the process makes is given (its filesystem group), or None where the kernel does not say."""
    try:
        for line in Path(PROC, str(pid), "status").read_text().splitlines():
            if line.startswith("Gid:"):
                return int(line.split()[4])
    except (OSError, ValueError, IndexError):
        pass
    return None


def default_acl(folder):
    """A folder's default ACL as the kernel keeps it; None where it has none; b"" where it cannot be read."""
    try:
        return os.getxattr(folder, ACL)
    except AttributeError:   # not Linux
        return None
    except OSError as exc:
        return None if exc.errno in (errno.ENODATA, errno.ENOTSUP) else b""


def takes_acl(folder):
    """False where the folder's filesystem keeps no ACLs: there is none to set."""
    try:
        os.getxattr(folder, ACL)
    except AttributeError:   # not Linux
        return False
    except OSError as exc:
        return exc.errno != errno.ENOTSUP
    return True


def made(folder, mask):
    """The mode of a file a process with umask MASK makes in FOLDER, asking for 0666 as the service does.

    A folder's default ACL decides it in place of the umask. One that cannot be read is taken to close nothing,
    and so is one that lets an account or a group it names read: that is not known to be one that reads the file now.
    """
    blob = default_acl(folder)
    if blob is None:
        return 0o666 & ~mask
    owner = group = other = limit = None
    named = 0
    try:
        if struct.unpack_from("<I", blob)[0] != 2 or (len(blob) - 4) % 8:
            return 0o666
        for at in range(4, len(blob), 8):
            tag, bits, _ = struct.unpack_from("<HHI", blob, at)
            if tag == 0x01:
                owner = bits
            elif tag == 0x04:
                group = bits
            elif tag == 0x20:
                other = bits
            elif tag == 0x10:
                limit = bits   # the mask: the most a named account or group gets, and the file's group bits
            elif tag in (0x02, 0x08):
                named |= bits   # an account, a group
    except struct.error:
        return 0o666
    if owner is None or group is None or other is None or named & (7 if limit is None else limit) & 4:
        return 0o666
    return 0o666 & ((owner & 7) << 6 | ((group if limit is None else limit) & 7) << 3 | other & 7)


def standing(found):
    """(STATE, FILE) for the services FOUND: what the service writing its file would do.

    closed: no account could read it that cannot now. open: one could. unknown: not
    one file, or one that cannot be looked at, which is not known to stay closed.
    The service's new file takes the place of the name it was given: a link there
    is replaced, not written through, and what its target's folder closed is no
    longer closed by it. A NAME.tmp left there keeps its owner too.
    """
    if len(found) != 1:
        return "unknown", None
    path, pids = next(iter(found.items()))
    folder = os.path.dirname(path)
    try:
        here = os.stat(folder)
        if not stat.S_IMODE(here.st_mode) & 0o011:
            return "closed", path   # no account but its owner enters the folder: the file's mode shows no one anything
        held = os.lstat(path)
        try:
            # The service writes into NAME.tmp, then moves it onto the file. One left there keeps the mode and group it has.
            left = os.lstat(path + ".tmp")
        except FileNotFoundError:
            left = None
    except OSError:
        return "unknown", path
    if not stat.S_ISREG(held.st_mode) or (left is not None and (not stat.S_ISREG(left.st_mode) or left.st_uid != held.st_uid)):
        return "unknown", path
    mask, groups = 0o777, set()
    for pid in pids:
        value = umask_of(pid)
        mask &= 0o022 if value is None else value   # a service's usual one, where the kernel does not say
        groups.add(group_of(pid))
    if left is not None:
        new, groups = stat.S_IMODE(left.st_mode), {left.st_gid}
    else:
        new = made(folder, mask)
        if here.st_mode & stat.S_ISGID:
            groups = {here.st_gid}   # a folder that hands its own group to what is made in it
    # Read for anyone but its owner that the file does not give now: by its mode, or by a group that is not the file's
    # (where every account reads it already, no group gains a thing).
    now = stat.S_IMODE(held.st_mode)
    opened = new & ~now & 0o044 or (new & 0o040 and not now & 0o004 and groups != {held.st_gid})
    return ("open" if opened else "closed"), path


def opens(native):
    """True when the service writing its file could let accounts read it that cannot now.

    The service writes a new file under its own umask and moves it onto the old
    one, so a file its admin closed (0600, 0640) comes back as a stock service
    makes one: 0644, its keys open to every account. Not ours to publish: such a
    change stays in the service's memory. Nothing here can close the file again.
    Where its folder has a default ACL that keeps a new file to its owner (as
    spark-shell on sets one, see keys), the file stays closed and is written.
    """
    return standing(services(native.device))[0] != "closed"


def takes_changes(device):
    """Whether the service writes its file at all (update_config), by its own word; None where it is not reached."""
    import wpa_ctrl
    try:
        control = wpa_ctrl.Control(device)
    except wpa_ctrl.Failed:
        return None
    try:
        return {"0": False, "1": True}.get(control.request("GET update_config", 2).strip())
    except wpa_ctrl.Failed:
        return None
    finally:
        control.close()


def shown(path):
    """PATH where it can stand in a command a person may copy, else nothing."""
    return path if re.fullmatch(r"[A-Za-z0-9_./-]+", path) else ""


def named(path, inside):
    """PATH for a command a person runs as root, or nothing.

    Only a .conf, or the NAME.tmp of one, in the service's own folder (INSIDE), where root alone makes a file:
    a path is what a process's words say, and such a command is never given any other file to change.
    """
    return shown(path) if inside and path.endswith((".conf", ".conf.tmp")) else ""


def unshown():
    """True where this account is shown no other account's processes (/proc's hidepid): root's service is not seen."""
    try:
        Path(PROC, "1", "comm").read_bytes()
    except OSError:
        return True
    return False


def keys(proc=PROC, folder=KEYS_FOLDER, device=None):
    """For spark-shell on and check: what a save would do to the file of keys of the service running DEVICE.

    None where no wpa_supplicant runs from a file. closed: a save shows no account anything new.
    ours: closed, by the default ACL spark-shell on set on FOLDER. closable: a save would open the
    file, which is in FOLDER, and FOLDER has no default ACL of its own. noacl: the same, where
    FOLDER's filesystem keeps no ACLs. open, unknown: as standing(). fixed: the service writes
    no file at all (update_config), so there is nothing to keep closed and nothing to set, whatever
    a save would have done. Where no service is seen by its process and one still answers for
    DEVICE and says it writes its file: unseen where this account is shown no process of root's
    (hidepid), else unknown.
    "exposed", a tab and a file (none where named() gives no name): every account reads the file of
    keys now, as a save by wpa_cli or by spark-shell before v0.184 left it. That is its admin's to
    close: no save here makes it more open. "left", a tab and a file: a NAME.tmp left where the
    service writes its new file, which a save would make the file: open as it is, or a link, or
    another account's.
    """
    global PROC
    PROC = proc
    found = services(device)
    if not found:
        # none is seen by its process: one that answers for DEVICE and writes its file keeps no join either
        if device and takes_changes(device):
            return "unseen" if unshown() else "unknown"
        return None
    state, path = standing(found)
    inside = path is not None and os.path.realpath(os.path.dirname(path)) == os.path.realpath(folder)
    left = False
    try:
        if (state == "closed" and stat.S_IMODE(os.stat(path).st_mode) & 0o004
                and stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) & 0o001):
            return "exposed\t" + named(path, inside)
        if path is not None and state != "closed":
            # a NAME.tmp decides what a save makes: one left open, or one that is no file of the keys' owner
            tmp = os.lstat(path + ".tmp")
            left = state == "open" or not stat.S_ISREG(tmp.st_mode) or tmp.st_uid != os.lstat(path).st_uid
    except FileNotFoundError:
        pass
    except OSError:
        inside = False
    if device and takes_changes(device) is False:
        return "fixed"
    if left:
        return "left\t" + named(path + ".tmp", inside)   # no ACL changes what it is
    if inside:
        acl = default_acl(folder)
        if state == "closed" and acl == OWNER_ONLY:
            state = "ours"
        elif state == "open" and acl is None and hasattr(os, "setxattr"):
            state = "closable" if takes_acl(folder) else "noacl"
    return state


def ledger():
    import wifi_join
    return wifi_join.receipts()


def written(native):
    """The service's socket and its file's state now, or None when the file is not known."""
    path = config_file(native.device)
    try:
        info = os.stat(path) if path else None
    except OSError:
        info = None
    if info is None:
        return None
    return {"socket": native.owner, "file": [info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size]}


def noted(name):
    """A note of this code's own in the receipts folder, or None."""
    try:
        fd = os.open(ledger() / (name + ".json"), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
                return None
            return json.loads(stream.read(4097))
    except (OSError, ValueError):
        return None


def loaded(native):
    """True when the service's memory provably equals its file."""
    now = written(native)
    made = re.fullmatch(r"\d+:\d+:(\d+)", native.owner)   # when the service made its socket, after reading the file
    if now is None or not made or noted("wpa-busy") == {"socket": native.owner}:
        return False
    return now["file"][2] <= int(made[1]) or noted("wpa-file") == now


def remember(native):
    now = written(native)
    if now is not None:
        save(ledger(), "wpa-file", now)


def begin(native):
    """Before a choice or a join changes the service's memory: until done(), that memory is not its file."""
    save(ledger(), "wpa-busy", {"socket": native.owner})


def done(native):
    """The change is whole, or was put back: memory is as a person left it."""
    try:
        os.unlink(ledger() / "wpa-busy.json")
    except OSError:
        pass


def saving(native):
    """(KEEP, RELOADED): whether this change can be written to the service's file.

    When the file changed since the service read it, the service reads it
    again first: the edit applies, and the service reconnects once.
    """
    if str(request(native, "Setting")) == "0" or opens(native):
        return False, False
    if loaded(native):
        return True, False
    if written(native) is None:
        return False, False   # reading it again proves nothing about a file that cannot be looked at
    try:
        request(native, "Reconfigure")
    except Refused:
        return False, False
    done(native)   # what a change that never finished left in memory went with the read
    remember(native)
    deadline = time.monotonic() + 12
    while (any(v["enabled"] for v in networks(native).values()) and state(native)[0] != "completed"
           and time.monotonic() < deadline):
        time.sleep(.2)
    return True, True


def why(native):
    """Why a change was not written to the service's file: the key of its receipt in UNKEPT and UNFORGOTTEN."""
    try:
        if str(request(native, "Setting")) == "0":
            return FIXED
    except Refused:
        return FIXED
    if opens(native):
        return OPENS
    if written(native) is None:
        return HIDDEN
    return FIXED if loaded(native) else CHANGED


def keep(native):
    """Write the service's networks to its file; True when it did."""
    try:
        request(native, "SaveConfig")
    except Refused:
        return False
    remember(native)
    return True


def settle(native, chosen, flags):
    """After CHOSEN is connected: prefer it, then enable what choosing disabled. True when a priority changed."""
    listed = networks(native)
    ranks = {path: int(str(request(native, "GetNetwork", path, "priority") or "0")) for path in listed}
    raised = any(ranks[path] >= ranks[chosen] for path in listed if path != chosen)
    if raised:
        request(native, "SetNetwork", chosen, "priority", max(ranks.values()) + 1)
    for path, enabled in flags.items():
        if path != chosen and enabled and path in listed and not listed[path]["enabled"]:
            request(native, "EnableNetwork", path)
    return raised


def restore(native, previous, wait=True):
    """The recorded network chosen again, the recorded enabled flags, the recorded disconnect.

    Without WAIT the service is told and not watched: a cancelled request has no one to tell.
    """
    now, network = state(native)
    if previous["network"] != "/" and network != previous["network"]:
        request(native, "SelectNetwork", previous["network"])
    for path, value in previous["networks"].items():
        if networks(native)[path]["enabled"] != value["enabled"]:
            request(native, "EnableNetwork" if value["enabled"] else "DisableNetwork", path)
    if previous["network"] == "/" and previous["state"] == "disconnected":
        request(native, "Disconnect")
    if not wait:
        return
    deadline = time.monotonic() + 20
    while True:
        flags = {path: v["enabled"] for path, v in networks(native).items()}
        now, network = state(native)
        settled = (now == "completed" and network == previous["network"] if previous["network"] != "/"
                   else network == "/" or previous["state"] != "disconnected")
        if settled and flags == {path: v["enabled"] for path, v in previous["networks"].items()}:
            return
        if time.monotonic() >= deadline:
            raise Refused("the previous Wi-Fi state was not confirmed", "unconfirmed")
        time.sleep(.1)


def connect(native, folder, target, password, hidden=None):
    import wifi_join
    if getattr(native, "observer", None) is None:
        raise Refused("join a network from a live native Wi-Fi session")
    row = native.selected(target)
    if not row.get("mutable") or row.get("kind") != ("interface" if hidden is not None else "access-point"):
        raise Refused("select a current supported native access point")
    if hidden is not None:
        row = wifi_join.hidden_row(row, hidden)
    wifi_join.check(row, password)
    # A join never reads the file again: that ends the current link and every block not yet in the file.
    kept = str(request(native, "Setting")) != "0" and not opens(native) and loaded(native)
    unsure = noted("wpa-busy") == {"socket": native.owner}   # an earlier change never finished: this join does not settle it
    before = state(native)
    if before[0] not in STEADY:
        raise Refused("the native Wi-Fi connection is still changing; refresh the networks")
    listed = networks(native)
    token = uuid.uuid4().hex
    record = {"version": 1, "manager": "wpa_cli", "device": device(native), "marker": uuid.uuid4().hex,
              "path": None, "phase": "pending", "ssid_hex": row["ssid_hex"], "security": row["security"],
              "access_point": row["native"] if row["kind"] == "access-point" else None,
              "previous": {"state": before[0], "network": before[1], "networks": listed}}
    save(folder, token, record)
    values = None
    try:
        native.selected(target)
        bind(native, record["device"])
        if state(native) != before or networks(native) != listed:
            raise Refused("native Wi-Fi changed; refresh the networks")
        values = block(native, row, password, record["marker"])
        native.check_selection()
        begin(native)
        path = str(request(native, "AddNetwork", values))
        values.clear()
        record.update(path=path, phase="connecting")
        save(folder, token, record)
        if owned(native, record) != path:
            raise Refused("the native service returned a different Wi-Fi network", "unconfirmed")
        if kept:
            # The marker is this join's, not the file's. It goes before the block is
            # chosen, as the service ends a connection's cached keys when it changes.
            # From here the block is known by its unbroken lifetime in this session.
            record["lifetime"] = list(native.observer.version(path))
            save(folder, token, record)
            request(native, "SetNetwork", path, "id_str", None)
        native.selected(target)
        bind(native, record["device"])
        native.check_selection()
        request(native, "SelectNetwork", native.dbus.ObjectPath(path))
        wait_connected(native, path, record)
        bind(native, record["device"])
        if record["access_point"] is not None:
            # The chosen access point is the one associated. From here the block is
            # the network's, so the machine roams and outlives a replaced router.
            request(native, "SetNetwork", path, "bssid", None)
        settle(native, path, {p: v["enabled"] for p, v in listed.items()})
        if not unsure:
            done(native)
        if kept:
            record["phase"] = "persisting"
            save(folder, token, record)
            # Looked at again: a join takes its time, and the file and its folder are others' to change meanwhile.
            kept = not opens(native) and loaded(native) and keep(native)
            record["kept"] = kept
        record["phase"] = "ready"
        save(folder, token, record)
        return {"status": "succeeded", "undo": token,
                "receipt": KEPT if kept else UNKEPT[why(native)]}
    except Exception as exc:
        if values is not None:
            values.clear()
        turned, stopped = isinstance(exc, Rejected), not isinstance(exc, Refused)
        try:
            if stopped:
                native.undoing()   # cancelled, or out of time: what it made is still taken back, at once
            recover(native, folder, token, record, wait=not stopped)
            if unsure:
                begin(native)
        except Exception:
            raise Refused(tr("the Wi-Fi join was not confirmed; inspect recovery receipt %s before retrying") % ("wifi-join:" + token),
                          "unconfirmed") from None
        if stopped:
            raise
        raise Refused((tr("the network did not accept the connection (check its password)") if turned else tr("the Wi-Fi join failed"))
                      + restored(record["previous"]["network"] != "/")) from None


def recover(native, folder, token, record, wait=True):
    """Remove the joined block while it is provably this join's, then restore what was recorded."""
    if record["phase"] == "recovered":
        return {"status": "succeeded", "receipt": tr("this Wi-Fi recovery was already completed")}
    bind(native, record["device"])
    mine = owned(native, record)
    previous = record["previous"]
    listed = {path: value for path, value in networks(native).items() if path != mine}
    same = {path: (v["ssid"], v["bssid"]) for path, v in listed.items()} == {
        path: (v["ssid"], v["bssid"]) for path, v in previous["networks"].items()} and not any(
        # Choosing only disables blocks: one enabled since was another client's choice.
        v["enabled"] and not previous["networks"][path]["enabled"] for path, v in listed.items())
    now, network = state(native)
    if network not in ("/", previous["network"], mine):
        raise Refused("another native network is now active; recovery left it unchanged", "unconfirmed")
    if record["phase"] == "ready" and network == "/" and mine:
        # A disconnect after a completed join, our block kept, is the person's: no reconnect.
        previous = {**previous, "network": "/"}
    if record.get("kept") and not mine:
        raise Refused("the joined Wi-Fi network is no longer known as this join's; forget it from the networks", "unconfirmed")
    if mine:
        kept = record.get("kept") and not opens(native) and loaded(native)
        request(native, "RemoveNetwork", native.dbus.ObjectPath(mine))
        if owned(native, record) is not None:
            raise Refused("the joined Wi-Fi network's removal was not confirmed", "unconfirmed")
        if record.get("kept") and not (kept and keep(native)):
            # Its file changed outside since the join: removed from memory, and the file left alone.
            raise Refused("the joined Wi-Fi network was removed until wpa_supplicant restarts; forget it from the networks "
                          "to take it out of its file", "unconfirmed")
    if not same:
        # A reload or another client replaced the blocks; their flags are theirs.
        raise Refused("native Wi-Fi networks changed since the join; their settings were preserved", "unconfirmed")
    restore(native, previous, wait)
    done(native)
    record["phase"] = "recovered"
    save(folder, token, record)
    return {"status": "succeeded", "receipt": tr("previous Wi-Fi network is active; the joined network was removed")
            if previous["network"] != "/" else tr("the joined Wi-Fi network was removed")}


def select(native, row):
    """Connect a saved block: the service's own select, then the other blocks enabled again."""
    path = row["path"]
    before = state(native)
    if before[0] not in STEADY:
        raise Refused("the native Wi-Fi connection is still changing; refresh the networks")
    previous = {"state": before[0], "network": before[1], "networks": networks(native)}
    native.check_selection()
    begin(native)
    try:
        # The service disables every other block here. However this ends, they are enabled again.
        request(native, "SelectNetwork", native.dbus.ObjectPath(path))
        wait_connected(native, path)
        raised = settle(native, path, {p: v["enabled"] for p, v in previous["networks"].items()})
    except Exception as exc:
        turned, stopped = isinstance(exc, Rejected), not isinstance(exc, Refused)
        try:
            if stopped:
                native.undoing()   # cancelled, or out of time: the other networks are still put back, at once
            restore(native, previous, wait=not stopped)
        except Exception:
            raise Refused("the selected network did not connect, and the previous Wi-Fi state was not confirmed; "
                          "refresh the networks", "unconfirmed") from None
        done(native)
        if stopped:
            raise
        raise Refused((tr("the network did not accept its saved key") if turned else tr("the selected network did not connect (out of reach?)")) + restored(previous["network"] != "/")) from None
    done(native)
    # A raised priority is written only where the file is provably the service's memory.
    if raised and str(request(native, "Setting")) != "0" and not opens(native) and loaded(native):
        keep(native)
    return None


def forget(native, row):
    """Remove a saved block from the service, and from its file where that takes changes."""
    path = row["path"]
    known = networks(native).get(path)
    kept, reloaded = saving(native)
    if reloaded:
        # The file was read again, so every block is a new object. The same id
        # with the same public name is the selected block; anything else is not.
        again = networks(native).get(path)
        if known is None or again is None or (again["ssid"], again["bssid"]) != (known["ssid"], known["bssid"]):
            raise Refused("the saved networks changed when their file was read again; refresh the networks")
        native.selection = (path, native.observer.version(path))
    request(native, "RemoveNetwork", native.dbus.ObjectPath(path))
    if kept and keep(native):
        return None
    return UNFORGOTTEN[why(native)]


def disconnect(native, row):
    request(native, "Disconnect")
    return None


if __name__ == "__main__":
    # spark-shell on, off and check: `keys PROC FOLDER [DEVICE]` says what a save would do to the file of keys
    # of the service that runs DEVICE (of any, with none); `acl FOLDER` says whether the folder's default ACL is
    # the one spark-shell on sets.
    if len(sys.argv) in (4, 5) and sys.argv[1] == "keys":
        print(keys(sys.argv[2], sys.argv[3], *sys.argv[4:]) or "")
    elif len(sys.argv) == 3 and sys.argv[1] == "acl":
        print({None: "none", OWNER_ONLY: "ours"}.get(default_acl(sys.argv[2]), "other"))
    else:
        raise SystemExit("usage: wifi_live.py keys PROC FOLDER [DEVICE] | acl FOLDER")
