"""Rate limiting service with sliding window algorithm."""

import time
from dataclasses import dataclass, field
from typing import Dict


@dataclass
class RateLimitResult:
    """Result of a rate limit check."""
    allowed: bool
    retry_after: int = 0  # seconds until next allowed request
    remaining: int = 0  # remaining requests in window


@dataclass
class RateLimitEntry:
    """Entry tracking requests for an IP."""
    timestamps: list[float] = field(default_factory=list)


class RateLimiter:
    """
    IP-based rate limiter with sliding window algorithm.
    
    Tracks requests per IP within a time window and enforces limits.
    """

    def __init__(self, requests_per_minute: int, burst_limit: int):
        """
        Initialize rate limiter.
        
        Args:
            requests_per_minute: Maximum requests allowed per minute
            burst_limit: Maximum burst requests allowed in short period
        """
        self.requests_per_minute = requests_per_minute
        self.burst_limit = burst_limit
        self.window_seconds = 60
        self.burst_window_seconds = 5
        self._entries: Dict[str, RateLimitEntry] = {}

    def _cleanup_old_entries(self, entry: RateLimitEntry, current_time: float) -> None:
        """Remove timestamps older than the window."""
        cutoff = current_time - self.window_seconds
        entry.timestamps = [ts for ts in entry.timestamps if ts > cutoff]

    def check(self, ip: str) -> RateLimitResult:
        """
        Check if a request from the given IP is allowed.
        
        Args:
            ip: Client IP address
            
        Returns:
            RateLimitResult with allowed status and retry info
        """
        current_time = time.time()
        
        # Get or create entry for this IP
        if ip not in self._entries:
            self._entries[ip] = RateLimitEntry()
        
        entry = self._entries[ip]
        
        # Clean up old timestamps
        self._cleanup_old_entries(entry, current_time)
        
        # Check burst limit (requests in last 5 seconds)
        burst_cutoff = current_time - self.burst_window_seconds
        burst_count = sum(1 for ts in entry.timestamps if ts > burst_cutoff)
        
        if burst_count >= self.burst_limit:
            # Calculate retry after based on oldest burst timestamp
            burst_timestamps = [ts for ts in entry.timestamps if ts > burst_cutoff]
            if burst_timestamps:
                oldest_burst = min(burst_timestamps)
                retry_after = int(self.burst_window_seconds - (current_time - oldest_burst)) + 1
            else:
                retry_after = self.burst_window_seconds
            
            return RateLimitResult(
                allowed=False,
                retry_after=max(1, retry_after),
                remaining=0,
            )
        
        # Check per-minute limit
        if len(entry.timestamps) >= self.requests_per_minute:
            # Calculate retry after based on oldest timestamp
            oldest = min(entry.timestamps)
            retry_after = int(self.window_seconds - (current_time - oldest)) + 1
            
            return RateLimitResult(
                allowed=False,
                retry_after=max(1, retry_after),
                remaining=0,
            )
        
        # Request allowed - record timestamp
        entry.timestamps.append(current_time)
        remaining = self.requests_per_minute - len(entry.timestamps)
        
        return RateLimitResult(
            allowed=True,
            retry_after=0,
            remaining=remaining,
        )

    def reset(self, ip: str) -> None:
        """Reset rate limit for an IP (for testing)."""
        if ip in self._entries:
            del self._entries[ip]

    def reset_all(self) -> None:
        """Reset all rate limits (for testing)."""
        self._entries.clear()
