# Listen STT→Ollama Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `cam-reverse.py listen` that discovers a camera, segments mic audio with energy VAD, transcribes with faster-whisper, chats with Ollama on cypher, and prints turns to stdout.

**Architecture:** Same consumer shape as `http_server`: discover → session → `start_video_stream` (ignore frames) → A-law queue → PCM → VAD → Whisper → Ollama `/api/chat` → print. Split into small modules (`alaw`, `vad`, `stt`, `ollama_chat`, `listen`) so a later command-router can replace only the post-transcript step.

**Tech Stack:** Python asyncio, existing cam_reverse session/discovery, `faster-whisper` (optional `[listen]` extra), aiohttp for Ollama HTTP.

## Global Constraints

- Default `--ollama-url` is `http://cypher:11434`; default `--ollama-model` is `qwen3:4b`; default `--whisper-model` is `tiny`.
- Core package deps stay `aiohttp` + `PyYAML`; Whisper only via `cam-reverse[listen]`.
- No Silero, no TTS, no auto GPU model pick, no Docker in v1.
- Ollama failures must not tear down the camera session.
- Tests must not require a live camera or live Ollama in CI.
- Follow existing consumer patterns in `http_server.py` / `audio_only.py`.

---

## File Structure

| File | Responsibility |
| --- | --- |
| `cam_reverse/alaw.py` | A-law → int16 PCM decode (table from `assets/asd.html`) |
| `cam_reverse/vad.py` | Energy/silence utterance segmenter over PCM chunks |
| `cam_reverse/stt.py` | Whisper wrapper; load once; transcribe float32 PCM @ 8 kHz |
| `cam_reverse/ollama_chat.py` | Rolling chat history + `/api/chat` via aiohttp |
| `cam_reverse/listen.py` | Discover/session loop wiring the pipeline |
| `cam_reverse/cli.py` | Add `listen` subcommand |
| `cam_reverse/audio_only.py` | Leave as debug dump helper (or thin re-export); do not overload it |
| `pyproject.toml` | Add `[listen]` optional extra |
| `tests_py/test_alaw.py` | Decode fixtures |
| `tests_py/test_vad.py` | Synthetic PCM boundaries |
| `tests_py/test_ollama_chat.py` | Mocked HTTP chat + skip-empty |

---

### Task 1: A-law decode

**Files:**
- Create: `cam_reverse/alaw.py`
- Test: `tests_py/test_alaw.py`

**Interfaces:**
- Consumes: none
- Produces: `ALAW_TABLE: list[int]` (len 256); `alaw_to_pcm16(data: bytes) -> bytes` (little-endian int16 PCM)

- [ ] **Step 1: Write the failing test**

```python
# tests_py/test_alaw.py
from cam_reverse.alaw import alaw_to_pcm16, ALAW_TABLE

def test_table_length():
    assert len(ALAW_TABLE) == 256

def test_silence_byte_decodes_near_zero():
    # A-law 0xD5 is a common near-zero code in this table family
    pcm = alaw_to_pcm16(bytes([0xD5]))
    assert len(pcm) == 2
    sample = int.from_bytes(pcm, "little", signed=True)
    assert abs(sample) < 100

def test_known_table_endpoints():
    assert ALAW_TABLE[0] == -5504
    assert ALAW_TABLE[255] == 848
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests_py/test_alaw.py -v`  
Expected: FAIL with `ModuleNotFoundError: No module named 'cam_reverse.alaw'`

- [ ] **Step 3: Write minimal implementation**

Create `cam_reverse/alaw.py` with the 256-entry table copied from `cam_reverse/assets/asd.html` (`alaw_to_s16_table`) and:

```python
def alaw_to_pcm16(data: bytes) -> bytes:
    out = bytearray(len(data) * 2)
    for i, b in enumerate(data):
        out[i * 2 : i * 2 + 2] = ALAW_TABLE[b].to_bytes(2, "little", signed=True)
    return bytes(out)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests_py/test_alaw.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add cam_reverse/alaw.py tests_py/test_alaw.py
git commit -m "feat: add A-law to PCM16 decoder for listen pipeline"
```

---

### Task 2: Energy VAD

**Files:**
- Create: `cam_reverse/vad.py`
- Test: `tests_py/test_vad.py`

**Interfaces:**
- Consumes: PCM16 little-endian bytes from Task 1
- Produces: class `EnergyVad` with:
  - `__init__(self, *, sample_rate=8000, start_rms=500.0, hangover_ms=800, min_ms=300, max_ms=15000, start_chunks=2)`
  - `feed(self, pcm16: bytes) -> list[bytes]` — zero or more completed utterance PCM buffers

