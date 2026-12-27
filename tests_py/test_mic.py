"""Mic convert helpers — keep Talk path free of numpy."""

from cam_reverse.mic.convert import alaw8k_to_pcm16_8k, upsample_pcm16_le, cam_alaw_to_openclaw_pcm
from cam_reverse.mic.types import OPENCLAW_PCM16_24K
from cam_reverse.mic.http_publish import format_event, chunk_event


def test_upsample_triples_length():
    pcm = b"\x00\x01\x02\x03"  # two s16 samples
    out = upsample_pcm16_le(pcm, 3)
    assert len(out) == 12
    assert out[0:2] == b"\x00\x01"
    assert out[2:4] == b"\x00\x01"
    assert out[4:6] == b"\x00\x01"


def test_cam_alaw_to_openclaw_pcm_length():
    # 10 alaw bytes → 10 pcm16 samples → ×3 = 30 samples → 60 bytes
    alaw = bytes([0xD5] * 10)
    chunk = cam_alaw_to_openclaw_pcm(alaw, gap=True)
    assert chunk.format == OPENCLAW_PCM16_24K
    assert chunk.gap is True
    assert len(chunk.pcm) == 60
    assert len(alaw8k_to_pcm16_8k(alaw)) == 20


def test_pcm_sse_helpers_roundtrip_shape():
    alaw = bytes([0xD5] * 4)
    chunk = cam_alaw_to_openclaw_pcm(alaw)
    fe = format_event(chunk.format).decode()
    ce = chunk_event(chunk).decode()
    assert "event: format" in fe
    assert "24000" in fe
    assert "event: chunk" in ce
    assert "pcmBase64" in ce
