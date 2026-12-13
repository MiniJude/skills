"""Shaded speech articulation for the clay presenter, in the source performance's local coordinates."""

import json
from functools import cache

import skia as sk

import art
import visemes


@cache
def rig():
    from presenter import ASSETS

    track = json.loads((ASSETS / "rig.json").read_text("utf8"))
    patch = sk.Image.MakeFromEncoded(sk.Data.MakeWithCopy((ASSETS / "cheeks.webp").read_bytes()))
    if len(track) != 144 or not patch or (patch.width(), patch.height()) != (864, 696):
        raise ValueError("Invalid Aiden speech rig")
    plate = patch.makeRasterImage()
    if not plate or plate.isOpaque():
        raise ValueError("The Aiden cheek matte requires a transparent WebP decoder")
    return track, plate


def paint(color, opacity=1, blur=None):
    p = sk.Paint(AntiAlias=True, Color=art.col(color, opacity))
    if blur:
        p.setMaskFilter(sk.MaskFilter.MakeBlur(sk.BlurStyle.kNormal_BlurStyle, blur))
    return p


def grad(x0, y0, x1, y1, colors, opacity=1):
    p = sk.Paint(AntiAlias=True)
    p.setShader(sk.GradientShader.MakeLinear(
        [(x0, y0), (x1, y1)], [art.col(color, opacity) for color in colors]))
    return p


def articulate(values, smile):
    """Build the lip contour, recessed oral cavity, tongue and tooth plane at native character scale."""
    w, h, lift, teeth, tongue, rounded = values
    lift *= .72 + .33*smile
    top = -.21*h
    bottom = top+h
    corner = -lift + h*(.07+.16*rounded)
    surf = sk.Surface(128, 96)
    c = surf.getCanvas()
    c.clear(sk.ColorTRANSPARENT)
    c.translate(64, 40)

    def oval(x, y, rx, ry, color):
        c.drawOval(sk.Rect.MakeLTRB(x-rx, y-ry, x+rx, y+ry), color)

    def stroke(path, color, width):
        color.setStyle(sk.Paint.kStroke_Style)
        color.setStrokeCap(sk.Paint.kRound_Cap)
        color.setStrokeWidth(width)
        c.drawPath(path, color)

    def edge(upper):
        y = top if upper else bottom
        a = w*(.65+.35*rounded)
        b = w*(.37+.19*rounded)
        ctrl = corner+(y-corner)*(.69-.14*rounded)
        path = sk.Path()
        path.moveTo(-w, corner)
        path.cubicTo(-a, ctrl, -b, y, 0, y)
        path.cubicTo(b, y, a, ctrl, w, corner)
        return path

    upper, lower = edge(True), edge(False)
    hole = sk.Path(upper)
    hole.reverseAddPath(lower)
    hole.close()
    # Ambient occlusion and the soft clay rim catch the same light as the nose.
    oval(-1.5, bottom+7.3, w*.68, 3.5, paint("#6F331F", .38, 3.8))
    stroke(upper, paint("#78351F", .39, 3.1), 6.5)
    stroke(lower, paint("#B35B43", .50, 2.7), 8.3)
    for side in (-1, 1):
        oval(w*side, corner-.65, 4.8, 4.5, paint("#682B16", .52-.25*rounded, 3))
        oval(w*side, corner, 2.6, 2.4, paint("#4B170B", .60-.38*rounded, 1.4))
    oval(.8, bottom+1.6, w*.76, 4.05, paint("#DF7958", .73, 1.85))
    oval(3.2, bottom+2.45, w*.51, 1.79, paint("#FFD49D", .48, 1.4))
    stroke(upper, paint("#632916", .68, 1.35), 2.55)
    if h <= 3:
        stroke(upper, paint("#662D1B", .92, .55), 1.55)
    else:
        stroke(lower, paint("#642422", .52, 1.3), 2.9)
        c.drawPath(hole, grad(0, top, 0, bottom, ["#180703", "#25090B", "#601C20"]))
        c.save()
        c.clipPath(hole, True)
        if tongue > .01:
            ty = bottom - h*tongue
            oval(1, ty+h*.41, w*.68, h*.41,
                 grad(0, ty, 0, bottom, ["#88363A", "#DC6962", "#B44849"]))
            oval(2, ty+1, w*.36, 1.3, paint("#F98F79", .24, 1.3))
        if teeth > .01:
            y = top+h*teeth
            span = w*(.80+.085*smile)
            dental = sk.Path()
            dental.moveTo(-span, top-16)
            dental.lineTo(span, top-16)
            dental.lineTo(span*.93, y-5)
            dental.cubicTo(span*.6, y+1.5, -span*.6, y+1.5, -span*.93, y-5)
            dental.close()
            c.drawPath(dental, grad(-span, 0, span, 0, ["#693728", "#E2C6A8", "#FFF6DF", "#FBF1D9", "#996653"]))
            c.drawPath(dental, grad(0, top-1, 0, y, ["#4D2016", "#F5D3AA"], .23))
        stroke(upper, paint("#220806", .82, 1.35), 3.2)
        stroke(lower, paint("#541513", .45, 1.2), 1.8)
        c.restore()
    return surf.makeImageSnapshot()


def draw(c, index, keys, t):
    """The calling canvas is already positioned in the 576 x 688 character box."""
    track, plate = rig()
    x, y, roll, scale, smile, *finger = track[index]
    src = sk.Rect.MakeXYWH(index % 12 * 72, index // 12 * 58, 72, 58)
    linear = sk.SamplingOptions(sk.FilterMode.kLinear)
    c.drawImageRect(plate, src, sk.Rect.MakeXYWH(196, 258, 144, 116), linear)
    c.save()
    try:
        if finger:
            # The index finger briefly passes in front of the lip on the way to the cheek.
            fx, fy, radius = finger
            mask = sk.Path()
            mask.addRoundRect(sk.Rect.MakeXYWH(198+fx-radius, 264+fy-radius, radius*2, 69), radius, radius)
            c.clipPath(mask, sk.ClipOp.kDifference, True)
        c.translate(x, y)
        c.rotate(roll)
        c.scale(scale, .9+.1*scale)
        sprite = articulate(visemes.shape(keys, t), smile)
        c.drawImage(sprite, -64, -40, linear)
    finally:
        c.restore()
