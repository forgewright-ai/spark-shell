#!/usr/bin/env python3
"""shell_lint.py -- two things a POSIX sh gets wrong in silence, found before a review does.

Reads every tracked sh file (a .sh name, or a first line that runs sh) and fails on:

  order   `cmd < "$file" 2>/dev/null`: the shell opens the file before it turns stderr
          away, so a file that is gone prints "No such file" all the same (#93). Write
          `cmd 2>/dev/null < "$file"`, or `{ cmd < "$file"; } 2>/dev/null`.
  ten     a descriptor of 10 or more written in a redirection (`12>&-`, `<&10`): dash
          reads one digit only, so `12>&-` is the word 12 and a redirection of stdout.
          Close or move such a descriptor from Python, or keep to 3 to 9.

A comment's text is not read; a quoted word's is, since a $( ) inside it holds real redirections. `</dev/null 2>/dev/null` opens nothing that can be missing
and passes. A line that must keep its form says why and ends with `# shell_lint: keep`.
"""
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DQ = r'''"(?:[^"$\\]|\\.|\$(?!\()|\$\((?:[^()"]|"[^"]*")*\))*"'''   # a double-quoted word, a $( ) with its own quotes inside it
WORD = r"(?:" + DQ + r"""|'[^']*'|[^\s"'<>|;&()]+)"""
OTHER = r"(?:\s*(?:[013-9]?>>?|[013-9]?>&|<&)\s*" + WORD + r")*"   # other redirections between the two: they change nothing of the order
ORDER = re.compile(r"(?<![<&\d])<\s*(?!<|&|\(|/dev/null\b)" + WORD + OTHER + r"\s+2>\s*/dev/null")
TEN = re.compile(r"(?:(?:^|(?<=[\s;(]))[1-9]\d+[<>](?!=)|[<>]&[1-9]\d+\b)")
KEEP = "# shell_lint: keep"
SHEBANG = re.compile(r"^#!\s*(?:/usr/bin/env\s+)?(?:/\S*/)?(?:sh|dash)\b")


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def is_sh(path):
    """A .sh name, the entry file, or a first line that runs sh; never bash's own scripts by another name."""
    try:
        with open(os.path.join(REPO, path), "rb") as f:
            first = f.readline(200).decode("utf-8", "replace")
    except OSError:
        return False
    if first.startswith("#!"):
        return bool(SHEBANG.match(first))
    return path.endswith(".sh")


def code(line):
    """The line without a trailing comment: a `#` at the start or after a blank, outside quotes."""
    quote = ""
    for i, c in enumerate(line):
        if quote:
            if c == quote and (quote == "'" or line[i - 1] != "\\"):
                quote = ""
        elif c in "\"'":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t;"):
            return line[:i]
    return line


def findings(text):
    """(line number, rule, the line) for each finding in a file's text."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.rstrip().endswith(KEEP):
            continue
        body = code(line)
        if ORDER.search(body):
            found.append((n, "order", line.strip()))
        if TEN.search(body):
            found.append((n, "ten", line.strip()))
    return found


SELF = (
    ('tr a b < "$f" 2>/dev/null', ["order"]),
    ("read -r a < $f 2>/dev/null || :", ["order"]),
    ('tr a b 2>/dev/null < "$f"', []),
    ('{ tr a b < "$f"; } 2>/dev/null', []),
    ("spark help </dev/null 2>/dev/null | grep x", []),
    ("cat <<EOF 2>/dev/null", []),
    ("xargs grep -oE '/usr/bin/[^<]+' 2>/dev/null", []),
    ("exec 12>&-", ["ten"]),
    ("exec 3<&10", ["ten"]),
    ("exec 9>&-", []),
    ('[ "$n" -lt 10 ] && x=$((n + 12)) > "$out"', []),
    ("awk '$3>=10 && $4<12'", []),
    ("[ \"$(t bat)\" = \"<span foreground='#aaaaaa'>10</span>\" ]", []),
    ('tr a b < "/proc/$(cat "$lock" 2>/dev/null)/environ" 2>/dev/null', ["order"]),
    ('expand -t 4 < "$TMP/raw" > "$TMP/txt" 2>/dev/null', ["order"]),
    ('done < "$TMP/pkgs" >> "$TMP/files" 2>/dev/null', ["order"]),
    ('expand -t 4 2>/dev/null < "$TMP/raw" > "$TMP/txt"', []),
    ('x=$(cat "$a" 2>/dev/null); read -r b < "$c"', []),
    ('cmd < "$a" 2>"$log"', []),
    ("# cmd < file 2>/dev/null", []),
    ("exec 12>&-   # shell_lint: keep", []),
)


def self_test():
    bad = 0
    for line, want in SELF:
        got = [rule for _, rule, _ in findings(line)]
        if got != want:
            print("FAIL shell_lint's own case %r: wanted %s, got %s" % (line, want, got))
            bad += 1
    return bad


def main():
    bad = self_test()
    files = [p for p in tracked() if is_sh(p)]
    if len(files) < 50:
        print("FAIL shell_lint: only %d sh files found; the list is wrong" % len(files))
        bad += 1
    for path in files:
        with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as f:
            for n, rule, line in findings(f.read()):
                print("FAIL %s:%d: %s: %s" % (path, n, rule, line[:160]))
                bad += 1
    if bad:
        print("shell_lint: %d finding%s. order: put 2>/dev/null before the <. ten: no descriptor of 10 or more in sh." % (bad, "" if bad == 1 else "s"))
        return 1
    print("ok shell_lint: %d sh files, no redirection after its file's open, no descriptor of 10 or more" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
