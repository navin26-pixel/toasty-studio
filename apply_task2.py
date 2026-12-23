from pathlib import Path

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# ================= store.py =================
sp = S / "backend" / "store.py"
st = sp.read_text(encoding="utf-8")

if "CREATE TABLE IF NOT EXISTS prodchat" not in st:
    marker = "CREATE INDEX IF NOT EXISTS idx_producers_room ON producers(room_id);"
    add = marker + """
CREATE TABLE IF NOT EXISTS prodchat (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id TEXT NOT NULL,
  peer_id TEXT NOT NULL,
  peer_name TEXT NOT NULL,
  text TEXT NOT NULL,
  created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_prodchat_room ON prodchat(room_id, id);"""
    if marker in st:
        st = st.replace(marker, add, 1)
        sp.write_text(st, encoding="utf-8")
        print("store.py: prodchat table added")
    else:
        print("store.py WARN: producers index not found")

if "def add_prodchat" not in st:
    st = sp.read_text(encoding="utf-8")
    st += '''

def add_prodchat(room_id: str, peer_id: str, peer_name: str, text: str) -> dict:
    cur = _run(
        "INSERT INTO prodchat (room_id,peer_id,peer_name,text,created_at) VALUES (?,?,?,?,?)",
        (room_id, peer_id, peer_name, text, _now()),
    )
    return {
        "id": cur.lastrowid,
        "peerId": peer_id,
        "name": peer_name,
        "text": text,
        "createdAt": _now(),
    }


def list_prodchat(room_id: str, limit: int = 200) -> list[dict]:
    with _lock:
        rows = _db.execute(
            "SELECT id, peer_id, peer_name, text, created_at FROM prodchat "
            "WHERE room_id=? ORDER BY id DESC LIMIT ?",
            (room_id, limit),
        ).fetchall()
    rows = list(reversed(rows))
    return [
        {
            "id": r["id"],
            "peerId": r["peer_id"],
            "name": r["peer_name"],
            "text": r["text"],
            "createdAt": r["created_at"],
        }
        for r in rows
    ]
'''
    sp.write_text(st, encoding="utf-8")
    print("store.py: prodchat helpers added")
else:
    print("store.py: prodchat helpers already present")

# ================= producer.py (new) =================
pp = S / "backend" / "producer.py"
if not pp.exists():
    pp.write_text('''"""Producer-only actions. Every action is role-checked server-side.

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
''', encoding="utf-8")
    print("producer.py: created")
else:
    print("producer.py: already exists")

# ================= prodchat.py (new) =================
pcp = S / "backend" / "prodchat.py"
if not pcp.exists():
    pcp.write_text('''"""Private production chat. Only host and producer can send or receive.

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
''', encoding="utf-8")
    print("prodchat.py: created")
else:
    print("prodchat.py: already exists")

# ================= signaling.py =================
sigp = S / "backend" / "signaling.py"
sig = sigp.read_text(encoding="utf-8")

if "from . import config, host" in sig and "prodchat" not in sig.split("\n")[8]:
    sig = sig.replace(
        "from . import config, host, moxie_channel, store",
        "from . import config, host, moxie_channel, prodchat, producer, store",
        1,
    )
    print("signaling.py: imports updated")

# prodchat dispatch
if 'kind == "prodchat"' not in sig:
    sig = sig.replace(
        '            elif kind == "producer":',
        '            elif kind == "prodchat":\n'
        '                await prodchat.handle(room, room_id, peer, msg)\n'
        '            elif kind == "producer":',
        1,
    )
    print("signaling.py: prodchat dispatch added")

# producer now routes to producer.py, not host.py
if 'await producer.handle(room, peer, msg)' not in sig:
    sig = sig.replace(
        '            elif kind == "producer":\n'
        '                if peer.role not in ("host", "producer"):\n'
        '                    await room.send(peer, {"type": "error", "message": "Producer role required."})\n'
        '                    continue\n'
        '                # Producer actions: mute-request, allow-share on guests\n'
        '                if peer.role == "producer":\n'
        '                    await host.handle(room, peer, msg)',
        '            elif kind == "producer":\n'
        '                await producer.handle(room, peer, msg)',
        1,
    )
    print("signaling.py: producer now uses producer.py")

# welcome: prodchat history only for authorized
if 'welcome["prodchat"]' not in sig:
    sig = sig.replace(
        '    welcome["producers"] = sorted(store.list_producers(room_id))\n'
        '    await ws.send_json(welcome)',
        '    welcome["producers"] = sorted(store.list_producers(room_id))\n'
        '    if role in ("host", "producer") or peer.producer:\n'
        '        welcome["prodchat"] = prodchat.history_for(room_id)\n'
        '    await ws.send_json(welcome)',
        1,
    )
    print("signaling.py: welcome includes prodchat history for authorized")

