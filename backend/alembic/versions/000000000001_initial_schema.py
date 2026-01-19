"""initial_schema

Revision ID: 000000000001
Revises:
Create Date: 2026-01-18 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "000000000001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial schema with leagues, teams, and matches tables."""
    # Create leagues table
    op.create_table(
        "leagues",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("country", sa.String(50), nullable=False),
        sa.Column("avg_goals_per_match", sa.Numeric(3, 2), server_default="2.7", nullable=False),
        sa.Column("home_advantage", sa.Numeric(3, 2), server_default="1.3", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    # Create teams table
    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("league_id", sa.Integer(), nullable=False),
        sa.Column("attack_rating", sa.Numeric(4, 3), server_default="1.0", nullable=False),
        sa.Column("defense_rating", sa.Numeric(4, 3), server_default="1.0", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"]),
        sa.UniqueConstraint("name", "league_id"),
    )

    # Create matches table
    op.create_table(
        "matches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("league_id", sa.Integer(), nullable=False),
        sa.Column("home_team_id", sa.Integer(), nullable=False),
        sa.Column("away_team_id", sa.Integer(), nullable=False),
        sa.Column("kickoff", sa.DateTime(), nullable=False),
        sa.Column("home_goals", sa.Integer(), nullable=True),
        sa.Column("away_goals", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), server_default="scheduled", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"]),
        sa.ForeignKeyConstraint(["home_team_id"], ["teams.id"]),
        sa.ForeignKeyConstraint(["away_team_id"], ["teams.id"]),
        sa.CheckConstraint("home_team_id != away_team_id", name="different_teams"),
    )
    op.create_index("idx_matches_kickoff", "matches", ["kickoff"], unique=False)
    op.create_index("idx_matches_status", "matches", ["status"], unique=False)


def downgrade() -> None:
    """Drop initial schema tables."""
    op.drop_index("idx_matches_status", table_name="matches")
    op.drop_index("idx_matches_kickoff", table_name="matches")
    op.drop_table("matches")
    op.drop_table("teams")
    op.drop_table("leagues")