- [ ] **Step 1: Write the failing test**

```python
# tests_py/test_vad.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests_py/test_vad.py -v`  
Expected: FAIL with `ModuleNotFoundError: No module named 'cam_reverse.vad'`

- [ ] **Step 3: Write minimal implementation**

Implement `EnergyVad` in `cam_reverse/vad.py`:

- Track state: idle vs in_speech
- Compute RMS of each PCM16 chunk: `sqrt(mean(s^2))`
- Enter speech after `start_chunks` consecutive chunks with RMS >= `start_rms`
- While in speech, append PCM; count silence ms when RMS < threshold
- On silence >= `hangover_ms`, if duration >= `min_ms` emit buffer; else drop
- If buffered duration >= `max_ms`, emit immediately and reset

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests_py/test_vad.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add cam_reverse/vad.py tests_py/test_vad.py
git commit -m "feat: add energy/silence VAD for utterance segmentation"
```

---

### Task 3: Ollama chat client

**Files:**
- Create: `cam_reverse/ollama_chat.py`
- Test: `tests_py/test_ollama_chat.py`

**Interfaces:**
- Consumes: aiohttp
- Produces: class `OllamaChat` with:
  - `__init__(self, base_url: str, model: str, system_prompt: str, *, max_history=12, timeout_s=60.0)`
  - `async def ask(self, user_text: str) -> str | None` — returns assistant text, or `None` on empty input / HTTP failure (log, do not raise)

- [ ] **Step 1: Write the failing test**

```python
# tests_py/test_ollama_chat.py
import asyncio
from aiohttp import web
import pytest
from cam_reverse.ollama_chat import OllamaChat

@pytest.fixture
async def fake_ollama(aiohttp_client):
    async def chat(request):
        body = await request.json()
        assert body["model"] == "qwen3:4b"
        assert body["messages"][0]["role"] == "system"
        assert body["messages"][-1] == {"role": "user", "content": "hello"}
        return web.json_response({"message": {"role": "assistant", "content": "hi there"}})

    app = web.Application()
    app.router.add_post("/api/chat", chat)
    client = await aiohttp_client(app)
    return client

@pytest.mark.asyncio
async def test_ask_returns_assistant_text(fake_ollama):
    chat = OllamaChat(str(fake_ollama.make_url("")), "qwen3:4b", "You are helpful.")
    # aiohttp test client base looks like http://127.0.0.1:port/
    reply = await chat.ask("hello")
    assert reply == "hi there"

@pytest.mark.asyncio
async def test_empty_input_skips(fake_ollama):
    chat = OllamaChat(str(fake_ollama.make_url("")), "qwen3:4b", "sys")
    assert await chat.ask("   ") is None

@pytest.mark.asyncio
async def test_http_error_returns_none(aiohttp_client):
    app = web.Application()
    async def boom(request):
        return web.Response(status=500, text="nope")
    app.router.add_post("/api/chat", boom)
    client = await aiohttp_client(app)
    chat = OllamaChat(str(client.make_url("")), "qwen3:4b", "sys")
    assert await chat.ask("hello") is None
```

If `aiohttp_client` fixture is awkward with base URL, use `aiohttp.web.AppRunner` on an ephemeral port instead — keep the same assertions.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests_py/test_ollama_chat.py -v`  
Expected: FAIL with import error for `cam_reverse.ollama_chat`

- [ ] **Step 3: Write minimal implementation**

```python
# cam_reverse/ollama_chat.py (sketch)
class OllamaChat:
    def __init__(self, base_url, model, system_prompt, *, max_history=12, timeout_s=60.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.system_prompt = system_prompt
        self.max_history = max_history
        self.timeout_s = timeout_s
        self._history = []  # user/assistant pairs only

    async def ask(self, user_text: str) -> str | None:
        text = (user_text or "").strip()
        if not text:
            return None
        messages = [{"role": "system", "content": self.system_prompt}, *self._history,
                    {"role": "user", "content": text}]
        try:
            timeout = aiohttp.ClientTimeout(total=self.timeout_s)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(f"{self.base_url}/api/chat",
                                        json={"model": self.model, "messages": messages, "stream": False}) as resp:
                    if resp.status >= 400:
                        logger.warning(f"Ollama HTTP {resp.status}")
                        return None
                    data = await resp.json()
            reply = (data.get("message") or {}).get("content") or ""
            reply = reply.strip()
            if not reply:
                return None
            self._history.append({"role": "user", "content": text})
            self._history.append({"role": "assistant", "content": reply})
            # trim to max_history messages (even count)
            if len(self._history) > self.max_history:
                self._history = self._history[-self.max_history:]
            return reply
        except Exception as exc:
            logger.warning(f"Ollama request failed: {exc}")
            return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests_py/test_ollama_chat.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add cam_reverse/ollama_chat.py tests_py/test_ollama_chat.py
git commit -m "feat: add Ollama chat client with rolling history"
```

