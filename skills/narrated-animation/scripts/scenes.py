"""Scene layouts: mechanism diagrams driven by item onset times.

A scene shot uses "layout": "scene", "scene": <name> plus scene-specific
fields. Items keep their usual "at" anchors; each item drives one visual
element (an attention arc, a stacked block, an output arrow).
"""

import math

import skia as sk

import art
from art import N, SD, W, Y, BL, OL, M


def _weight(item):
    try:
        return max(0.05, min(1.0, float(item.get("label", 0.5))))
    except (TypeError, ValueError):
        return 0.5


def attention(shot, t):
    words = shot["words"]
    focus = shot.get("focus", 0)
    n = len(words)
    w, h, gap = 168, 100, 46
    total = n * w + (n - 1) * gap
    x0 = 800 - total / 2 + w / 2
    y = 520
    centers = [x0 + i * (w + gap) for i in range(n)]
    others = [i for i in range(n) if i != focus]
    for k, i in enumerate(others):
        item = shot["items"][k] if k < len(shot["items"]) else {}
        dt = t - item.get("onset", shot["start"] + 0.3)
        if dt <= 0:
            continue
        p = art.step(dt + 0.08, 0.5)
        weight = _weight(item)
        sx, fx = centers[i], centers[focus]
        top = y - h / 2
        lift = 110 + 62 * abs(i - focus)
        cx, cy = (sx + fx) / 2, top - lift
        path = sk.Path()
        path.moveTo(sx, top)
        path.quadTo(cx, cy, fx, top)
        with art.group(a=p):
            art.C.drawPath(path, art.paint(N, 3 + weight * 9))
            u = (art.now * 0.45 + k * 0.31) % 1
            if 0.02 < u < 0.98:
                px = (1 - u) ** 2 * sx + 2 * (1 - u) * u * cx + u * u * fx
                py = (1 - u) ** 2 * top + 2 * (1 - u) * u * cy + u * u * top
                art.disk(px, py, 7 + weight * 4, Y, N, 2.5)
            art.text(f"{weight:.1f}", sx, top - 16, 27, SD)
    for i, word in enumerate(words):
        p = art.step(t - shot["start"] - i * 0.1 + 0.1, 0.5)
        with art.drawpop(centers[i], y, p, 1.08 if i == focus else 1):
            art.rect(-w / 2, -h / 2, w, h, Y if i == focus else W, 18, N, 5)
            art.text(word, 0, 0, 44, maxw=w - 24)


def stack(shot, t):
    items = shot["items"]
    layers = shot.get("layers", 6)
    bw = 240
    bh, gap = (36, 8) if layers <= 6 else (28, 6)
    base = 590
    xs = [520, 1080]
    top = base - (layers - 1) * (bh + gap) - bh / 2
    for k, x in enumerate(xs):
        item = items[k] if k < len(items) else {}
        onset = item.get("onset", shot["start"] + k * 0.5)
        for j in range(layers):
            p = art.step(t - onset - j * 0.1 + 0.08, 0.4)
            if p <= 0:
                continue
            yy = base - j * (bh + gap)
            with art.drawpop(x, yy, p):
                art.rect(-bw / 2, -bh / 2, bw, bh, W if j % 2 else BL, 10, N, 4)
        if t > onset + 0.2 and item.get("label"):
            label_y = base + 72 if k == 1 else top - 58
            art.text(item["label"], x, label_y, 34)
    p_in = art.step(t - shot["start"] + 0.1, 0.5)
    with art.drawpop(240, base, p_in):
        art.rect(-110, -34, 220, 68, W, 14, N, 4)
        art.text(shot.get("input", "输入"), 0, 0, 34)
    art.pointer(356, base, xs[0] - bw / 2 - 8, base, p_in)
    second = items[1].get("onset", shot["start"] + 0.5) if len(items) > 1 else shot["start"]
    p_mid = art.step(t - second - 0.5, 0.5)
    art.pointer(xs[0] + bw / 2 + 16, 430, xs[1] - bw / 2 - 16, 430, p_mid)
    if len(items) > 2:
        item = items[2]
        p_out = art.step(t - item.get("onset", second + 0.8) + 0.08, 0.5)
        art.pointer(xs[1], top - 18, xs[1], top - 50, p_out)
        with art.drawpop(xs[1], top - 92, p_out):
            art.rect(-110, -34, 220, 68, M, 14, N, 4)
            art.text(item.get("label", "输出"), 0, 0, 34)


SCENES = {"attention": attention, "stack": stack}


def draw(shot, t):
    SCENES[shot["scene"]](shot, t)
