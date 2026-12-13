"""Time-addressable Skia compositor for full-frame documentary sequences."""

import itertools
import math
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import art as a
import numpy as np
import skia as sk
from art import chain, clamp, disk, group, line, paint, rect, shape, step

INK, PAPER, WHITE = "#191919", "#EEE8DB", "#FEFBF2"
MEDIA = {}
FACES = {}
CLIPS = {}


def select_font(custom, strings):
    """Check complete runs before TTS, including authors' names and mathematical symbols."""
    font.cache_clear()
    FACES.clear()
    names = {
        "serif": ("NotoSerifSC-VF.ttf", "simsun.ttc"),
        "number": ("arialbd.ttf", "segoeuib.ttf"),
        "book": ("timesbd.ttf",),
        "mono": ("consolab.ttf",),
    }
    for key, choices in names.items():
        for name in choices:
            path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
            if path.is_file():
                face = sk.Typeface.MakeFromFile(str(path))
                if face:
                    FACES[key] = face
                    break
    # Keep a whole title or caption in one face to avoid inconsistent baselines.
    fallback = [FACES[k] for k in ("book", "number", "mono") if k in FACES]
    required = (s for s in strings if not any(all(f.unicharToGlyph(ord(c)) for c in s) for f in fallback))
    return a.select_font(custom, required)


def setup(story, base, ffprobe):
    MEDIA.clear()
    CLIPS.clear()
    for ch in story["chapters"]:
        for s in ch["shots"]:
            if s["layout"] != "sequence":
                continue
            for b in s["items"]:
                if b["kind"] == "broll":
                    path = (base / b["file"]).resolve()
                    seconds = subprocess.check_output(
                        [
                            ffprobe,
                            "-v",
                            "error",
                            "-show_entries",
                            "format=duration",
                            "-of",
                            "csv=p=0",
                            str(path),
                        ]
                    ).strip()
                    if float(seconds) + 0.001 < b["trim"][1]:
                        raise ValueError(f"Clip trim exceeds duration: {path.name}")
                    MEDIA[b["file"]] = path
                for l in b.get("layers", []):
                    if l["type"] == "image" and l["file"] not in MEDIA:
                        path = base / l["file"]
                        data = sk.Data.MakeWithCopy(path.read_bytes())
                        img = sk.Image.MakeFromEncoded(data)
                        if not img:
                            raise ValueError(f"Unable to decode {path.name}")
                        MEDIA[l["file"]] = img.makeRasterImage()


def prepare_clips(story, work, ffmpeg, width, fps):
    """Decode only selected, muted local video ranges. Index on disk for deterministic seeks."""
    jpeg.cache_clear()
    for ch in story["chapters"]:
        for shot in ch["shots"]:
            for b in shot["items"]:
                if b.get("kind") != "broll":
                    continue
                start, stop = b["trim"]
                folder = work / "clips" / str(len(CLIPS))
                folder.mkdir(parents=True)
                h = width * 9 // 16
                cmd = [
                    ffmpeg,
                    "-v",
                    "error",
                    "-nostdin",
                    "-ss",
                    str(start),
                    "-t",
                    str(stop - start),
                    "-i",
                    str(MEDIA[b["file"]]),
                    "-an",
                    "-vf",
                    f"fps={fps},scale={width}:{h}:force_original_aspect_ratio=increase,crop={width}:{h}",
                    "-q:v",
                    "2",
                    str(folder / "%06d.jpg"),
                ]
                subprocess.run(cmd, check=True)
                frames = sorted(folder.glob("*.jpg"))
                if not frames:
                    raise ValueError("No frames decoded from " + b["file"])
                CLIPS[id(b)] = fps, frames


@lru_cache(3)
def jpeg(path):
    return sk.Image.MakeFromEncoded(sk.Data.MakeWithCopy(path.read_bytes()))


