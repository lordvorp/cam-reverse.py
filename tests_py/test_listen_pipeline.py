import asyncio

import pytest

from cam_reverse.alaw import ALAW_TABLE
from cam_reverse.listen import _process_audio, process_utterance
from cam_reverse.vad import EnergyVad


class FakeSTT:
    def __call__(self, pcm16: bytes) -> str:
        return "ping"


class FakeChat:
    def __init__(self):
        self.seen = []
        self.called = asyncio.Event()

    async def ask(self, text: str):
        self.seen.append(text)
        self.called.set()
        return "pong"


@pytest.mark.asyncio
async def test_process_utterance_prints_and_chats(capsys):
    chat = FakeChat()
    await process_utterance(b"\x00\x10" * 1000, transcribe=FakeSTT(), chat=chat)
    out = capsys.readouterr().out
    assert "user: ping" in out
    assert "assistant: pong" in out
    assert chat.seen == ["ping"]


@pytest.mark.asyncio
async def test_empty_transcript_skips_chat(capsys):
    chat = FakeChat()
    await process_utterance(
        b"\x00\x00" * 100,
        transcribe=lambda pcm: "  ",
        chat=chat,
    )
    assert chat.seen == []
    assert "user:" not in capsys.readouterr().out


@pytest.mark.asyncio
async def test_alaw_tone_and_silence_produce_one_chat_turn(capsys):
    chat = FakeChat()
    vad = EnergyVad(
        start_rms=500,
        hangover_ms=200,
        min_ms=100,
        start_chunks=2,
    )
    queue = asyncio.Queue()
    loud = max(range(256), key=lambda i: abs(ALAW_TABLE[i]))
    quiet = min(range(256), key=lambda i: abs(ALAW_TABLE[i]))
    task = asyncio.create_task(
        _process_audio(
            queue,
            vad=vad,
            whisper_model=None,
            chat=chat,
            transcribe=lambda pcm: "ping",
        )
    )
    try:
        for sample in (loud, loud, quiet, quiet):
            await queue.put(bytes([sample]) * 800)
        await asyncio.wait_for(chat.called.wait(), timeout=1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    out = capsys.readouterr().out
    assert out.count("user: ping") == 1
    assert out.count("assistant: pong") == 1
    assert chat.seen == ["ping"]
