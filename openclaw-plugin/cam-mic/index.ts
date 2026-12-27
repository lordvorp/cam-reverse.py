/**
 * OpenClaw cam-mic plugin — skeleton.
 *
 * Consumes cam-reverse PCM SSE (`/mic/{id}/pcm`) and would call
 * `talk.session.appendAudio` / `runtime.talk.openSession`. No PPPP here.
 *
 * Wire when: (1) PCM SSE is published from http_server, (2) audio is reliable.
 */

type CamMicConfig = {
  micUrl: string;
  sessionKey?: string;
  talkMode?: "transcription" | "realtime";
};

export default function register(api: {
  logger: { info: (m: string) => void; warn: (m: string) => void };
  pluginConfig?: CamMicConfig;
  // runtime.talk.openSession — fill when pinning an OpenClaw SDK version
  runtime?: unknown;
}) {
  const cfg = api.pluginConfig;
  if (!cfg?.micUrl) {
    api.logger.warn("cam-mic: micUrl not set — plugin idle");
    return;
  }

  api.logger.info(
    `cam-mic: stub loaded (micUrl=${cfg.micUrl}). SSE→Talk not wired yet.`,
  );

  // TODO:
  // 1. EventSource / fetch stream to cfg.micUrl
  // 2. Parse `event: format` then `event: chunk` { pcmBase64, gap }
  // 3. open Talk session; appendAudio each chunk
  // 4. AbortSignal on gateway stop / plugin disable
}
