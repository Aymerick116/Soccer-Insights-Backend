"""Fixture models"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from app.models.team import TeamRef, Competition


class Score(BaseModel):
    """Match score model"""
    home: Optional[int] = None
    away: Optional[int] = None


class Fixture(BaseModel):
    """Fixture/match model"""
    matchId: int
    utcDate: datetime
    status: str  # "SCHEDULED", "LIVE", "FINISHED", etc.
    competition: Competition
    homeTeam: TeamRef
    awayTeam: TeamRef
    score: Optional[Score] = None
