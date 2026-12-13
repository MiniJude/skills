"""Install or verify a private Qwen runtime and checksum-pinned local speech models."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

import speech

MANIFEST = Path(__file__).resolve().parents[1] / "assets/qwen-models.json"
ASR_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{speech.ASR.name}.tar.bz2"
ARCHIVE_SHA = "f3ad1814fea34c407eab0cc3df6f6b625419ac9a60d8aebd8efe772a8e85ef67"
ASR_FILES = {
    "model.int8.onnx": "e291b9c468b651e2697caa09bc684326c3addc6a019e78eb537cfd1a8248ca07",
    "tokens.txt": "6fed8c6c248516f38e7faa19404b57413e8ce259f1cbc1fa4aebc86eac32fdfd",
}


def matches(path, checksum):
    if not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest() == checksum


def fetch(url, dest, checksum, verify=False):
    if matches(dest, checksum):
        return
    if verify:
        raise ValueError(f"Missing file or SHA-256 mismatch: {dest}")
    dest.parent.mkdir(exist_ok=True, parents=True)
    print(f"Fetching {dest.name}…", flush=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        partial = Path(temp) / "download"
        for attempt in range(3):
            try:
                with urlopen(url, timeout=90) as source, partial.open("wb") as out:
                    if not source.geturl().startswith("https://"):
                        raise ValueError("Insecure download redirect")
                    shutil.copyfileobj(source, out, 1024 * 1024)
                if not matches(partial, checksum):
                    raise OSError(f"SHA-256 mismatch: {dest.name}")
                partial.replace(dest)
                return
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)


def aligner(verify):
    folder = speech.ASR
    for name, checksum in ASR_FILES.items():
        if not matches(folder / name, checksum):
            if verify:
                raise ValueError(f"Missing or damaged alignment file: {name}")
            break
    else:
        return
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        archive = Path(temp) / (folder.name + ".tar.bz2")
        fetch(ASR_URL, archive, ARCHIVE_SHA)
        with tarfile.open(archive, "r:bz2") as bundle:
            for item in bundle:
                name = Path(item.name).name
                if not item.isfile() or name not in ASR_FILES:
                    continue
                dest = Path(temp) / name
                with bundle.extractfile(item) as source, dest.open("wb") as out:
                    shutil.copyfileobj(source, out)
                if not matches(dest, ASR_FILES[name]):
                    raise ValueError(f"Bad alignment download: {name}")
                dest.replace(folder / name)
    aligner(True)


def runtime(args):
    py = str(speech.PYTHON)
    if not args.verify:
        if not speech.PYTHON.is_file():
            subprocess.run(["uv", "venv", "--python", "3.12", str(speech.HOME / "qwen-env")], check=True)
        pip = ["uv", "pip", "install", "--python", py]
        deps = ["torch==2.9.1", "torchaudio==2.9.1", "transformers==4.57.3", "accelerate==1.12.0",
                "numpy>=1.26,<3", "soundfile", "onnxruntime", "librosa", "sox", "einops"]
        if args.align:
            deps.append("sherpa-onnx==2.0.4")
        if sys.platform != "darwin":
            deps.extend(["--torch-backend", args.backend])
        subprocess.run([*pip, *deps], check=True)
        # Only the inference API is used. Skip the optional Gradio demo web stack.
        subprocess.run([*pip, "--no-deps", "qwen-tts==0.1.1"], check=True)
    probe = "import torch, soundfile, qwen_tts, transformers"
    if args.align:
        probe += ", sherpa_onnx"
    probe += ";print('torch', torch.__version__, 'CUDA', torch.cuda.is_available())"
    result = subprocess.run([py, "-I", "-c", probe], capture_output=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf8", "replace")[-1200:])
    print(result.stdout.decode("utf8", "replace").strip().splitlines()[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=speech.SIZES, default="1.7B")
    parser.add_argument("--align", action="store_true", help="Include the Chinese Zipformer CTC aligner")
    parser.add_argument("--backend", default="cpu", choices=("cpu", "auto", "cu128"))
    parser.add_argument("--verify", action="store_true", help="Offline imports and SHA-256 checks only")
    args = parser.parse_args()
    print(f"Home: {speech.HOME}", flush=True)
    runtime(args)
    folder = speech.model_dir(args.size)
    manifest = json.loads(MANIFEST.read_text("utf8"))[args.size]
    prefix = f"https://modelscope.cn/models/Qwen/{folder.name}/resolve/{manifest['revision']}/"
    for name, checksum in manifest["files"].items():
        fetch(prefix + name, folder / name, checksum, args.verify)
    print(f"Verified {folder.name} ({len(manifest['files'])} files).")
    if args.align:
        aligner(args.verify)
        print(f"Verified {speech.ASR.name}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        raise SystemExit(f"Setup failed: {exc}") from exc
