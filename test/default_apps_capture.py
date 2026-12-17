#!/usr/bin/env python3
"""default_apps_capture.py -- what Firefox or Thunderbird sends on its own from the profile spark-shell makes.

  sudo python3 -I test/default_apps_capture.py firefox|thunderbird [SECONDS]

Rule 7 of the default apps (#a5-browser-mail): in a container that is thrown away (.github/workflows/default-apps.yml, at
each release), as root with tcpdump and tshark. It makes the profile as `on` does, starts the app headless for a plain user, touches
nothing for SECONDS (200) and reads every packet of every interface, name lookups and UDP included. Each name asked for
must be in NAMED with its reason, and each address talked to must come from a name asked for; else it fails and says which.

A family may ship a page of its own, left as it is and set aside here: Fedora's Firefox has start.fedoraproject.org as
its home page and as a pinned shortcut, whose picture a new tab loads. That page loads from Fedora's sites, its forum's
pictures and a content network.
"""
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

TREE = Path(__file__).resolve().parent.parent
NAMED = {
    r"firefox\.settings\.services\.mozilla\.com|firefox-settings-attachments\.cdn\.mozilla\.net|thunderbird-settings\.thunderbird\.net|content-signature-2\.cdn\.mozilla\.net":
        "Remote Settings: certificate revocation and the lists of harmful add-ons and sites, with their signatures",
    r"safebrowsing\.googleapis\.com|shavar\.services\.mozilla\.com|tracking-protection\.cdn\.mozilla\.net": "the lists that warn of harmful sites and of trackers",
    r"detectportal\.firefox\.com|firefox-portal-detection\.com|ipv4only\.arpa|example\.org|cloudflare-dns\.com":
        "is there a login page or a network at all: the captive portal check and the network check beside it (the last two names are only looked up)",
    r"aus5\.mozilla\.org|update\.googleapis\.com|(www|dl)\.google\.com|edgedl\.me\.gvt1\.com|ciscobinary\.openh264\.org":
        "the browser's video parts: Mozilla names the versions, Google gives Widevine from one of three hosts (Netflix, Disney+ and Spotify need it) and Cisco the OpenH264 codec",
    r"push\.services\.mozilla\.com": "push, which tells Remote Settings of a change",
}


def reason(name):
    return next((why for host, why in NAMED.items() if re.fullmatch(host, name)), None)


def fields(capture, only, *names):
    said = subprocess.run(["tshark", "-n", "-r", capture, "-Y", only, "-T", "fields", "-E", "separator=/t",
                           "-E", "occurrence=a", *[w for n in names for w in ("-e", n)]], capture_output=True, text=True)
    if said.returncode:
        sys.exit("capture: tshark cannot read it: " + said.stderr[-400:])
    return [line.split("\t") for line in said.stdout.splitlines()]


def profile(app, user):
    state = Path(user.pw_dir, "state")
    state.mkdir(mode=0o700)
    os.chown(state, user.pw_uid, user.pw_gid)
    said = subprocess.run(["python3", "-I", str(TREE / "lib/default_apps.py"), "make", app, f"--home={user.pw_dir}",
                           f"--state={state}", f"--data={TREE / 'template/default-apps'}", "--root=/", "--bg=#282a36",
                           "--fg=#f8f8f2", "--accent=#bd93f9"], capture_output=True, text=True, user=user.pw_uid,
                          group=user.pw_gid, env={"PATH": os.environ["PATH"]})
    print("the profile:", said.stdout.strip(), said.stderr.strip())
    if json.loads(said.stdout)["did"] != "made":
        sys.exit("capture: no profile was made")


def familys_page_aside(user):
    """Firefox's own home page and no pinned shortcut, whatever the family ships."""
    page = next(Path(user.pw_dir).glob(".mozilla/firefox/*/prefs.js")).with_name("user.js")
    page.write_text('user_pref("browser.startup.homepage", "about:home");\nuser_pref("browser.newtabpage.pinned", "[]");\n')
    os.chown(page, user.pw_uid, user.pw_gid)


