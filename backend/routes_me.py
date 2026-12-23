"""Account endpoints: profile, LLM budget, broker connections."""
from datetime import datetime
from typing import Any, Literal, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from auth import AuthUser, current_user
from broker_tokens import PROVIDERS, get_broker_service, upstox_token_expiry
from config import get_settings
from llm_budget import get_budget, seconds_until_reset

router = APIRouter(prefix="/api/me", tags=["Account"])
Provider = Literal["upstox", "angel", "kite", "groww"]
assert set(PROVIDERS) == {"upstox", "angel", "kite", "groww"}


class TokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    access_token: str = Field(min_length=8, max_length=4096)
    expires_at: Optional[datetime] = None


class UpstoxCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=4, max_length=512)


def _jwt(request: Request) -> str:
    return str(request.scope["state"]["access_token"])


@router.get("")
async def me(user: AuthUser = Depends(current_user)) -> dict[str, Any]:
    return {"id": user.id, "email": user.email, "role": user.role}


@router.get("/budget")
async def budget(user: AuthUser = Depends(current_user)) -> dict[str, Any]:
    b = get_budget()
    used = b.used(user.id)
    return {"daily_limit": b.limit, "used": max(0, used), "remaining": max(0, b.limit - used),
            "resets_in_seconds": seconds_until_reset(), "unit": "LLM tokens (estimated until settled)"}


@router.get("/broker")
async def list_brokers(request: Request, user: AuthUser = Depends(current_user)) -> dict[str, Any]:
    return {"connections": get_broker_service().connected(user.id, _jwt(request))}


@router.put("/broker/{provider}", status_code=204)
async def save_broker_token(provider: Provider, body: TokenIn, request: Request, user: AuthUser = Depends(current_user)) -> None:
    get_broker_service().save(user.id, provider, body.access_token, body.expires_at, _jwt(request))


@router.delete("/broker/{provider}", status_code=204)
async def disconnect_broker(provider: Provider, request: Request, user: AuthUser = Depends(current_user)) -> None:
    get_broker_service().disconnect(user.id, provider, _jwt(request))


@router.post("/broker/upstox/exchange", status_code=204)
async def upstox_exchange(body: UpstoxCode, request: Request, user: AuthUser = Depends(current_user)) -> None:
    """Finish Upstox OAuth: swap the authorization code for an access token and store it encrypted."""
    s = get_settings()
    if not (s.upstox_client_id and s.upstox_client_secret and s.upstox_redirect_uri):
        raise HTTPException(503, "Upstox OAuth is not configured on this server.")
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.post("https://api.upstox.com/v2/login/authorization/token", data={
                "code": body.code, "client_id": s.upstox_client_id, "client_secret": s.upstox_client_secret,
                "redirect_uri": s.upstox_redirect_uri, "grant_type": "authorization_code"})
    except httpx.HTTPError:
        raise HTTPException(502, "Upstox is unreachable.") from None
    token = r.json().get("access_token") if r.status_code == 200 else None
    if not token:
        raise HTTPException(400, "Upstox rejected the authorization code.")
    get_broker_service().save(user.id, "upstox", token, upstox_token_expiry(), _jwt(request))
