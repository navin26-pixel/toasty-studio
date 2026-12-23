from pathlib import Path
import re

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# ============ store.py ============
sp = S / "backend" / "store.py"
st = sp.read_text(encoding="utf-8")

if "CREATE TABLE IF NOT EXISTS moxie_observations" not in st:
    marker = "CREATE INDEX IF NOT EXISTS idx_prodchat_room ON prodchat(room_id, id);"
    add = marker + """
CREATE TABLE IF NOT EXISTS moxie_observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id TEXT NOT NULL,
  requested_by TEXT NOT NULL,
  requested_by_name TEXT NOT NULL,
  summary TEXT NOT NULL,
  items_json TEXT NOT NULL,
  created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_moxie_obs_room ON moxie_observations(room_id, id);"""
    if marker in st:
        st = st.replace(marker, add, 1)
        sp.write_text(st, encoding="utf-8")
        print("store.py: moxie_observations table added")
    else:
        print("store.py WARN: prodchat index not found")

if "def add_observation" not in st:
    st = sp.read_text(encoding="utf-8")
    st += '''

def add_observation(room_id: str, peer_id: str, peer_name: str,
                    summary: str, items: list) -> dict:
    import json
    now = _now()
    items_json = json.dumps(items)
    cur = _run(
        "INSERT INTO moxie_observations (room_id,requested_by,requested_by_name,summary,items_json,created_at) "
        "VALUES (?,?,?,?,?,?)",
        (room_id, peer_id, peer_name, summary, items_json, now),
    )
    return {
        "id": cur.lastrowid,
        "roomId": room_id,
        "requestedBy": peer_id,
        "requestedByName": peer_name,
        "summary": summary,
        "items": items,
        "createdAt": now,
    }


def list_observations(room_id: str, limit: int = 50) -> list:
    import json
    with _lock:
        rows = _db.execute(
            "SELECT id, room_id, requested_by, requested_by_name, summary, items_json, created_at "
            "FROM moxie_observations WHERE room_id=? ORDER BY id DESC LIMIT ?",
            (room_id, limit),
        ).fetchall()
    out = []
    for r in rows:
        try:
            items = json.loads(r["items_json"])
        except (ValueError, TypeError):
            items = []
        out.append({
            "id": r["id"],
            "roomId": r["room_id"],
            "requestedBy": r["requested_by"],
            "requestedByName": r["requested_by_name"],
            "summary": r["summary"],
            "items": items,
            "createdAt": r["created_at"],
        })
    return out
'''
    sp.write_text(st, encoding="utf-8")
    print("store.py: observation helpers added")
else:
    print("store.py: observation helpers already present")

# ============ moxie_channel.py ============
mcp = S / "backend" / "moxie_channel.py"
mc = mcp.read_text(encoding="utf-8")

if 'AUTHORIZED_ROLES = {"host"}' in mc:
    mc = mc.replace(
        'AUTHORIZED_ROLES = {"host"}  # add "producer" once the server owns that role',
        'AUTHORIZED_ROLES = {"host", "producer"}',
        1,
    )
    print("moxie_channel.py: AUTHORIZED_ROLES widened")

mc = mc.replace(
    '"Moxie is private to the host."',
    '"Moxie is private to the host and producer."',
    1,
)

if 'if action == "observations":' not in mc:
    mc = mc.replace(
        '    if action == "status":\n'
        '        status = await moxie_status()\n'
        '        return await _send(room, peer, {"type": "moxie", "event": "status", **status})',
        '    if action == "status":\n'
        '        status = await moxie_status()\n'
        '        return await _send(room, peer, {"type": "moxie", "event": "status", **status})\n'
        '    if action == "observations":\n'
        '        from . import store as _store\n'
        '        return await _send(room, peer, {"type": "moxie", "event": "observations",\n'
        '                                        "observations": _store.list_observations(room_id)})\n'
        '    if action == "observe":\n'
        '        task = asyncio.create_task(_observe(room, room_id, peer))\n'
        '        _tasks.add(task)\n'
        '        task.add_done_callback(_tasks.discard)\n'
        '        return',
        1,
    )
    print("moxie_channel.py: observe/observations actions added")

if "async def _observe(" not in mc:
    observe_fn = '''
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


'''
    if "async def handle(room: Any" in mc:
        mc = mc.replace("async def handle(room: Any", observe_fn + "async def handle(room: Any", 1)
        print("moxie_channel.py: _observe function added")
    else:
        print("moxie_channel.py WARN: handle() not found")

mcp.write_text(mc, encoding="utf-8")
print("moxie_channel.py: written")

# ============ moxie-service.ts ============
msp = S / "frontend" / "src" / "moxie" / "moxie-service.ts"
ms = msp.read_text(encoding="utf-8")

if "observation" not in ms:
    ms = re.sub(
        r'(if \(!msg \|\| msg\.type !== "moxie"\) return false;)',
        r'\1\n      if (msg.event === "observation" || msg.event === "observations" || msg.event === "observation-error") return false;',
        ms, count=1,
    )
    msp.write_text(ms, encoding="utf-8")
    print("moxie-service.ts: observation events fall through")

# ============ workspace.ts ============
wp = S / "frontend" / "src" / "producer" / "workspace.ts"
ws = wp.read_text(encoding="utf-8")

if '"observations"' not in ws.split("type TabId")[1].split(";")[0]:
    ws = ws.replace(
        'type TabId = "people" | "chat" | "notes" | "media" | "prodchat";',
        'type TabId = "people" | "chat" | "notes" | "media" | "prodchat" | "observations";',
        1,
    )
    print("workspace.ts: TabId extended")

