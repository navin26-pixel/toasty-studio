from pathlib import Path

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# === controls.ts: add two icons + record button + setRecording ===
cp = S / "frontend" / "src" / "media" / "controls.ts"
c = cp.read_text(encoding="utf-8")

if "icon.record" not in c and "record:" not in c.split("export const icon")[1].split("}")[0]:
    c = c.replace(
        'close: svg(\'<path d="M6 6l12 12M18 6L6 18"/>\'),',
        'close: svg(\'<path d="M6 6l12 12M18 6L6 18"/>\'),\n'
        '  record: svg(\'<circle cx="12" cy="12" r="6" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/>\'),\n'
        '  recordStop: svg(\'<rect x="7" y="7" width="10" height="10" rx="1" fill="currentColor"/>\'),',
        1,
    )

if "const record = make(" not in c:
    c = c.replace(
        '  const mic = make("mic", icon.mic, "Mute");',
        '  const record = make("record", icon.record, "Record");\n'
        '  record.title = "Record";\n'
        '  record.setAttribute("aria-pressed", "false");\n'
        '  const mic = make("mic", icon.mic, "Mute");',
        1,
    )

if "moxie, record," not in c and "record, mic," not in c:
    c = c.replace(
        "    moxie, mic, cam, share, people, more, leave,",
        "    moxie, record, mic, cam, share, people, more, leave,",
        1,
    )

if "setRecording(" not in c:
    c = c.replace(
        '    setShare(sharing: boolean, allowed: boolean) {',
        '    setRecording(on: boolean) {\n'
        '      record.classList.toggle("recording", on);\n'
        '      paint(record, on ? icon.recordStop : icon.record, on ? "Stop recording" : "Record");\n'
        '      record.setAttribute("aria-pressed", String(on));\n'
        '    },\n'
        '    setShare(sharing: boolean, allowed: boolean) {',
        1,
    )

cp.write_text(c, encoding="utf-8")
print("controls.ts patched")

# === api.ts: uploadRecording, listRecordings, recordingDownloadUrl ===
ap = S / "frontend" / "src" / "services" / "api.ts"
a = ap.read_text(encoding="utf-8")

if "export async function uploadRecording" not in a:
    a += '''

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
'''
    ap.write_text(a, encoding="utf-8")
print("api.ts patched")

# === index.html: style block + recording badge element ===
hp = S / "frontend" / "index.html"
h = hp.read_text(encoding="utf-8")

if "#recordingBadge" not in h:
    h = h.replace(
        "  <title>Toasty Media</title>\n</head>",
        "  <title>Toasty Media</title>\n"
        "  <style>\n"
        "    #recordingBadge { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; "
        "background: rgba(229,37,42,0.15); border: 1px solid rgba(229,37,42,0.4); border-radius: 12px; "
        "font-size: 12px; font-weight: 600; color: #e5252a; margin-left: 8px; }\n"
        "    #recordingBadge[hidden] { display: none; }\n"
        "    #recordingBadge .rec-dot { width: 8px; height: 8px; background: #e5252a; border-radius: 50%; "
        "animation: rec-pulse 1.2s ease-in-out infinite; }\n"
        "    @keyframes rec-pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.3; } }\n"
        "    #recordingBadge .rec-label { letter-spacing: 0.5px; }\n"
        "    #recordingBadge .rec-time { font-variant-numeric: tabular-nums; }\n"
        "    .ctl.recording { background: #e5252a !important; color: #fff !important; border-color: #e5252a !important; }\n"
        "  </style>\n"
        "</head>",
        1,
    )

if '<span id="recordingBadge"' not in h:
    h = h.replace(
        '        <span id="status" role="status"></span>\n      </div>',
        '        <span id="status" role="status"></span>\n'
        '        <span id="recordingBadge" hidden aria-live="polite">\n'
        '          <span class="rec-dot"></span>\n'
        '          <span class="rec-label">REC</span>\n'
        '          <span id="recordingTime" class="rec-time">0:00</span>\n'
        '        </span>\n'
        '      </div>',
        1,
    )

