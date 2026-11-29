import asyncio
import json

import pytest

from app.crew.tasks import decide_final, parse_json
from app.events import EventBus, RunEvent
from app.rag.ingest import chunk_text


def test_chunk_size_and_overlap():
    text = "word " * 600  # 3000 chars
    chunks = chunk_text(text, size=800, overlap=100)
    assert len(chunks) >= 4
    assert all(len(c) <= 800 for c in chunks)
    # consecutive chunks share ~100 chars of overlap
    assert chunks[0][-50:] in chunks[1][:200] or chunks[1][:50] in chunks[0]


def test_chunk_empty_and_short():
    assert chunk_text("   ") == []
    assert chunk_text("hello world") == ["hello world"]


def test_chunk_bad_params():
    with pytest.raises(ValueError):
        chunk_text("x", size=100, overlap=100)


def test_event_serialization_schema():
    ev = RunEvent(run_id="abc", type="handoff", agent="assistant", message="m", data={"to": "search"})
    payload = json.loads(ev.to_sse().removeprefix("data: ").strip())
    assert set(payload) == {"run_id", "ts", "type", "agent", "message", "data"}
    assert payload["type"] == "handoff" and payload["agent"] == "assistant"


def test_event_rejects_unknown_type():
    with pytest.raises(Exception):
        RunEvent(run_id="a", type="nope")


def test_bus_stream_replays_and_terminates():
    async def go():
        bus = EventBus()
        bus.bind_loop(asyncio.get_running_loop())
        bus.create("r1")
        bus.emit(RunEvent(run_id="r1", type="run_started"))
        bus.emit(RunEvent(run_id="r1", type="run_finished"))
        out = [chunk async for chunk in bus.stream("r1")]
        return out

    out = asyncio.run(go())
    assert len(out) == 2 and '"run_finished"' in out[-1]


def test_parse_json_variants():
    assert parse_json('{"a": 1}') == {"a": 1}
    assert parse_json('Here:\n```json\n{"a": 2}\n```') == {"a": 2}
    assert parse_json("no json") == {}


def test_decide_final_rules():
    good = {"answer": "A", "confidence": 0.9}
    assert decide_final(good, {"answer": ""}, 0.5) == ("A", "assistant")
    assert decide_final(good, {"answer": "S"}, 0.5)[1] == "assistant"
    assert decide_final({"answer": "A", "confidence": 0.2}, {"answer": "S"}, 0.5) == ("S", "search")
    assert decide_final({"answer": "", "confidence": 0}, {"answer": "S"}, 0.5) == ("S", "search")
    assert decide_final({}, {}, 0.5)[1] == "none"
    # low-confidence KB answer, portal found nothing -> still returned, with a caveat
    final, by = decide_final({"answer": "A", "confidence": 0.2}, {"answer": ""}, 0.5)
    assert by == "assistant" and final.startswith("A") and "Low confidence" in final


