"""Install the verified aspell plugin as the desktop user. Never run a plugin installer."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile


BUNDLE = Path(__file__).resolve().parents[1] / "vendor" / "micro"
PLUGIN = "micro-aspell-plugin-1.3.0"
PLUGIN_SHA = "8447d1828e6606da34bbd2b25212e4707210bf374af94a8aa81e9fbb0a72060d"
SPANISH = "aspell6-es-1.11-2"
SPANISH_SHA = "ad367fa1e7069c72eb7ae37e4d39c30a44d32a6aa73cedccbd0d06a69018afcc"


def checked(filename, expected):
    data = (BUNDLE / filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("checksum")
    return io.BytesIO(data)


def spanish(folder):
    # Void packages aspell and prezip-bin but has no aspell-es. Use the GNU data, never its build scripts.
    with tarfile.open(fileobj=checked(SPANISH + ".tar.bz2", SPANISH_SHA), mode="r:bz2") as archive:
        for name in ("es.dat", "es_affix.dat", "es.multi", "Copyright", "COPYING"):
            (folder / name).write_bytes(archive.extractfile(SPANISH + "/" + name).read())
        words = archive.extractfile(SPANISH + "/es.cwl").read()
    raw = subprocess.run(["prezip-bin", "-d"], input=words, check=True, timeout=20, stdout=subprocess.PIPE)
    subprocess.run(["aspell", "--dict-dir=" + str(folder), "--local-data-dir=" + str(folder), "--lang=es", "--encoding=iso8859-1",
                    "create", "master", "./es.rws"], cwd=folder, input=raw.stdout, check=True, timeout=60)


def render(folder, lang, local_es):
    if lang not in ("en", "es", "pt_BR"):
        raise ValueError("language")
    with zipfile.ZipFile(checked(PLUGIN + ".zip", PLUGIN_SHA)) as archive:
        for name in ("LICENSE", "help/aspell.md"):
            target = folder / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(archive.read(PLUGIN + "/" + name))
        lua = archive.read(PLUGIN + "/aspell.lua").decode()
    # Do not force a permanent gutter with an invisible error on a clean note.
    lua = lua[:lua.index("    -- This is a hack")] + lua[lua.index("    for _, misspell in ipairs(parseOutput(out))"):]
    help_file = folder / "help/aspell.md"
    help_text = help_file.read_text(encoding="utf-8")
    a = help_text.index("When set to")
    b = help_text.index("* `aspell.lang`")
    help_file.write_text((help_text[:a] + "`auto`: markdown, text, .txt.\n\n" +
                          help_text[b:]).replace(" (which is the default)", ""), encoding="utf-8")
    # Upstream auto mode includes source code and skips plain text. Limit auto only.
    rule = "local function prose(b)\n" + """
    if b.Type.Scratch or b.Path == "" then return false end
    -- Only auto checks use this predicate. Explicit spell checking stays available.
    if import("os").Getenv("SPARK_NOTES_FILE") == b.Path then return false end
    local ft = b:FileType()
    return ft == "markdown" or ft == "text" or ft == "txt"
        or (ft == "unknown" and b.Path:lower():match("%.txt$"))
end
"""
    lua = lua.replace("function spellcheck(buf)", rule + "\nfunction spellcheck(buf)")
    lua = lua.replace('check == "auto" and filterModes[buf:FileType()]', 'check == "auto" and prose(buf)')
    lua = lua.replace('"aspell", "lang", ""', '"aspell", "lang", "' + lang + '"')
    if local_es:
        spanish(folder)
        option = 'local options = {"pipe", "--encoding=utf-8"}'
        lua = lua.replace(option, option + """
    if buf.Settings["aspell.lang"] == "es" then
        options[#options + 1] = "--dict-dir=" .. config.ConfigDir .. "/plug/aspell"
        options[#options + 1] = "--local-data-dir=" .. config.ConfigDir .. "/plug/aspell"
    end""")
    (folder / "aspell.lua").write_text(lua, encoding="utf-8")


EXPECTED = {"aspell.lua", "LICENSE", "help", "help/aspell.md", "es.dat", "es_affix.dat",
            "es.multi", "es.rws", "Copyright", "COPYING"}


def manifest(folder):
    files = {}
    for f in folder.rglob("*"):
        rel = str(f.relative_to(folder))
        if rel not in EXPECTED or f.is_symlink() or not (f.is_file() or (rel == "help" and f.is_dir())):
            return None
        files[rel] = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
    return files


def update(action, dest, record, lang, family):
    if any(p.is_symlink() for p in (dest.parent.parent, dest.parent, dest, record)):
        return
    if dest.exists():
        if not record.is_file() or not dest.is_dir():
            return
        prior = manifest(dest)
        if not prior or json.loads(record.read_bytes()) != prior:
            return  # a pre-existing or edited plugin is personal
    if action == "off":
        if dest.is_dir():
            shutil.rmtree(dest)
            print("changed")
        record.unlink(missing_ok=True)
        return
    if action != "on":
        raise ValueError("action")
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    record.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
        folder = Path(staging) / "new"
        folder.mkdir(mode=0o700)
        render(folder, lang, family == "void" and lang == "es")
        files = manifest(folder)
        if not files:
            raise ValueError("files")
        if dest.exists() and manifest(dest) == files:
            return
        backup = Path(staging) / "old"
        with tempfile.NamedTemporaryFile(dir=record.parent, delete=False) as f:
            f.write(json.dumps(files, sort_keys=True).encode())
        try:
            if dest.exists():
                if not record.is_file() or json.loads(record.read_bytes()) != manifest(dest):
                    return
                dest.rename(backup)
            try:
                folder.rename(dest)
                os.replace(f.name, record)
            except OSError:
                if dest.exists() and manifest(dest) == files:
                    dest.rename(folder)
                if backup.exists():
                    backup.rename(dest)
                raise
        finally:
            Path(f.name).unlink(missing_ok=True)
        print("changed")


if __name__ == "__main__":
    try:
        update(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5])
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile):
        sys.exit(1)
