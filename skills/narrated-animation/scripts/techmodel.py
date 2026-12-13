"""Declarative technical scenes. No drawing instructions or source strings are executed."""

import re

from docmodel import check, fields, label, num, timing, vector

KINDS = {
    "model": "view objects",
    "blueprint": "nodes wires",
    "trace": "commands bits compare",
}
OBJECTS = {
    "module": "pattern spread",
    "sheet": "",
    "box": "size radius",
    "oval": "size",
    "assembly": "parts",
    "rail": "from to width duration pulse",
}
EVENT = "at until delay sound "
PAINTS = ("accent", "warm", "ink", "paper", "white", "steel", "muted")
TONES = ("plain", "muted", "pass", "fail", "code")


def color(value):
    return (
        value in PAINTS
        or isinstance(value, str)
        and re.fullmatch(r"#[a-fA-F0-9]{6}", value)
    )


def event(entry, shot, where):
    timing(entry, shot, where)
    check(
        num(entry.get("delay", 0), 0, 120)
        and num(entry.get("duration", 0.5), 0.01, 120),
        where,
    )


def keys(data, size, where, camera=False):
    check(isinstance(data, list) and 1 <= len(data) <= 32, where)
    last = -1
    for k in data:
        check(vector(k, size) and last < k[0] <= 1 and k[0] >= 0, where)
        if camera:
            check(
                1 <= k[3] <= 1400 and 3 <= k[5] <= 89, where + " view scale and pitch"
            )
        else:
            check(0.001 <= k[4] <= 40 and 0 <= k[6] <= 6, where + " scale and spread")
        last = k[0]


def primitive(obj, where):
    check(vector(obj.get("size"), 3, 0.001, 100), where + ".size")
    check(num(obj.get("radius", 0.03), 0, 50), where + ".radius")


def model(scene, shot, where):
    if "view" in scene:
        keys(scene["view"], 6, where + ".view", True)
    objs = scene.get("objects")
    check(isinstance(objs, list) and 1 <= len(objs) <= 100, where + ".objects")
    instances = 0
    for j, obj in enumerate(objs, 1):
        pos = f"{where} object {j}"
        check(
            isinstance(obj, dict) and obj.get("type") in tuple(OBJECTS), pos + ".type"
        )
        kind = obj["type"]
        fields(
            obj,
            EVENT
            + "type color "
            + ("" if kind == "rail" else "pos scale yaw pose inscriptions ")
            + OBJECTS[kind],
            pos,
        )
        event(obj, shot, pos)
        check(color(obj.get("color", "accent")), pos + ".color")
        if kind == "rail":
            start, stop = obj.get("from"), obj.get("to")
            check(
                vector(start, 3)
                and vector(stop, 3)
                and start[1] == stop[1]
                and start != stop,
                pos + " horizontal rail endpoints [x,y,z]",
            )
            check(
                num(obj.get("width", 0.16), 0.01, 10)
                and type(obj.get("pulse", True)) is bool,
                pos,
            )
            instances += 3
            continue
        check(
            vector(obj.get("pos", [0, 0, 0]), 3)
            and num(obj.get("yaw", 0))
            and num(obj.get("scale", 1), 0.001, 40),
            pos,
        )
        if "pose" in obj:
            check(
                not {"pos", "scale", "yaw", "spread"}.intersection(obj),
                pos + " use pose or static transform",
            )
            keys(obj["pose"], 7, pos + ".pose")
        marks = obj.get("inscriptions", [])
        check(isinstance(marks, list) and len(marks) <= 12, pos + ".inscriptions")
        for i, mark in enumerate(marks, 1):
            loc = f"{pos} inscription {i}"
            fields(mark, "text pos size maxw color face", loc)
            check(label(mark.get("text"), 36) and vector(mark.get("pos"), 3), loc)
            check(mark.get("face", "top") in ("top", "front", "screen"), loc + ".face")
            check(
                num(mark.get("size", 0.36), 0.02, 15)
                and num(mark.get("maxw", 2.4), 0.03, 60),
                loc,
            )
            check(color(mark.get("color", "ink")), loc + ".color")
        if kind == "module":
            pat = obj.get("pattern", "00000000")
            check(
                isinstance(pat, str) and re.fullmatch("[a-fA-F0-9]{8}", pat),
                pos + ".pattern",
            )
            check(num(obj.get("spread", 0), 0, 6), pos + ".spread")
            instances += 96
        elif kind == "assembly":
            parts = obj.get("parts")
            check(isinstance(parts, list) and 1 <= len(parts) <= 512, pos + ".parts")
            for k, p in enumerate(parts, 1):
                loc = f"{pos} part {k}"
                fields(p, "pos size color type radius yaw", loc)
                check(
                    p.get("type", "box") in ("box", "oval")
                    and vector(p.get("pos"), 3)
                    and num(p.get("yaw", 0))
                    and color(p.get("color", "accent")),
                    loc,
                )
                primitive(p, loc)
            instances += len(parts)
        elif kind == "sheet":
            instances += 8
        else:
            primitive(obj, pos)
            instances += 1
    check(instances <= 4096, where + " too many model parts")


