import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.llm.base import EmbeddingProvider
from app.models.incident import Incident
from app.services.graph_service import GraphService
from app.services.vector_service import VectorService

logger = get_logger(__name__)


class IncidentIngestionService:
    """Incident/postmortem ingestion. MVP takes structured JSON (title,
    summary, severity, affected_services, related_commit_sha) rather than
    an integration with PagerDuty/Jira — those are real connectors to build
    (see ROADMAP.md Phase 5) but a JSON/webhook import gets the Incident
    Agent and blast-radius-with-history working today without them.
    """

    def __init__(
        self,
        db: AsyncSession,
        vectors: VectorService,
        embeddings: EmbeddingProvider,
        graph: GraphService | None = None,
    ):
        self._db = db
        self._vectors = vectors
        self._embeddings = embeddings
        self._graph = graph

    async def ingest_incident(
        self,
        organization_id: uuid.UUID,
        title: str,
        summary: str,
        severity: str,
        affected_services: list[str],
        occurred_at: str,
        related_commit_sha: str | None = None,
        resolved_at: str | None = None,
    ) -> Incident:
        await self._vectors.ensure_collection()

        incident = Incident(
            id=uuid.uuid4(),
            organization_id=organization_id,
            title=title,
            summary=summary,
            severity=severity,
            affected_services=affected_services,
            related_commit_sha=related_commit_sha,
            occurred_at=occurred_at,
            resolved_at=resolved_at,
        )

        [vector] = await self._embeddings.embed([f"{title}\n{summary}"])
        [point_id] = await self._vectors.upsert(
            [vector],
            [
                {
                    "source_type": "incident",
                    "source_id": str(incident.id),
                    "repository_id": None,
                    "text": summary[:500],
                    "author": None,
                    "severity": severity,
                }
            ],
        )
        incident.embedding_id = point_id

        self._db.add(incident)
        await self._db.flush()

        if self._graph:
            for service in affected_services:
                await self._graph.link_incident(
                    incident_id=str(incident.id),
                    title=title,
                    service_name=service,
                    commit_sha=related_commit_sha,
                )

        logger.info("incident_ingested", title=title, severity=severity, services=affected_services)
        return incident