---

### Task 4: Whisper STT wrapper

**Files:**
- Create: `cam_reverse/stt.py`
- Modify: `pyproject.toml` (optional `[listen]` extra)
- Test: `tests_py/test_stt.py` (unit with a fake/monkeypatched model — do not download Whisper in CI)

**Interfaces:**
- Consumes: PCM16 bytes, sample rate 8000
- Produces:
  - `load_whisper(model_size: str)` → model object (raises clear error if `faster_whisper` missing)
  - `transcribe_pcm16(model, pcm16: bytes, *, sample_rate=8000) -> str`

- [ ] **Step 1: Write the failing test**

```python
# tests_py/test_stt.py
from types import SimpleNamespace
from cam_reverse import stt

class FakeModel:
    def transcribe(self, audio, **kwargs):
        # audio is float32 numpy-like; return iterable of segments
        assert kwargs.get("language") in (None, "en")
        return [SimpleNamespace(text=" hello world ")], SimpleNamespace()

def test_transcribe_pcm16_joins_segments(monkeypatch):
    pcm = (b"\x00\x10" * 8000)  # 1s of low-amplitude samples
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests_py/test_stt.py -v`  
Expected: FAIL import `cam_reverse.stt`

- [ ] **Step 3: Write minimal implementation + pyproject extra**

`pyproject.toml`:

```toml
[project.optional-dependencies]
dev = ["pytest>=7.0", "pytest-asyncio>=0.21"]
listen = ["faster-whisper>=1.0"]
```

`cam_reverse/stt.py`:

```python
def load_whisper(model_size: str):
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise ImportError(
            "faster-whisper is required for listen; install with: pip install 'cam-reverse[listen]'"
        ) from e
    # CPU default; int8 is lighter on RPi/workstation RAM
    return WhisperModel(model_size, device="cpu", compute_type="int8")

def transcribe_pcm16(model, pcm16: bytes, *, sample_rate: int = 8000) -> str:
    import array
    samples = array.array("h")
    samples.frombytes(pcm16)
    audio = [s / 32768.0 for s in samples]
    segments, _info = model.transcribe(audio, language="en", vad_filter=False)
    return " ".join(seg.text.strip() for seg in segments if seg.text).strip()
```

Prefer numpy if already pulled in by faster-whisper; keep conversion correct either way.

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests_py/test_stt.py -v`  
Expected: PASS (no model download)

- [ ] **Step 5: Commit**

```bash
git add cam_reverse/stt.py tests_py/test_stt.py pyproject.toml
git commit -m "feat: add Whisper STT wrapper and [listen] extra"
```

---

### Task 5: `listen` consumer + CLI

**Files:**
- Create: `cam_reverse/listen.py`
- Modify: `cam_reverse/cli.py`
- Test: `tests_py/test_listen_pipeline.py` (pipeline helper with injected stubs; no camera)

**Interfaces:**
- Consumes: `alaw_to_pcm16`, `EnergyVad`, `transcribe_pcm16`, `OllamaChat`, `discover_devices`, `make_session`, `Handlers`, `start_video_stream`
- Produces: `async def run_listen(...)` and `async def handle_utterance_pcm(...)` for testability

- [ ] **Step 1: Write the failing pipeline test**

```python
# tests_py/test_listen_pipeline.py
import asyncio
import pytest
from cam_reverse.listen import process_utterance

class FakeSTT:
    def __call__(self, pcm16: bytes) -> str:
        return "ping"

class FakeChat:
    def __init__(self):
        self.seen = []
    async def ask(self, text: str):
        self.seen.append(text)
        return "pong"

@pytest.mark.asyncio
async def test_process_utterance_prints_and_chats(capsys):
    chat = FakeChat()
    await process_utterance(b"\x00\x10" * 1000, transcribe=FakeSTT(), chat=chat)
    out = capsys.readouterr().out
    assert "user: ping" in out
    assert "assistant: pong" in out
    assert chat.seen == ["ping"]

