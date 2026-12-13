"""Optional offline Chinese word timing for providers that return a waveform only."""

import json
import sys
from pathlib import Path

import numpy as np


def recognizer(directory):
    import sherpa_onnx

    model = next(
        (directory / name for name in ("model.int8.onnx", "model.onnx") if (directory / name).is_file()), None
    )
    if not model or not (directory / "tokens.txt").is_file():
        raise ValueError("Expected a Zipformer CTC directory with model.int8.onnx or model.onnx and tokens.txt")
    return sherpa_onnx.OfflineRecognizer.from_zipformer_ctc(
        model=str(model), tokens=str(directory / "tokens.txt"), num_threads=4
    )


def recognize(asr, data, rate):
    stream = asr.create_stream()
    # Flush a final short syllable without changing the audio delivered to the user.
    stream.accept_waveform(rate, np.pad(data, (0, round(rate * 0.5))))
    asr.decode_stream(stream)
    result = stream.result
    return {"text": result.text, "times": list(result.timestamps), "tokens": list(result.tokens)}


def auto_recognize(paths):
    """Use the companion runtime, without installing ASR in the renderer."""
    import speech

    if not paths or not speech.PYTHON.is_file() or not (speech.ASR / "model.int8.onnx").is_file():
        return {}
    files = list(dict.fromkeys(str(p) for p in paths.values()))
    result = speech.run_worker("voice_alignment.py", {"dir": str(speech.ASR), "files": files})
    return json.loads(result)


def word_times(text, match, result, data, rate, trim):
    """Match recognized characters to the script. Interpolate gaps, never rewrite captions."""
    heard = "".join(c for c in result["text"].casefold() if c.isalnum())
    times = result["times"]
    if len(times) != len(heard):
        # This Chinese Zipformer uses byte BPE. A character may span several
        # tokens. Only the leading piece carries the SentencePiece boundary.
        starts = [t for token, t in zip(result["tokens"], times) if token.startswith("▁")]
        if len(starts) == len(heard):
            times = starts
        else:
            times = [t for token, t in zip(result["tokens"], times) for c in token.casefold() if c.isalnum()]
    if len(times) != len(heard) or match.ratio() < 0.65:
        return None
    anchors = {a + j: times[b + j] - trim for a, b, k in match.get_matching_blocks() for j in range(k)}
    if not anchors:
        return None
    duration = len(data) / rate
    anchors.setdefault(0, 0.0)
    anchors[len(text)] = duration
    keys = sorted(anchors)
    offsets = np.interp(np.arange(len(text)), keys, [anchors[i] for i in keys])
    return np.maximum.accumulate(np.clip(offsets, 0, duration - 0.01)).tolist()


def estimate(count, data, rate):
    """Fallback when no alignment model is installed. Skip long silent stretches."""
    block = rate // 100
    frames = data[:len(data) // block * block].reshape(-1, block)
    active = np.flatnonzero(np.mean(frames ** 2, axis=1) > 0.003**2)
    if len(active) < count:
        return np.linspace(0, len(data) / rate, count, endpoint=False).tolist()
    return (active[np.arange(count) * len(active) // count] * block / rate).tolist()


def main():
    import soundfile as sf

    job = json.loads(sys.stdin.buffer.read())
    asr = recognizer(Path(job["dir"]))
    output = {}
    for path in job["files"]:
        waveform, sr = sf.read(path, dtype="float32", always_2d=True)
        output[path] = recognize(asr, waveform.mean(axis=1), sr)
    print(json.dumps(output))


if __name__ == "__main__":
    main()
