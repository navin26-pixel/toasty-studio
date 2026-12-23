/**
 * MediaRecorder wrapper (host-side mixed recording) + WebAudio mixer.
 * The mixer lets guests joining mid-recording flow into the same recorded stream.
 */

export type RecorderState = "idle" | "recording" | "stopping" | "error";

export interface RecorderHandle {
  readonly state: RecorderState;
  readonly startedAt: number | null;
  readonly mimeType: string;
  start(stream: MediaStream): void;
  stop(): Promise<Blob>;
  onError(cb: (msg: string) => void): void;
  dispose(): void;
}

const PREFERRED_MIMES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];

function detectUnsupported(): string | null {
  if (typeof MediaRecorder === "undefined") return "Recording is not supported in this browser.";
  const ua = navigator.userAgent || "";
  const isSafari = /Safari\//.test(ua) && !/Chrome\//.test(ua);
  if (isSafari) return "Safari recording uses MP4 — playback works but WebM mixing may be unreliable. Chrome, Edge or Firefox are recommended.";
  return null;
}

function pickMime(): string {
  if (typeof MediaRecorder === "undefined") return "";
  for (const m of PREFERRED_MIMES) {
    if (MediaRecorder.isTypeSupported(m)) return m;
  }
  return "";
}

export function createRecorder(): RecorderHandle {
  let state: RecorderState = "idle";
  let startedAt: number | null = null;
  let mr: MediaRecorder | null = null;
  let chunks: Blob[] = [];
  let errorCb: ((msg: string) => void) | null = null;
  let stopResolve: ((blob: Blob) => void) | null = null;
  let stopReject: ((err: Error) => void) | null = null;
  const mimeType = pickMime();

  function start(stream: MediaStream): void {
    if (state === "recording") return;
    const hint = detectUnsupported();
    if (hint) { state = "error"; errorCb?.(hint); return; }
    if (typeof MediaRecorder === "undefined") {
      state = "error";
      errorCb?.("MediaRecorder is not supported in this browser.");
      return;
    }
    if (stream.getAudioTracks().length === 0) {
      state = "error";
      errorCb?.("No audio to record.");
      return;
    }
    chunks = [];
    try {
      mr = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch (e) {
      state = "error";
      errorCb?.("Could not start the recorder: " + (e instanceof Error ? e.message : "unknown"));
      return;
    }
    mr.ondataavailable = (ev: BlobEvent) => { if (ev.data && ev.data.size > 0) chunks.push(ev.data); };
    mr.onerror = (ev: Event) => {
      const msg = (ev as any)?.error?.message ?? "Recording error";
      state = "error";
      errorCb?.(msg);
      if (stopReject) { stopReject(new Error(msg)); stopReject = null; stopResolve = null; }
    };
    mr.onstop = () => {
      const type = mr?.mimeType || mimeType || "audio/webm";
      const blob = new Blob(chunks, { type });
      chunks = [];
      state = "idle";
      startedAt = null;
      mr = null;
      if (stopResolve) { stopResolve(blob); stopResolve = null; stopReject = null; }
    };
    mr.start(5000);
    state = "recording";
    startedAt = Date.now();
  }

  function stop(): Promise<Blob> {
    return new Promise((resolve, reject) => {
      if (!mr || state !== "recording") { reject(new Error("Not recording.")); return; }
      state = "stopping";
      stopResolve = resolve;
      stopReject = reject;
      try { mr.stop(); }
      catch (e) {
        state = "error";
        stopResolve = null; stopReject = null;
        reject(e instanceof Error ? e : new Error("stop failed"));
      }
    });
  }

  function dispose(): void {
    if (mr && mr.state !== "inactive") { try { mr.stop(); } catch {} }
    chunks = []; state = "idle"; startedAt = null; mr = null;
    errorCb = null; stopResolve = null; stopReject = null;
  }

  return {
    get state() { return state; },
    get startedAt() { return startedAt; },
    get mimeType() { return mimeType; },
    start, stop,
    onError(cb) { errorCb = cb; },
    dispose,
  };
}

export interface AudioMixerHandle {
  addTrack(key: string, track: MediaStreamTrack): void;
  removeTrack(key: string): void;
  readonly stream: MediaStream;
  close(): void;
  resume(): Promise<void>;
}

export function createAudioMixer(): AudioMixerHandle {
  const ctx = new AudioContext();
  const dest = ctx.createMediaStreamDestination();
  const sources = new Map<string, MediaStreamAudioSourceNode>();
  return {
    addTrack(key, track) {
      if (sources.has(key)) return;
      try {
        const src = ctx.createMediaStreamSource(new MediaStream([track]));
        src.connect(dest);
        sources.set(key, src);
      } catch {}
    },
    removeTrack(key) {
      const src = sources.get(key);
      if (src) { try { src.disconnect(); } catch {}; sources.delete(key); }
    },
    get stream() { return dest.stream; },
    async resume() {
      if (ctx.state === "suspended") { try { await ctx.resume(); } catch {} }
    },
    close() {
      sources.forEach((s) => { try { s.disconnect(); } catch {} });
      sources.clear();
      try { ctx.close(); } catch {}
    },
  };
}
