import uuid
from datetime import date

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, IdMixin, IngestedMixin


class Season(IdMixin, Base):
    __tablename__ = "seasons"
    year: Mapped[int] = mapped_column(unique=True)


class Team(IdMixin, IngestedMixin, Base):
    __tablename__ = "teams"
    # pg_trgm search indexes created by migration 0003; declared so autogenerate keeps them.
    __table_args__ = (
        Index(
            "ix_teams_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )
    ref: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    nationality: Mapped[str | None]


class Driver(IdMixin, IngestedMixin, Base):
    __tablename__ = "drivers"
    __table_args__ = (
        Index(
            "ix_drivers_family_name_trgm",
            "family_name",
            postgresql_using="gin",
            postgresql_ops={"family_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_drivers_given_name_trgm",
            "given_name",
            postgresql_using="gin",
            postgresql_ops={"given_name": "gin_trgm_ops"},
        ),
    )
    ref: Mapped[str] = mapped_column(unique=True)
    code: Mapped[str | None]
    given_name: Mapped[str]
    family_name: Mapped[str]
    number: Mapped[int | None]
    nationality: Mapped[str | None]


class Race(IdMixin, IngestedMixin, Base):
    __tablename__ = "races"
    __table_args__ = (
        UniqueConstraint("season_id", "round"),
        Index(
            "ix_races_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )
    season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seasons.id"))
    round: Mapped[int]
    name: Mapped[str]
    circuit_name: Mapped[str]
    race_date: Mapped[date]
    circuit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("circuits.id"))
