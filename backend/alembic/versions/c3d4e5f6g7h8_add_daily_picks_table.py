"""add_daily_picks_table

Revision ID: c3d4e5f6g7h8
Revises: b2c3d4e5f6g7
Create Date: 2026-01-21 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6g7h8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6g7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create daily_picks table."""
    op.create_table(
        "daily_picks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        # Best Bet ticket
        sa.Column("best_bet_selections", sa.Text(), nullable=False),
        sa.Column("best_bet_odds", sa.Float(), nullable=False),
        sa.Column("best_bet_stake", sa.Float(), nullable=False, server_default="10.0"),
        sa.Column("best_bet_confidence", sa.Float(), nullable=True),
        sa.Column("best_bet_result", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("best_bet_pnl", sa.Float(), nullable=True),
        # Alternative ticket
        sa.Column("alt_selections", sa.Text(), nullable=False),
        sa.Column("alt_odds", sa.Float(), nullable=False),
        sa.Column("alt_stake", sa.Float(), nullable=False, server_default="10.0"),
        sa.Column("alt_confidence", sa.Float(), nullable=True),
        sa.Column("alt_result", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("alt_pnl", sa.Float(), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("date", name="uq_daily_picks_date"),
        sa.CheckConstraint(
            "best_bet_result IN ('pending', 'won', 'lost', 'partial')",
            name="chk_best_bet_result",
        ),
        sa.CheckConstraint(
            "alt_result IN ('pending', 'won', 'lost', 'partial')",
            name="chk_alt_result",
        ),
    )
    op.create_index("idx_daily_picks_date", "daily_picks", ["date"], unique=True)


def downgrade() -> None:
    """Drop daily_picks table."""
    op.drop_index("idx_daily_picks_date", table_name="daily_picks")
    op.drop_table("daily_picks")
