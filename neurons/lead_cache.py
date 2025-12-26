"""
In-Memory Lead Cache for Instant Validator Responses

This module maintains a fast, in-memory cache of high-quality leads for instant
retrieval during validator queries. All operations are synchronous and non-blocking.

Design:
- Pre-validated, high-quality leads cached in memory
- Deterministic ordering (by quality score, then email hash for stability)
- Thread-safe operations
- Automatic refresh from pool
- Industry/region indexing for fast filtering
"""

import threading
import hashlib
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
from datetime import datetime, timezone
import bittensor as bt


class LeadCache:
    """
    Thread-safe in-memory cache of high-quality leads for instant validator responses.
    
    Features:
    - Pre-validated leads (score >= 0.70)
    - Deterministic ordering (stable across requests)
    - Industry/region indexing for O(1) filtering
    - Automatic refresh from pool
    """
    
    def __init__(self, max_cache_size: int = 500):
        """
        Initialize lead cache.
        
        Args:
            max_cache_size: Maximum number of leads to cache (default: 500)
        """
        self.max_cache_size = max_cache_size
        self._lock = threading.RLock()  # Reentrant lock for nested calls
        
        # Main cache: List of leads sorted by quality score (highest first)
        self._leads: List[Dict] = []
        
        # Indexes for fast filtering
        self._industry_index: Dict[str, List[int]] = defaultdict(list)  # industry -> [indices]
        self._region_index: Dict[str, List[int]] = defaultdict(list)  # region -> [indices]
        self._all_leads_index: List[int] = []  # All leads (no filter)
        
        # Cache metadata
        self._last_refresh: Optional[datetime] = None
        self._cache_hits = 0
        self._cache_misses = 0
    
    def add_leads(self, leads: List[Dict]) -> int:
        """
        Add leads to cache (thread-safe).
        
        Only adds leads with quality_score >= 0.70.
        Maintains deterministic ordering.
        
        Args:
            leads: List of lead dictionaries with quality_score field
            
        Returns:
            Number of leads actually added
        """
        with self._lock:
            added_count = 0
            
            for lead in leads:
                # Only cache high-quality leads (score >= 0.70)
                quality_score = lead.get('quality_score', 0.0)
                if quality_score < 0.70:
                    continue
                
                # Skip duplicates (by email)
                email = lead.get('email', '').lower()
                if any(l.get('email', '').lower() == email for l in self._leads):
                    continue
                
                # Add to cache
                self._leads.append(lead)
                added_count += 1
            
            # Sort by quality score (descending), then by email hash for stability
            self._leads.sort(key=lambda l: (
                -l.get('quality_score', 0.0),  # Negative for descending
                self._email_hash(l.get('email', ''))  # Stable tie-breaker
            ))
            
            # Trim to max size (keep highest quality)
            if len(self._leads) > self.max_cache_size:
                self._leads = self._leads[:self.max_cache_size]
            
            # Rebuild indexes
            self._rebuild_indexes()
            
            self._last_refresh = datetime.now(timezone.utc)
            return added_count
    
    def _email_hash(self, email: str) -> str:
        """Generate deterministic hash for email (for stable sorting)."""
        return hashlib.md5(email.lower().encode()).hexdigest()
    
    def _rebuild_indexes(self):
        """Rebuild industry/region indexes (call with lock held)."""
        self._industry_index.clear()
        self._region_index.clear()
        self._all_leads_index = list(range(len(self._leads)))
        
        for idx, lead in enumerate(self._leads):
            industry = lead.get('industry', '').lower().strip()
            region = lead.get('region', '').lower().strip()
            
            if industry:
                self._industry_index[industry].append(idx)
            if region:
                self._region_index[region].append(idx)
    
    def get_leads(
        self,
        num_leads: int,
        industry: Optional[str] = None,
        region: Optional[str] = None
    ) -> List[Dict]:
        """
        Get leads from cache (instant, non-blocking).
        
        Args:
            num_leads: Number of leads to return
            industry: Optional industry filter (case-insensitive)
            region: Optional region filter (case-insensitive)
            
        Returns:
            List of lead dictionaries (deterministic order)
        """
        with self._lock:
            if not self._leads:
                self._cache_misses += 1
                return []
            
            self._cache_hits += 1
            
            # Determine which indices to use
            if industry and region:
                # Both filters: intersect industry and region indices
                industry_indices = set(self._industry_index.get(industry.lower().strip(), []))
                region_indices = set(self._region_index.get(region.lower().strip(), []))
                indices = sorted(list(industry_indices & region_indices))
            elif industry:
                indices = self._industry_index.get(industry.lower().strip(), [])
            elif region:
                indices = self._region_index.get(region.lower().strip(), [])
            else:
                indices = self._all_leads_index
            
            # Return leads in deterministic order (already sorted by quality_score)
            selected_leads = [self._leads[idx] for idx in indices[:num_leads]]
            
            return selected_leads
    
    def get_stats(self) -> Dict:
        """Get cache statistics."""
        with self._lock:
            return {
                "cached_leads": len(self._leads),
                "max_size": self.max_cache_size,
                "last_refresh": self._last_refresh.isoformat() if self._last_refresh else None,
                "cache_hits": self._cache_hits,
                "cache_misses": self._cache_misses,
                "hit_rate": (
                    self._cache_hits / (self._cache_hits + self._cache_misses)
                    if (self._cache_hits + self._cache_misses) > 0 else 0.0
                )
            }
    
    def clear(self):
        """Clear cache (thread-safe)."""
        with self._lock:
            self._leads.clear()
            self._industry_index.clear()
            self._region_index.clear()
            self._all_leads_index.clear()
            self._last_refresh = None


# Global singleton instance
_lead_cache: Optional[LeadCache] = None
_cache_lock = threading.Lock()


def get_lead_cache() -> LeadCache:
    """Get global lead cache instance (singleton)."""
    global _lead_cache
    with _cache_lock:
        if _lead_cache is None:
            _lead_cache = LeadCache(max_cache_size=500)
        return _lead_cache


def refresh_cache_from_pool(wallet=None, max_leads: int = 500):
    """
    Refresh cache from pool (non-blocking, runs in background).
    
    This function should be called periodically to keep cache fresh.
    It reads from local JSON file (fast) or cloud (slower but async).
    """
    try:
        from Leadpoet.base.utils.pool import get_leads_from_pool
        
        # Try local JSON first (instant, no I/O)
        leads = get_leads_from_pool(max_leads, industry=None, region=None, wallet=None)
        
        # If local pool empty, try cloud (but don't block)
        if not leads and wallet:
            try:
                # This may be slow, but we're in background thread
                leads = get_leads_from_pool(max_leads, industry=None, region=None, wallet=wallet)
            except Exception as e:
                bt.logging.debug(f"Cloud pool read failed: {e}")
        
        if leads:
            # Score leads and add to cache
            from neurons.lead_quality_scorer import calculate_lead_quality_score
            
            scored_leads = []
            for lead in leads:
                score, breakdown = calculate_lead_quality_score(lead)
                lead['quality_score'] = score
                lead['quality_score_breakdown'] = breakdown
                scored_leads.append(lead)
            
            cache = get_lead_cache()
            added = cache.add_leads(scored_leads)
            bt.logging.debug(f"Cache refreshed: added {added} leads")
    except Exception as e:
        bt.logging.warning(f"Cache refresh failed: {e}")

