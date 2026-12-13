"""Aiden speaks, reacts and gestures on one narration clock whenever he is on screen."""

from functools import cache
from pathlib import Path

import art
import skia as sk

CORNERS = ("bottom-right", "bottom-left", "top-right", "top-left")
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "presenters" / "aiden"
# The 12 x 12 sheet is one continuous 24 fps performance returning to its opening pose.
# Cue times are the visible accents, not the first frames of the wind-up.
POSE = {"think": 26, "point": 37, "nod": 93, "glance": 126}
NAMES = {"think": "托腮抬眼", "point": "举指", "nod": "点头", "glance": "侧目一笑"}


def normalize(node, where, story=None):
    """Migrate historical inputs at read time. Only visibility reaches the renderer."""
    if not isinstance(node, dict):
        raise ValueError(f"{where} must be an object")
    previous = node.pop("lip_sync", False)
    if type(previous) is not bool:
        raise ValueError(f"{where} invalid legacy lip_sync value")
    default = previous
    if story is not None:
        if "host" in node and node["host"] not in ("wave", "point", "think", "explain"):
            raise ValueError(f"{where} invalid legacy host pose")
        default = story.get("presenter", previous or "host" in node)
        node.pop("host", None)
    elif "presenter" not in node and not previous:
        return
    visible = node.get("presenter", default)
    if visible in ("animated", "still", "off"):
        visible = visible != "off"
    if type(visible) is not bool:
        raise ValueError(f"{where} presenter must be true or false")
    node["presenter"] = visible
    if visible and story is not None:
        node.setdefault("presenter_corner", story.get("presenter_corner", CORNERS[0]))


def describe(shot):
    if not shot.get("presenter"):
        return ""
    if not shot.get("gestures"):
        return "阿登随配音对口型，按语意自动安排表情和动作"
    return "阿登随配音对口型，" + "、".join(
        f"在「{g['at']}」{NAMES[g['action']]}" if isinstance(g["at"], str)
        else f"在第 {g['at']} 秒{NAMES[g['action']]}" for g in shot["gestures"]
    )


@cache
def image():
    path = ASSETS / "motion.webp"
    img = sk.Image.MakeFromEncoded(sk.Data.MakeWithCopy(path.read_bytes()))
    if img is None or (img.width(), img.height()) != (3456, 4128) or img.isOpaque():
        raise ValueError(f"Invalid presenter asset or missing decoder: {path}")
    raster = img.makeRasterImage()
    if raster is None:
        raise ValueError(f"Cannot decode {path}")
    return raster


def prepare(story):
    if any(s.get("presenter") for ch in story["chapters"] for s in ch["shots"]):
        import mouth
        import pypinyin  # noqa: F401 - check speech dependencies before synthesis

        image()
        mouth.rig()


def automatic(shot):
    """Accent questions, new evidence and conclusions. Let brief phrases breathe."""
    start, end = shot["start"], shot["end"]
    if end - start < 1.1:
        return []
    first, *following = shot["captions"]
    cues = []

    def accent(action, when):
        if start + .45 <= when <= end - .42 and (not cues or when >= cues[-1][1] + 1.45):
            cues.append((action, when))

    if first["text"].endswith(("？", "?")):
        accent("think", min(start + 1.1, max(start + .55, (start + first["end"]) / 2)))
    # Keep the last clause free for a closing question or conclusion.
    finish = end - .8
    for item in shot["items"]:
        when = item["onset"]
        if start + 1 <= when <= end - .6:
            # A new picture can follow a question before the hand has time to rise.
            # Land on its explanation while the same picture is still visible.
            target = max(when, cues[-1][1] + 1.65) if cues else when
            if target < item.get("end", end) - .25 and (not following or target < finish - 1.45):
                accent("point", target)
                break
    if not cues:
        accent("nod", min(start + 1.65, (start + end) / 2))
    if following and end - start >= 4:
        if len(following) > 1:
            accent("nod", following[-1]["start"] - .55)
        accent("glance" if following[-1]["text"].endswith(("？", "?")) else "nod", finish)
    elif end - cues[-1][1] > 5:
        accent("glance" if first["text"].endswith(("？", "?")) else "nod", finish)
    return cues


def bind(shot, resolve, ref):
    """Record absolute cue times for reproducible stills, seeking, and final video."""
    if not shot.get("presenter"):
        return
    cues = [(g["action"], resolve(g["at"])) for g in shot.get("gestures", [])] or automatic(shot)
    track = []
    for action, when in cues:
        if when >= shot["end"] or (track and when < track[-1]["onset"] + .45):
            raise ValueError(f"{ref} presenter gestures must be within speech and at least 0.45 s apart in order")
        track.append({"action": action, "onset": when})
    shot["presenter_cues"] = track


def frame(shot, t):
    """Travel between nearby accents. Return to rest during gaps and across shot boundaries."""
    prev, left = shot["start"], 0
    nxt, right = shot["end"], 0
    for cue in shot["presenter_cues"]:
        if cue["onset"] > t:
            nxt, right = cue["onset"], POSE[cue["action"]]
            break
        prev, left = cue["onset"], POSE[cue["action"]]
    if not left and not right:
        return 0
    gap = nxt - prev
    if left and right and (gap > 3.5 or left == right):
        if t < prev + gap / 2:
            nxt, right = prev + gap / 2, 0
        else:
            prev, left = prev + gap / 2, 0
    # Frame 143 and frame 0 share the same resting pose. Use the short route for a single cue.
    delta = (right - left + 72) % 144 - 72
    if not left:
        prev = max(prev, nxt - min(1.6, abs(delta) / 24))
    elif not right:
        prev = min(prev + (.07 if left == POSE["nod"] else .22), prev + (nxt - prev) * .25)
        nxt = min(nxt, prev + min(1.6, abs(delta) / 24))
    span = max(.001, nxt - prev)
    elapsed = art.clamp((t - prev) / span) * span
    # Stretch only the settled pose, never a blink or a hand crossing the face.
    extra = span - abs(delta) / 24
    if extra > 0 and delta:
        hold = 106 if left == POSE["nod"] and right == POSE["glance"] else left
        elapsed -= min(extra, max(0, elapsed - abs(hold - left) / 24))
        span -= extra
    return (left + round(delta * elapsed / span)) % 144


def draw(story, shot, t):
    """Draw in the shared 1600x900 viewport and reserve room for centered captions."""
    if not shot.get("presenter"):
        return 1500
    corner = shot["presenter_corner"]
    height = 900 * story.get("presenter_size", .20) * 688 / 640
    width = height * 576 / 688
    bottom = corner.startswith("bottom")
    x = 26 if corner.endswith("left") else 1600 - 26 - width
    y = (774 if story.get("subtitles") == "soft" else 850) - height if bottom else 88
    img = image()
    index, grid = frame(shot, t), 12
    w, h = img.width() // grid, img.height() // grid
    src = sk.Rect.MakeXYWH(index % grid * w, index // grid * h, w, h)
    dst = sk.Rect.MakeXYWH(x, y, width, height)
    art.C.drawImageRect(img, src, dst, sk.SamplingOptions(sk.FilterMode.kLinear))
    import mouth

    with art.group(x, y, width / 576):
        mouth.draw(art.C, index, shot["lip_track"]["keys"], t)
    return 1600 - 2 * (width + 42) if bottom else 1500
