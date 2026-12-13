"""Mandarin speech to editable viseme keys on the final, dry narration clock."""

from bisect import bisect_right

import numpy as np

# Half width, opening, corner lift, teeth, tongue, roundness. Coordinates refer
# to the original 576 x 688 bust. One control surface interpolates all six.
POSES = {
    "rest": (35, 1.9, 7.2, 0, 0, .05),
    "BMP": (29, 1.3, 2.6, 0, 0, .05),
    "FV": (28, 5.4, 2.4, .90, 0, .12),
    "S": (29, 6.6, 2.5, .72, .12, .10),
    "L": (29, 11.5, 3.2, .44, .69, .15),
    "A": (35, 26, 4.5, .23, .24, .32),
    "E": (31, 16, 3.5, .30, .24, .26),
    "I": (37, 10, 5.5, .51, .23, .06),
    "O": (21, 22, 1.3, .09, .16, .87),
    "U": (15, 11.5, .7, .04, .10, .96),
    "V": (18, 9, .8, .22, .16, .74),
}


def phones(syllable):
    """Visible onset, nucleus and optional off-glide. V is pinyin ü."""
    s = syllable.lower().replace("ü", "v")
    first = s[:1]
    if s in ("zhi", "chi", "shi", "ri", "zi", "ci", "si"):
        return "S", "S", ""
    onset = next((shape for group, shape in (
        ("bpm", "BMP"), ("f", "FV"), ("zcsjxqr", "S"), ("nltd", "L"), ("w", "U"),
    ) if first and first in group), "")
    if s.startswith(("qu", "ju", "xu", "yu")):
        s = s[0] + "v" + s[2:]
    vowels = "".join(c for c in s if c in "aoeiuv")
    if not vowels:
        return onset, "E", ""
    if vowels == "iu":
        vowels = "iou"
    if vowels == "ui":
        vowels = "uei"
    main = next((v for v in "aoe" if v in vowels), vowels[-1])
    initial, _, final = vowels.partition(main)
    if initial and not onset:
        onset = initial[0].upper()
    tail = final[-1:].upper()
    return onset, main.upper(), "U" if tail == "O" else tail


def syllables(text):
    from pypinyin import Style, lazy_pinyin

    units = lazy_pinyin(text, style=Style.NORMAL, errors=lambda raw: list(raw))
    if len(units) != len(text):
        units = [lazy_pinyin(c, style=Style.NORMAL)[0] for c in text]
    return units


def acoustic(data, rate):
    """Measure the dry voice every 10 ms. Keep hard silences out of the mouth motion."""
    hop = rate // 100
    windows = np.pad(data, (0, (-len(data)) % hop)).reshape(-1, hop)
    level = np.sqrt(np.mean(windows ** 2, axis=1))
    ref = max(float(np.percentile(level, 90)), .003)
    level = np.convolve(level, [.25, .50, .25], mode="same")
    quiet = level < max(.0025, .062 * ref)
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False]))
    gaps = [(int(a), int(b)) for a, b in edges.reshape(-1, 2) if b-a >= 10 or not a or b == len(level)]
    # Ignore isolated transients between otherwise continuous pauses.
    spans = []
    cursor = 0
    for a, b in gaps + [(len(level), len(level))]:
        if a - cursor >= 5:
            spans.append((cursor / 100, min(a / 100, len(data) / rate)))
        cursor = b
    return level / ref, spans or [(0, len(data) / rate)]


