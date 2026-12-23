from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_graph_service
from app.db.session import get_db
from app.models.deployment import Deployment
from app.models.document import Document
from app.models.incident import Incident
from app.models.repository import Commit, PullRequest, Repository
from app.models.user import User
from app.schemas.platform import DashboardSummaryResponse, HighRiskService
from app.services.graph_service import GraphService
from app.services.risk_scoring import compute_risk_score

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

# Deployment frequency is computed over a trailing 4-week window — long
# enough to smooth out a quiet week, short enough that a stale, long-dormant
# repo doesn't show a misleadingly "healthy" all-time average.
FREQUENCY_WINDOW_DAYS = 28


@router.get("/summary", response_model=DashboardSummaryResponse)
async def dashboard_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    graph: GraphService = Depends(get_graph_service),
):
    """Module 10 (Executive Dashboard): repo/commit/PR/doc/incident counts,
    plus deployment frequency, deployment failure rate, and a high-risk
    services list computed from the knowledge graph — the two pieces that
    were previously flagged as blocked on missing data are populated now
    that CI/CD ingestion (Deployment records) and the graph's
    `top_services_by_risk` query both exist.
    """
    org_id = user.organization_id

    repo_count = await db.scalar(
        select(func.count(Repository.id)).where(Repository.organization_id == org_id)
    )
    commit_count = await db.scalar(
        select(func.count(Commit.id))
        .join(Repository, Commit.repository_id == Repository.id)
        .where(Repository.organization_id == org_id)
    )
    pr_count = await db.scalar(
        select(func.count(PullRequest.id))
        .join(Repository, PullRequest.repository_id == Repository.id)
        .where(Repository.organization_id == org_id)
    )
    doc_count = await db.scalar(select(func.count(Document.id)).where(Document.organization_id == org_id))

    incident_rows = await db.execute(
        select(Incident.severity, func.count(Incident.id))
        .where(Incident.organization_id == org_id)
        .group_by(Incident.severity)
    )
    by_severity = dict(incident_rows.all())
    incident_count = sum(by_severity.values())

    # Deployment frequency + failure rate over the trailing window.
    # `deployed_at` is stored as a string (raw GitHub API timestamp, see
    # models/deployment.py) rather than a proper datetime column — this
    # comparison is done in Python rather than a SQL date filter as a
    # result. Fine at MVP data volumes; worth an index + proper DateTime
    # column if this table grows into the millions of rows.
    deployment_rows = await db.scalars(
        select(Deployment)
        .join(Repository, Deployment.repository_id == Repository.id)
        .where(Repository.organization_id == org_id)
    )
    deployments = list(deployment_rows.all())
    deployment_count = len(deployments)

    cutoff = datetime.now(timezone.utc) - timedelta(days=FREQUENCY_WINDOW_DAYS)
    recent = []
    for d in deployments:
        try:
            deployed_at = datetime.fromisoformat(d.deployed_at.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            continue
        if deployed_at >= cutoff:
            recent.append(d)

    deployment_frequency = round(len(recent) / (FREQUENCY_WINDOW_DAYS / 7), 2) if recent else 0.0
    failed = sum(1 for d in recent if d.status != "success")
    failure_rate = round(failed / len(recent), 3) if recent else 0.0

    # High-risk services: single graph query, not N calls to blast_radius.
    risk_rows = await graph.top_services_by_risk(limit=5)
    high_risk_services = [
        HighRiskService(
            service_name=r["service_name"],
            dependent_count=r["dependent_count"],
            incident_count=r["incident_count"],
            risk_score=compute_risk_score(r["dependent_count"], r["incident_count"]),
        )
        for r in risk_rows
    ]

    return DashboardSummaryResponse(
        repository_count=repo_count or 0,
        commit_count=commit_count or 0,
        pull_request_count=pr_count or 0,
        incident_count=incident_count,
        incidents_by_severity=by_severity,
        document_count=doc_count or 0,
        deployment_count=deployment_count,
        deployment_frequency_per_week=deployment_frequency,
        deployment_failure_rate=failure_rate,
        high_risk_services=high_risk_services,
    )
