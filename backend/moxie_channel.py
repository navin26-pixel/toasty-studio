"""Private Moxie channel for one meeting.

- Authorization is decided here, on the server, from peer.role (set at join from the
  host token). Nothing the browser sends can grant access.
- Only authorized peers ever receive Moxie messages or history. Guests, public chat,
  recording and program output never see them.
- Moxie requests run as background tasks so they never block the WebSocket loop.
"""
from __future__ import annotations

import asyncio
import uuid
from collections import OrderedDict
from typing import Any

from . import security
from .moxie_bridge import MoxieBridgeError, handle_host_instruction, moxie_status

AUTHORIZED_ROLES = {"host", "producer"}
MAX_PROMPT_CHARS = 500
MAX_ID_CHARS = 64
MAX_HISTORY = 100
MAX_SEEN_IDS = 500


class _RoomChat:
    def __init__(self) -> None:
        self.turns: list[dict[str, Any]] = []
        self.seen: OrderedDict[str, None] = OrderedDict()
        self.lock = asyncio.Lock()


_chats: dict[str, _RoomChat] = {}
_tasks: set[asyncio.Task] = set()


def _chat(room_id: str) -> _RoomChat:
    chat = _chats.get(room_id)
    if chat is None:
        chat = _chats[room_id] = _RoomChat()
    return chat


def is_authorized(peer: Any) -> bool:
    return getattr(peer, "role", None) in AUTHORIZED_ROLES


async def _send(room: Any, peer: Any, payload: dict[str, Any]) -> None:
    try:
        await room.send(peer, payload)
    except Exception:
        pass


async def _send_authorized(room: Any, payload: dict[str, Any]) -> None:
    for peer in [p for p in list(room.peers.values()) if is_authorized(p)]:
        await _send(room, peer, payload)


async def _error(room: Any, peer: Any, code: str, message: str, reply_to: str | None = None) -> None:
    await _send(room, peer, {"type": "moxie", "event": "error", "code": code,
                             "message": message, "replyTo": reply_to})


def _reply_text(result: dict[str, Any]) -> str:
    parts = [str(result.get("summary") or "").strip()]
    parts += [str(i.get("text") or "").strip() for i in result.get("items", [])]
    return "\n\n".join(p for p in parts if p)


def _remember(chat: _RoomChat, turn: dict[str, Any]) -> None:
    chat.turns.append(turn)
    del chat.turns[:-MAX_HISTORY]


async def _answer(room: Any, room_id: str, chat: _RoomChat, turn: dict[str, Any]) -> None:
    async with chat.lock:
        history = list(chat.turns)
        _remember(chat, turn)
        await _send_authorized(room, {"type": "moxie", "event": "message", "message": turn})
        try:
            result = await handle_host_instruction(
                room_id=room_id, instruction=turn["text"], recent_turns=history)
            text = _reply_text(result)
            if not text:
                raise MoxieBridgeError("empty_reply", "Moxie returned an empty reply.")
        except MoxieBridgeError as error:
            await _send_authorized(room, {"type": "moxie", "event": "error", "code": error.code,
                                          "message": error.message, "replyTo": turn["id"]})
            return
        except Exception:
            await _send_authorized(room, {"type": "moxie", "event": "error", "code": "internal_error",
                                          "message": "Moxie request failed.", "replyTo": turn["id"]})
            return
        reply = {"id": f"moxie-{uuid.uuid4().hex[:12]}", "role": "moxie", "name": "Moxie",
                 "text": text, "replyTo": turn["id"]}
        _remember(chat, reply)
        await _send_authorized(room, {"type": "moxie", "event": "message", "message": reply})