@lru_cache(320)
def font(kind, size):
    face = FACES.get(kind)
    if not face:
        return a.font(size, 880 if kind in ("serif", "number", "book") else 640)
    axes = face.getVariationDesignParameters() or []
    if any(axis.tag == 0x77676874 for axis in axes):
        vp = sk.FontArguments.VariationPosition
        coords = vp.Coordinates([vp.Coordinate(0x77676874, 900)])
        face = face.makeClone(sk.FontArguments().setVariationDesignPosition(vp(coords))) or face
    f = sk.Font(face, size)
    f.setSubpixel(True)
    f.setHinting(sk.FontHinting.kNone)
    f.setEdging(sk.Font.Edging.kAntiAlias)
    return f


def write(s, x, y, size, color, kind="sans", width=1430, align=0.5, alpha=1):
    if not s or alpha <= 0:
        return
    f = font(kind, size)
    if any(g == 0 for g in f.textToGlyphs(s)):
        for fallback in ("sans", "book", "number", "mono"):
            f = font(fallback, size)
            if all(f.textToGlyphs(s)):
                kind = fallback
                break
        else:
            raise ValueError(f"No single available font covers text: {s}")
    w = f.measureText(s)
    if w > width:
        f = font(kind, round(size * width / w, 1))
        w = f.measureText(s)
    offset = 0.36 if kind != "mono" else 0.30
    a.C.drawString(s, x - w * align, y + f.getSize() * offset, f, paint(color, 0, alpha))


def colors(dark):
    return {
        "fg": WHITE if dark else INK,
        "bg": INK if dark else PAPER,
        "ink": INK,
        "paper": PAPER,
        "red": "#FF5741" if dark else "#D83220",
        "white": WHITE,
        "soft": "#454444" if dark else "#CDC5B6",
        "muted": "#BBB8B1" if dark else "#696458",
    }


def out(p):
    return 1 - (1 - clamp(p)) ** 4


def track(keys, p):
    if p <= keys[0][0]:
        return keys[0][1:]
    for k, n in itertools.pairwise(keys):
        if p <= n[0]:
            q = step(p - k[0], n[0] - k[0])
            return [x + (y - x) * q for x, y in zip(k[1:], n[1:])]
    return keys[-1][1:]


@lru_cache(96)
def torn(w, h):
    rng = np.random.default_rng(13)
    pts = []
    for x, y, u, v in [
        (-w / 2, -h / 2, w, 0),
        (w / 2, -h / 2, 0, h),
        (w / 2, h / 2, -w, 0),
        (-w / 2, h / 2, 0, -h),
    ]:
        n = int((abs(u) + abs(v)) / 5) + 1
        for i in range(n):
            r = float(rng.normal(0, 1.85))
            pts.append((x + u * i / n + (r if v else 0), y + v * i / n + (r if u else 0)))
    p = sk.Path()
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    p.close()
    return p


def strip(x, y, w, h, c):
    with group(x, y):
        a.C.drawPath(torn(w, h), paint(c))


def stamp(text, x, y, size, c, w=1100, bg=WHITE):
    width = min(font("sans", size).measureText(text) + size, w)
    strip(x, y, width, size * 1.5, c)
    write(text, x, y, size, bg, width=width - size * 0.65)


def raster(img, x, y, w, h, crop=(0, 0, 1, 1), cover=False):
    u, v, r, s = crop
    iw, ih = img.width(), img.height()
    sw, sh = r * iw, s * ih
    scale = (max if cover else min)(w / sw, h / sh)
    dw, dh = scale * sw, scale * sh
    src = sk.Rect.MakeXYWH(u * iw, v * ih, sw, sh)
    dst = sk.Rect.MakeXYWH(x - dw / 2, y - dh / 2, dw, dh)
    a.C.drawImageRect(img, src, dst, sk.SamplingOptions(sk.FilterMode.kLinear))


