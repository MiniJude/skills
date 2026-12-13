"""Produce local, auditable, sample-aligned narration and cue timings."""

import asyncio
import hashlib
import json
import re
import subprocess
import wave
from difflib import SequenceMatcher
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import delivery
import pacing
import presenter
import speech
import voice_alignment

RATE = 24000


def plain(s):
    return "".join(c for c in s.casefold() if c.isalnum())


def words(path):
    entries = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]
    return [x for x in entries if x.get("type") == "WordBoundary" and plain(x["text"])]


async def speak(text, voice, rate, cache, offline):
    # A re-cut, caption change or different layout does not invalidate speech.
    digest = hashlib.sha256(json.dumps([voice, rate, text]).encode()).hexdigest()
    audio = cache / (digest + ".mp3")
    meta = audio.with_suffix(".jsonl")
    if audio.exists() and audio.stat().st_size and meta.exists() and words(meta):
        return audio, words(meta)
    if offline:
        raise ValueError("No cached speech. Supply a recording or allow online narration.")
    import edge_tts

    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as tmp:
        mp3, js = Path(tmp) / "audio.mp3", Path(tmp) / "marks.jsonl"
        for attempt in range(3):
            try:
                job = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
                await asyncio.wait_for(job.save(str(mp3), str(js)), 45)
                cues = words(js)
                if not cues or not mp3.stat().st_size:
                    raise ValueError("Empty speech or word timings")
                mp3.replace(audio)
                js.replace(meta)
                return audio, cues
            except Exception as exc:
                if attempt == 2:
                    raise RuntimeError(
                        f"Speech synthesis failed ({type(exc).__name__}). Check network/voice or provide a recording."
                    ) from exc
                await asyncio.sleep(2**attempt)


def decode(ffmpeg, path):
    pcm = subprocess.check_output(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    )
    return np.frombuffer(pcm, dtype="<f4").copy()


