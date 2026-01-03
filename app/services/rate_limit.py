"""Rate limiter utility for API calls with exponential backoff"""
import asyncio
import time
import logging
from typing import Optional
from dataclasses import dataclass, field
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class RateLimiter:
    """Rate limiter with sliding window and exponential backoff"""
    
    max_requests_per_minute: int = 8  # Leave headroom from 10/min limit
    backoff_base: float = 2.0  # Base for exponential backoff
    max_retries: int = 5
    
    # Internal state
    _request_timestamps: deque = field(default_factory=deque)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    
    def __post_init__(self):
        # Ensure deque is initialized
        if not isinstance(self._request_timestamps, deque):
            self._request_timestamps = deque()
        if not isinstance(self._lock, asyncio.Lock):
            self._lock = asyncio.Lock()
    
    async def acquire(self) -> None:
        """Acquire permission to make a request, blocking if rate limit reached"""
        async with self._lock:
            now = time.time()
            window_start = now - 60.0
            
            # Remove timestamps outside the window
            while self._request_timestamps and self._request_timestamps[0] < window_start:
                self._request_timestamps.popleft()
            
            # If at limit, wait until oldest request exits window
            if len(self._request_timestamps) >= self.max_requests_per_minute:
                oldest = self._request_timestamps[0]
                wait_time = oldest - window_start
                if wait_time > 0:
                    logger.info(f"Rate limit reached, waiting {wait_time:.2f}s")
                    await asyncio.sleep(wait_time)
                    # Re-clean after waiting
                    now = time.time()
                    window_start = now - 60.0
                    while self._request_timestamps and self._request_timestamps[0] < window_start:
                        self._request_timestamps.popleft()
            
            # Record this request
            self._request_timestamps.append(time.time())
    
    def get_backoff_delay(self, retry_count: int, retry_after: Optional[int] = None) -> float:
        """Calculate backoff delay for retry"""
        if retry_after is not None:
            return float(retry_after)
        return self.backoff_base ** retry_count
    
    @property
    def current_usage(self) -> int:
        """Get current number of requests in the window"""
        now = time.time()
        window_start = now - 60.0
        # Count requests in window without modifying the deque
        return sum(1 for ts in self._request_timestamps if ts >= window_start)


class RateLimitedClient:
    """HTTP client wrapper with rate limiting and retry logic"""
    
    def __init__(
        self,
        rate_limiter: RateLimiter,
        base_url: str,
        headers: dict,
    ):
        self.rate_limiter = rate_limiter
        self.base_url = base_url
        self.headers = headers
    
    async def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[dict] = None,
    ) -> dict:
        """Make rate-limited request with exponential backoff on 429"""
        import httpx
        
        retry_count = 0
        last_error = None
        
        while retry_count <= self.rate_limiter.max_retries:
            # Acquire rate limit permission
            await self.rate_limiter.acquire()
            
            url = f"{self.base_url}{endpoint}"
            
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.request(
                        method=method,
                        url=url,
                        headers=self.headers,
                        params=params,
                    )
                    
                    if response.status_code == 429:
                        # Rate limited by server
                        retry_after = response.headers.get("Retry-After")
                        retry_after_int = int(retry_after) if retry_after else None
                        
                        delay = self.rate_limiter.get_backoff_delay(retry_count, retry_after_int)
                        logger.warning(
                            f"Rate limited (429) on {endpoint}, retry {retry_count + 1}/{self.rate_limiter.max_retries}, "
                            f"waiting {delay:.2f}s"
                        )
                        await asyncio.sleep(delay)
                        retry_count += 1
                        continue
                    
                    if response.status_code >= 400:
                        raise Exception(f"API error {response.status_code}: {response.text}")
                    
                    return response.json()
                    
            except httpx.TimeoutException as e:
                logger.warning(f"Timeout on {endpoint}, retry {retry_count + 1}/{self.rate_limiter.max_retries}")
                last_error = e
                retry_count += 1
                await asyncio.sleep(self.rate_limiter.get_backoff_delay(retry_count))
                continue
            except httpx.RequestError as e:
                logger.warning(f"Request error on {endpoint}: {e}, retry {retry_count + 1}/{self.rate_limiter.max_retries}")
                last_error = e
                retry_count += 1
                await asyncio.sleep(self.rate_limiter.get_backoff_delay(retry_count))
                continue
        
        raise Exception(f"Max retries exceeded for {endpoint}: {last_error}")
