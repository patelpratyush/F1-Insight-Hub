from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, utcnow

# Purged accounts keep their fantasy history under a placeholder user id with this prefix and
# this label; api responses must never show the placeholder itself.
DELETED_USER_PREFIX = "deleted:"
FORMER_PLAYER = "Former player"


class AccountDeletion(Base):
    """The `pending_deletion` marker: Better Auth's user table is not ours to alter. The purge
    job anonymises the account and sets purged_at; the row stays so a rerun is a no-op."""

    __tablename__ = "account_deletions"
    user_id: Mapped[str] = mapped_column(primary_key=True)  # Better Auth user id; no FK
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
