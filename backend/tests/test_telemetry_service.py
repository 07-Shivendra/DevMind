import pytest

from app.services.telemetry_service import TelemetryIngestionService


class FakeGraphService:
    def __init__(self):
        self.edges: list[tuple[str, str, str]] = []

    async def upsert_service_dependency(self, from_service, to_service, repository_id):
        self.edges.append((from_service, to_service, repository_id))


@pytest.mark.asyncio
async def test_ingest_spans_deduplicates_edges():
    fake_graph = FakeGraphService()
    service = TelemetryIngestionService(graph=fake_graph)

    spans = [
        {"service_name": "OrderService", "parent_service_name": "APIGateway"},
        {"service_name": "OrderService", "parent_service_name": "APIGateway"},  # duplicate
        {"service_name": "PaymentService", "parent_service_name": "OrderService"},
    ]

    result = await service.ingest_spans(repository_id="repo-1", spans=spans)

    assert result["spans_processed"] == 3
    assert result["dependency_edges"] == 2
    assert len(fake_graph.edges) == 2


@pytest.mark.asyncio
async def test_ingest_spans_ignores_self_referencing_spans():
    fake_graph = FakeGraphService()
    service = TelemetryIngestionService(graph=fake_graph)

    spans = [{"service_name": "OrderService", "parent_service_name": "OrderService"}]
    result = await service.ingest_spans(repository_id="repo-1", spans=spans)

    assert result["dependency_edges"] == 0


@pytest.mark.asyncio
async def test_ingest_spans_ignores_spans_without_parent():
    fake_graph = FakeGraphService()
    service = TelemetryIngestionService(graph=fake_graph)

    spans = [{"service_name": "OrderService", "parent_service_name": None}]
    result = await service.ingest_spans(repository_id="repo-1", spans=spans)

    assert result["dependency_edges"] == 0
