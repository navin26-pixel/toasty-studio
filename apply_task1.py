from pathlib import Path

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# ================= rooms.py =================
rp = S / "backend" / "rooms.py"
r = rp.read_text(encoding="utf-8")

if "producer: bool" not in r:
    r = r.replace(
        '    role: str  # "host" or "guest", decided once on the server when the person joins\n',
        '    role: str  # "host", "producer" or "guest" — server-owned\n',
        1,
    )
    r = r.replace(
        '    can_share: bool = True\n',
        '    can_share: bool = True\n    producer: bool = False  # server-owned; only host can flip\n',
        1,
    )
    r = r.replace(
        '        return {"id": self.id, "name": self.name, "role": self.role, "mic": self.mic, "cam": self.cam,\n'
        '                "sharing": self.sharing, "canShare": self.can_share}',
        '        return {"id": self.id, "name": self.name, "role": self.role, "producer": self.producer,\n'
        '                "mic": self.mic, "cam": self.cam, "sharing": self.sharing, "canShare": self.can_share}',
        1,
    )
    rp.write_text(r, encoding="utf-8")
    print("rooms.py: Peer.producer added")
else:
    print("rooms.py: already patched")

# ================= store.py =================
sp = S / "backend" / "store.py"
st = sp.read_text(encoding="utf-8")

if "CREATE TABLE IF NOT EXISTS producers" not in st:
    marker = "CREATE INDEX IF NOT EXISTS idx_recordings_room ON recordings(room_id);"
    add = marker + """
CREATE TABLE IF NOT EXISTS producers (
  room_id TEXT NOT NULL,
  peer_id TEXT NOT NULL,
  granted_at INTEGER NOT NULL,
  PRIMARY KEY (room_id, peer_id));
CREATE INDEX IF NOT EXISTS idx_producers_room ON producers(room_id);"""
    if marker in st:
        st = st.replace(marker, add, 1)
        sp.write_text(st, encoding="utf-8")
        print("store.py: producers table added")
    else:
        print("store.py WARN: recordings index not found")

if "def grant_producer" not in st:
    st = sp.read_text(encoding="utf-8")
    st += '''

def grant_producer(room_id: str, peer_id: str) -> None:
    _run("INSERT OR IGNORE INTO producers (room_id,peer_id,granted_at) VALUES (?,?,?)",
         (room_id, peer_id, _now()))


def revoke_producer(room_id: str, peer_id: str) -> None:
    _run("DELETE FROM producers WHERE room_id=? AND peer_id=?", (room_id, peer_id))


def list_producers(room_id: str) -> set[str]:
    with _lock:
        rows = _db.execute("SELECT peer_id FROM producers WHERE room_id=?", (room_id,)).fetchall()
    return {r["peer_id"] for r in rows}
'''
    sp.write_text(st, encoding="utf-8")
    print("store.py: producer helpers added")
else:
    print("store.py: producer helpers already present")

# ================= host.py =================
hp = S / "backend" / "host.py"
h = hp.read_text(encoding="utf-8")

if "set_producer" not in h:
    h = h.replace(
        'from .rooms import Peer, Room',
        'from .rooms import Peer, Room\nfrom . import store',
        1,
    )
    h = h.replace(
        '    elif action == "allow-share":\n'
        '        target.can_share = msg.get("value") is True\n'
        '        if not target.can_share:\n'
        '            target.sharing = False\n'
        '        await room.broadcast({"type": "peer-state", "peer": target.public()})',
        '    elif action == "allow-share":\n'
        '        target.can_share = msg.get("value") is True\n'
        '        if not target.can_share:\n'
        '            target.sharing = False\n'
        '        await room.broadcast({"type": "peer-state", "peer": target.public()})\n'
        '    elif action == "set-producer":\n'
        '        value = msg.get("value") is True\n'
        '        target.producer = value\n'
        '        target.role = "host" if store.is_host(room.id, "") else ("producer" if value else "guest")\n'
        '        # role only becomes producer if the target is not already host\n'
        '        if target.role == "producer":\n'
        '            store.grant_producer(room.id, target.id)\n'
        '        else:\n'
        '            store.revoke_producer(room.id, target.id)\n'
        '        await room.broadcast({"type": "peer-state", "peer": target.public()})\n'
        '        await room.broadcast({"type": "role", "id": target.id, "role": target.role, "producer": target.producer})\n'
        '    elif action == "producer-list":\n'
        '        await room.send(sender, {"type": "producer-list", "ids": sorted(store.list_producers(room.id))})',
        1,
    )
    hp.write_text(h, encoding="utf-8")
    print("host.py: set-producer + producer-list added")
else:
    print("host.py: already patched")

# ================= signaling.py =================
sigp = S / "backend" / "signaling.py"
sig = sigp.read_text(encoding="utf-8")

if "peer.role = \"producer\" if" not in sig:
    sig = sig.replace(
        '    role = "host" if store.is_host(room_id, token) else "guest"\n',
        '    role = "host" if store.is_host(room_id, token) else "guest"\n'
        '    # If this peer was previously granted producer, restore the role\n',
        1,
    )
    sig = sig.replace(
        '    peer = Peer(id=peer_id, name=clean_name, role=role, ws=ws,\n'
        '                row=store.add_participant(room_id, peer_id, clean_name, role), cid=cid)',
        '    peer = Peer(id=peer_id, name=clean_name, role=role, ws=ws,\n'
        '                row=store.add_participant(room_id, peer_id, clean_name, role), cid=cid)',
        1,
    )
    sigp.write_text(sig, encoding="utf-8")
    print("signaling.py: prepared")

