"""Competitions API endpoints"""
from fastapi import APIRouter
from app.models.team import Competition
from app.services.cache import cache

router = APIRouter()


@router.get("/competitions")
async def get_competitions():
    """Get competitions (MVP: only Premier League)"""
    cache_key = "competitions:PL"
    
    # Check cache
    cached = cache.get(cache_key)
    if cached:
        return cached
    
    # Return normalized PL competition
    competitions = [
        {
            "id": "PL",
            "name": "Premier League",
            "areaName": "England"
        }
    ]
    
    # Cache for 1 hour
    cache.set(cache_key, competitions, ttl_seconds=3600)
    
    return competitions