def estimate(shot, level, length):
    """No word marks: honor recorded caption cuts and distribute letters over voiced frames only."""
    from narration import plain

    parts = shot["say"].split("|")
    bounds = [0, *shot.get("cuts", []), length]
    if len(bounds) != len(parts) + 1:
        bounds, parts = [0, length], [shot["say"]]
    result = []
    for text, a, b in zip(parts, bounds, bounds[1:]):
        indices = np.arange(round(a*100), min(len(level), round(b*100)))
        active = indices[level[indices] > .046]
        n = len(plain(text))
        if len(active) >= n:
            result.extend((active[np.arange(n)*len(active)//n] / 100).tolist())
        else:
            result.extend(np.linspace(a, b, n, endpoint=False).tolist())
    return result


def segments(stamps, spans, level, asr):
    """Retain ASR/word anchors, correcting coarse boundaries at nearby acoustic minima."""
    groups = [[] for _ in spans]
    # CTC commonly anchors the next word just before sound resumes.
    cuts = [min((b+c)/2, c-.12) if asr else (b+c)/2 for (_, b), (c, _) in zip(spans, spans[1:])]
    for i, stamp in enumerate(stamps):
        groups[bisect_right(cuts, stamp)].append(i)
    for ids, (a, b) in zip(groups, spans):
        if not ids:
            continue
        n = len(ids)
        minimum = min(.078, (b-a)/n*.8)
        starts = [a]
        # A coarse ASR time inside a pause must not squeeze the first syllables.
        shift = float(np.clip(a-stamps[ids[0]], -.07, .20)) if asr else 0.
        for j, idx in enumerate(ids[1:], 1):
            low, high = starts[-1] + minimum, b - (n-j)*minimum
            correction = shift * (1-j/n)**2
            center = min(high, max(low, stamps[idx]+correction))
            possible = np.arange(max(0, round(max(low, center-.055)*100)),
                                 min(len(level), round(min(high, center+.055)*100)+1))
            if len(possible):
                cost = level[possible] * .45 + ((possible/100-center)/.060)**2
                center = min(high, max(low, possible[np.argmin(cost)] / 100))
            starts.append(float(center))
        yield ids, [*starts, b]


def bind(shot, text, stamps, timing, data, rate):
    """Per-letter timing from speech, sub-syllable articulation estimated from Mandarin phonetics."""
    level, spans = acoustic(data, rate)
    if len(stamps) != len(text) or timing not in ("edge", "asr"):
        timing, stamps = "estimated", estimate(shot, level, len(data) / rate)
    pinyin = syllables(text)
    keys, units = [], []
    origin = shot["start"]

    def key(sec, pose, power=1):
        t = round(min(shot["end"], max(origin, origin + sec)), 4)
        item = [t, pose, round(float(power), 3)]
        if keys and t <= keys[-1][0]:
            if keys[-1][0] == t:
                keys[-1] = item
            return
        keys.append(item)

    key(0, "rest")
    for ids, boundaries in segments(stamps, spans, level, timing == "asr"):
        key(boundaries[0] - .048, "rest")
        for i, a, b in zip(ids, boundaries, boundaries[1:]):
            syl = pinyin[i]
            lead, body, tail = phones(syl)
            duration = b-a
            begin = min(round(a*100), len(level)-1)
            energy = level[begin:max(begin+1, round(b*100))]
            power = min(1.08, .62 + .44*float(np.percentile(energy, 80)))
            units.append([text[i], syl, round(origin+a, 4), round(origin+b, 4)])
            if lead:
                # Anticipatory closure for bilabials before the burst.
                key(a - min(.024, duration*.14), lead, 1 if lead == "BMP" else power)
                key(a + min(.045, duration*.19), lead, 1 if lead == "BMP" else power)
            onset = min(.078, duration*.47) if lead else min(.046, duration*.26)
            key(a+onset, body, power)
            if tail and duration >= .125:
                key(a+duration*.58, body, power*.98)
                key(b-min(.036, duration*.18), tail, power*.94)
            elif duration > .14:
                key(b-min(.07, duration*.32), body, power*.91)
        key(boundaries[-1] + .012, "rest")
    key(shot["end"] - origin, "rest")
    shot["lip_track"] = {"timing": timing, "syllables": units, "keys": keys}


def shape(keys, t):
    """Smooth interpolation of geometric parameters, with no image warping."""
    k = bisect_right(keys, t, key=lambda entry: entry[0])
    a, v, p = keys[max(0, k-1)]
    b, w, q = keys[min(k, len(keys)-1)]
    f = 0 if a == b else (t-a)/(b-a)
    f = f*f*(3-2*f)

    def pose(name, power):
        width, height, *rest = POSES[name]
        return width*(.90+.10*power), height*power, *rest
    return tuple(x+(y-x)*f for x, y in zip(pose(v, p), pose(w, q)))
