"""A shared technical art direction, with solid models, linked field diagrams and traces."""

import math

import art
import editorial
import numpy as np
import skia as sk
from art import clamp, line, rect, shape, step
from editorial import path, track, write

INK, TEAL, T, M = "#122E34", "#007865", "#00AC95", "#66E0C4"
ORANGE, PAPER, METAL, DARK = "#FF712E", "#FCFAF1", "#9CACAE", "#243F45"
MATERIALS = {
    "accent": T,
    "warm": ORANGE,
    "ink": INK,
    "paper": PAPER,
    "white": "#FFFFFF",
    "steel": METAL,
    "muted": "#50686F",
}
PALETTES = {
    "model": (INK, "#ECF2EF", TEAL, "#C34416", "#4E686D", "#C9D6D7"),
    "blueprint": ("#F3FBFF", "#08347F", "#FFE36C", "#FFAB89", "#A9D9FE", "#4876B3"),
    "trace": ("#F5F6F1", "#101513", "#C0FA5E", "#FF926C", "#AABAB6", "#344239"),
}


def palette(kind):
    c = editorial.colors(kind != "model")
    c.update(zip(["fg", "bg", "accent", "warm", "muted", "soft"], PALETTES[kind]))
    c["red"] = c["warm"]
    return c


def prepare(story):
    needed = any(
        s["layout"] != "sequence" or any(b.get("kind") == "model" for b in s["items"])
        for ch in story["chapters"]
        for s in ch["shots"]
    )
    if not needed:
        return
    import solids

    backend, reason = solids.backend()
    if reason:
        story.setdefault("warnings", []).append(
            f"Software 3D: {reason}. Review shadows, edges and occlusion."
        )
    print("Technical renderer:", backend.__name__)


def active(cue, t):
    return cue["onset"] <= t < cue["end"]


def progress(cue, t):
    return clamp((t - cue["onset"]) / (cue["end"] - cue["onset"]))


def material(data, default=T):
    color = data.get("color", default)
    return MATERIALS.get(color, color)


def plate(g, cy, digest, col, base=INK):
    g(0, cy, 0, 1.94, 0.107, 1.34, base, 0.05)
    for i, ch in enumerate(f"{int(digest, 16):032b}"):
        ix = i % 8
        iz = i // 8
        g(
            (ix - 3.5) * 0.201,
            cy + 0.067,
            (iz - 1.5) * 0.209,
            0.151,
            0.044,
            0.148,
            col if ch == "1" else "#425D5F",
            0.014,
        )
    for s in (-1, 1):
        for j in range(5):
            g(
                (j - 2) * 0.23,
                cy + 0.066,
                s * 0.555,
                0.13,
                0.027,
                0.065,
                "#CAAD71",
                0.012,
            )


def module(S, x, y, z, scale, rot, color, hsh, split):
    g = S.part(x, y, z, scale, rot)
    # Feet and sockets
    for ix in (-1, 1):
        for iz in (-1, 1):
            g(ix * 1.125, 0.115, 0.76 * iz, 0.44, 0.24, 0.36, INK, 0.08)
    g(0, 0.298, 0, 2.99, 0.375, 2.14, DARK, 0.127)
    g(0, 0.484, 0, 2.77, 0.115, 1.97, METAL, 0.05)
    for i in range(6):
        g(
            -0.93 + i * 0.184,
            0.303,
            1.076,
            0.087,
            0.061,
            0.023,
            M if i < 3 else METAL,
            0.009,
        )
    g(0.808, 0.305, 1.074, 0.674, 0.068, 0.032, INK, 0.015)
    for k in range(2):
        yy = 0.67 + split * 0.22 + k * (0.39 + split * 0.34)
        g(0, yy, 0, 2.915, 0.373, 2.07, PAPER, 0.117)
        for j in range(6):
            g(-1.453, yy, (j - 2.5) * 0.221, 0.032, 0.151, 0.093, "#51666D", 0.012)
        g(-0.768, yy, 1.035, 0.754, 0.074, 0.037, METAL, 0.017)
        g(0.987, yy, 1.037, 0.252, 0.098, 0.035, color, 0.018)
        if k == 0:
            g(0, yy + 0.19, 0, 2.79, 0.05, 1.96, DARK, 0.018)
    yy = 1.365 + split * 1.05
    g(0, yy, 0, 3.03, 0.255, 2.18, color, 0.095)
    plate(g, yy + 0.146 + split * 0.63, hsh, "#FFBF7B" if color == ORANGE else M)
    for i in (-1, 1):
        for j in (-1, 1):
            g(i * 1.267, yy + 0.128, j * 0.802, 0.101, 0.035, 0.101, PAPER, -1)
        for j in range(4):
            g(i * 1.208, yy + 0.131, (j - 1.5) * 0.197, 0.228, 0.017, 0.048, INK, 0.011)


