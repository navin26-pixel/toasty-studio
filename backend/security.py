"""Beta access control, rate limits and log redaction."""
import logging
import os
import re
import secrets
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[str, deque] = defaultdict(deque)


def allow(key: str, limit: int, window: float) -> bool:
    """True if this key has been used fewer than `limit` times in the last `window` seconds."""
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def invite_code() -> str:
    return os.getenv("STUDIO_INVITE_CODE", "").strip()


def require_invite(request: Request) -> None:
    """Gate room creation. With no code configured, only direct (not tunnelled or proxied) requests pass."""
    proxied = any(h in request.headers for h in ("cf-connecting-ip", "x-forwarded-for"))
    client = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
    code = invite_code()
    if not code:
        if proxied:
            raise HTTPException(403, "Room creation is off for public access. Set STUDIO_INVITE_CODE.")
        return
    given = request.headers.get("x-invite-code", "")
    if not secrets.compare_digest(given.encode(), code.encode()):
        if not allow(f"invite-fail:{client}", 5, 60):
            raise HTTPException(429, "Too many attempts. Wait a minute.")
        raise HTTPException(403, "That invite code is not valid.")
    if not allow(f"create:{client}", 10, 60):
        raise HTTPException(429, "Too many meetings created. Wait a minute.")


class _RedactTokens(logging.Filter):
    """Keep host tokens (sent as ?token=) out of uvicorn's logs."""
    _pattern = re.compile(r"(token=)[^&\s\"]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                self._pattern.sub(r"\1***", a) if isinstance(a, str) else a for a in record.args)
        return True


def install_log_redaction() -> None:
    for name in ("uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(_RedactTokens())
