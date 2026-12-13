"""Private entry point for the isolated, offline CustomVoice environment."""

import json
import os
import sys
import tempfile
from pathlib import Path


def synthesize(request):
    threads = min(6, max(1, (os.cpu_count() or 2) // 2))
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false",
                      OMP_NUM_THREADS=str(threads), MKL_NUM_THREADS=str(threads))
    import numpy as np
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    folder = Path(request["model"]).resolve(strict=True)
    device = request.get("device", "auto")
    if device == "auto":
        minimum = 6 if "1.7B" in folder.name else 4
        cuda = torch.cuda.is_available() and torch.cuda.mem_get_info()[0] >= minimum * 1024**3
        device = "cuda" if cuda else "cpu"
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested device unavailable. Set NARRATED_QWEN_DEVICE=cpu or auto.")
    dtype = torch.float32 if device == "cpu" else (
        torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    )
    print(f"Qwen {folder.name} on {device}, {dtype}", flush=True)
    model = Qwen3TTSModel.from_pretrained(str(folder), device_map=device, dtype=dtype, attn_implementation="sdpa")
    model.model.eval()
    # Each take has its own seed, independent of the order or other cache hits.
    with torch.inference_mode():
        for i, job in enumerate(request["jobs"], 1):
            torch.manual_seed(job["seed"])
            text = job["text"]
            limit = max(220, 6 * len(text) + 90)
            audio, sr = model.generate_custom_voice(
                text=text, language="Chinese", speaker=job["speaker"], instruct=job.get("instruct") or None,
                do_sample=True, temperature=0.82, top_p=0.95, max_new_tokens=limit,
            )
            samples = audio[0]
            if len(samples) < sr / 3 or not np.isfinite(samples).all() or abs(samples).max() < 0.003:
                raise ValueError("Empty or invalid Qwen synthesis. Try another take.")
            if len(samples) / sr >= (limit - 2) / 12.5:
                raise ValueError("Qwen reached its generation limit. Shorten this shot and listen again.")
            dest = Path(job["output"])
            dest.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                wav = Path(tmp) / "take.wav"
                sf.write(wav, samples, sr, subtype="FLOAT")
                wav.replace(dest)
            print(f"Take {i}/{len(request['jobs'])} {job['speaker']} {len(samples) / sr:.2f}s", flush=True)


if __name__ == "__main__":
    synthesize(json.loads(sys.stdin.buffer.read()))
