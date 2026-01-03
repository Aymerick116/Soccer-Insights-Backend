"""Teams API endpoints - DB version"""
from fastapi import APIRouter, HTTPException, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select

from app.db.session import get_db
from app.db.models import Team, Match
from app.ingest.repository import get_team_recent_finished_matches, get_team_by_id
from app.ingest.form import compute_team_form

router = APIRouter()


def _match_to_recent_match_dict(match: Match, team_id: int) -> dict:
    """Convert a Match to a recent match dict from a team's perspective"""
    home_score = match.home_score_ft or 0
    away_score = match.away_score_ft or 0
    
    is_home = match.home_team_id == team_id
    
    if is_home:
        score_for = home_score
        score_against = away_score
        venue = "H"
        opponent_id = match.away_team_id
        opponent_name = match.away_team.name if match.away_team else "Unknown"
    else:
        score_for = away_score
        score_against = home_score
        venue = "A"
        opponent_id = match.home_team_id
        opponent_name = match.home_team.name if match.home_team else "Unknown"
    
    if score_for > score_against:
        result = "W"
    elif score_for < score_against:
        result = "L"
    else:
        result = "D"
    
    return {
        "matchId": match.id,
        "utcDate": match.utc_date.isoformat() if match.utc_date else None,
        "opponent": {
            "id": opponent_id,
            "name": opponent_name,
        },
        "venue": venue,
        "scoreFor": score_for,
        "scoreAgainst": score_against,
        "result": result,
    }


@router.get("/teams/{team_id}/insights")
async def get_team_insights(
    team_id: int,
    last: int = Query(10, ge=1, le=20, description="Number of recent matches to analyze"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get team insights.
    
    Reads data from the database instead of live API calls.
    
    - **team_id**: Team ID from Football-Data.org
    - **last**: Number of recent matches to analyze (1-20, default 10)
    
    Note: Ensure you've run the ingestion service to populate data.
    """
    # Fetch team
    team = await get_team_by_id(db, team_id)
    
    if not team:
        raise HTTPException(status_code=404, detail=f"Team {team_id} not found")
    
    # Fetch recent matches with relationships
    recent_matches = await get_team_recent_finished_matches(db, team_id, last)
    
    # Need to load relationships for opponent names
    # Re-query with relationships
    if recent_matches:
        match_ids = [m.id for m in recent_matches]
        query = (
            select(Match)
            .options(
                selectinload(Match.home_team),
                selectinload(Match.away_team),
            )
            .where(Match.id.in_(match_ids))
            .order_by(Match.utc_date.desc())
        )
        result = await db.execute(query)
        recent_matches = list(result.scalars().all())
    
    # Compute form
    form_data = compute_team_form(recent_matches, team_id, last)
    
    summary = {
        "wins": form_data["wins"],
        "draws": form_data["draws"],
        "losses": form_data["losses"],
        "points": form_data["points"],
        "gf": form_data["gf"],
        "ga": form_data["ga"],
        "avgGf": form_data["avg_gf"],
        "avgGa": form_data["avg_ga"],
        "bttsRate": form_data["btts_rate"],
        "over25Rate": form_data["over25_rate"],
        "cleanSheetRate": form_data["clean_sheet_rate"],
        "formString": form_data["form_string"],
    }
    
    # Format recent matches
    recent_normalized = [
        _match_to_recent_match_dict(m, team_id) for m in recent_matches
    ]
    
    return {
        "team": {
            "id": team_id,
            "name": team.name,
        },
        "last": last,
        "formString": form_data["form_string"],
        "summary": summary,
        "recentMatches": recent_normalized,
    }
