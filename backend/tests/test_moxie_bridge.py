import asyncio
import json

import httpx
import pytest

from backend import moxie_bridge as bridge


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("MOXIE_SERVICE_URL", "http://moxie.test")
    monkeypatch.setenv("MOXIE_SERVICE_TOKEN", "t0k")


def run(**kw):
    return asyncio.run(bridge.handle_host_instruction(room_id="r1", instruction="hi", **kw))


def test_success_maps_response_and_sends_token_and_server_consent():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["token"] = request.headers["x-moxie-token"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={
            "requestId": "req-1", "sessionId": "r1", "summary": "hello", "audience": "program",
            "items": [{"text": "a", "speaker": None}], "proposals": [{"x": 1}],
        })

    out = run(transport=httpx.MockTransport(handler), recent_turns=[{"role": "host", "text": "earlier"}])
    assert out == {"request_id": "req-1", "session_id": "r1", "summary": "hello",
                   "items": [{"text": "a", "speaker": None}]}
    assert seen["token"] == "t0k"
    assert seen["body"]["context"]["consent"]["externalProviderAllowed"] is True
    assert seen["body"]["context"]["previousContext"] == "host: earlier"


def test_timeout_is_reported_honestly():
    def handler(request):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(bridge.MoxieBridgeError) as e:
        run(transport=httpx.MockTransport(handler))
    assert e.value.code == "timeout"


def test_offline_is_reported_honestly():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(bridge.MoxieBridgeError) as e:
        run(transport=httpx.MockTransport(handler))
    assert e.value.code == "moxie_offline"


def test_provider_error_passes_code_but_not_details():
    def handler(request):
        return httpx.Response(502, json={"detail": {"code": "provider_unavailable", "message": "down",
                                                     "details": {"providers": ["secret"]}}})

    with pytest.raises(bridge.MoxieBridgeError) as e:
        run(transport=httpx.MockTransport(handler))
    assert e.value.code == "provider_unavailable" and "secret" not in str(e.value.to_dict())


def test_missing_token_fails_closed(monkeypatch):
    monkeypatch.delenv("MOXIE_SERVICE_TOKEN")
    with pytest.raises(bridge.MoxieBridgeError) as e:
        run()
    assert e.value.code == "not_configured"


def test_context_keeps_newest_turns_within_moxie_clip_limit():
    turns = [{"role": "host", "text": f"turn {i} " + "x" * 300} for i in range(30)]
    rendered = bridge._render_turns(turns)
    assert len(rendered) <= bridge.MAX_CONTEXT_CHARS
    assert "turn 29" in rendered and "turn 0 " not in rendered


def test_context_keeps_newest_turns_within_moxie_clip_limit():
    turns = [{"role": "host", "text": f"turn {i} " + "x" * 300} for i in range(30)]
    rendered = bridge._render_turns(turns)
    assert len(rendered) <= bridge.MAX_CONTEXT_CHARS
    assert "turn 29" in rendered and "turn 0 " not in rendered
