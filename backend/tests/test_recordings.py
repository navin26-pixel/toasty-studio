import io
import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch, tmp_path):
    db_file = tmp_path / "studio_test.db"
    rec_dir = tmp_path / "recordings"
    monkeypatch.setenv("STUDIO_DB", str(db_file))
    monkeypatch.setenv("STUDIO_RECORDINGS", str(rec_dir))

    import backend.store as store_mod
    importlib.reload(store_mod)
    store_mod.init()

    import backend.main as main_mod
    importlib.reload(main_mod)

    with TestClient(main_mod.app) as c:
        yield c

    if getattr(store_mod, "_db", None) is not None:
        store_mod._db.close()


@pytest.fixture
def room(client):
    r = client.post("/api/rooms")
    assert r.status_code == 200, r.text
    return r.json()


def _upload(client, room, data=b"fake audio bytes", mime="audio/webm", name="test.webm", token=None):
    return client.post(
        f"/api/rooms/{room['roomId']}/recordings?token={token or room['hostToken']}",
        files={"file": (name, io.BytesIO(data), mime)},
    )


def test_upload_and_download_roundtrip(client, room):
    data = b"0123456789" * 100
    r = _upload(client, room, data=data)
    assert r.status_code == 200, r.text
    body = r.json()
    rid = body["recordingId"]
    assert body["sizeBytes"] == len(data)
    assert body["roomId"] == room["roomId"]

    r = client.get(f"/api/recordings/{rid}?token={room['hostToken']}")
    assert r.status_code == 200
    assert r.content == data


def test_list_shows_upload(client, room):
    r = _upload(client, room)
    assert r.status_code == 200
    rid = r.json()["recordingId"]
    r = client.get(f"/api/rooms/{room['roomId']}/recordings?token={room['hostToken']}")
    assert r.status_code == 200
    ids = [rec["recordingId"] for rec in r.json()["recordings"]]
    assert rid in ids


def test_upload_requires_host_token(client, room):
    r = _upload(client, room, token="wrong-token")
    assert r.status_code == 403


def test_list_requires_host_token(client, room):
    _upload(client, room)
    r = client.get(f"/api/rooms/{room['roomId']}/recordings?token=wrong")
    assert r.status_code == 403


def test_download_requires_host_token(client, room):
    r = _upload(client, room)
    rid = r.json()["recordingId"]
    r = client.get(f"/api/recordings/{rid}?token=wrong")
    assert r.status_code == 403


def test_upload_missing_room(client):
    r = client.post(
        "/api/rooms/does-not-exist/recordings?token=any",
        files={"file": ("x.webm", io.BytesIO(b"data"), "audio/webm")},
    )
    assert r.status_code == 404


def test_upload_rejects_unknown_mime(client, room):
    r = _upload(client, room, mime="application/octet-stream", name="x.bin")
    assert r.status_code == 415


def test_upload_rejects_empty(client, room):
    r = _upload(client, room, data=b"")
    assert r.status_code == 400


def test_download_unknown_id(client, room):
    r = client.get(f"/api/recordings/nonexistent-id?token={room['hostToken']}")
    assert r.status_code == 404


def test_persistence_across_restart(client, room):
    data = b"survives restart"
    r = _upload(client, room, data=data)
    rid = r.json()["recordingId"]
    import backend.store as store_mod
    store_mod._db.close()
    store_mod.init()
    r = client.get(f"/api/recordings/{rid}?token={room['hostToken']}")
    assert r.status_code == 200
    assert r.content == data