sigp.write_text(sig, encoding="utf-8")

# ================= workspace.ts =================
wp = S / "frontend" / "src" / "producer" / "workspace.ts"
ws = wp.read_text(encoding="utf-8")

# Add "prodchat" to TabId type
if '"prodchat"' not in ws:
    ws = ws.replace(
        'type TabId = "people" | "chat" | "notes" | "media";',
        'type TabId = "people" | "chat" | "notes" | "media" | "prodchat";',
        1,
    )

# Extend ChatMessage to accept a source
if "type: \"prodchat\"" not in ws and "ProdchatMessage" not in ws:
    ws = ws.replace(
        'export type ChatMessage = { from: string; mine: boolean; text: string; at: number };',
        'export type ChatMessage = { from: string; mine: boolean; text: string; at: number };\n'
        'export type ProdChatMessage = { id: number; name: string; text: string; at: number; peerId: string };',
        1,
    )

# Add prodchat to TABS list (icon can reuse chat)
if 'id: "prodchat"' not in ws:
    ws = ws.replace(
        '  { id: "media", label: "Media", icon: icon.media },\n]',
        '  { id: "media", label: "Media", icon: icon.media },\n'
        '  { id: "prodchat", label: "Prod", icon: icon.chat },\n]',
        1,
    )

# Add addProdchat method to interface
if "addProdchat" not in ws:
    ws = ws.replace(
        '  addChat(msg: ChatMessage): void;\n  destroy(): void;',
        '  addChat(msg: ChatMessage): void;\n'
        '  addProdchat(msg: ProdChatMessage): void;\n'
        '  setProdchatHistory(ms: ProdChatMessage[]): void;\n'
        '  destroy(): void;',
        1,
    )

# Add prodchat pane
if "prodchatPane" not in ws:
    ws = ws.replace(
        '  notesPane.append(momentsSection, agendaSection, notesSection);',
        '  notesPane.append(momentsSection, agendaSection, notesSection);\n\n'
        '  // Production chat (host + producer only, enforced server-side)\n'
        '  const prodchatPane = panes.get("prodchat")!;\n'
        '  const prodchatLog = h("div", "chat-log", "", { role: "log", "aria-live": "polite" });\n'
        '  const prodchatEmpty = h("p", "ws-help", "Private production chat. Only host and producer can see this.");\n'
        '  prodchatLog.append(prodchatEmpty);\n'
        '  const prodchatForm = h("form", "chat-form");\n'
        '  const prodchatInput = h("input", "", "", { type: "text", placeholder: "Message production", "aria-label": "Production chat message", maxlength: "1000", autocomplete: "off" });\n'
        '  prodchatForm.append(prodchatInput, h("button", "ctl primary", "Send", { type: "submit" }));\n'
        '  prodchatForm.onsubmit = (e) => {\n'
        '    e.preventDefault();\n'
        '    const text = prodchatInput.value.trim();\n'
        '    if (!text) return;\n'
        '    prodchatInput.value = "";\n'
        '    opts.onProdchat?.(text);\n'
        '  };\n'
        '  prodchatPane.append(prodchatLog, prodchatForm);',
        1,
    )

# Add onProdchat to options type
if "onProdchat" not in ws:
    ws = ws.replace(
        'opts: { roomId: string; startedAt: number; onChat: (text: string) => void },',
        'opts: { roomId: string; startedAt: number; onChat: (text: string) => void; onProdchat?: (text: string) => void },',
        1,
    )

