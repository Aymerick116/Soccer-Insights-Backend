"""Football-Data.org API provider"""
import httpx
import asyncio
from typing import Optional, List, Dict, Any
from datetime import datetime
from fastapi import HTTPException
from app.core.config import settings


class FootballDataProvider:
    """Provider for Football-Data.org API v4"""
    
    def __init__(self):
        self.base_url = settings.football_data_base_url
        self.token = settings.football_data_api_token
        self.timeout = httpx.Timeout(10.0, connect=5.0)
        self._last_request_time = 0
        # Minimum 200ms between requests (5 requests/second max) to respect free tier limits
        self._min_request_interval = 0.2
    
    async def _rate_limit_delay(self):
        """Add delay to respect rate limits"""
        current_time = asyncio.get_event_loop().time()
        time_since_last = current_time - self._last_request_time
        if time_since_last < self._min_request_interval:
            await asyncio.sleep(self._min_request_interval - time_since_last)
        self._last_request_time = asyncio.get_event_loop().time()
    
    async def _request(
        self, 
        method: str, 
        endpoint: str, 
        params: Optional[Dict[str, Any]] = None,
        retry_count: int = 0
    ) -> Dict[str, Any]:
        """Make authenticated request to Football-Data.org API"""
        # Rate limit delay
        await self._rate_limit_delay()
        
        url = f"{self.base_url}{endpoint}"
        headers = {
            "X-Auth-Token": self.token,
            "Accept": "application/json"
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params
                )
                
                # Handle rate limiting with retry
                if response.status_code == 429:
                    if retry_count < 3:
                        # Exponential backoff: 2s, 4s, 8s
                        wait_time = 2 ** retry_count
                        await asyncio.sleep(wait_time)
                        return await self._request(method, endpoint, params, retry_count + 1)
                    else:
                        raise HTTPException(
                            status_code=503,
                            detail="Rate limit hit. Please retry shortly."
                        )
                
                # Handle other errors
                if response.status_code >= 400:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"API error: {response.text}"
                    )
                
                return response.json()
            
            except httpx.TimeoutException:
                raise HTTPException(
                    status_code=504,
                    detail="Request timeout to Football-Data.org API"
                )
            except httpx.RequestError as e:
                raise HTTPException(
                    status_code=503,
                    detail=f"Failed to connect to Football-Data.org API: {str(e)}"
                )
    
    async def ping_competition(self, competition_code: str = "PL") -> bool:
        """Lightweight ping to check provider availability"""
        try:
            await self._request("GET", f"/competitions/{competition_code}")
            return True
        except HTTPException as e:
            if e.status_code == 503:
                return False
            raise
    
    async def get_competition(self, competition_code: str = "PL") -> Dict[str, Any]:
        """Get competition details"""
        return await self._request("GET", f"/competitions/{competition_code}")
    
    async def get_fixtures(
        self, 
        competition_code: str, 
        date_from: str, 
        date_to: str
    ) -> List[Dict[str, Any]]:
        """Get fixtures for a date range"""
        endpoint = f"/competitions/{competition_code}/matches"
        params = {
            "dateFrom": date_from,
            "dateTo": date_to
        }
        response = await self._request("GET", endpoint, params=params)
        return response.get("matches", [])
    
    async def get_match(self, match_id: int) -> Dict[str, Any]:
        """Get single match by ID"""
        return await self._request("GET", f"/matches/{match_id}")
    
    async def get_team(self, team_id: int) -> Dict[str, Any]:
        """Get team details"""
        return await self._request("GET", f"/teams/{team_id}")
    
    async def get_team_matches(
        self, 
        team_id: int, 
        status: str = "FINISHED",
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Get team matches"""
        endpoint = f"/teams/{team_id}/matches"
        params = {"status": status}
        
        # Note: Football-Data.org may not support limit parameter
        # We'll fetch and slice if needed
        response = await self._request("GET", endpoint, params=params)
        matches = response.get("matches", [])
        
        if limit and len(matches) > limit:
            matches = matches[:limit]
        
        return matches


# Global provider instance
provider = FootballDataProvider()
