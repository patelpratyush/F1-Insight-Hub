import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, IdMixin

KIND_CHECK = "kind in ('driver', 'constructor')"


class ScoringRule(IdMixin, Base):
    __tablename__ = "scoring_rules"
    __table_args__ = (
        # At most one active version: the scoring job reads it without ambiguity.
        Index(
            "uq_scoring_rules_one_active",
            "active",
            unique=True,
            postgresql_where=text("active"),
        ),
    )
    version: Mapped[int] = mapped_column(unique=True)
    rules_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FantasyPrice(IdMixin, Base):
    """Price of a driver or constructor from a round on, in tenths of a million."""

    __tablename__ = "fantasy_prices"
    __table_args__ = (
        UniqueConstraint("season_id", "round", "ref", "kind"),
        CheckConstraint(KIND_CHECK, name="kind"),
    )
    season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seasons.id"))
    round: Mapped[int]
    ref: Mapped[str]
    kind: Mapped[str]
    price: Mapped[int]


class FantasyTeam(IdMixin, Base):
    __tablename__ = "fantasy_teams"
    __table_args__ = (UniqueConstraint("user_id", "season_id"),)
    user_id: Mapped[str]  # Better Auth user id (auth schema); no FK across schemas
    season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seasons.id"))
    name: Mapped[str]
    captain_ref: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FantasyPick(IdMixin, Base):
    __tablename__ = "fantasy_picks"
    __table_args__ = (
        UniqueConstraint("team_id", "ref", "kind"),
        CheckConstraint(KIND_CHECK, name="kind"),
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fantasy_teams.id", ondelete="CASCADE"), index=True
    )
    ref: Mapped[str]
    kind: Mapped[str]


class FantasyPickHistory(IdMixin, Base):
    """Frozen copy of a team's picks taken when a round locks; scoring reads only this."""

    __tablename__ = "fantasy_pick_history"
    __table_args__ = (UniqueConstraint("team_id", "round"),)
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fantasy_teams.id", ondelete="CASCADE"))
    round: Mapped[int]
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FantasyScore(IdMixin, Base):
    __tablename__ = "fantasy_scores"
    __table_args__ = (UniqueConstraint("team_id", "race_id", "rules_version"),)
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fantasy_teams.id", ondelete="CASCADE"))
    race_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("races.id"), index=True)
    rules_version: Mapped[int]
    total: Mapped[int]
    breakdown_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class League(IdMixin, Base):
    __tablename__ = "leagues"
    name: Mapped[str]
    owner_user_id: Mapped[str] = mapped_column(index=True)
    invite_code: Mapped[str] = mapped_column(unique=True)
    season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seasons.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    max_members: Mapped[int] = mapped_column(default=50, server_default=text("50"))


class LeagueMember(Base):
    __tablename__ = "league_members"
    league_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("leagues.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(primary_key=True, index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminAudit(IdMixin, Base):
    """Append-only record of every admin action: who, what, when, payload."""

    __tablename__ = "admin_audit"
    actor_user_id: Mapped[str]
    action: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
