from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends

from app.api.v1.deps import (
    ServicePrincipal,
    get_audit_log_service,
    get_current_user,
    get_embedding_provider,
    get_github_service,
    get_graph_service,
    get_service_principal,
    get_vector_service,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.user import Organization, User
from app.repositories.repository_repository import RepositoryRepository
from app.schemas.auth import AuditLogResponse
from app.services.audit_log_service import AuditLogService
from app.services.github_service import GitHubService
from app.services.graph_service import GraphService
from app.services.ingestion_service import IngestionService
from app.services.prometheus_service import PrometheusMetricsService
from app.services.vector_service import VectorService

router = APIRouter(prefix="/admin", tags=["admin"])
logger = get_logger(__name__)
settings = get_settings()

_ADMIN_ROLES = {"owner", "admin"}

# These two endpoints exist specifically for the scheduler (see the k8s
# CronJobs in infra/helm/devmind/templates/cronjobs.yaml, or
# scripts/scheduler.py for docker-compose) — everything else in the API is
# triggered by a human action; these are triggered on a timer instead. Both
# require an API key (not a JWT), since a CronJob has no human session.
#
# An org-scoped key syncs just that org (unchanged behavior). A system key
# (created via scripts/create_system_api_key.py — never via HTTP, see that
# script's docstring) iterates EVERY organization, which is what makes
# "one scheduler syncs the whole platform" possible instead of needing one
# CronJob per tenant.


async def _sync_org(
    organization_id, db: AsyncSession, github: GitHubService, vectors: VectorService, graph: GraphService
) -> dict:
    repos = RepositoryRepository(db)
    repositories = await repos.list(organization_id)
    ingestion = IngestionService(db=db, github=github, vectors=vectors, embeddings=get_embedding_provider(), graph=graph)

    results = {}
    for repo in repositories:
        try:
            repo.is_syncing = True
            await db.flush()
            results[repo.full_name] = await ingestion.sync_repository(repo)
        except Exception as exc:  # noqa: BLE001 - one repo failing shouldn't stop the batch
            logger.warning("scheduled_sync_failed", repository=repo.full_name, error=str(exc))
            results[repo.full_name] = {"error": str(exc)}
        finally:
            repo.is_syncing = False

    return {"repository_count": len(repositories), "results": results}


@router.post("/sync-all-repositories")
async def sync_all_repositories(
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db),
    github: GitHubService = Depends(get_github_service),
    vectors: VectorService = Depends(get_vector_service),
    graph: GraphService = Depends(get_graph_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    if principal.is_system:
        org_ids = (await db.scalars(select(Organization.id))).all()
        per_org = {}
        for org_id in org_ids:
            per_org[str(org_id)] = await _sync_org(org_id, db, github, vectors, graph)
        audit.record(
            organization_id=None,
            user_id=None,
            action="scheduler.sync_all.system",
            metadata={"organization_count": len(org_ids), "api_key": principal.api_key_name},
        )
        await db.commit()
        return {"scope": "all_organizations", "organization_count": len(org_ids), "per_org": per_org}

    result = await _sync_org(principal.organization_id, db, github, vectors, graph)
    audit.record(
        organization_id=principal.organization_id,
        user_id=None,
        action="scheduler.sync_all",
        metadata={**result, "api_key": principal.api_key_name},
    )
    await db.commit()
    return {"scope": "single_organization", **result}


async def _pull_org_metrics(organization_id, db: AsyncSession) -> dict:
    service = PrometheusMetricsService(db=db, prometheus_url=settings.prometheus_url)
    return await service.pull_metrics(organization_id=organization_id)


@router.post("/pull-all-metrics")
async def pull_all_metrics(
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    if principal.is_system:
        org_ids = (await db.scalars(select(Organization.id))).all()
        per_org = {}
        for org_id in org_ids:
            per_org[str(org_id)] = await _pull_org_metrics(org_id, db)
        audit.record(
            organization_id=None,
            user_id=None,
            action="scheduler.pull_metrics.system",
            metadata={"organization_count": len(org_ids), "api_key": principal.api_key_name},
        )
        await db.commit()
        return {"scope": "all_organizations", "organization_count": len(org_ids), "per_org": per_org}

    result = await _pull_org_metrics(principal.organization_id, db)
    audit.record(
        organization_id=principal.organization_id,
        user_id=None,
        action="scheduler.pull_metrics",
        metadata={**result, "api_key": principal.api_key_name},
    )
    await db.commit()
    return {"scope": "single_organization", **result}


@router.post("/refresh-secrets")
async def refresh_secrets(principal: ServicePrincipal = Depends(get_service_principal)):
    """Clears the process-level caches on Settings/secrets-provider/LLM
    provider factories so the NEXT request picks up rotated values, without
    a pod restart. Deliberately system-key-only — this affects every
    request in the process, not just the caller's org.

    HONEST LIMITATION: this closes the gap for values read fresh from
    `get_settings()` on each call, but a few things are constructed once
    and held for the process lifetime regardless (the SQLAlchemy engine in
    db/session.py, the Neo4j driver in GraphService) — rotating the DB
    password still needs a restart to take effect on those. Full
    zero-downtime rotation of connection-level secrets is real scope not
    attempted here; this endpoint handles the common case (API keys,
    webhook URLs, feature flags) honestly, not the harder case.
    """
    if not principal.is_system:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only system API keys can refresh secrets")

    from app.core.config import get_settings as _get_settings
    from app.core.secrets import get_secrets_provider as _get_secrets_provider
    from app.llm.factory import get_embedding_provider as _get_embedding_provider, get_llm_provider as _get_llm_provider

    _get_settings.cache_clear()
    _get_secrets_provider.cache_clear()
    _get_llm_provider.cache_clear()
    _get_embedding_provider.cache_clear()

    logger.info("secrets_refreshed", api_key=principal.api_key_name)
    return {
        "status": "refreshed",
        "note": "Settings/provider caches cleared. Engine-level connections (DB, Neo4j) still need a restart to rotate.",
    }


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The read half of audit logging — writing an audit trail nobody can
    view isn't actually an audit trail. Owner/admin only, same reasoning as
    API key management: this is org-sensitive operational history, not
    something every member role should see by default.
    """
    if user.role not in _ADMIN_ROLES:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owners/admins can view the audit log")

    rows = await db.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id == user.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 500))
        .offset(offset)
    )

    # Manual mapping, not response_model's automatic from_attributes: the
    # ORM attribute is `metadata_` (SQLAlchemy reserves `metadata` on
    # declarative models — see models/audit_log.py), so it needs an
    # explicit rename to the `metadata` field the API actually exposes.
    return [
        AuditLogResponse(
            id=row.id,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            metadata=row.metadata_,
            created_at=row.created_at.isoformat(),
        )
        for row in rows.all()
    ]
