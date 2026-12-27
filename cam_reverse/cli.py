"""Command-line entry point. Port of ``cmd/bin.ts`` (yargs -> argparse)."""
from __future__ import annotations

import argparse
import asyncio
import sys

from . import settings
from .capture_single import capture_single
from .http_server import serve_http
from .logger import build_logger, logger
from .version import startup_line
from .pair import pair
from .audio_only import main as audio_main
from .listen import run_listen
from .sd import run_sd


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cam-reverse.py")
    sub = parser.add_subparsers(dest="command", required=True)

    p_http = sub.add_parser("http_server", help="start http server")
    p_http.add_argument("--color", action="store_true", default=None, help="Use color in logs")
    p_http.add_argument("--config_file", help="Specify config file")
    p_http.add_argument("--log_level", help="Set log level")
    p_http.add_argument("--discovery_ip", help="Camera discovery IP address")
    p_http.add_argument("--port", type=int, help="HTTP Port to listen on")
    p_http.add_argument("--audio", action="store_true", default=None)

    p_pair = sub.add_parser("pair", help="configure a camera")
    p_pair.add_argument("--log_level", default="info", help="Set log level")
    p_pair.add_argument("--discovery_ip", help="Camera discovery IP address")
    p_pair.add_argument("--ssid", required=True, help="Wifi network for the camera to connect to")
    p_pair.add_argument("--password", required=True, help="Wifi network password")

    p_frame = sub.add_parser("frame", help="capture a single frame from the first discovered camera")
    p_frame.add_argument("--log_level", default="info", help="Set log level")
    p_frame.add_argument("--discovery_ip", default="192.168.1.255", help="Camera discovery IP address")
    p_frame.add_argument("--out", required=True, help="Path for output file")

    p_audio = sub.add_parser("audio", help="start audio-only processor")
    p_audio.add_argument("--out-dir", help="directory to write raw audio chunks")
    p_audio.add_argument("--log-level", default="info")
    p_audio.add_argument("--discovery_ip", help="Camera discovery IP address")

    p_sd = sub.add_parser("sd", help="SD card: clock, record, list, download")
    p_sd.add_argument("action", choices=["info", "settime", "record", "list", "download"])
    p_sd.add_argument("--config_file")
    p_sd.add_argument("--discovery_ip", help="Camera discovery IP address")
    p_sd.add_argument("--dev_id", help="Only talk to this camera")
    p_sd.add_argument("--log_level", "--log-level", dest="log_level", default="info")
    p_sd.add_argument("--name", action="append", default=[], help="Recording to download (repeatable)")
    p_sd.add_argument("--all", action="store_true", help="Download every recording")
    p_sd.add_argument("--out", help="Output file (one recording) or directory")
    p_sd.add_argument("--pictures", action="store_true", help="List pictures instead of recordings")
    p_sd.add_argument(
        "--no-set-time",
        dest="set_time",
        action="store_false",
        help="Do not set the camera clock before recording (it resets to 1970 on power-up)",
    )

    p_listen = sub.add_parser("listen", help="camera mic → STT → Ollama chat")
    p_listen.add_argument("--config_file")
    p_listen.add_argument("--discovery_ip")
    p_listen.add_argument("--log_level", "--log-level", dest="log_level")
    p_listen.add_argument("--ollama-url", default="http://cypher:11434")
    p_listen.add_argument("--ollama-model", default="qwen3:4b")
    p_listen.add_argument("--whisper-model", default="tiny")
    p_listen.add_argument(
        "--system-prompt",
        default="You are a concise helpful assistant.",
    )

    return parser


def main(argv=None) -> None:
    args = _build_parser().parse_args(argv)

    if args.command == "http_server":
        if args.config_file is not None:
            settings.load_config(args.config_file)
        if args.port:
            settings.config["http_server"]["port"] = args.port
        if args.color is not None:
            settings.config["logging"]["use_color"] = args.color
        if args.log_level is not None:
            settings.config["logging"]["level"] = args.log_level
        if args.discovery_ip is not None:
            settings.config["discovery_ips"] = [args.discovery_ip]

        build_logger(settings.config["logging"]["level"], settings.config["logging"].get("use_color"))
        logger.info(startup_line())
        try:
            asyncio.run(serve_http(settings.config["http_server"]["port"]))
        except KeyboardInterrupt:
            pass

    elif args.command == "pair":
        build_logger(args.log_level, None)
        logger.info(startup_line())
        if args.discovery_ip is not None:
            settings.config["discovery_ips"] = [args.discovery_ip]
        try:
            asyncio.run(pair(args.ssid, args.password))
        except KeyboardInterrupt:
            pass

    elif args.command == "frame":
        build_logger(args.log_level, None)
        logger.info(startup_line())
        try:
            asyncio.run(capture_single(args.discovery_ip, args.out))
        except KeyboardInterrupt:
            pass

    elif args.command == "audio":
        if args.discovery_ip is not None:
            settings.config["discovery_ips"] = [args.discovery_ip]
        build_logger(args.log_level, None)
        logger.info(startup_line())
        try:
            asyncio.run(audio_main(out_dir=args.out_dir))
        except KeyboardInterrupt:
            pass

    elif args.command == "sd":
        if args.config_file is not None:
            settings.load_config(args.config_file)
        if args.discovery_ip is not None:
            settings.config["discovery_ips"] = [args.discovery_ip]
        build_logger(args.log_level, None)
        logger.info(startup_line())
        try:
            asyncio.run(
                run_sd(args.action, args.dev_id, args.name, args.all, args.out, args.pictures, args.set_time)
            )
        except KeyboardInterrupt:
            pass

    elif args.command == "listen":
        if args.config_file is not None:
            settings.load_config(args.config_file)
        if args.discovery_ip is not None:
            settings.config["discovery_ips"] = [args.discovery_ip]
        if args.log_level is not None:
            settings.config["logging"]["level"] = args.log_level

        build_logger(
            settings.config["logging"]["level"],
            settings.config["logging"].get("use_color"),
        )
        logger.info(startup_line())
        try:
            asyncio.run(
                run_listen(
                    args.ollama_url,
                    args.ollama_model,
                    args.whisper_model,
                    args.system_prompt,
                )
            )
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main(sys.argv[1:])
