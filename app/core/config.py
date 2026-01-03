"""Application configuration"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings"""
    
    app_name: str = "Soccer Insights API"
    debug: bool = True
    cache_ttl_seconds: int = 300  # 5 minutes default TTL
    
    # Football-Data.org API
    football_data_api_token: Optional[str] = None
    football_data_base_url: str = "https://api.football-data.org/v4"
    
    # Insights configuration
    insight_fixture_limit: int = 3  # Max fixtures to compute insights for (reduced to respect rate limits)
    
    # Database configuration
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "soccer_insights"
    postgres_user: str = "soccer"
    postgres_password: str = "soccer_pass"
    db_echo: bool = False  # Set to True to log SQL queries
    
    # Ingestion configuration
    ingestion_max_requests_per_minute: int = 8  # Leave headroom from 10 req/min limit
    ingestion_backoff_base: float = 2.0  # Exponential backoff base (seconds)
    ingestion_max_retries: int = 5
    ingestion_days_ahead: int = 14  # Fetch matches for next N days
    ingestion_days_back: int = 14  # Fetch finished matches for last N days
    default_form_last_n: int = 5  # Default number of matches for form calculation
    
    # Timezone for date calculations
    timezone: str = "America/New_York"
    
    @property
    def database_url(self) -> str:
        """Construct async database URL"""
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
    @property
    def database_url_sync(self) -> str:
        """Construct sync database URL (for Alembic migrations)"""
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        env_file_encoding = "utf-8"
    
    def validate_token(self):
        """Validate that API token is set"""
        if not self.football_data_api_token:
            raise ValueError(
                "FOOTBALL_DATA_API_TOKEN environment variable is required. "
                "Please set it in your .env file or environment."
            )


settings = Settings()

# Validate token when settings are loaded (will raise if missing)
try:
    settings.validate_token()
except ValueError as e:
    import sys
    print(f"ERROR: {e}", file=sys.stderr)
    sys.exit(1)