if "export type Observation" not in ws:
    ws = ws.replace(
        'export type ProdChatMessage = { id: number; name: string; text: string; at: number; peerId: string };',
        'export type ProdChatMessage = { id: number; name: string; text: string; at: number; peerId: string };\n'
        'export type Observation = {\n'
        '  id: number;\n'
        '  roomId: string;\n'
        '  requestedBy: string;\n'
        '  requestedByName: string;\n'
        '  summary: string;\n'
        '  items: { text: string }[];\n'
        '  createdAt: number;\n'
        '};',
        1,
    )
    print("workspace.ts: Observation type added")

if "addObservation" not in ws.split("export type Workspace")[1].split("}")[0]:
    ws = re.sub(
        r'(setProdchatHistory\(ms: ProdChatMessage\[\]\): void;)',
        r'\1\n  addObservation(obs: Observation): void;\n  setObservations(list: Observation[]): void;',
        ws, count=1,
    )
    print("workspace.ts: Workspace interface extended")

if "onObserve" not in ws:
    ws = re.sub(
        r'(opts:\s*\{[^}]*onProdchat\?:[^;}]*[;}])',
        r'\1 onObserve?: () => void;',
        ws, count=1,
    )
    print("workspace.ts: opts.onObserve added")

if 'id: "observations"' not in ws:
    ws = ws.replace(
        '  { id: "prodchat", label: "Prod", icon: icon.chat },\n]',
        '  { id: "prodchat", label: "Prod", icon: icon.chat },\n  { id: "observations", label: "Obs", icon: icon.notes },\n]',
        1,
    )
    print("workspace.ts: TABS extended")

if "observationsPane" not in ws:
    obs_code = '''
  // Observations pane (host + producer only, Moxie proactive analysis)
  const observationsPane = panes.get("observations")!;
  const observeBtn = document.createElement("button");
  observeBtn.type = "button";
  observeBtn.className = "ctl primary";
  observeBtn.textContent = "Observe now";
  observeBtn.onclick = () => opts.onObserve?.();
  const obsEmpty = h("p", "ws-help", "No observations yet. Click 'Observe now' to ask Moxie for a read on the session.");
  const obsList = h("div", "chat-log", "", { role: "log", "aria-live": "polite" });
  obsList.append(obsEmpty);
  observationsPane.append(observeBtn, obsList);

  function renderObservation(obs: Observation): HTMLElement {
    const el = h("div", "chat-msg");
    const meta = h("div", "chat-meta");
    meta.append(h("span", "", obs.requestedByName),
                h("span", "", new Date(obs.createdAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })));
    el.append(meta);
    if (obs.summary) el.append(h("div", "chat-text", obs.summary));
    for (const item of obs.items) el.append(h("div", "chat-text", "• " + item.text));
    return el;
  }
'''
    ws = ws.replace(
        "  notesPane.append(momentsSection, agendaSection, notesSection);",
        "  notesPane.append(momentsSection, agendaSection, notesSection);\n" + obs_code,
        1,
    )
    print("workspace.ts: observations pane created")

if "addObservation(obs: Observation)" not in ws:
    ws = ws.replace(
        "    destroy() {\n      clearInterval(interval);",
        "    addObservation(obs: Observation) {\n"
        "      obsEmpty.remove();\n"
        "      obsList.append(renderObservation(obs));\n"
        "      obsList.scrollTop = obsList.scrollHeight;\n"
        "    },\n"
        "    setObservations(list: Observation[]) {\n"
        "      obsList.replaceChildren();\n"
        "      if (!list.length) obsList.append(obsEmpty);\n"
        "      for (const obs of list) obsList.append(renderObservation(obs));\n"
        "    },\n"
        "    destroy() {\n      clearInterval(interval);",
        1,
    )
    print("workspace.ts: addObservation/setObservations added")

if 'buttons.get("observations")!.hidden = mode === "guest"' not in ws:
    ws = ws.replace(
        '      buttons.get("prodchat")!.hidden = mode === "guest";',
        '      buttons.get("prodchat")!.hidden = mode === "guest";\n'
        '      buttons.get("observations")!.hidden = mode === "guest";',
        1,
    )
    ws = ws.replace(
        '      if (mode === "guest" && current === "prodchat") showTab("people");',
        '      if (mode === "guest" && current === "prodchat") showTab("people");\n'
        '      if (mode === "guest" && current === "observations") showTab("people");',
        1,
    )
    print("workspace.ts: observations hidden for guest")

wp.write_text(ws, encoding="utf-8")

# ============ meeting.ts ============
mp = S / "frontend" / "src" / "meeting" / "meeting.ts"
mt = mp.read_text(encoding="utf-8")

if "onObserve" not in mt:
    mt = mt.replace(
        "onProdchat: sendProdChat });",
        "onProdchat: sendProdChat, onObserve: () => send({ type: \"moxie\", action: \"observe\" }) });",
        1,
    )
    print("meeting.ts: onObserve wired")

if 'case "moxie":' not in mt:
    mt = mt.replace(
        '      case "role": {',
        '      case "moxie": {\n'
        '        if (m.event === "observation" && m.observation) {\n'
        '          workspace.addObservation(m.observation);\n'
        '        } else if (m.event === "observations") {\n'
        '          workspace.setObservations(m.observations || []);\n'
        '        } else if (m.event === "observation-error") {\n'
        '          toast(m.message || "Observation failed.", "error");\n'
        '        }\n'
        '        break;\n'
        '      }\n'
        '      case "role": {',
        1,
    )
    print("meeting.ts: moxie event case added")

mp.write_text(mt, encoding="utf-8")
print("\nTask 3 patches complete.")