def test_serpapi_search_parses_results_and_hides_key(monkeypatch):
    import httpx

    from app.config import get_settings
    from app.crew.tools import portal_search_tool as pst

    s = get_settings()
    monkeypatch.setattr(s, "serpapi_api_key", "SECRET123")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "serpapi.com":
            return httpx.Response(200, json={"organic_results": [
                {"title": "Reset", "link": "https://help.test/reset", "snippet": "snippet text"}]})
        return httpx.Response(200, headers={"content-type": "text/html"},
                              text="<html><body><main>" + "Reset link lasts 30 minutes. " * 10 + "</main></body></html>")

    real = httpx.Client
    monkeypatch.setattr(pst.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    out = pst.run_search("reset password")
    assert out["ok"] and out["results"][0]["url"] == "https://help.test/reset"
    assert "30 minutes" in out["pages"][0]["text"]
    assert "SECRET123" not in json.dumps(out)


def test_serpapi_error_is_reported_without_key(monkeypatch):
    import httpx

    from app.config import get_settings
    from app.crew.tools import portal_search_tool as pst

    monkeypatch.setattr(get_settings(), "serpapi_api_key", "SECRET123")
    real = httpx.Client
    handler = lambda r: httpx.Response(401, json={"error": "Invalid API key. SECRET123"})
    monkeypatch.setattr(pst.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    out = pst.run_search("x")
    assert not out["ok"] and "Invalid API key" in out["error"]
    assert "SECRET123" not in out["error"]


def test_settings_follow_env_file_and_beat_os_env(tmp_path, monkeypatch):
    from app import config

    env = tmp_path / ".env"
    env.write_text("SERPAPI_API_KEY=from_file\n", encoding="utf-8")
    monkeypatch.setattr(config, "ENV_FILE", env)
    monkeypatch.setitem(config._cache, "settings", None)
    monkeypatch.setenv("SERPAPI_API_KEY", "stale_os_value")

    assert config.get_settings().serpapi_api_key == "from_file"  # file beats OS env
    env.write_text("SERPAPI_API_KEY=edited_key_value\n", encoding="utf-8")  # size changes -> re-read
    assert config.get_settings().serpapi_api_key == "edited_key_value"
    monkeypatch.setitem(config._cache, "settings", None)  # don't leak tmp settings into other tests


# ---------------------------------------------------------------- production guards
def _client(monkeypatch, **overrides):
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import app
    from app.security import ask_limiter

    s = get_settings()
    for k, v in overrides.items():
        monkeypatch.setattr(s, k, v)
    ask_limiter._hits.clear()
    return TestClient(app)


def test_admin_endpoints_fail_closed_in_production_without_key(monkeypatch):
    c = _client(monkeypatch, app_env="production", admin_api_key="")
    assert c.post("/api/scrape").status_code == 403
    assert c.get("/api/health").json()["admin_protected"] is True


def test_admin_key_required_and_accepted(monkeypatch):
    c = _client(monkeypatch, app_env="production", admin_api_key="s3cret")
    assert c.post("/api/scrape").status_code == 401
    assert c.post("/api/scrape", headers={"X-API-Key": "wrong"}).status_code == 401
    # right key passes the guard (the crawl itself then fails/succeeds on its own terms, never 401/403)
    r = c.post("/api/upload", headers={"X-API-Key": "s3cret"}, files=[("files", ("x.exe", b"1", "application/octet-stream"))])
    assert r.status_code == 200 and r.json()["results"][0]["ok"] is False


def test_dev_mode_leaves_admin_open(monkeypatch):
    c = _client(monkeypatch, app_env="development", admin_api_key="")
    r = c.post("/api/upload", files=[("files", ("x.exe", b"1", "application/octet-stream"))])
    assert r.status_code == 200


def test_ask_rate_limit_and_busy_cap(monkeypatch):
    from app.routers import chat

    monkeypatch.setattr(chat, "run_support_crew", lambda *a, **k: None)
    c = _client(monkeypatch, rate_limit_per_minute=2, max_concurrent_runs=10)
    body = {"question": "hello there"}
    assert c.post("/api/ask", json=body).status_code == 200
    assert c.post("/api/ask", json=body).status_code == 200
    r = c.post("/api/ask", json=body)
    assert r.status_code == 429 and "Retry-After" in r.headers

    c = _client(monkeypatch, rate_limit_per_minute=0, max_concurrent_runs=0)
    assert c.post("/api/ask", json=body).status_code == 429  # crew busy


def test_docs_hidden_in_production_flag():
    from app.config import Settings

    assert Settings(app_env="production").is_production
    assert not Settings(app_env="development").is_production


def test_web_context_only_appended_when_allowed(monkeypatch):
    from app.config import Settings

    good, web = {"answer": "A", "confidence": 0.9}, {"answer": "S"}
    assert decide_final(good, web, 0.5, append_context=True) == ("A\n\nAdditional context from the live portal: S", "assistant")
    assert decide_final(good, web, 0.5, append_context=False) == ("A", "assistant")
    # fallback still works regardless of the setting
    assert decide_final({"answer": "", "confidence": 0}, web, 0.5, append_context=False) == ("S", "search")

    assert Settings(serpapi_api_key="", append_web_context="auto").should_append_web_context
    assert not Settings(serpapi_api_key="k", append_web_context="auto").should_append_web_context
    assert Settings(serpapi_api_key="k", serpapi_site_restrict=True, append_web_context="auto").should_append_web_context
    assert Settings(serpapi_api_key="k", append_web_context="true").should_append_web_context
    assert not Settings(serpapi_api_key="", append_web_context="false").should_append_web_context
