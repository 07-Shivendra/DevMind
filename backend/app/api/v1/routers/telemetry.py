from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import uuid

from app.api.v1.deps import enforce_ingestion_rate_limit, get_audit_log_service, get_current_user, get_telemetry_service
from app.core.config import get_settings
from app.db.session import get_db
from app.models.metric import ServiceMetric
from app.models.grafana_dashboard import GrafanaDashboard
from app.models.user import User
from app.schemas.platform import (
    GrafanaDashboardResponse,
    IngestGrafanaResponse,
    IngestMetricsResponse,
    IngestTelemetryRequest,
    IngestTelemetryResponse,
    ServiceMetricResponse,
)
from app.services.audit_log_service import AuditLogService
from app.services.grafana_service import GrafanaService
from app.services.prometheus_service import PrometheusMetricsService
from app.services.telemetry_service import TelemetryIngestionService

router = APIRouter(prefix="/telemetry", tags=["telemetry"])
settings = get_settings()


@router.post("/spans", response_model=IngestTelemetryResponse, dependencies=[Depends(enforce_ingestion_rate_limit)])
async def ingest_spans(
    payload: IngestTelemetryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    telemetry: TelemetryIngestionService = Depends(get_telemetry_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Import exported OpenTelemetry spans to derive the runtime service
    dependency graph. This is a push endpoint (send your export here) — a
    live OTel collector integration is still a roadmap item, see
    docs/ROADMAP.md."""
    result = await telemetry.ingest_spans(
        repository_id=payload.repository_id,
        spans=[s.model_dump() for s in payload.spans],
    )
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="telemetry.ingest_spans",
        resource_type="repository",
        resource_id=str(payload.repository_id),
        metadata=result,
    )
    await db.commit()
    return IngestTelemetryResponse(**result)


@router.post("/otlp", response_model=IngestTelemetryResponse, dependencies=[Depends(enforce_ingestion_rate_limit)])
async def ingest_otlp(
    request: Request,
    repository_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    telemetry: TelemetryIngestionService = Depends(get_telemetry_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Accepts a standard OTLP/JSON trace export — point a real
    OpenTelemetry Collector's `otlphttp` exporter (with `encoding: json`)
    at this URL (append `?repository_id=<uuid>`) to get live traces flowing
    into the service dependency graph, instead of hand-building the
    simplified span format `/telemetry/spans` expects. See
    `services/telemetry_service.py::otlp_json_to_spans` for the parser and
    its protobuf-not-supported scope note.
    """
    payload = await request.json()
    result = await telemetry.ingest_otlp_json(repository_id=repository_id, otlp_payload=payload)
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="telemetry.ingest_otlp",
        resource_type="repository",
        resource_id=str(repository_id),
        metadata=result,
    )
    await db.commit()
    return IngestTelemetryResponse(**result)


@router.post("/metrics/pull", response_model=IngestMetricsResponse, dependencies=[Depends(enforce_ingestion_rate_limit)])
async def pull_metrics(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Pulls the current latency/error-rate/throughput snapshot from
    Prometheus. Meant to be called on a schedule — see
    `/admin/pull-all-metrics` and infra/helm/devmind/templates/cronjobs.yaml
    for the scheduled version of this same operation."""
    service = PrometheusMetricsService(db=db, prometheus_url=settings.prometheus_url)
    result = await service.pull_metrics(organization_id=user.organization_id)
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="telemetry.pull_metrics",
        metadata=result,
    )
    await db.commit()
    return IngestMetricsResponse(**result)


@router.get("/metrics/{service_name}", response_model=list[ServiceMetricResponse])
async def get_service_metrics(
    service_name: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = await db.scalars(
        select(ServiceMetric).where(
            ServiceMetric.organization_id == user.organization_id,
            ServiceMetric.service_name == service_name,
        )
    )
    return list(rows.all())


@router.post("/grafana/pull", response_model=IngestGrafanaResponse, dependencies=[Depends(enforce_ingestion_rate_limit)])
async def pull_grafana_dashboards(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Grafana dashboard metadata ingestion — the last piece of Module 4's
    original OTel/Prometheus/Grafana scope. Metadata only (title, URL,
    folder, tags); panel data stays in Grafana."""
    service = GrafanaService(db=db, grafana_url=settings.grafana_url, api_token=settings.grafana_api_token)
    result = await service.pull_dashboards(organization_id=user.organization_id)
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="telemetry.pull_grafana_dashboards",
        metadata=result,
    )
    await db.commit()
    return IngestGrafanaResponse(**result)


@router.get("/grafana/dashboards", response_model=list[GrafanaDashboardResponse])
async def list_grafana_dashboards(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(GrafanaDashboard).where(GrafanaDashboard.organization_id == user.organization_id)
    )
    return list(rows.all())
