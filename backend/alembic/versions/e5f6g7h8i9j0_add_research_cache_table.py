"""Add research cache table

Revision ID: e5f6g7h8i9j0
Revises: d4e5f6g7h8i9
Create Date: 2026-01-24 09:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5f6g7h8i9j0"
down_revision: Union[str, None] = "d4e5f6g7h8i9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "research_cache",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("home_team", sa.String(length=150), nullable=False),
        sa.Column("away_team", sa.String(length=150), nullable=False),
        sa.Column("sport", sa.String(length=20), nullable=False, server_default="football"),
        sa.Column("research_data", sa.Text(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("home_team", "away_team", "sport", name="uq_research_cache"),
    )
    op.create_index("idx_research_cache_teams", "research_cache", ["home_team", "away_team"])
    op.create_index("idx_research_cache_fetched", "research_cache", ["fetched_at"])


def downgrade() -> None:
    op.drop_index("idx_research_cache_fetched", table_name="research_cache")
    op.drop_index("idx_research_cache_teams", table_name="research_cache")
    op.drop_table("research_cache")
