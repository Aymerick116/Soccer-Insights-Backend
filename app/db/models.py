"""SQLAlchemy ORM Models for the database tables"""
from datetime import datetime, date
from typing import Optional, List
from sqlalchemy import (
    String, Integer, Float, Text, DateTime, Date, ForeignKey, Index,
    UniqueConstraint, func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class Competition(Base):
    """Competition model (e.g., Premier League)"""
    __tablename__ = "competitions"
    
    code: Mapped[str] = mapped_column(String(10), primary_key=True)  # e.g., "PL"
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    area_name: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Relationships
    matches: Mapped[List["Match"]] = relationship("Match", back_populates="competition")
    
    def __repr__(self) -> str:
        return f"<Competition(code={self.code}, name={self.name})>"


class Team(Base):
    """Team model"""
    __tablename__ = "teams"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # Football-Data team ID
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    short_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    tla: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # Three-letter abbreviation
    crest_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Relationships
    home_matches: Mapped[List["Match"]] = relationship(
        "Match", 
        foreign_keys="Match.home_team_id",
        back_populates="home_team"
    )
    away_matches: Mapped[List["Match"]] = relationship(
        "Match", 
        foreign_keys="Match.away_team_id",
        back_populates="away_team"
    )
    form_snapshots: Mapped[List["TeamFormSnapshot"]] = relationship(
        "TeamFormSnapshot",
        back_populates="team"
    )
    
    def __repr__(self) -> str:
        return f"<Team(id={self.id}, name={self.name})>"


class Match(Base):
    """Match model"""
    __tablename__ = "matches"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # Football-Data match ID
    competition_code: Mapped[str] = mapped_column(
        String(10), 
        ForeignKey("competitions.code"),
        nullable=False
    )
    utc_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # SCHEDULED, TIMED, FINISHED, etc.
    matchday: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    home_team_id: Mapped[int] = mapped_column(Integer, ForeignKey("teams.id"), nullable=False)
    away_team_id: Mapped[int] = mapped_column(Integer, ForeignKey("teams.id"), nullable=False)
    
    home_score_ft: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    away_score_ft: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
    
    # Relationships
    competition: Mapped["Competition"] = relationship("Competition", back_populates="matches")
    home_team: Mapped["Team"] = relationship("Team", foreign_keys=[home_team_id], back_populates="home_matches")
    away_team: Mapped["Team"] = relationship("Team", foreign_keys=[away_team_id], back_populates="away_matches")
    
    # Indexes
    __table_args__ = (
        Index("ix_matches_competition_utc_date", "competition_code", "utc_date"),
        Index("ix_matches_home_team_id", "home_team_id"),
        Index("ix_matches_away_team_id", "away_team_id"),
        Index("ix_matches_status", "status"),
    )
    
    def __repr__(self) -> str:
        return f"<Match(id={self.id}, home={self.home_team_id} vs away={self.away_team_id}, status={self.status})>"


class TeamFormSnapshot(Base):
    """Team form snapshot - precomputed team statistics for a given date"""
    __tablename__ = "team_form_snapshots"
    
    team_id: Mapped[int] = mapped_column(Integer, ForeignKey("teams.id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)  # NY local date
    last_n: Mapped[int] = mapped_column(Integer, primary_key=True)  # Number of matches analyzed
    
    # Record
    wins: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    draws: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    losses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    
    # Goals
    gf: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Goals for
    ga: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Goals against
    avg_gf: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_ga: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    
    # Rates
    btts_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    over25_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    clean_sheet_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    
    # Form string (e.g., "W W D L W")
    form_string: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    
    # Relationships
    team: Mapped["Team"] = relationship("Team", back_populates="form_snapshots")
    
    __table_args__ = (
        Index("ix_team_form_snapshots_as_of_date", "as_of_date"),
    )
    
    def __repr__(self) -> str:
        return f"<TeamFormSnapshot(team_id={self.team_id}, as_of_date={self.as_of_date}, last_n={self.last_n})>"
