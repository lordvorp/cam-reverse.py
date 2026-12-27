"""OpenClaw Talk sink — Gateway ``talk.session.appendAudio`` (skeleton).

Does not implement Gateway WebSocket auth yet. Wire ``start`` / ``on_chunk``
once cam audio is reliable; keep PPPP out of this module.
"""

from __future__ import annotations

import base64
import logging
from typing import Any, Literal, Optional

from ..types import OPENCLAW_PCM16_24K, PcmChunk

logger = logging.getLogger(__name__)

TalkMode = Literal["realtime", "transcription"]


class OpenClawTalkSink:
    """Push Talk-ready PCM into an OpenClaw Gateway session.

    Expected Talk input: PCM16LE mono @ 24 kHz (see plugin-sdk voice docs).
    """

    def __init__(
        self,
        *,
        gateway_url: str,
        token: str | None = None,
        session_key: str = "main",
        mode: TalkMode = "transcription",
        transport: str = "gateway-relay",
    ) -> None:
        self.gateway_url = gateway_url
        self.token = token
        self.session_key = session_key
        self.mode = mode
        self.transport = transport
        self._session_id: Optional[str] = None
        self._client: Any = None  # Gateway WS client — TODO
        self._chunks_sent = 0

    async def start(self) -> None:
        # TODO: connect Gateway WebSocket, authenticate, then:
        #   talk.session.create({
        #     mode: self.mode,
        #     transport: self.transport,
        #     brain: "agent-consult" | "none",
        #     sessionKey: self.session_key,
        #   })
        # Store sessionId from the result.
        logger.warning(
            "OpenClawTalkSink.start() is a stub — not connected to %s "
            "(mode=%s sessionKey=%s)",
            self.gateway_url,
            self.mode,
            self.session_key,
        )
        self._session_id = None

    async def on_chunk(self, chunk: PcmChunk) -> None:
        if chunk.format != OPENCLAW_PCM16_24K:
            raise ValueError(f"OpenClaw Talk sink expects {OPENCLAW_PCM16_24K}, got {chunk.format}")
        b64 = base64.b64encode(chunk.pcm).decode("ascii")
        # TODO:
        # await gateway.request("talk.session.appendAudio", {
        #   "sessionId": self._session_id,
        #   "audioBase64": b64,
        # })
        self._chunks_sent += 1
        if self._chunks_sent == 1 or self._chunks_sent % 50 == 0:
            logger.debug(
                "OpenClawTalkSink would appendAudio #%s (%s bytes pcm, gap=%s) b64_len=%s",
                self._chunks_sent,
                len(chunk.pcm),
                chunk.gap,
                len(b64),
            )

    async def close(self) -> None:
        # TODO: talk.session.close + WS disconnect
        self._session_id = None
        logger.info("OpenClawTalkSink closed after %s chunks", self._chunks_sent)
