"""
Crawl Cache for LeadPoet Miner

Implements SQLite-based domain crawl caching to avoid redundant Firecrawl calls.
"""

import os
import sqlite3
import time
from pathlib import Path
from typing import Optional
import threading


# Cache TTL in seconds (1 hour for testing - was 14 days)
CRAWL_TTL = 60 * 60 * 1


class CrawlCache:
    """Thread-safe SQLite cache for tracking crawled domains."""
    
    def __init__(self, db_path: str = None):
        """
        Initialize crawl cache.
        
        Args:
            db_path: Path to SQLite database file
        """
        if db_path is None:
            # Prefer explicit env var, then XDG cache, then ~/.cache
            base_dir = (
                os.environ.get("LEADPOET_CACHE_DIR")
                or os.environ.get("XDG_CACHE_HOME")
                or str(Path.home() / ".cache")
            )
            self.db_path = Path(base_dir) / "leadpoet" / "crawl_cache.db"
        else:
            self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._init_db()
    
    def _get_conn(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'conn'):
            # Use WAL for better concurrency; ensure same-thread safety handled via thread-local
            self._local.conn = sqlite3.connect(str(self.db_path))
            try:
                self._local.conn.execute("PRAGMA journal_mode=WAL;")
            except Exception:
                pass
        return self._local.conn
    
    def _init_db(self):
        """Initialize database schema."""
        conn = self._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS crawled (
                domain TEXT PRIMARY KEY,
                last_crawled INTEGER NOT NULL,
                lead_count INTEGER DEFAULT 0,
                success BOOLEAN DEFAULT 1
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_last_crawled 
            ON crawled(last_crawled)
        """)
        conn.commit()
        try:
            parent = self.db_path.parent
            file_exists = self.db_path.exists()
            parent_writable = os.access(parent, os.W_OK)
            file_writable = os.access(self.db_path, os.W_OK) if file_exists else True
            print(f"[CrawlCache] Using cache at {self.db_path} (dir_writable={parent_writable}, file_writable={file_writable})")
        except Exception:
            pass
    
    def should_crawl(self, domain: str, ttl: int = CRAWL_TTL) -> bool:
        """
        Check if domain should be crawled.
        
        Args:
            domain: Domain name (e.g., "clickup.com")
            ttl: Time-to-live in seconds
            
        Returns:
            True if domain should be crawled, False if cached
        """
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT last_crawled, success FROM crawled WHERE domain = ?",
            (domain,)
        )
        row = cur.fetchone()
        
        if not row:
            return True  # Never crawled
        
        last_crawled, success = row
        age = time.time() - last_crawled
        
        # If previous crawl failed, use shorter TTL (1 day)
        if not success:
            return age > (60 * 60 * 24)
        
        # Normal TTL
        return age > ttl
    
    def mark_crawled(
        self, 
        domain: str, 
        lead_count: int = 0, 
        success: bool = True
    ):
        """
        Mark domain as crawled.
        
        Args:
            domain: Domain name
            lead_count: Number of leads extracted
            success: Whether crawl was successful
        """
        conn = self._get_conn()
        conn.execute(
            """
            INSERT OR REPLACE INTO crawled (domain, last_crawled, lead_count, success)
            VALUES (?, ?, ?, ?)
            """,
            (domain, int(time.time()), lead_count, int(success))
        )
        conn.commit()
    
    def get_stats(self) -> dict:
        """Get cache statistics."""
        conn = self._get_conn()
        
        # Total domains
        total = conn.execute("SELECT COUNT(*) FROM crawled").fetchone()[0]
        
        # Fresh (within TTL)
        cutoff = int(time.time() - CRAWL_TTL)
        fresh = conn.execute(
            "SELECT COUNT(*) FROM crawled WHERE last_crawled > ?",
            (cutoff,)
        ).fetchone()[0]
        
        # Success rate
        success_count = conn.execute(
            "SELECT COUNT(*) FROM crawled WHERE success = 1"
        ).fetchone()[0]
        
        # Total leads
        total_leads = conn.execute(
            "SELECT SUM(lead_count) FROM crawled"
        ).fetchone()[0] or 0
        
        return {
            "total_domains": total,
            "fresh_domains": fresh,
            "success_rate": success_count / total if total > 0 else 0,
            "total_leads": total_leads,
            "cache_hit_rate": fresh / total if total > 0 else 0,
        }
    
    def cleanup_old_entries(self, max_age_days: int = 90):
        """
        Remove entries older than max_age_days.
        
        Args:
            max_age_days: Maximum age in days
        """
        conn = self._get_conn()
        cutoff = int(time.time() - (max_age_days * 24 * 60 * 60))
        conn.execute("DELETE FROM crawled WHERE last_crawled < ?", (cutoff,))
        conn.commit()
    
    def close(self):
        """Close database connection."""
        if hasattr(self._local, 'conn'):
            self._local.conn.close()
            del self._local.conn


# Global cache instance
_cache_instance: Optional[CrawlCache] = None


def get_cache() -> CrawlCache:
    """Get or create global cache instance."""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = CrawlCache()
    return _cache_instance
