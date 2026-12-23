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


def test_producer_assignment_persists(fresh):
    import backend.store as store
    store.create_meeting("room-assign", "tok")
    store.grant_producer("room-assign", "peer-X")
    store.grant_producer("room-assign", "peer-Y")
    assert store.list_producers("room-assign") == {"peer-X", "peer-Y"}
    store._db.close(); store.init()
    assert store.list_producers("room-assign") == {"peer-X", "peer-Y"}


def test_producer_revocation_persists(fresh):
    import backend.store as store
    store.create_meeting("room-revoke", "tok")
    store.grant_producer("room-revoke", "peer-A")
    store.revoke_producer("room-revoke", "peer-A")
    assert store.list_producers("room-revoke") == set()
    store._db.close(); store.init()
    assert store.list_producers("room-revoke") == set()


def test_producer_role_in_moxie_channel():
    from backend.moxie_channel import is_authorized, AUTHORIZED_ROLES
    class P:
        def __init__(self, role): self.role = role
    assert "producer" in AUTHORIZED_ROLES
    assert is_authorized(P("producer"))
    assert not is_authorized(P("guest"))


def test_producer_role_in_prodchat_gate():
    from backend.prodchat import _authorized
    class P:
        def __init__(self, role): self.role = role
    assert _authorized(P("host"))
    assert _authorized(P("producer"))
    assert not _authorized(P("guest"))


def test_producers_isolated_by_room(fresh):
    import backend.store as store
    store.create_meeting("room-A", "tA")
    store.create_meeting("room-B", "tB")
    store.grant_producer("room-A", "peer-1")
    assert store.list_producers("room-A") == {"peer-1"}
    assert store.list_producers("room-B") == set()


def test_host_action_set_producer_via_ws(fresh):
    """Test that host can send set-producer through the WebSocket, and it lands in the store."""
    import backend.store as store
    room_id = "ws-producer-room"
    # Create meeting with host token
    r = fresh.post("/api/rooms")
    assert r.status_code == 200
    data = r.json()
    room_id = data["roomId"]
    host_token = data["hostToken"]
    # Host connects
    with fresh.websocket_connect(f"/ws/{room_id}?name=Host&token={host_token}&cid=host1") as host_ws:
        welcome = host_ws.receive_json()
        host_id = welcome["id"]
        assert welcome["role"] == "host"
        # Guest connects
        with fresh.websocket_connect(f"/ws/{room_id}?name=Guest&token=not-a-token&cid=g1") as guest_ws:
            guest_welcome = guest_ws.receive_json()
            guest_id = guest_welcome["id"]
            # Host sends set-producer for guest
            host_ws.send_json({"type": "host", "action": "set-producer",
                               "target": guest_id, "value": True})
            # Both should receive role broadcast
            msg1 = host_ws.receive_json()
            # Might receive peer-state first, then role — drain a few
            msgs = [msg1]
            for _ in range(5):
                try:
                    msgs.append(host_ws.receive_json())
                except Exception:
                    break
                if any(m.get("type") == "role" for m in msgs):
                    break
            roles = [m for m in msgs if m.get("type") == "role"]
            assert len(roles) > 0, f"Expected role broadcast, got: {msgs}"
            assert roles[0]["role"] == "producer"
            assert roles[0]["id"] == guest_id
            # Check persistence
            assert guest_id in store.list_producers(room_id)