def path(points, q, c, sw, tip, pulse, t):
    if q <= 0:
        return
    m = len(points) - 1
    k = min(int(m * q), m - 1)

    def pos(u):
        i = min(int(m * u), m - 1)
        return tuple(a.interp(x, y, m * u - i) for x, y in zip(points[i], points[i + 1]))

    x, y = pos(q)
    chain(points[: k + 1] + [(x, y)], c, sw)
    if tip:
        u, v = points[k]
        if (x, y) == (u, v) and k:
            u, v = points[k - 1]
        with group(x, y, 1, math.degrees(math.atan2(y - v, x - u))):
            shape([(4, 0), (-15, -9), (-15, 9)], c, None)
    if pulse:
        disk(*pos((t * 0.49) % 1 * q), sw + 5, c)


def layer(l, t, pal):
    if t < l["onset"] or t >= l["end"]:
        return
    dt = t - l["onset"]
    p = clamp(dt / (l["end"] - l["onset"]))
    typ = l["type"]
    fx = l.get("fx", "draw" if typ in ("rule", "path", "matrix", "counter") else "rise")
    q = clamp(dt / l.get("duration", 0.42)) if fx != "cut" else 1
    u = out(q)
    x, y, s, r, alpha = track(l["motion"], p) if "motion" in l else (0, 0, 1, 0, 1)
    x += l.get("x", 0)
    y += l.get("y", 0)
    color = pal[l.get("color", "red" if typ in ("stamp", "rule", "disc") else "fg")]
    size, sw = l.get("size", 62), l.get("stroke", 0)
    alpha *= l.get("opacity", 1)
    if fx in ("stamp", "rise", "fade"):
        alpha *= min(1, q * 3)
    if fx == "rise":
        y += 32 * (1 - u)
    elif fx == "stamp":
        s *= 1 + 0.35 * (1 - u)
    if alpha <= 0.002:
        return
    with group(x, y, s, r + l.get("angle", 0), alpha):
        w, h = l.get("w", 470), l.get("h", 300)
        if typ == "text":
            txt = l["text"]
            if fx == "type":
                txt = txt[: math.ceil(len(txt) * q)]
            write(
                txt,
                0,
                0,
                size,
                color,
                l.get("font", "sans"),
                l.get("maxw", 1430),
                {"center": 0.5, "left": 0, "right": 1}[l.get("align", "center")],
            )
        elif typ == "stamp":
            stamp(
                l["text"],
                0,
                0,
                size,
                color,
                l.get("maxw", 1300),
                INK if color in (PAPER, WHITE) else WHITE,
            )
        elif typ == "counter":
            v = a.interp(*l["values"], step(q, 1))
            write(f"{v:.{l.get('precision', 0)}f}" + l.get("unit", ""), 0, 0, size, color, "number")
        elif typ == "disc":
            disk(0, 0, size, color if not sw else None, color if sw else None, sw)
        elif typ == "box":
            rect(
                -w / 2,
                -h / 2,
                w * (u if fx == "draw" else 1),
                h,
                color if not sw else None,
                0,
                color if sw else None,
                sw,
            )
        elif typ == "rule":
            line(-w / 2, 0, -w / 2 + w * u, 0, color, sw or 5)
        elif typ == "image":
            mask = l.get("mask", "none")
            if mask == "oval":
                oval = sk.Path()
                oval.addOval(sk.Rect.MakeXYWH(-w / 2, -h / 2, w, h))
                a.C.clipPath(oval, True)
            elif mask == "paper":
                a.C.clipPath(torn(w, h), True)
            raster(MEDIA[l["file"]], 0, 0, w, h, l.get("crop", (0, 0, 1, 1)), cover=mask != "none")
        elif typ == "path":
            path(l["points"], step(q, 1), color, sw or 4, l.get("tip"), l.get("pulse"), dt)
        elif typ == "matrix":
            dx, dy = w / l["cols"], h / l["rows"]
            gap = min(dx, dy) * 0.07
            count = len(l["cells"])
            for k, v in enumerate(l["cells"]):
                if k > count * q:
                    break
                i, j = divmod(k, l["cols"])
                rect(
                    j * dx - w / 2 + gap,
                    i * dy - h / 2 + gap,
                    dx - 2 * gap,
                    dy - 2 * gap,
                    color,
                    a=0.12 + 0.88 * v,
                )


