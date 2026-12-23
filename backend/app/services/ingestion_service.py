import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.llm.base import EmbeddingProvider
from app.models.repository import Commit, PullRequest, Repository
from app.services.deployment_service import DeploymentIngestionService
from app.services.github_service import GitHubService
from app.services.graph_service import GraphService
from app.services.vector_service import VectorService

logger = get_logger(__name__)

# Batch size for embedding calls: keeps request payloads reasonable and
# bounds memory for very large repos without adding real complexity yet.
EMBEDDING_BATCH_SIZE = 64


class IngestionService:
    """Module 2 (Repository Ingestion Engine), MVP slice: commits + PRs only.

    Flow: GitHub API -> normalize -> Postgres (structured) -> embed -> Qdrant (semantic).
    Both writes happen per batch so a failure partway through doesn't lose
    everything already ingested; re-running sync is idempotent (upsert-by-sha).
    """

    def __init__(
        self,
        db: AsyncSession,
        github: GitHubService,
        vectors: VectorService,
        embeddings: EmbeddingProvider,
        graph: GraphService | None = None,
    ):
        self._db = db
        self._github = github
        self._vectors = vectors
        self._embeddings = embeddings
        self._graph = graph

    async def sync_repository(self, repository: Repository) -> dict[str, int]:
        await self._vectors.ensure_collection()

        if self._graph:
            await self._graph.upsert_repository(str(repository.id), repository.full_name)

        commit_count = await self._sync_commits(repository)
        pr_count = await self._sync_pull_requests(repository)
        deployment_count = await self._sync_deployments(repository)

        logger.info(
            "repository_sync_complete",
            repository=repository.full_name,
            commits=commit_count,
            pull_requests=pr_count,
            deployments=deployment_count,
        )
        return {"commits": commit_count, "pull_requests": pr_count, "deployments": deployment_count}

    async def _sync_deployments(self, repository: Repository) -> int:
        deployment_service = DeploymentIngestionService(db=self._db, github=self._github, graph=self._graph)
        return await deployment_service.sync_deployments(repository)

    async def _sync_commits(self, repository: Repository) -> int:
        raw_commits = await self._github.fetch_commits(
            repository.github_owner, repository.github_name, repository.default_branch
        )

        batch: list[Commit] = []
        for raw in raw_commits:
            commit_info = raw.get("commit", {})
            author = commit_info.get("author", {})
            batch.append(
                Commit(
                    id=uuid.uuid4(),
                    repository_id=repository.id,
                    sha=raw["sha"],
                    author_name=author.get("name"),
                    author_email=author.get("email"),
                    message=commit_info.get("message", ""),
                    committed_at=author.get("date", ""),
                )
            )

        for i in range(0, len(batch), EMBEDDING_BATCH_SIZE):
            chunk = batch[i : i + EMBEDDING_BATCH_SIZE]
            texts = [f"Commit {c.sha[:8]}: {c.message}" for c in chunk]
            vectors = await self._embeddings.embed(texts)
            payloads = [
                {
                    "source_type": "commit",
                    "source_id": c.sha,
                    "repository_id": str(repository.id),
                    "text": c.message[:500],
                    "author": c.author_name,
                }
                for c in chunk
            ]
            point_ids = await self._vectors.upsert(vectors, payloads)
            for c, pid in zip(chunk, point_ids, strict=True):
                c.embedding_id = pid
            self._db.add_all(chunk)

            if self._graph:
                await self._graph.upsert_commits(
                    str(repository.id),
                    [{"sha": c.sha, "message": c.message, "author": c.author_name or ""} for c in chunk],
                )

        await self._db.flush()
        return len(batch)

    async def _sync_pull_requests(self, repository: Repository) -> int:
        raw_prs = await self._github.fetch_pull_requests(repository.github_owner, repository.github_name)

        batch: list[PullRequest] = []
        merge_commit_by_number: dict[int, str | None] = {}
        for raw in raw_prs:
            batch.append(
                PullRequest(
                    id=uuid.uuid4(),
                    repository_id=repository.id,
                    number=raw["number"],
                    title=raw.get("title", ""),
                    body=raw.get("body"),
                    author=(raw.get("user") or {}).get("login"),
                    state="merged" if raw.get("merged_at") else raw.get("state", "open"),
                    merged_at=raw.get("merged_at"),
                )
            )
            merge_commit_by_number[raw["number"]] = raw.get("merge_commit_sha")

        for i in range(0, len(batch), EMBEDDING_BATCH_SIZE):
            chunk = batch[i : i + EMBEDDING_BATCH_SIZE]
            texts = [f"PR #{p.number}: {p.title}\n{(p.body or '')[:1000]}" for p in chunk]
            vectors = await self._embeddings.embed(texts)
            payloads = [
                {
                    "source_type": "pull_request",
                    "source_id": str(p.number),
                    "repository_id": str(repository.id),
                    "text": p.title,
                    "author": p.author,
                }
                for p in chunk
            ]
            point_ids = await self._vectors.upsert(vectors, payloads)
            for p, pid in zip(chunk, point_ids, strict=True):
                p.embedding_id = pid
            self._db.add_all(chunk)

            if self._graph:
                await self._graph.upsert_pull_requests(
                    str(repository.id),
                    [
                        {
                            "number": p.number,
                            "title": p.title,
                            "merge_commit_sha": merge_commit_by_number.get(p.number),
                        }
                        for p in chunk
                    ],
                )

        await self._db.flush()
        return len(batch)
