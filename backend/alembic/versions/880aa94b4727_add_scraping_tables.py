"""add_scraping_tables

Revision ID: 880aa94b4727
Revises: 
Create Date: 2026-01-18 16:25:12.217758

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '880aa94b4727'
down_revision: Union[str, Sequence[str], None] = '000000000001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create scrape_jobs table first (no foreign keys)
    op.create_table(
        'scrape_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('started_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('matches_found', sa.Integer(), server_default='0', nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("status IN ('pending', 'success', 'failed')", name="chk_status"),
    )
    op.create_index('idx_scrape_jobs_status', 'scrape_jobs', ['status'], unique=False)
    op.create_index('idx_scrape_jobs_started_at', 'scrape_jobs', ['started_at'], unique=False)

    # Create scraped_odds table (references matches)
    op.create_table(
        'scraped_odds',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=True),
        sa.Column('bookmaker', sa.String(50), server_default='superbet', nullable=False),
        sa.Column('home_win_odds', sa.Numeric(5, 2), nullable=False),
        sa.Column('draw_odds', sa.Numeric(5, 2), nullable=False),
        sa.Column('away_win_odds', sa.Numeric(5, 2), nullable=False),
        sa.Column('scraped_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.Column('is_latest', sa.Boolean(), server_default='true', nullable=False),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('home_win_odds > 1.0', name='chk_home_odds'),
        sa.CheckConstraint('draw_odds > 1.0', name='chk_draw_odds'),
        sa.CheckConstraint('away_win_odds > 1.0', name='chk_away_odds')
    )

    # Create indexes
    op.create_index(
        'idx_scraped_odds_match',
        'scraped_odds',
        ['match_id', 'scraped_at'],
        unique=False,
        postgresql_using='btree'
    )
    op.create_index(
        'idx_scraped_odds_latest',
        'scraped_odds',
        ['match_id', 'is_latest'],
        unique=False,
        postgresql_where=sa.text('is_latest = true')
    )
    op.create_index(
        'idx_scraped_odds_bookmaker',
        'scraped_odds',
        ['bookmaker'],
        unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('idx_scraped_odds_bookmaker', table_name='scraped_odds')
    op.drop_index('idx_scraped_odds_latest', table_name='scraped_odds')
    op.drop_index('idx_scraped_odds_match', table_name='scraped_odds')
    op.drop_table('scraped_odds')

    op.drop_index('idx_scrape_jobs_started_at', table_name='scrape_jobs')
    op.drop_index('idx_scrape_jobs_status', table_name='scrape_jobs')
    op.drop_table('scrape_jobs')
