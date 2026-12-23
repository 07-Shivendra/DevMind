import uuid
from typing import Any

from app.core.logging import get_logger
from app.services.graph_service import GraphService

logger = get_logger(__name__)


def _extract_service_name(resource: dict[str, Any]) -> str | None:
    for attr in resource.get("attributes", []):
        if attr.get("key") == "service.name":
            return attr.get("value", {}).get("stringValue")
    return None


def otlp_json_to_spans(payload: dict[str, Any]) -> list[dict[str, str | None]]:
    """Converts a standard OTLP/JSON trace export (what an OpenTelemetry
    Collector's `otlphttp` exporter produces when configured with
    `encoding: json`) into the flat {service_name, parent_service_name}
    shape `TelemetryIngestionService.ingest_spans` already knows how to
    process. This is what makes "live OTel collector integration" real: a
    real Collector can point `otlphttp.endpoint` at
    `POST /api/v1/telemetry/otlp` and this parses its actual export format,
    rather than requiring a bespoke client to pre-flatten spans first.

    Scope: JSON encoding only, not the (more common in production)
    protobuf encoding — parsing OTLP protobuf needs the generated
    `opentelemetry-proto` message classes as a dependency, which is real
    additional scope not taken on here. Configure the Collector's
    `otlphttp` exporter with `encoding: json` to use this endpoint.
    """
    # spanId -> service_name, built across ALL resourceSpans first, since a
    # span's parent can belong to a different resource (different service)
    # than the span itself — that cross-resource parent/child link is
    # exactly what reveals a service dependency edge.
    span_to_service: dict[str, str] = {}
    span_to_parent: dict[str, str | None] = {}

    for resource_span in payload.get("resourceSpans", []):
        service_name = _extract_service_name(resource_span.get("resource", {})) or "unknown-service"
        for scope_span in resource_span.get("scopeSpans", []):
            for span in scope_span.get("spans", []):
                span_id = span.get("spanId")
                if not span_id:
                    continue
                span_to_service[span_id] = service_name
                span_to_parent[span_id] = span.get("parentSpanId") or None

    spans: list[dict[str, str | None]] = []
    for span_id, service_name in span_to_service.items():
        parent_span_id = span_to_parent.get(span_id)
        parent_service_name = span_to_service.get(parent_span_id) if parent_span_id else None
        spans.append({"service_name": service_name, "parent_service_name": parent_service_name})

    return spans


class TelemetryIngestionService:
    """Module 4 (Observability Ingestion Engine).

    Two ingestion paths, both deriving the same DEPENDS_ON service graph:
    - `ingest_spans`: the simplified custom JSON shape (push-your-own-export)
    - `ingest_otlp_json`: standard OTLP/JSON, for a real OTel Collector

    Prometheus metrics ingestion is a separate service
    (`PrometheusMetricsService`) — the two live apart because they answer
    different questions (dependency structure vs. performance numbers) and
    pull from different systems.
    """

    def __init__(self, graph: GraphService):
        self._graph = graph

    async def ingest_spans(self, repository_id: uuid.UUID, spans: list[dict[str, Any]]) -> dict[str, int]:
        edges: set[tuple[str, str]] = set()
        for span in spans:
            service = span.get("service_name")
            parent = span.get("parent_service_name")
            if service and parent and service != parent:
                edges.add((parent, service))

        for from_service, to_service in edges:
            await self._graph.upsert_service_dependency(from_service, to_service, str(repository_id))

        logger.info("telemetry_ingested", repository_id=str(repository_id), edges=len(edges), spans=len(spans))
        return {"spans_processed": len(spans), "dependency_edges": len(edges)}

    async def ingest_otlp_json(self, repository_id: uuid.UUID, otlp_payload: dict[str, Any]) -> dict[str, int]:
        spans = otlp_json_to_spans(otlp_payload)
        return await self.ingest_spans(repository_id, spans)
