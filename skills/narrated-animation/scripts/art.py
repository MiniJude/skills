"""Single-process Skia canvas. All coordinates use a 1600 by 900 logical stage."""

import math
import os
from contextlib import contextmanager
from functools import lru_cache
from math import sin
from pathlib import Path

import skia as sk

N = "#132E43"
D = "#0E263A"
SD = "#435E6D"
BG = "#FAF9F2"
W = "#FFFFFF"
P = "#DFE8E6"
OL = "#BCCDCB"
M = "#48DDB5"
T = "#007461"
TM = "#D3F5E9"
Y = "#FFC552"
YL = "#FFE7A7"
B = "#77A7FA"
BL = "#DCE9FF"
R = "#EF6953"
RS = "#BD3928"
RL = "#FFE0D6"
G = "#F2F3EA"
now = 0
C = None
_typeface = None


def clamp(x):
    return min(1, max(0, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def step(t, d=0.6):
    return ease(t / d)


def interp(a, b, p):
    return a + (b - a) * p


def pop(x):
    x = clamp(x)
    return 1 + 2.28 * (x - 1) ** 3 + 1.28 * (x - 1) ** 2


def col(h, a=1):
    return (round(255 * clamp(a)) << 24) | int(h[1:], 16)


def paint(h, st=0, a=1):
    z = sk.Paint(Color=col(h, a), AntiAlias=True)
    if st:
        z.setStyle(sk.Paint.kStroke_Style)
        z.setStrokeWidth(st)
        z.setStrokeCap(sk.Paint.kRound_Cap)
        z.setStrokeJoin(sk.Paint.kRound_Join)
    return z


def rect(x, y, w, h, f=None, r=0, edge=None, sw=4, a=1):
    if w <= 0 or h <= 0:
        return
    v = sk.Rect.MakeXYWH(x, y, w, h)
    if f:
        C.drawRoundRect(v, r, r, paint(f, 0, a))
    if edge:
        C.drawRoundRect(v, r, r, paint(edge, sw, a))


def disk(x, y, r, f, edge=None, sw=4, a=1):
    if r <= 0:
        return
    if f:
        C.drawCircle(x, y, r, paint(f, 0, a))
    if edge:
        C.drawCircle(x, y, r, paint(edge, sw, a))


def oval(x, y, w, h, f, edge=None, sw=4, a=1):
    zone = sk.Rect.MakeXYWH(x - w / 2, y - h / 2, w, h)
    if f:
        C.drawOval(zone, paint(f, 0, a))
    if edge:
        C.drawOval(zone, paint(edge, sw, a))


def arc(x, y, rx, ry, az, sweep, co=N, sw=4, a=1):
    C.drawArc(sk.Rect.MakeXYWH(x - rx, y - ry, rx * 2, ry * 2), az, sweep, False, paint(co, sw, a))


def line(x1, y1, x2, y2, h=N, sw=4, a=1):
    C.drawLine(x1, y1, x2, y2, paint(h, sw, a))


def chain(points, h=N, sw=4, a=1):
    p = sk.Path()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    C.drawPath(p, paint(h, sw, a))


def shape(points, f, edge=N, sw=4, a=1):
    p = sk.Path()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    p.close()
    if f:
        C.drawPath(p, paint(f, 0, a))
    if edge:
        C.drawPath(p, paint(edge, sw, a))


def dotted(x, y, x2, y2, h=OL, sw=3, gap=15, a=1):
    n = max(1, int(math.hypot(x2 - x, y2 - y) / gap))
    for i in range(n + 1):
        disk(interp(x, x2, i / n), interp(y, y2, i / n), sw / 2, h, a=a)


@contextmanager
def group(x=0, y=0, s=1, rot=0, a=1, flip=1):
    C.save()
    if a < 0.9995:
        C.saveLayerAlpha(None, round(255 * clamp(a)))
    C.translate(x, y)
    if rot:
        C.rotate(rot)
    if s != 1 or flip != 1:
        C.scale(max(s, 0.0001) * flip, max(s, 0.0001))
    try:
        yield
    finally:
        if a < 0.9995:
            C.restore()
        C.restore()


def select_font(custom, strings):
    global _typeface
    candidates = (
        [custom]
        if custom
        else [
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/NotoSansSC-VF.ttf",
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc",
            Path("/System/Library/Fonts/PingFang.ttc"),
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        ]
    )
    chars = "".join(sorted(set("0123456789 " + "".join(strings))))
    for file in candidates:
        if not file.is_file():
            continue
        face = sk.Typeface.MakeFromFile(str(file), 2 if file.name == "NotoSansCJK-Regular.ttc" else 0)
        if face is None:
            continue
        missing = [c for c in chars if not face.unicharToGlyph(ord(c))]
        if not missing:
            _typeface = face
            font.cache_clear()
            return file
    raise ValueError("Provide --font with a Chinese TTF/OTF covering all displayed characters. Avoid emoji.")


@lru_cache(maxsize=320)
def font(size, weight, latin=False):
    ft = _typeface
    axes = ft.getVariationDesignParameters() or []
    if any(axis.tag == 0x77676874 for axis in axes):
        position = sk.FontArguments.VariationPosition
        coords = position.Coordinates([position.Coordinate(0x77676874, weight)])
        ft = ft.makeClone(sk.FontArguments().setVariationDesignPosition(position(coords))) or ft
    f = sk.Font(ft, size)
    if not axes and weight >= 660:
        f.setEmbolden(True)
    f.setSubpixel(True)
    f.setHinting(sk.FontHinting.kNone)
    f.setEdging(sk.Font.Edging.kAntiAlias)
    return f


def text(s, x, y, z=36, co=N, wt=650, align="center", a=1, latin=False, maxw=1540):
    f = font(z, wt, latin)
    w = f.measureText(s)
    if w > maxw:
        f = font(round(z * maxw / w, 1), wt, latin)
        w = f.measureText(s)
    l = x - w / 2 if align == "center" else (x if align == "left" else x - w)
    if a > 0:
        C.drawString(s, l, y + f.getSize() * (0.34 if latin else 0.362), f, paint(co, 0, a))
    return w


def drawpop(x, y, p=1, s=1, rot=0):
    return group(x, y + (1 - p) * 26, s * (0.85 + 0.15 * pop(p)), rot, p)


def star(x, y, s, co=Y):
    with group(x, y, s * (0.95 + 0.08 * sin(now * 3 + x))):
        p = sk.Path()
        p.moveTo(0, -30)
        p.quadTo(2, -3, 25, 0)
        p.quadTo(2, 2, 0, 30)
        p.quadTo(-2, 3, -24, 0)
        p.quadTo(-3, -2, 0, -30)
        C.drawPath(p, paint(co))
        C.drawPath(p, paint(N, 2.5))


def strokecheck(x, y, s=1, ok=True, p=1, fill=None):
    with group(x, y, s * pop(p)):
        disk(0, 0, 29, fill or (M if ok else RL), N, 3.5)
        if ok:
            chain([(-13, 0), (-3, 10), (14, -11)], N, 5.5)
        else:
            line(-10, -10, 10, 10, RS, 5)
            line(10, -10, -10, 10, RS, 5)


def ground(x, y, w=260):
    oval(x, y, w, 22, "#DCE3DF", a=0.8)


def pointer(x, y, x2, y2, p=1, co=T, w=5, run=True):
    if p <= 0:
        return
    with group(x, y, rot=math.degrees(math.atan2(y2 - y, x2 - x))):
        dist = math.hypot(y2 - y, x2 - x)
        end = dist * clamp(p)
        line(0, 0, end, 0, co, w)
        chain([(end - 14, -11), (end, 0), (end - 14, 11)], co, w, a=p)
        if run and p > 0.97:
            u = (now * 0.61 + abs(x) * 0.0003) % 1
            disk(12 + u * (dist - 32), 0, 8, Y, N, 2.5, a=min(1, u * 9, (1 - u) * 9))


def doc(x, y, s=1, kind="sheet", color=W, rot=0):
    with group(x, y, s, rot):

        def edge(dx=0, dy=0):
            return [
                (dx - 72, dy - 92),
                (dx + 34, dy - 92),
                (dx + 72, dy - 54),
                (dx + 72, dy + 92),
                (dx - 72, dy + 92),
            ]

        shape(edge(7, 8), N, N, 4)
        shape(edge(), color, N, 5)
        shape([(34, -92), (34, -54), (72, -54)], M, N, 4)
        if kind == "sheet":
            rect(-51, -33, 102, 90, W, 4, N, 3)
            rect(-49, -31, 98, 23, M, 1)
            for xx in [-19, 14]:
                line(xx, -32, xx, 55, N, 2.7)
            for yy in [-7, 15, 36]:
                line(-50, yy, 49, yy, N, 2.7)
            line(-49, -57, 5, -57, N, 6)
            rect(-15, 19, 24, 13, Y, 2)
        elif kind == "rule":
            for j in range(3):
                yy = j * 36 - 25
                chain([(-47, yy), (-39, yy + 8), (-25, yy - 8)], T, 5)
                line(-10, yy, 43, yy, N, 5)
            line(-43, -59, 4, -59, N, 8)
        elif kind == "flow":
            rect(-20, -43, 40, 26, Y, 4, N, 3)
            line(0, -15, 0, 8, N, 3)
            chain([(-36, 30), (-36, 8), (36, 8), (36, 30)], N, 3)
            for x1 in [-36, 36]:
                rect(x1 - 18, 30, 36, 27, M, 4, N, 3)
        elif kind == "cfg":
            for i, (px, fill) in enumerate([(-18, M), (22, Y), (-9, R)]):
                yy = -25 + 39 * i
                line(-47, yy, 44, yy, N, 5)
                disk(px, yy, 11, fill, N, 3.8)
        elif kind == "slide":
            rect(-50, -35, 100, 72, RL, 5, N, 3.6)
            for j, h in enumerate([19, 33, 48]):
                rect(-35 + j * 24, 27 - h, 14, h, (Y, B, M)[j], 1, N, 2.6)
            line(0, 38, 0, 57, N, 3.5)
            line(-27, 58, 27, 58, N, 3.5)


def key(x, y, s=1, rot=0, co=Y):
    with group(x, y, s, rot):
        for dy, fill in [(6, N), (0, co)]:
            with group(0, dy):
                shape(
                    [
                        (-27, -15),
                        (84, -15),
                        (99, 0),
                        (84, 15),
                        (76, 15),
                        (76, 33),
                        (54, 33),
                        (54, 15),
                        (40, 15),
                        (40, 26),
                        (18, 26),
                        (18, 15),
                        (-27, 15),
                    ],
                    fill,
                    N,
                    5,
                )
                disk(-48, 0, 45, fill, N, 5)
                rect(-39, -12, 24, 24, fill)
        disk(-57, 0, 14, BG, N, 4.3)
        line(-15, -5, 73, -5, YL, 5)
        arc(-48, 0, 35, 35, 205, 70, YL, 4.2)


def lock(x, y, s=1, co=Y, opened=False):
    with group(x, y, s):
        arc(0, -15, 33, 39, 180, 180, N, 12)
        line(-33, -15, -33, 4, N, 12)
        if not opened:
            line(33, -15, 33, 6, N, 12)
        rect(-52, 0, 109, 82, N, 17)
        rect(-55, -6, 109, 82, co, 17, N, 5)
        disk(0, 27, 10, N)
        line(0, 29, 0, 48, N, 9)


def shield(x, y, s=1, co=M, mode="check"):
    with group(x, y, s):
        p = sk.Path()
        p.moveTo(0, -108)
        p.quadTo(44, -83, 92, -77)
        p.lineTo(91, -8)
        p.quadTo(90, 66, 0, 110)
        p.quadTo(-90, 66, -91, -8)
        p.lineTo(-92, -77)
        p.quadTo(-44, -83, 0, -108)
        with group(7, 9):
            C.drawPath(p, paint(N, 5))
            C.drawPath(p, paint(N))
        C.drawPath(p, paint(co))
        C.drawPath(p, paint(N, 5))
        if mode == "key":
            key(0, 0, 0.66, -25)
        elif mode == "lock":
            lock(0, -9, 0.83)
        else:
            chain([(-40, -4), (-11, 25), (44, -32)], N, 13)


def bot(x, y, s=1, body=M, rot=0, look=1):
    with group(x, y + 4 * sin(now * 2.3 + x * 0.003), s, rot):
        line(0, -69, 0, -121, N, 7)
        disk(0, -123, 12, Y, N, 5)
        for d in [-1, 1]:
            rect(d * 103 - 13, -40, 26, 51, Y, 10, N, 5)
        rect(-68, 25, 141, 81, N, 30)
        rect(-70, 20, 138, 82, body, 31, N, 5)
        line(-22, 77, 24, 77, N, 6)
        rect(-100, -88, 204, 146, N, 44)
        rect(-104, -95, 204, 145, W, 43, N, 5)
        rect(-81, -66, 161, 91, N, 32)
        for xx in [-32, 32]:
            z = 1 - 0.92 * math.exp(-(((now % 3.3 - 1.72) / 0.074) ** 2))
            rect(xx - 8 + 6 * look, -26 - z * 16, 16, 32 * z, M, 8)
        arc(4 * look, -13, 12, 8, 10, 160, W, 3.6)
        for d in [-1, 1]:
            with group(d * 83, 70 + 4 * sin(now * 3 + d), 1, d * -22):
                rect(-14, -21, 31, 47, W, 15, N, 4.4)


def gateway(x, y, s=1):
    with group(x, y, s):
        rect(-100, -90, 206, 188, N, 22)
        for i in range(3):
            yy = i * 61 - 96
            rect(-106, yy, 206, 57, W, 14, N, 5)
            disk(-77, yy + 28, 8, M if (int(now * 1.8) + i) % 3 else Y, N, 3)
            for j in range(4):
                line(19 + 16 * j, yy + 21, 19 + 16 * j, yy + 36, N, 4)


def coin(x, y, s=1):
    with group(x, y, s):
        for j in range(3):
            cy = 77 - 33 * j
            rect(-84, cy - 24, 168, 26, Y, 1, N, 4)
            oval(0, cy, 168, 42, Y, N, 4)
            rect(-81, cy - 24, 162, 25, Y)
            for i in range(-3, 4):
                line(i * 20, cy - 4 - abs(i) ** 2 * 0.68, i * 20, cy + 12 - abs(i) ** 2 * 0.68, N, 2)
            oval(0, cy - 25, 168, 42, YL, N, 4)
        with group(10, -45 + sin(now * 3) * 4, 1, -11):
            disk(5, 4, 69, N, N, 3)
            disk(0, 0, 69, Y, N, 5)
            disk(0, 0, 54, YL, "#CC862C", 3.5)
            star(0, 0, 1.32, Y)


def db(x, y, s=1, co=B):
    with group(x, y, s):
        for i in [1, 0, -1]:
            yy = 46 * i - 21
            oval(4, yy + 51, 158, 46, N, N, 4)
            oval(0, yy + 46, 158, 46, co, N, 4)
            rect(-79, yy, 158, 46, co)
            line(-79, yy, -79, yy + 47, N, 4.4)
            line(79, yy, 79, yy + 47, N, 4.4)
            oval(0, yy, 158, 46, BL if co == B else TM, N, 4.5)
            disk(50, yy + 37, 5.3, Y, N, 2.5)
            line(-55, yy + 38, -27, yy + 44, W, 4)


def history(x, y, s=1):
    with group(x, y, s):
        rect(-104, -91, 227, 196, N, 19)
        rect(-113, -99, 228, 196, W, 18, N, 5)
        line(-110, -59, 112, -59, N, 4)
        for j, k in enumerate([R, Y, M]):
            disk(-91 + j * 20, -79, 5.6, k, N, 2)
        for j in range(3):
            yy = -31 + j * 45
            disk(-81, yy, 7, [B, M, Y][j], N, 2)
            line(-56, yy, 67 - j * 15, yy, N, 5)


def code(x, y, s=1, mag=True):
    with group(x, y, s):
        rect(-139, -104, 294, 229, N, 22)
        rect(-148, -112, 295, 228, D, 20, N, 5)
        rect(-145, -109, 289, 39, BL, 17)
        rect(-145, -90, 289, 20, BL)
        for j, cc in enumerate([R, Y, M]):
            disk(-119 + j * 22, -90, 6.3, cc, N, 2)
        for i, width in enumerate([108, 160, 123, 164, 106, 194]):
            x1 = -119 + [0, 21, 42, 42, 21, 0][i]
            yy = -43 + 26 * i
            line(x1, yy, x1 + width * 0.45, yy, [B, M, Y][i % 3], 8)
            line(x1 + width * 0.45 + 19, yy, x1 + width, yy, BL, 7)
        if mag:
            with group(66 + sin(now * 1.6) * 36, 25 + 24 * sin(now * 2.1)):
                line(34, 34, 82, 82, N, 24)
                line(34, 34, 82, 82, Y, 13)
                disk(0, 0, 59, W, N, 6)
                disk(0, 0, 47, BL, N, 3)
                chain([(-16, -12), (-30, 0), (-16, 12)], T, 5)
                chain([(16, -12), (30, 0), (16, 12)], T, 5)
                line(6, -19, -6, 19, N, 5)


def person(x, y, s=1, co=B, label=""):
    with group(x, y, s):
        disk(0, 0, 99, W, N, 5)
        disk(0, -27, 41, co, N, 5)
        p = sk.Path()
        p.moveTo(-73, 64)
        p.cubicTo(-65, 6, 65, 6, 73, 64)
        p.quadTo(0, 132, -73, 64)
        C.drawPath(p, paint(co))
        C.drawPath(p, paint(N, 5))


def image(x, y, s=1):
    with group(x, y, s):
        rect(-118, -88, 248, 188, N, 22)
        rect(-124, -95, 248, 188, W, 22, N, 5)
        rect(-105, -76, 210, 149, BL, 12, N, 4)
        disk(56, -37, 21, Y, N, 4)
        shape([(-105, 34), (-40, -36), (53, 73), (-105, 73)], M, N, 4)
        shape([(-22, 73), (40, 4), (105, 55), (105, 73)], T, N, 4)
        star(-42, -43, 0.44)


def browser(x, y, s=1):
    with group(x, y, s):
        rect(-126, -90, 268, 200, N, 20)
        rect(-134, -100, 268, 202, W, 20, N, 5)
        rect(-114, -44, 108, 125, BL, 9, N, 4)
        for i, fill in enumerate((R, Y, M)):
            disk(-107 + i * 19, -73, 5.5, fill, N, 2)
        line(-130, -50, 130, -50, N, 4)
        for j, length in enumerate((82, 66, 82, 47)):
            line(18, j * 30 - 24, 18 + length, j * 30 - 24, T if j == 0 else N, 6)
        image(-60, 18, 0.33)


def clock(x, y, s=1):
    with group(x, y, s):
        disk(4, 7, 104, N, N, 4)
        disk(0, 0, 104, W, N, 5)
        for i in range(12):
            with group(rot=i * 30):
                line(0, -86, 0, -75, N, 4)
        line(0, 0, 0, -50, N, 7)
        line(0, 0, 45, 14, N, 7)
        with group(rot=now * 58):
            line(0, 18, 0, -68, RS, 4)
        disk(0, 0, 9, Y, N, 3)


def chart(x, y, s=1):
    with group(x, y, s):
        for i, (h, color) in enumerate(((68, B), (116, M), (160, Y))):
            left = -94 + i * 70
            rect(left, 84 - h, 49, h, color, 6, N, 5)
        line(-112, 88, 112, 88, N, 6)
        chain([(-96, -12), (-74, -30), (-38, -26), (-6, -73), (57, -106)], N, 5)
        chain([(30, -113), (57, -106), (48, -81)], N, 5)


ICONS = {
    "bot": bot,
    "db": db,
    "coin": coin,
    "key": key,
    "lock": lock,
    "shield": shield,
    "code": code,
    "server": gateway,
    "list": history,
    "person": person,
    "browser": browser,
    "image": image,
    "clock": clock,
    "chart": chart,
    **{
        kind: (lambda x, y, s, kind=kind: doc(x, y, s, kind))
        for kind in ("sheet", "rule", "flow", "cfg", "slide")
    },
}
