"""Host-only actions. The role check happens here, on the server, for every single action.

Limit to know: video travels directly between browsers, so the server cannot force someone's microphone
off or stop their screen share. It can (and does) remove people, end the meeting, refuse screen-share
state, and send a mute request that the app obeys.
"""
from .rooms import Peer, Room
from . import store


async def handle(room: Room, sender: Peer, msg: dict) -> None:
    if sender.role != "host":
        await room.send(sender, {"type": "error", "message": "Only the host can do that."})
        return
    action = msg.get("action")
    if action == "end":
        await end_meeting(room)
        return
    target = room.peers.get(msg.get("target")) if isinstance(msg.get("target"), str) else None
    if target is None or target.role == "host":
        await room.send(sender, {"type": "error", "message": "That participant is not available."})
        return
    if action == "remove":
        if target.cid:
            room.banned.add(target.cid)
        await room.close_peer(target, 4403, "You were removed from this meeting by the host.")
    elif action == "mute":
        await room.send(target, {"type": "mute-request"})
    elif action == "allow-share":
        target.can_share = msg.get("value") is True
        if not target.can_share:
            target.sharing = False
        await room.broadcast({"type": "peer-state", "peer": target.public()})
    elif action == "set-producer":
        value = msg.get("value") is True
        target.producer = value
        target.role = "host" if store.is_host(room.id, "") else ("producer" if value else "guest")
        # role only becomes producer if the target is not already host
        if target.role == "producer":
            store.grant_producer(room.id, target.id)
        else:
            store.revoke_producer(room.id, target.id)
        await room.broadcast({"type": "peer-state", "peer": target.public()})
        await room.broadcast({"type": "role", "id": target.id, "role": target.role, "producer": target.producer})
    elif action == "producer-list":
        await room.send(sender, {"type": "producer-list", "ids": sorted(store.list_producers(room.id))})


async def end_meeting(room: Room) -> None:
    room.ended = True
    for p in list(room.peers.values()):
        await room.close_peer(p, 4410, "The host ended the meeting.")