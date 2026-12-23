"""Private production chat. Only host and producer can send or receive.

Messages are persisted. History is delivered to authorized peers only on join.
Guests never receive prodchat frames — the broadcast filter is server-side.
"""
from __future__ import annotations

from typing import Any

from . import store

MAX_TEXT_CHARS = 1000
MAX_HISTORY = 200


def _authorized(peer: Any) -> bool:
    return getattr(peer, "role", None) in ("host", "producer")


async def broadcast_authorized(room: Any, payload: dict) -> None:
    for p in [p for p in list(room.peers.values()) if _authorized(p)]:
        try:
            await room.send(p, payload)
        except Exception:
            pass


async def handle(room: Any, room_id: str, peer: Any, msg: dict) -> None:
    if not _authorized(peer):
        await room.send(peer, {"type": "error", "message": "Production chat is private to host and producer."})
        return
    text = msg.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
        await room.send(peer, {"type": "error", "message": f"Message must be 1-{MAX_TEXT_CHARS} characters."})
        return
    row = store.add_prodchat(room_id, peer.id, getattr(peer, "name", "Unknown"), text.strip())
    await broadcast_authorized(room, {"type": "prodchat", "message": row})


def history_for(room_id: str) -> list[dict]:
    return store.list_prodchat(room_id, limit=MAX_HISTORY)
