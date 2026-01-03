"""Matches API endpoints - DB version"""
from fastapi import APIRouter, HTTPException, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select

from app.db.session import get_db
from app.db.models import Match
from app.ingest.repository import get_team_recent_finished_matches
from app.ingest.form import compute_team_form
from app.services.insights import insights_engine
from app.models.team import TeamSummary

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


@router.get("/matches/{match_id}/preview")
async def get_match_preview(
    match_id: int,
    last: int = Query(5, ge=1, le=10, description="Number of recent matches to analyze"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get match preview with insights.
    
    Reads data from the database instead of live API calls.
    
    - **match_id**: Match ID from Football-Data.org
    - **last**: Number of recent matches to analyze (1-10, default 5)
    
    Note: Ensure you've run the ingestion service to populate data.
    """
    # Fetch match with relationships
    query = (
        select(Match)
        .options(
            selectinload(Match.home_team),
            selectinload(Match.away_team),
            selectinload(Match.competition),
        )
        .where(Match.id == match_id)
    )
    
    result = await db.execute(query)
    match = result.scalar_one_or_none()
    
    if not match:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    
    # Build fixture dict
    fixture = {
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
    
    home_team_id = match.home_team_id
    away_team_id = match.away_team_id
    
    # Fetch recent matches for both teams
    home_recent_matches = await get_team_recent_finished_matches(db, home_team_id, last)
    away_recent_matches = await get_team_recent_finished_matches(db, away_team_id, last)
    
    # Compute summaries
    home_form = compute_team_form(home_recent_matches, home_team_id, last)
    away_form = compute_team_form(away_recent_matches, away_team_id, last)
    
    home_summary = {
        "wins": home_form["wins"], "draws": home_form["draws"], "losses": home_form["losses"],
        "points": home_form["points"], "gf": home_form["gf"], "ga": home_form["ga"],
        "avgGf": home_form["avg_gf"], "avgGa": home_form["avg_ga"],
        "bttsRate": home_form["btts_rate"], "over25Rate": home_form["over25_rate"],
        "cleanSheetRate": home_form["clean_sheet_rate"], "formString": home_form["form_string"],
    }
    
    away_summary = {
        "wins": away_form["wins"], "draws": away_form["draws"], "losses": away_form["losses"],
        "points": away_form["points"], "gf": away_form["gf"], "ga": away_form["ga"],
        "avgGf": away_form["avg_gf"], "avgGa": away_form["avg_ga"],
        "bttsRate": away_form["btts_rate"], "over25Rate": away_form["over25_rate"],
        "cleanSheetRate": away_form["clean_sheet_rate"], "formString": away_form["form_string"],
    }
    
    # Score using insights engine
    home_summary_obj = TeamSummary(**home_summary)
    away_summary_obj = TeamSummary(**away_summary)
    
    scores = insights_engine.score_match(home_summary_obj, away_summary_obj, last)
    tags = insights_engine.generate_tags(scores)
    
    # Generate "why" bullets
    why_bullets = []
    
    n_home = len(home_recent_matches)
    n_away = len(away_recent_matches)
    
    if n_home > 0 and n_away > 0:
        # BTTS bullet
        home_btts_count = sum(1 for m in home_recent_matches 
                             if (m.home_score_ft or 0) > 0 and (m.away_score_ft or 0) > 0)
        away_btts_count = sum(1 for m in away_recent_matches
                             if (m.home_score_ft or 0) > 0 and (m.away_score_ft or 0) > 0)
        
        btts_combined = (home_btts_count / n_home + away_btts_count / n_away) / 2
        why_bullets.append(
            f"BTTS: Home {home_btts_count}/{n_home}, Away {away_btts_count}/{n_away} → {btts_combined:.2f}"
        )
        
        # Over 2.5 bullet
        home_over25_count = sum(1 for m in home_recent_matches
                                if ((m.home_score_ft or 0) + (m.away_score_ft or 0)) >= 3)
        away_over25_count = sum(1 for m in away_recent_matches
                                if ((m.home_score_ft or 0) + (m.away_score_ft or 0)) >= 3)
        
        over25_combined = (home_over25_count / n_home + away_over25_count / n_away) / 2
        why_bullets.append(
            f"Over 2.5: Home {home_over25_count}/{n_home}, Away {away_over25_count}/{n_away} → {over25_combined:.2f}"
        )
    
    # Conceding bullet
    if home_form["avg_ga"] > 0 or away_form["avg_ga"] > 0:
        why_bullets.append(
            f"Conceding: GA avg {home_form['avg_ga']:.1f} vs {away_form['avg_ga']:.1f}"
        )
    
    # Format recent matches
    home_recent_normalized = [
        _match_to_recent_match_dict(m, home_team_id) for m in home_recent_matches
    ]
    away_recent_normalized = [
        _match_to_recent_match_dict(m, away_team_id) for m in away_recent_matches
    ]
    
    return {
        "match": fixture,
        "tags": tags,
        "scores": scores,
        "whyBullets": why_bullets,
        "homeSummary": home_summary,
        "awaySummary": away_summary,
        "homeRecentMatches": home_recent_normalized,
        "awayRecentMatches": away_recent_normalized,
    }
