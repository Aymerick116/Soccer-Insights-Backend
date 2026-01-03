"""CLI runner for ingestion"""
import asyncio
import argparse
import logging
import sys
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


async def run_once():
    """Run ingestion once"""
    from app.ingest.service import run_ingestion_once
    
    start = datetime.now()
    logger.info("=" * 60)
    logger.info("INGESTION START")
    logger.info("=" * 60)
    
    try:
        result = await run_ingestion_once()
        
        elapsed = (datetime.now() - start).total_seconds()
        logger.info("=" * 60)
        logger.info("INGESTION COMPLETE")
        logger.info(f"Duration: {elapsed:.2f}s")
        logger.info(f"Results: {result}")
        logger.info("=" * 60)
        
        return result
    except Exception as e:
        logger.exception(f"Ingestion failed: {e}")
        raise


async def run_scheduled(interval_minutes: int = 30):
    """Run ingestion on a schedule using APScheduler"""
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.interval import IntervalTrigger
    except ImportError:
        logger.error("APScheduler not installed. Install with: pip install apscheduler")
        sys.exit(1)
    
    from app.ingest.service import run_ingestion_once
    
    scheduler = AsyncIOScheduler()
    
    async def job():
        try:
            await run_ingestion_once()
        except Exception as e:
            logger.exception(f"Scheduled ingestion failed: {e}")
    
    # Run immediately on start
    logger.info(f"Starting scheduled ingestion (interval: {interval_minutes} minutes)")
    await job()
    
    # Then schedule recurring
    scheduler.add_job(
        job,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="ingestion_job",
        replace_existing=True,
    )
    
    scheduler.start()
    
    try:
        # Keep running
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down scheduler...")
        scheduler.shutdown()


def main():
    parser = argparse.ArgumentParser(description="Soccer Insights Data Ingestion")
    parser.add_argument(
        "--mode",
        choices=["once", "scheduled"],
        default="once",
        help="Run mode: 'once' for single run, 'scheduled' for recurring",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Interval in minutes for scheduled mode (default: 30)",
    )
    
    args = parser.parse_args()
    
    if args.mode == "once":
        asyncio.run(run_once())
    elif args.mode == "scheduled":
        asyncio.run(run_scheduled(args.interval))


if __name__ == "__main__":
    main()
