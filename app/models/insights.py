"""Insights models"""
from typing import List, Optional
from pydantic import BaseModel
from app.models.fixture import Fixture
from app.models.team import TeamSummary


class InsightCard(BaseModel):
    """Insight card for dashboard"""
    fixture: Fixture
    homeSummary: TeamSummary
    awaySummary: TeamSummary
    scores: dict  # { bttsScore, over25Score, formMismatchScore }
    tags: List[str]


class Rankings(BaseModel):
    """Rankings buckets"""
    highGoals: List[dict]  # top 5 by over25Score
    highBTTS: List[dict]  # top 5 by bttsScore
    mismatch: List[dict]  # top 5 by formMismatchScore


class DashboardResponse(BaseModel):
    """Dashboard response model"""
    date: str
    spotlight: List[InsightCard]
    rankings: Rankings
    fixturesTable: List[dict]  # All fixtures with quickTag


class MatchPreviewResponse(BaseModel):
    """Match preview response"""
    match: Fixture
    tags: List[str]
    scores: dict  # { bttsScore, over25Score, formMismatchScore }
    whyBullets: List[str]
    home: dict  # { teamId, teamName, summary, recentMatches }
    away: dict  # { teamId, teamName, summary, recentMatches }


class TeamInsightsResponse(BaseModel):
    """Team insights response"""
    team: dict  # { id, name }
    last: int
    formString: str
    summary: TeamSummary
    recentMatches: List[dict]  # TeamRecentMatch
