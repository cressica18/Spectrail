"""
backend/app/incremental/cache.py
================================
Incremental verification cache with content hashes and dependency fingerprints.

Never trusts stale cache entries. Validates on every access. Handles
corrupted caches, interrupted jobs, and concurrent access safely.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.incremental.schemas import CacheEntry, CacheStats

logger = logging.getLogger(__name__)

_DEFAULT_CACHE_DIR = Path(os.environ.get("SPECTRAIL_INCREMENTAL_CACHE_DIR", "data/incremental_cache"))


def compute_content_hash(content: str | bytes) -> str:
    """Compute SHA-256 hash of content."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def compute_dependency_fingerprint(dependencies: list[str]) -> str:
    """Compute fingerprint of dependencies."""
    sorted_deps = sorted(set(dependencies))
    dep_str = "\x00".join(sorted_deps)
    return hashlib.sha256(dep_str.encode("utf-8")).hexdigest()


def cache_key_for(content_hash: str, dependency_fingerprint: str, result_type: str) -> str:
    """Generate cache key from content hash and dependency fingerprint."""
    raw = f"{result_type}\x00{content_hash}\x00{dependency_fingerprint}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class IncrementalCache:
    """
    Disk-based cache for incremental verification results.
    
    Uses content hashes and dependency fingerprints for validation.
    Never trusts stale entries - validates on every access.
    """

    def __init__(self, cache_dir: Path | None = None):
        self.cache_dir = (cache_dir or _DEFAULT_CACHE_DIR).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.stats = CacheStats()

    def get(
        self,
        content_hash: str,
        dependency_fingerprint: str,
        result_type: str,
        current_deps: list[str] | None = None,
    ) -> dict[str, Any] | None:
        """
        Get cached result if valid.
        
        Validates content hash and dependency fingerprint. Never trusts stale entries.
        """
        key = cache_key_for(content_hash, dependency_fingerprint, result_type)
        cache_file = self.cache_dir / f"{key}.json"
        
        if not cache_file.exists():
            self.stats.misses += 1
            return None
        
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            entry = CacheEntry(**data)
            
            # Validate
            if entry.content_hash != content_hash:
                logger.debug(f"Cache invalidation: content hash mismatch for {key[:12]}")
                self.stats.invalidations += 1
                self.stats.misses += 1
                cache_file.unlink(missing_ok=True)
                return None
            
            if entry.dependency_fingerprint != dependency_fingerprint:
                logger.debug(f"Cache invalidation: dependency fingerprint mismatch for {key[:12]}")
                self.stats.invalidations += 1
                self.stats.misses += 1
                cache_file.unlink(missing_ok=True)
                return None
            
            # Additional validation with current deps if provided
            if current_deps is not None:
                current_fp = compute_dependency_fingerprint(current_deps)
                if current_fp != dependency_fingerprint:
                    logger.debug(f"Cache invalidation: current deps changed for {key[:12]}")
                    self.stats.invalidations += 1
                    self.stats.misses += 1
                    cache_file.unlink(missing_ok=True)
                    return None
            
            if not entry.valid:
                self.stats.misses += 1
                return None
            
            self.stats.hits += 1
            entry.last_validated = datetime.now(timezone.utc).isoformat()
            # Update last_validated
            try:
                with open(cache_file, "w", encoding="utf-8") as f:
                    json.dump(entry.model_dump(), f)
            except Exception:
                pass
            
            return entry.result_data
        
        except Exception as e:
            logger.warning(f"Cache read error for {key[:12]}: {e}")
            self.stats.misses += 1
            try:
                cache_file.unlink(missing_ok=True)
            except Exception:
                pass
            return None

    def put(
        self,
        content_hash: str,
        dependency_fingerprint: str,
        result_type: str,
        result_data: dict[str, Any],
        provenance: dict[str, Any] | None = None,
    ) -> None:
        """Store result in cache."""
        key = cache_key_for(content_hash, dependency_fingerprint, result_type)
        cache_file = self.cache_dir / f"{key}.json"
        tmp_file = self.cache_dir / f".{key}.{os.getpid()}.tmp"
        
        try:
            entry = CacheEntry(
                key=key,
                content_hash=content_hash,
                dependency_fingerprint=dependency_fingerprint,
                result_type=result_type,
                result_data=result_data,
                provenance=provenance or {},
                created_at=datetime.now(timezone.utc).isoformat(),
                last_validated=datetime.now(timezone.utc).isoformat(),
                valid=True,
            )
            tmp_file.write_text(json.dumps(entry.model_dump(), ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_file, cache_file)
        except Exception as e:
            logger.warning(f"Cache write error for {key[:12]}: {e}")
            if tmp_file.exists():
                try:
                    tmp_file.unlink()
                except Exception:
                    pass

    def invalidate(self, result_type: str | None = None) -> int:
        """Invalidate cache entries."""
        count = 0
        try:
            for cache_file in self.cache_dir.glob("*.json"):
                if cache_file.name.startswith('.'):
                    continue
                try:
                    if result_type:
                        with open(cache_file, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        if data.get("result_type") == result_type:
                            cache_file.unlink()
                            count += 1
                    else:
                        cache_file.unlink()
                        count += 1
                except Exception:
                    try:
                        cache_file.unlink()
                        count += 1
                    except Exception:
                        pass
            self.stats.invalidations += count
        except Exception:
            pass
        return count

    def get_stats(self) -> CacheStats:
        """Get cache statistics with hit rate."""
        total = self.stats.hits + self.stats.misses
        if total > 0:
            self.stats.hit_rate = self.stats.hits / total
        else:
            self.stats.hit_rate = 0.0
        self.stats.total_entries = len([f for f in self.cache_dir.glob("*.json") if not f.name.startswith('.')])
        return self.stats


def cache_key_for(content_hash: str, dependency_fingerprint: str, result_type: str) -> str:
    """Public function to generate cache key."""
    raw = f"{result_type}\x00{content_hash}\x00{dependency_fingerprint}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
