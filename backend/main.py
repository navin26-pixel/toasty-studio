"""Toasty Studio server: routes and wiring only.

rooms.py: who is connected now   host.py: host-only actions   signaling.py: the WebSocket
store.py: saved records          config.py: settings
Run from the project folder:  uvicorn backend.main:app --port 8000
"""
import asyncio
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, WebSocket, UploadFile, File, Query, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, rooms, security, signaling, store


@asynccontextmanager
async def lifespan(_app):
    async def periodic_backup():
        while True:
            await asyncio.sleep(config.BACKUP_EVERY_SECONDS)
            await asyncio.to_thread(store.backup)
    task = asyncio.create_task(periodic_backup())
    yield
    task.cancel()


app = FastAPI(title="Toasty Studio", lifespan=lifespan)
store.init()
security.install_log_redaction()


@app.get("/api/health")
def health():
    return {"ok": True, "rooms": len(rooms.rooms)}


@app.get("/api/config")
def get_config():
    return {"iceServers": config.ice_servers(), "maxPeers": config.MAX_PEERS,
            "inviteRequired": bool(security.invite_code())}


@app.post("/api/rooms", dependencies=[Depends(security.require_invite)])
def create_room():
    room_id = secrets.token_urlsafe(6).replace("_", "x").replace("-", "y")
    host_token = secrets.token_urlsafe(16)
    store.create_meeting(room_id, host_token)
    rooms.create_room(room_id)
    return {"roomId": room_id, "hostToken": host_token}


@app.get("/api/rooms/{room_id}")
def room_info(room_id: str):
    room = rooms.get_room(room_id)
    if not room:
        return JSONResponse({"error": "Meeting not found."}, status_code=404)
    if room.ended:
        return JSONResponse({"error": "This meeting has ended."}, status_code=410)
    return {"roomId": room_id, "peers": len(room.peers)}


@app.get("/api/rooms/{room_id}/report")
def room_report(room_id: str, token: str = ""):
    if not store.is_host(room_id, token):
        return JSONResponse({"error": "Only the host can view the report."}, status_code=403)
    return store.report(room_id)


@app.websocket("/ws/{room_id}")
async def ws_room(ws: WebSocket, room_id: str, name: str = "Guest", token: str = "", cid: str = ""):
    await signaling.room_socket(ws, room_id, name, token, cid)


if config.DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = (config.DIST / path).resolve()
        inside = config.DIST.resolve() in f.parents
        return FileResponse(f if path and inside and f.is_file() else config.DIST / "index.html")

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
