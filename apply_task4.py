from pathlib import Path
import re

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# ---------- 1. Fix the broken opts: type in workspace.ts ----------
wp = S / "frontend" / "src" / "producer" / "workspace.ts"
ws = wp.read_text(encoding="utf-8")

fixed = re.sub(
    r'opts:\s*\{\s*roomId[^}]*\}(?:\s*onObserve\?:[^,;]*[;,])?',
    'opts: { roomId: string; startedAt: number; onChat: (text: string) => void; onProdchat?: (text: string) => void; onObserve?: () => void }',
    ws, count=1
)

if fixed != ws:
    wp.write_text(fixed, encoding="utf-8")
    print("workspace.ts: opts type fixed")
else:
    print("workspace.ts: opts type already correct")

# ---------- 2. Task 4 — meeting.ts producer path ----------
mp = S / "frontend" / "src" / "meeting" / "meeting.ts"
mt = mp.read_text(encoding="utf-8")
orig_mt = mt

# 2a. setProducer — send to server, don't touch producers Set or relay
if 'if (on) producers.add(id); else producers.delete(id);' in mt:
    mt = mt.replace(
        '  function setProducer(id: string, on: boolean) {\n'
        '    if (!isHost()) return;\n'
        '    if (on) producers.add(id); else producers.delete(id);\n'
        '    shareProducers();\n'
        '    refresh();\n'
        '    const who = people.get(id)?.name ?? "Participant";\n'
        '    toast(on ? `${who} is now a producer.` : `${who} is no longer a producer.`, "success");\n'
        '  }',
        '  function setProducer(id: string, on: boolean) {\n'
        '    if (!isHost()) return;\n'
        '    // Server is authoritative — it broadcasts role back, UI updates from {type:"role"}\n'
        '    send({ type: "host", action: "set-producer", target: id, value: on });\n'
        '  }',
        1,
    )
    print("meeting.ts: setProducer → server message")

# 2b. shareProducers — remove (dead after 2a) — just make it a no-op
if "function shareProducers" in mt:
    mt = re.sub(
        r'function shareProducers\([^)]*\)\s*\{[^}]*\}',
        'function shareProducers(_to?: string) { /* server drives producer state now */ }',
        mt, count=1,
    )
    print("meeting.ts: shareProducers no-op'd")

# 2c. Producer mute → server message
if 'if (myRole() === "producer") return { mute: (id) => { relay(id, { t: "mute" }); toast("Asked them to mute."); } };' in mt:
    mt = mt.replace(
        '    if (myRole() === "producer") return { mute: (id) => { relay(id, { t: "mute" }); toast("Asked them to mute."); } };',
        '    if (myRole() === "producer") return { mute: (id) => { send({ type: "producer", action: "mute", target: id }); toast("Asked them to mute."); } };',
        1,
    )
    print("meeting.ts: producer mute → server message")

# 2d. welcome.producers — populate producers Set
if 'producers.clear();' in mt and 'm.producers' not in mt:
    mt = mt.replace(
        '        producers.clear();\n        people.set(m.id, m.me);',
        '        producers.clear();\n'
        '        if (Array.isArray(m.producers)) for (const pid of m.producers) producers.add(pid);\n'
        '        people.set(m.id, m.me);',
        1,
    )
    print("meeting.ts: welcome populates producers Set")

# 2e. role handler — update producers Set
if 'case "role":' in mt and 'producers.add(m.id)' not in mt:
    mt = re.sub(
        r'(case "role":\s*\{\s*const p = people\.get\(m\.id\) as any;\s*if \(p\) \{\s*p\.role = m\.role;\s*p\.producer = m\.producer === true;\s*people\.set\(m\.id, p\);)',
        r'\1\n          if (m.producer === true || m.role === "producer") producers.add(m.id); else producers.delete(m.id);',
        mt, count=1,
    )
    print("meeting.ts: role handler updates producers Set")

# 2f. handleRelay producers handler — no-op (server drives)
if 'if (m.t === "producers") {' in mt:
    mt = re.sub(
        r'if \(m\.t === "producers"\) \{\s*if \(!fromHost \|\| isHost\(\)\) return;\s*const before = myRole\(\);\s*producers\.clear\(\);\s*m\.ids\.forEach\(\(i\) => producers\.add\(i\)\);\s*if \(before !== myRole\(\)\) toast\([^;]+\);\s*refresh\(\);\s*\}',
        'if (m.t === "producers") { /* dead: server drives producer state */ }',
        mt, count=1,
    )
    print("meeting.ts: producers relay handler no-op'd")

# 2g. Assign dialog isProducer → read from people
if 'isProducer: (id) => producers.has(id)' in mt:
    mt = mt.replace(
        'isProducer: (id) => producers.has(id),',
        'isProducer: (id) => Boolean((people.get(id) as any)?.producer),',
        1,
    )
    print("meeting.ts: isProducer reads from people")

if mt != orig_mt:
    mp.write_text(mt, encoding="utf-8")

print("\nTask 4 patches applied.")
