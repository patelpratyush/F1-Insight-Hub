from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, utcnow


class Favorite(Base):
    """user_id is the Better Auth user id (JWT sub); auth lives in its own schema, so no FK."""

    __tablename__ = "favorites"
    user_id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)  # driver | team | race
    ref: Mapped[str] = mapped_column(primary_key=True)  # driver/team ref, race "<season>-<round>"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
