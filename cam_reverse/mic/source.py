from __future__ import annotations

from typing import Protocol, runtime_checkable

from .types import AudioFormat, PcmChunk


@runtime_checkable
class MicSource(Protocol):
    """Async microphone producer. No PPPP / OpenClaw types in the contract."""

    @property
    def format(self) -> AudioFormat:
        """Format of chunks emitted by this source."""

    async def start(self) -> None:
        ...

    async def stop(self) -> None:
        ...

    async def recv(self) -> PcmChunk:
        """Block until the next chunk (or raise if stopped)."""
        ...
