from pathlib import Path

# ---------- store.py ----------
sp = Path(r"C:\Toasty-Workspace\toasty-studio\backend\store.py")
s = sp.read_text(encoding="utf-8")

if "RECORDINGS_DIR" not in s:
    target = 'DB_PATH = Path(os.getenv("STUDIO_DB", Path(__file__).resolve().parent / "data" / "studio.db"))'
    if target in s:
        s = s.replace(
            target,
            target + '\nRECORDINGS_DIR = Path(os.getenv("STUDIO_RECORDINGS", str(DB_PATH.parent / "recordings")))',
            1,
        )
    else:
        # fallback: insert after first Path() call
        lines = s.split("\n")
        for i, line in enumerate(lines):
            if "DB_PATH" in line and "Path(" in line:
                lines.insert(i + 1, 'RECORDINGS_DIR = Path(os.getenv("STUDIO_RECORDINGS", str(DB_PATH.parent / "recordings")))')
                break
        s = "\n".join(lines)

if "CREATE TABLE IF NOT EXISTS recordings" not in s:
    marker = "CREATE INDEX IF NOT EXISTS idx_speak_part ON speaking(participant_id);"
    add = marker + """
CREATE TABLE IF NOT EXISTS recordings (
  id TEXT PRIMARY KEY,
  room_id TEXT NOT NULL,
  filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  uploader_peer_id TEXT);
CREATE INDEX IF NOT EXISTS idx_recordings_room ON recordings(room_id);"""
    if marker in s:
        s = s.replace(marker, add, 1)

if "RECORDINGS_DIR.mkdir" not in s:
    anchor = "DB_PATH.parent.mkdir(parents=True, exist_ok=True)"
    if anchor in s:
        s = s.replace(
            anchor,
            anchor + "\n    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)",
            1,
        )

if "def create_recording" not in s:
    s += '''

def recording_dir_for(room_id: str) -> Path:
    d = RECORDINGS_DIR / room_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def create_recording(room_id: str, recording_id: str, filename: str, mime_type: str,
                     size_bytes: int, uploader_peer_id: str | None = None) -> None:
    _run(
        "INSERT INTO recordings (id,room_id,filename,mime_type,size_bytes,created_at,uploader_peer_id) "
        "VALUES (?,?,?,?,?,?,?)",
        (recording_id, room_id, filename, mime_type, size_bytes, _now(), uploader_peer_id),
    )


def list_recordings(room_id: str) -> list[dict]:
    with _lock:
        rows = _db.execute(
            "SELECT id, room_id, filename, mime_type, size_bytes, created_at, uploader_peer_id "
            "FROM recordings WHERE room_id=? ORDER BY created_at DESC",
            (room_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_recording(recording_id: str) -> dict | None:
    with _lock:
        row = _db.execute("SELECT * FROM recordings WHERE id=?", (recording_id,)).fetchone()
    return dict(row) if row else None


def delete_recording(recording_id: str) -> None:
    _run("DELETE FROM recordings WHERE id=?", (recording_id,))
'''
sp.write_text(s, encoding="utf-8")
print("store.py patched")

# ---------- main.py ----------
mp = Path(r"C:\Toasty-Workspace\toasty-studio\backend\main.py")
m = mp.read_text(encoding="utf-8")

if "UploadFile" not in m:
    if "from fastapi import" in m:
        lines = m.split("\n")
        for i, line in enumerate(lines):
            if line.startswith("from fastapi import"):
                lines[i] = line.rstrip() + ", UploadFile, File, Query"
                break
        m = "\n".join(lines)
    else:
        m = "from fastapi import UploadFile, File, Query\n" + m

if "FileResponse" not in m:
    lines = m.split("\n")
    inserted = False
    for i, line in enumerate(lines):
        if line.startswith("from fastapi import"):
            lines.insert(i + 1, "from fastapi.responses import FileResponse")
            inserted = True
            break
    if not inserted:
        m = "from fastapi.responses import FileResponse\n" + m
    else:
        m = "\n".join(lines)

