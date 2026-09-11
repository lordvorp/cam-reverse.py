# Design: `listen` — camera audio → STT → Ollama

**Date:** 2026-09-11  
**Status:** approved for planning  
**Goal:** Headless wrapper on the existing session layer that turns camera mic audio into chat with a local/remote Ollama instance. Web UI stays the A/V debug path; this is a separate consumer.

## Context

- Camera A/V already works via `cam-reverse.py http_server` on LAN with P2P directory (UDP 32100) blocked.
- Session emits 8 kHz A-law audio in ~960-byte chunks (~120 ms).
- Stub `cam_reverse/audio_only.py` / `cam-reverse.py audio` discovers and queues chunks but does not STT or chat.
- Ollama on `cypher` (v0.32.15) is the preferred inference host. Observed models:

  | Model | Disk size | Notes |
  | --- | --- | --- |
  | `qwen3:4b` | 2.50 GB | Fits cypher GPU; **v1 default** |
  | `qwen2.5-coder:7b` | 4.68 GB | Fits ~6.5–8 GB VRAM |
  | `qwen3:8b` | 5.23 GB | Fits cypher, tighter |
  | `gemma4:12b` / `gemma4:e4b` | 7.5–9.6 GB | Too large for cypher’s ~8 GB card |

- Deployment target for the *listener*: Raspberry Pi 4, Ubuntu Server (~4 GB RAM). Dev host is Ubuntu workstation. Inference may live on another machine.

## Non-goals (v1)

- TTS / speaking replies
- Command router / tool use (planned later; swap post-transcript step only)
- Automatic model selection by available GPU/RAM (planned later; see Future)
- Replacing or merging with `http_server`
- Requiring Docker for the first working binary

## Architecture

```
Camera (LAN UDP)
    → discovery + session (existing)
    → start_video_stream (audio arrives with video; frames ignored)
    → A-law chunks
    → PCM decode
    → energy/silence VAD → utterance PCM
    → faster-whisper (CPU, tiny/base)
    → Ollama /api/chat (rolling short history)
    → stdout: user: / assistant:
```

Same consumer shape as `http_server` / `pair` / `frame`: `discover_devices` → `make_session` → `on_login` starts stream and attaches handlers.

**VAD:** simple RMS energy + silence hangover. No Silero in v1; refactor later if energy misbehaves.

**STT:** `faster-whisper` as an optional `[listen]` extra. Load model once at startup.

**Chat:** Ollama chat API with a short rolling message window and a default system prompt. Empty/garbage transcripts skip the chat call.

## CLI

```bash
cam-reverse.py listen \
  --config_file config.yml \
  --discovery_ip 192.168.10.255 \
  --ollama-url http://cypher:11434 \
  --ollama-model qwen3:4b \
  --whisper-model tiny \
  --system-prompt "…"   # optional
```

| Flag | Default | Notes |
| --- | --- | --- |
| `--config_file` | same as http_server | Reuses `discovery_ips`, logging |
| `--discovery_ip` | from config | Override probe target |
| `--ollama-url` | `http://cypher:11434` | Preferred inference host |
| `--ollama-model` | `qwen3:4b` | Confirmed on cypher GPU |
| `--whisper-model` | `tiny` | RPi-friendly; `base` optional on stronger hosts |
| `--system-prompt` | short helpful assistant | Optional override |
| `--log_level` | from config / info | Existing logging |

Reuse discovery/logging from `settings.config`. Do not invent a second config schema for v1 beyond CLI overrides.

## Utterance heuristics

Tunable constants (not a research project):

- Chunk ≈ 120 ms (960 bytes A-law @ 8 kHz)
- Speech start: RMS above threshold for N consecutive chunks
- Speech end: silence for ~700–1000 ms
- Max utterance ~15 s → hard cut and force transcribe
- Drop utterances shorter than ~300 ms

## Dependencies

- Runtime core unchanged: `aiohttp`, `PyYAML`
- Optional: `cam-reverse[listen]` → `faster-whisper` (and its ctranslate2/torch stack)
- A-law decode: small Python table (port of the web UI table), no new dep

## Error handling

- Ollama unreachable / timeout: log warning, keep camera session and VAD loop alive
- Empty or unusable transcript: skip chat
- Camera disconnect: allow rediscovery (same pattern as http_server)
- Whisper model load failure: fail at startup with a clear error

## Testing

- Unit: A-law decode known sample → PCM amplitude sanity
- Unit: VAD on synthetic PCM (silence / tone / speech-shaped noise) → start/end boundaries
- Integration (optional / manual): live camera + mocked Ollama HTTP, or dry-run that prints transcripts without chat
- Do not require a camera in CI; keep packet/hex tests for protocol code as today

## Container (later, optional)

- Multi-arch `Dockerfile` (`linux/arm64` for RPi4, `amd64` for workstation)
- Image runs `listen` only
- Ollama stays on host or sibling service (`--network host` or explicit URL like `http://cypher:11434`)
- Not a gate for first Ubuntu bare-metal `listen`

## Future

### Command router

Replace “send utterance to generic chat and print reply” with classify/act. Capture/STT/VAD unchanged.

### Resource-aware model fallback

Hosts differ; v1 uses explicit `--ollama-url` / `--ollama-model`. Later, pick (or fall back) by available compute:

| Host class | Rough capacity | Example model bias |
| --- | --- | --- |
| cypher | ~8 GB GPU | `qwen3:4b` default; `qwen3:8b` when headroom |
| Laptop | ~2 GB GPU | smaller GPU model or CPU offload |
| RPi4 | ~4 GB system RAM | listener + tiny Whisper local; chat remote |
| Workstation | ~16 GB RAM (CPU) | larger CPU models if GPU busy/absent |

Probe Ollama / host metrics before selecting; keep CLI overrides supreme.

### Audio-only start

Today video is started to get audio. If a control command for audio-only is found, switch to it without changing the listen pipeline above the session.

## Success criteria (v1)

1. `cam-reverse.py listen` discovers the camera on LAN.
2. Speaking a sentence yields `user: <transcript>` then `assistant: <reply>` from `qwen3:4b` on `http://cypher:11434`.
3. Ollama down does not kill the camera session.
4. Works on Ubuntu x86_64; path is plausible on RPi4 Ubuntu Server (tiny Whisper, remote Ollama).