async def _observe(room: Any, room_id: str, peer: Any) -> None:
    """Build context from prodchat, ask Moxie for observations, persist and broadcast."""
    from . import store as _store

    OBSERVE_INSTRUCTION = (
        "Observe this live podcast production chat and report up to 5 short "
        "observations for the production team. Each observation must be one "
        "sentence: a concrete fact, a suggested question, or a production tip. "
        "No duplicate points. Do not propose actions. Return JSON: "
        '{"summary": "one-line context", "items": [{"text": "..."}]}'
    )

    rows = _store.list_prodchat(room_id, limit=20)
    if not rows:
        await _send(room, peer, {"type": "moxie", "event": "observation-error",
                                 "code": "nothing_to_observe",
                                 "message": "No production chat yet. Start chatting first."})
        return

    turns = [{"role": "production", "text": f"[{r.get('name', '?')}] {r.get('text', '')}"}
             for r in rows]

    chat = _chat(room_id)
    async with chat.lock:
        try:
            result = await handle_host_instruction(
                room_id=room_id, instruction=OBSERVE_INSTRUCTION, recent_turns=turns)
        except MoxieBridgeError as error:
            await _send(room, peer, {"type": "moxie", "event": "observation-error",
                                     "code": error.code, "message": error.message})
            return
        except Exception:
            await _send(room, peer, {"type": "moxie", "event": "observation-error",
                                     "code": "internal_error",
                                     "message": "Observation failed."})
            return

    summary = (result.get("summary") or "").strip()
    items = result.get("items") or []
    if not summary and not items:
        await _send(room, peer, {"type": "moxie", "event": "observation-error",
                                 "code": "empty_observation",
                                 "message": "Moxie had nothing to report."})
        return

    saved = _store.add_observation(
        room_id, getattr(peer, "id", "?"), getattr(peer, "name", "?"), summary, items)
    await _send_authorized(room, {"type": "moxie", "event": "observation",
                                  "observation": saved})


async def handle(room: Any, room_id: str, peer: Any, msg: dict[str, Any]) -> None:
    if not is_authorized(peer):
        return await _error(room, peer, "forbidden", "Moxie is private to the host and producer.")
    action = msg.get("action")
    chat = _chat(room_id)
    if action == "history":
        return await _send(room, peer, {"type": "moxie", "event": "history", "messages": list(chat.turns)})
    if action == "status":
        status = await moxie_status()
        return await _send(room, peer, {"type": "moxie", "event": "status", **status})
    if action == "observations":
        from . import store as _store
        return await _send(room, peer, {"type": "moxie", "event": "observations",
                                        "observations": _store.list_observations(room_id)})
    if action in ("ask", "observe") and not security.allow(f"moxie:{room_id}", 15, 60):
        if action == "observe":
            return await _send(room, peer, {"type": "moxie", "event": "observation-error",
                                            "code": "rate_limited", "message": "Too many Moxie requests. Wait a minute."})
        mid = msg.get("id")
        return await _error(room, peer, "rate_limited", "Too many Moxie requests. Wait a minute.",
                            mid if isinstance(mid, str) else None)
    if action == "observe":
        task = asyncio.create_task(_observe(room, room_id, peer))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
        return
    if action != "ask":
        return await _error(room, peer, "unknown_action", "Unknown Moxie action.")

    mid, text = msg.get("id"), msg.get("text")
    valid = (isinstance(mid, str) and 0 < len(mid) <= MAX_ID_CHARS
             and isinstance(text, str) and 0 < len(text.strip()) <= MAX_PROMPT_CHARS)
    if not valid:
        return await _error(room, peer, "invalid_message",
                            f"Send an id and text of up to {MAX_PROMPT_CHARS} characters.",
                            mid if isinstance(mid, str) else None)
    if mid in chat.seen:
        return  # duplicate delivery (retry or reconnect): already handled
    chat.seen[mid] = None
    while len(chat.seen) > MAX_SEEN_IDS:
        chat.seen.popitem(last=False)

    turn = {"id": mid, "role": peer.role, "name": getattr(peer, "name", "Host"), "text": text.strip()}
    task = asyncio.create_task(_answer(room, room_id, chat, turn))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
