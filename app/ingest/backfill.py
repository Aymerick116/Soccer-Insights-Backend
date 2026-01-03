"""Backfill command for historical data"""
import asyncio
import argparse
import logging
import sys
from datetime import date, timedelta

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


async def backfill_season(competition_code: str, season_year: int):
    """
    Backfill all matches for a season.
    
    Args:
        competition_code: Competition code (e.g., "PL")
        season_year: Starting year of the season (e.g., 2024 for 2024/25 season)
    """
    from app.db.session import AsyncSessionLocal
    from app.ingest.client import ingestion_client
    from app.ingest.repository import upsert_competition, upsert_matches_batch
    
    # Season typically runs Aug to May
    season_start = date(season_year, 8, 1)
    season_end = date(season_year + 1, 5, 31)
    
    logger.info(f"Backfilling {competition_code} season {season_year}/{season_year + 1}")
    logger.info(f"Date range: {season_start} to {season_end}")
    
    async with AsyncSessionLocal() as session:
        # Upsert competition first
        competition_data = await ingestion_client.get_competition(competition_code)
        await upsert_competition(
            session,
            code=competition_data.get("code", competition_code),
            name=competition_data.get("name", "Unknown"),
            area_name=competition_data.get("area", {}).get("name", "Unknown"),
        )
        
        # Fetch matches in monthly chunks to stay within rate limits
        current_start = season_start
        total_matches = 0
        
        while current_start <= season_end:
            # Fetch one month at a time
            current_end = min(
                current_start + timedelta(days=30),
                season_end,
            )
            
            logger.info(f"Fetching matches: {current_start} to {current_end}")
            
            try:
                matches_data = await ingestion_client.get_matches(
                    competition_code,
                    current_start,
                    current_end,
                )
                
                count = await upsert_matches_batch(
                    session,
                    matches_data,
                    competition_code,
                )
                
                total_matches += count
                logger.info(f"Upserted {count} matches (total: {total_matches})")
                
            except Exception as e:
                logger.error(f"Error fetching {current_start} to {current_end}: {e}")
                # Continue with next chunk
            
            current_start = current_end + timedelta(days=1)
        
        logger.info(f"Backfill complete. Total matches: {total_matches}")
        return total_matches


def main():
    parser = argparse.ArgumentParser(description="Backfill historical match data")
    parser.add_argument(
        "--competition",
        default="PL",
        help="Competition code (default: PL)",
    )
    parser.add_argument(
        "--season",
        type=int,
        required=True,
        help="Season starting year (e.g., 2024 for 2024/25 season)",
    )
    
    args = parser.parse_args()
    
    asyncio.run(backfill_season(args.competition, args.season))


if __name__ == "__main__":
    main()
