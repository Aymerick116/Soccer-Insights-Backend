"""Main ingestion service"""
import logging
import asyncio
from datetime import date, datetime, timedelta
from typing import Optional
import pytz

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.ingest.client import ingestion_client
from app.ingest.repository import (
    upsert_competition,
    upsert_matches_batch,
    get_teams_in_date_range,
    get_team_recent_finished_matches,
    upsert_team_form_snapshot,
)
from app.ingest.form import compute_team_form

logger = logging.getLogger(__name__)


class IngestionService:
    """Service for ingesting data from Football-Data.org into Postgres"""
    
    def __init__(self, competition_code: str = "PL"):
        self.competition_code = competition_code
        self.tz = pytz.timezone(settings.timezone)
    
    def _get_today_local(self) -> date:
        """Get today's date in local timezone"""
        return datetime.now(self.tz).date()
    
    async def ingest_competition(self, session: AsyncSession) -> None:
        """Ingest competition details"""
        logger.info(f"Ingesting competition: {self.competition_code}")
        
        competition_data = await ingestion_client.get_competition(self.competition_code)
        
        await upsert_competition(
            session,
            code=competition_data.get("code", self.competition_code),
            name=competition_data.get("name", "Unknown"),
            area_name=competition_data.get("area", {}).get("name", "Unknown"),
        )
        
        logger.info(f"Competition {self.competition_code} upserted")
    
    async def ingest_matches(
        self,
        session: AsyncSession,
        date_from: date,
        date_to: date,
    ) -> int:
        """
        Ingest matches for a date range.
        
        This also upserts teams from match data.
        
        Args:
            session: Database session
            date_from: Start date
            date_to: End date
        
        Returns:
            Number of matches upserted
        """
        logger.info(f"Ingesting matches from {date_from} to {date_to}")
        
        matches_data = await ingestion_client.get_matches(
            self.competition_code,
            date_from,
            date_to,
        )
        
        count = await upsert_matches_batch(
            session,
            matches_data,
            self.competition_code,
        )
        
        logger.info(f"Upserted {count} matches")
        return count
    
    async def compute_team_forms(
        self,
        session: AsyncSession,
        as_of_date: date,
        last_n: int = 5,
    ) -> int:
        """
        Compute and store team form snapshots for all teams with recent activity.
        
        Args:
            session: Database session
            as_of_date: Date to compute form for
            last_n: Number of recent matches to analyze
        
        Returns:
            Number of snapshots created/updated
        """
        # Get teams involved in matches in our date window
        today = self._get_today_local()
        date_from = today - timedelta(days=settings.ingestion_days_back)
        date_to = today + timedelta(days=settings.ingestion_days_ahead)
        
        team_ids = await get_teams_in_date_range(
            session,
            self.competition_code,
            date_from,
            date_to,
        )
        
        logger.info(f"Computing form snapshots for {len(team_ids)} teams")
        
        count = 0
        for team_id in team_ids:
            # Get team's recent finished matches from DB
            recent_matches = await get_team_recent_finished_matches(
                session,
                team_id,
                limit=last_n,
            )
            
            # Compute form
            form_data = compute_team_form(recent_matches, team_id, last_n)
            
            # Upsert snapshot
            await upsert_team_form_snapshot(
                session,
                team_id=team_id,
                as_of_date=as_of_date,
                last_n=last_n,
                **form_data,
            )
            count += 1
        
        await session.commit()
        logger.info(f"Computed {count} team form snapshots")
        return count
    
    async def run_full_ingestion(self) -> dict:
        """
        Run a full ingestion cycle:
        1. Upsert competition
        2. Fetch upcoming matches (today -> +14 days)
        3. Fetch finished matches (-14 days -> yesterday)
        4. Compute team form snapshots
        
        Returns:
            Summary dict with counts
        """
        today = self._get_today_local()
        yesterday = today - timedelta(days=1)
        
        # Date ranges
        upcoming_from = today
        upcoming_to = today + timedelta(days=settings.ingestion_days_ahead)
        
        finished_from = today - timedelta(days=settings.ingestion_days_back)
        finished_to = yesterday
        
        async with AsyncSessionLocal() as session:
            # 1. Competition
            await self.ingest_competition(session)
            
            # 2. Upcoming matches
            upcoming_count = await self.ingest_matches(
                session,
                upcoming_from,
                upcoming_to,
            )
            
            # 3. Finished matches (for results updates)
            finished_count = await self.ingest_matches(
                session,
                finished_from,
                finished_to,
            )
            
            # 4. Compute form snapshots
            form_count = await self.compute_team_forms(
                session,
                as_of_date=today,
                last_n=settings.default_form_last_n,
            )
            
            return {
                "competition": self.competition_code,
                "upcoming_matches": upcoming_count,
                "finished_matches": finished_count,
                "form_snapshots": form_count,
                "as_of_date": today.isoformat(),
            }


# Singleton instance
ingestion_service = IngestionService()


async def run_ingestion_once() -> dict:
    """Run a single ingestion cycle"""
    logger.info("Starting ingestion cycle...")
    result = await ingestion_service.run_full_ingestion()
    logger.info(f"Ingestion complete: {result}")
    return result
