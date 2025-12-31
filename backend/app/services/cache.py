"""In-memory cache service for TTS preview."""

import time
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class CacheEntry:
    """Cache entry with data and expiration."""
    data: bytes
    expires_at: float


class PreviewCache:
    """
    In-memory cache for TTS preview audio.
    
    Caches audio by hash of (text + voiceId + settings).
    """

    def __init__(self, ttl_seconds: int = 3600, max_entries: int = 1000):
        """
        Initialize cache.
        
        Args:
            ttl_seconds: Time-to-live for cache entries (default 1 hour)
            max_entries: Maximum number of entries to store
        """
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._cache: Dict[str, CacheEntry] = {}

    def _cleanup_expired(self) -> None:
        """Remove expired entries."""
        current_time = time.time()
        expired_keys = [
            key for key, entry in self._cache.items()
            if entry.expires_at < current_time
        ]
        for key in expired_keys:
            del self._cache[key]

    def _evict_if_needed(self) -> None:
        """Evict oldest entries if cache is full."""
        if len(self._cache) >= self.max_entries:
            # Remove oldest 10% of entries
            entries_to_remove = max(1, self.max_entries // 10)
            sorted_keys = sorted(
                self._cache.keys(),
                key=lambda k: self._cache[k].expires_at
            )
            for key in sorted_keys[:entries_to_remove]:
                del self._cache[key]

    def get(self, cache_key: str) -> Optional[bytes]:
        """
        Get cached audio data.
        
        Args:
            cache_key: Hash key for the cached content
            
        Returns:
            Cached audio bytes or None if not found/expired
        """
        self._cleanup_expired()
        
        entry = self._cache.get(cache_key)
        if entry is None:
            return None
        
        if entry.expires_at < time.time():
            del self._cache[cache_key]
            return None
        
        return entry.data

    def set(self, cache_key: str, data: bytes) -> None:
        """
        Store audio data in cache.
        
        Args:
            cache_key: Hash key for the content
            data: Audio bytes to cache
        """
        self._cleanup_expired()
        self._evict_if_needed()
        
        self._cache[cache_key] = CacheEntry(
            data=data,
            expires_at=time.time() + self.ttl_seconds,
        )

    def clear(self) -> None:
        """Clear all cache entries."""
        self._cache.clear()

    def size(self) -> int:
        """Get number of entries in cache."""
        return len(self._cache)


# Singleton instance
preview_cache = PreviewCache()
