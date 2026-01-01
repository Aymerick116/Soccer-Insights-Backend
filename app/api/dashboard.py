"""Dashboard API endpoints"""
from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from app.models.insights import DashboardResponse, InsightCard, Rankings
from app.models.fixture import Fixture
from app.models.team import TeamSummary
from app.services.provider import provider
from app.services.cache import cache
from app.services.insights import insights_engine
from app.core.config import settings

router = APIRouter()


@router.get("/dashboard")
async def get_dashboard(
    date: str = Query(..., description="Date in YYYY-MM-DD format"),
    last: int = Query(5, ge=1, le=10, description="Number of recent matches to analyze")
):
    """Get dashboard insights for a specific date"""
    cache_key = f"dashboard:PL:{date}:{last}"
    
    # Check cache
    cached = cache.get(cache_key)
    if cached:
        return cached
    
    # Fetch fixtures for the date
    fixtures_cache_key = f"fixtures:PL:{date}"
    fixtures_data = cache.get(fixtures_cache_key)
    
    if not fixtures_data:
        try:
            matches = await provider.get_fixtures("PL", date, date)
            fixtures_data = [insights_engine.normalize_fixture(m) for m in matches]
            cache.set(fixtures_cache_key, fixtures_data, ttl_seconds=300)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch fixtures: {str(e)}"
            )
    
    if not fixtures_data:
        # No fixtures for this date
        return {
            "date": date,
            "spotlight": [],
            "rankings": {
                "highGoals": [],
                "highBTTS": [],
                "mismatch": []
            },
            "fixturesTable": []
        }
    
    # Select fixtures for insights computation (limit to INSIGHT_FIXTURE_LIMIT)
    # Prefer SCHEDULED matches, sorted by kickoff time
    scheduled = [f for f in fixtures_data if f.get("status") == "SCHEDULED"]
    scheduled.sort(key=lambda x: x.get("utcDate", ""))
    
    other_status = [f for f in fixtures_data if f.get("status") != "SCHEDULED"]
    other_status.sort(key=lambda x: x.get("utcDate", ""))
    
    insight_fixtures = (scheduled + other_status)[:settings.insight_fixture_limit]
    
    # Collect all unique team IDs that need fetching (to avoid duplicate API calls)
    teams_to_fetch = set()
    for fixture_data in insight_fixtures:
        teams_to_fetch.add((fixture_data["homeTeam"]["id"], last))
        teams_to_fetch.add((fixture_data["awayTeam"]["id"], last))
    
    # Fetch all team matches with rate limiting (sequential with delays built into provider)
    team_matches_cache = {}
    for team_id, last_count in teams_to_fetch:
        cache_key = f"team_recent:{team_id}:{last_count}"
        cached = cache.get(cache_key)
        if cached:
            # Validate cached data is a list of dicts
            if isinstance(cached, list) and all(isinstance(m, dict) for m in cached):
                team_matches_cache[team_id] = cached
            else:
                # Invalid cache data, clear it and fetch fresh
                cache.delete(cache_key)
                cached = None
        
        if not cached:
            try:
                matches = await provider.get_team_matches(team_id, "FINISHED", last_count)
                # Ensure we store a list of dicts
                if isinstance(matches, list) and all(isinstance(m, dict) for m in matches):
                    team_matches_cache[team_id] = matches
                    cache.set(cache_key, matches, ttl_seconds=1800)
                else:
                    # Invalid data from API, store empty list
                    team_matches_cache[team_id] = []
            except HTTPException as e:
                if e.status_code == 503:
                    # Rate limited - use empty data for this team to continue processing
                    team_matches_cache[team_id] = []
                else:
                    raise
            except Exception:
                team_matches_cache[team_id] = []
    
    # Compute insights for selected fixtures
    spotlight = []
    all_insight_data = []  # For rankings
    
    for fixture_data in insight_fixtures:
        home_team_id = fixture_data["homeTeam"]["id"]
        away_team_id = fixture_data["awayTeam"]["id"]
        
        # Get team recent matches from cache (already fetched above)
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
        insight_card = {
            "fixture": fixture_data,
            "homeSummary": home_summary.dict(),
            "awaySummary": away_summary.dict(),
            "scores": scores,
            "tags": tags
        }
        
        spotlight.append(insight_card)
        all_insight_data.append({
            "fixture": fixture_data,
            "scores": scores,
            "homeTeam": fixture_data["homeTeam"],
            "awayTeam": fixture_data["awayTeam"]
        })
    
    # Build rankings
    # Sort by scores and take top 5
    high_goals = sorted(
        all_insight_data,
        key=lambda x: x["scores"].get("over25Score", 0),
        reverse=True
    )[:5]
    
    high_btts = sorted(
        all_insight_data,
        key=lambda x: x["scores"].get("bttsScore", 0),
        reverse=True
    )[:5]
    
    mismatch = sorted(
        all_insight_data,
        key=lambda x: x["scores"].get("formMismatchScore", 0),
        reverse=True
    )[:5]
    
    # Format rankings
    rankings = {
        "highGoals": [
            {
                "fixture": item["fixture"],
                "score": item["scores"]["over25Score"],
                "teams": f"{item['homeTeam']['name']} vs {item['awayTeam']['name']}"
            }
            for item in high_goals
        ],
        "highBTTS": [
            {
                "fixture": item["fixture"],
                "score": item["scores"]["bttsScore"],
                "teams": f"{item['homeTeam']['name']} vs {item['awayTeam']['name']}"
            }
            for item in high_btts
        ],
        "mismatch": [
            {
                "fixture": item["fixture"],
                "score": item["scores"]["formMismatchScore"],
                "teams": f"{item['homeTeam']['name']} vs {item['awayTeam']['name']}"
            }
            for item in mismatch
        ]
    }
    
    # Build fixtures table (all fixtures, with quickTag if insights computed)
    insight_fixture_ids = {f["matchId"] for f in insight_fixtures}
    fixtures_table = []
    
    for fixture_data in fixtures_data:
        match_id = fixture_data["matchId"]
        quick_tag = None
        
        if match_id in insight_fixture_ids:
            # Find the insight for this fixture
            insight = next(
                (i for i in all_insight_data if i["fixture"]["matchId"] == match_id),
                None
            )
            if insight:
                tags = insights_engine.generate_tags(insight["scores"])
                quick_tag = tags[0] if tags else None
        
        fixtures_table.append({
            "matchId": match_id,
            "utcDate": fixture_data["utcDate"],
            "teams": {
                "home": fixture_data["homeTeam"],
                "away": fixture_data["awayTeam"]
            },
            "status": fixture_data["status"],
            "score": fixture_data.get("score"),
            "quickTag": quick_tag
        })
    
    response = {
        "date": date,
        "spotlight": spotlight,
        "rankings": rankings,
        "fixturesTable": fixtures_table
    }
    
    # Cache the response
    cache.set(cache_key, response, ttl_seconds=300)
    
    return response
