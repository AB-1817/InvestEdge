"""Error reporting (Sentry) and tracing (OpenTelemetry). Both are opt-in via environment variables.

Nothing is sent anywhere unless SENTRY_DSN / OTEL_EXPORTER_OTLP_ENDPOINT is set; the startup log says
which of the two is active so a missing configuration is visible rather than silent.
"""
import logging
from typing import Any, Optional

from fastapi import FastAPI

from config import Settings, get_settings

logger = logging.getLogger("investedge.telemetry")

_SENSITIVE_HEADERS = {"authorization", "cookie", "x-api-key", "apikey"}


def scrub_event(event: dict[str, Any], hint: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Drop credentials and request bodies before an event leaves the process."""
    req = event.get("request")
    if isinstance(req, dict):
        req.pop("data", None)
        req.pop("cookies", None)
        req.pop("query_string", None)
        headers = req.get("headers")
        if isinstance(headers, dict):
            req["headers"] = {k: v for k, v in headers.items() if k.lower() not in _SENSITIVE_HEADERS}
    event.pop("user", None)
    return event


def init_sentry(settings: Settings) -> bool:
    if not settings.sentry_dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.environment,
        release=settings.release or None,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        before_send=scrub_event,  # type: ignore[arg-type]
    )
    return True


def init_tracing(app: FastAPI, settings: Settings) -> bool:
    if not settings.otel_exporter_otlp_endpoint:
        return False
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({
        "service.name": settings.otel_service_name,
        "deployment.environment": settings.environment,
    }))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint)))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, excluded_urls="healthz,readyz,health")
    return True


def init_telemetry(app: FastAPI) -> dict[str, bool]:
    settings = get_settings()
    state = {"sentry": init_sentry(settings), "otel": init_tracing(app, settings)}
    logger.info("telemetry: sentry=%s otel=%s", "on" if state["sentry"] else "off (SENTRY_DSN unset)",
                "on" if state["otel"] else "off (OTEL_EXPORTER_OTLP_ENDPOINT unset)")
    return state
