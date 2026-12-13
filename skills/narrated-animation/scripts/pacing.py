"""CPU-only pause editing and timing audit of the dry voice."""

import itertools
import json
import wave
from bisect import bisect_right

import numpy as np


def quiet_runs(level, threshold, minimum):
    silent = (level <= threshold).astype(np.int8)
    edges = np.flatnonzero(np.diff(np.r_[0, silent, 0])).reshape(-1, 2)
    return [(int(a), int(b)) for a, b in edges if b - a >= minimum]


def energy(pcm, block):
    blocks = pcm[: len(pcm) // block * block].reshape(-1, block)
    return np.sqrt(np.mean(blocks * blocks, axis=1))


def compact(data, raw, trim, rate, anchors=None):
    """Cut inside quiet inter-word gaps only. Return cuts in original sample coordinates."""
    block = rate // 100
    quiet = quiet_runs(energy(data, block), 0.0015, 26)
    # Word metadata can lead or lag a breath. Require acoustic AND word evidence.
    cuts = []
    j = 0
    if anchors is None:
        gaps = (((prev["offset"] + prev["duration"]) / 1e7 - trim, following["offset"] / 1e7 - trim)
                for prev, following in itertools.pairwise(raw))
    else:
        # ASR gives starts only. Keep the onset and never cut across an anchor.
        gaps = ((left + .06, right) for left, right in itertools.pairwise(anchors))
    for left, right in gaps:
        a, b = round(left * rate), round(right * rate)
        if b - a < 20 * block:
            continue
        while j < len(quiet) and quiet[j][1] * block <= a:
            j += 1
        if j == len(quiet):
            break
        q0, q1 = quiet[j]
        # Leave at least 70 ms of quiet protecting both consonants. Question
        # and sentence pauses stay longer than the short breaths at commas.
        lo = max(a + 2 * block, (q0 + 7) * block)
        hi = min(b - 2 * block, (q1 - 7) * block)
        keep = min(36, 19 + round(0.32 * (q1 - q0 - 26)))
        length = min(hi - lo, (q1 - q0 - keep) * block)
        if length < 4 * block:
            continue
        start = (lo + hi - length) // 2
        end = start + length
        cuts.append((start, end))
        j += 1
    if not cuts:
        return data, cuts
    fade = np.linspace(1, 0, rate // 200, dtype=np.float32)
    result = []
    cursor = 0
    for start, end in cuts:
        data[start - len(fade) : start] *= fade
        data[end : end + len(fade)] *= fade[::-1]
        result.append(data[cursor:start])
        cursor = end
    return np.concatenate([*result, data[cursor:]]), cuts


def remap(stamps, cuts, rate):
    """Map word anchors through the same edits as the waveform, before optional ASR."""
    if not cuts:
        return stamps
    # No word can begin in a cut, which is strictly inside a metadata gap.
    ends = [end / rate for _, end in cuts]
    removed = [0]
    for start, end in cuts:
        removed.append(removed[-1] + end - start)
    return [s - removed[bisect_right(ends, s)] / rate for s in stamps]


def audit(story, work, rows):
    """Measure contiguous low-energy spans on the actual track, including inserted rests."""
    blocks = []
    with wave.open(str(work / "voice.wav"), "rb") as track:
        sr = track.getframerate()
        while buf := track.readframes(sr * 30):
            pcm = np.frombuffer(buf, "<i2").astype(np.float32) / 32768
            blocks.append(energy(pcm, sr // 100))
    runs = quiet_runs(np.concatenate(blocks), 0.003, 30)
    duration = story["duration"]
    count = sum(row["characters"] for row in rows)
    report = {
        "pace": story.get("pace", "standard"),
        "duration_s": duration,
        "characters": count,
        "characters_per_s": round(count / duration, 2),
        "trimmed_internal_s": round(sum(row["trimmed_s"] for row in rows), 3),
        "quiet_300ms_s": round(sum(b - a for a, b in runs) / 100, 2),
        "quiet_300ms": [{"at_s": a / 100, "length_s": (b - a) / 100} for a, b in runs],
        "shots": rows,
    }
    (work / "pacing.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(
        f"Voice: {duration:.2f}s, {report['characters_per_s']} chars/s, "
        f"{report['quiet_300ms_s']}s in quiet spans >=0.30s. See pacing.json."
    )
