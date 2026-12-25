#!/usr/bin/env python3
"""netowner.py wifi IFACE | wired | unmanaged -- what holds a network interface now, read from the machine; never what is
only installed. Held means any of: the interface is associated or has an address, whoever did it; an ifupdown stanza
names it (interfaces.d and every sourced file too); networkd says it configures it; NetworkManager, iwd, connman or
wicked runs; wpa_supplicant runs for that interface (one with no interface is idle); dhcpcd runs and is not kept off it.
What cannot be read is held. The security reviewer's terms for the wi-fi step (src/devices.sh wifi_holder).

  wifi IFACE   the holder's name, or nothing when nothing holds it
  wired        IFACE<tab>HOLDER per wired link something holds
  unmanaged    the file that already sets NetworkManager's unmanaged-devices, or nothing; our own file is not one

SPARK_SHELL_ROOT prefixes /etc and /run, SPARK_SHELL_SYS /sys, SPARK_SHELL_PROC /proc (the tests' stand-ins)."""
import fnmatch
import glob
import os
import re
import subprocess
import sys

ROOT = os.environ.get("SPARK_SHELL_ROOT", "")
SYS = os.environ.get("SPARK_SHELL_SYS", "/sys")
PROC = os.environ.get("SPARK_SHELL_PROC", "/proc")
OURS = "spark-shell-wired.conf"   # lib/step_root.sh writes it
UNKNOWN = "unknown"   # held, by nothing this can name


class Unread(Exception):
    """something that decides could not be read: held"""


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise Unread(path) from e


def processes():
    """[(comm, argv)] of every process; Unread when none can be listed"""
    try:
        pids = [p for p in os.listdir(PROC) if p.isdigit()]
    except OSError as e:
        raise Unread(PROC) from e
    # /proc mounted hidepid, or pid 1 another account's to read: other accounts' processes are not all listed, so a
    # manager may run unseen. Cannot tell is held
    try:
        open(f"{PROC}/1/cmdline", "rb").read()
    except OSError as e:
        raise Unread(f"{PROC}/1") from e
    out = []
    for pid in pids:
        try:
            comm = read(f"{PROC}/{pid}/comm")
            raw = open(f"{PROC}/{pid}/cmdline", "rb").read()
        except (OSError, Unread):
            continue   # ended meanwhile, or another account's: its name is still in comm where it could be read
        if comm is None:
            continue
        argv = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        out.append((comm.strip(), argv))
    return out


def stanza_files():
    """/etc/network/interfaces and every file it sources, interfaces.d always among them"""
    seen, todo = [], [f"{ROOT}/etc/network/interfaces"] + sorted(glob.glob(f"{ROOT}/etc/network/interfaces.d/*"))
    while todo:
        path = todo.pop(0)
        if path in seen or os.path.isdir(path):
            continue
        seen.append(path)
        text = read(path)
        for line in (text or "").splitlines():
            words = line.split()
            if len(words) >= 2 and words[0] == "source":
                todo += sorted(glob.glob(ROOT + words[1] if words[1].startswith("/") else f"{ROOT}/etc/network/{words[1]}"))
            elif len(words) >= 2 and words[0] == "source-directory":
                d = ROOT + words[1] if words[1].startswith("/") else f"{ROOT}/etc/network/{words[1]}"
                todo += sorted(p for p in glob.glob(f"{d}/*") if re.fullmatch(r"[A-Za-z0-9_-]+", os.path.basename(p)))
    return seen


def ifupdown_names(iface):
    for path in stanza_files():
        for line in (read(path) or "").splitlines():
            words = line.split("#", 1)[0].split()
            if not words:
                continue
            if words[0] in ("iface", "mapping") and len(words) >= 2 and fnmatch.fnmatch(iface, words[1]):
                return True
            if (words[0] == "auto" or words[0].startswith("allow-")) and any(fnmatch.fnmatch(iface, w) for w in words[1:]):
                return True
    return False


