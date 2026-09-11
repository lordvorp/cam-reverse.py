import pytest

from cam_reverse.listen import process_utterance


class FakeSTT:
    def __call__(self, pcm16: bytes) -> str:
        return "ping"


class FakeChat:
    def __init__(self):
        self.seen = []

    async def ask(self, text: str):
        self.seen.append(text)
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
