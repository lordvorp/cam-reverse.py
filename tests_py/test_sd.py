"""SD-card codecs. Fixtures captured from TBAT221592FHNZL (fw 61.1.2.13)."""
from types import SimpleNamespace

from cam_reverse.crypto import xq_bytes_dec
from cam_reverse.dataview import DV
from cam_reverse.handlers import parse_passthrough, parse_sd_file_list
from cam_reverse.impl import (
    SendDatetimeSet,
    SendPlaybackStart,
    SendSdRecordFileGet,
    SendSdRecordingNow,
)
from cam_reverse.sd import estimate_fps, parse_sd_info, trim_jpeg

RECORD_LIST = (
    "var record_name0=new Array();\r\n"
    "var record_size0=new Array();\r\n"
    "var record_num0=1;\r\n"
    "var PageIndex=0;\r\n"
    "var PageSize=1;\r\n"
    "var RecordCount=1;\r\n"
    "var PageCount=1;\r\n"
    "record_name0[0]=0_057544_3_1_0.avi;\r\n"
    "record_size0[0]=634444;\r\n"
)

EMPTY_LIST = (
    "var record_name0=new Array();\r\n"
    "var record_size0=new Array();\r\n"
    "var record_num0=0;\r\n"
    "var PageIndex=0;\r\n"
    "var PageSize=0;\r\n"
    "var RecordCount=0;\r\n"
    "var PageCount=0;\r\n"
)


def _sess(cmd_id=0, ticket=(1, 2, 3, 4)):
    return SimpleNamespace(outgoing_command_id=cmd_id, ticket=list(ticket))


def _decoded_payload(pkt) -> bytes:
    raw = bytearray(pkt.to_bytes())
    payload_len = int.from_bytes(raw[12:14], "little")
    body = bytearray(raw[20 : 20 + payload_len - 4])
    xq_bytes_dec(DV(body), len(body), 4)
    return bytes(body)


def test_parses_record_list():
    got = parse_sd_file_list(RECORD_LIST)
    assert [(f.name, f.size) for f in got.files] == [("0_057544_3_1_0.avi", 634444)]
    assert (got.page_index, got.page_count, got.record_count) == (0, 1, 1)


def test_parses_empty_list():
    got = parse_sd_file_list(EMPTY_LIST)
    assert got.files == [] and got.page_count == 0


def test_parses_sd_info():
    got = parse_sd_info(bytes.fromhex("0400000090f300000100000000000000"))
    assert (got.status, got.total_mb, got.used_mb) == (4, 62352, 1)


def test_parses_saved_file_notification():
    # tail of the 156-byte payload was truncated in the capture; it is zero-padded
    head = bytes.fromhex(
        "98000000010a50709000ffff00000000" "01000000050000000a000000" + b"057544.avi".hex()
    )
    got = parse_passthrough(head.ljust(156, b"\0"))
    assert (got.kind, got.value) == (5, b"057544.avi")


def test_parses_progress_notification():
    head = bytes.fromhex("98000000010a50709000ffff00000000" "010000000300000004000000" "02000000")
    got = parse_passthrough(head.ljust(156, b"\0"))
    assert (got.kind, got.value) == (3, b"\x02\x00\x00\x00")


def test_estimates_fps_from_frame_seconds():
    # stream_head_t.sectime of the 35 frames in 0_057544_3_1_0.avi
    secs = [0x6B26A9C8] * 15 + [0x6B26A9C9] * 15 + [0x6B26A9CA] * 5
    assert estimate_fps(secs) == 15
    assert estimate_fps([1, 1, 2]) == 15


def test_trims_jpeg():
    assert trim_jpeg(b"\xff\xd8abc\xff\xd9\x00\x00") == b"\xff\xd8abc\xff\xd9"
    assert trim_jpeg(b"\xff\xd8truncated") is None
    assert trim_jpeg(b"garbage") is None


def test_builds_recording_now():
    assert SendSdRecordingNow(_sess()).to_bytes().hex() == "f1d00010d1000000110a03200400000001020304"


def test_builds_record_file_get():
    pkt = SendSdRecordFileGet(_sess(), 0, 20)
    assert pkt.to_bytes()[:20].hex() == "f1d00018d1000000110a05200c00000001020304"
    assert _decoded_payload(pkt) == bytes.fromhex("0000000014000000")


def test_builds_playback_start():
    pkt = SendPlaybackStart(_sess(), "0_057544_3_1_0.avi")
    assert pkt.to_bytes()[8:12].hex() == "110a1230"
    assert _decoded_payload(pkt) == b"\0\0\0\0" + b"0_057544_3_1_0.avi".ljust(256, b"\0")


def test_builds_datetime_set():
    pkt = SendDatetimeSet(_sess(), 0x6B263934)
    assert pkt.to_bytes()[8:12].hex() == "110a4010"
    assert _decoded_payload(pkt) == bytes.fromhex("3439266b" + "00" * 76)