def networkd_holds(iface, procs):
    if not any(c == "systemd-network" or c == "systemd-networkd" for c, _ in procs):
        return False
    try:
        run = subprocess.run(["networkctl", "list", "--no-legend", "--no-pager", iface], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unread("networkctl") from e
    if run.returncode != 0:
        raise Unread("networkctl")
    for line in run.stdout.splitlines():
        w = line.split()
        if len(w) >= 5 and w[1] == iface:
            return w[4] not in ("unmanaged", "linger")
    return False


def wpa_holds(iface, procs):
    for comm, argv in procs:
        if comm != "wpa_supplicant":
            continue
        for i, a in enumerate(argv):
            if a == "-i" and argv[i + 1:i + 2] == [iface] or a == "-i" + iface:
                return True
    for d in (f"{ROOT}/run/wpa_supplicant", f"{ROOT}/var/run/wpa_supplicant"):
        if os.path.exists(f"{d}/{iface}"):
            return True
    return False


def dhcpcd_holds(iface, procs):
    runs = [argv for comm, argv in procs if comm == "dhcpcd" or comm.startswith("dhcpcd")]
    if not runs:
        return False
    named, everyone = set(), False
    for argv in runs:
        words = [a for a in argv[1:] if not a.startswith("-") and not a.startswith("[") and a != "dhcpcd:"]
        title = argv[:1] == ["dhcpcd:"] or (argv and argv[0].startswith("dhcpcd:"))
        if title:   # a process title, as dhcpcd 9 sets it: dhcpcd: [manager] [ip4] [ip6] or dhcpcd: eth0 [ip4]
            joined = " ".join(argv)
            if "[manager]" in joined or "[master]" in joined:
                everyone = True
            words = [w for w in joined.replace("dhcpcd:", " ").split() if not w.startswith("[") and not w.startswith("-")]
        if words:
            named.update(words)
        elif not title:
            everyone = True
    if iface in named:
        return True
    if not everyone:
        return False
    conf = read(f"{ROOT}/etc/dhcpcd.conf") or ""
    deny, allow = [], None
    for line in conf.splitlines():
        w = line.split("#", 1)[0].split()
        if w[:1] == ["denyinterfaces"]:
            deny += w[1:]
        elif w[:1] == ["allowinterfaces"]:
            allow = (allow or []) + w[1:]
    if any(fnmatch.fnmatch(iface, p) for p in deny):
        return False
    if allow is not None and not any(fnmatch.fnmatch(iface, p) for p in allow):
        return False
    return True


def addressed(iface):
    """associated (an up link) or an address of global scope"""
    state = (read(f"{SYS}/class/net/{iface}/operstate") or "").strip()
    if state in ("up", "dormant"):
        return True
    try:
        run = subprocess.run(["ip", "-o", "addr", "show", "dev", iface, "scope", "global"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unread("ip") from e
    if run.returncode != 0:
        if not os.path.exists(f"{SYS}/class/net/{iface}"):
            return False
        raise Unread("ip")
    return any(len(line.split()) > 3 for line in run.stdout.splitlines())


def holder(iface, wifi):
    """the name of what holds IFACE, or None"""
    try:
        procs = processes()
        names = {c for c, _ in procs}
        if "NetworkManager" in names:
            return "NetworkManager"
        if wifi and "iwd" in names:
            return "iwd"
        if "connmand" in names:
            return "connman"
        if names & {"wickedd", "wickedd-nanny", "wicked"}:
            return "wicked"
        if ifupdown_names(iface):
            return "ifupdown"
        if networkd_holds(iface, procs):
            return "systemd-networkd"
        if wpa_holds(iface, procs):
            return "wpa_supplicant"
        if dhcpcd_holds(iface, procs):
            return "dhcpcd"
        if addressed(iface):
            return UNKNOWN
        return None
    except Unread:
        return UNKNOWN


def wired():
    out = []
    for d in sorted(glob.glob(f"{SYS}/class/net/*")):
        name = os.path.basename(d)
        if os.path.exists(f"{d}/device") and not os.path.isdir(f"{d}/wireless") and (read(f"{d}/type") or "").strip() == "1":
            h = holder(name, False)
            if h:
                out.append((name, h))
    return out


def unmanaged():
    files = [f"{ROOT}/etc/NetworkManager/NetworkManager.conf"] + sorted(glob.glob(f"{ROOT}/etc/NetworkManager/conf.d/*.conf"))
    for path in files:
        if os.path.basename(path) == OURS:
            continue
        try:
            text = read(path)
        except Unread:
            return path   # cannot tell: as if it set it
        if text and re.search(r"^\s*unmanaged-devices\s*=", text, re.M):
            return path
    return ""


def main(argv):
    if argv[:1] == ["wifi"] and len(argv) == 2:
        print(holder(argv[1], True) or "")
    elif argv == ["wired"]:
        for name, h in wired():
            print(f"{name}\t{h}")
    elif argv == ["unmanaged"]:
        print(unmanaged())
    else:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
