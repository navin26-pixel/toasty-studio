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


def test_authorized_roles_include_producer():
    from backend.moxie_channel import AUTHORIZED_ROLES
    assert "host" in AUTHORIZED_ROLES
    assert "producer" in AUTHORIZED_ROLES
    assert "guest" not in AUTHORIZED_ROLES


def test_is_authorized_by_role():
    from backend.moxie_channel import is_authorized
    class P:
        def __init__(self, role): self.role = role
    assert is_authorized(P("host")) is True
    assert is_authorized(P("producer")) is True
    assert is_authorized(P("guest")) is False


def test_observation_store_roundtrip(fresh):
    import backend.store as store
    store.create_meeting("obs-room", "tok")
    saved = store.add_observation("obs-room", "p1", "Alice", "Some summary",
                                   [{"text": "item 1"}, {"text": "item 2"}])
    assert saved["id"] > 0
    assert saved["summary"] == "Some summary"
    assert len(saved["items"]) == 2
    rows = store.list_observations("obs-room")
    assert len(rows) == 1
    assert rows[0]["summary"] == "Some summary"
    assert rows[0]["items"][0]["text"] == "item 1"


def test_observations_isolated_by_room(fresh):
    import backend.store as store
    store.create_meeting("room-1", "t1")
    store.create_meeting("room-2", "t2")
    store.add_observation("room-1", "p1", "Alice", "from room 1", [])
    store.add_observation("room-2", "p2", "Bob", "from room 2", [])
    assert len(store.list_observations("room-1")) == 1
    assert store.list_observations("room-1")[0]["summary"] == "from room 1"
    assert len(store.list_observations("room-2")) == 1
    assert store.list_observations("room-2")[0]["summary"] == "from room 2"


def test_observations_survive_restart(fresh):
    import backend.store as store
    store.create_meeting("persist-room", "tok")
    store.add_observation("persist-room", "p1", "Alice", "persisted", [{"text": "a"}])
    store._db.close()
    store.init()
    rows = store.list_observations("persist-room")
    assert len(rows) == 1
    assert rows[0]["summary"] == "persisted"


def test_observations_newest_first(fresh):
    import backend.store as store
    store.create_meeting("order-room", "tok")
    store.add_observation("order-room", "p1", "Alice", "first", [])
    store.add_observation("order-room", "p1", "Alice", "second", [])
    store.add_observation("order-room", "p1", "Alice", "third", [])
    rows = store.list_observations("order-room")
    assert rows[0]["summary"] == "third"
    assert rows[2]["summary"] == "first"
