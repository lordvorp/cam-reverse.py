"""Audio-only controller: subscribe to camera audio events and feed a
processing loop for inference or TTS.

Usage: run this module as a script. It discovers cameras on the network,
creates sessions (like the HTTP server does) and starts the stream; each
`audio` event is queued and handled by `process_audio_chunk` which you can
adapt to call your ASR/TT S/inference pipeline.
"""
from __future__ import annotations

import asyncio
import itertools
import os
from pathlib import Path
from typing import Dict

from .discovery import discover_devices
from .logger import build_logger, logger
from .session import Handlers, make_session, start_video_stream
from .impl import DevSerial
from . import settings


SESSIONS: Dict[str, object] = {}


async def process_audio_loop(q: asyncio.Queue, out_dir: Path | None = None) -> None:
    """Consume raw audio payloads from the queue and hand them to the
    inference/TT S pipeline. By default this writes raw chunks to files
    in `out_dir` so you can inspect them and adapt processing.
    """
    counter = itertools.count(1)
    out_dir and out_dir.mkdir(parents=True, exist_ok=True)
    while True:
        payload = await q.get()
        data = payload.get("data") if isinstance(payload, dict) else payload
        if data is None:
            continue
        idx = next(counter)
        if out_dir is not None:
            path = out_dir / f"audio_chunk_{idx:06d}.raw"
            try:
                path.write_bytes(data)
            except Exception as exc:
                logger.error(f"Failed to write audio chunk: {exc}")
        # TODO: replace the following line with your inference call.
        logger.info(f"Processed audio chunk {idx} ({len(data)} bytes)")


def attach_audio_handler(s, q: asyncio.Queue) -> None:
    def on_audio(payload) -> None:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass

    s.event_emitter.on("audio", on_audio)


def _on_discover(rinfo, dev: DevSerial, q: asyncio.Queue, out_dir: Path | None) -> None:
    if dev.dev_id in SESSIONS:
        logger.info(f"Camera {dev.dev_id} at {rinfo[0]} already discovered, ignoring")
        return

    cam_ip = rinfo[0]
    logger.info(f"Discovered camera {dev.dev_id} at {cam_ip}")

    def on_login(s) -> None:
        # start the stream; many cameras enable both audio+video here but
        # we only attach an audio handler below and ignore frames.
        start_video_stream(s)
        attach_audio_handler(s, q)
        logger.info(f"Camera {s.dev_name} ({cam_ip}) is now streaming audio")

    s = make_session(Handlers, dev, rinfo, on_login, 5000)
    SESSIONS[dev.dev_id] = s
    # persist a runtime default if missing
    settings.config["cameras"][dev.dev_id] = {
        "rotate": 0,
        "mirror": False,
        "audio": True,
        **settings.config["cameras"].get(dev.dev_id, {}),
    }


async def main(port: int = 0, out_dir: str | None = None) -> None:
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    out_path = Path(out_dir) if out_dir else None
    task = asyncio.create_task(process_audio_loop(q, out_path))

    dev_ev = discover_devices(settings.config.get("discovery_ips", []))
    # discovery emits (rinfo, dev) pairs
    dev_ev.on("discover", lambda rinfo, dev: _on_discover(rinfo, dev, q, out_path))

    logger.info("Listening for cameras and routing audio to processor")
    await asyncio.Event().wait()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(prog="cam-reverse-audio")
    parser.add_argument("--out-dir", help="directory to write raw audio chunks")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args()
    if args.log_level:
        build_logger(args.log_level, None)
    try:
        asyncio.run(main(out_dir=args.out_dir))
    except KeyboardInterrupt:
        pass
