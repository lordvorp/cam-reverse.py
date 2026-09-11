from __future__ import annotations

from aiohttp import web
import pytest

from cam_reverse.ollama_chat import OllamaChat


@pytest.fixture
async def fake_ollama(unused_tcp_port):
    async def chat(request):
        body = await request.json()
        assert body["model"] == "qwen3:4b"
        assert body["messages"][0]["role"] == "system"
        assert body["messages"][-1] == {"role": "user", "content": "hello"}
        return web.json_response(
            {"message": {"role": "assistant", "content": "hi there"}}
        )

    app = web.Application()
    app.router.add_post("/api/chat", chat)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", unused_tcp_port)
    await site.start()
    try:
        yield f"http://127.0.0.1:{unused_tcp_port}/"
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_ask_returns_assistant_text(fake_ollama):
    chat = OllamaChat(fake_ollama, "qwen3:4b", "You are helpful.")
    reply = await chat.ask("hello")
    assert reply == "hi there"


@pytest.mark.asyncio
async def test_ask_sends_prior_turns(unused_tcp_port):
    requests = []

    async def chat_handler(request):
        body = await request.json()
        requests.append(body["messages"])
        reply = "first reply" if len(requests) == 1 else "second reply"
        return web.json_response(
            {"message": {"role": "assistant", "content": reply}}
        )

    app = web.Application()
    app.router.add_post("/api/chat", chat_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", unused_tcp_port)
    await site.start()
    try:
        chat = OllamaChat(
            f"http://127.0.0.1:{unused_tcp_port}/",
            "qwen3:4b",
            "You are helpful.",
        )
        assert await chat.ask("first question") == "first reply"
        assert await chat.ask("second question") == "second reply"
    finally:
        await runner.cleanup()

    assert requests[1] == [
        {"role": "system", "content": "You are helpful."},
        {"role": "user", "content": "first question"},
        {"role": "assistant", "content": "first reply"},
        {"role": "user", "content": "second question"},
    ]


@pytest.mark.asyncio
async def test_empty_input_skips(fake_ollama):
    chat = OllamaChat(fake_ollama, "qwen3:4b", "sys")
    assert await chat.ask("   ") is None


@pytest.mark.asyncio
async def test_http_error_returns_none(unused_tcp_port):
    async def boom(request):
        return web.Response(status=500, text="nope")

    app = web.Application()
    app.router.add_post("/api/chat", boom)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", unused_tcp_port)
    await site.start()
    try:
        chat = OllamaChat(
            f"http://127.0.0.1:{unused_tcp_port}/", "qwen3:4b", "sys"
        )
        assert await chat.ask("hello") is None
    finally:
        await runner.cleanup()
