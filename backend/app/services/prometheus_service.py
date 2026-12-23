import uuid

import httpx
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.metric import ServiceMetric

logger = get_logger(__name__)

# PromQL queries assume services are labeled `service` — the most common
# convention (also what OpenTelemetry's `service.name` resource attribute
# maps to via the OTel Collector's Prometheus exporter), but this is a
# convention, not something DevMind can discover automatically. Repos with
# a different label scheme need to adjust these queries — see the
# `metric_queries` param below rather than a hardcoded PromQL string.
DEFAULT_QUERIES = {
    "latency_p99_ms": 'histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket[5m])) by (service, le)) * 1000',
    "error_rate": 'sum(rate(http_requests_total{status=~"5.."}[5m])) by (service) / sum(rate(http_requests_total[5m])) by (service)',
    "throughput_rps": "sum(rate(http_requests_total[5m])) by (service)",
}


class PrometheusMetricsService:
    """Module 4 (Observability Ingestion Engine): the Prometheus half that
    was deferred earlier. Pulls a fixed set of PromQL queries (latency,
    error rate, throughput) and stores the latest value per service in
    Postgres — see `models/metric.py` for why this is a snapshot table, not
    a time-series store.
    """

    def __init__(self, db: AsyncSession, prometheus_url: str):
        self._db = db
        self._prometheus_url = prometheus_url.rstrip("/")

    async def _instant_query(self, promql: str) -> list[dict]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(f"{self._prometheus_url}/api/v1/query", params={"query": promql})
            response.raise_for_status()
            data = response.json()
            if data.get("status") != "success":
                logger.warning("prometheus_query_failed", query=promql, response=data)
                return []
            return data["data"]["result"]

    async def pull_metrics(
        self, organization_id: uuid.UUID, metric_queries: dict[str, str] | None = None
    ) -> dict[str, int]:
        queries = metric_queries or DEFAULT_QUERIES
        ingested = 0

        for metric_name, promql in queries.items():
            try:
                results = await self._instant_query(promql)
            except httpx.HTTPError as exc:
                logger.warning("prometheus_unreachable", metric=metric_name, error=str(exc))
                continue

            for result in results:
                service_name = result.get("metric", {}).get("service")
                if not service_name:
                    continue
                value = float(result["value"][1])

                # Replace-on-pull: this table holds latest-known-value only
                # (see model docstring), so clear any prior row for this
                # (org, service, metric) before inserting the fresh one.
                await self._db.execute(
                    delete(ServiceMetric).where(
                        ServiceMetric.organization_id == organization_id,
                        ServiceMetric.service_name == service_name,
                        ServiceMetric.metric_name == metric_name,
                    )
                )
                self._db.add(
                    ServiceMetric(
                        id=uuid.uuid4(),
                        organization_id=organization_id,
                        service_name=service_name,
                        metric_name=metric_name,
                        value=value,
                    )
                )
                ingested += 1

        await self._db.flush()
        logger.info("prometheus_metrics_ingested", count=ingested)
        return {"metrics_ingested": ingested}
