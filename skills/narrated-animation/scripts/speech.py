"""Select a narration provider once per story. This module never imports torch."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path
from urllib import error, parse, request

ENGINES = ("auto", "qwen-local", "qwen-cloud", "edge", "recording")
SIZES = ("1.7B", "0.6B")
EDGE_VOICE = "zh-CN-XiaoxiaoNeural"
SPEAKERS = ("Serena", "Vivian", "Uncle_Fu", "Ryan", "Aiden", "Sohee", "Ono_Anna", "Dylan", "Eric")
HOME = Path(os.environ.get("NARRATED_ANIMATION_HOME") or Path.home() / ".local/share/narrated-animation").expanduser().resolve()
PYTHON = HOME / "qwen-env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ASR = HOME / "models/sherpa-onnx-zipformer-ctc-zh-int8-2025-07-03"
CLOUD_MODEL = "qwen3-tts-flash"
CLOUD_API = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"


@cache
def default_voice():
    """Load the chosen local take only when the local provider is in use."""
    path = Path(__file__).resolve().parents[1] / "assets/default-voice.json"
    profile = json.loads(path.read_text("utf-8-sig"))
    if not isinstance(profile, dict) or set(profile) != {"speaker", "instruct", "seed"}:
        raise ValueError("Expected speaker, instruct and seed in assets/default-voice.json")
    validate({"engine": "qwen-local", **profile, "chapters": []})
    return profile


def model_dir(size):
    return HOME / "models" / f"Qwen3-TTS-12Hz-{size}-CustomVoice"


def installed(size):
    folder = model_dir(size)
    return PYTHON.is_file() and all((folder / name).is_file() for name in (
        "config.json", "model.safetensors", "tokenizer_config.json", "vocab.json", "merges.txt",
        "speech_tokenizer/config.json", "speech_tokenizer/model.safetensors",
    ))


def free_gb():
    """Conservative CPU budget for automatic selection. Explicit sizes take precedence."""
    if sys.platform == "win32":
        import ctypes

        status = (ctypes.c_uint64 * 8)()
        status[0] = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status[2] / 1024**3
    if Path("/proc/meminfo").is_file():
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024**2
    return None


def shots(story):
    return [s for chapter in story["chapters"] for s in chapter["shots"] if "audio" not in s]


def specifies_qwen(story):
    return any(key in item for item in [story, *shots(story)] for key in ("qwen_size", "speaker", "instruct", "seed"))


def requested_engine(story):
    """An explicit Edge voice in a legacy script still identifies its provider."""
    if "engine" in story:
        return story["engine"]
    if "voice" in story and not specifies_qwen(story):
        return "edge"
    return "auto"


def select(story):
    engine = requested_engine(story)
    generated = shots(story)
    if not generated:
        return "recording", None
    if engine == "recording":
        raise ValueError("engine=recording requires a local audio file for every shot.")
    if engine in ("qwen-local", "auto"):
        size = story.get("qwen_size")
        if size:
            return "qwen-local", size
        ready = [s for s in SIZES if installed(s)]
        available = free_gb()
        for s in ready:
            if available is None or available >= {"1.7B": 12, "0.6B": 6}[s]:
                return "qwen-local", s
        if ready:
            raise ValueError("Low free RAM. Close other apps, install 0.6B, or explicitly select a size or engine.")
        if engine == "qwen-local" or specifies_qwen(story):
            return "qwen-local", "1.7B"
        return "edge", None
    return engine, None


def validate(story):
    engine = requested_engine(story)
    if engine not in ENGINES:
        raise ValueError(f"Use engine from {ENGINES}")
    if "qwen_size" in story and story["qwen_size"] not in SIZES:
        raise ValueError(f"Use qwen_size from {SIZES}")
    if "qwen_size" in story and engine not in ("auto", "qwen-local"):
        raise ValueError("qwen_size requires auto or qwen-local")
    for obj in [story, *(s for ch in story["chapters"] for s in ch["shots"])]:
        for field in ("speaker", "instruct", "seed"):
            if field not in obj:
                continue
            if "audio" in obj or engine in ("edge", "recording"):
                raise ValueError(f"{field} requires a synthesized Qwen take.")
            value = obj[field]
            if field == "speaker":
                if engine == "qwen-cloud":
                    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
                        raise ValueError("Invalid cloud speaker ID")
                elif value not in SPEAKERS:
                    raise ValueError(f"Use a local speaker from {SPEAKERS}")
            elif engine == "qwen-cloud":
                raise ValueError(f"{field} is not supported by {CLOUD_MODEL}")
            elif field == "seed":
                if type(value) is not int or not 0 <= value <= 2147483647:
                    raise ValueError("seed must be an integer in 0..2147483647")
            elif not isinstance(value, str) or not value.strip() or len(value) > 300 or not value.isprintable():
                raise ValueError("instruct needs 1–300 printable characters.")
            elif story.get("qwen_size") == "0.6B":
                raise ValueError("Style instructions require the 1.7B model.")
    if engine == "recording" and shots(story):
        raise ValueError("engine=recording requires a local audio file for every shot.")


def take(story, shot, engine, size):
    if "audio" in shot:
        return {"engine": "recording"}
    if engine == "edge":
        return {"engine": "edge", "voice": story.get("voice", EDGE_VOICE), "rate": shot.get("rate", story["rate"])}
    if engine == "qwen-cloud":
        return {"engine": engine, "model": CLOUD_MODEL, "speaker": shot.get("speaker", story.get("speaker", "Cherry"))}
    profile = default_voice()
    speaker = shot.get("speaker") or story.get("speaker") or os.getenv("NARRATED_QWEN_SPEAKER") or profile["speaker"]
    # Keep the selected reading direction and seed attached to that speaker only.
    use_profile = speaker == profile["speaker"]
    instruction = shot.get("instruct", story.get("instruct"))
    if size == "0.6B" and instruction:
        raise ValueError("This story requires style control. Select 1.7B or remove instruct.")
    if size == "1.7B" and not instruction and use_profile:
        instruction = profile["instruct"]
    elif size == "1.7B" and not instruction:
        tempo = int(shot.get("rate", story["rate"])[:-1])
        pace = "轻快紧凑" if tempo >= 6 else "稍慢，留足理解时间" if tempo <= -6 else "舒展连贯"
        instruction = f"用标准普通话讲给一个人听，不带地方口音，避免儿化。语速{pace}，咬字清楚，语气自然。"
    # Written stage directions have priority. Never send these marks in the spoken text.
    if size == "1.7B" and shot.get("emphasis") and "instruct" not in shot:
        instruction += "自然突出“" + "”和“".join(shot["emphasis"]) + "”，其余轻带。"
        if len(instruction) > 300:
            raise ValueError("Shorten the emphasis list or write a concise shot instruct.")
    seed = shot.get("seed", story.get("seed", profile["seed"] if use_profile else 5367))
    return {"engine": engine, "model": model_dir(size).name, "speaker": speaker,
            "instruct": instruction, "seed": seed}


def cache_path(cache, spec, text):
    # Hash exactly what changes the take. Subtitle boundaries and layout are irrelevant.
    payload = json.dumps(["zh-v1", spec, text], sort_keys=True).encode()
    return cache / (hashlib.sha256(payload).hexdigest() + ".wav")


def run_worker(script, payload):
    proc = subprocess.run(
        [str(PYTHON), "-I", "-u", str(Path(__file__).with_name(script))],
        input=json.dumps(payload).encode(), capture_output=True, check=False,
    )
    if proc.returncode:
        detail = proc.stderr.decode("utf8", "replace").strip().splitlines()
        raise RuntimeError(f"Local {script} failed: {detail[-1] if detail else proc.returncode}")
    return proc.stdout.decode("utf8")


def local(size, jobs):
    if not installed(size):
        raise ValueError(f"Missing local Qwen {size}. Run scripts/setup_qwen.py --size {size} first.")
    device = os.environ.get("NARRATED_QWEN_DEVICE", "auto")
    print(f"Synthesizing {len(jobs)} take(s) with local Qwen {size}…", flush=True)
    log = run_worker("qwen_worker.py", {"model": str(model_dir(size)), "device": device, "jobs": jobs})
    for line in log.splitlines():
        if line.startswith(("Qwen ", "Take ")):
            print(line)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected redirect from cloud speech service.")


def cloud(job):
    key = os.getenv("DASHSCOPE_API_KEY")
    if not key:
        raise ValueError("Set DASHSCOPE_API_KEY for explicitly requested Qwen cloud speech.")
    body = {"model": CLOUD_MODEL, "input": {"text": job["text"], "voice": job["speaker"], "language_type": "Chinese"}}
    req = request.Request(CLOUD_API, data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    client = request.build_opener(NoRedirect)
    try:
        with client.open(req, timeout=75) as resp:
            data = json.load(resp)
        url = parse.urlsplit(data["output"]["audio"]["url"])
        if url.scheme not in ("http", "https") or not (url.hostname or "").endswith(".aliyuncs.com") or url.username:
            raise ValueError("Unexpected cloud audio URL.")
        # Some responses contain http OSS links. Always use TLS, never forward the API key.
        with client.open(url._replace(scheme="https").geturl(), timeout=60) as resp:
            audio = resp.read(16 * 1024**2 + 1)
    except error.HTTPError as exc:
        raise RuntimeError(f"Qwen cloud HTTP {exc.code}. Verify Beijing API key, permissions and voice.") from None
    except (KeyError, TypeError, OSError, ValueError):
        raise RuntimeError("Qwen cloud speech failed. Verify the service, region and speaker.") from None
    if len(audio) > 16 * 1024**2 or len(audio) < 128 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise ValueError("Invalid cloud WAV response")
    dest = Path(job["output"])
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        wav = Path(tmp) / "take.wav"
        wav.write_bytes(audio)
        wav.replace(dest)


def prepare(story, cache, offline):
    """Generate uncached Qwen shots with one model load. Never switch providers mid-story."""
    engine, size = select(story)
    print("Speech:", engine, size or "", flush=True)
    story["speech_engine"] = engine
    missing = {}
    paths = {}
    for ch in story["chapters"]:
        for shot in ch["shots"]:
            spec = shot["speech"] = take(story, shot, engine, size)
            if spec["engine"] not in ("qwen-local", "qwen-cloud"):
                continue
            if engine == "qwen-local" and spec["speaker"] not in SPEAKERS:
                raise ValueError("Invalid NARRATED_QWEN_SPEAKER")
            text = shot["say"].replace("|", "")
            dest = cache_path(cache, spec, text)
            paths[id(shot)] = dest
            if not dest.is_file() or dest.stat().st_size < 128:
                missing[dest] = {**spec, "text": text, "output": str(dest)}
    if missing:
        cache.mkdir(parents=True, exist_ok=True)
        if engine == "qwen-local":
            local(size, list(missing.values()))
        elif offline:
            raise ValueError("Uncached Qwen cloud speech is unavailable offline.")
        else:
            for job in missing.values():
                cloud(job)
    return paths
