"""Project artwork on the narration clock. Only explicit CLI paths can load Python."""

import importlib.util
import json
import subprocess
import sys
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

import art
import skia as sk


@dataclass(frozen=True)
class Frame:
    canvas: sk.Canvas
    pixels: object
    story: dict
    shot: dict
    index: int
    t: float                 # absolute seconds
    elapsed: float           # signed, relative to speech start
    progress: float          # normalized over this shot including its handles
    marks: dict              # named cues in absolute seconds


class Project:
    """A fresh renderer can seek directly to any frame, including review frames."""
    workers = 1
    score = None
    module = None
    process = None
    colors = ("#10191E", "#FFF6E2", "#FFC269")
    dark = False

    def __init__(self, director, picture, ffmpeg, ffprobe):
        self.picture, self.ffmpeg = picture, ffmpeg
        if director:
            path = self.path = director.resolve(strict=True)
            if path.suffix != ".py":
                raise ValueError("--director requires a trusted local Python file")
            spec = importlib.util.spec_from_file_location("_film_project", path)
            module = self.module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            # Load siblings without allowing a project to replace skill or stdlib imports.
            sys.path.append(str(path.parent))
            spec.loader.exec_module(module)
            if not callable(getattr(module, "draw", None)):
                raise ValueError("Provide draw(frame) in the director file.")
            self.colors = getattr(module, "COLORS", self.colors)
            self.dark = getattr(module, "DARK_CAPTIONS", False)
            self.score = getattr(module, "score", None)
        elif picture:
            self.picture = picture.resolve(strict=True)
            meta = subprocess.check_output([ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=duration,width,height:format=duration", "-of", "json", str(self.picture)])
            info = json.loads(meta)
            tracks = info.get("streams", [])
            if not tracks or tracks[0]["width"] * 9 != tracks[0]["height"] * 16:
                raise ValueError("--picture requires a 16:9 video.")
            self.seconds = float(tracks[0].get("duration") or info["format"]["duration"])
        else:
            raise ValueError("For project art pass --director FILE.py or --picture VIDEO, or use --voice-only.")

    def prepare(self, story, work):
        self.shots = [sh for ch in story["chapters"] for sh in ch["shots"]]
        self.cuts = [s["screen_in"] for s in self.shots]
        if self.picture and abs(self.seconds - story["duration"]) > 1 / story["fps"] + .001:
            raise ValueError(f"Picture {self.seconds:.3f}s does not match voice {story['duration']:.3f}s.")
        if hasattr(self.module, "prepare"):
            self.module.prepare(story, Path(work))

    def close(self):
        if self.process:
            self.process.terminate()
            self.process.wait()
            self.process.stdout.close()
            self.process = None

    def blit(self, pixels, t, fps):
        # Scrub preview frames and stream the final sequentially without decoding to an image folder.
        h, w = pixels.shape[:2]
        target = round(t * fps)
        if not self.process or w != self.width or not self.current <= target <= self.current + fps:
            self.close()
            self.current, self.width = target, w
            self.process = subprocess.Popen([self.ffmpeg, "-v", "error", "-nostdin", "-ss", f"{target/fps:.8f}",
                "-i", str(self.picture), "-an", "-sn", "-vf", f"fps={fps},scale={w}:{h},tpad=stop=1:stop_mode=clone",
                "-pix_fmt", "bgra", "-f", "rawvideo", "pipe:1"], stdout=subprocess.PIPE)
        while self.current <= target:
            if self.process.stdout.readinto(memoryview(pixels).cast("B")) != pixels.nbytes:
                raise ValueError(f"Picture ended before frame {target}")
            self.current += 1

    def draw(self, story, t, pixels):
        i = max(0, bisect_right(self.cuts, t) - 1)
        sh = self.shots[i]
        if self.picture:
            self.blit(pixels, t, story["fps"])
        else:
            canvas = art.C
            level = canvas.save()
            try:
                canvas.clear(sk.ColorBLACK)
                art.now = t
                p = art.clamp((t - sh["screen_in"]) / (sh["screen_out"] - sh["screen_in"]))
                self.module.draw(Frame(canvas, pixels, story, sh, i, t, t-sh["start"], p, sh["marks"]))
            finally:
                canvas.restoreToCount(level)
                art.C = canvas
        return sh, self.colors, self.dark
