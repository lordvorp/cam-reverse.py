from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Encoding = Literal["alaw", "pcm16"]


@dataclass(frozen=True)
class AudioFormat:
    encoding: Encoding
    sample_rate_hz: int
    channels: int = 1

    def __str__(self) -> str:
        return f"{self.encoding}/{self.sample_rate_hz}/{self.channels}"


# Native camera wire format (session "audio" event payload).
CAM_ALAW_8K = AudioFormat(encoding="alaw", sample_rate_hz=8000, channels=1)

# OpenClaw Talk / plugin-sdk realtime input.
OPENCLAW_PCM16_24K = AudioFormat(encoding="pcm16", sample_rate_hz=24000, channels=1)


@dataclass(frozen=True)
class PcmChunk:
    """One mic frame after conversion to ``format`` (usually PCM16LE)."""

    pcm: bytes
    format: AudioFormat
    gap: bool = False
    t_mono_ms: int | None = None
