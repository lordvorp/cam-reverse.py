"""Capability probes: send known control opcodes and record ACK payloads.

Used by the http_server UI to poke IR / light / SD / audio / opr-policy without
needing a YsxLite capture first. Results land in ``probe_log`` and the session
logger.
"""
from __future__ import annotations

from collections import deque
from typing import Callable, Deque, Dict, List, Optional

from .datatypes import ControlCommands, ControlCommandsByValue
from .impl import (
    SendDevStatus,
    SendIRToggle,
    SendLightFill,
    SendOprPolicyGet,
    SendSdInfoGet,
    SendSdRecPolicyGet,
    SendSdRecordSchGet,
    SendStartAudio,
    SendStopAudio,
    SendVideoParamGet,
)
from .logger import logger

# name -> (builder, expected ack cmd id or None)
PROBE_BUILDERS: Dict[str, Callable] = {
    "ir": SendIRToggle,
    "light": SendLightFill,
    "sd_info": SendSdInfoGet,
    "sd_recpolicy": SendSdRecPolicyGet,
    "sd_recordsch": SendSdRecordSchGet,
    "opr_policy": SendOprPolicyGet,
    "start_audio": SendStartAudio,
    "stop_audio": SendStopAudio,
    "video_param": SendVideoParamGet,
    "dev_status": SendDevStatus,
}

PROBE_ACK_NAMES = {
    ControlCommands["IRToggleAck"]: "ir",
    ControlCommands["LightFillAck"]: "light",
    ControlCommands["SdInfoGetAck"]: "sd_info",
    ControlCommands["SdRecPolicyGetAck"]: "sd_recpolicy",
    ControlCommands["SdRecordSchGetAck"]: "sd_recordsch",
    ControlCommands["OprPolicyGetAck"]: "opr_policy",
    ControlCommands["StartAudioAck"]: "start_audio",
    ControlCommands["StopAudioAck"]: "stop_audio",
    ControlCommands["VideoParamGetAck"]: "video_param",
}

# Recent probe ACK summaries for the web UI (newest last).
probe_log: Deque[dict] = deque(maxlen=100)


def record_probe_ack(dev_id: str, cmd_id: int, payload_hex: str, note: str = "") -> None:
    name = PROBE_ACK_NAMES.get(cmd_id) or ControlCommandsByValue.get(cmd_id) or f"0x{cmd_id:04x}"
    entry = {
        "dev_id": dev_id,
        "cmd": name,
        "cmd_id": cmd_id,
        "payload_hex": payload_hex,
        "note": note,
    }
    probe_log.append(entry)
    logger.info(
        f"Probe ACK {dev_id} {name} (0x{cmd_id:04x}) "
        f"payload[{len(payload_hex)//2}B]={payload_hex[:96]}{'…' if len(payload_hex) > 96 else ''}"
        + (f" {note}" if note else "")
    )


def send_probes(session, names: Optional[List[str]] = None) -> List[str]:
    """Send one or more probe commands. Returns the list actually sent."""
    import time

    if names is None:
        names = list(PROBE_BUILDERS.keys())
    sent: List[str] = []
    for i, name in enumerate(names):
        builder = PROBE_BUILDERS.get(name)
        if builder is None:
            logger.warning(f"Unknown probe '{name}'")
            continue
        if i:
            # These cams fall over if control cmds are blasted back-to-back.
            time.sleep(0.35)
        pkt = builder(session)
        session.send(pkt)
        sent.append(name)
        logger.info(f"Probe SEND {session.dev_name} {name}")
    return sent
