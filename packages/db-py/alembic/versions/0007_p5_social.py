"""p5 social: favorites

Revision ID: 0007_p5_social
Revises: 0007_p5_news
Create Date: 2026-12-07 20:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_p5_social"
down_revision: str | Sequence[str] | None = "0007_p5_news"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "favorites",
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("ref", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "kind", "ref", name=op.f("pk_favorites")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("favorites")
