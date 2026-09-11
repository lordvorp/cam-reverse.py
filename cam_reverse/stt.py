from __future__ import annotations

import array


def load_whisper(model_size: str):
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise ImportError(
            "faster-whisper is required for listen; "
            "install with: pip install 'cam-reverse[listen]'"
        ) from e

    return WhisperModel(model_size, device="cpu", compute_type="int8")


def transcribe_pcm16(model, pcm16: bytes, *, sample_rate: int = 8000) -> str:
    samples = array.array("h")
    samples.frombytes(pcm16)
    audio = [sample / 32768.0 for sample in samples]
    segments, _info = model.transcribe(
        audio,
        language="en",
        vad_filter=False,
    )
    return " ".join(segment.text.strip() for segment in segments if segment.text).strip()
