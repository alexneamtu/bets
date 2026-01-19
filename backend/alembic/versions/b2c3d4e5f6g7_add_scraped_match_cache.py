"""add_scraped_match_cache

Revision ID: b2c3d4e5f6g7
Revises: a1b2c3d4e5f6
Create Date: 2026-01-19 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6g7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create scraped_match_cache table."""
    op.create_table(
        "scraped_match_cache",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sport", sa.String(20), nullable=False),
        sa.Column("home_team", sa.String(150), nullable=False),
        sa.Column("away_team", sa.String(150), nullable=False),
        sa.Column("league", sa.String(150), nullable=False),
        sa.Column("kickoff", sa.DateTime(), nullable=False),
        sa.Column("home_odds", sa.Numeric(6, 2), nullable=False),
        sa.Column("draw_odds", sa.Numeric(6, 2), nullable=True),
        sa.Column("away_odds", sa.Numeric(6, 2), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("match_data", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sport", "home_team", "away_team", "kickoff", name="uq_match_cache"),
    )
    op.create_index("idx_match_cache_sport", "scraped_match_cache", ["sport"], unique=False)
    op.create_index("idx_match_cache_kickoff", "scraped_match_cache", ["kickoff"], unique=False)
    op.create_index("idx_match_cache_scraped", "scraped_match_cache", ["scraped_at"], unique=False)


def downgrade() -> None:
    """Drop scraped_match_cache table."""
    op.drop_index("idx_match_cache_scraped", table_name="scraped_match_cache")
    op.drop_index("idx_match_cache_kickoff", table_name="scraped_match_cache")
    op.drop_index("idx_match_cache_sport", table_name="scraped_match_cache")
    op.drop_table("scraped_match_cache")
