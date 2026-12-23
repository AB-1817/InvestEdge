import telemetry
from config import get_settings


def test_scrub_removes_credentials_bodies_and_user():
    event = {"request": {"headers": {"Authorization": "Bearer x", "X-Api-Key": "k", "Accept": "json"},
                         "data": {"password": "p"}, "cookies": {"s": "1"}, "query_string": "token=abc"},
             "user": {"email": "a@b.c"}}
    out = telemetry.scrub_event(event)
    assert out["request"]["headers"] == {"Accept": "json"}
    assert "data" not in out["request"] and "cookies" not in out["request"] and "query_string" not in out["request"]
    assert "user" not in out


def test_telemetry_is_off_without_configuration(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    s = get_settings()
    assert telemetry.init_sentry(s) is False
    assert telemetry.init_tracing(object(), s) is False  # type: ignore[arg-type]
