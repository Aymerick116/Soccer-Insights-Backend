from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from contextlib import asynccontextmanager

# Import DB-backed routers (new)
from app.api import dashboard_db, matches_db, teams_db, upcoming_db
# Import original routers for backwards compatibility
from app.api import competitions
from app.services.provider import provider


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler"""
    # Startup
    yield
    # Shutdown - cleanup if needed


app = FastAPI(
    title="Soccer Insights API", 
    version="2.0.0",
    description="Soccer Insights API with PostgreSQL-backed data ingestion",
    lifespan=lifespan,
)

# CORS middleware for localhost frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include DB-backed routers (primary endpoints)
app.include_router(dashboard_db.router, prefix="/api", tags=["dashboard"])
app.include_router(matches_db.router, prefix="/api", tags=["matches"])
app.include_router(teams_db.router, prefix="/api", tags=["teams"])
app.include_router(upcoming_db.router, prefix="/api", tags=["upcoming"])
app.include_router(competitions.router, prefix="/api", tags=["competitions"])


@app.get("/health")
async def health_check():
    """Health check endpoint with provider ping"""
    from sqlalchemy import text
    
    # Check DB connection
    db_ok = True
    try:
        from app.db.session import async_engine
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    
    # Check provider (optional, may be rate limited)
    provider_ok = False
    try:
        provider_ok = await provider.ping_competition("PL")
    except Exception:
        pass
    
    return {
        "ok": db_ok,
        "timestamp": datetime.utcnow().isoformat(),
        "provider": "football-data.org",
        "providerOk": provider_ok,
        "databaseOk": db_ok,
    }

