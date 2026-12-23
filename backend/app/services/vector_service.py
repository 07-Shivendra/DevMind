import uuid
from typing import Any

from qdrant_client import AsyncQdrantClient, models

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class VectorService:
    """Wraps Qdrant. Payload always carries enough metadata to render a
    citation (source_type, source_id, repository_id) without a DB round trip.
    """

    def __init__(self):
        self._client = AsyncQdrantClient(url=settings.qdrant_url)
        self._collection = settings.qdrant_collection

    async def ensure_collection(self) -> None:
        exists = await self._client.collection_exists(self._collection)
        if not exists:
            await self._client.create_collection(
                collection_name=self._collection,
                vectors_config=models.VectorParams(
                    size=settings.embedding_dim, distance=models.Distance.COSINE
                ),
            )
            logger.info("qdrant_collection_created", collection=self._collection)

    async def upsert(
        self, vectors: list[list[float]], payloads: list[dict[str, Any]], ids: list[str] | None = None
    ) -> list[str]:
        point_ids = ids or [str(uuid.uuid4()) for _ in vectors]
        points = [
            models.PointStruct(id=pid, vector=vec, payload=payload)
            for pid, vec, payload in zip(point_ids, vectors, payloads, strict=True)
        ]
        await self._client.upsert(collection_name=self._collection, points=points)
        return point_ids

    async def search(
        self,
        query_vector: list[float],
        limit: int = 10,
        repository_id: str | None = None,
        source_types: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        must: list[models.FieldCondition] = []
        if repository_id:
            must.append(models.FieldCondition(key="repository_id", match=models.MatchValue(value=repository_id)))
        if source_types:
            must.append(models.FieldCondition(key="source_type", match=models.MatchAny(any=source_types)))

        results = await self._client.query_points(
            collection_name=self._collection,
            query=query_vector,
            limit=limit,
            query_filter=models.Filter(must=must) if must else None,
            with_payload=True,
        )
        return [
            {"score": point.score, **(point.payload or {})}
            for point in results.points
        ]
