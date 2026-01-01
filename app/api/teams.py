"""Teams API endpoints"""
from fastapi import APIRouter, HTTPException, Query
from app.models.insights import TeamInsightsResponse
from app.services.provider import provider
from app.services.cache import cache
from app.services.insights import insights_engine

router = APIRouter()


@router.get("/teams/{team_id}/insights")
async def get_team_insights(
    team_id: int,
    last: int = Query(10, ge=1, le=20, description="Number of recent matches to analyze")
):
    """Get team insights"""
    cache_key = f"team_insights:{team_id}:{last}"
    
    # Check cache
    cached = cache.get(cache_key)
    if cached:
        return cached
    
    # Fetch team name (cache for 24h)
    team_cache_key = f"team:{team_id}"
    team_data = cache.get(team_cache_key)
    
    if not team_data:
        try:
            team_data = await provider.get_team(team_id)
            cache.set(team_cache_key, team_data, ttl_seconds=86400)  # 24h
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch team: {str(e)}"
            )
    
    team_name = team_data.get("name", "Unknown Team")
    
    # Fetch team recent matches
    recent_cache_key = f"team_recent:{team_id}:{last}"
    recent_matches = cache.get(recent_cache_key)
    
    if recent_matches:
        # Validate cached data is a list of dicts
        if not (isinstance(recent_matches, list) and all(isinstance(m, dict) for m in recent_matches)):
            cache.delete(recent_cache_key)
            recent_matches = None
    
    if not recent_matches:
        try:
            recent_matches = await provider.get_team_matches(team_id, "FINISHED", last)
            if isinstance(recent_matches, list) and all(isinstance(m, dict) for m in recent_matches):
                cache.set(recent_cache_key, recent_matches, ttl_seconds=1800)
            else:
                recent_matches = []
        except HTTPException:
            raise
        except Exception:
            recent_matches = []
    
    # Compute summary
    summary = insights_engine.summarize(recent_matches, team_id)
    
    # Normalize recent matches
    recent_normalized = [
        insights_engine.normalize_team_recent_match(m, team_id)
        for m in recent_matches
    ]
    
    response = {
        "team": {
            "id": team_id,
            "name": team_name
        },
        "last": last,
        "formString": summary.formString,
        "summary": summary.dict(),
        "recentMatches": recent_normalized
    }
    
    # Cache the response
    cache.set(cache_key, response, ttl_seconds=1800)
    
    return response
