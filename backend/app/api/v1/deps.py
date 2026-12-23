import uuid
from collections.abc import AsyncGenerator

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph import build_devmind_graph
from app.core.rate_limit import RateLimiter
from app.core.security import decode_token, hash_api_key
from app.db.session import get_db
from app.llm.factory import get_embedding_provider, get_llm_provider
from app.models.user import APIKey, User
from app.repositories.repository_repository import RepositoryRepository
from app.services.audit_log_service import AuditLogService
from app.services.chat_service import ChatService
from app.services.code_analysis_service import CodeAnalysisService
from app.services.document_service import DocumentIngestionService
from app.services.github_service import GitHubService
from app.services.graph_service import GraphService
from app.services.incident_service import IncidentIngestionService
from app.services.ingestion_service import IngestionService
from app.services.telemetry_service import TelemetryIngestionService
from app.services.vector_service import VectorService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


class ServicePrincipal:
    """The API-key equivalent of a User for service-to-service callers
    (the scheduler, PagerDuty/Jira webhooks) — scoped to an organization,
    not tied to a specific human account. Duck-types the `organization_id`
    attribute every router already reads off `User`, so ingestion services
    written against `user.organization_id` don't need to branch on caller
    type.

    `is_system=True` means this principal isn't scoped to one org at all
    (see `is_system` on the APIKey model) — callers that need to act across
    every organization (the scheduler's multi-org sync) check this flag
    explicitly rather than relying on `organization_id`, which is None for
    a system principal.
    """

    def __init__(self, organization_id: uuid.UUID | None, api_key_name: str, is_system: bool = False):
        self.organization_id = organization_id
        self.id = None  # no human user id — audit logs record api_key_name instead
        self.api_key_name = api_key_name
        self.role = "service"
        self.is_system = is_system


async def get_service_principal(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> ServicePrincipal:
    """Auth for service-to-service callers via API key, as an alternative
    to the JWT-based `get_current_user` — used by the scheduler and webhook
    receivers below, which have no human session to attach a JWT to.
    """
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header")

    key_hash = hash_api_key(x_api_key)
    api_key = await db.scalar(select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True))  # noqa: E712
    if not api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or revoked API key")

    return ServicePrincipal(
        organization_id=api_key.organization_id, api_key_name=api_key.name, is_system=api_key.is_system
    )


async def require_org_scoped_principal(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> ServicePrincipal:
    """Same as `get_service_principal`, but rejects system keys — for
    endpoints (webhooks) where a cross-org credential would be a mistake:
    a PagerDuty webhook should only ever be able to create incidents in the
    one org it's configured for, never all of them.
    """
    principal = await get_service_principal(x_api_key, db)
    if principal.is_system:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "System API keys can't be used for this endpoint")
    return principal


async def get_current_user(
    token: str | None = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception

    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise credentials_exception

    user_id = payload.get("sub")
    try:
        user = await db.get(User, uuid.UUID(user_id))
    except (ValueError, TypeError) as exc:
        raise credentials_exception from exc

    if not user or not user.is_active:
        raise credentials_exception
    return user


def get_vector_service() -> VectorService:
    return VectorService()


def get_github_service() -> GitHubService:
    return GitHubService()


def get_graph_service() -> GraphService:
    return GraphService()


def get_code_analysis_service() -> CodeAnalysisService:
    return CodeAnalysisService()


def get_repository_repository(db: AsyncSession = Depends(get_db)) -> RepositoryRepository:
    return RepositoryRepository(db)


def get_audit_log_service(db: AsyncSession = Depends(get_db)) -> AuditLogService:
    return AuditLogService(db)


def get_ingestion_service(
    db: AsyncSession = Depends(get_db),
    github: GitHubService = Depends(get_github_service),
    vectors: VectorService = Depends(get_vector_service),
    graph: GraphService = Depends(get_graph_service),
) -> IngestionService:
    return IngestionService(db=db, github=github, vectors=vectors, embeddings=get_embedding_provider(), graph=graph)


def get_chat_service(
    db: AsyncSession = Depends(get_db),
    vectors: VectorService = Depends(get_vector_service),
    graph: GraphService = Depends(get_graph_service),
    code_analysis: CodeAnalysisService = Depends(get_code_analysis_service),
) -> ChatService:
    llm = get_llm_provider()
    devmind_graph = build_devmind_graph(
        llm=llm,
        vectors=vectors,
        embeddings=get_embedding_provider(),
        graph=graph,
        code_analysis=code_analysis,
        db=db,
    )
    return ChatService(db=db, graph=devmind_graph, llm=llm)


def get_document_service(
    db: AsyncSession = Depends(get_db),
    vectors: VectorService = Depends(get_vector_service),
) -> DocumentIngestionService:
    return DocumentIngestionService(db=db, vectors=vectors, embeddings=get_embedding_provider())


def get_incident_service(
    db: AsyncSession = Depends(get_db),
    vectors: VectorService = Depends(get_vector_service),
    graph: GraphService = Depends(get_graph_service),
) -> IncidentIngestionService:
    return IncidentIngestionService(db=db, vectors=vectors, embeddings=get_embedding_provider(), graph=graph)


def get_telemetry_service(graph: GraphService = Depends(get_graph_service)) -> TelemetryIngestionService:
    return TelemetryIngestionService(graph=graph)


_chat_rate_limiter = RateLimiter(limit=30, window_seconds=60)
_ingestion_rate_limiter = RateLimiter(limit=10, window_seconds=60)


async def enforce_chat_rate_limit(user: User = Depends(get_current_user)) -> None:
    allowed = await _chat_rate_limiter.allow(key=str(user.organization_id))
    if not allowed:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Rate limit exceeded: 30 chat requests/minute per org")


async def enforce_ingestion_rate_limit(user: User = Depends(get_current_user)) -> None:
    """Ingestion endpoints (repo sync, span/metric pulls) are far more
    expensive per-call than chat (GitHub API pagination, embedding batches,
    graph writes), so they get a tighter limit — this was flagged as a
    pre-launch gap in docs/DEPLOYMENT.md and is now closed."""
    allowed = await _ingestion_rate_limiter.allow(key=f"ingestion:{user.organization_id}")
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Rate limit exceeded: 10 ingestion requests/minute per org"
        )
