"""CPU-only listening cues. Never retune, reject or select takes by pitch."""

import json
import math
import wave
from collections import defaultdict

import numpy as np


def measure(pcm, rate):
    """Estimate speaking pitch from periodic frames and level from active frames.

    Normalized autocorrelation over 50 ms, in bounded batches. A mild bias to
    short lags reduces octave errors. These are relative cues, not phoneme scores.
    """
    n = rate // 20
    hop = rate // 100
    lag = np.arange(rate // 450, rate // 65 + 1)
    frames = np.lib.stride_tricks.sliding_window_view(pcm, n)[::hop]
    power = np.einsum("ij,ij->i", frames, frames) / n
    active = power > 1e-5
    result = {"active_dbfs": round(float(10 * np.log10(power[active].mean())), 1) if active.any() else None,
              "pitch_hz": None, "span_st": None}
    frequencies = []
    for i in range(0, len(frames), 256):
        block = frames[i:i + 256][active[i:i + 256]]
        if not len(block):
            continue
        x = block.astype(np.float64)
        x -= x.mean(axis=1, keepdims=True)
        spectrum = np.fft.rfft(x, n=2 * n, axis=1)
        corr = np.fft.irfft(abs(spectrum) ** 2, axis=1)[:, lag]
        energy = np.cumsum(x * x, axis=1)
        norm = energy[:, n - lag - 1] * (energy[:, -1:] - energy[:, lag - 1])
        corr /= np.sqrt(np.maximum(norm, 1e-16))
        score = corr - 0.03 * np.log2(lag / lag[0])
        peak = np.argmax(score, axis=1)
        voiced = (corr[np.arange(len(peak)), peak] >= 0.5) & (peak > 0) & (peak < len(lag) - 1)
        frequencies.extend(rate / lag[peak[voiced]])
    if len(frequencies) >= 20:
        low, mid, high = np.percentile(frequencies, [10, 50, 90])
        result.update(pitch_hz=round(float(mid), 1), span_st=round(12 * math.log2(high / low), 1))
    return result


def points(phrases, text, stamps, start, end):
    """Give listeners a seek point, never infer whether a particular tone is correct."""
    rows = []
    for phrase in phrases:
        key = "".join(c for c in phrase.casefold() if c.isalnum())
        a = text.index(key)
        b = a + len(key)
        row = {"phrase": phrase}
        if len(stamps) == len(text):
            row["start_s"] = round(start + float(stamps[a]), 3)
            row["end_s"] = round(start + float(stamps[b]) if b < len(stamps) else end, 3)
        rows.append(row)
    return rows


def compare(rows, anchor):
    """Flag differences within one speaker. Keep intentional contrasts for review."""
    baseline = next((row for row in rows if row["shot"] == anchor), None)
    for field, label, limit in (("pitch_hz", "pitch", 3), ("active_dbfs", "level", 3),
                                ("characters_per_s", "rate", 0.25)):
        values = [row[field] for row in rows if row[field] is not None]
        if not values:
            continue
        fixed = baseline and baseline[field] is not None
        reference = baseline[field] if fixed else float(np.median(values))
        if field != "active_dbfs" and reference <= 0:
            continue
        for row in rows:
            value = row[field]
            if value is None:
                continue
            if label == "pitch":
                delta = 12 * math.log2(value / reference)
                row["pitch_delta_st"] = round(delta, 1)
            elif label == "rate":
                delta = value / reference - 1
            else:
                delta = value - reference
            if abs(delta) >= limit:
                row["review"].append(label + ("_high" if delta > 0 else "_low"))


def audit(story, work, timing):
    """Measure the final dry track, after actual pause cuts and shot gain."""
    groups = defaultdict(list)
    results = []
    shots = (s for ch in story["chapters"] for s in ch["shots"])
    anchor = story.get("voice_anchor")
    with wave.open(str(work / "voice.wav"), "rb") as track:
        rate = track.getframerate()
        for shot, row in zip(shots, timing, strict=True):
            a, b = round(shot["start"] * rate), round(shot["end"] * rate)
            track.setpos(a)
            data = np.frombuffer(track.readframes(b - a), "<i2").astype(np.float32) / 32768
            spec = shot["speech"]
            key = (spec["engine"], spec.get("model"), row["speaker"])
            item = {**row, **measure(data, rate), "review": [], "emphasis": shot.get("emphasis_times", [])}
            # Local recordings may contain unrelated performers. Don't assume one identity.
            if key[0] != "recording":
                groups[key].append(item)
            results.append(item)
    for group in groups.values():
        compare(group, anchor)
    for prev, row in zip(results, results[1:]):
        if (row["engine"] == "recording" or (prev["engine"], prev["speaker"]) != (row["engine"], row["speaker"])
                or not prev["pitch_hz"] or not row["pitch_hz"]):
            continue
        change = 12 * math.log2(row["pitch_hz"] / prev["pitch_hz"])
        if abs(change) >= 4:
            row["review"].append("pitch_step")
            row["from_previous_st"] = round(change, 1)
    for row in results:
        if row["review"]:
            story["warnings"].append(f"{row['shot']} Listen at {row['start_s']:.2f}s: " + ", ".join(row["review"]))
    (work / "delivery.json").write_text(
        json.dumps({"voice_anchor": anchor, "shots": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
