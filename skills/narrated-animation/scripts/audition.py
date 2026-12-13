"""Compare local Qwen speakers or direct different readings at matched loudness."""

import json
import math
import subprocess
import wave

import delivery
import movie
import narration
import numpy as np
import speech


def write(path, pcm):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, narration.RATE, 0, "NONE", "not compressed"))
        out.writeframes(np.round(pcm * 32766).astype("<i2").tobytes())


def compare(story, choices, cache, work, ffmpeg):
    profiles = json.loads(choices.read_text("utf-8-sig"))
    if not isinstance(profiles, list) or not 2 <= len(profiles) <= 12:
        raise ValueError("Use 2–12 profiles in the audition JSON array.")
    source = story["chapters"][0]["shots"][0]
    takes = []
    for profile in profiles:
        if not isinstance(profile, dict) or "speaker" not in profile or set(profile) - {"speaker", "instruct", "seed"}:
            raise ValueError("Each local profile needs speaker and optionally instruct and seed.")
        takes.append({"say": source["say"], "rate": source.get("rate", story["rate"]), **profile})
    demo = {**story, "engine": "qwen-local", "chapters": [{"shots": takes}]}
    speech.validate(demo)
    paths = speech.prepare(demo, cache, offline=True)
    report = matched(takes, paths, work, ffmpeg)
    (work / "audition.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf8")
    (work / "voices.json").write_text(json.dumps(profiles, ensure_ascii=False, indent=2) + "\n", "utf8")


def readings(story, choices, cache, work, ffmpeg):
    """A = authored take. Each alternative inherits A, never another alternative."""
    variants = json.loads(choices.read_text("utf-8-sig"))
    if not isinstance(variants, dict) or not variants:
        raise ValueError('Use a map of shot IDs to alternatives, e.g. {"1.2":[{"seed":7123}]}')
    shots = {f"{i}.{j}": shot for i, ch in enumerate(story["chapters"], 1)
             for j, shot in enumerate(ch["shots"], 1)}
    groups = {}
    for ref, changes in variants.items():
        if ref not in shots or "audio" in shots[ref]:
            raise ValueError(f"Choose a synthesized shot for retakes: {ref}")
        if not isinstance(changes, list) or not 1 <= len(changes) <= 2:
            raise ValueError(f"{ref} expects one or two alternatives to the original")
        if any(not isinstance(edit, dict) or not edit or set(edit) - {"seed", "instruct"} for edit in changes):
            raise ValueError(f"{ref} only seed and instruct can change between readings")
        groups[ref] = [{**shots[ref], **edit} for edit in [{}, *changes]]
    batch = {**story, "chapters": [{"shots": [s for group in groups.values() for s in group]}]}
    speech.validate(batch)
    engine, size = speech.select(batch)
    if engine != "qwen-local":
        raise ValueError("--takes requires local Qwen. Other providers and recordings are never sent for retakes.")
    for ref, group in groups.items():
        specs = [speech.take(batch, s, engine, size) for s in group]
        if len({(s["instruct"], s["seed"]) for s in specs}) != len(group):
            raise ValueError(f"{ref} duplicate readings. Change the direction or seed.")
    batch.update(engine=engine, qwen_size=size)
    paths = speech.prepare(batch, cache, offline=True)
    reports = {}
    for ref, group in groups.items():
        location = work / ref
        location.mkdir()
        print("Shot", ref, flush=True)
        report = matched(group, paths, location, ffmpeg)
        report["emphasis"] = group[0].get("emphasis", [])
        for row, edit in zip(report["takes"], [{}, *variants[ref]], strict=True):
            row["overrides"] = edit
        reports[ref] = report
    (work / "takes.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n", "utf8")


def matched(takes, paths, work, ffmpeg):
    sr = narration.RATE
    tracks = []
    target = -18
    for index, shot in enumerate(takes, 1):
        path = work / f"{index:02}-{shot['speech']['speaker']}.wav"
        data, _ = narration.condition(narration.decode(ffmpeg, paths[id(shot)]), True)
        data = np.pad(data, (round(0.08 * sr), round(0.18 * sr)))
        write(path, data)
        stats = movie.loudness(ffmpeg, path)
        level = float(stats["input_i"])
        target = min(target, math.floor(level - float(stats["input_tp"]) - 2))
        tracks.append((path, data, level))
    parts = []
    elapsed = 0
    rows = []
    for (path, data, level), shot in zip(tracks, takes):
        # One static gain, no time stretching or dynamic compression.
        scaled = data * 10 ** ((target - level) / 20)
        if abs(scaled).max() >= 1:
            raise ValueError("Clipping detected while matching audition levels.")
        write(path, scaled)
        stats = movie.loudness(ffmpeg, path)
        if abs(float(stats["input_i"]) - target) > 0.3 or float(stats["input_tp"]) > -1.5:
            raise ValueError(f"Check audition level: {path.name}")
        if parts:
            parts.append(np.zeros(round(0.46 * sr), dtype=np.float32))
            elapsed += len(parts[-1])
        rows.append({"file": path.name, "at_s": round(elapsed / sr, 3), "duration_s": round(len(scaled) / sr, 3),
                     "lufs": float(stats["input_i"]), "peak_dbtp": float(stats["input_tp"]),
                     **delivery.measure(scaled, sr), **shot["speech"]})
        print(f"{elapsed / sr:05.2f}s  {path.name}")
        parts.append(scaled)
        elapsed += len(scaled)
    out = work / "00-listen-all.mp3"
    subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "192k", str(out)],
                   input=np.concatenate(parts).astype("<f4").tobytes(), check=True)
    if abs(len(narration.decode(ffmpeg, out)) - elapsed) > sr * 0.02:
        raise ValueError("Incomplete audition mix")
    print("Listen:", out)
    return {"text": takes[0]["say"].replace("|", ""), "seconds": round(elapsed / sr, 3), "takes": rows}
