import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    enforce_ingestion_rate_limit,
    get_audit_log_service,
    get_current_user,
    get_ingestion_service,
    get_repository_repository,
)
from app.db.session import get_db
from app.models.repository import Repository
from app.models.user import User
from app.repositories.repository_repository import RepositoryRepository
from app.schemas.repository import ConnectRepositoryRequest, RepositoryResponse, SyncResultResponse
from app.services.audit_log_service import AuditLogService
from app.services.ingestion_service import IngestionService

router = APIRouter(prefix="/repositories", tags=["repositories"])


@router.post("", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def connect_repository(
    payload: ConnectRepositoryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    repos: RepositoryRepository = Depends(get_repository_repository),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    repo = Repository(
        id=uuid.uuid4(),
        organization_id=user.organization_id,
        github_owner=payload.github_owner,
        github_name=payload.github_name,
        default_branch=payload.default_branch,
    )
    repos.add(repo)
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="repository.connect",
        resource_type="repository",
        resource_id=str(repo.id),
        metadata={"github_owner": repo.github_owner, "github_name": repo.github_name},
    )
    await db.commit()
    await db.refresh(repo)
    return repo


@router.get("", response_model=list[RepositoryResponse])
async def list_repositories(
    user: User = Depends(get_current_user),
    repos: RepositoryRepository = Depends(get_repository_repository),
):
    return await repos.list(user.organization_id)


@router.post(
    "/{repository_id}/sync",
    response_model=SyncResultResponse,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
)
async def sync_repository(
    repository_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    repos: RepositoryRepository = Depends(get_repository_repository),
    ingestion: IngestionService = Depends(get_ingestion_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    # Tenant isolation lives in RepositoryRepository.get() now — every
    # caller gets the same org_id filter for free, instead of each router
    # remembering to hand-check it.
    repo = await repos.get(repository_id, user.organization_id)
    if not repo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repository not found")

    repo.is_syncing = True
    await db.flush()

    sync_error: Exception | None = None
    result: dict[str, int] = {}
    try:
        result = await ingestion.sync_repository(repo)
    except Exception as exc:  # noqa: BLE001 - re-raised below; caught only so audit log records failures too
        sync_error = exc
    finally:
        repo.is_syncing = False
        audit.record(
            organization_id=user.organization_id,
            user_id=user.id,
            action="repository.sync",
            resource_type="repository",
            resource_id=str(repo.id),
            metadata=result if not sync_error else {"error": str(sync_error)},
        )
        await db.commit()

    if sync_error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Sync failed: {sync_error}") from sync_error

    return SyncResultResponse(
        commits_ingested=result["commits"],
        pull_requests_ingested=result["pull_requests"],
        deployments_ingested=result["deployments"],
    )
