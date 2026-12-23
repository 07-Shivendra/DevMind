import base64
import io
import uuid

from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.llm.base import EmbeddingProvider
from app.models.document import Document
from app.services.vector_service import VectorService

logger = get_logger(__name__)

# Simple fixed-size chunking with overlap. Good enough for ADRs and typical
# markdown docs (usually a few KB); a heading-aware splitter (don't cut mid-
# section) is the natural upgrade once real ADRs surface bad chunk
# boundaries in practice — not worth the complexity speculatively.
CHUNK_SIZE = 1500
CHUNK_OVERLAP = 200


def _chunk_text(text: str) -> list[str]:
    if len(text) <= CHUNK_SIZE:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + CHUNK_SIZE
        chunks.append(text[start:end])
        start = end - CHUNK_OVERLAP
    return chunks


class DocumentIngestionService:
    """Module 3 (Documentation Ingestion Engine): ADRs, markdown docs, and
    PDFs. PDF extraction uses `pypdf` directly here rather than routing
    through the `pdf` skill — that skill is for Claude's own document
    tooling in an agentic session, whereas this is a library dependency of
    a standalone backend service with no Claude runtime involved. Same
    underlying idea (get text out of a PDF), different execution context.
    """

    def __init__(self, db: AsyncSession, vectors: VectorService, embeddings: EmbeddingProvider):
        self._db = db
        self._vectors = vectors
        self._embeddings = embeddings

    def extract_pdf_text(self, pdf_base64: str) -> str:
        pdf_bytes = base64.b64decode(pdf_base64)
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text)
        return "\n\n".join(pages)

    async def ingest_text(
        self,
        organization_id: uuid.UUID,
        title: str,
        content: str,
        doc_type: str = "markdown",
        repository_id: uuid.UUID | None = None,
        source_path: str | None = None,
    ) -> list[Document]:
        await self._vectors.ensure_collection()

        chunks = _chunk_text(content)
        documents = [
            Document(
                id=uuid.uuid4(),
                organization_id=organization_id,
                repository_id=repository_id,
                doc_type=doc_type,
                title=title if len(chunks) == 1 else f"{title} (part {i + 1}/{len(chunks)})",
                source_path=source_path,
                content=chunk,
            )
            for i, chunk in enumerate(chunks)
        ]

        vectors = await self._embeddings.embed([d.content for d in documents])
        payloads = [
            {
                "source_type": "document",
                "source_id": str(d.id),
                "repository_id": str(repository_id) if repository_id else None,
                "text": d.content[:500],
                "author": None,
                "doc_title": d.title,
            }
            for d in documents
        ]
        point_ids = await self._vectors.upsert(vectors, payloads)
        for d, pid in zip(documents, point_ids, strict=True):
            d.embedding_id = pid

        self._db.add_all(documents)
        await self._db.flush()

        logger.info("document_ingested", title=title, chunks=len(documents))
        return documents
