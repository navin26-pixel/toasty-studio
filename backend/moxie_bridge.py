"""Bridge: Studio private Host+Producer channel -> Moxie local HTTP service.

Rules enforced here:
- Consent is built server-side. Never read from the browser.
- Only the private Moxie chat uses this path. No transcript, no meeting content.
- Replies go only to the private Host+Producer channel. `audience` is ignored.
- Proposals are never acted on. Provider details never leave this module.
"""
from __future__ import annotations

import os
from typing import Any

import httpx

TIMEOUT_S = 25.0
MAX_TURNS = 20
MAX_TURN_CHARS = 2000


class MoxieBridgeError(Exception):
    def __init__(self, code: str, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


def _config() -> tuple[str, str]:
    url = os.environ.get("MOXIE_SERVICE_URL", "http://127.0.0.1:8765").rstrip("/")
    token = os.environ.get("MOXIE_SERVICE_TOKEN", "")
    if not token:
        raise MoxieBridgeError("not_configured", "MOXIE_SERVICE_TOKEN is not set.", 503)
    return url, token


MAX_CONTEXT_CHARS = 1900  # Moxie clips previous_context at 2000 chars and keeps the START, so send only the newest turns that fit


MAX_CONTEXT_CHARS = 1900  # Moxie clips previous_context at 2000 chars and keeps the START, so send only the newest turns that fit


def _render_turns(turns: list[dict[str, Any]]) -> str:
    picked: list[str] = []
    used = 0
    for turn in reversed(turns[-MAX_TURNS:]):
        text = str(turn.get("text", "")).strip()
        if not text:
            continue
        line = f"{turn.get('role', 'host')}: {text}"
        cost = len(line) + (1 if picked else 0)
        if used + cost > MAX_CONTEXT_CHARS:
            if not picked:
                picked.append(line[-MAX_CONTEXT_CHARS:])
            break
        picked.append(line)
        used += cost
    return "\n".join(reversed(picked))


def _consent_for_private_chat() -> dict[str, bool]:
    return {"aiProcessingAllowed": True, "conversationContentAllowed": True, "externalProviderAllowed": True}


async def moxie_status(transport: httpx.AsyncBaseTransport | None = None) -> dict[str, bool]:
    try:
        url, token = _config()
        async with httpx.AsyncClient(timeout=5.0, transport=transport) as client:
            r = await client.get(f"{url}/health", headers={"X-Moxie-Token": token})
        if r.status_code != 200:
            return {"online": True, "ready": False}
        ready = any(p.get("state") == "ready" for p in r.json().get("providers", []))
        return {"online": True, "ready": ready}
    except (MoxieBridgeError, httpx.HTTPError):
        return {"online": False, "ready": False}


async def handle_host_instruction(
    *,
    room_id: str,
    instruction: str,
    recent_turns: list[dict[str, Any]] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    url, token = _config()
    payload = {
        "kind": "host_instruction",
        "instruction": instruction,
        "context": {
            "sessionId": room_id,
            "consent": _consent_for_private_chat(),
            "previousContext": _render_turns(recent_turns or []) or None,
        },
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=transport) as client:
            r = await client.post(f"{url}/v1/handle", json=payload, headers={"X-Moxie-Token": token})
    except httpx.TimeoutException as error:
        raise MoxieBridgeError("timeout", "Moxie did not respond in time.", 504) from error
    except httpx.TransportError as error:
        raise MoxieBridgeError("moxie_offline", "Moxie service is not reachable.", 503) from error

    if r.status_code != 200:
        try:
            detail = r.json().get("detail", {})
        except ValueError:
            detail = {}
        code = detail.get("code") if isinstance(detail, dict) else None
        message = detail.get("message") if isinstance(detail, dict) else None
        raise MoxieBridgeError(code or f"http_{r.status_code}", message or "Moxie request failed.", 502)

    data = r.json()
    return {
        "request_id": data["requestId"],
        "session_id": data["sessionId"],
        "summary": data.get("summary", ""),
        "items": [{"text": i["text"], "speaker": i.get("speaker")} for i in data.get("items", [])],
    }
