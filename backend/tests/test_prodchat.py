import pytest
from fastapi.testclient import TestClient
import importlib


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    db = tmp_path / "t.db"
    rec = tmp_path / "rec"
    monkeypatch.setenv("STUDIO_DB", str(db))
    monkeypatch.setenv("STUDIO_RECORDINGS", str(rec))
    import backend.store as s
    importlib.reload(s); s.init()
    import backend.main as m
    importlib.reload(m)
    return TestClient(m.app)


def test_guest_cannot_send_prodchat(fresh):
    import backend.store as store
    room_id = "test-room-guest"
    store.create_meeting(room_id, "host-token")
    assert store.grant_producer(room_id, "producer-1") is None
    assert store.list_prodchat(room_id) == []


def test_prodchat_persists_authorized(fresh):
    import backend.store as store
    room_id = "test-room-persist"
    store.create_meeting(room_id, "host-token")
    row = store.add_prodchat(room_id, "p1", "Host", "hello prod")
    assert row["id"] > 0
    assert row["text"] == "hello prod"
    rows = store.list_prodchat(room_id)
    assert len(rows) == 1 and rows[0]["text"] == "hello prod"


def test_prodchat_isolated_by_room(fresh):
    import backend.store as store
    store.create_meeting("room-a", "tok-a")
    store.create_meeting("room-b", "tok-b")
    store.add_prodchat("room-a", "p1", "Host", "in room a")
    store.add_prodchat("room-b", "p2", "Host", "in room b")
    assert len(store.list_prodchat("room-a")) == 1
    assert store.list_prodchat("room-a")[0]["text"] == "in room a"
    assert len(store.list_prodchat("room-b")) == 1
    assert store.list_prodchat("room-b")[0]["text"] == "in room b"


def test_prodchat_survives_restart(fresh):
    import backend.store as store
    store.create_meeting("room-restart", "tok")
    store.add_prodchat("room-restart", "p1", "Host", "persisted")
    store._db.close()
    store.init()
    rows = store.list_prodchat("room-restart")
    assert len(rows) == 1 and rows[0]["text"] == "persisted"


def test_producer_list_persists(fresh):
    import backend.store as store
    store.create_meeting("room-prod", "tok")
    store.grant_producer("room-prod", "peer-A")
    store.grant_producer("room-prod", "peer-B")
    store._db.close()
    store.init()
    assert store.list_producers("room-prod") == {"peer-A", "peer-B"}
    store.revoke_producer("room-prod", "peer-A")
    assert store.list_producers("room-prod") == {"peer-B"}
