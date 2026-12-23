"""The only module that talks to LLM providers (Groq first, optional Gemini fallback; both OpenAI-compatible).

Every call is recorded in llm_metrics. Failures raise LLMError subclasses (HTTPException, so
routes surface 502/503/504); nothing here returns made-up text. Key rotation on 429/5xx is
logged, and the model is whatever the caller or settings name: there is no hidden model list.
"""
import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field

from config import get_settings

logger = logging.getLogger("investedge.llm")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
PROVIDER = "groq"  # primary; each response and metrics row carries the provider that actually answered


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    keys: tuple[str, ...]
    model: str


def configured_providers() -> List[Provider]:
    """Providers with a key, in the order they are tried."""
    s = get_settings()
    chain = [
        Provider("groq", GROQ_API_URL, tuple(s.groq_keys), s.chat_model),
        Provider("gemini", GEMINI_API_URL, tuple(s.gemini_keys), s.gemini_model),
    ]
    return [p for p in chain if p.keys]


def require_configured() -> None:
    if not configured_providers():
        raise LLMNotConfigured()


class LLMError(HTTPException):
    pass


class LLMNotConfigured(LLMError):
    def __init__(self) -> None:
        super().__init__(status_code=503, detail="LLM provider key is not configured on the server.")


class LLMUpstreamError(LLMError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=502, detail=f"LLM service error: {detail}")


class LLMTimeout(LLMError):
    def __init__(self) -> None:
        super().__init__(status_code=504, detail="LLM service request timed out.")


class LLMToolCall(BaseModel):
    id: str
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    raw_arguments: str = "{}"
    arguments_valid: bool = True


class LLMResponse(BaseModel):
    content: str = ""
    tool_calls: List[LLMToolCall] = Field(default_factory=list)
    model: str
    provider: str = PROVIDER
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    trace_id: str = ""
    raw_message: Dict[str, Any] = Field(default_factory=dict)

    def assistant_message(self) -> Dict[str, Any]:
        """The assistant turn to append before the matching role=tool messages."""
        return {k: v for k, v in self.raw_message.items() if k in ("role", "content", "tool_calls")}


def _redact(text: str) -> str:
    s = get_settings()
    for k in (*s.groq_keys, *s.gemini_keys):
        text = text.replace(k, "[redacted]")
    return text


def _parse_tool_calls(message: Dict[str, Any]) -> List[LLMToolCall]:
    calls: List[LLMToolCall] = []
    for tc in message.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw = fn.get("arguments") or "{}"
        valid = True
        try:
            args = json.loads(raw)
            if not isinstance(args, dict):
                raise ValueError
        except ValueError:
            args, valid = {}, False
        calls.append(LLMToolCall(id=tc.get("id") or uuid.uuid4().hex[:12], name=fn.get("name", ""),
                                 arguments=args, raw_arguments=raw, arguments_valid=valid))
    return calls


async def _record(trace_id: str, model: str, usage: Dict[str, Any], latency_ms: float, status: str,
                  endpoint: str, error: Optional[str] = None, user_id: Optional[str] = None,
                  provider: str = PROVIDER) -> None:
    try:
        from observability.metrics import record_llm_call
        await record_llm_call(
            trace_id=trace_id, provider=provider, model=model,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            latency_ms=latency_ms, status=status, error_message=error, endpoint=endpoint,
        )
    except Exception:
        logger.warning("Failed to record LLM metrics", exc_info=True)


async def chat(
    messages: List[Dict[str, Any]],
    *,
    tools: Optional[List[Dict[str, Any]]] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    json_mode: bool = False,
    endpoint: str = "llm",
    trace_id: Optional[str] = None,
    timeout: float = 30.0,
) -> LLMResponse:
    settings = get_settings()
    providers = configured_providers()
    if not providers:
        raise LLMNotConfigured()
    trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"
    base: Dict[str, Any] = {"messages": messages, "temperature": temperature,
                            "max_tokens": max_tokens or settings.chat_max_tokens}
    if tools:
        base["tools"] = tools
        base["tool_choice"] = "auto"
    if json_mode:
        base["response_format"] = {"type": "json_object"}

    t0 = time.perf_counter()
    # One attempt per (provider, key), in order. The caller's model applies to the primary provider only.
    attempts = [(prov, key, model if i == 0 and model else prov.model)
                for i, prov in enumerate(providers) for key in prov.keys]
    res: Optional[httpx.Response] = None
    last_error: Optional[BaseException] = None
    # Move on after rate limits, server errors, bad credentials, timeouts and network failures. A 400 means
    # our request is wrong; another provider will not fix it.
    retryable = (401, 403, 408, 429)
    used, model = attempts[0][0], attempts[0][2]
    async with httpx.AsyncClient(timeout=timeout) as client:
        for n, (prov, key, model_for) in enumerate(attempts):
            used, model = prov, model_for
            final = n == len(attempts) - 1
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            for tries in (1, 2):
                try:
                    res = await client.post(prov.url, json={**base, "model": model_for}, headers=headers)
                    last_error = None
                except httpx.HTTPError as e:
                    res, last_error = None, e
                    logger.warning("LLM %s attempt %d failed: %s", prov.name, n + 1, type(e).__name__)
                    break
                # The last attempt gets one short retry on a rate limit or overload.
                if final and tries == 1 and res.status_code in (429, 503):
                    await asyncio.sleep(0.5)
                    continue
                break
            failed = res is None or res.status_code in retryable or res.status_code >= 500
            if not failed:
                break
            if not final:
                logger.warning("LLM %s attempt %d failed (%s); trying the next key or provider", prov.name, n + 1,
                               "network" if res is None else res.status_code)

    latency = round((time.perf_counter() - t0) * 1000, 2)
    if res is None:
        if isinstance(last_error, httpx.TimeoutException):
            await _record(trace_id, model, {}, latency, "error", endpoint, "timeout", provider=used.name)
            raise LLMTimeout() from None
        await _record(trace_id, model, {}, latency, "error", endpoint,
                      type(last_error).__name__ if last_error else "no response", provider=used.name)
        raise LLMUpstreamError("provider unreachable") from None
    if not res.is_success:
        try:
            msg = res.json().get("error", {}).get("message") or f"status {res.status_code}"
        except Exception:
            msg = f"status {res.status_code}"
        msg = _redact(msg)
        await _record(trace_id, model, {}, latency, "error", endpoint, msg, provider=used.name)
        raise LLMUpstreamError(msg)

    data = res.json()
    usage = data.get("usage") or {}
    message = ((data.get("choices") or [{}])[0].get("message")) or {}
    await _record(trace_id, model, usage, latency, "success", endpoint, provider=used.name)
    return LLMResponse(
        content=message.get("content") or "", tool_calls=_parse_tool_calls(message), model=model, provider=used.name,
        prompt_tokens=int(usage.get("prompt_tokens") or 0), completion_tokens=int(usage.get("completion_tokens") or 0),
        total_tokens=int(usage.get("total_tokens") or 0), latency_ms=latency, trace_id=trace_id,
        raw_message={"role": "assistant", "content": message.get("content"), "tool_calls": message.get("tool_calls")},
    )


async def complete(prompt: str, system: str, *, endpoint: str, max_tokens: int = 500,
                   temperature: float = 0.3) -> str:
    """Single-turn text completion. Raises LLMError on failure; never returns invented text."""
    resp = await chat(
        [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        temperature=temperature, max_tokens=max_tokens, endpoint=endpoint,
    )
    return resp.content.strip()