# Add addProdchat + setProdchatHistory + mode visibility + return
if "addProdchat(msg: ProdChatMessage)" not in ws:
    ws = ws.replace(
        '    destroy() {\n'
        '      clearInterval(interval);\n'
        '      clearTimeout(saveTimer);\n'
        '      persist(key, data);\n'
        '      root.replaceChildren();\n'
        '    },',
        '    addProdchat(msg) {\n'
        '      prodchatEmpty.remove();\n'
        '      const m = h("div", "chat-msg");\n'
        '      const meta = h("div", "chat-meta");\n'
        '      meta.append(h("span", "", msg.name), h("span", "", shortClock(msg.at)));\n'
        '      m.append(meta, h("div", "chat-text", msg.text));\n'
        '      prodchatLog.append(m);\n'
        '      while (prodchatLog.children.length > 200) prodchatLog.firstElementChild?.remove();\n'
        '      prodchatLog.scrollTop = prodchatLog.scrollHeight;\n'
        '    },\n'
        '    setProdchatHistory(ms) {\n'
        '      prodchatLog.replaceChildren();\n'
        '      if (!ms.length) prodchatLog.append(prodchatEmpty);\n'
        '      for (const m of ms) {\n'
        '        const el = h("div", "chat-msg");\n'
        '        const meta = h("div", "chat-meta");\n'
        '        meta.append(h("span", "", m.name), h("span", "", shortClock(m.at)));\n'
        '        el.append(meta, h("div", "chat-text", m.text));\n'
        '        prodchatLog.append(el);\n'
        '      }\n'
        '    },\n'
        '    destroy() {\n'
        '      clearInterval(interval);\n'
        '      clearTimeout(saveTimer);\n'
        '      persist(key, data);\n'
        '      root.replaceChildren();\n'
        '    },',
        1,
    )

# Hide prodchat tab for guests; show only for host+producer
if 'buttons.get("prodchat")!.hidden = mode === "guest"' not in ws:
    ws = ws.replace(
        '    setMode(mode) {\n'
        '      agendaSection.hidden = mode === "guest";\n'
        '      momentsSection.hidden = mode !== "producer";\n'
        '      buttons.get("media")!.hidden = mode !== "producer";\n'
        '      if (mode !== "producer" && current === "media") showTab("people");\n'
        '    },',
        '    setMode(mode) {\n'
        '      agendaSection.hidden = mode === "guest";\n'
        '      momentsSection.hidden = mode !== "producer";\n'
        '      buttons.get("media")!.hidden = mode !== "producer";\n'
        '      buttons.get("prodchat")!.hidden = mode === "guest";\n'
        '      if (mode !== "producer" && current === "media") showTab("people");\n'
        '      if (mode === "guest" && current === "prodchat") showTab("people");\n'
        '    },',
        1,
    )

wp.write_text(ws, encoding="utf-8")
print("workspace.ts: prodchat pane added")

# ================= meeting.ts =================
mp = S / "frontend" / "src" / "meeting" / "meeting.ts"
mt = mp.read_text(encoding="utf-8")

# Add onProdchat to createWorkspace call
if "onProdchat" not in mt:
    mt = mt.replace(
        'const workspace = createWorkspace($("panel"), { roomId, startedAt, onChat: sendChat });',
        'const workspace = createWorkspace($("panel"), { roomId, startedAt, onChat: sendChat, onProdchat: sendProdChat });',
        1,
    )
    print("meeting.ts: workspace gets onProdchat")

# Define sendProdChat after sendChat
if "function sendProdChat" not in mt:
    mt = mt.replace(
        '  function sendChat(text: string) {',
        '  function sendProdChat(text: string) {\n'
        '    const t = text.trim().slice(0, 1000);\n'
        '    if (!t) return;\n'
        '    send({ type: "prodchat", text: t });\n'
        '  }\n\n'
        '  function sendChat(text: string) {',
        1,
    )
    print("meeting.ts: sendProdChat added")

# Handle {type:"prodchat"} onMessage
if 'case "prodchat":' not in mt:
    mt = mt.replace(
        '      case "role": {',
        '      case "prodchat": {\n'
        '        if (m.message) {\n'
        '          workspace.addProdchat({\n'
        '            id: m.message.id,\n'
        '            name: m.message.name,\n'
        '            text: m.message.text,\n'
        '            at: m.message.createdAt,\n'
        '            peerId: m.message.peerId,\n'
        '          });\n'
        '        }\n'
        '        break;\n'
        '      }\n'
        '      case "role": {',
        1,
    )
    print("meeting.ts: prodchat handler added")

# welcome: load prodchat history if present
if 'm.prodchat' not in mt:
    mt = mt.replace(
        '        refresh();\n        break;\n      }\n      case "peer-joined":',
        '        if (Array.isArray(m.prodchat) && m.prodchat.length) {\n'
        '          workspace.setProdchatHistory(m.prodchat.map((x: any) => ({\n'
        '            id: x.id, name: x.name, text: x.text, at: x.createdAt, peerId: x.peerId,\n'
        '          })));\n'
        '        }\n'
        '        refresh();\n        break;\n      }\n      case "peer-joined":',
        1,
    )
    print("meeting.ts: prodchat history loaded on welcome")

mp.write_text(mt, encoding="utf-8")

print("\nTask 2 patches complete.")
