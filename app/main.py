from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from app.api import dashboard, matches, teams, competitions
from app.services.provider import provider

app = FastAPI(title="Soccer Insights API", version="1.0.0")

# CORS middleware for localhost frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(dashboard.router, prefix="/api", tags=["dashboard"])
app.include_router(matches.router, prefix="/api", tags=["matches"])
app.include_router(teams.router, prefix="/api", tags=["teams"])
app.include_router(competitions.router, prefix="/api", tags=["competitions"])


@app.get("/health")
async def health_check():
    """Health check endpoint with provider ping"""
    provider_ok = await provider.ping_competition("PL")
    
    return {
        "ok": True,
        "timestamp": datetime.utcnow().isoformat(),
        "provider": "football-data.org",
        "providerOk": provider_ok
    }

