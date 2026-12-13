"""Reproducible mono score, ducking and spot effects. The dry voice stays untouched."""

import math
import wave

import numpy as np
from docmodel import cues
from narration import RATE, decode


def tone(dest, at, length, amp, hz, decay, sweep=0, noise=0, attack=0.004, rng=None):
    start = round(at * RATE)
    n = min(len(dest) - start, round(length * RATE))
    if n <= 0:
        return
    t = np.arange(n) / RATE
    env = np.exp(-decay * t) * np.minimum(1, t / attack) * np.minimum(1, (length - t) * 60)
    y = np.sin(2 * np.pi * (hz * t + sweep * (1 - np.exp(-33 * t)) / 33))
    if noise:
        y += noise * rng.normal(size=n)
    dest[start : start + n] += amp * env * y


def pulse(bed):
    # Small ostinato, bowed fifths and felt keys. Leave space every fourth bar.
    chords = [
        (38, 53, 57, 64),
        (34, 50, 57, 60),
        (41, 53, 60, 64),
        (36, 52, 55, 62),
        (38, 53, 57, 62),
        (33, 52, 57, 60),
        (34, 53, 57, 62),
        (36, 52, 55, 62),
    ]

    def pitch(note):
        return 440 * 2 ** ((note - 69) / 12)

    beat = 60 / 102
    rng = np.random.default_rng(40)
    for j in range(math.ceil(len(bed) / RATE / beat)):
        bar = j // 4
        root, *upper = chords[bar % 8]
        t = 0.05 + j * beat
        if j % 4 == 0:
            for n in (root + 12, root + 19):
                tone(bed, t, 3.1, 0.006, pitch(n), 0.58, attack=0.26)
        if j % 2 == 0:
            tone(bed, t, 1.39, 0.023, pitch(root), 1.75)
            tone(bed, t, 1.05, 0.006, pitch(root) * 3, 2.9)
        if j % 16 >= 14:
            continue
        if bar % 6 not in (0, 1):
            tone(bed, t + 0.5 * beat, 0.053, 0.0016, 1860, 61, 180, 1.1, rng=rng)
            tone(bed, t, 0.20, 0.007, 99, 28, 67)
        idx = (0, 1, 2, 1, 0, 2, 1, 0)[j % 8]
        hz = pitch(upper[idx] + (12 if bar % 12 >= 8 else 0))
        tone(bed, t, 1.08, 0.0095, hz, 4.35, attack=0.011)
        tone(bed, t, 0.46, 0.002, hz * 2.003, 8)


def effect(fx, t, name, rng):
    if name == "tick":
        tone(fx, t, 0.092, 0.018, 763, 50, 155, 0.44, rng=rng)
        tone(fx, t, 0.21, 0.031, 114, 29, 170)
    elif name == "stamp":
        tone(fx, t, 0.48, 0.069, 62, 10, 115, 0.065, rng=rng)
        tone(fx, t, 0.18, 0.026, 162, 32, 100, 0.43, rng=rng)
        tone(fx, t + 0.023, 0.44, 0.016, 587.33, 10)
    elif name == "page":
        tone(fx, t, 0.36, 0.012, 0, 10, 0, 1, attack=0.048, rng=rng)
        tone(fx, t + 0.06, 0.29, 0.018, 84, 14, 165)
    elif name == "chime":
        for i, hz in enumerate((440, 659.25, 880)):
            tone(fx, t + i * 0.079, 0.93, 0.019, hz, 5.1, attack=0.012)


def mix(story, base, work, ffmpeg, project=None):
    with wave.open(str(work / "voice.wav"), "rb") as f:
        dry = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
    bed = np.zeros_like(dry)
    music = story.get("music", "pulse")
    if music == "pulse":
        pulse(bed)
    elif music != "off":
        piece = decode(ffmpeg, base / music)[: len(bed)]
        level = np.sqrt(np.mean(piece**2)) if len(piece) else 0
        if not np.isfinite(level) or level < 1.0e-6:
            raise ValueError("No audible music")
        piece *= min(0.014 / level, 0.085 / np.max(abs(piece)))
        n = min(RATE // 8, len(piece) // 4)
        if n:
            ramp = np.linspace(0, 1, n)
            piece[:n] *= ramp
            piece[-n:] *= ramp[::-1]
        bed[:] = np.resize(piece, len(bed))
    # 10 ms blocks, with look-ahead before speech and a gentle return in gaps.
    size = RATE // 100
    blocks = dry.reshape(-1, size)
    level = np.sqrt(np.mean(blocks**2, axis=1))
    voiced = (level > 0.009).astype(float)
    env = np.convolve(np.pad(voiced, (32, 9)), np.ones(42) / 12, "valid")
    gain = 1 - 0.46 * np.minimum(1, env)
    bed *= np.interp(np.arange(len(bed)), np.arange(len(gain)) * size, gain)
    if story.get("sfx", True):
        rng = np.random.default_rng(71)
        for ch in story["chapters"]:
            for sh in ch["shots"]:
                if sh["layout"] != "sequence":
                    continue
                for b in sh["items"]:
                    for cue in [b, *(event for _, event in cues(b))]:
                        if "sound" in cue:
                            effect(bed, cue["onset"], cue["sound"], rng)
    if project is not None and project.score:
        extra = np.asarray(project.score(story, RATE, len(dry)), dtype=np.float32)
        if extra.shape != dry.shape or not np.isfinite(extra).all():
            raise ValueError("score must return exactly one finite mono sample per voice sample")
        bed += extra
    n = min(len(bed), round(RATE * 0.91))
    bed[-n:] *= np.linspace(1, 0, n)
    merged = dry + bed
    merged /= max(1, np.max(abs(merged)) / 0.97)
    with wave.open(str(work / "mix.wav"), "wb") as f:
        f.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        f.writeframes((merged * 32767).astype("<i2").tobytes())
