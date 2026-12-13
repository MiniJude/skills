"""Encode a single constant-rate stream, then verify the MP4 before delivery."""

import itertools
import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from narration import RATE, decode
from stage import Stage


def loudness(ffmpeg, path):
    result = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-nostdin",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-af",
            "loudnorm=I=-16:LRA=7:TP=-2:print_format=json",
            "-f",
            "null",
            "-",
        ],
        stderr=subprocess.PIPE,
        check=True,
    )
    log = result.stderr.decode("utf8", "replace")
    values = json.loads(log[log.rindex("{") : log.rindex("}") + 1])
    if not all(math.isfinite(float(v)) for k, v in values.items() if k.startswith("input_")):
        raise ValueError("Unmeasurable audio. Check the voice recording.")
    return values


def normalizer(measured):
    params = {
        "measured_I": "input_i",
        "measured_LRA": "input_lra",
        "measured_TP": "input_tp",
        "measured_thresh": "input_thresh",
        "offset": "target_offset",
    }
    settings = ":".join(k + "=" + measured[v] for k, v in params.items())
    return "loudnorm=I=-16:LRA=7:TP=-2:" + settings + ":linear=false,aresample=48000"


def encode(story, work, ffmpeg, width, fps, project=None):
    output = work / "film.mp4"
    height = width * 9 // 16
    frames = round(story["duration"] * fps)
    print(f"Rendering {frames} frames at {width}x{height}, {fps} fps", flush=True)
    track = work / ("mix.wav" if story.get("style") in ("documentary", "technical", "custom") else "voice.wav")
    af = normalizer(loudness(ffmpeg, track))
    # The loudnorm filter can round a tail to 100 ms. Keep silence frame-exact.
    samples = round(story["duration"] * 48000)
    af += f",apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB"
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgra",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-i",
        str(track),
        "-f",
        "ffmetadata",
        "-i",
        str(work / "chapters.meta"),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_metadata",
        "2",
        "-map_chapters",
        "2",
        "-vf",
        "scale=in_range=pc:out_range=tv:out_color_matrix=bt709",
        "-pix_fmt",
        "yuv420p",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-c:v",
        "libx264",
        "-threads",
        "6",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-g",
        str(fps * 2),
        "-af",
        af,
        "-ar",
        "48000",
        "-c:a",
        "aac",
        "-b:a",
        "144k",
        "-movflags",
        "+faststart",
        str(output),
    ]
    if story.get("subtitles") == "soft":
        index = cmd.index("-map")
        cmd[index:index] = ["-i", str(work / "captions.srt")]
        cmd[-1:-1] = ["-map", "3:s:0", "-c:s", "mov_text", "-metadata:s:s:0", "language=zho",
                      "-disposition:s:0", "0"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        try:
            if project is not None and project.workers > 1:
                from parallel_frames import render
                render(encoder.stdin, story, project, work, width, frames, project.workers)
            else:
                canvas = Stage(width, project)
                for i in range(frames):
                    encoder.stdin.write(canvas.draw(story, i / fps))
                    if (i + 1) % (fps * 15) == 0:
                        print(f"Frames {i + 1}/{frames}", flush=True)
        finally:
            encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg encoding failed")
    return output


def speech_offsets(work, ffmpeg, video, story):
    """Compare a voiced window of every shot with the decoded AAC track."""
    actual = decode(ffmpeg, video)
    results = []
    with wave.open(str(work / "voice.wav"), "rb") as source:
        for ch in story["chapters"]:
            for shot in ch["shots"]:
                start = round(shot["start"] * RATE)
                source.setpos(start)
                pcm = np.frombuffer(
                    source.readframes(round((shot["end"] - shot["start"]) * RATE)), dtype="<i2"
                ).astype(np.float32)
                size = min(4800, len(pcm))
                blocks = pcm[: len(pcm) // size * size].reshape(-1, size)
                idx = int(np.argmax(np.sum(blocks**2, axis=1)))
                x = blocks[idx]
                pos = start + idx * size
                margin = RATE // 10
                y = actual[pos - margin : pos + size + margin]
                corr = np.correlate(y, x, "valid")
                peak = int(np.argmax(corr))
                score = float(
                    corr[peak] / max(1e-9, np.linalg.norm(x) * np.linalg.norm(y[peak : peak + size]))
                )
                results.append(
                    {
                        "start": shot["start"],
                        "offset_ms": round((peak - margin) * 1000 / RATE, 3),
                        "correlation": round(score, 4),
                    }
                )
    return results


def verify(story, work, ffmpeg, ffprobe, width, fps):
    video = work / "film.mp4"
    probe = json.loads(
        subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-of",
                "json",
                "-show_entries",
                "stream=codec_name,width,height,r_frame_rate,duration,nb_frames:chapter=start_time,end_time:chapter_tags=title",
                str(video),
            ]
        )
    )
    v, a = probe["streams"][:2]
    checks = {}
    checks["streams"] = (v["codec_name"], a["codec_name"], v["width"], v["height"]) == (
        "h264",
        "aac",
        width,
        width * 9 // 16,
    )
    frames = round(story["duration"] * fps)
    checks["frames"] = int(v["nb_frames"]) == frames and v["r_frame_rate"] == f"{fps}/1"
    checks["duration"] = all(abs(float(track["duration"]) - story["duration"]) < 0.025 for track in (v, a))
    if story.get("subtitles") == "soft":
        checks["subtitle_stream"] = any(s["codec_name"] == "mov_text" for s in probe["streams"])
    chapters = probe.get("chapters", [])
    checks["chapters"] = len(chapters) == len(story["segments"]) and all(
        info.get("tags", {}).get("title") == ch["title"]
        and abs(float(info["start_time"]) - ch["start"]) < 0.002
        and abs(float(info["end_time"]) - ch["end"]) < 0.002
        for info, ch in zip(chapters, story["segments"])
    )
    pts = subprocess.check_output(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "packet=pts_time",
            "-of",
            "csv=p=0",
            str(video),
        ]
    )
    checks["pacing"] = sorted(round(float(t) * 1000) for t in pts.split()) == list(
        range(0, frames * 1000 // fps, 1000 // fps)
    )
    intervals = [cap for c in story["chapters"] for shot in c["shots"] for cap in shot["captions"]]
    checks["captions"] = (
        intervals[0]["start"] >= 0
        and intervals[-1]["end"] <= story["duration"]
        and all(l["end"] <= r["start"] for l, r in itertools.pairwise(intervals))
    )
    offsets = speech_offsets(work, ffmpeg, video, story)
    checks["audio_sync"] = all(abs(o["offset_ms"]) < 20 and o["correlation"] >= 0.90 for o in offsets)
    audio = loudness(ffmpeg, video)
    lufs, peak = float(audio["input_i"]), float(audio["input_tp"])
    checks["loudness"] = abs(lufs + 16) <= 1 and peak <= -1
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(video),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    checks["decode"] = True
    report = {
        "duration": story["duration"],
        "frames": frames,
        "fps": fps,
        "width": width,
        "captions": len(intervals),
        "chapters": len(chapters),
        "navigation": story["segments"],
        "lufs": lufs,
        "peak_dbtp": peak,
        "checks": checks,
        "voice_offsets": offsets,
        "warnings": story["warnings"],
    }
    (Path(work) / "checks.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError("Review checks.json before delivery: " + ", ".join(failed))
    print(f"Verified {frames} frames, {len(intervals)} captions, {lufs} LUFS, peak {peak} dBTP", flush=True)
