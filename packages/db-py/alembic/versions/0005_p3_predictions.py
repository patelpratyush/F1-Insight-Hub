"""predictions: rating snapshots, immutable prediction runs, backtest results

Revision ID: 0005_p3_predictions
Revises: 0004
Create Date: 2026-12-07 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_p3_predictions"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "rating_snapshots",
        sa.Column("season_id", sa.Uuid(), nullable=False),
        sa.Column("after_round", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(), nullable=False),
        sa.Column("ratings_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["season_id"], ["seasons.id"], name=op.f("fk_rating_snapshots_season_id_seasons")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rating_snapshots")),
        sa.UniqueConstraint(
            "season_id",
            "after_round",
            "model_version",
            name=op.f("uq_rating_snapshots_season_id"),
        ),
    )
    op.create_table(
        "prediction_runs",
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.Column("model_version", sa.String(), nullable=False),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("inputs_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["race_id"], ["races.id"], name=op.f("fk_prediction_runs_race_id_races")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prediction_runs")),
    )
    op.create_index(
        op.f("ix_prediction_runs_race_id"), "prediction_runs", ["race_id"], unique=False
    )
    op.create_table(
        "backtest_results",
        sa.Column("model_version", sa.String(), nullable=False),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("brier_win", sa.Float(), nullable=False),
        sa.Column("brier_podium", sa.Float(), nullable=False),
        sa.Column("rank_corr", sa.Float(), nullable=False),
        sa.Column("n_races", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backtest_results")),
    )
    # Runs are evidence of what the model said at the time: never rewritten or removed.
    # Function name is table-specific so other phases' migrations can't collide with it.
    # asyncpg runs one statement per execute.
    op.execute(
        """
        CREATE FUNCTION forbid_prediction_run_mutation() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'prediction_runs is immutable'; END $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER prediction_runs_immutable BEFORE UPDATE OR DELETE ON prediction_runs
        FOR EACH ROW EXECUTE FUNCTION forbid_prediction_run_mutation()
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER prediction_runs_immutable ON prediction_runs")
    op.execute("DROP FUNCTION forbid_prediction_run_mutation()")
    op.drop_table("backtest_results")
    op.drop_index(op.f("ix_prediction_runs_race_id"), table_name="prediction_runs")
    op.drop_table("prediction_runs")
    op.drop_table("rating_snapshots")
