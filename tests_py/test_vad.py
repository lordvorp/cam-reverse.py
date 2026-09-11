import math
import struct
from cam_reverse.vad import EnergyVad

def _tone(ms: int, amp: int = 4000, sr: int = 8000) -> bytes:
    n = sr * ms // 1000
    return struct.pack(f"<{n}h", *[int(amp * math.sin(2 * math.pi * 440 * i / sr)) for i in range(n)])

def _silence(ms: int, sr: int = 8000) -> bytes:
    n = sr * ms // 1000
    return struct.pack(f"<{n}h", *([0] * n))

def test_silence_produces_nothing():
    vad = EnergyVad(hangover_ms=200, min_ms=50, start_chunks=1)
    assert vad.feed(_silence(500)) == []

def test_tone_then_silence_emits_one_utterance():
    vad = EnergyVad(hangover_ms=200, min_ms=50, max_ms=5000, start_chunks=1, start_rms=500)
    # feed in ~100ms chunks
    out = []
    speech = _tone(400)
    for i in range(0, len(speech), 1600):  # 100ms @ 8k * 2 bytes
        out.extend(vad.feed(speech[i : i + 1600]))
    for _ in range(5):
        out.extend(vad.feed(_silence(100)))
    assert len(out) == 1
    assert len(out[0]) >= 8000 * 2 * 0.05  # at least min duration bytes

def test_short_blip_dropped():
    vad = EnergyVad(hangover_ms=100, min_ms=300, start_chunks=1, start_rms=500)
    out = []
    out.extend(vad.feed(_tone(80)))
    for _ in range(4):
        out.extend(vad.feed(_silence(100)))
    assert out == []
