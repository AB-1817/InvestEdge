"""Structured logging, request ids and route table hygiene."""
import json
import logging

from fastapi.testclient import TestClient

import main
from logging_setup import JsonFormatter, request_id_var
from testing_auth import iter_routes

client = TestClient(main.app)


def test_no_duplicate_routes():
    seen = set()
    for path, methods in iter_routes(main.app.routes):
        for m in methods:
            key = (m, path)
            assert key not in seen, f"duplicate route {key}"
            seen.add(key)
    assert len(seen) > 30  # guard against the walk silently finding nothing


def test_expected_endpoints_still_served():
    paths = {p for p, _ in iter_routes(main.app.routes)}
    for p in ("/api/patterns", "/api/opportunity", "/api/portfolio", "/api/portfolio/doctor", "/api/market/regime",
              "/api/market/indices", "/api/earnings/predict/{symbol}", "/api/earnings/event-study/{symbol}", "/api/earnings/results/{symbol}",
              "/api/news", "/api/news/stream", "/api/news/synthesize", "/api/chat", "/healthz", "/readyz"):
        assert p in paths, p


def test_main_py_is_small_and_title_is_investedge():
    from pathlib import Path
    assert len(Path(main.__file__).read_text(encoding="utf-8").splitlines()) < 220
    assert main.app.title == "InvestEdge API"


def test_response_carries_generated_request_id():
    r = client.get("/healthz")
    assert len(r.headers["x-request-id"]) >= 8


def test_inbound_request_id_is_kept_only_if_safe():
    assert client.get("/healthz", headers={"X-Request-ID": "abc-12345678"}).headers["x-request-id"] == "abc-12345678"
    bad = client.get("/healthz", headers={"X-Request-ID": "x y\"<script>"}).headers["x-request-id"]
    assert "script" not in bad and len(bad) >= 8


def test_access_log_is_json_without_query_string(caplog):
    caplog.set_level(logging.INFO, logger="investedge.access")
    client.get("/healthz?secret=abc123", headers={"X-Request-ID": "req-test-0001"})
    rec = [r for r in caplog.records if r.name == "investedge.access"][-1]
    line = json.loads(JsonFormatter().format(rec))
    assert line["path"] == "/healthz" and line["status"] == 200 and line["method"] == "GET"
    assert "abc123" not in json.dumps(line) and line["duration_ms"] >= 0


def test_formatter_includes_request_id_from_context():
    token = request_id_var.set("rid-from-ctx")
    try:
        rec = logging.LogRecord("x", logging.INFO, "f", 1, "hello %s", ("w",), None)
        assert json.loads(JsonFormatter().format(rec))["request_id"] == "rid-from-ctx"
    finally:
        request_id_var.reset(token)


def test_unhandled_error_returns_request_id_not_details():
    async def boom():
        raise RuntimeError("secret internals")
    main.app.add_api_route("/api/_boom", boom, methods=["GET"])
    try:
        res = TestClient(main.app, raise_server_exceptions=False).get("/api/_boom", headers={"X-Request-ID": "req-boom-0001"})
    finally:
        main.app.router.routes.pop()
    assert res.status_code == 500
    body = res.json()
    assert body["request_id"] == "req-boom-0001" and res.headers["x-request-id"] == "req-boom-0001"
    assert "secret internals" not in res.text
