"""add_placed_tracking

Revision ID: d4e5f6g7h8i9
Revises: c3d4e5f6g7h8
Create Date: 2026-01-21 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4e5f6g7h8i9"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6g7h8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add placed tracking fields to daily_picks."""
    op.add_column(
        "daily_picks",
        sa.Column("best_bet_placed", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "daily_picks",
        sa.Column("alt_placed", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    """Remove placed tracking fields from daily_picks."""
    op.drop_column("daily_picks", "alt_placed")
    op.drop_column("daily_picks", "best_bet_placed")
