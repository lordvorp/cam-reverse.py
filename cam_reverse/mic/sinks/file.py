"""Debug sink: append raw PCM bytes to a file (ffplay-friendly)."""

from __future__ import annotations

from pathlib import Path

from ..types import PcmChunk


class FileMicSink:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._fh = None

    async def start(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self._path.open("ab")

    async def on_chunk(self, chunk: PcmChunk) -> None:
        if self._fh is None:
            return
        self._fh.write(chunk.pcm)
        self._fh.flush()

    async def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None
