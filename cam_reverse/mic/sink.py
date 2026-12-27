from __future__ import annotations

from typing import Protocol, runtime_checkable

from .types import PcmChunk


@runtime_checkable
class MicSink(Protocol):
    """Consumer of mic chunks (OpenClaw Talk, file dump, …)."""

    async def start(self) -> None:
        ...

    async def on_chunk(self, chunk: PcmChunk) -> None:
        ...

    async def close(self) -> None:
        ...
