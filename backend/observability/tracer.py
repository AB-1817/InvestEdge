"""
Local trace contexts for InvestEdge. No external tracing backend is integrated (Langfuse was
claimed earlier but never installed); OpenTelemetry/Sentry export is planned for the CI/CD phase.
"""
import logging
import uuid
from typing import Any, Dict, List, Optional

logger = logging.getLogger("investedge.observability.tracer")


class NullSpan:
    """Zero-overhead fallback span context."""
    def __init__(self, span_id: str, name: str, trace_id: str, parent_id: Optional[str] = None):
        self.span_id = span_id
        self.name = name
        self.trace_id = trace_id
        self.parent_id = parent_id
        self.status = "success"
        self.output = None

    def end(self, output: Any = None, status: str = "success", level: Optional[str] = None) -> None:
        self.output = output
        self.status = status

    def event(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        pass

    def generation(self, name: str, model: str = "", input: Any = None, output: Any = None, usage: Optional[Dict[str, Any]] = None) -> Any:
        return self


class NullTrace:
    """Zero-overhead fallback trace context."""
    def __init__(self, trace_id: str, name: str, session_id: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None):
        self.id = trace_id
        self.name = name
        self.session_id = session_id
        self.metadata = metadata or {}

    def span(self, name: str, metadata: Optional[Dict[str, Any]] = None, input: Any = None) -> NullSpan:
        span_id = f"span_{uuid.uuid4().hex[:12]}"
        return NullSpan(span_id=span_id, name=name, trace_id=self.id)

    def generation(self, name: str, model: str = "", input: Any = None, output: Any = None, usage: Optional[Dict[str, Any]] = None) -> NullSpan:
        span_id = f"gen_{uuid.uuid4().hex[:12]}"
        return NullSpan(span_id=span_id, name=name, trace_id=self.id)

    def update(self, output: Any = None, metadata: Optional[Dict[str, Any]] = None) -> None:
        if metadata:
            self.metadata.update(metadata)


class ObservabilityTracer:
    """Creates local trace contexts (ids, spans). Nothing is exported to a third-party service;
    LLM call metrics are persisted separately in llm_metrics."""

    def create_trace(
        self,
        name: str,
        trace_id: Optional[str] = None,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
    ) -> NullTrace:
        tid = trace_id or f"trace_{uuid.uuid4().hex[:16]}"
        return NullTrace(trace_id=tid, name=name, session_id=session_id, metadata=metadata)

    def flush(self) -> None:
        pass


# Global singleton tracer
_TRACER_INSTANCE: Optional[ObservabilityTracer] = None


def get_tracer() -> ObservabilityTracer:
    """Returns singleton tracer instance."""
    global _TRACER_INSTANCE
    if _TRACER_INSTANCE is None:
        _TRACER_INSTANCE = ObservabilityTracer()
    return _TRACER_INSTANCE

