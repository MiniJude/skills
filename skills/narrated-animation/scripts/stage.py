"""Frame compositor. The sample clock in timeline.json drives every movement."""

from math import ceil, sin

import art
import numpy as np
import skia as sk
from art import (
    BG,
    BL,
    ICONS,
    OL,
    RL,
    RS,
    SD,
    TM,
    YL,
    M,
    N,
    T,
    W,
    Y,
    arc,
    clamp,
    col,
    disk,
    dotted,
    drawpop,
    font,
    ground,
    group,
    line,
    pointer,
    rect,
    shape,
    star,
    step,
    strokecheck,
    text,
)

TONES = {"blue": (BL, N), "good": (TM, T), "warm": (YL, N), "alert": (RL, RS)}
LAYOUTS = {"cover": (1, 1), "flow": (1, 4), "checks": (1, 4), "compare": (2, 2), "groups": (2, 2)}


def icon(item, x, y, s):
    ICONS[item["icon"]](x, y, s)


def cover(story, ch, shot, t):
    item = shot["items"][0]
    dt = t - shot["start"]
    title = ch["title"]
    # Two balanced lines at the punctuation when possible.
    if len(title) > 9:
        split = min(
            range(1, len(title)),
            key=lambda i: abs(i - len(title) / 2) - (3 if title[i - 1] in "，、：？" else 0),
        )
        lines = [title[:split], title[split:]]
    else:
        lines = [title]
    text(story.get("series", ""), 96, 103, 35, T, 690, "left", maxw=865)
    for i, part in enumerate(lines):
        y = 375 + (i - (len(lines) - 1) * 0.5) * 112
        text(part, 94, y, 79, N, 815, "left", maxw=856)
    line(97, 538, 97 + 400 * step(dt + 0.55, 0.95), 538, Y, 12)
    text(shot.get("note", ""), 96, 611, 38, T, 660, "left", maxw=845)
    x, y = 1235, 431
    disk(x, y, 238, TM)
    arc(x, y, 254, 254, 208 + 4 * t, 45, N, 3)
    arc(x, y, 254, 254, -25 + 4 * t, 62, N, 3)
    ground(x, y + 166, 275)
    with group(x, y + 6 * sin(2 * t), 1.28, -3 + sin(t * 2)):
        icon(item, 0, 0, 1)
    for dx, dy, size in [(-216, -161, 0.92), (232, 130, 0.56), (-190, 180, 0.59)]:
        star(x + dx, y + dy, size)
    with drawpop(x, 174, step(t - item["onset"] + 0.16, 0.40)):
        w = min(443, font(31, 670).measureText(item["label"]) + 72)
        rect(-w / 2, -41, w, 82, W, 22, N)
        shape([(-57, 39), (-56, 58), (-29, 39)], W, N, 4)
        line(-55, 39, -32, 39, W, 5)
        text(item["label"], 0, 0, 31, N, 670, maxw=w - 43)


def header(story, ch, index, shot):
    skip = int(story["chapters"][0]["shots"][0]["layout"] == "cover")
    index -= skip
    total = len(story["chapters"]) - skip
    rect(82, 65, 102, 88, Y, 22, N)
    text(f"{index + 1:02}", 133, 110, 46, N, 750, maxw=84)
    text(ch["title"], 217, 109, 53, N, 790, "left", maxw=969)
    text(story.get("series", ""), 1514, 103, 28, SD, 620, "right", maxw=290)
    line(84, 184, 1516, 184, N, 3)
    pitch = min(98, 1100 / total)
    for j in range(total):
        rect(84 + pitch * j, 178, pitch - 6, 12, M if j < index else (Y if j == index else BG), 6, N, 2.6)
    if shot.get("tag"):
        rect(1284, 160, 232, 48, TM, 24, N, 2.5)
        text(shot["tag"], 1400, 184, 26, T, 660, maxw=208)


def flow(shot, t):
    items = shot["items"]
    n = len(items)
    checks = shot["layout"] == "checks"
    pitch = 1440 / n
    scale = (1.27, 1.06, 0.94, 0.78)[n - 1]
    for i, item in enumerate(items):
        x = 800 + (i - (n - 1) / 2) * pitch
        y = 410
        dt = t - item["onset"]
        enter = step(dt + 0.16, 0.45)
        bg, fg = TONES[item.get("tone", ("blue", "good", "warm", "blue")[i])]
        if i and not checks:
            pointer(x - pitch + 165 * scale, y, x - 165 * scale, y, step(dt + 0.36, 0.44), T)
        if enter < 1:
            disk(x, y, 104 * scale, None, OL, 3, a=1 - enter)
            text(str(i + 1), x, y, 42, SD, a=1 - enter)
        if enter <= 0:
            continue
        with drawpop(x, y, enter):
            if checks or n == 1:
                disk(0, 0, 147 * scale, bg)
                arc(0, 0, 155 * scale, 155 * scale, 234 + t * 4, 47, N, 3)
            else:
                ground(0, 121 * scale, 207 * scale)
            icon(item, 0, 0, scale)
            if checks:
                strokecheck(112 * scale, 95 * scale, 1.28, item.get("tone") != "alert", step(dt - 0.05, 0.29))
            text(item["label"], 0, 195, 33, fg, 680, maxw=pitch - 42)


