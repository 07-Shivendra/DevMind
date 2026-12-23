import uuid

from pydantic import BaseModel


class IngestDocumentRequest(BaseModel):
    title: str
    content: str
    doc_type: str = "markdown"
    repository_id: uuid.UUID | None = None
    source_path: str | None = None


class IngestPdfRequest(BaseModel):
    title: str
    pdf_base64: str
    repository_id: uuid.UUID | None = None
    source_path: str | None = None


class DocumentResponse(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: str

    model_config = {"from_attributes": True}


class IngestIncidentRequest(BaseModel):
    title: str
    summary: str
    severity: str = "sev3"
    affected_services: list[str] = []
    occurred_at: str
    related_commit_sha: str | None = None
    resolved_at: str | None = None


class IncidentResponse(BaseModel):
    id: uuid.UUID
    title: str
    severity: str
    affected_services: list[str] | None

    model_config = {"from_attributes": True}


class Span(BaseModel):
    service_name: str
    parent_service_name: str | None = None


class IngestTelemetryRequest(BaseModel):
    repository_id: uuid.UUID
    spans: list[Span]


class IngestTelemetryResponse(BaseModel):
    spans_processed: int
    dependency_edges: int


class IngestMetricsResponse(BaseModel):
    metrics_ingested: int


class ServiceMetricResponse(BaseModel):
    service_name: str
    metric_name: str
    value: float


class IngestGrafanaResponse(BaseModel):
    dashboards_ingested: int


class GrafanaDashboardResponse(BaseModel):
    uid: str
    title: str
    url: str
    folder_title: str | None
    tags: list[str] | None

    model_config = {"from_attributes": True}


class HighRiskService(BaseModel):
    service_name: str
    dependent_count: int
    incident_count: int
    risk_score: float


class DashboardSummaryResponse(BaseModel):
    repository_count: int
    commit_count: int
    pull_request_count: int
    incident_count: int
    incidents_by_severity: dict[str, int]
    document_count: int
    deployment_count: int
    deployment_frequency_per_week: float
    deployment_failure_rate: float
    high_risk_services: list[HighRiskService]


class ImpactAnalysisRequest(BaseModel):
    service_name: str
    max_hops: int = 3


class DependentService(BaseModel):
    service: str
    hops: int


class RelatedIncident(BaseModel):
    incident_id: str
    title: str


class ImpactAnalysisResponse(BaseModel):
    service_name: str
    dependent_services: list[DependentService]
    related_incidents: list[RelatedIncident]
    risk_score: float
