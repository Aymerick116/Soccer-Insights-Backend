"""Matches API endpoints"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.models.insights import MatchPreviewResponse
from app.services.provider import provider
from app.services.cache import cache
from app.services.insights import insights_engine

router = APIRouter()


@router.get("/matches/{match_id}/preview")
async def get_match_preview(
    match_id: int,
    last: int = Query(5, ge=1, le=10, description="Number of recent matches to analyze")
):
    """Get match preview with insights"""
    cache_key = f"match_preview:{match_id}:{last}"
    
    # Check cache
    cached = cache.get(cache_key)
    if cached:
        return cached
    
    # Fetch match
    try:
        match_data = await provider.get_match(match_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch match: {str(e)}"
        )
    
    fixture = insights_engine.normalize_fixture(match_data)
    home_team_id = fixture["homeTeam"]["id"]
    away_team_id = fixture["awayTeam"]["id"]
    
    # Fetch team recent matches
    home_recent_cache_key = f"team_recent:{home_team_id}:{last}"
    home_recent = cache.get(home_recent_cache_key)
    
    if home_recent:
        # Validate cached data is a list of dicts
        if not (isinstance(home_recent, list) and all(isinstance(m, dict) for m in home_recent)):
            cache.delete(home_recent_cache_key)
            home_recent = None
    
    if not home_recent:
        try:
            matches = await provider.get_team_matches(home_team_id, "FINISHED", last)
            if isinstance(matches, list) and all(isinstance(m, dict) for m in matches):
                home_recent = matches
                cache.set(home_recent_cache_key, home_recent, ttl_seconds=1800)
            else:
                home_recent = []
        except HTTPException:
            raise
        except Exception:
            home_recent = []
    
    away_recent_cache_key = f"team_recent:{away_team_id}:{last}"
    away_recent = cache.get(away_recent_cache_key)
    
    if away_recent:
        # Validate cached data is a list of dicts
        if not (isinstance(away_recent, list) and all(isinstance(m, dict) for m in away_recent)):
            cache.delete(away_recent_cache_key)
            away_recent = None
    
    if not away_recent:
        try:
            matches = await provider.get_team_matches(away_team_id, "FINISHED", last)
            if isinstance(matches, list) and all(isinstance(m, dict) for m in matches):
                away_recent = matches
                cache.set(away_recent_cache_key, away_recent, ttl_seconds=1800)
            else:
                away_recent = []
        except HTTPException:
            raise
        except Exception:
            away_recent = []
    
    # Compute summaries
    home_summary = insights_engine.summarize(home_recent, home_team_id)
    away_summary = insights_engine.summarize(away_recent, away_team_id)
    
    # Compute scores
    scores = insights_engine.score_match(home_summary, away_summary, last)
    
    # Generate tags
    tags = insights_engine.generate_tags(scores)
    
    # Generate "why" bullets
    why_bullets = []
    
    # BTTS bullet
    home_btts_count = sum(1 for m in home_recent if 
                         m.get("score", {}).get("fullTime", {}).get("home", 0) > 0 and
                         m.get("score", {}).get("fullTime", {}).get("away", 0) > 0)
    away_btts_count = sum(1 for m in away_recent if
                         m.get("score", {}).get("fullTime", {}).get("home", 0) > 0 and
                         m.get("score", {}).get("fullTime", {}).get("away", 0) > 0)
    
    if len(home_recent) > 0 and len(away_recent) > 0:
        home_btts_rate = home_btts_count / len(home_recent)
        away_btts_rate = away_btts_count / len(away_recent)
        btts_combined = (home_btts_rate + away_btts_rate) / 2
        why_bullets.append(
            f"BTTS: Home {home_btts_count}/{len(home_recent)}, "
            f"Away {away_btts_count}/{len(away_recent)} → {btts_combined:.2f}"
        )
    
    # Over 2.5 bullet
    home_over25_count = sum(1 for m in home_recent if
                            (m.get("score", {}).get("fullTime", {}).get("home", 0) +
                             m.get("score", {}).get("fullTime", {}).get("away", 0)) >= 3)
    away_over25_count = sum(1 for m in away_recent if
                            (m.get("score", {}).get("fullTime", {}).get("home", 0) +
                             m.get("score", {}).get("fullTime", {}).get("away", 0)) >= 3)
    
    if len(home_recent) > 0 and len(away_recent) > 0:
        home_over25_rate = home_over25_count / len(home_recent)
        away_over25_rate = away_over25_count / len(away_recent)
        over25_combined = (home_over25_rate + away_over25_rate) / 2
        why_bullets.append(
            f"Over 2.5: Home {home_over25_count}/{len(home_recent)}, "
            f"Away {away_over25_count}/{len(away_recent)} → {over25_combined:.2f}"
        )
    
    # Conceding bullet
    if home_summary.avgGa > 0 or away_summary.avgGa > 0:
        why_bullets.append(
            f"Conceding: GA avg {home_summary.avgGa:.1f} vs {away_summary.avgGa:.1f}"
        )
    
    # Normalize recent matches
    home_recent_normalized = [
        insights_engine.normalize_team_recent_match(m, home_team_id)
        for m in home_recent
    ]
    
    away_recent_normalized = [
        insights_engine.normalize_team_recent_match(m, away_team_id)
        for m in away_recent
    ]
    
    response = {
        "match": fixture,
        "tags": tags,
        "scores": scores,
        "whyBullets": why_bullets[:3],  # Limit to 3
        "home": {
            "teamId": home_team_id,
            "teamName": fixture["homeTeam"]["name"],
            "summary": home_summary.dict(),
            "recentMatches": home_recent_normalized
        },
        "away": {
            "teamId": away_team_id,
            "teamName": fixture["awayTeam"]["name"],
            "summary": away_summary.dict(),
            "recentMatches": away_recent_normalized
        }
    }
    
    # Cache the response
    cache.set(cache_key, response, ttl_seconds=1800)
    
    return response