def own_addresses():
    """This machine's addresses on the way out; nothing is sent."""
    found = set()
    for family, far in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):
        with socket.socket(family, socket.SOCK_DGRAM) as probe:
            try:
                probe.connect((far, 9))
                found.add(probe.getsockname()[0])
            except OSError:
                pass   # no way out over this family
    return found


def run(app, user, seconds, capture):
    program = next(p for p in map(shutil.which, (app, app + "-esr")) if p)
    # tcpdump, as tshark's own recorder asks for a capability no container is given
    with open(capture + ".said", "w") as said:
        watch = subprocess.Popen(["tcpdump", "-n", "-p", "-U", "-Z", "root", "-i", "any", "-w", capture], stdout=said, stderr=said)
    time.sleep(5)
    if watch.poll() is not None:
        sys.exit("capture: nothing records: " + Path(capture + ".said").read_text()[-400:])
    home = {"HOME": user.pw_dir, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    with open(capture + ".log", "w") as log:
        opened = subprocess.Popen([program, "--headless"], env=home, cwd=user.pw_dir, user=user.pw_uid, group=user.pw_gid,
                                  stdout=log, stderr=log, start_new_session=True)
    time.sleep(seconds)
    lived = opened.poll() is None
    if lived:
        os.killpg(opened.pid, signal.SIGTERM)
    time.sleep(5)
    watch.send_signal(signal.SIGINT)
    watch.wait(30)
    if not lived:
        sys.exit("capture: the app ended by itself: " + Path(capture + ".log").read_text()[-600:])


def judge(capture):
    asked = {n.rstrip(".") for q, in fields(capture, "dns.flags.response == 0", "dns.qry.name") for n in q.split(",") if n}
    greeted = {n for q, in fields(capture, "tls.handshake.extensions_server_name", "tls.handshake.extensions_server_name") for n in q.split(",") if n}
    known = {a for row in fields(capture, "dns.flags.response == 1", "dns.a", "dns.aaaa") for cell in row for a in cell.split(",") if a}
    asks = fields(capture, "dns.flags.response == 0", "ip.src", "ip.dst", "ipv6.src", "ipv6.dst")
    near = {a for row in asks for a in row if a} | own_addresses()   # this machine and its resolver
    talked = {a for row in fields(capture, "(tcp.flags.syn == 1 and tcp.flags.ack == 0) or (udp and not dns)", "ip.dst", "ipv6.dst") for a in row if a}
    bad = 0
    for name in sorted(asked | greeted):
        why = reason(name)
        bad += not why
        print(f"{'ok  ' if why else 'FAIL'} {name}  {why or 'no reason is written down for it'}")
    for address in sorted(talked - known - near):
        if address.startswith(("127.", "224.", "239.", "255.")) or address in ("::1",) or address.startswith("ff0"):
            continue
        bad += 1
        print(f"FAIL {address}  talked to, and no name asked for gave it")
    if not asked:
        bad += 1
        print("FAIL nothing at all was asked for: the capture did not see the app")
    return bad


def main():
    app, seconds = sys.argv[1], int((sys.argv[2:] or ["200"])[0])
    if os.environ.get("SPARK_SHELL_FENCE") != "ci" or os.getuid():
        sys.exit("capture: only as root in a container that is thrown away (SPARK_SHELL_FENCE=ci)")
    user = pwd.getpwnam("ada")
    profile(app, user)
    if app == "firefox":
        familys_page_aside(user)
    with tempfile.TemporaryDirectory() as scratch:
        capture = scratch + "/all.pcap"
        run(app, user, seconds, capture)
        bad = judge(capture)
    print(f"{app}: {seconds} s after its first start, nothing touched: {'every request named' if not bad else f'{bad} not named'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
