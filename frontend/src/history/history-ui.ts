/**
 * Stage 3 — post-session recording UI.
 *
 * Populates:
 *  - #history list on the home screen, reading toasty:host:<roomId> tokens
 *    from localStorage and fetching recordings for each room.
 *  - #endedRecordings when #ended becomes visible after a session.
 *
 * Uses MutationObserver so no changes to meeting.ts are needed.
 * No backend changes. Reads only from Stage 1 endpoints.
 */

import {
  listRecordings,
  recordingDownloadUrl,
  hostTokenKey,
  type RecordingMeta,
} from "../services/api";

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function formatDate(ms: number | null | undefined): string {
  if (!ms) return "";
  try {
    return new Date(ms).toLocaleString([], {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

function readHostTokens(): Array<{ roomId: string; token: string }> {
  const out: Array<{ roomId: string; token: string }> = [];
  try {
    const len = localStorage.length;
    for (let i = 0; i < len; i++) {
      const key = localStorage.key(i);
      if (!key || !key.startsWith("toasty:host:")) continue;
      const roomId = key.slice("toasty:host:".length);
      const token = localStorage.getItem(key) || "";
      if (roomId && token) out.push({ roomId, token });
    }
  } catch {
    /* storage unavailable */
  }
  return out;
}

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (className) e.className = className;
  return e;
}

function extForMime(mime: string): string {
  const m = (mime || "").toLowerCase();
  if (m.includes("webm")) return "webm";
  if (m.includes("ogg")) return "ogg";
  if (m.includes("mp4")) return "m4a";
  if (m.includes("mpeg")) return "mp3";
  return "bin";
}

function makeDownloadButton(rec: RecordingMeta, token: string): HTMLButtonElement {
  const btn = el("button", "ctl history-download");
  btn.type = "button";
  btn.textContent = "Download";
  let busy = false;
  btn.onclick = async () => {
    if (busy) return;
    busy = true;
    btn.disabled = true;
    btn.textContent = "Downloading…";
    try {
      const res = await fetch(recordingDownloadUrl(rec.recordingId, token));
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `recording-${rec.recordingId.slice(0, 8)}.${extForMime(rec.mimeType)}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      btn.textContent = "Download";
    } catch (e) {
      btn.textContent = "Retry";
      btn.title = e instanceof Error ? e.message : "Download failed";
    } finally {
      btn.disabled = false;
      busy = false;
    }
  };
  return btn;
}

function makeRecordingRow(roomId: string, token: string, rec: RecordingMeta): HTMLLIElement {
  const li = el("li", "history-item");
  const meta = el("div", "history-meta");
  const title = el("strong", "history-title");
  title.textContent = `Recording ${rec.recordingId.slice(0, 8)}`;
  const sub = el("span", "history-sub");
  const bits: string[] = [formatBytes(rec.sizeBytes)];
  const d = formatDate(rec.createdAt);
  if (d) bits.push(d);
  if (roomId) bits.push(`room ${roomId}`);
  sub.textContent = bits.join(" · ");
  meta.append(title, sub);
  li.append(meta, makeDownloadButton(rec, token));
  return li;
}

// ---------- ended screen ----------

let endedLoading = false;

function endedRoomId(): string {
  const path = location.pathname || "";
  const m = path.match(/\/r\/([A-Za-z0-9_-]+)/);
  if (m && m[1]) {
    try { localStorage.setItem("toasty:lastRoom", m[1]); } catch { /* ignore */ }
    return m[1];
  }
  try { return localStorage.getItem("toasty:lastRoom") || ""; } catch { return ""; }
}

async function loadEndedRecordings(): Promise<void> {
  if (endedLoading) return;
  const container = document.getElementById("endedRecordings");
  const endedEl = document.getElementById("ended");
  if (!container || !endedEl || endedEl.hidden) return;

  const roomId = endedRoomId();
  if (!roomId) {
    container.replaceChildren();
    const p = el("p", "muted");
    p.textContent = "No room context available.";
    container.append(p);
    return;
  }

  endedLoading = true;
  container.replaceChildren();
  const loading = el("p", "muted");
  loading.textContent = "Loading recordings…";
  container.append(loading);

  try {
    const token = localStorage.getItem(hostTokenKey(roomId)) || "";
    if (!token) {
      container.replaceChildren();
      const p = el("p", "muted");
      p.textContent = "Host token not found in this browser. Cannot show recordings.";
      container.append(p);
      return;
    }
    const data = await listRecordings(roomId, token);
    const recordings = data.recordings || [];
    container.replaceChildren();
    if (!recordings.length) {
      const p = el("p", "muted");
      p.textContent = "No recordings from this session.";
      container.append(p);
      return;
    }
    const list = el("ul", "history-list");
    for (const rec of recordings) list.append(makeRecordingRow(roomId, token, rec));
    container.append(list);
  } catch (e) {
    container.replaceChildren();
    const p = el("p", "muted");
    p.textContent = `Could not load recordings (${e instanceof Error ? e.message : "error"}).`;
    container.append(p);
  } finally {
    endedLoading = false;
  }
}

function observeEnded(): void {
  const endedEl = document.getElementById("ended");
  if (!endedEl) return;
  const obs = new MutationObserver(() => {
    if (!endedEl.hidden) void loadEndedRecordings();
  });
  obs.observe(endedEl, { attributes: true, attributeFilter: ["hidden"] });
  if (!endedEl.hidden) void loadEndedRecordings();
}

// ---------- home history ----------

let historyLoading = false;

interface HistoryRow {
  roomId: string;
  token: string;
  rec: RecordingMeta;
}

async function renderHomeHistory(): Promise<void> {
  if (historyLoading) return;
  const section = document.getElementById("history");
  const list = document.getElementById("historyList");
  if (!section || !list) return;

  const tokens = readHostTokens();
  if (!tokens.length) {
    section.hidden = true;
    list.replaceChildren();
    return;
  }

  historyLoading = true;
  list.replaceChildren();
  const loadingLi = el("li", "history-item");
  const loadingSpan = el("span", "history-sub");
  loadingSpan.textContent = "Loading recordings…";
  loadingLi.append(loadingSpan);
  list.append(loadingLi);

  try {
    const buckets = await Promise.all(
      tokens.map(async (entry) => {
        try {
          const data = await listRecordings(entry.roomId, entry.token);
          const recordings = data.recordings || [];
          return recordings.map((rec) => ({
            roomId: entry.roomId,
            token: entry.token,
            rec,
          }));
        } catch {
          return [] as HistoryRow[];
        }
      }),
    );

    const rows: HistoryRow[] = [];
    const seen = new Set<string>();
    for (const bucket of buckets) {
      for (const row of bucket) {
        const key = `${row.roomId}:${row.rec.recordingId}`;
        if (seen.has(key)) continue;
        seen.add(key);
        rows.push(row);
      }
    }
    rows.sort((a, b) => (b.rec.createdAt || 0) - (a.rec.createdAt || 0));

    list.replaceChildren();
    if (!rows.length) {
      section.hidden = true;
      return;
    }
    for (const row of rows) list.append(makeRecordingRow(row.roomId, row.token, row.rec));
    section.hidden = false;
  } finally {
    historyLoading = false;
  }
}

function observeHome(): void {
  const home = document.getElementById("home");
  if (!home) return;
  const maybeRender = () => {
    if (!home.hidden) void renderHomeHistory();
  };
  const obs = new MutationObserver(maybeRender);
  obs.observe(home, { attributes: true, attributeFilter: ["hidden"] });
  maybeRender();
}

// ---------- bootstrap ----------

function init(): void {
  const start = () => {
    observeEnded();
    observeHome();
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
}

init();
