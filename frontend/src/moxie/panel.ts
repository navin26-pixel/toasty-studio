import { h } from "../ui/dom";
import { icon } from "../media/controls";
import { moxieService } from "./moxie-service";
import type { MoxieMsg, MoxieStatus } from "./moxie-service";

const SUGGESTIONS = [
  "Suggest discussion topics for this session",
  "Summarize our conversation so far",
  "Draft an intro for this episode",
  "What should I ask next?",
];

const REPLY_TIMEOUT_MS = 45000;

const STATUS_LABEL: Record<MoxieStatus, string> = {
  checking: "Connecting",
  ready: "Connected",
  unavailable: "AI not ready",
  offline: "Offline",
};

const STATUS_HINT: Record<MoxieStatus, string> = {
  checking: "Checking the Moxie connection...",
  ready: "",
  unavailable: "Moxie is running but its AI provider is not ready.",
  offline: "The Moxie service is not running.",
};

export function createMoxiePanel(onClose: () => void): HTMLElement {
  const service = moxieService;
  const root = h("div", "moxie");

  const head = h("div", "moxie-head");
  const mark = h("span", "moxie-mark");
  mark.innerHTML = icon.spark;
  const close = h("button", "icon-btn", "", { type: "button", "aria-label": "Close Moxie" });
  close.innerHTML = icon.close;
  close.onclick = onClose;
  const badge = h("span", "soon-badge", service ? STATUS_LABEL[service.status] : "Not connected");
  head.append(mark, h("strong", "", "Moxie AI"), badge, close);

  const log = h("div", "moxie-log", "", { role: "log", "aria-live": "polite" });
  const empty = h("div", "moxie-empty");
  empty.append(
    h("p", "moxie-title", "Research and prep, right in the session"),
    h("p", "ws-help", "Ask Moxie anything about your session. This conversation is private to the host."),
  );
  const chips = h("div", "moxie-chips");
  empty.append(chips);
  log.append(empty);

  const form = h("form", "moxie-form");
  const input = h("input", "", "", { type: "text", placeholder: "Ask Moxie", "aria-label": "Message Moxie", maxlength: "500" });
  const send = h("button", "ctl primary", "Send", { type: "submit" });
  form.append(input, send);
  const note = h("p", "ws-help", service ? STATUS_HINT[service.status] : "Moxie is not connected to this meeting.");

  for (const text of SUGGESTIONS) {
    const chip = h("button", "moxie-chip", text, { type: "button" });
    chip.onclick = () => { input.value = text; input.focus(); };
    chips.append(chip);
  }

  if (!service) {
    send.disabled = true;
    send.title = "Moxie is not connected to this meeting";
  }

  const seen = new Set<string>();
  const pending = new Map<string, number>();
  let thinking: HTMLElement | null = null;

  function bubble(from: "you" | "moxie", text: string, kind?: string): HTMLElement {
    empty.remove();
    const m = h("div", "moxie-msg", text);
    m.dataset.from = from;
    if (kind) m.dataset.kind = kind;
    log.append(m);
    log.scrollTop = log.scrollHeight;
    return m;
  }

  function refreshBusy() {
    send.disabled = !service || pending.size > 0;
    if (pending.size > 0) {
      if (!thinking) {
        thinking = h("div", "moxie-msg", "Moxie is thinking...");
        thinking.dataset.from = "moxie";
        thinking.dataset.kind = "thinking";
      }
      empty.remove();
      log.append(thinking);
      log.scrollTop = log.scrollHeight;
    } else if (thinking) {
      thinking.remove();
      thinking = null;
    }
  }

  function settle(id: string) {
    const timer = pending.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      pending.delete(id);
    }
    refreshBusy();
  }

  function addMessage(m: MoxieMsg) {
    if (seen.has(m.id)) return;
    seen.add(m.id);
    bubble(m.role === "moxie" ? "moxie" : "you", m.text);
    if (m.role === "moxie" && m.replyTo) settle(m.replyTo);
    else refreshBusy();
  }

  function showError(text: string, replyTo?: string | null) {
    if (replyTo) settle(replyTo);
    bubble("moxie", text, "error");
  }

  function renderHistory(messages: MoxieMsg[]) {
    seen.clear();
    log.replaceChildren();
    if (!messages.length) log.append(empty);
    for (const m of messages) addMessage(m);
    refreshBusy();
  }

  let off = () => {};
  let wasAttached = false;
  const alive = () => {
    if (root.isConnected) { wasAttached = true; return true; }
    if (wasAttached) { off(); return false; }
    return true;
  };

  if (service) {
    off = service.subscribe({
      message: (m) => { if (alive()) addMessage(m); },
      history: (ms) => { if (alive()) renderHistory(ms); },
      error: (e) => { if (alive()) showError("Moxie could not answer: " + e.message, e.replyTo); },
      status: (s) => {
        if (!alive()) return;
        badge.textContent = STATUS_LABEL[s];
        badge.dataset.state = s;
        note.textContent = STATUS_HINT[s];
      },
    });
    service.refresh();
  }

  form.onsubmit = (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!service || !text || pending.size > 0) return;
    let id: string;
    try {
      id = service.ask(text);
    } catch {
      showError("Not connected to the meeting. Try again in a moment.");
      return;
    }
    input.value = "";
    pending.set(id, window.setTimeout(() => {
      pending.delete(id);
      showError("No answer arrived. Check that the Studio and Moxie servers are running.");
      refreshBusy();
    }, REPLY_TIMEOUT_MS));
    refreshBusy();
  };

  root.append(head, log, form, note);
  return root;
}
