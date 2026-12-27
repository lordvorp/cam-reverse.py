"""Sidecar: cam MicSource → MicSink(s). Skeleton — discovery not fully wired.

Intended eventual CLI::

  python -m cam_reverse.mic.bridge \\
    --gateway-url ws://127.0.0.1:18789 \\
    --sink file:/tmp/cam.pcm \\
    --sink openclaw

While audio reliability is still debugged via ``http_server``, use the file sink
to prove conversion; enable OpenClaw when Gateway auth is filled in.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from .sinks.file import FileMicSink
from .sinks.openclaw_talk import OpenClawTalkSink
from .types import PcmChunk

logger = logging.getLogger(__name__)


async def fanout(source, sinks) -> None:
    await source.start()
    for s in sinks:
        await s.start()
    try:
        while True:
            chunk: PcmChunk = await source.recv()
            for s in sinks:
                await s.on_chunk(chunk)
    finally:
        await source.stop()
        for s in sinks:
            await s.close()


async def main_async(args: argparse.Namespace) -> None:
    sinks = []
    if args.file_out:
        sinks.append(FileMicSink(args.file_out))
    if args.openclaw:
        sinks.append(
            OpenClawTalkSink(
                gateway_url=args.gateway_url,
                token=args.gateway_token,
                session_key=args.session_key,
                mode=args.talk_mode,
            )
        )
    if not sinks:
        raise SystemExit("specify --file-out and/or --openclaw")

    # TODO: discover + make_session + CamPpppMicSource(session), then:
    #   await fanout(source, sinks)
    logger.warning(
        "bridge skeleton: not attached to a camera session yet "
        "(%s sink(s) configured). Continue debugging audio via http_server.",
        len(sinks),
    )
    await asyncio.sleep(0)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Camera mic → sinks (OpenClaw / file)")
    p.add_argument("--file-out", help="Append raw pcm16le@24k to this path")
    p.add_argument("--openclaw", action="store_true", help="Enable OpenClaw Talk sink (stub)")
    p.add_argument("--gateway-url", default="ws://127.0.0.1:18789")
    p.add_argument("--gateway-token", default=None)
    p.add_argument("--session-key", default="main")
    p.add_argument("--talk-mode", choices=("transcription", "realtime"), default="transcription")
    p.add_argument("--log-level", default="info")
    args = p.parse_args(argv)
    logging.basicConfig(level=args.log_level.upper())
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