def sheet(b, p):
    rows = b["rows"]
    with group(12, 14):
        strip(800, 433, 1090, 592, "#000000")
    strip(800, 433, 1090, 592, WHITE)
    write(b["heading"], 332, 202, 53, INK, "book", 938, 0)
    line(332, 254, 1268, 254, INK, 2.7)
    gap = 418 / len(rows)
    for i, (name, num) in enumerate(rows):
        y = 270 + gap * (i + 0.5)
        size = min(42, gap * 0.62)
        if i in b.get("highlight", []):
            u = out((p - 0.11 - 0.34 * i / len(rows)) / 0.22)
            if u > 0:
                rect(992, y - gap * 0.39, 276 * u, gap * 0.78, "#FFAC8B")
        write(name, 332, y, size, INK, "book", 626, 0)
        write(num, 1247, y, size, INK, "number", 236, 1)
    line(332, 699, 1268, 699, INK, 2.5)


def statistics(b, p, c):
    vals = b["values"]
    names = b["names"]
    decimals = b.get("precision", 0)
    unit = b.get("unit", "")
    fg, red = c["fg"], c["red"]

    def fmt(v):
        return f"{v:.{decimals}f}"

    if b["kind"] == "metric_compare":
        left, right = vals
        diff = right - left
        x, y = (365, 1235) if diff >= 0 else (1235, 365)
        if diff == 0:
            x = y = 800
        progress = step(p - 0.20, 0.48)
        line(158, 409, 1442, 409, c["muted"], 2)
        for i in range(41):
            xx = 158 + 1284 * i / 40
            line(xx, 425, xx, 425 + (16 if i % 5 == 0 else 7), c["muted"], 2)
        for i, xx in enumerate([x, y]):
            alpha = 1 if i == 0 else step(p - 0.49, 0.13)
            if x == y and i:
                continue
            write(fmt(vals[i]), xx, 314, 131, fg, "number", 460, alpha=alpha)
            write(names[i], xx, 521, 41, fg, width=530, alpha=alpha)
        if x == y:
            write(names[1], 800, 577, 32, fg)
        if progress:
            end = a.interp(x, y, progress)
            line(x, 409, end, 409, red, 9)
            disk(end, 409, 27, red, a=0.2)
            disk(end, 409, 14, red)
        disk(x, 409, 14, fg)
        write(unit, 800, 650 if x == y else 511, 36, c["muted"], "mono", 290)
        u = step(p - 0.645, 0.08)
        if u:
            with group(800, 278, 1.26 - 0.26 * u, -2, u):
                stamp(f"{diff:+.{decimals}f}", 0, 0, 72, red, 375, INK if fg == WHITE else WHITE)
        return
    minimum, maximum = min(vals), max(vals)
    rng = maximum - minimum or 1
    pts = [
        (160 + 1280 * i / (len(vals) - 1), 605 - 307 * (v - minimum) / rng) for i, v in enumerate(vals)
    ]
    for i in range(5):
        yy = 605 - 307 * i / 4
        line(160, yy, 1440, yy, c["soft"], 1.4)
    q = step(p - 0.035, 0.78)
    j = q * (len(pts) - 1)
    k = min(int(j), len(pts) - 2)
    x, y = [a.interp(v, w, j - k) for v, w in zip(pts[k], pts[k + 1])]
    segment = pts[: k + 1] + [(x, y)]
    shape(segment + [(x, 605), (160, 605)], red, None, a=0.19)
    chain(segment, fg, 5)
    for xx, yy in segment[:-1]:
        if len(pts) < 32:
            disk(xx, yy, 6, fg)
    disk(x, y, 22, red, a=0.19)
    disk(x, y, 12, red)
    v = vals[round(j)] if b.get("discrete") else a.interp(vals[k], vals[k + 1], j - k)
    # Keep the live reading in its own band even on a descending segment.
    a.dotted(x, 254, x, y - 25, red, 2.5, 12)
    write(fmt(v) + " " + unit, max(382, min(1218, x)), 191, 74, fg, "number", 454)
    write(names[0], 160, 667, 32, fg, width=585, align=0)
    write(names[1], 1440, 667, 32, fg, width=585, align=1)