@pytest.mark.asyncio
async def test_empty_transcript_skips_chat(capsys):
    chat = FakeChat()
    await process_utterance(b"\x00\x00" * 100, transcribe=lambda pcm: "  ", chat=chat)
    assert chat.seen == []
    assert "user:" not in capsys.readouterr().out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests_py/test_listen_pipeline.py -v`  
Expected: FAIL import `cam_reverse.listen`

- [ ] **Step 3: Implement `listen.py` + CLI**

`cam_reverse/listen.py` responsibilities:

1. `process_utterance(pcm16, *, transcribe, chat)` — STT → print user → ask → print assistant
2. `run_listen(ollama_url, ollama_model, whisper_model, system_prompt)`:
   - `load_whisper(whisper_model)` at startup (fail loud)
   - build `OllamaChat(...)`
   - build `EnergyVad(...)`
   - queue from camera audio events (reuse pattern from `audio_only.py`)
   - loop: decode A-law → `vad.feed` → for each utterance call `process_utterance`
   - on discover: `make_session` + `start_video_stream` + attach audio; on disconnect pop session so rediscovery works
   - run STT+chat in `asyncio.to_thread` / async ask so the UDP loop stays responsive

CLI in `cli.py`:

```python
p_listen = sub.add_parser("listen", help="camera mic → STT → Ollama chat")
p_listen.add_argument("--config_file")
p_listen.add_argument("--discovery_ip")
p_listen.add_argument("--log_level", "--log-level", dest="log_level")
p_listen.add_argument("--ollama-url", default="http://cypher:11434")
p_listen.add_argument("--ollama-model", default="qwen3:4b")
p_listen.add_argument("--whisper-model", default="tiny")
p_listen.add_argument("--system-prompt", default="You are a concise helpful assistant.")
```

Wire `elif args.command == "listen":` like `http_server` (load config, discovery override, build_logger, `asyncio.run(run_listen(...))`).

Keep existing `audio` subcommand for raw dump debugging.

- [ ] **Step 4: Run unit tests**

Run: `.venv/bin/pytest tests_py/test_listen_pipeline.py tests_py/test_alaw.py tests_py/test_vad.py tests_py/test_ollama_chat.py tests_py/test_stt.py -q`  
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add cam_reverse/listen.py cam_reverse/cli.py tests_py/test_listen_pipeline.py
git commit -m "feat: add listen command for camera STT to Ollama chat"
```

---

### Task 6: Install listen extra and smoke-test live

**Files:**
- None new (manual verification)

**Interfaces:**
- Consumes: working `listen` from Task 5; camera on LAN; Ollama on cypher

- [ ] **Step 1: Install optional dep**

Run: `.venv/bin/pip install -e '.[listen]'`  
Expected: `faster-whisper` installs; first Whisper model download may occur on first `listen`

- [ ] **Step 2: Stop conflicting http_server if it holds the camera**

Only one session should own the camera. Stop the running `http_server` (or use a second camera) before `listen`.

- [ ] **Step 3: Run listen against the live camera**

```bash
.venv/bin/python cam-reverse.py listen --config_file config.yml --log_level info
```

Speak a short sentence toward the camera.  
Expected stdout roughly:

```
user: …
assistant: …
```

- [ ] **Step 4: Confirm Ollama-down resilience**

With listen running, briefly block or wrong-port Ollama URL in a second terminal test if easy; otherwise unit coverage already asserts `ask` returns `None`. Camera should stay connected (no disconnect spam solely from chat errors).

- [ ] **Step 5: Commit any small fixes found during smoke test**

```bash
git add -u
git commit -m "fix: listen smoke-test adjustments"
```

(Only if fixes were needed; skip empty commit.)

---

## Spec coverage checklist

| Spec item | Task |
| --- | --- |
| A-law decode | Task 1 |
| Energy VAD heuristics | Task 2 |
| Ollama chat + history + soft fail | Task 3 |
| faster-whisper + `[listen]` extra | Task 4 |
| `listen` CLI defaults (cypher / qwen3:4b / tiny) | Task 5 |
| Discover/session/start_video/ignore frames | Task 5 |
| Empty transcript skip | Tasks 3 + 5 |
| Rediscovery on disconnect | Task 5 |
| Live success criteria | Task 6 |
| No Docker / no Silero / no auto GPU pick | Global (omitted on purpose) |

## Placeholder / consistency review

- Names locked: `alaw_to_pcm16`, `EnergyVad.feed`, `OllamaChat.ask`, `load_whisper`, `transcribe_pcm16`, `process_utterance`, `run_listen`
- Defaults match spec verbatim
- No TBD/TODO steps left in tasks
