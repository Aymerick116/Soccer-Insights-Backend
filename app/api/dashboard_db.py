"""Dashboard API endpoints - DB version"""
from fastapi import APIRouter, Query, HTTPException, Depends
from typing import Optional, List
from datetime import date, datetime
from zoneinfo import ZoneInfo
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select, and_, func

from app.db.session import get_db
from app.db.models import Match, Team, TeamFormSnapshot, Competition
from app.ingest.repository import (
    get_matches_for_date,
    get_team_form_snapshot,
    get_team_recent_finished_matches,
)
from app.ingest.form import compute_team_form
from app.services.insights import insights_engine
from app.core.config import settings

router = APIRouter()

# Timezone for date calculations
ET_TZ = ZoneInfo(settings.timezone)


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


def _form_snapshot_to_summary_dict(snapshot: Optional[TeamFormSnapshot]) -> dict:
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


@router.get("/dashboard")
async def get_dashboard(
    date_param: str = Query(..., alias="date", description="Date in YYYY-MM-DD format"),
    last: int = Query(5, ge=1, le=10, description="Number of recent matches to analyze"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get dashboard insights for a specific date.
    
    Reads data from the database instead of live API calls.
    
    - **date**: Date in YYYY-MM-DD format
    - **last**: Number of recent matches to analyze (1-10, default 5)
    
    Note: Ensure you've run the ingestion service to populate data.
    """
    # Parse date
    try:
        target_date = date.fromisoformat(date_param)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")
    
    # Get today's date for form snapshots (NY timezone)
    today = datetime.now(ET_TZ).date()
    
    # Query matches for the date with relationships loaded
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
                func.date(Match.utc_date) == target_date,
            )
        )
        .order_by(Match.utc_date.asc())
    )
    
    result = await db.execute(query)
    matches = list(result.scalars().all())
    
    if not matches:
        return {
            "date": date_param,
            "spotlight": [],
            "rankings": {
                "highGoals": [],
                "highBTTS": [],
                "mismatch": [],
            },
            "fixturesTable": [],
        }
    
    # Convert to fixture dicts
    fixtures_data = [_match_to_fixture_dict(m) for m in matches]
    
    # Select fixtures for insights (limit to configured amount)
    # Prefer SCHEDULED matches
    scheduled = [f for f in fixtures_data if f.get("status") == "SCHEDULED"]
    scheduled.sort(key=lambda x: x.get("utcDate", ""))
    
    other_status = [f for f in fixtures_data if f.get("status") != "SCHEDULED"]
    other_status.sort(key=lambda x: x.get("utcDate", ""))
    
    insight_fixtures = (scheduled + other_status)[:settings.insight_fixture_limit]
    
    # Compute insights using form snapshots from DB
    spotlight = []
    all_insight_data = []
    
    for fixture_data in insight_fixtures:
        home_team_id = fixture_data["homeTeam"]["id"]
        away_team_id = fixture_data["awayTeam"]["id"]
        
        # Try to get form snapshots from DB
        home_snapshot = await get_team_form_snapshot(db, home_team_id, today, last)
        away_snapshot = await get_team_form_snapshot(db, away_team_id, today, last)
        
        # If no snapshot, compute on-the-fly from DB matches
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
        
        # Use existing insights engine for scoring
        from app.models.team import TeamSummary
        home_summary_obj = TeamSummary(**home_summary)
        away_summary_obj = TeamSummary(**away_summary)
        
        scores = insights_engine.score_match(home_summary_obj, away_summary_obj, last)
        tags = insights_engine.generate_tags(scores)
        
        insight_card = {
            "fixture": fixture_data,
            "homeSummary": home_summary,
            "awaySummary": away_summary,
            "scores": scores,
            "tags": tags,
        }
        
        spotlight.append(insight_card)
        all_insight_data.append({
            "fixture": fixture_data,
            "scores": scores,
            "homeTeam": fixture_data["homeTeam"],
            "awayTeam": fixture_data["awayTeam"],
        })
    
    # Build rankings
    high_goals = sorted(
        all_insight_data,
        key=lambda x: x["scores"].get("over25Score", 0),
        reverse=True,
    )[:5]
    
    high_btts = sorted(
        all_insight_data,
        key=lambda x: x["scores"].get("bttsScore", 0),
        reverse=True,
    )[:5]
    
    mismatch = sorted(
        all_insight_data,
        key=lambda x: x["scores"].get("formMismatchScore", 0),
        reverse=True,
    )[:5]
    
    def format_ranking_item(item: dict) -> dict:
        return {
            "fixture": {
                "matchId": item["fixture"]["matchId"],
                "homeTeam": item["homeTeam"]["name"],
                "awayTeam": item["awayTeam"]["name"],
            },
            "score": item["scores"],
        }
    
    return {
        "date": date_param,
        "spotlight": spotlight,
        "rankings": {
            "highGoals": [format_ranking_item(i) for i in high_goals],
            "highBTTS": [format_ranking_item(i) for i in high_btts],
            "mismatch": [format_ranking_item(i) for i in mismatch],
        },
        "fixturesTable": fixtures_data,
    }