def typeset(lines, x, width, p, c):
    step_y = min(207, 518 / len(lines))
    for i, txt in enumerate(lines):
        q = out((p - 0.075 * i) / 0.17) if i else 1
        write(
            txt,
            x,
            422 + step_y * (i - (len(lines) - 1) / 2) + 35 * (1 - q),
            min(193, step_y * 0.86),
            c["red" if i == len(lines) - 1 else "fg"],
            "serif",
            width,
            alpha=q,
        )


def mechanism(b, p, c):
    nodes = b["nodes"]
    for i, (src, dst, w) in enumerate(b["links"]):
        start = 0.33 * i / len(b["links"])
        q = out((p - start) / 0.41)
        if q <= 0:
            continue
        x, y = nodes[src][1:]
        u, v = nodes[dst][1:]
        col = c["red" if w >= 0.5 else "muted"]
        line(x, y, a.interp(x, u, q), a.interp(y, v, q), col, 2 + w * 10)
        pt = min(q, (p - start) * 2 % 1)
        disk(a.interp(x, u, pt), a.interp(y, v, pt), 8 + w * 8, col)
    for label, x, y in nodes:
        w = min(font("sans", 45).measureText(label) + 52, 340)
        rect(x - w / 2, y - 45, w, 90, c["bg"], 0, c["fg"], 3)
        write(label, x, y, 45, c["fg"], width=w - 32)


def timeline(b, p, c):
    names = b["names"]
    line(161, 440, 1439, 440, c["soft"], 5)
    q = clamp(p / 0.8)
    line(161, 440, 161 + 1278 * q, 440, c["red"], 6)
    for i, name in enumerate(names):
        u = i / (len(names) - 1)
        x = 161 + 1278 * u
        active = q >= u
        co = c["red"] if active else c["muted"]
        disk(x, 440, 17 if active else 9, co)
        write(f"{i + 1:02d}", x, 315, 86, co, "mono")
        write(name, x, 533, 49, c["fg"] if active else co, width=min(290, 1180 / (len(names) - 1)))


def render(b, t, p, c):
    kind = b["kind"]
    if kind == "kinetic_text":
        typeset(b["lines"], 800, 1380, p, c)
    elif kind == "split_screen":
        typeset(b["left"], 400, 655, p, colors(True))
        typeset(b["right"], 1200, 655, p, colors(False))
    elif kind == "document_zoom":
        # A mild rostrum move if the author did not direct one.
        zoom = 1 if "camera" in b else 0.96 + 0.085 * step(p, 1)
        with group(800, 435, zoom), group(-800, -435):
            sheet(b, p)
    elif kind in ("metric_compare", "line_chart"):
        statistics(b, p, c)
    elif kind == "mechanism":
        mechanism(b, p, c)
    elif kind == "timeline":
        timeline(b, p, c)
    elif kind == "broll":
        fps, frames = CLIPS[id(b)]
        img = jpeg(frames[min(len(frames) - 1, int((t - b["onset"]) * fps))])
        raster(img, 800, 450, 1600, 900, cover=True)
    for l in b.get("layers", []):
        layer(l, t, c)


