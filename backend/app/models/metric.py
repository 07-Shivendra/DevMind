import uuid

from sqlalchemy import ForeignKey, Float, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ServiceMetric(Base, UUIDMixin, TimestampMixin):
    """Latest-known-value snapshot per (service, metric), refreshed on each
    pull — NOT a time-series table. Real time-series data (for trend charts,
    alerting thresholds over time) belongs in a proper TSDB (Prometheus
    itself, kept as the source of truth) or a dedicated store like
    TimescaleDB, not bolted onto Postgres row-per-poll. This table exists
    only so the dashboard and agents can show "what's true right now"
    without a live Prometheus round-trip on every request. See
    docs/ARCHITECTURE.md for the fuller reasoning on why this was deferred.
    """

    __tablename__ = "service_metrics"

    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"))
    service_name: Mapped[str] = mapped_column(String(255), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)  # latency_p99_ms | error_rate | throughput_rps
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), default="")
