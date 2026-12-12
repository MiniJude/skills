# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.48,<2"]
# ///
"""Measure real-time playback and seeking in an isolated headless Chrome session."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", help="Local MP4 or local board URL")
    cli.add_argument("--browser", type=Path, help="Optional path to Chrome or Chromium with H.264 support")
    cli.add_argument("--selector", default="video", help="Choose one player on a board page")
    args = cli.parse_args()
    source = Path(args.source)
    if source.suffix.lower() == ".mp4" and source.is_file():
        url = source.resolve().as_uri()
    else:
        parsed = urlparse(args.source)
        if parsed.scheme not in ("http", "https") or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            cli.error("Supply a local MP4 or loopback board URL.")
        url = args.source
    with sync_playwright() as p:
        config = {"executable_path": str(args.browser)} if args.browser else {"channel": "chrome"}
        browser = p.chromium.launch(
            headless=True, args=["--mute-audio", "--autoplay-policy=no-user-gesture-required"], **config
        )
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 950})
            page.goto(url, wait_until="domcontentloaded")
            video = page.locator(args.selector)
            video.wait_for(state="visible")
            page.wait_for_function(
                "selector=>document.querySelector(selector)?.readyState>=2", arg=args.selector
            )
            seconds = video.evaluate("v=>v.duration")
            if not (0 < seconds < 86400):
                raise ValueError("Video duration is unavailable")
            page.set_default_timeout(int((seconds + 35) * 1000))
            # Seeks flush the decoder. Keep those frames out of the continuous run.
            stats = video.evaluate("""async v=>{
                v.pause();
                v.currentTime=0;
                v.playbackRate=1;
                let stalls=[];
                const done=new Promise((resolve,reject)=>{
                    v.addEventListener('ended',resolve,{once:true});
                    v.addEventListener('error',()=>reject(Error('Playback failed')),{once:true});
                });
                const start=v.getVideoPlaybackQuality();
                await v.play();
                const before=performance.now();
                v.addEventListener('waiting',()=>stalls.push(v.currentTime));
                await Promise.race([done,new Promise((_,reject)=>setTimeout(()=>reject(Error("Playback timed out")),(v.duration+20)*1000))]);
                const q=v.getVideoPlaybackQuality();
                return {duration:v.duration, elapsed:(performance.now()-before)/1000,
                        frames:q.totalVideoFrames-start.totalVideoFrames,
                        dropped:q.droppedVideoFrames-start.droppedVideoFrames,
                        stalls,ended:v.ended};
            }""")
            for fraction in [0.2, 0.8, 0.45]:
                video.evaluate(
                    """(v,t)=>new Promise((resolve,reject)=>{
                    const timer=setTimeout(()=>reject(Error('Seek timed out')),10000);
                    v.addEventListener('seeked',()=>{
                        clearTimeout(timer);
                        if(v.error || Math.abs(v.currentTime-t)>.08)reject(Error('Bad seek'));
                        else resolve(true);
                    },{once:true});
                    v.currentTime=t;
                })""",
                    seconds * fraction,
                )
            stats["seeks"] = 3
            print(json.dumps(stats, indent=2))
            if (
                not stats["ended"]
                or stats["frames"] < 1
                or stats["stalls"]
                or stats["dropped"] > stats["frames"] * 0.005
            ):
                raise SystemExit("Review stalls or dropped frames and retry on the intended playback device.")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
