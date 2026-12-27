"""MicSource backed by an existing PPPP session ``audio`` events.

Skeleton: attach to a live ``Session`` after login. Discovery / ``make_session``
remain the caller's job (same as ``audio_only.py``).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from .convert import convert_chunk
from .types import AudioFormat, OPENCLAW_PCM16_24K, PcmChunk


class CamPpppMicSource:
    """Queue-backed mic source; sync session callbacks enqueue on the asyncio loop."""

    def __init__(
        self,
        session: Any,
        *,
        target_format: AudioFormat = OPENCLAW_PCM16_24K,
        queue_size: int = 500,
    ) -> None:
        self._session = session
        self._target = target_format
        self._q: asyncio.Queue[Optional[PcmChunk]] = asyncio.Queue(maxsize=queue_size)
        self._started = False
        self._drops = 0

    @property
    def format(self) -> AudioFormat:
        return self._target

    @property
    def drops(self) -> int:
        return self._drops

    def _on_audio(self, payload: dict) -> None:
        # Session datagram callbacks run on the asyncio loop (same as http_server).
        data = payload.get("data") if isinstance(payload, dict) else None
        if not data:
            return
        gap = bool(payload.get("gap")) if isinstance(payload, dict) else False
        chunk = convert_chunk(data, gap=gap, target=self._target, t_mono_ms=int(time.monotonic() * 1000))
        try:
            self._q.put_nowait(chunk)
        except asyncio.QueueFull:
            self._drops += 1

    async def start(self) -> None:
        if self._started:
            return
        self._session.event_emitter.on("audio", self._on_audio)
        self._started = True

    async def stop(self) -> None:
        if not self._started:
            return
        # EventEmitter has no off() in this port — leave handler; poison queue.
        try:
            self._q.put_nowait(None)
        except asyncio.QueueFull:
            pass
        self._started = False

    async def recv(self) -> PcmChunk:
        item = await self._q.get()
        if item is None:
            raise asyncio.CancelledError("mic source stopped")
        return item
