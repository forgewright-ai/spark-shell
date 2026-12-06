#!/usr/bin/env python3
"""lang_pics.py TREE OUT dialog=F bar=F winpad=F -- home, settings, a page, language & region and the bar, in English and in Spanish."""
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desk import Desktop, fenced  # noqa: E402
from journeys import open_home  # noqa: E402

VIEWS = [("home", None), ("settings", "settings"), ("theme", "theme"), ("power", "power"), ("clock", "clock"), ("language", "language")]


def main():
    fenced(whole=True)
    tree, out = sys.argv[1], Path(sys.argv[2])
    builds = dict(a.split("=", 1) for a in sys.argv[3:])
    for lang in ("en", "es"):
        where = out / lang
        shutil.rmtree(str(where), ignore_errors=True)
        where.mkdir(parents=True)
        d = Desktop(tree, builds, where / "desk", config=(("LANG_UI", lang),), screens=((1920, 1080, "normal"),))
        try:
            d.start()
            open_home(d, "5")
            for name, view in VIEWS:
                if view == "settings":   # the list: down five places from the top, then Enter
                    d.shell("desktop", "home", "reload") if False else None
                    for _ in range(5):
                        d.key("-k", "Down")
                    d.key("-k", "Return")
                elif view:
                    d.shell("desktop", "home", view)
                time.sleep(3)
                got = d.sh("grim", str(out / ("%s-%s.png" % (name, lang))), seconds=30)
                print(lang, name, got.returncode, got.stderr.strip()[:100])
        finally:
            (where / "said.txt").write_text("\n".join(d.said) + "\n")
            d.stop()


if __name__ == "__main__":
    main()
