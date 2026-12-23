from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.config import get_settings

settings = get_settings()


def configure_tracing(app) -> None:
    """DevMind ingests other systems' OpenTelemetry data (Module 4) — this
    is the separate, smaller task of DevMind emitting its OWN traces, so
    its own request latency/errors show up in whatever OTel backend the
    operator points it at (Jaeger, Tempo, a vendor). Two different things
    that happen to share a protocol.

    No-op (returns immediately) if `otel_exporter_endpoint` isn't set, so
    local dev without a collector running doesn't fail or spam warnings.
    """
    if not settings.otel_exporter_endpoint:
        return

    resource = Resource(attributes={SERVICE_NAME: "devmind-backend"})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app)
    HTTPXClientInstrumentor().instrument()
    SQLAlchemyInstrumentor().instrument()
