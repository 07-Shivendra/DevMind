from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_audit_log_service, get_current_user, get_incident_service
from app.db.session import get_db
from app.models.incident import Incident
from app.models.user import User
from app.schemas.platform import IncidentResponse, IngestIncidentRequest
from app.services.audit_log_service import AuditLogService
from app.services.incident_service import IncidentIngestionService

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentResponse])
async def list_incidents(
    limit: int = 50, offset: int = 0, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = await db.scalars(
        select(Incident)
        .where(Incident.organization_id == user.organization_id)
        .order_by(Incident.created_at.desc())
        .limit(min(limit, 200))
        .offset(offset)
    )
    return list(rows.all())


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
async def ingest_incident(
    payload: IngestIncidentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    incidents: IncidentIngestionService = Depends(get_incident_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Manual/webhook incident import. Links the incident to affected
    services (and the causing commit, if given) in the knowledge graph so
    the Risk Analysis Agent can surface it in blast-radius answers."""
    incident = await incidents.ingest_incident(
        organization_id=user.organization_id,
        title=payload.title,
        summary=payload.summary,
        severity=payload.severity,
        affected_services=payload.affected_services,
        occurred_at=payload.occurred_at,
        related_commit_sha=payload.related_commit_sha,
        resolved_at=payload.resolved_at,
    )
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="incident.ingest",
        resource_type="incident",
        resource_id=str(incident.id),
        metadata={"title": payload.title, "severity": payload.severity},
    )
    await db.commit()
    return incident