def draw_rail(st, obj, t, col):
    x, y, z = obj["from"]
    u, _, v = obj["to"]
    length = math.hypot(u - x, v - z)
    width = obj.get("width", 0.16)
    g = st.part(x, y, z, 1, math.atan2(z - v, u - x))
    dt = t - obj["onset"]
    q = step(dt, obj["duration"]) if "duration" in obj else 1
    g(length / 2, 0, 0, length, 0.059, width * 1.36, METAL)
    if q > 0:
        g(length * q / 2, 0.054, 0, length * q, 0.055, width, col)
        if obj.get("pulse", True):
            g(
                (dt * 0.62 % 1) * length * q,
                0.154,
                0,
                0.246,
                0.217,
                0.246,
                ORANGE if col == T else T,
                0.105,
            )


def transform(obj, t):
    if "pose" in obj:
        x, y, z, s, yaw, spread = track(obj["pose"], progress(obj, t))
    else:
        x, y, z = obj.get("pos", [0, 0, 0])
        s, yaw, spread = obj.get("scale", 1), obj.get("yaw", 0), obj.get("spread", 0)
    return x, y, z, s, math.radians(yaw), spread


def inscribe(st, obj, t):
    """Project lettering from the object's frame onto an exposed face."""
    x, y, z, s, rot, _ = transform(obj, t)
    co, si = math.cos(rot), math.sin(rot)

    def project(a, b, c):
        return st.xy(x + (co * a + si * c) * s, y + b * s, z + (-si * a + co * c) * s)

    for mark in obj["inscriptions"]:
        a, b, c = mark["pos"]
        ox, oy = project(a, b, c)
        face = mark.get("face", "top")
        if face == "screen":
            ux, uy, vx, vy = st.s * s, 0, 0, st.s * s
        else:
            xx, xy = project(a + 1, b, c)
            yx, yy = project(a, b, c + 1) if face == "top" else project(a, b - 1, c)
            ux, uy, vx, vy = xx - ox, xy - oy, yx - ox, yy - oy
            if ux * vy - uy * vx <= 0.05 * (st.s * s) ** 2:
                continue
        # Draw glyphs in a 100 px/unit local coordinate space for stable hinting.
        art.C.save()
        try:
            art.C.concat(
                sk.Matrix.MakeAll(
                    ux / 100, vx / 100, ox, uy / 100, vy / 100, oy, 0, 0, 1
                )
            )
            art.text(
                mark["text"],
                0,
                0,
                mark.get("size", 0.36) * 100,
                material(mark, INK),
                760,
                maxw=mark.get("maxw", 2.4) * 100,
            )
        finally:
            art.C.restore()


def object3d(st, obj, t):
    col = material(obj)
    kind = obj["type"]
    if kind == "rail":
        draw_rail(st, obj, t, col)
        return
    x, y, z, s, rot, spread = transform(obj, t)
    if kind == "module":
        module(st, x, y, z, s, rot, col, obj.get("pattern", "b4e5925a"), spread)
        return
    g = st.part(x, y, z, s, rot)
    if kind == "sheet":
        g(0, 0.16, 0, 2.67, 0.31, 1.95, PAPER, 0.1)
        g(-0.96, 0.327, 0, 0.245, 0.037, 1.59, col, 0.021)
        for j in range(5):
            g(
                0.14 - 0.083 * (j % 3),
                0.327,
                -0.60 + j * 0.292,
                1.614 - 0.167 * (j % 3),
                0.038,
                0.068,
                METAL if j else INK,
                0.015,
            )
        return
    if kind == "assembly":
        for part in obj["parts"]:
            radius = -1 if part.get("type") == "oval" else part.get("radius", 0.03)
            g(
                *part["pos"],
                *part["size"],
                material(part, col),
                radius,
                math.radians(part.get("yaw", 0)),
            )
    else:
        g(0, 0, 0, *obj["size"], col, -1 if kind == "oval" else obj.get("radius", 0.03))


