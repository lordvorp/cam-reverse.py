"""A-law → PCM16LE and simple rate conversion for mic sinks."""

from __future__ import annotations

from ..alaw import alaw_to_pcm16
from .types import AudioFormat, CAM_ALAW_8K, OPENCLAW_PCM16_24K, PcmChunk


def alaw8k_to_pcm16_8k(alaw: bytes) -> bytes:
    return alaw_to_pcm16(alaw)


def upsample_pcm16_le(pcm: bytes, factor: int) -> bytes:
    """Nearest-neighbor upsample (factor copies of each sample). Good enough for Talk stub."""
    if factor == 1:
        return pcm
    if factor < 1 or len(pcm) % 2:
        raise ValueError("pcm16le requires even length and factor >= 1")
    out = bytearray(len(pcm) * factor)
    o = 0
    for i in range(0, len(pcm), 2):
        sample = pcm[i : i + 2]
        for _ in range(factor):
            out[o : o + 2] = sample
            o += 2
    return bytes(out)


def cam_alaw_to_openclaw_pcm(alaw: bytes, *, gap: bool = False, t_mono_ms: int | None = None) -> PcmChunk:
    """Convert one camera A-law chunk to OpenClaw Talk PCM (24 kHz mono s16le)."""
    pcm8 = alaw8k_to_pcm16_8k(alaw)
    # 8000 → 24000 is exactly 3×; keep stub free of numpy.
    pcm24 = upsample_pcm16_le(pcm8, 3)
    return PcmChunk(pcm=pcm24, format=OPENCLAW_PCM16_24K, gap=gap, t_mono_ms=t_mono_ms)


def convert_chunk(
    alaw: bytes,
    *,
    gap: bool = False,
    target: AudioFormat = OPENCLAW_PCM16_24K,
    t_mono_ms: int | None = None,
) -> PcmChunk:
    if target == OPENCLAW_PCM16_24K:
        return cam_alaw_to_openclaw_pcm(alaw, gap=gap, t_mono_ms=t_mono_ms)
    if target.encoding == "pcm16" and target.sample_rate_hz == 8000:
        return PcmChunk(pcm=alaw8k_to_pcm16_8k(alaw), format=target, gap=gap, t_mono_ms=t_mono_ms)
    if target == CAM_ALAW_8K:
        return PcmChunk(pcm=alaw, format=CAM_ALAW_8K, gap=gap, t_mono_ms=t_mono_ms)
    raise NotImplementedError(f"unsupported target format: {target}")
