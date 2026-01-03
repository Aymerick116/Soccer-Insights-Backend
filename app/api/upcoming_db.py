"""Upcoming matches API endpoints - DB version"""
from fastapi import APIRouter, Query, HTTPException, Depends
from typing import Literal, List
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select, and_, func, or_

from app.db.session import get_db
from app.db.models import Match, TeamFormSnapshot
from app.ingest.repository import (
    get_upcoming_matches,
    get_team_form_snapshot,
    get_team_recent_finished_matches,
)
from app.ingest.form import compute_team_form
from app.services.insights import insights_engine
from app.models.team import TeamSummary
from app.core.config import settings

router = APIRouter()

# Timezone for date calculations
ET_TZ = ZoneInfo(settings.timezone)

# Limit for computing insights (rate-limit safe)
INSIGHT_FIXTURE_LIMIT = 6


def _match_to_fixture_dict(match: Match) -> dict:
    """Convert Match ORM object to fixture dict"""
    return {
        "matchId": match.id,
        "utcDate": match.utc_date.isoformat() if match.utc_date else None,
        "status": match.status,
        "competition": {
            "id": match.competition_code,
            "name": match.competition.name if match.competition else match.competition_code,
            "areaName": match.competition.area_name if match.competition else "England",
        },
        "homeTeam": {
            "id": match.home_team_id,
            "name": match.home_team.name if match.home_team else "Unknown",
        },
        "awayTeam": {
            "id": match.away_team_id,
            "name": match.away_team.name if match.away_team else "Unknown",
        },
        "score": {
            "home": match.home_score_ft,
            "away": match.away_score_ft,
        },
    }


def _form_snapshot_to_summary_dict(snapshot: TeamFormSnapshot | None) -> dict:
    """Convert TeamFormSnapshot to summary dict"""
    if not snapshot:
        return {
            "wins": 0, "draws": 0, "losses": 0, "points": 0,
            "gf": 0, "ga": 0, "avgGf": 0.0, "avgGa": 0.0,
            "bttsRate": 0.0, "over25Rate": 0.0, "cleanSheetRate": 0.0,
            "formString": "",
        }
    return {
        "wins": snapshot.wins,
        "draws": snapshot.draws,
        "losses": snapshot.losses,
        "points": snapshot.points,
        "gf": snapshot.gf,
        "ga": snapshot.ga,
        "avgGf": snapshot.avg_gf,
        "avgGa": snapshot.avg_ga,
        "bttsRate": snapshot.btts_rate,
        "over25Rate": snapshot.over25_rate,
        "cleanSheetRate": snapshot.clean_sheet_rate,
        "formString": snapshot.form_string,
    }


def get_date_range(range_type: str) -> tuple[date, date]:
    """
    Determine date range based on range type using America/New_York local time.
    
    Args:
        range_type: One of 'today', 'tomorrow', 'weekend', 'next7'
        
    Returns:
        Tuple of (date_from, date_to)
    """
    now_et = datetime.now(ET_TZ)
    today = now_et.date()
    
    if range_type == "today":
        return (today, today)
    
    elif range_type == "tomorrow":
        tomorrow = today + timedelta(days=1)
        return (tomorrow, tomorrow)
    
    elif range_type == "weekend":
        weekday = today.weekday()  # 0=Monday, 5=Saturday, 6=Sunday
        
        if weekday == 5:  # Saturday
            saturday = today
            sunday = today + timedelta(days=1)
        elif weekday == 6:  # Sunday
            saturday = today
            sunday = today
        else:
            days_until_saturday = (5 - weekday) % 7
            if days_until_saturday == 0:
                days_until_saturday = 7
            saturday = today + timedelta(days=days_until_saturday)
            sunday = saturday + timedelta(days=1)
        
        return (saturday, sunday)
    
    elif range_type == "next7":
        date_to = today + timedelta(days=6)
        return (today, date_to)
    
    else:
        raise ValueError(f"Invalid range type: {range_type}")


