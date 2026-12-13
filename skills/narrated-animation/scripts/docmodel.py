"""Shared sequence schema and documentary scenes. Anchor motion to the voice sample clock."""

from pathlib import Path

from narration import plain

KINDS = {
    "kinetic_text": "lines",
    "paper_collage": "",
    "split_screen": "left right",
    "document_zoom": "heading rows highlight",
    "metric_compare": "values names unit precision",
    "line_chart": "values names unit precision discrete",
    "timeline": "names",
    "mechanism": "nodes links",
    "broll": "file trim",
}
SHAPES = {
    "text": "text font size align maxw",
    "stamp": "text size maxw",
    "counter": "values unit precision size",
    "disc": "size",
    "box": "w h",
    "rule": "w",
    "path": "points tip pulse",
    "image": "file w h crop mask",
    "matrix": "rows cols w h cells",
}
FONTS = ("sans", "serif", "number", "mono", "book")
COLORS = ("fg", "bg", "muted", "red", "paper", "ink", "white", "soft")
SOUNDS = ("tick", "stamp", "page", "chime", "off")


def check(test, where):
    if not test:
        raise ValueError(f"Invalid {where}")


def fields(obj, keys, where):
    check(isinstance(obj, dict), where)
    extra = set(obj) - set(keys.split())
    check(not extra, f"{where} fields {sorted(extra)}")


def num(v, lo=-6400, hi=6400):
    return type(v) in (int, float) and lo <= v <= hi


def label(s, limit=70):
    return isinstance(s, str) and bool(s.strip()) and s.isprintable() and len(s) <= limit


def vector(v, k, lo=-6400, hi=6400):
    return isinstance(v, list) and len(v) == k and all(num(n, lo, hi) for n in v)


def labels(obj, key, low, high, where, length=30):
    arr = obj.get(key)
    check(
        isinstance(arr, list) and low <= len(arr) <= high and all(label(s, length) for s in arr),
        f"{where}.{key}",
    )
    return arr


def media(base, name, extensions, where):
    check(
        label(name, 500) and Path(name).suffix.lower() in extensions and (base / name).is_file(),
        f"{where} local file {name}",
    )


def validate_style(story, base):
    style = story.get("style", "education")
    check(style in ("education", "documentary", "technical", "custom"), "unknown visual style")
    if style == "custom":
        story.setdefault("music", "off")
    if style == "education":
        check(not ({"music", "sfx", "subtitles"} & story.keys()), "music, sfx and subtitles need documentary or technical")
        return
    music = story.get("music", "pulse")
    if music not in ("pulse", "off"):
        media(base, music, (".wav", ".mp3", ".flac", ".m4a", ".aac"), "music")
    check(type(story.get("sfx", True)) is bool, "sfx")
    check(story.get("subtitles", "burn") in ("burn", "soft"), "subtitles")


def timing(obj, shot, where):
    for field in ("at", "until"):
        if field in obj:
            mark = obj[field]
            if isinstance(mark, str):
                check(
                    "audio" not in shot and plain(mark) and plain(shot["say"]).count(plain(mark)) == 1,
                    f"{where}.{field}: choose a unique phrase, or seconds for a recording",
                )
            else:
                check(num(mark, 0, 120), f"{where}.{field}")
    check(obj.get("sound", "off") in SOUNDS, f"{where}.sound")
    for key in ("camera", "motion"):
        if key not in obj:
            continue
        keys = obj[key]
        check(isinstance(keys, list) and 1 <= len(keys) <= 32, f"{where}.{key}")
        prev = -1
        for k in keys:
            check(
                vector(k, 6) and prev < k[0] <= 1 and k[0] >= 0 and 0.01 <= k[3] <= 12 and 0 <= k[5] <= 1,
                f"{where}.{key} [progress,x,y,zoom,degrees,opacity]",
            )
            prev = k[0]


def measures(obj, low, high, where):
    v = obj.get("values")
    check(
        isinstance(v, list) and low <= len(v) <= high and vector(v, len(v), -1e15, 1e15),
        f"{where}.values",
    )
    check(
        type(obj.get("precision", 0)) is int and 0 <= obj.get("precision", 0) <= 4, f"{where}.precision"
    )
    if "unit" in obj:
        check(label(obj["unit"], 12), f"{where}.unit")


