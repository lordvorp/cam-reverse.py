# Design: Camera `<microphone>` source + OpenClaw adapters

**Date:** 2026-09-20  
**Status:** approved direction (approach C); skeleton only — audio reliability still owned by `cam-reverse` debugging  
**Goal:** A reusable microphone **source** abstraction fed by PPPP camera audio, plus thin sinks for OpenClaw Talk and any other consumer. Protocol edge-case fixes stay under the session/codec layer; this surface stays stable.

## Context

- PPPP path emits raw **A-law @ 8 kHz** on `session.event_emitter` as  
  `{"gap": bool, "data": bytes}` (see `handlers.py`). Chunks are ~960 bytes (~120 ms).
- HTTP SSE today: `GET /audio/{devId}` → `data: <base64 alaw>\n\n` (browser UI).
- `alaw_to_pcm16` exists; OpenClaw Talk expects **PCM16LE mono @ 24 kHz**.
- OpenClaw Gateway owns Talk session lifecycle (`talk.session.create` / `appendAudio` / `talk.event`). We do **not** put the Gateway loop inside the protocol library.
- RTSP on stock firmware is a hollow publisher — out of scope for this mic path.

## Non-goals (skeleton / v1 bridge)

- Fixing intermittent audio / session reliability (continues in `cam-reverse` proper)
- Rust codec rewrite
- QR/UPC / vision
- Full OpenClaw Control UI
- Replacing `http_server` or `listen`

## Architecture

```
Camera (PPPP / iLnk)
    → existing discovery + session
    → event "audio" { gap, data: alaw@8k }
         │
         ▼
   MicSource (cam_reverse.mic)          ← reusable "<microphone>"
         │  convert: alaw → pcm16le@8k → pcm16le@24k (declared format)
         ▼
   publish / fan-out
         ├── MicSink: OpenClaw Talk (Python sidecar)  → Gateway appendAudio
         ├── MicSink: file / null (debug)
         ├── HTTP PCM SSE (any tool)                  → OpenClaw TS plugin, ffmpeg, …
         └── future: listen/STT, MQTT, pipewire, …
```

**POE lesson:** `cam_reverse` codecs + session = Net::SNMP;  
`MicSource` / sinks = Component;  
OpenClaw Gateway Talk = the foreign event loop we adapt *to*, not rewrite.

## Public contracts (stable)

### `AudioFormat`

| Field | Cam native | OpenClaw Talk |
| --- | --- | --- |
| encoding | `alaw` | `pcm16` (little-endian) |
| sample_rate_hz | 8000 | 24000 |
| channels | 1 | 1 |

### `PcmChunk`

- `pcm: bytes` — interleaved PCM for the declared format  
- `format: AudioFormat`  
- `t_mono_ms: int | None` — optional monotonic timestamp  
- `gap: bool` — forwarded from session (lost packets / discontinuity)

### `MicSource` (async)

- `format` property — output format after conversion (default: pcm16 @ 24 kHz for sinks that need Talk-ready audio; debug may request 8 kHz)
- `async start()` / `async stop()`
- `async iter chunks()` or callback registration — skeleton uses `asyncio.Queue`

### `MicSink`

- `async on_chunk(chunk: PcmChunk)`
- `async start()` / `async close()` optional lifecycle

PPPP-specific types (`DevSerial`, Drw, …) **must not** appear in sink APIs.

## Approach C — two delivery paths

### A) Python sidecar (primary for debugging)

`python -m cam_reverse.mic.bridge` (name TBD):

1. Discover / attach like `audio_only.py`
2. `CamPpppMicSource` → convert → queue
3. `OpenClawTalkSink` opens Gateway session (`transcription` or `realtime` + `gateway-relay`), `appendAudio` with base64 PCM

Config (env or YAML later): Gateway URL, auth token, `sessionKey`, target `dev_id`, mode.

### B) Thin OpenClaw plugin (optional)

TypeScript extension under `openclaw-plugin/cam-mic/`:

- Does **not** speak PPPP
- Consumes **PCM SSE** (or WebSocket) from the mic publisher
- Feeds `runtime.talk.openSession` / `talk.session.appendAudio`

Install later via local path / ClawHub when the wire format is proven.

### Wire format for “any tool” (PCM SSE)

New endpoint (skeleton stub; not replacing alaw `/audio/{id}`):

`GET /mic/{devId}/pcm` → `text/event-stream`

```
event: format
data: {"encoding":"pcm16","sampleRateHz":24000,"channels":1}

event: chunk
data: {"gap":false,"pcmBase64":"..."}
```

Alaw SSE stays for the browser UI. Tools that want a mic use `/mic/.../pcm`.

## Package layout (skeleton)

```
cam_reverse/mic/
  types.py          # AudioFormat, PcmChunk
  source.py         # MicSource protocol
  sink.py           # MicSink protocol
  convert.py        # alaw→pcm16 + 8k→24k upsample
  cam_pppp.py       # MicSource from session "audio" events
  http_publish.py   # PCM SSE helper (stub)
  sinks/
    openclaw_talk.py
    file.py
  bridge.py         # sidecar entry (stub main)

openclaw-plugin/cam-mic/   # thin TS stub + README
docs/superpowers/specs/2026-09-20-cam-mic-source-openclaw-design.md
```

## Failure / backpressure

- Drop on full queues (same as `http_server` audio); log drop counts
- On OpenClaw session close: sink reconnects with backoff; source keeps running
- `gap=True` chunks: still deliver (Talk/STT may treat as discontinuity); do not invent silence unless a sink opts in

## Verify (later, when wiring)

- [ ] `CamPpppMicSource` produces non-empty pcm16@24k while `http_server` shows audio
- [ ] File sink writes playable raw PCM (`ffplay -f s16le -ar 24000 -ac 1`)
- [ ] OpenClaw Talk sink: Gateway accepts `appendAudio`; transcript or realtime events appear
- [ ] TS plugin stub reads PCM SSE and compiles against pinned OpenClaw SDK

## Revision policy

If PPPP innards change but still emit `{gap, data: alaw}`, **no** MicSource API change.  
If chunk timing/size changes, only `convert` / buffering may need knobs.  
OpenClaw Talk format changes → isolate in `OpenClawTalkSink` + plugin.
