"""The single LLM client: key handling, rotation, redaction, metrics, native tool-call parsing."""
import httpx
import pytest

import llm_client
from config import reset_settings_cache


def _resp(status=200, json=None):
    return httpx.Response(status, json=json if json is not None else {})


def _ok(content="hi", tool_calls=None, usage=None):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    return _resp(200, {"choices": [{"message": msg}], "usage": usage or {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}})


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_one")
    monkeypatch.setenv("GROQ_API_KEY_2", "gsk_two")
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.mark.asyncio
async def test_no_key_is_503_not_empty_text(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY_2", raising=False)
    reset_settings_cache()
    with pytest.raises(llm_client.LLMNotConfigured) as e:
        await llm_client.chat([{"role": "user", "content": "x"}])
    assert e.value.status_code == 503


@pytest.mark.asyncio
async def test_rotates_to_second_key_on_429_and_records_metrics(monkeypatch, keys):
    auth = []
    async def post(self, url, json=None, headers=None, **kw):
        auth.append(headers["Authorization"])
        return _resp(429, {"error": {"message": "rate"}}) if len(auth) == 1 else _ok("answer")
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    out = await llm_client.chat([{"role": "user", "content": "x"}], endpoint="/t")
    assert out.content == "answer" and out.total_tokens == 5
    assert auth == ["Bearer gsk_one", "Bearer gsk_two"]
    from observability.metrics import get_recent_calls
    calls = await get_recent_calls(5)
    assert any(c["endpoint"] == "/t" and c["status"] == "success" for c in calls)


@pytest.mark.asyncio
async def test_upstream_error_is_502_and_redacts_key(monkeypatch, keys):
    async def post(self, url, json=None, headers=None, **kw):
        return _resp(401, {"error": {"message": "bad key gsk_one"}})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(llm_client.LLMUpstreamError) as e:
        await llm_client.chat([{"role": "user", "content": "x"}])
    assert e.value.status_code == 502 and "gsk_one" not in e.value.detail


@pytest.mark.asyncio
async def test_timeout_is_504(monkeypatch, keys):
    async def post(self, *a, **k):
        raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(llm_client.LLMTimeout):
        await llm_client.chat([{"role": "user", "content": "x"}])


@pytest.mark.asyncio
async def test_parses_tool_calls_and_flags_bad_arguments(monkeypatch, keys):
    calls = [{"id": "a", "type": "function", "function": {"name": "t1", "arguments": '{"symbol": "TCS"}'}},
             {"id": "b", "type": "function", "function": {"name": "t2", "arguments": "{oops"}}]
    async def post(self, *a, **k):
        return _ok(None, calls)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    out = await llm_client.chat([{"role": "user", "content": "x"}])
    assert out.tool_calls[0].arguments == {"symbol": "TCS"} and out.tool_calls[0].arguments_valid
    assert out.tool_calls[1].arguments_valid is False
    assert out.assistant_message()["tool_calls"] == calls


@pytest.mark.asyncio
async def test_main_text_helper_returns_empty_and_logs_when_llm_down(monkeypatch, caplog):
    import common
    async def boom(*a, **k):
        raise llm_client.LLMUpstreamError("down")
    monkeypatch.setattr(llm_client, "complete", boom)
    assert await common._groq_chat("p") == ""
    assert "LLM text generation failed" in caplog.text


def test_only_llm_client_calls_the_provider():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    for f in root.rglob("*.py"):
        if "tests" in f.parts or f.name == "llm_client.py":
            continue
        assert "api.groq.com" not in f.read_text(encoding="utf-8"), f


@pytest.fixture
def both(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_one")
    monkeypatch.delenv("GROQ_API_KEY_2", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gem_key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.mark.asyncio
async def test_falls_back_to_gemini_when_groq_is_rate_limited(monkeypatch, both):
    seen = []
    async def post(self, url, json=None, headers=None, **kw):
        seen.append((url, json["model"], headers["Authorization"]))
        return _resp(429, {"error": {"message": "rate"}}) if "groq" in url else _ok("from gemini")
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    out = await llm_client.chat([{"role": "user", "content": "x"}], endpoint="/fb")
    assert out.content == "from gemini" and out.provider == "gemini" and out.model == "gemini-test"
    assert seen[0][0] == llm_client.GROQ_API_URL and seen[1][0] == llm_client.GEMINI_API_URL
    assert seen[1][1:] == ("gemini-test", "Bearer gem_key")
    from observability.metrics import get_recent_calls
    assert any(c["endpoint"] == "/fb" and c["provider"] == "gemini" for c in await get_recent_calls(5))


@pytest.mark.asyncio
async def test_falls_back_on_timeout_and_network_errors(monkeypatch, both):
    async def post(self, url, json=None, headers=None, **kw):
        if "groq" in url:
            raise httpx.ConnectError("down")
        return _ok("ok")
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert (await llm_client.chat([{"role": "user", "content": "x"}])).provider == "gemini"


@pytest.mark.asyncio
async def test_bad_request_does_not_fall_back(monkeypatch, both):
    urls = []
    async def post(self, url, json=None, headers=None, **kw):
        urls.append(url)
        return _resp(400, {"error": {"message": "bad request"}})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(llm_client.LLMUpstreamError):
        await llm_client.chat([{"role": "user", "content": "x"}])
    assert urls == [llm_client.GROQ_API_URL]


@pytest.mark.asyncio
async def test_all_providers_failing_reports_the_last_error_and_redacts_both_keys(monkeypatch, both):
    async def post(self, url, json=None, headers=None, **kw):
        return _resp(401, {"error": {"message": "bad key gsk_one gem_key"}})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(llm_client.LLMUpstreamError) as e:
        await llm_client.chat([{"role": "user", "content": "x"}])
    assert "gsk_one" not in e.value.detail and "gem_key" not in e.value.detail


@pytest.mark.asyncio
async def test_gemini_alone_is_enough(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY_2", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gem_key")
    reset_settings_cache()
    async def post(self, url, json=None, headers=None, **kw):
        assert url == llm_client.GEMINI_API_URL
        return _ok("hi")
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert (await llm_client.chat([{"role": "user", "content": "x"}])).provider == "gemini"
    reset_settings_cache()
