import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


class AuditLogService:
    """One write path for every action worth accounting for later — who
    connected a repo, who triggered a sync, who asked what. Deliberately a
    thin wrapper (not middleware that tries to auto-log every request):
    auto-logging every HTTP call produces noise (health checks, list
    endpoints) that drowns out the events that actually matter in an
    incident review. Call `.record()` explicitly at the point an action
    has a meaningful side effect.
    """

    def __init__(self, db: AsyncSession):
        self._db = db

    def record(
        self,
        organization_id: uuid.UUID,
        user_id: uuid.UUID | None,
        action: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                organization_id=organization_id,
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                metadata_=metadata,
            )
        )
