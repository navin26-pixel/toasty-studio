from pathlib import Path
import re

wp = Path(r"C:\Toasty-Workspace\toasty-studio\frontend\src\producer\workspace.ts")
ws = wp.read_text(encoding="utf-8")
orig = ws

# 1) Fix opts signature — add onProdchat? to the type
if "onProdchat" not in ws.split("opts:")[1].split("}")[0]:
    ws = re.sub(
        r"(opts:\s*\{[^}]*onChat:\s*\(text:\s*string\)\s*=>\s*void)",
        r"\1; onProdchat?: (text: string) => void",
        ws, count=1,
    )

# 2) Fix the Workspace interface — add addProdchat + setProdchatHistory
if "addProdchat" not in ws.split("export type Workspace")[1].split("}")[0]:
    ws = re.sub(
        r"(export type Workspace = \{[\s\S]*?addChat\(msg: ChatMessage\): void;)",
        r"\1\n  addProdchat(msg: { id: number; name: string; text: string; at: number; peerId: string }): void;\n  setProdchatHistory(ms: { id: number; name: string; text: string; at: number; peerId: string }[]): void;",
        ws, count=1,
    )

# 3) Fix the return object — add addProdchat + setProdchatHistory methods
# Find the return { ... } and insert before destroy()
if "addProdchat(msg: any)" not in ws and "addProdchat(msg)" not in ws:
    ws = ws.replace(
        "    destroy() {\n      clearInterval(interval);",
        "    addProdchat(msg: { id: number; name: string; text: string; at: number; peerId: string }) {\n"
        "      const el = document.createElement('div');\n"
        "      el.className = 'chat-msg';\n"
        "      const meta = document.createElement('div');\n"
        "      meta.className = 'chat-meta';\n"
        "      const n = document.createElement('span'); n.textContent = msg.name;\n"
        "      const t = document.createElement('span'); t.textContent = new Date(msg.at).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});\n"
        "      meta.append(n, t);\n"
        "      const text = document.createElement('div');\n"
        "      text.className = 'chat-text'; text.textContent = msg.text;\n"
        "      el.append(meta, text);\n"
        "      const log = root.querySelector('#prodchat-log') as HTMLElement | null;\n"
        "      if (log) { log.append(el); log.scrollTop = log.scrollHeight; }\n"
        "    },\n"
        "    setProdchatHistory(ms: { id: number; name: string; text: string; at: number; peerId: string }[]) {\n"
        "      const log = root.querySelector('#prodchat-log') as HTMLElement | null;\n"
        "      if (!log) return;\n"
        "      log.replaceChildren();\n"
        "      for (const m of ms) {\n"
        "        const el = document.createElement('div');\n"
        "        el.className = 'chat-msg';\n"
        "        const meta = document.createElement('div');\n"
        "        meta.className = 'chat-meta';\n"
        "        const n = document.createElement('span'); n.textContent = m.name;\n"
        "        const t = document.createElement('span'); t.textContent = new Date(m.at).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});\n"
        "        meta.append(n, t);\n"
        "        const text = document.createElement('div');\n"
        "        text.className = 'chat-text'; text.textContent = m.text;\n"
        "        el.append(meta, text);\n"
        "        log.append(el);\n"
        "      }\n"
        "    },\n"
        "    destroy() {\n      clearInterval(interval);",
        1,
    )

wp.write_text(ws, encoding="utf-8")
print("workspace.ts patched")

# Verify
ws = wp.read_text(encoding="utf-8")
print("  onProdchat in signature: " + str("onProdchat" in ws))
print("  addProdchat in Workspace: " + str("addProdchat" in ws.split("export type Workspace")[1].split("}")[0]))
print("  addProdchat in return: " + str("addProdchat(msg" in ws or "addProdchat(msg:" in ws))
