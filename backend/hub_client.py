"""Outbox-backed HTTP client for the Shared Data Hub. Never blocks Studio."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from . import store

HUB_URL = os.getenv("HUB_URL", "").rstrip("/")
HUB_API_KEY = os.getenv("HUB_API_KEY", "")
ENABLED = bool(HUB_URL and HUB_API_KEY)


def enabled() -> bool:
    return ENABLED


def _post(path: str, body: dict[str, Any]) -> tuple[bool, str | None]:
    req = urllib.request.Request(
        f"{HUB_URL}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"X-API-Key": HUB_API_KEY, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if 200 <= resp.status < 300:
                return True, None
            return True, f"permanent {resp.status}"
    except urllib.error.HTTPError as e:
        if 400 <= e.code < 500:
            return True, f"permanent {e.code}: {e.read()[:200]!r}"
        return False, f"transient {e.code}: {e.read()[:200]!r}"
    except Exception as e:  # noqa: BLE001
        return False, f"network: {e}"


def enqueue_sync(room_id: str, payload: dict[str, Any]) -> None:
    if not ENABLED:
        return
    store.outbox_enqueue("studio.session.sync", {"room_id": room_id, **payload})


def enqueue_event(room_id: str, event_id: str, event_type: str,
                  payload: dict[str, Any] | None = None) -> None:
    if not ENABLED:
        return
    store.outbox_enqueue("studio.session.event", {
        "room_id": room_id,
        "event_id": event_id,
        "event_type": event_type,
        "payload": payload or {},
    })


def flush_once(limit: int = 50) -> dict[str, int]:
    if not ENABLED:
        return {"sent": 0, "failed": 0, "skipped": 1}
    rows = store.outbox_pending(limit=limit)
    sent = failed = 0
    for row in rows:
        body = json.loads(row["payload"])
        room_id = body.pop("room_id", None)
        if row["kind"] == "studio.session.sync":
            ok, err = _post("/v1/integrations/studio/sessions/sync", body)
        elif row["kind"] == "studio.session.event":
            ok, err = _post(f"/v1/integrations/studio/sessions/{room_id}/events", body)
        else:
            ok, err = False, f"unknown kind {row['kind']}"
        if ok:
            store.outbox_mark_sent(row["id"], err)
            sent += 1
        else:
            store.outbox_mark_failed(row["id"], err or "unknown")
            failed += 1
    return {"sent": sent, "failed": failed}