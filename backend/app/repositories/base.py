import uuid
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

ModelT = TypeVar("ModelT")


class OrgScopedRepository(Generic[ModelT]):
    """Base for any repository whose rows belong to an organization.

    Centralizing the `organization_id` filter here means a router can never
    forget it — the alternative (each router hand-checking
    `obj.organization_id == user.organization_id`, as the MVP routers did)
    is exactly the kind of thing that gets missed under deadline pressure
    and becomes a cross-tenant data leak. New repositories should subclass
    this rather than querying the model directly.
    """

    model: type[ModelT]

    def __init__(self, db: AsyncSession):
        self._db = db

    async def get(self, id: uuid.UUID, organization_id: uuid.UUID) -> ModelT | None:
        stmt = select(self.model).where(
            self.model.id == id, self.model.organization_id == organization_id
        )
        return await self._db.scalar(stmt)

    async def list(self, organization_id: uuid.UUID) -> list[ModelT]:
        stmt = select(self.model).where(self.model.organization_id == organization_id)
        result = await self._db.scalars(stmt)
        return list(result.all())

    def add(self, obj: ModelT) -> None:
        self._db.add(obj)

    async def flush(self) -> None:
        await self._db.flush()
