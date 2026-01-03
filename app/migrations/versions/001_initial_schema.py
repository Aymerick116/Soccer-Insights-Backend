"""Initial schema - competitions, teams, matches, team_form_snapshots

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-01-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create competitions table
    op.create_table(
        'competitions',
        sa.Column('code', sa.String(10), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('area_name', sa.String(100), nullable=False),
    )
    
    # Create teams table
    op.create_table(
        'teams',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('short_name', sa.String(50), nullable=True),
        sa.Column('tla', sa.String(10), nullable=True),
        sa.Column('crest_url', sa.Text, nullable=True),
    )
    
    # Create matches table
    op.create_table(
        'matches',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('competition_code', sa.String(10), sa.ForeignKey('competitions.code'), nullable=False),
        sa.Column('utc_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('matchday', sa.Integer, nullable=True),
        sa.Column('home_team_id', sa.Integer, sa.ForeignKey('teams.id'), nullable=False),
        sa.Column('away_team_id', sa.Integer, sa.ForeignKey('teams.id'), nullable=False),
        sa.Column('home_score_ft', sa.Integer, nullable=True),
        sa.Column('away_score_ft', sa.Integer, nullable=True),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    
    # Create indexes for matches
    op.create_index('ix_matches_competition_utc_date', 'matches', ['competition_code', 'utc_date'])
    op.create_index('ix_matches_home_team_id', 'matches', ['home_team_id'])
    op.create_index('ix_matches_away_team_id', 'matches', ['away_team_id'])
    op.create_index('ix_matches_status', 'matches', ['status'])
    
    # Create team_form_snapshots table
    op.create_table(
        'team_form_snapshots',
        sa.Column('team_id', sa.Integer, sa.ForeignKey('teams.id'), primary_key=True),
        sa.Column('as_of_date', sa.Date, primary_key=True),
        sa.Column('last_n', sa.Integer, primary_key=True),
        sa.Column('wins', sa.Integer, nullable=False, default=0),
        sa.Column('draws', sa.Integer, nullable=False, default=0),
        sa.Column('losses', sa.Integer, nullable=False, default=0),
        sa.Column('points', sa.Integer, nullable=False, default=0),
        sa.Column('gf', sa.Integer, nullable=False, default=0),
        sa.Column('ga', sa.Integer, nullable=False, default=0),
        sa.Column('avg_gf', sa.Float, nullable=False, default=0.0),
        sa.Column('avg_ga', sa.Float, nullable=False, default=0.0),
        sa.Column('btts_rate', sa.Float, nullable=False, default=0.0),
        sa.Column('over25_rate', sa.Float, nullable=False, default=0.0),
        sa.Column('clean_sheet_rate', sa.Float, nullable=False, default=0.0),
        sa.Column('form_string', sa.String(50), nullable=False, default=''),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    
    # Create index for team_form_snapshots
    op.create_index('ix_team_form_snapshots_as_of_date', 'team_form_snapshots', ['as_of_date'])


def downgrade() -> None:
    op.drop_index('ix_team_form_snapshots_as_of_date', table_name='team_form_snapshots')
    op.drop_table('team_form_snapshots')
    
    op.drop_index('ix_matches_status', table_name='matches')
    op.drop_index('ix_matches_away_team_id', table_name='matches')
    op.drop_index('ix_matches_home_team_id', table_name='matches')
    op.drop_index('ix_matches_competition_utc_date', table_name='matches')
    op.drop_table('matches')
    
    op.drop_table('teams')
    op.drop_table('competitions')
