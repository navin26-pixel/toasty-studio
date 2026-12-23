export type Config = { iceServers: RTCIceServer[]; maxPeers: number; inviteRequired?: boolean };

export const hostTokenKey = (roomId: string) => `toasty:host:${roomId}`;

export async function createMeeting(inviteCode = ""): Promise<{ roomId: string; hostToken: string }> {
  const res = await fetch("/api/rooms", {
    method: "POST",
    headers: inviteCode ? { "X-Invite-Code": inviteCode } : {},
  });
  if (!res.ok) {
    const detail = await res.json().then((j) => j.detail, () => "");
    throw new Error(detail || "Could not create the meeting.");
  }
  return res.json();
}

export async function checkMeeting(roomId: string): Promise<"ok" | "missing" | "ended" | "error"> {
  try {
    const res = await fetch(`/api/rooms/${roomId}`);
    return res.ok ? "ok" : res.status === 404 ? "missing" : res.status === 410 ? "ended" : "error";
  } catch {
    return "error";
  }
}

export async function getConfig(): Promise<Config> {
  const res = await fetch("/api/config");
  if (!res.ok) throw new Error("Could not load settings.");
  return res.json();
}

export async function getReport(roomId: string): Promise<any | null> {
  const token = localStorage.getItem(hostTokenKey(roomId)) ?? "";
  const res = await fetch(`/api/rooms/${roomId}/report?token=${encodeURIComponent(token)}`);
  return res.ok ? res.json() : null;
}

export type RecordingMeta = {
  recordingId: string;
  mimeType: string;
  sizeBytes: number;
  createdAt: number;
  uploaderPeerId: string | null;
};

export async function uploadRecording(
  roomId: string, blob: Blob, token: string,
): Promise<{ recordingId: string; roomId: string; mimeType: string; sizeBytes: number; createdAt: number }> {
  const fd = new FormData();
  const type = blob.type || "audio/webm";
  const ext = type.includes("webm") ? "webm"
    : type.includes("ogg") ? "ogg"
    : type.includes("mp4") ? "m4a"
    : type.includes("mpeg") ? "mp3"
    : "bin";
  fd.append("file", blob, `recording.${ext}`);
  const res = await fetch(`/api/rooms/${roomId}/recordings?token=${encodeURIComponent(token)}`, {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    let detail = "";
    try { const j = await res.json(); detail = j.detail ?? ""; } catch {}
    throw new Error(detail || `Upload failed (${res.status})`);
  }
  return res.json();
}

export async function listRecordings(
  roomId: string, token: string,
): Promise<{ recordings: RecordingMeta[] }> {
  const res = await fetch(`/api/rooms/${roomId}/recordings?token=${encodeURIComponent(token)}`);
  if (!res.ok) throw new Error(`List failed (${res.status})`);
  return res.json();
}

export function recordingDownloadUrl(recordingId: string, token: string): string {
  return `/api/recordings/${recordingId}?token=${encodeURIComponent(token)}`;
}
