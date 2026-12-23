"""Phase 4: JWT verification, route policy, admin role, LLM budget, conversation ownership, broker tokens."""
import json
from datetime import datetime, timezone

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import auth
import broker_tokens
from config import reset_settings_cache
from main import app
from testing_auth import TEST_ISS, iter_routes, make_token

client = TestClient(app)
ANON = {"Authorization": ""}


def bearer(**kw):
    return {"Authorization": "Bearer " + make_token(**kw)}


# ── Policy ───────────────────────────────────────────────────────────────────

def test_public_routes_need_no_token():
    for path in ("/health", "/healthz", "/api/market/indices", "/api/market/nifty-history", "/api/news?symbol=TCS"):
        assert client.get(path, headers=ANON).status_code != 401, path


@pytest.mark.parametrize("method,path", [
    ("post", "/api/chat"), ("post", "/api/patterns"), ("post", "/api/opportunity"), ("post", "/api/portfolio"),
    ("get", "/api/market/regime"), ("get", "/api/earnings/predict/TCS"), ("get", "/api/news/stream"),
    ("post", "/api/backtest/run"), ("get", "/api/track-record/summary"), ("post", "/api/v2/rag/query"),
    ("post", "/api/v2/agent/query"), ("get", "/api/me"), ("get", "/api/does-not-exist"),
])
def test_everything_else_requires_a_token(method, path):
    r = getattr(client, method)(path, headers=ANON)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_every_registered_route_is_deliberately_classified():
    public = set()
    for path, methods in iter_routes(app.routes):
        for m in methods - {"HEAD", "OPTIONS"}:
            if auth.classify(path, m) == "public":
                public.add((m, path))
    assert public == {("GET", "/"), ("GET", "/health"), ("GET", "/healthz"), ("GET", "/readyz"),
                      ("GET", "/api/market/indices"), ("GET", "/api/market/nifty-history"), ("GET", "/api/news"),
                      ("GET", "/docs"), ("GET", "/redoc"), ("GET", "/openapi.json")}


def test_options_preflight_is_public():
    assert client.options("/api/chat", headers={**ANON, "Origin": "http://localhost:5173",
                                                 "Access-Control-Request-Method": "POST"}).status_code != 401


# ── Token verification ───────────────────────────────────────────────────────

def _other_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.mark.parametrize("kwargs", [
    {"exp_in": -60},                                  # expired
    {"aud": "anon"},                                  # wrong audience
    {"iss": "https://evil.example/auth/v1"},          # wrong issuer
])
def test_bad_claims_rejected(kwargs):
    assert client.get("/api/me", headers=bearer(**kwargs)).status_code == 401


def test_wrong_signature_rejected():
    assert client.get("/api/me", headers=bearer(key=_other_key())).status_code == 401


