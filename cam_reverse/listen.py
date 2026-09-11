"""Camera microphone to speech-to-text and Ollama chat consumer."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from . import settings
from .alaw import alaw_to_pcm16
from .discovery import discover_devices
from .impl import DevSerial
from .logger import logger
from .ollama_chat import OllamaChat
from .session import Handlers, Session, make_session, start_video_stream
from .stt import load_whisper, transcribe_pcm16
from .vad import EnergyVad


async def process_utterance(
    pcm16: bytes,
    *,
    transcribe: Callable[[bytes], str],
    chat: Any,
) -> None:
    """Transcribe one utterance and send non-empty text to the chat client."""
    try:
        text = (await asyncio.to_thread(transcribe, pcm16)).strip()
    except Exception as exc:
        logger.warning(f"Speech transcription failed: {exc}")
        return

    if not text:
        return

    print(f"user: {text}", flush=True)
    try:
        reply = await chat.ask(text)
    except Exception as exc:
        logger.warning(f"Ollama chat failed: {exc}")
        return
    if reply:
        print(f"assistant: {reply}", flush=True)


async def handle_utterance_pcm(
    pcm16: bytes,
    *,
    whisper_model: Any,
    chat: OllamaChat,
) -> None:
    """Process PCM with the concrete Whisper adapter."""
    await process_utterance(
        pcm16,
        transcribe=lambda audio: transcribe_pcm16(whisper_model, audio),
        chat=chat,
    )


async def _process_audio(
    queue: asyncio.Queue[Any],
    *,
    vad: EnergyVad,
    whisper_model: Any,
    chat: OllamaChat,
    transcribe: Callable[[bytes], str] | None = None,
) -> None:
    utterance_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=1)

    async def process_utterances() -> None:
        while True:
            pcm16 = await utterance_queue.get()
            if transcribe is None:
                await handle_utterance_pcm(
                    pcm16,
                    whisper_model=whisper_model,
                    chat=chat,
                )
            else:
                await process_utterance(
                    pcm16,
                    transcribe=transcribe,
                    chat=chat,
                )

    utterance_task = asyncio.create_task(process_utterances())
    try:
        while True:
            payload = await queue.get()
            data = payload.get("data") if isinstance(payload, dict) else payload
            if not data:
                continue
            try:
                utterances = vad.feed(alaw_to_pcm16(data))
            except Exception as exc:
                logger.warning(f"Audio processing failed: {exc}")
                continue
            for pcm16 in utterances:
                try:
                    utterance_queue.put_nowait(pcm16)
                except asyncio.QueueFull:
                    logger.warning("Dropping utterance while speech processing is busy")
    finally:
        utterance_task.cancel()
        with suppress(asyncio.CancelledError):
            await utterance_task


async def run_listen(
    ollama_url: str,
    ollama_model: str,
    whisper_model: str,
    system_prompt: str,
) -> None:
    """Discover cameras and route completed microphone utterances to Ollama."""
    model = load_whisper(whisper_model)
    chat = OllamaChat(ollama_url, ollama_model, system_prompt)
    vad = EnergyVad()
    queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=500)
    sessions: dict[str, Session] = {}
    selected_dev_id: str | None = None

    process_task = asyncio.create_task(
        _process_audio(queue, vad=vad, whisper_model=model, chat=chat)
    )

    def log_process_failure(task: asyncio.Task[None]) -> None:
        try:
            exc = task.exception()
        except asyncio.CancelledError:
            return
        if exc is not None:
            logger.error(f"Audio processor stopped unexpectedly: {exc}")

    process_task.add_done_callback(log_process_failure)

    def on_discover(rinfo: tuple[str, int], dev: DevSerial) -> None:
        nonlocal selected_dev_id
        if selected_dev_id is not None and dev.dev_id != selected_dev_id:
            logger.info(
                f"Ignoring camera {dev.dev_id}; listening to "
                f"{selected_dev_id}"
            )
            return
        if dev.dev_id in sessions:
            return
        selected_dev_id = dev.dev_id

        cam_ip = rinfo[0]
        logger.info(f"Discovered camera {dev.dev_id} at {cam_ip}")

        def on_login(session: Session) -> None:
            start_video_stream(session)
            logger.info(
                f"Camera {session.dev_name} ({cam_ip}) is streaming audio"
            )

        session = make_session(Handlers, dev, rinfo, on_login, 5000)
        sessions[dev.dev_id] = session
        settings.config["cameras"][dev.dev_id] = {
            "rotate": 0,
            "mirror": False,
            "audio": True,
            **settings.config["cameras"].get(dev.dev_id, {}),
        }

        def on_audio(payload: Any) -> None:
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                pass

        def on_disconnect() -> None:
            logger.info(f"Camera {dev.dev_id} ({cam_ip}) disconnected")
            sessions.pop(dev.dev_id, None)

        session.event_emitter.on("audio", on_audio)
        session.event_emitter.on("disconnect", on_disconnect)

    discovery = discover_devices(settings.config.get("discovery_ips", []))
    discovery.on("discover", on_discover)
    logger.info("Listening for camera speech")
    try:
        await asyncio.Event().wait()
    finally:
        process_task.cancel()
        with suppress(asyncio.CancelledError):
            await process_task
