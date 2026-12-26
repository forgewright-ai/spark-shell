#!/usr/bin/env python3
"""Every line .github/workflows/ci.yml looks for in a proof's output is one a test prints.

ci.yml's touch job greps its proofs' logs for their "ok" lines by name (for line in "NAME" ...; do). It runs after the
pins, so a case renamed on a branch hid until they were green (v0.243, 2026-12-26). Here the names are held against the
words the tests pass to a call: a constant, or one with values filled in, where any text may stand. A docstring or a
comment prints nothing and does not count. Of a name with a value in it, only the words before the value are held."""
import ast
from pathlib import Path
import re
import sys

ANY = None   # a value filled in as the test runs


def pieces(node, said):
    """What an expression prints, as the texts it is made of and ANY between them; a list for each way it can go. SAID
    holds the texts each variable was given anywhere in the file."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [[node.value]]
    if isinstance(node, ast.Name):
        return said.get(node.id) or [[ANY]]
    if isinstance(node, ast.FormattedValue):
        return pieces(node.value, said)
    if isinstance(node, ast.IfExp):
        return pieces(node.body, said) + pieces(node.orelse, said)
    if isinstance(node, ast.JoinedStr):
        return joined([pieces(v, said) for v in node.values])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return joined([pieces(node.left, said), pieces(node.right, said)])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
        texts = re.split(r"%(?:\(\w+\))?[-#0 +]*\d*(?:\.\d+)?[a-zA-Z]", node.left.value)
        given = node.right.elts if isinstance(node.right, ast.Tuple) else [node.right]
        row = [[[texts[0]]]]
        for i, text in enumerate(texts[1:]):
            row += [pieces(given[i], said) if len(given) == len(texts) - 1 else [[ANY]], [[text]]]
        return joined(row)
    return [[ANY]]


def joined(row):
    """Each way of one part after each way of the next; a part of more than 8 ways is ANY."""
    out = [[]]
    for ways in row:
        ways = ways if len(ways) <= 8 else [[ANY]]
        out = [a + b for a in out for b in ways]
        if len(out) > 64:
            return [[ANY]]
    return out


def starts(name, way):
    """Whether a line printed so can start with NAME: at least 12 of its letters written out in the test."""
    def walk(rest, i, written):
        if not rest:
            return written >= min(12, len(name))
        if i == len(way):
            return False
        text = way[i]
        if text is ANY:
            return any(walk(rest[k:], i + 1, written) for k in range(len(rest) + 1))
        if rest.startswith(text):
            return walk(rest[len(text):], i + 1, written + len(text))
        return text.startswith(rest) and written + len(rest) >= min(12, len(name))
    return walk(name, 0, 0)


def printed(source):
    tree, said, ways = ast.parse(source), {}, []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            texts = [w for w in pieces(node.value, {}) if any(t for t in w if t is not ANY)]
            said[node.targets[0].id] = (said.get(node.targets[0].id, []) + texts)[:8]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for arg in node.args:
                ways += [w for w in pieces(arg, said) if any(t for t in w if t is not ANY)]
    return ways


def names(workflow):
    return [n for m in re.finditer(r"\bfor line in ((?:\s*\\?\s*\"[^\"]*\")+)\s*; do", workflow) for n in re.findall(r'"([^"]*)"', m[1])]


def missing(workflow, sources):
    ways = [w for s in sources for w in printed(s)]
    return [n for n in names(workflow) if not any(starts(n, w) for w in ways)]


def own_cases():
    flow = 'for line in "a tap on a task row opens its page" \\\n   "two of 3 rows are lit now"; do\n'
    old, new = 'ok(x, "a tap on a task row opens its page", y)\n', 'ok(x, "a tap on a row opens it", y)\n'
    rows = 'ok(x, "two of %d rows are lit now, all" % n)\n'
    assert names(flow) == ["a tap on a task row opens its page", "two of 3 rows are lit now"]
    assert missing(flow, [old + rows]) == []
    assert missing(flow, [new + rows]) == ["a tap on a task row opens its page"]
    assert missing(flow, ['"""a tap on a task row opens its page"""\n' + new + rows]) == ["a tap on a task row opens its page"], "a docstring prints nothing"
    assert missing(flow, [old, 'ok(x, name)\nok(x, f"{a} {b}")\n']) == ["two of 3 rows are lit now"], "a line of values alone proves no name"
    assert missing(flow, [old, 'what = "of 3 rows %s" % ("are lit now" if a else "are not")\nok(x, "two " + what)\n']) == [], "a line put together first"
    assert missing(flow, [old, 'ok(x, ("two of " if a else "one of ") + str(n) + " rows are lit now")\n']) == []


def main():
    own_cases()
    root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
    workflow = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    found = names(workflow)
    if len(found) < 10:
        print("ci names: ci.yml's lists of lines are not where they were (%d found)" % len(found))
        return 1
    gone = missing(workflow, [p.read_text(encoding="utf-8") for p in sorted((root / "test").glob("*.py")) if p.name != "ci_names.py"])
    for name in gone:
        print("ci names: ci.yml looks for a line no test prints: %s" % name)
    print("ci names: %d lines looked for, %d printed by no test" % (len(found), len(gone)))
    return 1 if gone else 0


if __name__ == "__main__":
    sys.exit(main())
