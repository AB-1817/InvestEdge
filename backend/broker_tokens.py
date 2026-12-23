"""Per-user broker OAuth tokens, encrypted at rest with Fernet (BROKER_TOKEN_KEY).

Storage is behind a small interface. In Supabase the rows live in public.broker_tokens with RLS
(user_id = auth.uid()); the REST store forwards the *user's* JWT so the database enforces ownership,
not just this code. Tokens are never returned by any API; only the provider list and expiry are.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Protocol
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from config import get_settings

logger = logging.getLogger("investedge.broker")
PROVIDERS = ("upstox", "angel", "kite", "groww")
IST = ZoneInfo("Asia/Kolkata")


def upstox_token_expiry(now: Optional[datetime] = None) -> datetime:
    """Upstox tokens die at 03:30 IST the next day."""
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    exp = now.replace(hour=3, minute=30, second=0, microsecond=0)
    if exp <= now:
        exp += timedelta(days=1)
    return exp.astimezone(timezone.utc)


class Row(Dict[str, object]):
    pass


class BrokerStore(Protocol):
    def upsert(self, user_id: str, provider: str, ciphertext: str, expires_at: Optional[str], user_jwt: str) -> None: ...
    def get(self, user_id: str, provider: str, user_jwt: str) -> Optional[Row]: ...
    def list(self, user_id: str, user_jwt: str) -> List[Row]: ...
    def delete(self, user_id: str, provider: str, user_jwt: str) -> None: ...


class MemoryBrokerStore:
    """Development/test store. Not durable."""

    def __init__(self) -> None:
        self._d: Dict[tuple[str, str], Row] = {}

    def upsert(self, user_id: Any, provider: Any, ciphertext: Any, expires_at: Any, user_jwt: Any) -> None:
        self._d[(user_id, provider)] = Row(provider=provider, token_ciphertext=ciphertext, expires_at=expires_at)

    def get(self, user_id: Any, provider: Any, user_jwt: Any) -> Any:
        return self._d.get((user_id, provider))

    def list(self, user_id: Any, user_jwt: Any) -> Any:
        return [r for (u, _), r in self._d.items() if u == user_id]

    def delete(self, user_id: Any, provider: Any, user_jwt: Any) -> None:
        self._d.pop((user_id, provider), None)


class SupabaseBrokerStore:
    def __init__(self, url: str, anon_key: str, client: Optional[httpx.Client] = None):
        self._base = url.rstrip("/") + "/rest/v1/broker_tokens"
        self._anon = anon_key
        self._c = client or httpx.Client(timeout=10)

    def _h(self, jwt_: str, extra: Optional[dict[str, str]] = None) -> dict[str, str]:
        h = {"apikey": self._anon, "Authorization": f"Bearer {jwt_}", "Content-Type": "application/json"}
        return {**h, **(extra or {})}

    def _check(self, r: httpx.Response) -> httpx.Response:
        if r.status_code >= 400:
            logger.error("Supabase broker_tokens HTTP %s", r.status_code)
            raise HTTPException(502, "Token storage unavailable")
        return r

    def upsert(self, user_id: Any, provider: Any, ciphertext: Any, expires_at: Any, user_jwt: Any) -> None:
        self._check(self._c.post(self._base, params={"on_conflict": "user_id,provider"},
                                 headers=self._h(user_jwt, {"Prefer": "resolution=merge-duplicates"}),
                                 json={"user_id": user_id, "provider": provider,
                                       "token_ciphertext": ciphertext, "expires_at": expires_at}))

    def get(self, user_id: Any, provider: Any, user_jwt: Any) -> Any:
        rows = self._check(self._c.get(self._base, headers=self._h(user_jwt), params={
            "user_id": f"eq.{user_id}", "provider": f"eq.{provider}", "select": "provider,token_ciphertext,expires_at"})).json()
        return Row(rows[0]) if rows else None

    def list(self, user_id: Any, user_jwt: Any) -> Any:
        rows = self._check(self._c.get(self._base, headers=self._h(user_jwt), params={
            "user_id": f"eq.{user_id}", "select": "provider,token_ciphertext,expires_at"})).json()
        return [Row(r) for r in rows]

    def delete(self, user_id: Any, provider: Any, user_jwt: Any) -> None:
        self._check(self._c.delete(self._base, headers=self._h(user_jwt), params={
            "user_id": f"eq.{user_id}", "provider": f"eq.{provider}"}))


class BrokerTokenService:
    def __init__(self, store: BrokerStore, fernet_key: Optional[str]):
        self.store = store
        self._f = Fernet(fernet_key.encode()) if fernet_key else None

    def _fernet(self) -> Fernet:
        if not self._f:
            raise HTTPException(503, "Broker token storage is not configured (BROKER_TOKEN_KEY).")
        return self._f

    def save(self, user_id: str, provider: str, token: str, expires_at: Optional[datetime], user_jwt: str) -> None:
        ct = self._fernet().encrypt(token.encode()).decode()
        self.store.upsert(user_id, provider, ct, expires_at.isoformat() if expires_at else None, user_jwt)

    def reveal(self, user_id: str, provider: str, user_jwt: str) -> Optional[str]:
        """Decrypted token for server-side use only. Never return this from an API."""
        row = self.store.get(user_id, provider, user_jwt)
        if not row:
            return None
        try:
            return self._fernet().decrypt(str(row["token_ciphertext"]).encode()).decode()
        except InvalidToken:
            logger.error("Could not decrypt a stored broker token (key rotated?)")
            return None

    def connected(self, user_id: str, user_jwt: str) -> List[dict[str, Any]]:
        now = datetime.now(timezone.utc)
        out = []
        for r in self.store.list(user_id, user_jwt):
            exp = r.get("expires_at")
            expired = bool(exp) and datetime.fromisoformat(str(exp)) <= now
            out.append({"provider": r["provider"], "expires_at": exp, "expired": expired})
        return out

    def disconnect(self, user_id: str, provider: str, user_jwt: str) -> None:
        self.store.delete(user_id, provider, user_jwt)


_service: Optional[BrokerTokenService] = None


def get_broker_service() -> BrokerTokenService:
    global _service
    if _service is None:
        s = get_settings()
        if s.supabase_url and s.supabase_anon_key:
            store: BrokerStore = SupabaseBrokerStore(s.supabase_url, s.supabase_anon_key)
        else:
            logger.warning("Supabase REST not configured: broker tokens use a non-durable in-memory store.")
            store = MemoryBrokerStore()
        _service = BrokerTokenService(store, s.broker_token_key)
    return _service


def set_broker_service(svc: Optional[BrokerTokenService]) -> None:
    global _service
    _service = svc
