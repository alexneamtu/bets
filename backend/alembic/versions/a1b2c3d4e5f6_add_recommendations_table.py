"""add_recommendations_table

Revision ID: a1b2c3d4e5f6
Revises: 880aa94b4727
Create Date: 2026-01-19 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "880aa94b4727"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create recommendations table."""
    op.create_table(
        "recommendations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.DateTime(), nullable=False),
        sa.Column("home_team", sa.String(100), nullable=False),
        sa.Column("away_team", sa.String(100), nullable=False),
        sa.Column("league", sa.String(100), nullable=False),
        sa.Column("kickoff", sa.DateTime(), nullable=False),
        sa.Column("best_bet", sa.String(20), nullable=False),
        sa.Column("odds", sa.Numeric(5, 2), nullable=False),
        sa.Column("edge_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("model_probability", sa.Numeric(5, 4), nullable=False),
        sa.Column("implied_probability", sa.Numeric(5, 4), nullable=False),
        sa.Column("stake_ron", sa.Numeric(6, 2), nullable=False),
        sa.Column("news_summary", sa.Text(), nullable=True),
        sa.Column("key_factors", sa.Text(), nullable=True),
        sa.Column("home_score", sa.Integer(), nullable=True),
        sa.Column("away_score", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=True),
        sa.Column("profit_ron", sa.Numeric(8, 2), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("result_checked_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_recommendations_date", "recommendations", ["date"], unique=False)
    op.create_index("idx_recommendations_outcome", "recommendations", ["outcome"], unique=False)


def downgrade() -> None:
    """Drop recommendations table."""
    op.drop_index("idx_recommendations_outcome", table_name="recommendations")
    op.drop_index("idx_recommendations_date", table_name="recommendations")
    op.drop_table("recommendations")
