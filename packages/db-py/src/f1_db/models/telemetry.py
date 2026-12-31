import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, IdMixin, utcnow


class TelemetryIndex(IdMixin, Base):
    """Pointer to one processed lap's Parquet file (immutable once written)."""

    __tablename__ = "telemetry_index"
    __table_args__ = (UniqueConstraint("race_session_id", "driver_id", "lap_number"),)
    race_session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("race_sessions.id"), index=True)
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.id"))
    lap_number: Mapped[int]
    object_key: Mapped[str]
    points: Mapped[int]
    quality: Mapped[str]  # ok | degraded
    lap_time_ms: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TelemetryStatus(Base):
    __tablename__ = "telemetry_status"
    race_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("race_sessions.id"), primary_key=True
    )
    # pending, processing, ready
    # waiting: OpenF1 can't be reached, or hasn't got it all yet; tried again after some hours
    # missing: OpenF1 hasn't got it, seen twice; looked for once a month until it is a year old
    # failed: ours to look into, never tried again by itself
    status: Mapped[str] = mapped_column(default="pending")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    error: Mapped[str | None]
