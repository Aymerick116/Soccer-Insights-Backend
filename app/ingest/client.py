"""Football Data API client for ingestion with rate limiting"""
import logging
from typing import List, Dict, Any, Optional
from datetime import date

from app.core.config import settings
from app.services.rate_limit import RateLimiter, RateLimitedClient

logger = logging.getLogger(__name__)


class FootballDataIngestionClient:
    """Client for Football-Data.org API optimized for batch ingestion"""
    
    def __init__(self):
        self.rate_limiter = RateLimiter(
            max_requests_per_minute=settings.ingestion_max_requests_per_minute,
            backoff_base=settings.ingestion_backoff_base,
            max_retries=settings.ingestion_max_retries,
        )
        self.client = RateLimitedClient(
            rate_limiter=self.rate_limiter,
            base_url=settings.football_data_base_url,
            headers={
                "X-Auth-Token": settings.football_data_api_token,
                "Accept": "application/json",
            },
        )
    
    async def get_competition(self, code: str = "PL") -> Dict[str, Any]:
        """Fetch competition details"""
        logger.info(f"Fetching competition: {code}")
        return await self.client.request("GET", f"/competitions/{code}")
    
    async def get_matches(
        self,
        competition_code: str,
        date_from: date,
        date_to: date,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch matches for a competition within a date range.
        
        Args:
            competition_code: Competition code (e.g., "PL")
            date_from: Start date
            date_to: End date  
            status: Optional status filter (SCHEDULED, TIMED, FINISHED, etc.)
        
        Returns:
            List of match dictionaries
        """
        params = {
            "dateFrom": date_from.isoformat(),
            "dateTo": date_to.isoformat(),
        }
        if status:
            params["status"] = status
        
        logger.info(
            f"Fetching matches for {competition_code}: {date_from} to {date_to}"
            + (f" (status={status})" if status else "")
        )
        
        response = await self.client.request(
            "GET",
            f"/competitions/{competition_code}/matches",
            params=params,
        )
        
        matches = response.get("matches", [])
        logger.info(f"Fetched {len(matches)} matches")
        return matches
    
    async def get_competition_teams(self, competition_code: str = "PL") -> List[Dict[str, Any]]:
        """Fetch all teams in a competition"""
        logger.info(f"Fetching teams for competition: {competition_code}")
        response = await self.client.request("GET", f"/competitions/{competition_code}/teams")
        teams = response.get("teams", [])
        logger.info(f"Fetched {len(teams)} teams")
        return teams


# Singleton instance
ingestion_client = FootballDataIngestionClient()