def validate_layer(layer, shot, base, where, colors=COLORS):
    check(isinstance(layer, dict) and layer.get("type") in tuple(SHAPES), f"{where}.type")
    kind = layer["type"]
    fields(
        layer,
        "type x y at until delay duration motion color opacity angle fx sound stroke " + SHAPES[kind],
        where,
    )
    timing(layer, shot, where)
    for key in ("x", "y", "angle"):
        check(num(layer.get(key, 0)), f"{where}.{key}")
    for key in ("size", "maxw", "w", "h"):
        check(num(layer.get(key, 1), 1, 5000), f"{where}.{key}")
    check(
        num(layer.get("opacity", 1), 0, 1)
        and num(layer.get("stroke", 0), 0, 120)
        and num(layer.get("delay", 0), 0, 120)
        and num(layer.get("duration", 0.38), 0.01, 120),
        where,
    )
    check(
        layer.get("color", "fg") in colors
        and layer.get("fx", "rise") in ("cut", "rise", "stamp", "draw", "type", "fade"),
        where,
    )
    if kind in ("text", "stamp"):
        check(
            label(layer.get("text"), 100)
            and layer.get("font", "sans") in FONTS
            and layer.get("align", "center") in ("left", "center", "right"),
            where,
        )
    elif kind == "path":
        pts = layer.get("points")
        check(
            isinstance(pts, list)
            and 2 <= len(pts) <= 2048
            and all(vector(pt, 2) for pt in pts)
            and all(type(layer.get(k, False)) is bool for k in ("pulse", "tip")),
            f"{where}.points",
        )
    elif kind == "image":
        media(base, layer.get("file"), (".png", ".jpg", ".jpeg", ".webp"), where)
        check(layer.get("mask", "none") in ("none", "oval", "paper"), f"{where}.mask")
        crop = layer.get("crop", [0, 0, 1, 1])
        check(vector(crop, 4, 0, 1), f"{where}.crop")
        x, y, w, h = crop
        check(w > 0 and h > 0 and x + w <= 1 and y + h <= 1, f"{where}.crop")
    elif kind == "counter":
        measures(layer, 2, 2, where)
    elif kind == "matrix":
        r, c = layer.get("rows"), layer.get("cols")
        check(all(type(m) is int and 1 <= m <= 64 for m in (r, c)), where)
        check(vector(layer.get("cells"), r * c, 0, 1), f"{where}.cells")


