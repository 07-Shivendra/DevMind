import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class GrafanaDashboard(Base, UUIDMixin, TimestampMixin):
    """Metadata only — title, URL, folder, tags — not the dashboard's panel
    definitions or underlying data. Enough for DevMind to link "here's the
    dashboard for this service" in an answer; actually rendering or
    querying dashboard panels is out of scope (that's Grafana's job, not
    something to duplicate here).
    """

    __tablename__ = "grafana_dashboards"

    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"))
    uid: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    folder_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