def blueprint_grid(pixels):
    h, w = pixels.shape[:2]
    y, x = np.ogrid[-1 : 1 : h * 1j, -1 : 1 : w * 1j]
    u = np.clip(0.93 - 0.53 * x * x - 0.34 * y * y - 0.13 * x, 0, 1)
    for k, (l, r) in enumerate([(113, 163), (40, 79), (5, 11)]):
        pixels[:, :, k] = l + u * (r - l)
    pixels[:, :, 3] = 255
    for i in range(0, 1601, 32):
        line(i, 0, i, 900, "#91CFFD", 1.1, 0.19 if i % 160 == 0 else 0.08)
    for j in range(0, 901, 32):
        line(0, j, 1600, j, "#91CFFD", 1.1, 0.19 if j % 160 == 0 else 0.08)
    for y in (104, 731):
        line(68, y, 1532, y, "#91CFFD", 1.45)
        for x in (68, 1532):
            line(x - 11, y, x + 11, y, "#D1EDFF", 2)
            line(x, y - 11, x, y + 11, "#D1EDFF", 2)
    return pixels.copy()


def diagram(b, t, c):
    rowheight = 84
    anchors = []
    for node in b["nodes"]:
        w = node.get("w", 400)
        h = 74 + rowheight * len(node["rows"])
        x = node["x"] - w / 2
        y = node["y"] - h / 2
        shape(
            [(x, y), (x + w - 31, y), (x + w, y + 31), (x + w, y + h), (x, y + h)],
            c["bg"],
            c["fg"],
            3,
        )
        art.chain(
            [(x + w - 31, y), (x + w - 31, y + 31), (x + w, y + 31)], c["fg"], 2.6
        )
        write(node["title"], x + 21, y + 37, 35, c["fg"], width=w - 66, align=0)
        coords = []
        for j, (key, value) in enumerate(node["rows"]):
            yy = y + 74 + rowheight * j
            line(x, yy, x + w, yy, c["muted"], 1.9)
            accent = node.get("highlight") == j
            if accent:
                rect(x + 2, yy + 2, w - 4, rowheight - 4, c["accent"], a=0.089)
            write(key, x + 22, yy + 41, 29, c["muted"], "mono", w * 0.31, 0)
            write(
                value,
                x + w - 21,
                yy + 41,
                42,
                c["accent"] if accent else c["fg"],
                "mono",
                w * 0.55,
                1,
            )
            coords.append((x, x + w, yy + 42))
        anchors.append(coords)
    for wire in b.get("wires", []):
        if not active(wire, t):
            continue
        src, i = wire["from"]
        dst, j = wire["to"]
        x0, x1, y = anchors[src][i]
        x2, x3, v = anchors[dst][j]
        x, u = (x1, x2) if x0 < x2 else (x0, x3)
        mid = (x + u) / 2
        dt = t - wire["onset"]
        q = step(dt, wire.get("duration", 1.07))
        if wire.get("broken"):
            direction = 1 if u > x else -1
            span = min(50, abs(x - u) * 0.21)
            for start, dy in [(x, y), (u, v)]:
                end = mid + (-1 if start == x else 1) * direction * span
                path(
                    [(start, dy), (end, dy), (end, (y + v) / 2)],
                    q,
                    c["warm"],
                    4,
                    False,
                    False,
                    dt,
                )
            write("≠", mid, (y + v) / 2, 67, c["accent"], width=span * 1.65, alpha=q)
        else:
            pts = (
                [(x, y), (mid, y), (mid, v), (u, v)]
                if abs(v - y) > 0.01
                else [(x, y), (u, v)]
            )
            path(pts, q, c["accent"], 5, True, True, dt)


def trace(b, t, c):
    lines = b["commands"]
    bits = b.get("bits")
    compare = b.get("compare")
    target = compare or bits
    x = 120
    maxw = 769 if bits else 1326
    gap = min(118, 460 / len(lines))
    top = 454 - gap * (len(lines) - 1) / 2
    for j, cmd in enumerate(lines):
        if not active(cmd, t):
            continue
        dt = t - cmd["onset"]
        duration = cmd.get("duration", 0)
        q = clamp(dt / duration) if duration else 1
        tone = cmd.get("tone", "plain")
        color = {
            "code": "#6EE8D2",
            "plain": c["fg"],
            "muted": c["muted"],
            "pass": c["accent"],
            "fail": c["warm"],
        }[tone]
        yy = top + j * gap
        write(f"{j + 1:02d}", x - 22, yy, 26, c["muted"], "mono", 55, 1, alpha=0.69)
        height = min(67, gap * 0.61)
        txt = cmd["text"]
        size = min(
            height,
            height * maxw / max(1, editorial.font("mono", height).measureText(txt)),
        )
        write(txt[: math.ceil(len(txt) * q)], x + 20, yy, size, color, "mono", maxw, 0)
        if tone in ("pass", "fail"):
            rect(x + 8, yy + gap * 0.387, maxw * q, 3, color, a=0.44)
    if not bits:
        return
    value = int(bits, 16)
    if compare:
        value ^= int(target, 16)
    data = f"{value:0256b}"
    sweep = clamp((t - b["onset"]) / 0.77)
    for k, bit in enumerate(data):
        y0, x0 = divmod(k, 16)
        col = (
            (c["warm"] if compare else c["accent"])
            if bit == "1" and k < 256 * sweep
            else "#293832"
        )
        rect(990 + x0 * 29, 202 + y0 * 29, 24, 24, col, 2.4)
    if sweep < 1:
        line(986, 202 + 464 * sweep, 1453, 202 + 464 * sweep, c["fg"], 2, 0.75)
    legend = (
        f"变化  {data.count('1')} / 256 位" if compare else "256 位   /   每格 1 位"
    )
    write(legend, 1222, 709, 32, c["warm"] if compare else c["muted"], width=554)


