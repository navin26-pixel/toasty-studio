export type MoxieStatus = "checking" | "ready" | "unavailable" | "offline";

export interface MoxieMsg { id: string; role: string; name?: string; text: string; replyTo?: string; }
export interface MoxieError { code: string; message: string; replyTo?: string | null; }
export interface MoxieListener {
  message?(m: MoxieMsg): void;
  history?(ms: MoxieMsg[]): void;
  status?(s: MoxieStatus): void;
  error?(e: MoxieError): void;
}
export interface MoxieService {
  readonly status: MoxieStatus;
  ask(text: string): string;
  refresh(): void;
  subscribe(l: MoxieListener): () => void;
}

export let moxieService: MoxieService | null = null;

const newId = (): string =>
  String(globalThis.crypto?.randomUUID?.() ?? Date.now().toString(16) + Math.random().toString(16).slice(2))
    .replace(/-/g, "").slice(0, 24);

export function connectMoxie(send: (m: object) => void) {
  const listeners = new Set<MoxieListener>();
  let status: MoxieStatus = "checking";
  const each = (fn: (l: MoxieListener) => void) => listeners.forEach(fn);

  const service: MoxieService = {
    get status() { return status; },
    ask(text: string) { const id = newId(); send({ type: "moxie", action: "ask", id, text }); return id; },
    refresh() { send({ type: "moxie", action: "status" }); send({ type: "moxie", action: "history" }); },
    subscribe(l: MoxieListener) { listeners.add(l); return () => { listeners.delete(l); }; },
  };
  moxieService = service;

  return {
    handle(msg: any): boolean {
      if (!msg || msg.type !== "moxie") return false;
      if (msg.event === "observation" || msg.event === "observations" || msg.event === "observation-error") return false;
      switch (msg.event) {
        case "message": if (msg.message) each((l) => l.message?.(msg.message as MoxieMsg)); break;
        case "history": each((l) => l.history?.(Array.isArray(msg.messages) ? (msg.messages as MoxieMsg[]) : [])); break;
        case "status": status = msg.online ? (msg.ready ? "ready" : "unavailable") : "offline"; each((l) => l.status?.(status)); break;
        case "error": each((l) => l.error?.({ code: String(msg.code), message: String(msg.message), replyTo: msg.replyTo ?? null })); break;
      }
      return true;
    },
    dispose() { listeners.clear(); if (moxieService === service) moxieService = null; },
  };
}
