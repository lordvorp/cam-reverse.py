"""``sd`` subcommand: SD-card clock, recording, listing and download.

Control replies get lost while live video is streaming, so these sessions never
start video. Playback re-uses the live-video data path: the camera streams the
recording as framed JPEG (stream type 0x03), one ``stream_head_t`` per frame.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import struct
import subprocess
import time
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional

from . import settings
from .datatypes import ControlCommands
from .discovery import discover_devices
from .dataview import DV
from .handlers import SdFile, SdFileList, parse_passthrough, parse_sd_file_list
from .impl import (
    SendDatetimeGet,
    SendDatetimeSet,
    SendPlaybackStart,
    SendPlaybackStop,
    SendSdInfoGet,
    SendSdPicFileGet,
    SendSdRecordFileGet,
    SendSdRecordingNow,
)
from .logger import logger
from .session import Handlers, Session, make_session

CAMERA_TZ_OFFSET_S = 8 * 3600
PASSTHROUGH_SAVED_FILE = 5
DEFAULT_FPS = 15
PLAYBACK_SETTLE_S = 2.0


@dataclass
class SdInfo:
    status: int
    total_mb: int
    used_mb: int


def parse_sd_info(payload: bytes) -> SdInfo:
    status, total, used = struct.unpack_from("<III", payload.ljust(12, b"\0"))
    return SdInfo(status, total, used)


def estimate_fps(frame_secs: List[int]) -> int:
    """Frames per whole second, ignoring the partial first and last seconds."""
    counts = Counter(frame_secs)
    full = [counts[s] for s in sorted(counts)[1:-1]]
    return max(full) if full else DEFAULT_FPS


def trim_jpeg(data: bytes) -> Optional[bytes]:
    if not data.startswith(b"\xff\xd8"):
        return None
    end = data.rfind(b"\xff\xd9")
    return data[: end + 2] if end != -1 else None


class SdClient:
    def __init__(self, session: Session):
        self.s = session
        self._waiters: List[tuple] = []
        self.notifications: "asyncio.Queue[bytes]" = asyncio.Queue()
        session.event_emitter.on("control", self._on_control)

    def _on_control(self, cmd_id: int, payload: bytes) -> None:
        if cmd_id == ControlCommands["PassthroughStringPut"]:
            self.notifications.put_nowait(payload)
        for waiter in list(self._waiters):
            want, fut = waiter
            if want == cmd_id and not fut.done():
                fut.set_result(payload)
                self._waiters.remove(waiter)

    async def request(self, pkt: DV, ack: str, timeout: float = 5.0) -> bytes:
        fut = asyncio.get_running_loop().create_future()
        waiter = (ControlCommands[ack], fut)
        self._waiters.append(waiter)
        self.s.send(pkt)
        try:
            return await asyncio.wait_for(fut, timeout)
        finally:
            if waiter in self._waiters:
                self._waiters.remove(waiter)

    async def info(self) -> SdInfo:
        return parse_sd_info(await self.request(SendSdInfoGet(self.s), "SdInfoGetAck"))

    async def get_time(self) -> int:
        return struct.unpack_from("<I", await self.request(SendDatetimeGet(self.s), "DatetimeGetAck"))[0]

    async def set_time(self, now: Optional[int] = None) -> int:
        await self.request(SendDatetimeSet(self.s, int(now if now is not None else time.time())), "DatetimeSetAck")
        return await self.get_time()

    async def record_now(self, timeout: float = 60.0) -> str:
        await self.request(SendSdRecordingNow(self.s), "SdRecordingNowAck")
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            note = parse_passthrough(await asyncio.wait_for(self.notifications.get(), max(0.1, remaining)))
            if note.kind == PASSTHROUGH_SAVED_FILE:
                return note.value.rstrip(b"\0").decode("latin-1")

    async def list_files(self, pictures: bool = False, page_size: int = 20) -> List[SdFile]:
        send, ack = (SendSdPicFileGet, "SdPicFileGetAck") if pictures else (SendSdRecordFileGet, "SdRecordFileGetAck")
        files: List[SdFile] = []
        page = 0
        while True:
            raw = await self.request(send(self.s, page, page_size), ack)
            listing: SdFileList = parse_sd_file_list(raw.decode("latin-1"))
            files.extend(listing.files)
            page += 1
            if page >= listing.page_count or not listing.files:
                return files

    async def download(self, name: str, idle_s: float = 3.0, max_s: float = 600.0) -> "Recording":
        frames: Dict[int, bytes] = {}
        secs: Dict[int, int] = {}
        last_data = [0.0]
        loop = asyncio.get_running_loop()

        def keep(frame_no: int, sec: int, data: bytes) -> None:
            jpeg = trim_jpeg(data)
            if jpeg is not None and frame_no >= 0 and len(jpeg) > len(frames.get(frame_no, b"")):
                frames[frame_no] = jpeg
                secs[frame_no] = sec

        def on_frame() -> None:
            last_data[0] = loop.time()
            keep(self.s.cur_frame_no, self.s.cur_frame_sec, b"".join(self.s.cur_image))

        self.s.event_emitter.on("frame", on_frame)
        self.s.cur_image = []
        self.s.cur_frame_no = -1
        try:
            await self.request(SendPlaybackStart(self.s, name), "PlaybackStartAck")
            started = last_data[0] = loop.time()
            while loop.time() - last_data[0] < idle_s and loop.time() - started < max_s:
                await asyncio.sleep(0.25)
            # the final frame is never followed by another frame header
            keep(self.s.cur_frame_no, self.s.cur_frame_sec, b"".join(self.s.cur_image))
        finally:
            self.s.event_emitter.off("frame", on_frame)
            # PlaybackStop is never ACKed; a PlaybackStart sent straight after it
            # gets cut off after the first frame.
            self.s.send(SendPlaybackStop(self.s))
            await asyncio.sleep(PLAYBACK_SETTLE_S)
        order = sorted(frames)
        return Recording(name, [frames[n] for n in order], estimate_fps([secs[n] for n in order]))


@dataclass
class Recording:
    name: str
    frames: List[bytes]
    fps: int

    def write(self, out: str) -> str:
        mjpeg = b"".join(self.frames)
        if out.endswith((".mjpeg", ".mjpg")) or shutil.which("ffmpeg") is None:
            if not out.endswith((".mjpeg", ".mjpg")):
                out += ".mjpeg"
                logger.warning("ffmpeg not found; writing raw MJPEG instead")
            with open(out, "wb") as fh:
                fh.write(mjpeg)
            return out
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "mjpeg", "-framerate", str(self.fps), "-i", "-",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", out],
            input=mjpeg,
            check=True,
        )
        return out


async def connect(discovery_ips: List[str], dev_id: Optional[str], timeout: float = 60.0) -> Session:
    loop = asyncio.get_running_loop()
    logged_in: "asyncio.Future[Session]" = loop.create_future()
    dev_ev = discover_devices(discovery_ips)

    def on_discover(rinfo, dev) -> None:
        if logged_in.done() or (dev_id and dev.dev_id != dev_id):
            return
        logger.info(f"Discovered camera {dev.dev_id} at {rinfo[0]}")
        settings.config["cameras"].setdefault(dev.dev_id, {"fix_packet_loss": False})
        session = make_session(Handlers, dev, rinfo, lambda s: logged_in.done() or logged_in.set_result(s), 15000)
        session.event_emitter.on("disconnect", lambda: logged_in.done() or logged_in.set_exception(
            ConnectionError(f"camera {dev.dev_id} disconnected")))

    dev_ev.on("discover", on_discover)
    try:
        return await asyncio.wait_for(logged_in, timeout)
    finally:
        dev_ev.emit("close")


def _fmt_camera_time(cam_now: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(cam_now)) + " (camera local, UTC+8)"


async def run_sd(action: str, dev_id: Optional[str], names: List[str], download_all: bool,
                 out: Optional[str], pictures: bool, set_time: bool) -> None:
    session = await connect(settings.config["discovery_ips"], dev_id)
    sd = SdClient(session)
    try:
        if action == "info":
            info = await sd.info()
            print(f"SD status {info.status}, {info.used_mb} MB used of {info.total_mb} MB")
            print(f"Camera clock: {_fmt_camera_time(await sd.get_time())}")

        elif action == "settime":
            print(f"Camera clock: {_fmt_camera_time(await sd.set_time())}")

        elif action == "record":
            if set_time:
                await sd.set_time()
            print(f"Recording... saved {await sd.record_now()}")

        elif action == "list":
            files = await sd.list_files(pictures=pictures)
            for f in files:
                print(f"{f.size:>10}  {f.name}")
            print(f"{len(files)} file(s)")

        elif action == "download":
            if download_all:
                names = [f.name for f in await sd.list_files()]
            if not names:
                raise SystemExit("nothing to download: pass --name or --all")
            for name in names:
                rec = await sd.download(name)
                if not rec.frames:
                    logger.warning(f"{name}: no frames received")
                    continue
                if out and len(names) == 1:
                    target = out
                else:
                    os.makedirs(out or ".", exist_ok=True)
                    target = os.path.join(out or ".", name.rsplit(".", 1)[0] + ".mp4")
                written = rec.write(target)
                print(f"{name}: {len(rec.frames)} frames @ {rec.fps} fps -> {written}")
    finally:
        session.close()
