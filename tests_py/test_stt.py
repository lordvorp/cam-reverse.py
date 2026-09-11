from types import SimpleNamespace

import numpy as np

from cam_reverse import stt


class FakeModel:
    def transcribe(self, audio, **kwargs):
        assert isinstance(audio, np.ndarray)
        assert audio.dtype == np.float32
        assert len(audio) == 16000
        assert kwargs.get("language") in (None, "en")
        return [SimpleNamespace(text=" hello world ")], SimpleNamespace()


def test_transcribe_pcm16_joins_segments(monkeypatch):
    pcm = b"\x00\x10" * 8000  # 1s of low-amplitude samples
    text = stt.transcribe_pcm16(FakeModel(), pcm, sample_rate=8000)
    assert text == "hello world"


def test_load_whisper_missing_dependency(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "faster_whisper" or name.startswith("faster_whisper"):
            raise ImportError("nope")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    try:
        stt.load_whisper("tiny")
        assert False, "expected ImportError"
    except ImportError as e:
        assert "faster-whisper" in str(e).lower() or "listen" in str(e).lower()