def legacy(shot, t, story, ch, c):
    # Keep the existing illustration and timing intact.
    import stage

    if shot["layout"] in ("scene", "cover"):
        stage.body(story, ch, shot, t)
        return
    items = shot["items"]
    for i, item in enumerate(items):
        u = out((t - item["onset"] + 0.08) / 0.39)
        if u == 0:
            continue
        x = 800 + (i - (len(items) - 1) / 2) * min(620, 1460 / len(items))
        if i and shot["layout"] == "flow":
            dx = min(620, 1460 / len(items)) / 2
            path([(x - dx - 40, 415), (x - dx + 40, 415)], u, c["red"], 5, True, False, 0)
        count = item.get("count", 1)
        with group(x, 394 + 35 * (1 - u), 1, 0, u):
            for n in range(count):
                stage.icon(item, (n - (count - 1) / 2) * min(245, 570 / count), 0, min(1.14, 1.9 / count))
            label = (str(count) + "   " if count > 1 else "") + item["label"]
            write(label, 0, 186, 53, c["fg"], "serif", 1370 / len(items))
            if shot["layout"] == "checks":
                if item.get("tone") == "alert":
                    stamp("×", 0, -176, 36, c["red"])
                else:
                    chain([(-21, -177), (-5, -161), (23, -192)], c["fg"], 8)
    if shot.get("note"):
        write(shot["note"], 800, 701, 40, c["red"], alpha=step(t - items[-1]["onset"] + 0.1, 0.32))


def background(pixels, dark):
    # Keep texture locked to the canvas to avoid flicker and unnecessary bitrate.
    h, w = pixels.shape[:2]
    y, x = np.ogrid[-1 : 1 : h * 1j, -1 : 1 : w * 1j]
    rng = np.random.default_rng(137)
    grain = rng.normal(0, 3.0, (h, w)) + rng.normal(0, 0.65, (h, 1))
    light = grain - (x * x + y * y) * 6
    data = np.empty_like(pixels)
    for j, n in enumerate((28, 28, 28) if dark else (220, 234, 241)):
        data[:, :, j] = np.clip(n + light, 0, 255)
    data[:, :, 3] = 255
    return data


class Director:
    def __init__(self, story, pixels):
        self.story = story
        self.pixels = pixels
        self.bg = [background(pixels, d) for d in (False, True)]
        self.cuts = []
        for i, ch in enumerate(story["chapters"]):
            for j, sh in enumerate(ch["shots"]):
                cut = ch["start"] if not j else (ch["shots"][j - 1]["end"] + sh["start"]) / 2
                self.cuts.append((cut, i, ch, sh))

    def draw(self, t):
        _, _, ch, sh = next(s for s in reversed(self.cuts) if s[0] <= t)
        a.now = t
        tm = max(sh["start"], min(sh["end"] - 1e-7, t))
        seq = sh["layout"] == "sequence"
        b = next(it for it in reversed(sh["items"]) if it["onset"] <= tm) if seq else {}
        dark = b.get("theme") == "ink"
        split = b.get("kind") == "split_screen"
        c = colors(dark)
        np.copyto(self.pixels, self.bg[False if split else dark])
        if split:
            w = self.pixels.shape[1] // 2
            self.pixels[:, :w] = self.bg[1][:, :w]
            line(800, 0, 800, 900, c["red"], 6)
        if seq:
            p = (tm - b["onset"]) / (b["end"] - b["onset"])
            cx, cy, s, r, alpha = track(b["camera"], p) if "camera" in b else (800, 450, 1, 0, 1)
            with group(800, 450, s, r, alpha), group(-cx, -cy):
                render(b, tm, p, c)
        else:
            legacy(sh, tm, self.story, ch, c)
        # Only explicit annotations survive. The shared navigation already identifies the section.
        if b.get("label") or b.get("ref") or sh.get("tag"):
            if b.get("kind") == "broll":
                rect(0, 0, 1600, 97, c["bg"], a=0.94)
            left = colors(True) if split else c
            right = colors(False) if split else c
            write(b.get("label", sh.get("tag", "")), 79, 59, 29, left["fg"], width=695, align=0)
            write(b.get("ref", ""), 1520, 59, 26, right["muted"], "mono", 701, 1)
        return sh, (c["bg"], c["fg"], c["red"]), False