def condition(pcm, trim):
    """Trim only synthetic silence. Recording markers keep the original time origin."""
    size = RATE // 100
    if len(pcm) < RATE // 3 or not np.isfinite(pcm).all():
        raise ValueError("Audio is too short or invalid")
    level = np.sqrt(np.mean(pcm[: len(pcm) // size * size].reshape(-1, size) ** 2, axis=1))
    active = np.flatnonzero(level > 0.003)
    if not len(active):
        raise ValueError("No audible voice")
    start = max(0, (int(active[0]) - 4) * size) if trim else 0
    end = min(len(pcm), (int(active[-1]) + 7) * size) if trim else len(pcm)
    data = pcm[start:end]
    rms = np.sqrt(np.mean(level[active] ** 2))
    data *= min(0.13 / rms, 0.88 / np.max(abs(data)))
    fade = np.linspace(0, 1, min(250, len(data) // 3))
    data[: len(fade)] *= fade
    data[-len(fade) :] *= fade[::-1]
    return data, start / RATE


def alignment(text, raw, trim, data, asr, edits=(), observation=None, synthetic=False):
    # TTS offsets are in 100 ns units. Interpolate only within a word.
    letters = ""
    stamps = []
    for entry in raw:
        token = plain(entry["text"])
        letters += token
        stamps.extend(
            (entry["offset"] + i * entry["duration"] / len(token)) / 1e7 - trim for i in range(len(token))
        )
    if raw and letters != plain(text):
        raise ValueError("TTS changed a word. Spell out numbers or acronyms in the narration, then retry.")
    stamps = pacing.remap(stamps, edits, RATE)
    report = {}
    if asr:
        observation = voice_alignment.recognize(asr, data, RATE)
    if observation:
        heard = plain(observation["text"])
        match = SequenceMatcher(None, plain(text), heard, autojunk=False)
        report = {"transcript": observation["text"], "similarity": round(match.ratio(), 3)}
        times = observation["times"]
        if synthetic and not raw:
            stamps = voice_alignment.word_times(
                plain(text), match, observation, data, RATE, 0 if asr else trim
            )
            if stamps:
                report["timing"] = "asr"
        if raw and len(times) == len(heard):
            shifts = [
                times[b + j] - stamps[a + j]
                for a, b, k in match.get_matching_blocks()
                if k >= 2
                for j in range(k)
            ]
            if len(shifts) >= 3:
                shift = float(np.clip(np.median(shifts), -0.12, 0.12))
                stamps = [s + shift for s in stamps]
                report["correction_ms"] = round(shift * 1000)
    if synthetic and not stamps:
        stamps = voice_alignment.estimate(len(plain(text)), data, RATE)
        report["timing"] = "estimated"
    return stamps, report


def clock(sec):
    seconds, ms = divmod(round(sec * 1000), 1000)
    minutes, seconds = divmod(seconds, 60)
    h, minutes = divmod(minutes, 60)
    return f"{h:02}:{minutes:02}:{seconds:02},{ms:03}"


def subtitles(say, stamps, cuts, start, end):
    parts = say.split("|")
    offset = 0
    points = [start - 0.04]
    for i, s in enumerate(parts[:-1]):
        offset += len(plain(s))
        points.append(start + (stamps[offset] if stamps else cuts[i]) - 0.05)
    points.append(end + 0.12)
    result = []
    for a, b, s in zip(points, points[1:], parts):
        if b - a < 0.55:
            raise ValueError("A caption lasts under 550 ms. Adjust the cut or combine adjacent phrases.")
        result.append({"start": a, "end": b, "text": s.strip().rstrip("，。")})
    return result


def anchor_time(at, *, transcript, stamps, start):
    """Resolve a validated cue from the start of its own narration."""
    if isinstance(at, str):
        at = stamps[transcript.index(plain(at))]
    return start + max(0, at)


async def narrate(story, base, cache, work, ffmpeg, fps, offline, asr_dir):
    asr = voice_alignment.recognizer(asr_dir) if asr_dir else None
    takes = speech.prepare(story, cache, offline)
    # For speech animation only, also align PCM recordings with the local companion ASR.
    # Never change their authored subtitle cuts or send recordings to a speech provider.
    observed = dict(takes)
    for ch in story["chapters"]:
        for sh in ch["shots"]:
            if sh.get("presenter") and "audio" in sh:
                path = (base / sh["audio"]).resolve()
                if path.suffix.lower() in (".wav", ".flac"):
                    observed[id(sh)] = path
    observations = voice_alignment.auto_recognize(observed) if not asr else {}
    srt = []
    chapters = story["chapters"]
    brisk = story.get("pace") == "brisk"
    lead, before, between, after, tail = (
        (0.14, 0.19, 0.20, 0.21, 0.64) if brisk else (0.55, 0.46, 0.40, 0.51, 1.24)
    )
    rows = []
    warnings = list(story.get("warnings", []))
    with wave.open(str(work / "voice.wav"), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))

        def now():
            return wav.tell() / RATE

        def pause(seconds):
            wav.writeframesraw(bytes(2 * round(seconds * RATE)))

        for i, chapter in enumerate(chapters):
            chapter["start"] = now()
            pause(lead if i == 0 else before)
            for j, shot in enumerate(chapter["shots"]):
                ref = f"{i + 1}.{j + 1}"
                print(f"Voice {ref}", flush=True)
                text = shot["say"].replace("|", "")
                raw = []
                rate = shot.get("rate", story["rate"])
                engine = shot["speech"]["engine"]
                if engine == "recording":
                    path = (base / shot["audio"]).resolve()
                elif engine == "edge":
                    path, raw = await speak(text, shot["speech"]["voice"], rate, cache, offline)
                else:
                    path = takes[id(shot)]
                synthetic = engine != "recording"
                data, trim = condition(decode(ffmpeg, path), synthetic)
                edits = []
                if raw and brisk:
                    data, edits = pacing.compact(data, raw, trim, RATE)
                sync = shot.get("presenter", False)
                observation = observations.get(str(path)) if synthetic or sync else None
                stamps, report = alignment(text, raw, trim, data, asr, edits, observation, synthetic or sync)
                if (shot["layout"] == "custom" and brisk and synthetic and not raw
                        and report.get("timing") == "asr"):
                    data, edits = pacing.compact(data, (), 0, RATE, anchors=stamps)
                    stamps = pacing.remap(stamps, edits, RATE)
                lip_stamps = stamps
                lip_timing = report.get("timing", "edge" if raw else "manual")
                if not synthetic:
                    stamps = []
                timing = lip_timing if synthetic else "manual"
                shot["speech"]["timing"] = timing
                if timing == "estimated":
                    warnings.append(f"{ref} Estimated speech timings. Check captions and word cues or add local ASR.")
                if "transcript" in report:
                    shot["asr"] = report
                    if report["similarity"] < 1:
                        warnings.append(f"{ref} Check the ASR transcript against the audio.")
                shot["start"] = start = now()
                wav.writeframesraw((data * 32766).astype("<i2").tobytes())
                shot["end"] = end = now()
                if shot.get("emphasis"):
                    shot["emphasis_times"] = delivery.points(shot["emphasis"], plain(text), stamps, start, end)
                rows.append({
                    "shot": ref, "start_s": start, "end_s": end,
                    "engine": engine, "timing": timing,
                    "speaker": shot["speech"].get("speaker", shot["speech"].get("voice")),
                    "rate": rate if raw else "recording" if not synthetic else "native",
                    "characters": len(plain(text)),
                    "characters_per_s": round(len(plain(text)) / (end - start), 2),
                    "trimmed_s": round(sum(b - a for a, b in edits) / RATE, 6),
                })
                shot["captions"] = subtitles(shot["say"], stamps, shot.get("cuts", []), start, end)
                for cap in shot["captions"]:
                    a, b = cap["start"], cap["end"]
                    if len(plain(cap["text"])) / (b - a) > 7:
                        warnings.append(f"{ref} Check rapid subtitle {len(srt) + 1}.")
                    srt.append(f"{len(srt) + 1}\n{clock(a)} --> {clock(b)}\n{cap['text']}\n")

                resolve = partial(anchor_time, transcript=plain(text), stamps=stamps, start=start)

                if shot["layout"] == "sequence":
                    from docmodel import bind
                    bind(shot, resolve, ref)
                else:
                    for k, item in enumerate(shot["items"]):
                        item["onset"] = resolve(item.get("at", k * 0.26))
                        if item["onset"] > end - 0.15:
                            raise ValueError(f"{ref} Anchor too late. Choose an earlier word.")
                if shot["layout"] == "custom":
                    shot["marks"] = {name: resolve(at) for name, at in shot.get("cues", {}).items()}
                    for name, sec in shot["marks"].items():
                        if not start <= sec < end:
                            raise ValueError(f"{ref} cue {name} falls outside narration")
                    if stamps:
                        shot["letters"] = [[c, round(start + float(sec), 5)]
                                           for c, sec in zip(plain(text), stamps)]
                presenter.bind(shot, resolve, ref)
                if sync:
                    import visemes

                    visemes.bind(shot, plain(text), lip_stamps, lip_timing, data, RATE)
                    if shot["lip_track"]["timing"] == "estimated":
                        warnings.append(f"{ref} Lip timings estimated from voiced spans. Check mouth closures.")
                if j + 1 < len(chapter["shots"]):
                    pause(shot.get("pause", between))
            pause(tail if i == len(chapters) - 1 else after)
            chapter["end"] = now()
        # Every sample, chapter and video frame belongs to the same clock.
        wav.writeframesraw(bytes(2 * ((-wav.tell()) % (RATE // fps))))
        chapters[-1]["end"] = story["duration"] = now()
    from storyline import sections, write_notes

    if story.get("style") == "custom":
        story["fps"] = fps
        for ch in chapters:
            shots = ch["shots"]
            cuts = [ch["start"], *((a["end"] + b["start"]) / 2 for a, b in zip(shots, shots[1:])), ch["end"]]
            for shot, lo, hi in zip(shots, cuts, cuts[1:]):
                shot.update(screen_in=lo, screen_out=hi)
    story["warnings"] = warnings
    story["segments"] = sections(story)
    write_notes(story, work)
    pacing.audit(story, work, rows)
    delivery.audit(story, work, rows)
    (work / "captions.srt").write_text("\n".join(srt), encoding="utf-8")
    (work / "timeline.json").write_text(
        json.dumps(story, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    def escape(s):
        return re.sub(r"([\\;#=])", r"\\\1", s)

    meta = ";FFMETADATA1\ntitle=" + escape(story["title"]) + "\n"
    for chapter in story["segments"]:
        meta += f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(1000 * chapter['start'])}\nEND={round(1000 * chapter['end'])}\ntitle={escape(chapter['title'])}\n"
    (work / "chapters.meta").write_text(meta, encoding="utf-8")