def panels(shot, t):
    for i, item in enumerate(shot["items"]):
        x = 441 + 718 * i
        color, fg = TONES[item.get("tone", ("blue", "good")[i])]
        p = step(t - item["onset"] + 0.18, 0.44)
        rect(x - 332, 259, 664, 380, color, 43, N, 4, 0.28 + 0.72 * p)
        if p < 0.95:
            text("?", x, 445, 89, SD, 740, a=1 - p)
        count = item.get("count", 1)
        for k in range(count):
            u = step(t - item["onset"] + 0.18 - k * 0.045, 0.41)
            with drawpop(x + (k - (count - 1) / 2) * min(285, 590 / count), 415, u):
                icon(item, 0, 0, min(1, 1.78 / count))
        with group(x, 575, a=p):
            if shot["layout"] == "groups":
                disk(-240, 0, 35, W, N, 3)
                text(str(count), -240, 0, 38, N, 690)
            text(item["label"], 0, 0, 34, fg, 670, maxw=390 if "count" in item else 595)
    dotted(800, 287, 800, 618, N, 4, 17)


def body(story, ch, shot, t):
    if shot["layout"] == "cover":
        cover(story, ch, shot, t)
        return
    if shot["layout"] in {"groups", "compare"}:
        panels(shot, t)
    else:
        flow(shot, t)
    if shot.get("note"):
        last = max(it["onset"] for it in shot["items"])
        when = min(last + 0.13, shot["end"] - 1.45)
        with group(a=step(t - when, 0.36)):
            text(shot["note"], 800, 701, 34, T, 675, maxw=1380)


def compose(story, t):
    art.now = t
    chapters = story["chapters"]
    index = next((i for i, ch in enumerate(chapters) if t < ch["end"]), len(chapters) - 1)
    ch = chapters[index]
    shots = ch["shots"]
    for j, shot in enumerate(shots):
        a = 0 if j == 0 else (shots[j - 1]["end"] + shot["start"]) / 2
        b = story["duration"] if j == len(shots) - 1 else (shots[j + 1]["start"] + shot["end"]) / 2
        if a <= t < b and shot["layout"] != "cover":
            header(story, ch, index, shot)
        alpha = min(
            1 if not j else step(t - a + 0.18, 0.36), 1 if j == len(shots) - 1 else step(b - t + 0.18, 0.36)
        )
        if alpha > 0:
            with group((1 - alpha) * (-45 if t > shot["start"] else 45), 0, a=alpha):
                body(story, ch, shot, t)
        for cap in shot["captions"]:
            if cap["start"] <= t < cap["end"]:
                width = min(1510, font(38, 600).measureText(cap["text"]) + 72)
                with group(a=min(step(t - shot["start"] + 0.04, 0.06), step(shot["end"] + 0.12 - t, 0.07))):
                    rect(800 - width / 2, 769, width, 84, N, 22)
                    text(cap["text"], 800, 810, 38, W, 600, maxw=width - 65)
    # The entire canvas is covered at the chapter boundary, inside a speech pause.
    for ch in chapters[1:]:
        if abs(t - ch["start"]) < 0.33:
            p = (t - ch["start"] + 0.33) / 0.66
            for offset, color in [(0, Y), (0.055, N), (0.11, M)]:
                left = -510 + 2580 * step(p - 0.425 - offset, 0.45)
                right = -510 + 2580 * step(p - offset, 0.45)
                if right > left:
                    shape([(left + 340, 0), (right + 340, 0), (right, 900), (left, 900)], color, None)
    line(0, 896, 1600, 896, OL, 7)
    line(0, 896, 1600 * clamp(t / story["duration"]), 896, T, 7)


class Stage:
    def __init__(self, width):
        height = width * 9 // 16
        self.pixels = np.zeros((height, width, 4), dtype=np.uint8)
        info = sk.ImageInfo.Make(
            width, height, sk.ColorType.kBGRA_8888_ColorType, sk.AlphaType.kPremul_AlphaType
        )
        self.surface = sk.Surface.MakeRasterDirect(info, self.pixels, width * 4)
        canvas = art.C = self.surface.getCanvas()
        canvas.scale(width / 1600, width / 1600)
        canvas.clear(col(BG))
        for x in range(0, 1601, 32):
            for y in range(0, 890, 32):
                disk(x, y, 1.28, "#768C99", a=0.195)
        self.paper = self.pixels.copy()

    def draw(self, story, t):
        art.C = self.surface.getCanvas()
        np.copyto(self.pixels, self.paper)
        compose(story, t)
        return memoryview(self.pixels).cast("B")


def previews(story, directory):
    full = Stage(1600)
    full.draw(story, min(1.1, story["chapters"][0]["shots"][0]["end"] - 0.08))
    full.surface.makeImageSnapshot().save(str(directory / "poster.png"), sk.kPNG)
    stage = Stage(640)
    picks = [max(shot["start"], shot["end"] - 0.22) for ch in story["chapters"] for shot in ch["shots"]]
    for start in range(0, len(picks), 12):
        times = picks[start : start + 12]
        sheet = sk.Surface(1280, 360 * ceil(len(times) / 2))
        c = sheet.getCanvas()
        c.clear(col(BG))
        for i, t in enumerate(times):
            stage.draw(story, t)
            c.drawImage(stage.surface.makeImageSnapshot(), 640 * (i % 2), 360 * (i // 2))
        sheet.makeImageSnapshot().save(str(directory / f"frames-{start // 12 + 1:02}.png"), sk.kPNG)
