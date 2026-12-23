from pathlib import Path

mp = Path(r"C:\Toasty-Workspace\toasty-studio\backend\main.py")
m = mp.read_text(encoding="utf-8")

# --- imports ---
if "HTTPException" not in m or "UploadFile" not in m:
    lines = m.split("\n")
    for i, line in enumerate(lines[:60]):
        if line.strip().startswith("from fastapi import"):
            need = []
            for name in ("UploadFile", "File", "Query", "HTTPException"):
                if name not in line:
                    need.append(name)
            if need:
                if "import (" in line:
                    for j in range(i+1, min(i+40, len(lines))):
                        if lines[j].strip() == ")":
                            for k, n in enumerate(need):
                                lines.insert(j+k, f"    {n},")
                            break
                else:
                    lines[i] = line.rstrip() + ", " + ", ".join(need)
            break
    m = "\n".join(lines)

if "FileResponse" not in m:
    lines = m.split("\n")
    for i, line in enumerate(lines[:60]):
        if line.startswith("from fastapi import"):
            lines.insert(i+1, "from fastapi.responses import FileResponse")
            break
    m = "\n".join(lines)

# --- recording routes + reorder at end ---
if "/api/rooms/{room_id}/recordings" not in m:
    m += '''

MAX_RECORDING_BYTES = 500 * 1024 * 1024
_RECORDING_CHUNK = 1024 * 1024
_ALLOWED_AUDIO_MIMES = {
    "audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "video/webm",
}


def _base_mime(mime):
    return (mime or "").split(";")[0].strip().lower() or "application/octet-stream"


def _ext_for(base_mime):
    return {
        "audio/webm": ".webm", "video/webm": ".webm",
        "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/mpeg": ".mp3",
    }.get(base_mime, ".bin")


async def _read_capped(file, max_bytes):
    chunks = []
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
    peer_id: str = Query(None),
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


def _reorder_recording_routes_before_spa():
    """Move /recordings routes above the SPA catch-all so they aren't shadowed."""
    routes = app.router.routes
    rec_idxs = [i for i, r in enumerate(routes) if hasattr(r, "path") and "/recordings" in r.path]
    if not rec_idxs:
        return
    spa_idxs = [i for i, r in enumerate(routes) if hasattr(r, "path") and r.path == "/{path:path}"]
    if not spa_idxs:
        return
    first_rec = min(rec_idxs)
    first_spa = min(spa_idxs)
    if first_rec > first_spa:
        rec_routes = [routes[i] for i in rec_idxs]
        for i in reversed(rec_idxs):
            routes.pop(i)
        first_spa = next(i for i, r in enumerate(routes) if hasattr(r, "path") and r.path == "/{path:path}")
        for r in rec_routes:
            routes.insert(first_spa, r)


_reorder_recording_routes_before_spa()
'''

mp.write_text(m, encoding="utf-8")
print("main.py patched — recording routes + reorder at import time")
