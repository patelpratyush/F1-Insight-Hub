"""strategy simulations cache

Revision ID: 0005_p3_strategy
Revises: 0005_p3_predictions
Create Date: 2026-12-09 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_p3_strategy"
down_revision: str | Sequence[str] | None = "0005_p3_predictions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "strategy_simulations",
        sa.Column("params_hash", sa.String(), nullable=False),
        sa.Column("params_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_strategy_simulations")),
        sa.UniqueConstraint("params_hash", name=op.f("uq_strategy_simulations_params_hash")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("strategy_simulations")
