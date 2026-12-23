from fastapi import HTTPException
from starlette.requests import Request

from backend import security


def _request(headers=None, host="127.0.0.1"):
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "headers": raw, "client": (host, 1)})


def _status(request):
    try:
        security.require_invite(request)
    except HTTPException as error:
        return error.status_code
    return 200


def test_tunnelled_requests_are_refused_without_a_configured_code(monkeypatch):
    monkeypatch.delenv("STUDIO_INVITE_CODE", raising=False)
    assert _status(_request()) == 200
    assert _status(_request({"cf-connecting-ip": "203.0.113.5"})) == 403


def test_invite_code_is_enforced_and_guessing_is_limited(monkeypatch):
    security._hits.clear()
    monkeypatch.setenv("STUDIO_INVITE_CODE", "right")
    assert _status(_request({"x-invite-code": "right"})) == 200
    assert [_status(_request({"x-invite-code": "no"})) for _ in range(6)] == [403] * 5 + [429]