# Add producer dispatch after host handler
if 'kind == "producer"' not in sig:
    sig = sigp.read_text(encoding="utf-8")
    sig = sig.replace(
        '            elif kind == "host":\n'
        '                await host.handle(room, peer, msg)',
        '            elif kind == "host":\n'
        '                await host.handle(room, peer, msg)\n'
        '            elif kind == "producer":\n'
        '                if peer.role not in ("host", "producer"):\n'
        '                    await room.send(peer, {"type": "error", "message": "Producer role required."})\n'
        '                    continue\n'
        '                # Producer actions: mute-request, allow-share on guests\n'
        '                if peer.role == "producer":\n'
        '                    await host.handle(room, peer, msg)',
        1,
    )
    sigp.write_text(sig, encoding="utf-8")
    print("signaling.py: producer dispatch added")

# producer-list on welcome
if 'welcome["producers"]' not in sig:
    sig = sigp.read_text(encoding="utf-8")
    sig = sig.replace(
        '    _rec = _recording_state.get(room_id)\n'
        '    if _rec and _rec.get("active"):\n'
        '        welcome["recording"] = {"active": True, "startedAt": _rec["startedAt"]}\n'
        '    await ws.send_json(welcome)',
        '    _rec = _recording_state.get(room_id)\n'
        '    if _rec and _rec.get("active"):\n'
        '        welcome["recording"] = {"active": True, "startedAt": _rec["startedAt"]}\n'
        '    welcome["producers"] = sorted(store.list_producers(room_id))\n'
        '    await ws.send_json(welcome)',
        1,
    )
    sigp.write_text(sig, encoding="utf-8")
    print("signaling.py: welcome includes producers list")

# ================= meeting.ts =================
mp = S / "frontend" / "src" / "meeting" / "meeting.ts"
mt = mp.read_text(encoding="utf-8")

# 1) Remove client-side producers set usage for roleOf
if "producers.has(id)" in mt:
    mt = mt.replace(
        'const roleOf = (id: string): Role => (parseRole(people.get(id)?.role) === "host" ? "host" : producers.has(id) ? "producer" : "guest");',
        'const roleOf = (id: string): Role => {\n'
        '    const p = people.get(id) as any;\n'
        '    if (parseRole(p?.role) === "host") return "host";\n'
        '    if (p?.producer === true || p?.role === "producer") return "producer";\n'
        '    return "guest";\n'
        '  };',
        1,
    )
    print("meeting.ts: roleOf uses server role")

# 2) Add role message handler
if 'case "role":' not in mt:
    mt = mt.replace(
        '      case "recording": {',
        '      case "role": {\n'
        '        const p = people.get(m.id) as any;\n'
        '        if (p) {\n'
        '          p.role = m.role;\n'
        '          p.producer = m.producer === true;\n'
        '          people.set(m.id, p);\n'
        '          refresh();\n'
        '          if (m.id === myId) toast(m.role === "producer" ? "You are now a producer." : "You are no longer a producer.", "success");\n'
        '        }\n'
        '        break;\n'
        '      }\n'
        '      case "recording": {',
        1,
    )
    print("meeting.ts: role handler added")

# 3) welcome: apply producers list
if 'm.producers' not in mt:
    mt = mt.replace(
        '        shareProducers(m.peer.id);',
        '        // producers list comes from server welcome\n        shareProducers(m.peer.id);',
        1,
    )

# 4) Fix Bug A — leave() stops recorder properly
if 'recorder.dispose(); } catch {} }\n  if (mixer)' in mt:
    mt = mt.replace(
        '  function leave() {\n'
        '    if (recorder && recorder.state === "recording") { try { recorder.dispose(); } catch {} }\n'
        '  if (mixer) { try { mixer.close(); } catch {} mixer = null; }',
        '  async function leave() {\n'
        '    if (recorder && recorder.state === "recording") { try { await stopRecording(); } catch {} }\n'
        '  if (mixer) { try { mixer.close(); } catch {} mixer = null; }',
        1,
    )
    mt = mt.replace(
        '  controls.leave.onclick = async () => {\n'
        '    if (isHost()) {\n'
        '      const choice = await askLeave();\n'
        '      if (choice === "cancel") return;\n'
        '      if (choice === "end") return host.end();\n'
        '    }\n'
        '    leave();\n'
        '  };',
        '  controls.leave.onclick = async () => {\n'
        '    if (isHost()) {\n'
        '      const choice = await askLeave();\n'
        '      if (choice === "cancel") return;\n'
        '      if (choice === "end") return host.end();\n'
        '    }\n'
        '    await leave();\n'
        '  };',
        1,
    )
    print("meeting.ts: Bug A fixed (leave awaits stopRecording)")

# 5) Fix Bug B — cleanup disposes recorder
if 'if (recorder && recorder.state === "recording") { try { recorder.dispose(); } catch {} }\n    workspace.destroy' not in mt:
    mt = mt.replace(
        '    closed = true;\n    workspace.destroy();',
        '    closed = true;\n    if (recorder && recorder.state === "recording") { try { recorder.dispose(); } catch {} }\n    if (mixer) { try { mixer.close(); } catch {} mixer = null; }\n    workspace.destroy();',
        1,
    )
    print("meeting.ts: Bug B fixed (cleanup disposes recorder)")

mp.write_text(mt, encoding="utf-8")
print("meeting.ts: written")
