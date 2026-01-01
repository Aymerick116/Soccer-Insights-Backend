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

