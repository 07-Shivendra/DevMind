from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_audit_log_service, get_current_user, get_document_service
from app.db.session import get_db
from app.models.user import User
from app.schemas.platform import DocumentResponse, IngestDocumentRequest, IngestPdfRequest
from app.services.audit_log_service import AuditLogService
from app.services.document_service import DocumentIngestionService

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=list[DocumentResponse], status_code=status.HTTP_201_CREATED)
async def ingest_document(
    payload: IngestDocumentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    documents: DocumentIngestionService = Depends(get_document_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Ingest a markdown doc or ADR. Large docs are chunked automatically —
    the response is one entry per chunk actually stored."""
    result = await documents.ingest_text(
        organization_id=user.organization_id,
        title=payload.title,
        content=payload.content,
        doc_type=payload.doc_type,
        repository_id=payload.repository_id,
        source_path=payload.source_path,
    )
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="document.ingest",
        resource_type="document",
        resource_id=str(result[0].id) if result else None,
        metadata={"title": payload.title, "doc_type": payload.doc_type, "chunk_count": len(result)},
    )
    await db.commit()
    return result


@router.post("/pdf", response_model=list[DocumentResponse], status_code=status.HTTP_201_CREATED)
async def ingest_pdf(
    payload: IngestPdfRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    documents: DocumentIngestionService = Depends(get_document_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Ingest a PDF (base64-encoded in the request body — this is a JSON
    API, not multipart upload, to keep the same auth/rate-limit dependency
    shape as every other route). Text is extracted via pypdf, then chunked
    and embedded the same way as markdown."""
    try:
        text = documents.extract_pdf_text(payload.pdf_base64)
    except Exception as exc:  # noqa: BLE001 - malformed base64 or corrupt PDF, surface as a 400 not a 500
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Couldn't extract text from PDF: {exc}") from exc

    if not text.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No extractable text found in PDF (may be scanned/image-only)")

    result = await documents.ingest_text(
        organization_id=user.organization_id,
        title=payload.title,
        content=text,
        doc_type="pdf",
        repository_id=payload.repository_id,
        source_path=payload.source_path,
    )
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="document.ingest_pdf",
        resource_type="document",
        resource_id=str(result[0].id) if result else None,
        metadata={"title": payload.title, "chunk_count": len(result)},
    )
    await db.commit()
    return result