hp.write_text(h, encoding="utf-8")
print("index.html patched")

# === signaling.py: recording state, broadcast, late-join, cleanup ===
sp = S / "backend" / "signaling.py"
sig = sp.read_text(encoding="utf-8")

if "_recording_state" not in sig:
    sig = sig.replace("import json\n", "import json\nimport time\n", 1)
    sig = sig.replace(
        "from .rooms import Peer, get_room\n\n\n",
        "from .rooms import Peer, get_room\n\n\n"
        "# Transient recording state per room, keyed by room_id.\n"
        "# Cleared on explicit stop or when the host disconnects.\n"
        "_recording_state: dict[str, dict] = {}\n\n\n",
        1,
    )

if 'welcome["recording"]' not in sig and '"recording": {"active": True' not in sig:
    sig = sig.replace(
        '    await ws.send_json({"type": "welcome", "id": peer_id, "role": role, "me": peer.public(), "peers": others})',
        '    welcome: dict = {"type": "welcome", "id": peer_id, "role": role,\n'
        '                     "me": peer.public(), "peers": others}\n'
        '    _rec = _recording_state.get(room_id)\n'
        '    if _rec and _rec.get("active"):\n'
        '        welcome["recording"] = {"active": True, "startedAt": _rec["startedAt"]}\n'
        '    await ws.send_json(welcome)',
        1,
    )

if 'kind == "recording"' not in sig:
    sig = sig.replace(
        '            elif kind == "host":\n                await host.handle(room, peer, msg)',
        '            elif kind == "recording":\n'
        '                if peer.role != "host":\n'
        '                    continue\n'
        '                action = msg.get("action")\n'
        '                if action == "start":\n'
        '                    started = int(time.time() * 1000)\n'
        '                    _recording_state[room_id] = {"active": True, "startedAt": started}\n'
        '                    await room.broadcast({"type": "recording", "active": True, "startedAt": started})\n'
        '                elif action == "stop":\n'
        '                    _recording_state.pop(room_id, None)\n'
        '                    await room.broadcast({"type": "recording", "active": False})\n'
        '            elif kind == "host":\n                await host.handle(room, peer, msg)',
        1,
    )

if "if peer.role == \"host\" and room_id in _recording_state:" not in sig:
    sig = sig.replace(
        '    finally:\n        ping_task.cancel()\n        await room.drop(peer)',
        '    finally:\n'
        '        ping_task.cancel()\n'
        '        if peer.role == "host" and room_id in _recording_state:\n'
        '            _recording_state.pop(room_id, None)\n'
        '            try:\n'
        '                await room.broadcast({"type": "recording", "active": False})\n'
        '            except Exception:\n'
        '                pass\n'
        '        await room.drop(peer)',
        1,
    )

sp.write_text(sig, encoding="utf-8")
print("signaling.py patched")

# === meeting.ts: imports, state, functions, handler, onMessage case, welcome, end, cleanup ===
mp = S / "frontend" / "src" / "meeting" / "meeting.ts"
m = mp.read_text(encoding="utf-8")

# 1) imports
if "createRecorder" not in m:
    m = m.replace(
        'import { createSettings } from "../settings/settings";',
        'import { createSettings } from "../settings/settings";\n'
        'import { createRecorder, createAudioMixer, type RecorderHandle, type AudioMixerHandle } from "../media/recorder";\n'
        'import { uploadRecording, hostTokenKey } from "../services/api";',
        1,
    )

# 2) state vars
if "let recorder:" not in m:
    m = m.replace(
        "  const startedAt = Date.now();",
        "  const startedAt = Date.now();\n"
        "  let recorder: RecorderHandle | null = null;\n"
        "  let mixer: AudioMixerHandle | null = null;\n"
        "  let mixerPoll: number | null = null;\n"
        "  let recordingStartedAt: number | null = null;\n"
        "  let recordingBadgeTimer: number | null = null;\n"
        "  let pendingRecordingBlob: Blob | null = null;",
        1,
    )

