"""Simple in-memory TTL cache"""
from typing import Any, Optional
from datetime import datetime, timedelta
from app.core.config import settings


class TTLCache:
    """Simple TTL cache implementation"""
    
    def __init__(self, default_ttl_seconds: int = None):
        self._cache: dict[str, tuple[Any, datetime]] = {}
        self.default_ttl = default_ttl_seconds or settings.cache_ttl_seconds
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache if not expired"""
        if key not in self._cache:
            return None
        
        value, expiry = self._cache[key]
        
        if datetime.now() > expiry:
            del self._cache[key]
            return None
        
        return value
    
    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """Set value in cache with TTL"""
        ttl = ttl_seconds or self.default_ttl
        expiry = datetime.now() + timedelta(seconds=ttl)
        self._cache[key] = (value, expiry)
    
    def clear(self) -> None:
        """Clear all cache entries"""
        self._cache.clear()
    
    def delete(self, key: str) -> None:
        """Delete a specific cache entry"""
        if key in self._cache:
            del self._cache[key]


# Global cache instance
cache = TTLCache()