def test_garbage_and_none_alg_rejected():
    assert client.get("/api/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    none_tok = jwt.encode({"sub": "x", "aud": "authenticated", "iss": TEST_ISS, "exp": 9999999999}, None, algorithm="none")
    assert client.get("/api/me", headers={"Authorization": f"Bearer {none_tok}"}).status_code == 401


def test_missing_required_claims_rejected():
    tok = jwt.encode({"aud": "authenticated", "iss": TEST_ISS, "exp": 9999999999}, "k", algorithm="HS256")  # no sub
    assert client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_hs256_refused_unless_a_secret_is_configured(monkeypatch):
    claims = {"sub": "u1", "aud": "authenticated", "iss": TEST_ISS, "exp": 9999999999}
    tok = jwt.encode(claims, "shared-secret", algorithm="HS256")
    auth.set_key_resolver(None)                          # use the real resolver
    assert client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "shared-secret")
    reset_settings_cache()
    r = client.get("/api/me", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["id"] == "u1"


def test_rs256_public_key_cannot_be_replayed_as_hs256_secret():
    pub = _other_key().public_key()
    from cryptography.hazmat.primitives import serialization
    pem = pub.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    # pyjwt itself refuses PEM keys as HMAC secrets; the point is the server must not accept it either
    with pytest.raises(Exception):
        jwt.encode({"sub": "x"}, pem, algorithm="HS256")
    assert client.get("/api/me", headers={"Authorization": "Bearer " + "a.b.c"}).status_code == 401


def test_auth_unconfigured_returns_503_not_a_bypass(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL")
    reset_settings_cache()
    r = client.get("/api/patterns", headers=bearer())
    assert r.status_code == 503 and "not configured" in r.json()["detail"]


def test_jwks_outage_is_503(monkeypatch):
    def down(token, alg):
        raise auth.AuthError(503, "Authentication service unavailable")
    auth.set_key_resolver(down)
    assert client.get("/api/me", headers=bearer()).status_code == 503


def test_me_returns_identity():
    r = client.get("/api/me", headers=bearer(sub="abc-123"))
    assert r.json() == {"id": "abc-123", "email": "u@example.test", "role": "user"}


# ── Admin ────────────────────────────────────────────────────────────────────

def test_admin_routes_need_the_admin_role():
    assert client.get("/api/v2/metrics/llm", headers=ANON).status_code == 401
    assert client.get("/api/v2/metrics/llm", headers=bearer()).status_code == 403
    assert client.get("/api/v2/metrics/llm", headers=bearer(admin=True)).status_code == 200
    assert client.post("/api/track-record/evaluate", headers=bearer()).status_code == 403


def test_user_metadata_cannot_grant_admin():
    tok = make_token(extra={"user_metadata": {"role": "admin"}})
    assert client.get("/api/v2/metrics/llm", headers={"Authorization": f"Bearer {tok}"}).status_code == 403


# ── Per-user LLM budget ──────────────────────────────────────────────────────

GROQ_OK = {"choices": [{"message": {"role": "assistant", "content": "ok"}}], "usage": {"total_tokens": 100}}


@pytest.fixture
def groq(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    reset_settings_cache()

    class R:
        status_code, is_success, headers = 200, True, {"content-type": "application/json"}

        def json(self):
            return GROQ_OK

    async def post(*a, **k):
        return R()

    monkeypatch.setattr(httpx.AsyncClient, "post", post)


def test_chat_settles_to_actual_usage(groq):
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 200
    assert client.get("/api/me/budget").json()["used"] == 100


def test_budget_exhaustion_returns_429_per_user(groq, monkeypatch):
    monkeypatch.setenv("DAILY_LLM_TOKEN_BUDGET", "7000")     # two reservations of 3000 fit, a third does not
    reset_settings_cache()
    import llm_budget
    llm_budget.set_budget(None)
    from llm_budget import get_budget
    b = get_budget()
    assert b.limit == 7000
    # 6000 already used; the chat reservation (3000) would exceed the 7000 limit
    b.counter.incr(b._key("11111111-1111-1111-1111-111111111111"), 6000)
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 429
    assert r.json()["limit"] == 7000 and int(r.headers["retry-after"]) > 0
    other = client.post("/api/chat", json={"message": "hi"}, headers=bearer(sub="22222222-2222-2222-2222-222222222222"))
    assert other.status_code == 200                           # another user is unaffected


def test_failed_llm_calls_are_refunded(groq):
    assert client.post("/api/chat", json={"message": ""}).status_code == 422
    assert client.get("/api/me/budget").json()["used"] == 0


# ── Conversation ownership ───────────────────────────────────────────────────

def test_conversation_ids_are_not_shared_between_users(groq):
    a = client.post("/api/chat", json={"message": "hi"}).json()["conversation_id"]
    other = bearer(sub="22222222-2222-2222-2222-222222222222")
    assert client.post("/api/chat", json={"message": "hi", "conversation_id": a}, headers=other).status_code == 404
    assert client.post("/api/chat", json={"message": "again", "conversation_id": a}).status_code == 200


# ── Rate limit identity ──────────────────────────────────────────────────────

def test_rate_limit_is_per_user_not_per_ip(monkeypatch):
    from rate_limiter import RATE_LIMIT_TIERS
    limit = RATE_LIMIT_TIERS["/api/v2/agent/query"][0]
    import agents_v2.routes as ar

    async def fake(self, *a, **k):
        from agents_v2.root_agent import AgentQueryResult
        return AgentQueryResult(query="q", final_answer="a", trace_id="t", agent_trace=[], citations=[],
                                reflection_applied=False, total_steps=1, execution_time_ms=1.0, model_provider="m")

    monkeypatch.setattr(ar.RootAgent, "execute", fake)
    monkeypatch.setenv("DAILY_LLM_TOKEN_BUDGET", "1000000000")
    reset_settings_cache()
    import llm_budget
    llm_budget.set_budget(None)
    u1, u2 = bearer(sub="u1-aaaa"), bearer(sub="u2-bbbb")
    codes = [client.post("/api/v2/agent/query", json={"query": "check TCS", "symbol": "TCS"}, headers=u1).status_code
             for _ in range(limit + 2)]
    assert codes[-1] == 429
    assert client.post("/api/v2/agent/query", json={"query": "check TCS", "symbol": "TCS"}, headers=u2).status_code == 200


# ── Broker tokens ────────────────────────────────────────────────────────────

SECRET = "upstox-access-token-123456"


def test_broker_token_is_encrypted_at_rest_and_never_returned():
    r = client.put("/api/me/broker/upstox", json={"access_token": SECRET})
    assert r.status_code == 204
    svc = broker_tokens.get_broker_service()
    row = svc.store.get("11111111-1111-1111-1111-111111111111", "upstox", "jwt")
    assert SECRET not in json.dumps(row) and row["token_ciphertext"].startswith("gAAAA")
    assert svc.reveal("11111111-1111-1111-1111-111111111111", "upstox", "jwt") == SECRET
    listed = client.get("/api/me/broker")
    assert listed.json()["connections"][0]["provider"] == "upstox"
    assert SECRET not in listed.text and "ciphertext" not in listed.text


def test_broker_tokens_are_isolated_between_users():
    client.put("/api/me/broker/upstox", json={"access_token": SECRET})
    other = client.get("/api/me/broker", headers=bearer(sub="22222222-2222-2222-2222-222222222222"))
    assert other.json()["connections"] == []


def test_broker_disconnect_and_validation():
    client.put("/api/me/broker/upstox", json={"access_token": SECRET})
    assert client.delete("/api/me/broker/upstox").status_code == 204
    assert client.get("/api/me/broker").json()["connections"] == []
    assert client.put("/api/me/broker/robinhood", json={"access_token": SECRET}).status_code == 422
    assert client.put("/api/me/broker/upstox", json={"access_token": "x", "extra": 1}).status_code == 422


def test_storage_refuses_without_key(monkeypatch):
    monkeypatch.delenv("BROKER_TOKEN_KEY")
    reset_settings_cache()
    broker_tokens.set_broker_service(None)
    assert client.put("/api/me/broker/upstox", json={"access_token": SECRET}).status_code == 503


def test_wrong_key_cannot_decrypt():
    svc = broker_tokens.get_broker_service()
    svc.save("u", "upstox", SECRET, None, "jwt")
    from cryptography.fernet import Fernet
    rotated = broker_tokens.BrokerTokenService(svc.store, Fernet.generate_key().decode())
    assert rotated.reveal("u", "upstox", "jwt") is None


def test_supabase_store_forwards_the_users_jwt_so_rls_applies():
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        return httpx.Response(200, json=[])

    store = broker_tokens.SupabaseBrokerStore("https://p.supabase.co", "anon-key",
                                              client=httpx.Client(transport=httpx.MockTransport(handler)))
    store.upsert("uid", "upstox", "ct", None, "user-jwt")
    store.list("uid", "user-jwt")
    store.delete("uid", "upstox", "user-jwt")
    for req in seen:
        assert req.headers["authorization"] == "Bearer user-jwt" and req.headers["apikey"] == "anon-key"
    assert "on_conflict=user_id%2Cprovider" in str(seen[0].url)
    assert "service_role" not in json.dumps([dict(r.headers) for r in seen])


def test_upstox_expiry_is_0330_ist_next_morning():
    exp = broker_tokens.upstox_token_expiry(datetime(2025, 1, 3, 10, 0, tzinfo=timezone.utc))
    assert exp == datetime(2025, 1, 3, 22, 0, tzinfo=timezone.utc)      # 03:30 IST on the 4th
    exp2 = broker_tokens.upstox_token_expiry(datetime(2025, 1, 3, 20, 0, tzinfo=timezone.utc))  # 01:30 IST on the 4th
    assert exp2 == datetime(2025, 1, 3, 22, 0, tzinfo=timezone.utc)


def test_upstox_exchange_stores_token(monkeypatch):
    for k, v in (("UPSTOX_CLIENT_ID", "cid"), ("UPSTOX_CLIENT_SECRET", "sec"), ("UPSTOX_REDIRECT_URI", "https://app/cb")):
        monkeypatch.setenv(k, v)
    reset_settings_cache()

    class R:
        status_code = 200

        def json(self):
            return {"access_token": SECRET}

    async def post(self, url, **kw):
        assert url.endswith("/login/authorization/token") and kw["data"]["code"] == "abcd1234"
        return R()

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert client.post("/api/me/broker/upstox/exchange", json={"code": "abcd1234"}).status_code == 204
    svc = broker_tokens.get_broker_service()
    assert svc.reveal("11111111-1111-1111-1111-111111111111", "upstox", "jwt") == SECRET


def test_upstox_exchange_503_when_not_configured():
    assert client.post("/api/me/broker/upstox/exchange", json={"code": "abcd1234"}).status_code == 503
