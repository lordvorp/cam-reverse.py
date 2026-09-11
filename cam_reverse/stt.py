from __future__ import annotations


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
    import numpy as np

    audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
    if sample_rate != 16000 and audio.size:
        output_length = round(audio.size * 16000 / sample_rate)
        source_positions = np.arange(audio.size, dtype=np.float64)
        target_positions = np.arange(output_length, dtype=np.float64) * (
            sample_rate / 16000
        )
        audio = np.interp(target_positions, source_positions, audio).astype(np.float32)

    segments, _info = model.transcribe(
        audio,
        language="en",
        vad_filter=False,
    )
    return " ".join(segment.text.strip() for segment in segments if segment.text).strip()
