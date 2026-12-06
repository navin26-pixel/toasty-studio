import asyncio
from types import SimpleNamespace

import pytest

from backend import moxie_channel as ch
from backend.moxie_bridge import MoxieBridgeError


class FakeRoom:
    def __init__(self, *peers):
        self.peers = {p.id: p for p in peers}
        self.sent = []

    async def send(self, peer, payload):
        self.sent.append((peer.id, payload))

    def got(self, peer_id):
        return [p for pid, p in self.sent if pid == peer_id]


def make_peer(pid, role):
    return SimpleNamespace(id=pid, name=pid.title(), role=role)


def ask(mid, text):
    return {"type": "moxie", "action": "ask", "id": mid, "text": text}


HISTORY = {"type": "moxie", "action": "history"}
STATUS = {"type": "moxie", "action": "status"}


def run(room, who, *msgs, room_id="r1"):
    async def go():
        for m in msgs:
            await ch.handle(room, room_id, who, m)
        if ch._tasks:
            await asyncio.gather(*list(ch._tasks))
    asyncio.run(go())


@pytest.fixture(autouse=True)
def _reset():
    ch._chats.clear()
    ch._tasks.clear()


@pytest.fixture
def stub(monkeypatch):
    calls = []

    async def fake(*, room_id, instruction, recent_turns=None, transport=None):
        calls.append({"room_id": room_id, "instruction": instruction, "recent_turns": recent_turns})
        return {"request_id": "r", "session_id": room_id, "summary": f"echo: {instruction}", "items": []}

    monkeypatch.setattr(ch, "handle_host_instruction", fake)
    return calls


def test_host_gets_reply_and_guest_sees_nothing(stub):
    host, guest = make_peer("h", "host"), make_peer("g", "guest")
    room = FakeRoom(host, guest)
    run(room, host, ask("m1", "hello"))
    texts = [p["message"]["text"] for p in room.got("h") if p["event"] == "message"]
    assert texts == ["hello", "echo: hello"]
    assert room.got("g") == []


def test_guest_is_refused_everything(stub):
    host, guest = make_peer("h", "host"), make_peer("g", "guest")
    room = FakeRoom(host, guest)
    run(room, guest, ask("m1", "hello"), HISTORY, STATUS)
    assert stub == []
    assert [p["code"] for p in room.got("g")] == ["forbidden"] * 3
    assert room.got("h") == []


def test_duplicate_id_is_processed_once(stub):
    host = make_peer("h", "host")
    room = FakeRoom(host)
    run(room, host, ask("m1", "hello"), ask("m1", "hello"))
    assert len(stub) == 1


def test_context_carries_previous_turns(stub):
    host = make_peer("h", "host")
    run(FakeRoom(host), host, ask("m1", "first"), ask("m2", "second"))
    sent = [(t["role"], t["text"]) for t in stub[1]["recent_turns"]]
    assert sent == [("host", "first"), ("moxie", "echo: first")]


def test_provider_failure_is_reported_honestly(monkeypatch):
    async def boom(**kw):
        raise MoxieBridgeError("moxie_offline", "Moxie service is not reachable.")

    monkeypatch.setattr(ch, "handle_host_instruction", boom)
    host = make_peer("h", "host")
    room = FakeRoom(host)
    run(room, host, ask("m1", "hello"))
    errors = [p for p in room.got("h") if p["event"] == "error"]
    assert errors[0]["code"] == "moxie_offline" and errors[0]["replyTo"] == "m1"


@pytest.mark.parametrize("bad", [
    {"action": "ask", "text": "hi"},
    {"action": "ask", "id": "m1"},
    {"action": "ask", "id": "m1", "text": "   "},
    {"action": "ask", "id": "m1", "text": "x" * 501},
    {"action": "ask", "id": "x" * 65, "text": "hi"},
    {"action": "ask", "id": 5, "text": "hi"},
])
def test_invalid_ask_is_rejected(stub, bad):
    host = make_peer("h", "host")
    room = FakeRoom(host)
    run(room, host, {"type": "moxie", **bad})
    assert stub == []
    assert [p["code"] for p in room.got("h")] == ["invalid_message"]


def test_history_returns_conversation_once(stub):
    host = make_peer("h", "host")
    room = FakeRoom(host)
    run(room, host, ask("m1", "hello"))
    run(room, host, HISTORY)
    history = [p for p in room.got("h") if p["event"] == "history"][0]["messages"]
    assert [m["text"] for m in history] == ["hello", "echo: hello"]


def test_revoked_peer_loses_access_immediately(stub):
    host = make_peer("h", "host")
    room = FakeRoom(host)
    run(room, host, ask("m1", "hello"))
    host.role = "guest"
    room.sent.clear()
    run(room, host, HISTORY, ask("m2", "again"))
    assert [p["code"] for p in room.got("h")] == ["forbidden", "forbidden"]
    assert len(stub) == 1
