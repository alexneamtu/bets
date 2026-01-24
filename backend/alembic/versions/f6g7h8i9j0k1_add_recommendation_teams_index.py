"""Add index on recommendation teams for faster lookups.

Revision ID: f6g7h8i9j0k1
Revises: e5f6g7h8i9j0
Create Date: 2026-01-24

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f6g7h8i9j0k1"
down_revision: Union[str, None] = "e5f6g7h8i9j0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "idx_recommendations_teams",
        "recommendations",
        ["home_team", "away_team"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_recommendations_teams", table_name="recommendations")
