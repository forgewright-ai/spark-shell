"""Tie asset evidence to the reviewed bytes. Rendering does not establish license terms."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

RECORD = Path(__file__).with_name("release_origins.json")
GALLERY = "https://github.com/forgewright-ai/spark-shell-gallery/blob/"
CINEMATIC = {"atlas-awakening", "mars-conquest", "the-late-edition", "the-pilgrims-vow", "the-sounding-gate"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def group(path):
    if path.startswith("asset/boot/"):
        return "boot"
    if Path(path).parent == Path("asset") and Path(path).name.startswith(("logo", "favicon")):
        return "mark"
    if path == "asset/chime.wav":
        return "chime"
    if path.startswith("gallery/animation/"):
        return "transition"
    if path.startswith("gallery/wallpaper/"):
        return "wallpaper drawing" if path.endswith(".svg") else "wallpaper fallback"
    if path.startswith("gallery/theme/"):
        return "palette"
    if path.startswith("gallery/family/"):
        return "pairing"
    if path.startswith("gallery/core/"):
        work = path.split("/")[2]
        if work in CINEMATIC:
            return "cinematic setting" if path.endswith((".env", ".json")) else "cinematic media"
        if work in {"harbor", "meadowlark", "nightswim"}:
            return "gallery variant"
        return "local setting"
    raise ValueError("review asset: " + path)


def check_render(record, outputs):
    digest = hashlib.sha256(json.dumps(outputs, sort_keys=True).encode()).hexdigest()
    require(digest == record["allSha256"], "review transition renders")


def annotate(files, base, notice):
    evidence = json.loads(RECORD.read_bytes())
    render = evidence["render"]
    gallery, exhibition = evidence["gallery"], evidence["exhibitions"]
    outputs = {}
    differences = render["differentBySourceSha256"]
    used = set()
    redraw = {}
    generator = "lib/animation.py"
    require(files[generator]["blob"] == base[generator], "review the transition generator")
    for path, row in files.items():
        if row["kind"] != "asset":
            continue
        require(base.get(path) == row["blob"], "review changed asset: " + path)
        kind = row["originGroup"] = group(path)
        if kind == "transition":
            _, _, piece, name, output = path.split("/")
            palette = f"gallery/theme/{name}.env"
            actual = outputs[path] = differences.get(row["sha256"], row["sha256"])
            row["render"] = dict(generator=generator, generatorSha256=files[generator]["sha256"],
                                 palette=palette, paletteSha256=files[palette]["sha256"],
                                 piece=piece, output=output, sha256=actual, matches=actual == row["sha256"])
            if not row["render"]["matches"]:
                used.add(row["sha256"])
                redraw[path] = row["sha256"]
                row["render"].update(redrawCommit=render["redraw"]["commit"], redrawSha256=redraw[path])
        elif kind == "wallpaper drawing":
            header = Path(path).read_text().splitlines()[0]
            require("(MIT, the repository's license)" in header, "check wallpaper header: " + path)
            row.update(license="MIT", declaration=header, noticeSha256=notice, evidence="file header")
        elif kind == "wallpaper fallback":
            row["sameNameDrawing"] = str(Path(path).with_suffix(".svg"))
        elif kind == "palette":
            row["upstreamClaim"] = Path(path).read_text().splitlines()[0]
        elif kind == "gallery variant":
            key = "themes/" + path.removeprefix("gallery/core/")
            url = GALLERY + gallery["revision"] + "/" + key
            if key in gallery["exact"]:
                blob = gallery["exact"][key]
                require(blob == row["blob"], "changed gallery import: " + path)
                row.update(originGroup="gallery import", upstreamPath=key, upstreamBlob=blob,
                           relatedSource=url, license="MIT", noticeSha256=notice, evidence="gallery-v3")
            elif key in gallery["edits"]:
                edit = gallery["edits"][key]
                data = Path(path).read_bytes()
                original = data.replace(edit["after"].encode(), edit["before"].encode())
                blob = subprocess.check_output(["git", "hash-object", "--stdin"], input=original).decode().strip()
                require(original != data and blob == edit["upstreamBlob"], "review gallery edit: " + path)
                row.update(relatedSource=url, edit=edit, noticeSha256=notice)
        elif kind.startswith("cinematic"):
            key = "works/" + path.removeprefix("gallery/core/")
            if key in exhibition["exact"]:
                require(exhibition["exact"][key] == row["blob"], "changed exhibition: " + path)
                row["exhibitionMatch"] = GALLERY + exhibition["revision"] + "/" + key
    require(used == differences.keys(), "unmatched transition evidence")
    check_render(render, outputs)
    check_render(render["redraw"], redraw)
    return {k: v for k, v in render.items() if k != "differentBySourceSha256"}


def measured(root):
    return {"gallery/animation/" + str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*.gif")}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: release_assets.py REFERENCE_DIRECTORY REDRAW_DIRECTORY")
    record = json.loads(RECORD.read_bytes())["render"]
    primary, alternate = map(measured, map(Path, sys.argv[1:]))
    check_render(record, primary)
    check_render(record["redraw"], alternate)
    shipped = measured(Path("gallery/animation"))
    require(primary | alternate == shipped, "renders differ from the shipped transitions")
    require(set(alternate) == {k for k in primary if primary[k] != shipped[k]}, "unexpected redraw set")
    print("matched", len(primary) - len(alternate), "reference renders and", len(alternate), "flight redraws")