@router.get("/upcoming")
async def get_upcoming_matches_endpoint(
    range: Literal["today", "tomorrow", "weekend", "next7"] = Query(
        "today", 
        description="Date range: today, tomorrow, weekend, or next7"
    ),
    last: int = Query(5, ge=1, le=10, description="Number of recent matches to analyze for insights"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get upcoming Premier League matches with optional spotlight insights.
    
    Reads data from the database instead of live API calls.
    
    - **range**: Date range to fetch matches for
        - `today`: Today's matches
        - `tomorrow`: Tomorrow's matches  
        - `weekend`: Next Saturday through Sunday
        - `next7`: Next 7 days including today
    - **last**: Number of recent matches to analyze per team (1-10, default 5)
    
    Note: Ensure you've run the ingestion service to populate data.
    """
    # Get date range
    date_from, date_to = get_date_range(range)
    today = datetime.now(ET_TZ).date()
    
    # Query upcoming matches with relationships
    query = (
        select(Match)
        .options(
            selectinload(Match.home_team),
            selectinload(Match.away_team),
            selectinload(Match.competition),
        )
        .where(
            and_(
                Match.competition_code == "PL",
                func.date(Match.utc_date) >= date_from,
                func.date(Match.utc_date) <= date_to,
                Match.status.in_(["SCHEDULED", "TIMED"]),
            )
        )
        .order_by(Match.utc_date.asc())
    )
    
    result = await db.execute(query)
    matches = list(result.scalars().all())
    
    # Convert to fixture dicts
    fixtures_data = [_match_to_fixture_dict(m) for m in matches]
    
    # Select fixtures for spotlight (limit to INSIGHT_FIXTURE_LIMIT)
    spotlight_fixtures = fixtures_data[:INSIGHT_FIXTURE_LIMIT]
    
    # Compute insights for spotlight fixtures
    spotlight = []
    
    for fixture_data in spotlight_fixtures:
        home_team_id = fixture_data["homeTeam"]["id"]
        away_team_id = fixture_data["awayTeam"]["id"]
        
        # Try to get form snapshots
        home_snapshot = await get_team_form_snapshot(db, home_team_id, today, last)
        away_snapshot = await get_team_form_snapshot(db, away_team_id, today, last)
        
        # If no snapshot, compute on-the-fly
        if not home_snapshot:
            home_matches = await get_team_recent_finished_matches(db, home_team_id, last)
            home_form = compute_team_form(home_matches, home_team_id, last)
            home_summary = {
                "wins": home_form["wins"], "draws": home_form["draws"], "losses": home_form["losses"],
                "points": home_form["points"], "gf": home_form["gf"], "ga": home_form["ga"],
                "avgGf": home_form["avg_gf"], "avgGa": home_form["avg_ga"],
                "bttsRate": home_form["btts_rate"], "over25Rate": home_form["over25_rate"],
                "cleanSheetRate": home_form["clean_sheet_rate"], "formString": home_form["form_string"],
            }
        else:
            home_summary = _form_snapshot_to_summary_dict(home_snapshot)
        
        if not away_snapshot:
            away_matches = await get_team_recent_finished_matches(db, away_team_id, last)
            away_form = compute_team_form(away_matches, away_team_id, last)
            away_summary = {
                "wins": away_form["wins"], "draws": away_form["draws"], "losses": away_form["losses"],
                "points": away_form["points"], "gf": away_form["gf"], "ga": away_form["ga"],
                "avgGf": away_form["avg_gf"], "avgGa": away_form["avg_ga"],
                "bttsRate": away_form["btts_rate"], "over25Rate": away_form["over25_rate"],
                "cleanSheetRate": away_form["clean_sheet_rate"], "formString": away_form["form_string"],
            }
        else:
            away_summary = _form_snapshot_to_summary_dict(away_snapshot)
        
        # Score using insights engine
        home_summary_obj = TeamSummary(**home_summary)
        away_summary_obj = TeamSummary(**away_summary)
        
        scores = insights_engine.score_match(home_summary_obj, away_summary_obj, last)
        tags = insights_engine.generate_tags(scores)
        
        spotlight.append({
            "fixture": fixture_data,
            "homeSummary": home_summary,
            "awaySummary": away_summary,
            "scores": scores,
            "tags": tags,
        })
    
    return {
        "dateFrom": date_from.isoformat(),
        "dateTo": date_to.isoformat(),
        "range": range,
        "fixtures": fixtures_data,
        "spotlight": spotlight,
    }