def validate_sequence(shot, base, where, style="documentary"):
    technical = style == "technical"
    if technical:
        import techmodel
    kinds = techmodel.KINDS if technical else KINDS
    items = shot.get("items")
    check(isinstance(items, list) and 1 <= len(items) <= 24, f"{where} needs 1–24 scenes")
    fields(shot, "layout say items pause audio cuts marker visual rate speaker instruct seed emphasis "
                 "presenter presenter_corner gestures", where)
    for i, scene in enumerate(items):
        loc = f"{where} scene {i + 1}"
        check(isinstance(scene, dict) and scene.get("kind") in tuple(kinds),
              f"{loc}.kind for {style}, choose from {', '.join(kinds)}")
        kind = scene["kind"]
        common = "kind label ref source at sound layers "
        fields(scene, common + ("" if technical else "theme camera ") + kinds[kind], loc)
        check(("at" in scene if i else scene.get("at", 0) == 0), f"{loc}.at (first starts at 0)")
        check(scene.get("theme", "paper") in ("paper", "ink"), f"{loc}.theme")
        timing(scene, shot, loc)
        for key in ("label", "ref", "source"):
            if key in scene:
                check(label(scene[key], 500 if key == "source" else 50), f"{loc}.{key}")
        layers = scene.get("layers", [])
        check(isinstance(layers, list) and len(layers) <= 180, f"{loc}.layers")
        for j, layer in enumerate(layers):
            validate_layer(layer, shot, base, f"{loc} layer {j + 1}",
                           COLORS + ("accent", "warm") if technical else COLORS)
        if technical:
            techmodel.validate(scene, shot, loc)
            continue
        if kind == "paper_collage":
            check(layers, f"{loc} needs layers")
        elif kind == "kinetic_text":
            labels(scene, "lines", 1, 4, loc)
        elif kind == "split_screen":
            for name in ("left", "right"):
                labels(scene, name, 1, 4, loc, 18)
        elif kind == "timeline":
            labels(scene, "names", 2, 6, loc, 14)
        elif kind == "mechanism":
            nodes = scene.get("nodes")
            check(isinstance(nodes, list) and 1 <= len(nodes) <= 32, f"{loc}.nodes")
            for node in nodes:
                check(
                    isinstance(node, list)
                    and len(node) == 3
                    and label(node[0], 12)
                    and vector(node[1:], 2),
                    f"{loc}.nodes",
                )
            links = scene.get("links")
            check(isinstance(links, list) and 1 <= len(links) <= 120, f"{loc}.links")
            for link in links:
                check(
                    vector(link, 3)
                    and all(type(k) is int and 0 <= k < len(nodes) for k in link[:2])
                    and link[0] != link[1]
                    and 0 <= link[2] <= 1,
                    f"{loc}.links",
                )
        elif kind == "document_zoom":
            check(label(scene.get("heading")), f"{loc}.heading")
            rows = scene.get("rows")
            check(
                isinstance(rows, list)
                and 1 <= len(rows) <= 8
                and all(
                    isinstance(row, list) and len(row) == 2 and label(row[0], 45) and label(row[1], 20)
                    for row in rows
                ),
                f"{loc}.rows",
            )
            marks = scene.get("highlight", [])
            check(
                isinstance(marks, list) and all(type(k) is int and 0 <= k < len(rows) for k in marks),
                f"{loc}.highlight",
            )
        elif kind in ("metric_compare", "line_chart"):
            measures(scene, 2, 2 if kind == "metric_compare" else 6000, loc)
            labels(scene, "names", 2, 2, loc)
            check(type(scene.get("discrete", False)) is bool, f"{loc}.discrete")
        elif kind == "broll":
            media(base, scene.get("file"), (".mp4", ".webm", ".mov", ".mkv"), loc)
            trim = scene.get("trim")
            check(vector(trim, 2, 0, 86400) and 0 < trim[1] - trim[0] <= 120, f"{loc}.trim")


def strings(shot):
    for sc in shot["items"]:
        for k in ("heading", "label", "ref", "unit"):
            yield sc.get(k, "")
        if sc["kind"] in KINDS:
            for k in ("lines", "names", "left", "right"):
                yield from sc.get(k, [])
            for row in sc.get("rows", []):
                yield from row
            for node in sc.get("nodes", []):
                yield node[0]
        else:
            import techmodel

            yield from techmodel.strings(sc)
        for layer in sc.get("layers", []):
            yield layer.get("text", "")
            yield layer.get("unit", "")


def cues(scene):
    """Namespaced scene events, shared by scheduling and sound design."""
    for key in ("layers", "objects", "wires", "commands"):
        for j, cue in enumerate(scene.get(key, []), 1):
            yield f"{key} {j}", cue


def bind(shot, resolve, where):
    items = shot["items"]
    for i, scene in enumerate(items):
        scene["onset"] = resolve(scene.get("at", 0))
    for i, scene in enumerate(items):
        start = scene["onset"]
        end = items[i + 1]["onset"] if i + 1 < len(items) else shot["end"]
        check(end - start >= 0.15, f"{where} scene {i + 1} needs at least 150 ms in time order")
        scene["end"] = end
        for name, layer in cues(scene):
            on = resolve(layer["at"]) if "at" in layer else start
            layer["onset"] = on + layer.get("delay", 0)
            layer["end"] = resolve(layer["until"]) if "until" in layer else end
            check(
                start <= layer["onset"] < layer["end"] <= end,
                f"{where} scene {i + 1} {name} outside scene",
            )
