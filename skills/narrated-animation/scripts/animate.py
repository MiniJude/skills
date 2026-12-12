# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.26,<3", "skia-python>=138,<150", "edge-tts>=7.2,<8"]
# ///
"""Render an original vector explainer from one JSON storyboard."""

import argparse
import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import art
import movie
import narration
import stage
import storyboard


def tools(directory):
    def resolve(tool):
        if directory:
            value = shutil.which(tool, path=str(directory.resolve()))
        else:
            value = shutil.which(tool) or shutil.which(tool, path=str(Path.home() / ".showtime/bin"))
        if not value:
            raise ValueError(f"Missing {tool}. Install FFmpeg and FFprobe, or pass --ffmpeg-dir.")
        return value

    ffmpeg, ffprobe = resolve("ffmpeg"), resolve("ffprobe")
    for option, names in [("-encoders", ["libx264", "aac"]), ("-filters", ["loudnorm"])]:
        info = subprocess.check_output([ffmpeg, "-hide_banner", option])
        for name in names:
            if name.encode() not in info:
                raise ValueError(f"FFmpeg does not provide {name}.")
    return ffmpeg, ffprobe


def new_run(root, name):
    root.mkdir(parents=True, exist_ok=True)
    for n in range(1, 10000):
        path = root / (name if n == 1 else f"{name}-{n:02}")
        try:
            path.mkdir()
            return path
        except FileExistsError:
            pass
    raise ValueError("Choose another output directory")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("story", type=Path, help="UTF-8 JSON storyboard")
    parser.add_argument("--out", type=Path, help="Build root for local speech cache and versioned runs")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--check", action="store_true", help="Check story, fonts and tools with no synthesis or output"
    )
    modes.add_argument(
        "--stills", action="store_true", help="Only build audio, timeline, SRT and PNG previews"
    )
    modes.add_argument(
        "--draft", action="store_true", help="Render 960x540 at 25 fps instead of 1920x1080 at 50 fps"
    )
    parser.add_argument("--font", type=Path, help="TTF/OTF with complete character coverage")
    parser.add_argument("--ffmpeg-dir", type=Path, help="Folder containing FFmpeg and FFprobe")
    parser.add_argument(
        "--asr-dir", type=Path, help="Optional local sherpa-onnx Zipformer CTC model directory"
    )
    parser.add_argument("--offline", action="store_true", help="Only use local recordings or cached speech")
    args = parser.parse_args()
    if not args.out and not args.check:
        parser.error("Choose a build directory with --out")
    story = storyboard.load(args.story)
    print("Font:", art.select_font(args.font, storyboard.lines(story)))
    ffmpeg, ffprobe = tools(args.ffmpeg_dir)
    print("FFmpeg:", ffmpeg)
    if args.check:
        print("Storyboard OK. Audio and timings have not been checked.")
        return
    root = args.out.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep generated media and speech cache outside the skill folder.")
    mode = "stills" if args.stills else "draft" if args.draft else "final"
    work = new_run(root, mode)
    print("Run:", work, flush=True)
    width, fps = (960, 25) if args.draft else (1920, 50)
    asyncio.run(
        narration.narrate(
            story, args.story.parent, root / ".voice", work, ffmpeg, fps, args.offline, args.asr_dir
        )
    )
    for warning in story["warnings"]:
        print("Review:", warning)
    stage.previews(story, work)
    if not args.stills:
        video = movie.encode(story, work, ffmpeg, width, fps)
        movie.verify(story, work, ffmpeg, ffprobe, width, fps)
        print("MP4:", video)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, ImportError, subprocess.CalledProcessError) as err:
        raise SystemExit(f"Animation failed: {err}") from err
