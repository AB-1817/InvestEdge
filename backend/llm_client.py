"""The only module that talks to the LLM provider (Groq, OpenAI-compatible API).

Every call is recorded in llm_metrics. Failures raise LLMError subclasses (HTTPException, so
routes surface 502/503/504); nothing here returns made-up text. Key rotation on 429/5xx is
logged, and the model is whatever the caller or settings name: there is no hidden model list.
"""
import asyncio
import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field

from config import get_settings

logger = logging.getLogger("investedge.llm")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
PROVIDER = "groq"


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
    for k in get_settings().groq_keys:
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
                  endpoint: str, error: Optional[str] = None, user_id: Optional[str] = None) -> None:
    try:
        from observability.metrics import record_llm_call
        await record_llm_call(
            trace_id=trace_id, provider=PROVIDER, model=model,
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
    keys = settings.groq_keys
    if not keys:
        raise LLMNotConfigured()
    model = model or settings.chat_model
    trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"
    payload: Dict[str, Any] = {
        "model": model, "messages": messages, "temperature": temperature,
        "max_tokens": max_tokens or settings.chat_max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    t0 = time.perf_counter()
    res: Optional[httpx.Response] = None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            for i, key in enumerate(keys):
                res = await client.post(GROQ_API_URL, json=payload,
                                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
                if res.status_code in (429,) or res.status_code >= 500:
                    if i < len(keys) - 1:
                        logger.warning("LLM key #%d returned %s; trying key #%d", i + 1, res.status_code, i + 2)
                        continue
                    await asyncio.sleep(0.5)
                    res = await client.post(GROQ_API_URL, json=payload,
                                            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
                break
    except httpx.TimeoutException:
        await _record(trace_id, model, {}, round((time.perf_counter() - t0) * 1000, 2), "error", endpoint, "timeout")
        raise LLMTimeout() from None
    except httpx.HTTPError as e:
        await _record(trace_id, model, {}, round((time.perf_counter() - t0) * 1000, 2), "error", endpoint, type(e).__name__)
        raise LLMUpstreamError("provider unreachable") from None

    latency = round((time.perf_counter() - t0) * 1000, 2)
    assert res is not None
    if not res.is_success:
        try:
            msg = res.json().get("error", {}).get("message") or f"status {res.status_code}"
        except Exception:
            msg = f"status {res.status_code}"
        msg = _redact(msg)
        await _record(trace_id, model, {}, latency, "error", endpoint, msg)
        raise LLMUpstreamError(msg)

    data = res.json()
    usage = data.get("usage") or {}
    message = ((data.get("choices") or [{}])[0].get("message")) or {}
    await _record(trace_id, model, usage, latency, "success", endpoint)
    return LLMResponse(
        content=message.get("content") or "", tool_calls=_parse_tool_calls(message), model=model,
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
