import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, IdMixin, utcnow


class RatingSnapshot(IdMixin, Base):
    """Ratings after a round, per model version. Rebuilt (upserted) by the ratings job."""

    __tablename__ = "rating_snapshots"
    __table_args__ = (UniqueConstraint("season_id", "after_round", "model_version"),)
    season_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seasons.id"))
    after_round: Mapped[int]
    model_version: Mapped[str]
    ratings_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PredictionRun(IdMixin, Base):
    """Immutable (DB trigger forbids UPDATE and DELETE). inputs_json reruns it exactly."""

    __tablename__ = "prediction_runs"
    race_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("races.id"), index=True)
    model_version: Mapped[str]
    seed: Mapped[int] = mapped_column(BigInteger)
    inputs_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    output_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StrategySimulation(IdMixin, Base):
    """A strategy comparison, cached by the hash of its canonical parameters (seed included)."""

    __tablename__ = "strategy_simulations"
    params_hash: Mapped[str] = mapped_column(unique=True)
    params_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BacktestResult(IdMixin, Base):
    __tablename__ = "backtest_results"
    model_version: Mapped[str]
    season: Mapped[int]
    brier_win: Mapped[float]
    brier_podium: Mapped[float]
    rank_corr: Mapped[float]
    n_races: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
