"""Upcoming matches API endpoints"""
from fastapi import APIRouter, Query, HTTPException
from typing import List, Optional, Literal
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from app.services.provider import provider
from app.services.cache import cache
from app.services.insights import insights_engine
from app.core.config import settings

router = APIRouter()

# Timezone for date calculations
ET_TZ = ZoneInfo("America/New_York")

# Limit for computing insights (rate-limit safe)
INSIGHT_FIXTURE_LIMIT = 6


def get_date_range(range_type: str) -> tuple[str, str]:
    """
    Determine dateFrom/dateTo based on range using America/New_York local time.
    
    Args:
        range_type: One of 'today', 'tomorrow', 'weekend', 'next7'
        
    Returns:
        Tuple of (dateFrom, dateTo) in YYYY-MM-DD format
    """
    now_et = datetime.now(ET_TZ)
    today = now_et.date()
    
    if range_type == "today":
        return (today.isoformat(), today.isoformat())
    
    elif range_type == "tomorrow":
        tomorrow = today + timedelta(days=1)
        return (tomorrow.isoformat(), tomorrow.isoformat())
    
    elif range_type == "weekend":
        # next Saturday through Sunday
        # If today is Sat/Sun, use this weekend (today->Sunday)
        weekday = today.weekday()  # 0=Monday, 5=Saturday, 6=Sunday
        
        if weekday == 5:  # Saturday
            saturday = today
            sunday = today + timedelta(days=1)
        elif weekday == 6:  # Sunday
            saturday = today
            sunday = today
        else:
            # Find next Saturday
            days_until_saturday = (5 - weekday) % 7
            if days_until_saturday == 0:
                days_until_saturday = 7
            saturday = today + timedelta(days=days_until_saturday)
            sunday = saturday + timedelta(days=1)
        
        return (saturday.isoformat(), sunday.isoformat())
    
    elif range_type == "next7":
        date_to = today + timedelta(days=6)  # 7-day window inclusive
        return (today.isoformat(), date_to.isoformat())
    
    else:
        raise ValueError(f"Invalid range type: {range_type}")


@router.get("/upcoming")
async def get_upcoming_matches(
    range: Literal["today", "tomorrow", "weekend", "next7"] = Query(
        "today", 
        description="Date range: today, tomorrow, weekend, or next7"
    ),
    last: int = Query(5, ge=1, le=10, description="Number of recent matches to analyze for insights")
):
    """
    Get upcoming Premier League matches with optional spotlight insights.
    
    - **range**: Date range to fetch matches for
        - `today`: Today's matches
        - `tomorrow`: Tomorrow's matches  
        - `weekend`: Next Saturday through Sunday (or current weekend if today is Sat/Sun)
        - `next7`: Next 7 days including today
    - **last**: Number of recent matches to analyze per team (1-10, default 5)
    
    Returns:
        - **dateFrom/dateTo**: The date range used
        - **fixtures**: All upcoming fixtures (SCHEDULED/TIMED only), sorted by kickoff time
        - **spotlight**: First 6 fixtures with computed insights (rate-limit safe)
    """
    # Generate cache key
    cache_key = f"upcoming:PL:{range}:{last}"
    
    # Check cache
    cached = cache.get(cache_key)
    if cached:
        return cached
    
    # Get date range
    try:
        date_from, date_to = get_date_range(range)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    # Fetch fixtures from Football-Data.org
    fixtures_cache_key = f"fixtures:PL:{date_from}:{date_to}"
    raw_fixtures = cache.get(fixtures_cache_key)
    
    if not raw_fixtures:
        try:
            raw_fixtures = await provider.get_fixtures("PL", date_from, date_to)
            cache.set(fixtures_cache_key, raw_fixtures, ttl_seconds=300)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch fixtures: {str(e)}"
            )
    
    # Filter for upcoming matches only (SCHEDULED or TIMED)
    upcoming_statuses = {"SCHEDULED", "TIMED"}
    upcoming_matches = [
        m for m in raw_fixtures 
        if m.get("status") in upcoming_statuses
    ]
    
    # Sort by utcDate ascending
    upcoming_matches.sort(key=lambda x: x.get("utcDate", ""))
    
    # Normalize fixtures
    fixtures = [insights_engine.normalize_fixture(m) for m in upcoming_matches]
    
    if not fixtures:
        response = {
            "dateFrom": date_from,
            "dateTo": date_to,
            "range": range,
            "fixtures": [],
            "spotlight": []
        }
        cache.set(cache_key, response, ttl_seconds=300)
        return response
    
    # Select fixtures for spotlight insights (limit to INSIGHT_FIXTURE_LIMIT)
    spotlight_fixtures = fixtures[:INSIGHT_FIXTURE_LIMIT]
    
    # Collect all unique team IDs for spotlight fixtures
    teams_to_fetch = set()
    for fixture in spotlight_fixtures:
        teams_to_fetch.add(fixture["homeTeam"]["id"])
        teams_to_fetch.add(fixture["awayTeam"]["id"])
    
    # Fetch team recent matches (with caching)
    team_matches_cache = {}
    for team_id in teams_to_fetch:
        team_cache_key = f"team_recent:{team_id}:{last}"
        cached_matches = cache.get(team_cache_key)
        
        if cached_matches:
            if isinstance(cached_matches, list) and all(isinstance(m, dict) for m in cached_matches):
                team_matches_cache[team_id] = cached_matches
            else:
                cache.delete(team_cache_key)
                cached_matches = None
        
        if not cached_matches:
            try:
                matches = await provider.get_team_matches(team_id, "FINISHED", last)
                if isinstance(matches, list) and all(isinstance(m, dict) for m in matches):
                    team_matches_cache[team_id] = matches
                    cache.set(team_cache_key, matches, ttl_seconds=1800)
                else:
                    team_matches_cache[team_id] = []
            except HTTPException as e:
                if e.status_code == 503:
                    # Rate limited - use empty data
                    team_matches_cache[team_id] = []
                else:
                    raise
            except Exception:
                team_matches_cache[team_id] = []
    
    # Compute insights for spotlight fixtures
    spotlight = []
    for fixture in spotlight_fixtures:
        home_team_id = fixture["homeTeam"]["id"]
        away_team_id = fixture["awayTeam"]["id"]
        
        home_recent = team_matches_cache.get(home_team_id, [])
        away_recent = team_matches_cache.get(away_team_id, [])
        
        # Compute summaries
        home_summary = insights_engine.summarize(home_recent, home_team_id)
        away_summary = insights_engine.summarize(away_recent, away_team_id)
        
        # Compute scores
        scores = insights_engine.score_match(home_summary, away_summary, last)
        
        # Generate tags
        tags = insights_engine.generate_tags(scores)
        
        # Create insight card
        spotlight.append({
            "fixture": fixture,
            "homeSummary": home_summary.model_dump(),
            "awaySummary": away_summary.model_dump(),
            "scores": scores,
            "tags": tags
        })
    
    response = {
        "dateFrom": date_from,
        "dateTo": date_to,
        "range": range,
        "fixtures": fixtures,
        "spotlight": spotlight
    }
    
    # Cache response (5 minutes)
    cache.set(cache_key, response, ttl_seconds=300)
    
    return response
