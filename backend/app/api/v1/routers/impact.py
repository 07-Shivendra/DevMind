from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_audit_log_service, get_current_user, get_graph_service
from app.db.session import get_db
from app.models.user import User
from app.schemas.platform import DependentService, ImpactAnalysisRequest, ImpactAnalysisResponse, RelatedIncident
from app.services.audit_log_service import AuditLogService
from app.services.graph_service import GraphService
from app.services.risk_scoring import compute_risk_score

router = APIRouter(prefix="/impact", tags=["impact"])


@router.post("/analyze", response_model=ImpactAnalysisResponse)
async def analyze_impact(
    payload: ImpactAnalysisRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    graph: GraphService = Depends(get_graph_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Module 9 (Impact Analysis) as a direct, structured API — the chat
    endpoint answers the same question in prose via RiskAnalysisAgent +
    IncidentAgent, but a UI that wants to render a dependency graph or a
    risk badge needs structured data, not a paragraph. Both paths query the
    same GraphService methods, so they can never disagree.
    """
    dependents = await graph.blast_radius(payload.service_name, max_hops=payload.max_hops)
    incidents = await graph.related_incidents(payload.service_name)
    risk_score = compute_risk_score(len(dependents), len(incidents))

    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="impact.analyze",
        resource_type="service",
        resource_id=payload.service_name,
        metadata={"risk_score": risk_score, "dependent_count": len(dependents)},
    )
    await db.commit()

    return ImpactAnalysisResponse(
        service_name=payload.service_name,
        dependent_services=[DependentService(**d) for d in dependents],
        related_incidents=[RelatedIncident(**i) for i in incidents],
        risk_score=risk_score,
    )
