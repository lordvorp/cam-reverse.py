from __future__ import annotations

import math
import struct


class EnergyVad:
    def __init__(
        self,
        *,
        sample_rate: int = 8000,
        start_rms: float = 500.0,
        hangover_ms: int = 800,
        min_ms: int = 300,
        max_ms: int = 15000,
        start_chunks: int = 2,
    ) -> None:
        self.sample_rate = sample_rate
        self.start_rms = start_rms
        self.hangover_ms = hangover_ms
        self.min_ms = min_ms
        self.max_ms = max_ms
        self.start_chunks = start_chunks

        self._in_speech = False
        self._above_count = 0
        self._pre_buffer = bytearray()
        self._buffer = bytearray()
        self._silence_ms = 0.0

    def _rms(self, pcm16: bytes) -> float:
        n = len(pcm16) // 2
        if n == 0:
            return 0.0
        samples = struct.unpack(f"<{n}h", pcm16)
        mean_sq = sum(s * s for s in samples) / n
        return math.sqrt(mean_sq)

    def _chunk_ms(self, pcm16: bytes) -> float:
        return (len(pcm16) // 2) / self.sample_rate * 1000

    def _buffer_ms(self) -> float:
        return (len(self._buffer) // 2) / self.sample_rate * 1000

    def _reset(self) -> None:
        self._in_speech = False
        self._above_count = 0
        self._pre_buffer.clear()
        self._buffer.clear()
        self._silence_ms = 0.0

    def _finalize(self) -> bytes | None:
        if self._buffer_ms() >= self.min_ms:
            result = bytes(self._buffer)
        else:
            result = None
        self._reset()
        return result

    def feed(self, pcm16: bytes) -> list[bytes]:
        if not pcm16:
            return []

        results: list[bytes] = []
        rms = self._rms(pcm16)
        chunk_ms = self._chunk_ms(pcm16)
        is_speech = rms >= self.start_rms

        if not self._in_speech:
            if is_speech:
                self._pre_buffer.extend(pcm16)
                self._above_count += 1
                if self._above_count >= self.start_chunks:
                    self._in_speech = True
                    self._buffer = bytearray(self._pre_buffer)
                    self._pre_buffer.clear()
                    self._silence_ms = 0.0
                    if self._buffer_ms() >= self.max_ms:
                        results.append(bytes(self._buffer))
                        self._reset()
            else:
                self._above_count = 0
                self._pre_buffer.clear()
        else:
            self._buffer.extend(pcm16)
            if is_speech:
                self._silence_ms = 0.0
            else:
                self._silence_ms += chunk_ms
                if self._silence_ms >= self.hangover_ms:
                    utterance = self._finalize()
                    if utterance is not None:
                        results.append(utterance)

            if self._in_speech and self._buffer_ms() >= self.max_ms:
                results.append(bytes(self._buffer))
                self._reset()

        return results
