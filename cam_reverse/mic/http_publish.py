"""PCM SSE publisher helpers for any-tool mic consumers (skeleton).

Wire format (design doc):

  event: format
  data: {"encoding":"pcm16","sampleRateHz":24000,"channels":1}

  event: chunk
  data: {"gap":false,"pcmBase64":"..."}
"""

from __future__ import annotations

import base64
import json

from .types import AudioFormat, PcmChunk


def format_event(fmt: AudioFormat) -> bytes:
    payload = {
        "encoding": fmt.encoding,
        "sampleRateHz": fmt.sample_rate_hz,
        "channels": fmt.channels,
    }
    return f"event: format\ndata: {json.dumps(payload)}\n\n".encode()


def chunk_event(chunk: PcmChunk) -> bytes:
    payload = {
        "gap": chunk.gap,
        "pcmBase64": base64.b64encode(chunk.pcm).decode("ascii"),
    }
    if chunk.t_mono_ms is not None:
        payload["tMonoMs"] = chunk.t_mono_ms
    return f"event: chunk\ndata: {json.dumps(payload)}\n\n".encode()
