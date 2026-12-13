# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.26,<3", "skia-python>=138,<150", "edge-tts>=7.2,<8", "moderngl>=5.12,<6", "pypinyin>=0.53,<1"]
# ///
"""Render a narrated lesson, documentary or technical animation from one JSON storyboard."""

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
import neticons
import presenter
import speech
import stage
import storyboard
import storyline


def tools(directory, voice_only=False):
    def resolve(tool):
        if directory:
            value = shutil.which(tool, path=str(directory.resolve()))
        else:
            value = shutil.which(tool) or shutil.which(tool, path=str(Path.home() / ".showtime/bin"))
        if not value:
            raise ValueError(f"Missing {tool}. Install FFmpeg and FFprobe, or pass --ffmpeg-dir.")
        return value

    ffmpeg = resolve("ffmpeg")
    if voice_only:
        return ffmpeg, None
    ffprobe = resolve("ffprobe")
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
    modes.add_argument("--plan", action="store_true", help="Review the narration and visual plan before audio or rendering")
    modes.add_argument("--audition", type=Path, metavar="VOICES.json",
                       help="Compare local Qwen profiles on shot one without rendering video")
    modes.add_argument("--takes", type=Path, metavar="TAKES.json",
                       help="Compare readings of selected shots by the same local Qwen speaker, audio only")
    modes.add_argument(
        "--check", action="store_true", help="Check story, fonts and tools with no synthesis or output"
    )
    modes.add_argument(
        "--voice-only", action="store_true", help="Listen to narration and check its pacing without graphics"
    )
    modes.add_argument(
        "--stills", action="store_true", help="Only build audio, timeline, SRT and PNG previews"
    )
    modes.add_argument(
        "--draft", action="store_true", help="Render 960x540 at 25 fps instead of 1920x1080 at 50 fps"
    )
    parser.add_argument("--style", choices=("education", "documentary", "technical"), help="Override a built-in layout")
    media = parser.add_mutually_exclusive_group()
    media.add_argument("--director", type=Path, help="Execute this trusted project Python renderer for a free-form script")
    media.add_argument("--picture", type=Path, help="Composite an externally rendered 16:9 video on the narration clock")
    parser.add_argument("--workers", type=int, default=1, help="Independent CPU workers for seekable --director frames")
    parser.add_argument("--font", type=Path, help="TTF/OTF with complete character coverage")
    parser.add_argument("--ffmpeg-dir", type=Path, help="Folder containing FFmpeg and FFprobe")
    parser.add_argument(
        "--asr-dir", type=Path, help="Optional local sherpa-onnx Zipformer CTC model directory"
    )
    parser.add_argument("--engine", choices=speech.ENGINES, help="Override the storyboard's narration engine")
    parser.add_argument("--speaker", help="Set the Qwen speaker for shots without their own override")
    parser.add_argument("--qwen-size", choices=speech.SIZES, help="Pin a local CustomVoice model size")
    parser.add_argument("--offline", action="store_true", help="Allow local inference, recordings and cache only")
    args = parser.parse_args()
    if not 1 <= args.workers <= 32 or (args.workers > 1 and not args.director):
        parser.error("Use --workers 1..32 only with a frame-independent --director.")
    if not args.out and not (args.check or args.plan):
        parser.error("Choose a build directory with --out")
    if args.audition:
        if args.engine not in (None, "qwen-local") or args.speaker:
            parser.error("--audition uses local Qwen. Specify speakers in the profiles file.")
        args.engine = "qwen-local"
    story = storyboard.load(args.story, args.style, engine=args.engine, speaker=args.speaker,
                            qwen_size=args.qwen_size)
    story["warnings"] = list(storyline.review(story))
    if args.plan:
        if args.out:
            root = args.out.resolve()
            if root.is_relative_to(Path(__file__).resolve().parents[1]):
                raise ValueError("Keep the plan outside the skill folder.")
            work = new_run(root, "plan")
            print("Plan:", storyline.write_plan(story, work))
        else:
            print(storyline.plan(story))
        return
    custom = story.get("style") == "custom"
    if (args.director or args.picture) and not custom:
        parser.error("For a project renderer, omit preset style, layout and items from the script.")
    layered = story.get("style") in ("documentary", "technical")
    project = None
    audio_only = args.voice_only or args.audition or args.takes
    ffmpeg, ffprobe = tools(args.ffmpeg_dir, audio_only)
    print("FFmpeg:", ffmpeg)
    if audio_only:
        layered = False
    elif layered:
        import editorial

        print("Font:", editorial.select_font(args.font, storyboard.lines(story)))
        editorial.setup(story, args.story.parent, ffprobe)
        if story["style"] == "technical":
            import technical

            technical.prepare(story)
    else:
        print("Font:", art.select_font(args.font, storyboard.lines(story)))
    if not audio_only:
        if custom and (not args.check or args.director or args.picture):
            from project import Project
            project = Project(args.director, args.picture, ffmpeg, ffprobe)
            project.font = args.font
            project.workers = args.workers
        presenter.prepare(story)
    if args.check:
        engine, size = speech.select(story)
        for shot in speech.shots(story):
            speech.take(story, shot, engine, size)
        print("Speech:", engine, size or "", "(installed)" if size and speech.installed(size) else "")
        if size and not speech.installed(size):
            print(f"Review: Qwen {size} not installed, only cached speech can be used.")
        for warning in story["warnings"]:
            print("Review:", warning)
        print("Storyboard OK. Audio and timings have not been checked.")
        return
    root = args.out.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep generated media and speech cache outside the skill folder.")
    if args.audition or args.takes:
        import audition

        work = new_run(root, "takes" if args.takes else "audition")
        print("Run:", work, flush=True)
        if args.takes:
            audition.readings(story, args.takes, root / ".voice", work, ffmpeg)
        else:
            audition.compare(story, args.audition, root / ".voice", work, ffmpeg)
        return
    mode = "voice" if args.voice_only else "stills" if args.stills else "draft" if args.draft else "final"
    work = new_run(root, mode)
    print("Run:", work, flush=True)
    storyline.write_plan(story, work)
    refs = sorted({
        it["icon"][4:]
        for ch in story["chapters"]
        for sh in ch["shots"]
        for it in sh["items"]
        if it.get("icon", "").startswith("net:")
    })
    if refs and not args.voice_only:
        neticons.setup(root / ".icons")
        neticons.prefetch(refs, args.offline)
        story.setdefault("warnings", []).extend(neticons.WARNINGS)
        for warning in neticons.WARNINGS:
            print("Review:", warning)
    width, fps = (960, 25) if args.draft else (1920, 50)
    asyncio.run(
        narration.narrate(
            story, args.story.parent, root / ".voice", work, ffmpeg, fps, args.offline, args.asr_dir
        )
    )
    if project:
        project.prepare(story, work)
    if layered or project:
        import soundtrack
        if story["style"] == "documentary":
            editorial.prepare_clips(story, work, ffmpeg, width, fps)
        soundtrack.mix(story, args.story.parent, work, ffmpeg, project)
    for warning in story["warnings"]:
        print("Review:", warning)
    if args.voice_only:
        print("Listen:", work / "voice.wav")
        return
    try:
        stage.previews(story, work, project)
        if not args.stills:
            video = movie.encode(story, work, ffmpeg, width, fps, project)
            movie.verify(story, work, ffmpeg, ffprobe, width, fps)
            print("MP4:", video)
    finally:
        if project:
            project.close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, ImportError, subprocess.CalledProcessError) as err:
        raise SystemExit(f"Animation failed: {err}") from err