# 3) recording functions (insert after announce())
if "function startRecording()" not in m:
    m = m.replace(
        '  function announce() { send({ type: "state", mic: audio().enabled, cam: video().enabled, sharing: !!screen }); }',
        '  function announce() { send({ type: "state", mic: audio().enabled, cam: video().enabled, sharing: !!screen }); }\n\n'
        '  function getHostToken(): string { return localStorage.getItem(hostTokenKey(roomId)) ?? ""; }\n\n'
        '  function updateRecordingBadge(active: boolean, startedAtMs: number | null) {\n'
        '    if (recordingBadgeTimer) { clearInterval(recordingBadgeTimer); recordingBadgeTimer = null; }\n'
        '    const badge = el("recordingBadge"); const timeEl = el("recordingTime");\n'
        '    if (!badge || !timeEl) return;\n'
        '    if (!active) { badge.hidden = true; return; }\n'
        '    badge.hidden = false;\n'
        '    const start = startedAtMs ?? Date.now();\n'
        '    const tick = () => {\n'
        '      const s = Math.floor((Date.now() - start) / 1000);\n'
        '      const mm = Math.floor(s / 60); const hh = Math.floor(mm / 60);\n'
        '      const two = (n: number) => String(n).padStart(2, "0");\n'
        '      timeEl.textContent = hh > 0 ? `${hh}:${two(mm % 60)}:${two(s % 60)}` : `${mm}:${two(s % 60)}`;\n'
        '    };\n'
        '    tick();\n'
        '    recordingBadgeTimer = window.setInterval(tick, 1000);\n'
        '  }\n\n'
        '  function syncMixerTracks() {\n'
        '    if (!mixer) return;\n'
        '    for (const t of cam.getAudioTracks()) { if (t.readyState === "live") mixer.addTrack(`self:${t.id}`, t); }\n'
        '    for (const [id, remote] of remotes) {\n'
        '      for (const receiver of remote.pc.getReceivers()) {\n'
        '        const t = receiver.track;\n'
        '        if (t && t.kind === "audio" && t.readyState !== "ended") mixer.addTrack(`remote:${id}:${t.id}`, t);\n'
        '      }\n'
        '    }\n'
        '  }\n\n'
        '  async function startRecording() {\n'
        '    if (!isHost()) { toast("Only the host can record.", "error"); return; }\n'
        '    if (recorder && recorder.state === "recording") return;\n'
        '    if (!mixer) mixer = createAudioMixer();\n'
        '    await mixer.resume();\n'
        '    syncMixerTracks();\n'
        '    if (!mixerPoll) mixerPoll = window.setInterval(syncMixerTracks, 500);\n'
        '    recorder = createRecorder();\n'
        '    recorder.onError((msg) => {\n'
        '      toast("Recording error: " + msg, "error");\n'
        '      controls.setRecording(false);\n'
        '      updateRecordingBadge(false, null);\n'
        '      if (mixerPoll) { clearInterval(mixerPoll); mixerPoll = null; }\n'
        '      send({ type: "recording", action: "stop" });\n'
        '      recorder = null;\n'
        '    });\n'
        '    recorder.start(mixer.stream);\n'
        '    updateRecordingBadge(true, recorder.startedAt ?? Date.now());\n'
        '    controls.setRecording(true);\n'
        '    send({ type: "recording", action: "start" });\n'
        '  }\n\n'
        '  async function stopRecording() {\n'
        '    if (!recorder || recorder.state !== "recording") {\n'
        '      send({ type: "recording", action: "stop" });\n'
        '      return;\n'
        '    }\n'
        '    try {\n'
        '      const blob = await recorder.stop();\n'
        '      pendingRecordingBlob = blob;\n'
        '      if (mixerPoll) { clearInterval(mixerPoll); mixerPoll = null; }\n'
        '      updateRecordingBadge(false, null);\n'
        '      controls.setRecording(false);\n'
        '      send({ type: "recording", action: "stop" });\n'
        '      await attemptUploadRecording(blob);\n'
        '    } catch (e) {\n'
        '      toast("Could not stop recording: " + (e instanceof Error ? e.message : "unknown"), "error");\n'
        '    }\n'
        '  }\n\n'
        '  async function attemptUploadRecording(blob: Blob) {\n'
        '    const token = getHostToken();\n'
        '    if (!token) { toast("Cannot upload: host token missing.", "error"); return; }\n'
        '    try {\n'
        '      await uploadRecording(roomId, blob, token);\n'
        '      pendingRecordingBlob = null;\n'
        '      toast("Recording saved.", "success");\n'
        '    } catch (e) {\n'
        '      const msg = e instanceof Error ? e.message : "Upload failed";\n'
        '      toast("Upload failed: " + msg + " — click Stop again to retry.", "error");\n'
        '    }\n'
        '  }',
        1,
    )

