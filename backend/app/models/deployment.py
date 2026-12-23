import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Deployment(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "deployments"

    repository_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("repositories.id"))
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    environment: Mapped[str] = mapped_column(String(50), default="production")
    status: Mapped[str] = mapped_column(String(20), default="success")  # success | failed | rolled_back
    workflow_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deployed_at: Mapped[str] = mapped_column(String(64), nullable=False)
