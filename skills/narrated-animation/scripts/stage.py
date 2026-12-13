"""Frame compositor. The sample clock in timeline.json drives every movement."""

from math import ceil, sin

import art
import neticons
import numpy as np
import presenter
import scenes
import skia as sk
import storyline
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
    col,
    disk,
    dotted,
    drawpop,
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
LAYOUTS = {"cover": (1, 1), "flow": (1, 4), "checks": (1, 4), "compare": (2, 2), "groups": (2, 2), "scene": (1, 5)}


def icon(item, x, y, s):
    name = item["icon"]
    if name.startswith("net:"):
        if neticons.draw(name[4:], x, y, s):
            return
        name = "image"
    ICONS[name](x, y, s)


def cover(story, ch, shot, t):
    """One prominent subject with the opening question underneath."""
    item = shot["items"][0]
    dt = t - shot["start"]
    x, y = 800, 268
    disk(x, y, 185, TM)
    arc(x, y, 197, 197, 208 + 4 * t, 45, N, 3)
    arc(x, y, 197, 197, -25 + 4 * t, 62, N, 3)
    with group(x, y + 5 * sin(2*t), 1.28, -3 + sin(t*2)):
        icon(item, 0, 0, 1)
    for dx, dy, size in [(-217,-108,0.82),(209,54,0.64),(-155,149,0.53)]:
        star(x+dx, y+dy, size)
    if item["label"] not in ch["title"]:
        text(item["label"], 1042, 190, 32, T, 700, "left", maxw=421, a=step(t-item["onset"]+0.1,0.4))
    text(ch["title"], 800, 550, 74, N, 815, maxw=1440)
    k = 173 * step(dt+0.5, 0.92)
    line(800-k, 624, 800+k, 624, Y, 10)
    text(shot.get("note", ""), 800, 679, 37, T, 660, maxw=1340)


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
    if shot["layout"] == "scene":
        scenes.draw(shot, t)
    elif shot["layout"] in {"groups", "compare"}:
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
    active = shots[0]
    for j, shot in enumerate(shots):
        a = 0 if j == 0 else (shots[j - 1]["end"] + shot["start"]) / 2
        b = story["duration"] if j == len(shots) - 1 else (shots[j + 1]["start"] + shot["end"]) / 2
        if a <= t < b:
            active = shot
            if shot.get("tag"):
                text(shot["tag"], 800, 121, 37, T, 710, maxw=1320)
        alpha = min(
            1 if not j else step(t - a + 0.18, 0.36), 1 if j == len(shots) - 1 else step(b - t + 0.18, 0.36)
        )
        if alpha > 0:
            with group((1 - alpha) * (-45 if t > shot["start"] else 45), 0, a=alpha):
                body(story, ch, shot, t)

    # The entire canvas is covered at the chapter boundary, inside a speech pause.
    half = 0.135 if story.get("pace") == "brisk" else 0.33
    for ch in chapters[1:]:
        if abs(t - ch["start"]) < half:
            p = (t - ch["start"] + half) / (2 * half)
            for offset, color in [(0, Y), (0.055, N), (0.11, M)]:
                left = -510 + 2580 * step(p - 0.425 - offset, 0.45)
                right = -510 + 2580 * step(p - offset, 0.45)
                if right > left:
                    shape([(left + 340, 0), (right + 340, 0), (right, 900), (left, 900)], color, None)
    return active



class Stage:
    def __init__(self, width, project=None):
        self.project = project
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
        if not hasattr(self, "navigation"):
            self.navigation = storyline.Navigation(story)
        style = story.get("style", "education")
        if self.project is not None:
            shot, colors, dark = self.project.draw(story, t, self.pixels)
        elif style in ("documentary", "technical"):
            if not hasattr(self, "editor"):
                if style == "technical":
                    from technical import Director
                else:
                    from editorial import Director
                self.editor = Director(story, self.pixels)
            shot, colors, dark = self.editor.draw(t)
        else:
            np.copyto(self.pixels, self.paper)
            shot = compose(story, t)
            colors, dark = storyline.PAPER, False
        caption_width = presenter.draw(story, shot, t)
        if story.get("subtitles", "burn") == "burn":
            storyline.caption(shot, t, style, dark, caption_width)
        self.navigation.draw(t, colors)
        return memoryview(self.pixels).cast("B")


def previews(story, directory, project=None):
    full = Stage(1600, project)
    full.draw(story, min(1.1, story["chapters"][0]["shots"][0]["end"] - 0.08))
    full.surface.makeImageSnapshot().save(str(directory / "poster.png"), sk.kPNG)
    stage = Stage(640, project)
    shots = [s for ch in story["chapters"] for s in ch["shots"]]
    layered = story.get("style") in ("documentary", "technical", "custom")
    if project is not None:
        picks = sorted({min(sh["end"]-.01, c["start"] + (c["end"]-c["start"]) * .6)
                        for sh in shots for c in sh["captions"]})
        if len(picks) == 1:
            picks = [story["duration"] * x for x in (.16, .52, .9)]
    elif layered:
        segments = [b for s in shots for b in (s["items"] if s["layout"] == "sequence" else [s])]
        picks = [b.get("onset", b.get("start")) + p * (b["end"] - b.get("onset", b.get("start")))
                 for b in segments for p in (.15, .57, .94)]
    else:
        picks = [max(shot["start"], shot["end"] - 0.22) for shot in shots]
    for start in range(0, len(picks), 12):
        times = picks[start : start + 12]
        columns = 3 if layered else 2
        sheet = sk.Surface(640 * columns, 360 * ceil(len(times) / columns))
        c = sheet.getCanvas()
        c.clear(col(BG))
        for i, t in enumerate(times):
            stage.draw(story, t)
            c.drawImage(stage.surface.makeImageSnapshot(), 640 * (i % columns), 360 * (i // columns))
        sheet.makeImageSnapshot().save(str(directory / f"frames-{start // 12 + 1:02}.png"), sk.kPNG)
