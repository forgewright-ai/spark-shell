#!/usr/bin/env python3
"""Pictures of Firefox and Thunderbird beside home, on a whole headless desktop: a dark theme, a light one, and after a
change of theme and a restart. And light or dark as the app itself sees it. A proof, never merged.

  python3 -I test/default_apps_pictures.py TREE OUT DIALOG
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from default_apps_proof import Marionette   # noqa: E402
from desk import Desktop, fenced   # noqa: E402

APPS = {"firefox": ("firefox", ["about:newtab"]), "thunderbird": ("thunderbird", [])}
SCHEME = """return {dark: matchMedia("(prefers-color-scheme: dark)").matches,
  bar: getComputedStyle(document.querySelector("#navigator-toolbox, #unifiedToolbar, #spacesToolbar")).backgroundColor,
  managed: Services.policies.status, rows: Services.prefs.getIntPref("browser.tabs.inTitlebar", -1)};"""


def grim(desk, name):
    subprocess.run(["grim", str(desk.out / (name + ".png"))], env=desk.env, check=True, timeout=30)


def launch(desk, app, *args):
    program, words = APPS[app]
    log = open(desk.out / (app + ".log"), "ab")
    return subprocess.Popen([program, *args, *([] if args else words)], env={**desk.env, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"},
                            cwd=str(desk.home), stdout=log, stderr=log, start_new_session=True)


def end(proc):
    os.killpg(proc.pid, signal.SIGTERM)
    proc.wait(30)
    time.sleep(2)


def picture(desk, app, name):
    desk.sway("workspace 3")
    proc = launch(desk, app)
    desk.until(lambda: next((w for w in desk.windows() if app in str(w.get("app_id")).lower()), None), app + "'s window", 90)
    time.sleep(15)
    grim(desk, f"{name}-{app}")
    end(proc)


def scheme(desk, app, theme):
    proc = launch(desk, app, "--marionette", "--remote-allow-system-access")
    line = Marionette()
    line.ask("WebDriver:NewSession")
    line.ask("Marionette:SetContext", value="chrome")
    print("SCHEME", theme, app, json.dumps(line.ask("WebDriver:ExecuteScript", script=SCHEME, args=[])["value"]), flush=True)
    line.sock.close()
    end(proc)


def seed_lives(desk, app, step):
    """Which of our settings the app no longer has in its prefs.js after a start."""
    seed = json.loads((Path(sys.argv[1]) / f"template/default-apps/{app}.json").read_text())
    root = desk.home / {"firefox": ".mozilla/firefox", "thunderbird": ".thunderbird"}[app] / "spark-shell.default"
    now = (root / "prefs.js").read_text()
    print("SEED", app, step, "gone:", [k for g in ("look", "privacy", "requests_off") for k in seed[g] if f'"{k}"' not in now], flush=True)


def home(desk, name):
    desk.sway("workspace 1")
    desk.shell("desktop", "home")
    desk.until(lambda: (desk.dialog() or {}).get("visible"), "home", 40)
    time.sleep(5)
    grim(desk, f"{name}-home")


def settings(desk):
    """Settings > theme, its interface page and its apps page, by the keys."""
    desk.sway("workspace 1")
    desk.shell("desktop", "home", "theme")
    desk.until(lambda: (desk.dialog() or {}).get("visible"), "the theme page", 40)
    time.sleep(8)
    grim(desk, "4-theme")
    for step, keys in (("4-theme-interface", ["Down"] * 5 + ["Return"]), ("4-theme-at-apps", ["Escape", "Down"]),
                       ("4-theme-apps", ["Return"]), ("4-theme-apps-off", ["Down", "Return"])):
        for key in keys:
            desk.key("-k", key)
            time.sleep(1.5)
        time.sleep(4)
        grim(desk, step)


def main():
    fenced()
    tree, out, dialog = sys.argv[1:4]
    desk = Desktop(tree, {"dialog": dialog}, out, screens=((1600, 1000, "normal"),),
                   config=(("DESKTOP_BROWSER", "yes"), ("DESKTOP_MAIL", "yes"), ("THEME", "dracula")))
    (desk.home / "root/usr").symlink_to("/usr")
    del desk.env["SPARK_SHELL_FONT_URL"]
    try:
        desk.start()
        desk.shell("theme", "dracula")   # its wallpaper over the harness's plain green
        print((desk.out / "on.log").read_text()[-1500:], flush=True)
        for step, theme in (("1-dark", "dracula"), ("2-light", "catppuccin-latte"), ("3-changed", "everforest-dark")):
            if step != "1-dark":
                print(desk.shell("theme", theme).stdout[-400:], flush=True)
            print("PORTAL", theme, desk.sh("gsettings", "get", "org.gnome.desktop.interface", "color-scheme").stdout.strip(),
                  desk.sh("gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop", "--object-path",
                          "/org/freedesktop/portal/desktop", "--method", "org.freedesktop.portal.Settings.ReadOne",
                          "org.freedesktop.appearance", "color-scheme").stdout.strip(), flush=True)
            home(desk, step)
            for app in APPS:
                picture(desk, app, step)
                seed_lives(desk, app, step)
        settings(desk)
        print("AFTER THE SWITCH", desk.shell("theme", "thunderbird").stdout.strip(), flush=True)
        desk.shell("theme", "thunderbird", "on")
        for app in APPS:   # last: the driver puts every setting it touched back to the app's default as it ends
            scheme(desk, app, "everforest-dark")
            seed_lives(desk, app, "after the driver")
        print("ROWS", desk.shell("theme", "firefox").stdout.strip(), "|", desk.shell("theme", "thunderbird").stdout.strip())
        print("LINKS", (desk.home / ".local/share/applications/mimeapps.list").read_text())
        print("POLICIES", desk.sh("sh", "-c", "find / -name policies.json -not -path '/proc/*' 2>/dev/null").stdout or "none")
    finally:
        desk.stop()


if __name__ == "__main__":
    main()
