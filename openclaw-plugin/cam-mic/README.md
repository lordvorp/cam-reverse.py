# OpenClaw plugin: cam-mic (skeleton)

Thin **Talk feeder**. It does **not** implement iLnk/PPPP.

## Flow

```
cam-reverse http_server  →  GET /mic/{devId}/pcm  →  this plugin  →  OpenClaw Talk
```

Python owns the camera session. This package only shovels PCM16LE @ 24 kHz into Gateway Talk.

## Status

Stub only. Enable after:

1. Audio reliability is good enough on `http_server` / PPPP
2. PCM SSE route exists (`cam_reverse.mic.http_publish`)
3. Gateway Talk `appendAudio` path is confirmed from the Python sidecar

See `docs/superpowers/specs/2026-09-20-cam-mic-source-openclaw-design.md` in the cam-reverse repo.

## Config (planned)

| Key | Meaning |
| --- | --- |
| `micUrl` | e.g. `http://127.0.0.1:5000/mic/<devId>/pcm` |
| `sessionKey` | OpenClaw agent session (default `main`) |
| `talkMode` | `transcription` or `realtime` |
