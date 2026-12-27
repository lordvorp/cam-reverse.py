"""Reusable camera microphone source + sinks.

Stable surface for OpenClaw Talk and any other consumer. PPPP details stay in
``cam_pppp`` / the session layer — sinks only see ``PcmChunk``.

See ``docs/superpowers/specs/2026-09-20-cam-mic-source-openclaw-design.md``.
"""

from .types import AudioFormat, PcmChunk
from .source import MicSource
from .sink import MicSink

__all__ = [
    "AudioFormat",
    "PcmChunk",
    "MicSource",
    "MicSink",
]