if "/api/rooms/{room_id}/recordings" not in m:
    m += '''

MAX_RECORDING_BYTES = 500 * 1024 * 1024
_RECORDING_CHUNK = 1024 * 1024
_ALLOWED_AUDIO_MIMES = {
    "audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "video/webm",
}


def _base_mime(mime: str | None) -> str:
    return (mime or "").split(";")[0].strip().lower() or "application/octet-stream"


def _ext_for(base_mime: str) -> str:
    return {
        "audio/webm": ".webm", "video/webm": ".webm",
        "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/mpeg": ".mp3",
    }.get(base_mime, ".bin")


async def _read_capped(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_RECORDING_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail=f"recording exceeds {max_bytes} bytes")
        chunks.append(chunk)
    if total == 0:
        raise HTTPException(status_code=400, detail="empty upload")
    return b"".join(chunks)


@app.post("/api/rooms/{room_id}/recordings")
async def upload_recording(
    room_id: str,
    token: str = Query(...),
    file: UploadFile = File(...),
    peer_id: str | None = Query(None),
):
    import uuid
    if not store.meeting_exists(room_id):
        raise HTTPException(status_code=404, detail="room not found")
    if not store.is_host(room_id, token):
        raise HTTPException(status_code=403, detail="only the host may upload recordings")

    base_mime = _base_mime(file.content_type)
    if base_mime not in _ALLOWED_AUDIO_MIMES:
        raise HTTPException(status_code=415, detail=f"unsupported media type: {base_mime or 'none'}")

    data = await _read_capped(file, MAX_RECORDING_BYTES)

    recording_id = uuid.uuid4().hex[:16]
    ext = _ext_for(base_mime)
    filename = f"{recording_id}{ext}"

    rdir = store.recording_dir_for(room_id)
    fpath = rdir / filename

    try:
        fpath.write_bytes(data)
    except OSError:
        raise HTTPException(status_code=500, detail="could not save recording")

    try:
        store.create_recording(
            room_id=room_id,
            recording_id=recording_id,
            filename=filename,
            mime_type=file.content_type or base_mime,
            size_bytes=len(data),
            uploader_peer_id=peer_id,
        )
    except Exception:
        try:
            fpath.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail="could not save recording metadata")

    rec = store.get_recording(recording_id)
    return {
        "recordingId": rec["id"],
        "roomId": rec["room_id"],
        "mimeType": rec["mime_type"],
        "sizeBytes": rec["size_bytes"],
        "createdAt": rec["created_at"],
    }


@app.get("/api/rooms/{room_id}/recordings")
async def list_recordings_endpoint(room_id: str, token: str = Query(...)):
    if not store.meeting_exists(room_id):
        raise HTTPException(status_code=404, detail="room not found")
    if not store.is_host(room_id, token):
        raise HTTPException(status_code=403, detail="only the host may list recordings")
    return {
        "recordings": [
            {
                "recordingId": r["id"],
                "mimeType": r["mime_type"],
                "sizeBytes": r["size_bytes"],
                "createdAt": r["created_at"],
                "uploaderPeerId": r["uploader_peer_id"],
            }
            for r in store.list_recordings(room_id)
        ]
    }


@app.get("/api/recordings/{recording_id}")
async def download_recording(recording_id: str, token: str = Query(...)):
    from pathlib import Path as _P
    rec = store.get_recording(recording_id)
    if not rec:
        raise HTTPException(status_code=404, detail="recording not found")
    if not store.is_host(rec["room_id"], token):
        raise HTTPException(status_code=403, detail="only the host may download recordings")
    fpath = store.RECORDINGS_DIR / rec["room_id"] / rec["filename"]
    if not fpath.exists():
        raise HTTPException(status_code=410, detail="recording file missing")
    return FileResponse(
        path=str(fpath),
        media_type=rec["mime_type"],
        filename=f"recording-{recording_id}{_P(rec['filename']).suffix}",
    )
'''
mp.write_text(m, encoding="utf-8")
print("main.py patched")
