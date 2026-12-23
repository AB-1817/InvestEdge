"""Supabase JWT verification, route policy (default deny) and the current_user / admin_user dependencies.

Policy: every path is protected unless listed as public. Admin paths need app_metadata.role == "admin"
(app_metadata can only be written server-side, unlike user_metadata). There is no development bypass:
without SUPABASE_URL protected routes answer 503.
"""
import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

import jwt
from fastapi import HTTPException, Request
from jwt import PyJWKClient
from starlette.responses import JSONResponse

from config import get_settings

logger = logging.getLogger("investedge.auth")

AUDIENCE = "authenticated"
ASYMMETRIC_ALGS = {"RS256", "ES256", "EdDSA"}

PUBLIC_EXACT = {"/", "/health", "/healthz", "/readyz", "/docs", "/redoc", "/openapi.json"}
PUBLIC_PREFIXES = ("/assets",)
PUBLIC_GET = {"/api/market/indices", "/api/market/nifty-history", "/api/news"}
ADMIN_PREFIXES = ("/api/v2/rag/ingest", "/api/track-record/evaluate", "/api/v2/metrics")

# Estimated LLM tokens charged per call to these paths (chat settles to actual usage).
LLM_COST_ESTIMATES = {
    "/api/chat": 3000,
    "/api/news/synthesize": 2000,
    "/api/portfolio/doctor": 3000,
    "/api/orchestrate/explain": 3000,
    "/api/earnings/predict": 1500,
    "/api/v2/agent/query": 4000,
    "/api/v2/rag/query": 1500,
}


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: Optional[str]
    role: str  # "user" | "admin"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class AuthError(HTTPException):
    def __init__(self, status: int, detail: str):
        super().__init__(status, detail, headers={"WWW-Authenticate": "Bearer"} if status == 401 else None)


# (token, alg) -> verification key. Replaceable in tests.
KeyResolver = Callable[[str, str], object]
_jwk_client: Optional[PyJWKClient] = None
_resolver_override: Optional[KeyResolver] = None


def set_key_resolver(fn: Optional[KeyResolver]) -> None:
    global _resolver_override, _jwk_client
    _resolver_override, _jwk_client = fn, None


def _resolve_key(token: str, alg: str) -> Any:
    if _resolver_override:
        return _resolver_override(token, alg)
    global _jwk_client
    s = get_settings()
    if alg == "HS256":
        if not s.supabase_jwt_secret:
            raise AuthError(401, "Unsupported token algorithm")
        return s.supabase_jwt_secret
    if _jwk_client is None:
        _jwk_client = PyJWKClient(f"{(s.supabase_url or '').rstrip('/')}/auth/v1/.well-known/jwks.json",
                                  cache_keys=True, lifespan=3600, timeout=5)
    try:
        return _jwk_client.get_signing_key_from_jwt(token).key
    except jwt.PyJWKClientConnectionError as e:
        logger.error("JWKS fetch failed: %s", e)
        raise AuthError(503, "Authentication service unavailable") from None
    except jwt.PyJWTError:
        raise AuthError(401, "Invalid token") from None


def verify_token(token: str) -> AuthUser:
    s = get_settings()
    if not s.supabase_url:
        raise AuthError(503, "Authentication is not configured on this server")
    try:
        alg = jwt.get_unverified_header(token).get("alg", "")
    except jwt.PyJWTError:
        raise AuthError(401, "Invalid token") from None
    if alg != "HS256" and alg not in ASYMMETRIC_ALGS:
        raise AuthError(401, "Unsupported token algorithm")
    key = _resolve_key(token, alg)
    try:
        claims = jwt.decode(token, key, algorithms=[alg], audience=AUDIENCE,
                            issuer=f"{s.supabase_url.rstrip('/')}/auth/v1",
                            options={"require": ["exp", "sub", "aud", "iss"]}, leeway=10)
    except jwt.ExpiredSignatureError:
        raise AuthError(401, "Token expired") from None
    except (jwt.PyJWTError, TypeError, ValueError):   # TypeError/ValueError: key unusable for this alg
        raise AuthError(401, "Invalid token") from None
    role = "admin" if (claims.get("app_metadata") or {}).get("role") == "admin" else "user"
    return AuthUser(id=str(claims["sub"]), email=claims.get("email"), role=role)


def bearer_token(request: Request) -> Optional[str]:
    h = request.headers.get("authorization", "")
    if h[:7].lower() == "bearer " and h[7:].strip():
        return h[7:].strip()
    return None


def classify(path: str, method: str) -> str:
    if method == "OPTIONS" or path in PUBLIC_EXACT or path.startswith(PUBLIC_PREFIXES):
        return "public"
    if method == "GET" and path in PUBLIC_GET:
        return "public"
    if any(path == p or path.startswith(p.rstrip("/") + "/") for p in ADMIN_PREFIXES):
        return "admin"
    return "protected"


def llm_cost(path: str) -> int:
    for p, c in LLM_COST_ESTIMATES.items():
        if path == p or path.startswith(p + "/"):
            return c
    return 0


class AuthMiddleware:
    """Pure ASGI. Verifies the bearer token, enforces the policy, and charges the LLM budget."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> Any:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        level = classify(request.url.path, request.method)
        try:
            if level != "public":
                token = bearer_token(request)
                if not token:
                    raise AuthError(401, "Authentication required")
                user = await asyncio.to_thread(verify_token, token)
                if level == "admin" and not user.is_admin:
                    raise AuthError(403, "Administrator access required")
                scope.setdefault("state", {})["user"] = user
                scope["state"]["user_id"] = user.id
                scope["state"]["access_token"] = token
                cost = llm_cost(request.url.path)
                if cost:
                    from llm_budget import get_budget
                    await get_budget().reserve(user.id, cost)
                    scope["state"]["llm_charged"] = cost
                    return await self._run_charged(scope, receive, send, user.id)
        except HTTPException as e:
            headers = dict(e.headers or {})
            body = {"detail": e.detail}
            if isinstance(e.detail, dict):
                body = e.detail
            return await JSONResponse(body, status_code=e.status_code, headers=headers)(scope, receive, send)
        return await self.app(scope, receive, send)


    async def _run_charged(self, scope: Any, receive: Any, send: Any, user_id: str) -> None:
        """Run the app; refund the reservation if the call failed (nothing useful was produced)."""
        status = {"code": 0}

        async def capture(message: Any) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            if status["code"] >= 400 or status["code"] == 0:
                from llm_budget import get_budget
                get_budget().counter.incr(get_budget()._key(user_id), -scope["state"].get("llm_charged", 0))


def current_user(request: Request) -> AuthUser:
    user: Optional[AuthUser] = getattr(request.state, "user", None)
    if user is None:
        raise AuthError(401, "Authentication required")
    return user


def admin_user(request: Request) -> AuthUser:
    user = current_user(request)
    if not user.is_admin:
        raise AuthError(403, "Administrator access required")
    return user
