"""Team models"""
from typing import List, Optional
from pydantic import BaseModel


class TeamRef(BaseModel):
    """Team reference model"""
    id: int
    name: str


class TeamRecentMatch(BaseModel):
    """Team recent match model"""
    date: str  # YYYY-MM-DD
    opponentName: str
    homeAway: str  # "HOME" or "AWAY"
    scoreFor: int
    scoreAgainst: int
    result: str  # "W", "D", "L"


class TeamSummary(BaseModel):
    """Team summary statistics"""
    wins: int
    draws: int
    losses: int
    points: int
    gf: int  # goals for
    ga: int  # goals against
    avgGf: float
    avgGa: float
    bttsRate: float  # both teams to score rate
    over25Rate: float  # over 2.5 goals rate
    cleanSheetRate: float
    formString: str  # e.g., "W W D L W"


class Competition(BaseModel):
    """Competition model"""
    id: str
    name: str
    areaName: str
