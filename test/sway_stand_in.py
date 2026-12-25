#!/usr/bin/env python3
"""swaymsg stand-in for the cases and the pictures: a compositor kept in one JSON file ($SWAY_STAND_IN) of outputs and a
tree. It answers get_version, get_outputs, get_workspaces, get_tree, get_inputs, get_seats and get_marks from it, and
takes the commands a window's page and display send to it: a container moved to a workspace, floating or full screen,
a workspace's layout, an output's mode, scale, turn, place or power. Every command is logged in the file beside it
(.log). Nothing of the machine's is read or changed."""
import json
import os
import re
import sys
from pathlib import Path

STATE = Path(os.environ["SWAY_STAND_IN"])


def load():
    return json.loads(STATE.read_text())


def save(s):
    tmp = STATE.with_name(STATE.name + ".%d" % os.getpid())
    tmp.write_text(json.dumps(s))
    tmp.replace(STATE)


def kids(n):
    return (n.get("nodes") or []) + (n.get("floating_nodes") or [])


def walk(n, parent=None):
    yield n, parent
    for k in kids(n):
        yield from walk(k, n)


def workspaces(s):
    for out in s["tree"]["nodes"]:
        for ws in out.get("nodes") or []:
            if ws.get("type") == "workspace":
                yield out, ws


def focused_ws(s):
    for out, ws in workspaces(s):
        if any(n.get("focused") for n, _ in walk(ws)):
            return out, ws
    return next(((o, w) for o, w in workspaces(s) if w.get("num", 0) > 0), (None, None))


def find(s, cid):
    for n, parent in walk(s["tree"]):
        if n.get("id") == cid:
            return n, parent
    return None, None


def detach(n, parent):
    for key in ("nodes", "floating_nodes"):
        if n in (parent.get(key) or []):
            parent[key].remove(n)


def ws_of(s, cid):
    for out, ws in workspaces(s):
        if any(n.get("id") == cid for n, _ in walk(ws)):
            return ws
    return None


def act(s, target, words):
    cid = int(target.group(1)) if target and target.re.groups else None
    n, parent = find(s, cid) if cid is not None else (None, None)
    w = words.strip()
    m = re.match(r"move (?:container )?to workspace (?:number )?(\d+)$", w)
    if m and n is not None:
        num = int(m.group(1))
        to = next((ws for _, ws in workspaces(s) if ws.get("num") == num), None)
        if to is None:
            out = ws_of(s, cid) and next(o for o, ws in workspaces(s) if ws is ws_of(s, cid))
            to = {"type": "workspace", "id": 1000 + num, "num": num, "name": str(num), "layout": "splith", "nodes": [], "floating_nodes": [],
                  "rect": dict(out.get("rect") or {"x": 0, "y": 0, "width": 1920, "height": 1080})}
            out["nodes"].append(to)
        detach(n, parent)
        to["floating_nodes" if n.get("type") == "floating_con" else "nodes"].append(n)
        return True
    if w in ("floating enable", "floating disable") and n is not None:
        ws = ws_of(s, cid)
        detach(n, parent)
        n["type"] = "floating_con" if w.endswith("enable") else "con"
        ws["floating_nodes" if w.endswith("enable") else "nodes"].append(n)
        return True
    if w in ("fullscreen enable", "fullscreen disable") and n is not None:
        n["fullscreen_mode"] = 1 if w.endswith("enable") else 0
        return True
    m = re.match(r"layout (splith|splitv|tabbed|stacking)$", w)
    if m:
        _, ws = focused_ws(s)
        ws["layout"] = "stacked" if m.group(1) == "stacking" else m.group(1)
        return True
    m = re.match(r'output (?:"([^"]*)"|(\S+)) (\S+) ?(.*)$', w)
    if m:
        ref, verb, rest = m.group(1) or m.group(2), m.group(3), m.group(4).split()
        for o in s["outputs"]:
            if ref not in (o["name"], " ".join(o.get(k) or "Unknown" for k in ("make", "model", "serial"))):
                continue
            if verb == "mode":
                o["current_mode"] = next(x for x in o["modes"] if rest[0] in ("%dx%d" % (x["width"], x["height"]), "%dx%d@%gHz" % (x["width"], x["height"], x["refresh"] / 1000)))
            elif verb == "scale":
                o["scale"] = float(rest[0])
            elif verb == "transform":
                o["transform"] = rest[0]
            elif verb == "position":
                o["rect"]["x"], o["rect"]["y"] = int(rest[0]), int(rest[1])
            elif verb in ("enable", "disable"):
                o["active"] = verb == "enable"
        return True
    return True   # focus, border, resize, move position, mark, exec: taken, nothing kept


def main():
    a = sys.argv[1:]
    s = load()
    if a == ["-t", "get_version"]:
        print('{"human_readable": "stand-in", "major": 1, "minor": 10}')
    elif a == ["-t", "get_outputs"]:
        print(json.dumps(s["outputs"]))
    elif a == ["-t", "get_tree"]:
        print(json.dumps(s["tree"]))
    elif a == ["-t", "get_workspaces"]:
        _, here = focused_ws(s)
        print(json.dumps([{"num": ws.get("num"), "name": ws.get("name"), "output": out["name"], "focused": ws is here, "visible": True,
                           "rect": ws.get("rect") or out.get("rect")} for out, ws in workspaces(s) if out["name"] != "__i3"]))
    elif a == ["-t", "get_inputs"]:
        print(json.dumps(s.get("inputs", [])))
    elif a in (["-t", "get_seats"], ["-t", "get_marks"], ["-t", "get_bar_config"]):
        print("[]")
    elif "subscribe" in a:
        sys.exit(2)
    else:
        words = a[1:] if a[:1] == ["--"] else a
        line = " ".join(words)
        with STATE.with_name(STATE.name + ".log").open("a") as f:
            f.write(line + "\n")
        target = re.match(r"\s*\[con_id=(\d+)\]\s*", line) or re.match(r"\s*\[[^\]]*\]\s*", line)
        body = line[target.end():] if target else line
        said = [{"success": act(s, target, part)} for part in body.split(",") if part.strip()]
        save(s)
        print(json.dumps(said or [{"success": True}]))


if __name__ == "__main__":
    main()
