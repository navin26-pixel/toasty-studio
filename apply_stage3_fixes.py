from pathlib import Path
import re

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# --- Fix 1: persist last room id ---
hp = S / "frontend" / "src" / "history" / "history-ui.ts"
h = hp.read_text(encoding="utf-8")
orig = h

if "toasty:lastRoom" not in h:
    h = h.replace(
        'function endedRoomId(): string {\n'
        '  const path = location.pathname || "";\n'
        '  const m = path.match(/\\/r\\/([A-Za-z0-9_-]+)/);\n'
        '  if (m && m[1]) return m[1];\n'
        '  return "";\n'
        '}',
        'function endedRoomId(): string {\n'
        '  const path = location.pathname || "";\n'
        '  const m = path.match(/\\/r\\/([A-Za-z0-9_-]+)/);\n'
        '  if (m && m[1]) {\n'
        '    try { localStorage.setItem("toasty:lastRoom", m[1]); } catch { /* ignore */ }\n'
        '    return m[1];\n'
        '  }\n'
        '  try { return localStorage.getItem("toasty:lastRoom") || ""; } catch { return ""; }\n'
        '}',
        1,
    )

if h != orig:
    hp.write_text(h, encoding="utf-8")
    print("history-ui.ts: lastRoom persistence added")
else:
    print("history-ui.ts: lastRoom already present or pattern mismatch")

# --- Fix 2: Safari / MediaRecorder compat hint ---
rp = S / "frontend" / "src" / "media" / "recorder.ts"
r = rp.read_text(encoding="utf-8")
orig = r

if "recorder-compat-hint" not in r:
    r = r.replace(
        'function pickMime(): string {',
        'function detectUnsupported(): string | null {\n'
        '  if (typeof MediaRecorder === "undefined") return "Recording is not supported in this browser.";\n'
        '  const ua = navigator.userAgent || "";\n'
        '  const isSafari = /Safari\\//.test(ua) && !/Chrome\\//.test(ua);\n'
        '  if (isSafari) return "Safari recording uses MP4 — playback works but WebM mixing may be unreliable. Chrome, Edge or Firefox are recommended.";\n'
        '  return null;\n'
        '}\n\n'
        'function pickMime(): string {',
        1,
    )

    r = r.replace(
        '  function start(stream: MediaStream): void {\n'
        '    if (state === "recording") return;\n',
        '  function start(stream: MediaStream): void {\n'
        '    if (state === "recording") return;\n'
        '    const hint = detectUnsupported();\n'
        '    if (hint) { state = "error"; errorCb?.(hint); return; }\n',
        1,
    )

if r != orig:
    rp.write_text(r, encoding="utf-8")
    print("recorder.ts: browser compatibility hint added")
else:
    print("recorder.ts: compat hint already present or pattern mismatch")