# 4) record button handler
if 'controls.record.onclick' not in m:
    m = m.replace(
        '  const controls = buildControls($("controls"));',
        '  const controls = buildControls($("controls"));\n'
        '  controls.record.onclick = () => {\n'
        '    if (!isHost()) return;\n'
        '    if (recorder && recorder.state === "recording") void stopRecording();\n'
        '    else void startRecording();\n'
        '  };',
        1,
    )

# 5) hide record button for non-host in refresh()
if 'controls.record.hidden = !isHost();' not in m:
    m = m.replace(
        "    controls.more.hidden = !isHost();",
        "    controls.more.hidden = !isHost();\n    controls.record.hidden = !isHost();",
        1,
    )

# 6) welcome: apply recording state if active
if 'm.recording && m.recording.active' not in m:
    m = m.replace(
        '        setStatus(m.peers.length ? "" : "Waiting for others. Use the add-person icon to share the link.");\n        refresh();\n        break;',
        '        setStatus(m.peers.length ? "" : "Waiting for others. Use the add-person icon to share the link.");\n'
        '        if (m.recording && m.recording.active) {\n'
        '          recordingStartedAt = typeof m.recording.startedAt === "number" ? m.recording.startedAt : Date.now();\n'
        '          updateRecordingBadge(true, recordingStartedAt);\n'
        '          controls.setRecording(true);\n'
        '        }\n'
        '        refresh();\n        break;',
        1,
    )

# 7) onMessage: add recording case
if 'case "recording":' not in m:
    m = m.replace(
        '      case "signal": {',
        '      case "recording": {\n'
        '        const active = !!m.active;\n'
        '        recordingStartedAt = active ? (typeof m.startedAt === "number" ? m.startedAt : Date.now()) : null;\n'
        '        updateRecordingBadge(active, recordingStartedAt);\n'
        '        controls.setRecording(active);\n'
        '        break;\n'
        '      }\n'
        '      case "signal": {',
        1,
    )

# 8) end-meeting menu item: stop recording first
if 'await stopRecording()' not in m:
    m = m.replace(
        '        }).then((ok) => { if (ok) host.end(); });',
        '        }).then(async (ok) => {\n'
        '          if (!ok) return;\n'
        '          if (recorder && recorder.state === "recording") { try { await stopRecording(); } catch {} }\n'
        '          host.end();\n'
        '        });',
        1,
    )

# 9) cleanup before moxie.dispose()
if "recorder && recorder.state === \"recording\") {\n      try { recorder.dispose(); }" not in m:
    m = m.replace(
        "  moxie.dispose();",
        '  if (recorder && recorder.state === "recording") { try { recorder.dispose(); } catch {} }\n'
        '  if (mixer) { try { mixer.close(); } catch {} mixer = null; }\n'
        '  if (mixerPoll) { clearInterval(mixerPoll); mixerPoll = null; }\n'
        '  if (recordingBadgeTimer) { clearInterval(recordingBadgeTimer); recordingBadgeTimer = null; }\n'
        '  moxie.dispose();',
        1,
    )

mp.write_text(m, encoding="utf-8")
print("meeting.ts patched")
print("\nAll Stage 2 files patched.")