def legacy(stage, story, ch, shot, t, studio, c):
    """Allow an existing educational outline to preview the technical art direction."""
    items = shot["items"]
    if shot["layout"] in {"cover", "scene", "groups", "checks"}:
        art.C.clear(art.col(c["bg"]))
        stage.body(story, ch, shot, t)
        return
    count = len(items)
    width = min(164, 340 / count)
    gap = 520 if count == 2 else 1450 / count
    studio.start(800, 515, width, 0, 30)
    for j, it in enumerate(items):
        pos = (j - (count - 1) / 2) * gap / width
        v = step(t - it["onset"] + 0.16, 0.38)
        if v > 0:
            module(
                studio,
                pos,
                0,
                0,
                v,
                0,
                ORANGE if it.get("tone") in ("alert", "warm") else T,
                "d523bc85",
                0,
            )
    studio.finish()
    for j, it in enumerate(items):
        x = 800 + (j - (count - 1) / 2) * gap
        write(
            it["label"],
            x,
            638,
            45,
            INK,
            width=gap - 22,
            alpha=step(t - it["onset"] + 0.12, 0.35),
        )
    if shot.get("note"):
        write(shot["note"], 800, 714, 33, TEAL, width=1390)


class Director:
    def __init__(self, story, pixels):
        self.story = story
        self.pixels = pixels
        self.grid = None
        self.studio = None
        self.cuts = []
        for i, ch in enumerate(story["chapters"]):
            for j, sh in enumerate(ch["shots"]):
                cut = (
                    ch["start"]
                    if not j
                    else (ch["shots"][j - 1]["end"] + sh["start"]) / 2
                )
                self.cuts.append((cut, i, ch, sh))

    def draw(self, t):
        art.now = t
        _, _, ch, shot = next(v for v in reversed(self.cuts) if v[0] <= t)
        tm = max(shot["start"], min(shot["end"] - 1e-7, t))
        seq = shot["layout"] == "sequence"
        b = next(v for v in reversed(shot["items"]) if v["onset"] <= tm) if seq else {}
        kind = b.get("kind", "model")
        c = palette(kind)
        if kind == "model" and self.studio is None:
            import solids

            factory, _ = solids.backend()
            self.studio = factory(self.pixels)
        if not seq:
            import stage

            legacy(stage, self.story, ch, shot, tm, self.studio, c)
        elif kind == "model":
            view = b.get("view", [[0, 800, 532, 142, -18, 32]])
            self.studio.start(*track(view, progress(b, tm)))
            for obj in b["objects"]:
                if active(obj, tm):
                    object3d(self.studio, obj, tm)
            self.studio.finish()
            for obj in b["objects"]:
                if obj.get("inscriptions") and active(obj, tm):
                    inscribe(self.studio, obj, tm)
        elif kind == "blueprint":
            if self.grid is None:
                self.grid = blueprint_grid(self.pixels)
            np.copyto(self.pixels, self.grid)
            diagram(b, tm, c)
        else:
            art.C.clear(art.col(c["bg"]))

            trace(b, tm, c)
        for layer in b.get("layers", []):
            editorial.layer(layer, tm, c)
        write(
            b.get("label", shot.get("tag", "")), 80, 60, 31, c["fg"], width=715, align=0
        )
        write(b.get("ref", ""), 1520, 60, 27, c["muted"], "mono", 685, 1)
        return shot, (c["bg"], c["fg"], c["accent"]), kind != "model"
