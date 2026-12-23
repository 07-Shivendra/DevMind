import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.repository import Commit, PullRequest, Repository


class CommitRepository:
    """Commits don't carry `organization_id` directly (only `repository_id`),
    so tenant scoping here goes through a join to `Repository` rather than
    reusing `OrgScopedRepository`. Keep this join in one place so every
    caller gets the same isolation guarantee.
    """

    def __init__(self, db: AsyncSession):
        self._db = db

    async def list_for_repository(self, repository_id: uuid.UUID, organization_id: uuid.UUID) -> list[Commit]:
        stmt = (
            select(Commit)
            .join(Repository, Commit.repository_id == Repository.id)
            .where(Commit.repository_id == repository_id, Repository.organization_id == organization_id)
        )
        result = await self._db.scalars(stmt)
        return list(result.all())

    def add_all(self, commits: list[Commit]) -> None:
        self._db.add_all(commits)

    async def flush(self) -> None:
        await self._db.flush()


class PullRequestRepository:
    def __init__(self, db: AsyncSession):
        self._db = db

    async def list_for_repository(self, repository_id: uuid.UUID, organization_id: uuid.UUID) -> list[PullRequest]:
        stmt = (
            select(PullRequest)
            .join(Repository, PullRequest.repository_id == Repository.id)
            .where(PullRequest.repository_id == repository_id, Repository.organization_id == organization_id)
        )
        result = await self._db.scalars(stmt)
        return list(result.all())

    def add_all(self, prs: list[PullRequest]) -> None:
        self._db.add_all(prs)

    async def flush(self) -> None:
        await self._db.flush()
