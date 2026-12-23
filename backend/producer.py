"""Producer-only actions. Every action is role-checked server-side.

A producer can mute-request and gate screen-share for guests.
They can do everything host can do except: end the meeting, remove participants,
set producers, and grant producer role.
"""
from .rooms import Peer, Room


ALLOWED_ACTIONS = {"mute", "allow-share"}


async def handle(room: Room, sender: Peer, msg: dict) -> None:
    if sender.role not in ("host", "producer"):
        await room.send(sender, {"type": "error", "message": "Producer role required."})
        return
    action = msg.get("action")
    if action not in ALLOWED_ACTIONS:
        await room.send(sender, {"type": "error", "message": "That action is not available to producers."})
        return
    target = room.peers.get(msg.get("target")) if isinstance(msg.get("target"), str) else None
    if target is None or target.role == "host":
        await room.send(sender, {"type": "error", "message": "That participant is not available."})
        return
    if action == "mute":
        await room.send(target, {"type": "mute-request"})
    elif action == "allow-share":
        target.can_share = msg.get("value") is True
        if not target.can_share:
            target.sharing = False
        await room.broadcast({"type": "peer-state", "peer": target.public()})