def blueprint(scene, shot, where):
    nodes = scene.get("nodes")
    check(isinstance(nodes, list) and 1 <= len(nodes) <= 12, where + ".nodes")
    for i, node in enumerate(nodes, 1):
        loc = f"{where} node {i}"
        fields(node, "title x y w rows highlight", loc)
        check(
            label(node.get("title"), 32)
            and num(node.get("x"))
            and num(node.get("y"))
            and num(node.get("w", 400), 180, 1440),
            loc,
        )
        rows = node.get("rows")
        check(
            isinstance(rows, list)
            and 1 <= len(rows) <= 6
            and all(
                isinstance(row, list)
                and len(row) == 2
                and label(row[0], 24)
                and label(row[1], 30)
                for row in rows
            ),
            loc + ".rows",
        )
        if "highlight" in node:
            check(
                type(node["highlight"]) is int and 0 <= node["highlight"] < len(rows),
                loc + ".highlight",
            )
    wires = scene.get("wires", [])
    check(isinstance(wires, list) and len(wires) <= 32, where + ".wires")
    for j, wire in enumerate(wires, 1):
        loc = f"{where} wire {j}"
        fields(wire, EVENT + "from to duration broken", loc)
        event(wire, shot, loc)
        for key in ("from", "to"):
            ref = wire.get(key)
            check(
                vector(ref, 2)
                and all(type(k) is int for k in ref)
                and 0 <= ref[0] < len(nodes)
                and 0 <= ref[1] < len(nodes[ref[0]]["rows"]),
                loc + "." + key,
            )
        check(
            wire["from"][0] != wire["to"][0]
            and type(wire.get("broken", False)) is bool,
            loc,
        )


def trace(scene, shot, where):
    lines = scene.get("commands")
    check(isinstance(lines, list) and 1 <= len(lines) <= 7, where + ".commands")
    for j, line in enumerate(lines, 1):
        pos = f"{where} command {j}"
        fields(line, EVENT + "text tone duration", pos)
        event(line, shot, pos)
        check(label(line.get("text"), 100) and line.get("tone", "plain") in TONES, pos)
    check("compare" not in scene or "bits" in scene, where + " compare needs bits")
    for key in ("bits", "compare"):
        if key in scene:
            check(
                isinstance(scene[key], str)
                and re.fullmatch("[0-9a-fA-F]{64}", scene[key]),
                where + "." + key + " requires 64 hex digits",
            )


def validate(scene, shot, where):
    {"model": model, "blueprint": blueprint, "trace": trace}[scene["kind"]](
        scene, shot, where
    )


def strings(scene):
    for obj in scene.get("objects", []):
        for mark in obj.get("inscriptions", []):
            yield mark["text"]
    for node in scene.get("nodes", []):
        yield node["title"]
        for row in node["rows"]:
            yield from row
    for line in scene.get("commands", []):
        yield line["text"]
