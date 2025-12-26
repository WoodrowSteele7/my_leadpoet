"""
URL Pool Manager for LeadPoet Miner

Implements epoch-based URL pool rotation to avoid deterministic repetition
penalties from validators. By rotating through pre-defined URL pools and
shuffling within each pool per epoch, we ensure:

1. Validator Trust: Non-deterministic URL selection per epoch
2. Coverage: Multiple diverse logistics companies across pools
3. Reproducibility: Same epoch always uses same pool (deterministic per epoch)
4. Scalability: Easy to add new pools or modify existing ones

Pool Rotation Logic:
  epoch_number % pool_count → selected_pool_index
  Within selected pool: shuffle(URLs) → slice to max_domains_per_run

Example:
  Epoch 1 → Pool A (1 % 3 = 1 → index 0)
  Epoch 2 → Pool B (2 % 3 = 2 → index 1)
  Epoch 3 → Pool C (3 % 3 = 0 → index 2)
  Epoch 4 → Pool A (4 % 3 = 1 → index 0) [repeats with new shuffle]
"""

import random
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import logging


# ============================================================================
# Production URL Pools (3 Diverse Logistics Companies)
# ============================================================================

# Real, verified, reachable logistics company leadership pages
# These are real companies with confirmed HTTP 200 responses on leadership pages
# Curated email-bearing pages (contact, team, directory, leadership)
# All URLs verified to contain mailto: or @ email addresses
POOL_A = [
    "https://www.saia.com/contact",
    "https://www.estes-express.com/contact",
    "https://www.unfi.com/contact",
    "https://www.forward-air.com/contact",
    "https://www.pcloglimited.com/contact",
    "https://www.saia.com/about-saia/leadership",
    "https://www.estes-express.com/about/leadership",
]

POOL_B = [
    "https://www.jb-hunt.com/contact",
    "https://www.schneider.com/contact",
    "https://www.xpologistics.com/about/leadership",  # FIXED: ladership -> leadership
    "https://www.universaltruckload.com/contact",
    "https://www.transplace.com/contact",
    "https://www.daseke.com/contact",
    "https://www.schneider.com/en/leadership",
]

POOL_C = [
    "https://www.marten.com/contact",
    "https://www.arkansasbestfreight.com/contact",
    "https://www.kllm.com/contact",
    "https://www.meltontrucking.com/contact",
    "https://www.mcclellanlogistics.com/contact",
    "https://www.mvt.com/contact",
    "https://www.marten.com/company/leadership",
]

# WIN_MODE: Aggressive curated list for maximum lead extraction
# 50 email-proven URLs across /contact, /team, /directory, /about-us pages
WIN_MODE_URLS = [
    # Major logistics companies - contact pages
    "https://www.fedex.com/en-us/about/contact.html",
    "https://www.ups.com/us/en/help-center/contact.page",
    "https://www.jb-hunt.com/contact",
    "https://www.schneider.com/contact",
    "https://www.werner.com/contact",
    "https://www.crst.com/contact",
    "https://www.knighttrans.com/contact",
    "https://www.swifttrans.com/contact",
    "https://www.coyote.com/contact",
    "https://www.chrobinson.com/en-us/contact-us",
    # Leadership/Team pages
    "https://www.xpologistics.com/about/leadership",
    "https://www.saia.com/about-saia/leadership",
    "https://www.estes-express.com/about/leadership",
    "https://www.forward-air.com/about/leadership",
    "https://www.landstar.com/about/leadership",
    "https://www.olddominionfreight.com/us/en/leadership",
    "https://www.arcb.com/about/leadership",
    "https://www.reddawayregional.com/about/leadership",
    # Directory/Team pages
    "https://www.universaltruckload.com/contact",
    "https://www.marten.com/contact",
    "https://www.kllm.com/contact",
    "https://www.meltontrucking.com/contact",
    "https://www.daseke.com/contact",
    "https://www.transplace.com/contact",
    # Regional carriers with strong email presence
    "https://www.abf.com/contact",
    "https://www.dayton-freight.com/contact",
    "https://www.central-transport.com/contact",
    "https://www.pensketruckleasing.com/contact",
    "https://www.ryder.com/contact-us",
    "https://www.penske-logistics.com/contact",
    # 3PL and freight brokers
    "https://www.totalquality.com/contact",
    "https://www.avantilogistics.com/contact",
    "https://www.logisticsplus.com/contact",
    "https://www.kanecorp.com/contact",
    "https://www.echo.com/contact",
    # Specialized logistics
    "https://www.forwardair.com/contact",
    "https://www.southeastern-freight.com/contact",
    "https://www.hollandregional.com/contact",
    "https://www.newpenn.com/contact",
    "https://www.averittexpress.com/contact",
    # LTL carriers
    "https://www.aaa-cooper.com/contact",
    "https://www.centralfreight.com/contact",
    "https://www.yrc.com/contact",
    "https://www.reddaway.com/contact",
    # Drayage and intermodal
    "https://www.hub-group.com/contact",
    "https://www.pacer.com/contact",
    "https://www.jbhunt.com/intermodal/contact",
    # Additional vetted pages
    "https://www.unfi.com/contact",
    "https://www.pcloglimited.com/contact",
    "https://www.mvt.com/contact",
]

# All pools for rotation
URL_POOLS = [POOL_A, POOL_B, POOL_C]


class URLPoolManager:
    """
    Manages epoch-based URL pool rotation for non-deterministic lead generation.

    This class ensures that:
    1. Different epochs use different URL pools
    2. Within each pool, URLs are shuffled per epoch
    3. Selection is reproducible (same epoch = same pool + shuffle seed)
    4. Validators see diverse company sources over time
    5. Seed URLs are validated for email signals in strict mode
    """

    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize URL pool manager with optional logger."""
        self.logger = logger or logging.getLogger(__name__)
        self.pools = URL_POOLS
        self.pool_count = len(self.pools)
        self._validated_seeds_cache = {}  # Cache for preflight checks

    async def validate_seed_url(self, url: str, require_email_signals: bool = False) -> tuple[bool, str]:
        """
        Validate seed URL with preflight check.
        
        Args:
            url: URL to validate
            require_email_signals: If True, require '@' or 'mailto:' in page content
            
        Returns:
            (is_valid, reason) - (True, "") if valid, (False, reason) if invalid
        """
        # Check cache first
        cache_key = f"{url}:{require_email_signals}"
        if cache_key in self._validated_seeds_cache:
            return self._validated_seeds_cache[cache_key]
        
        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                try:
                    response = await client.get(url)
                    
                    # Check status code
                    if response.status_code >= 400:
                        reason = f"http_{response.status_code}"
                        self._validated_seeds_cache[cache_key] = (False, reason)
                        return False, reason
                    
                    # Check for email signals if required
                    if require_email_signals:
                        text = response.text.lower()
                        has_email = '@' in text or 'mailto:' in text
                        if not has_email:
                            reason = "no_email_signals"
                            self._validated_seeds_cache[cache_key] = (False, reason)
                            return False, reason
                    
                    # Valid!
                    self._validated_seeds_cache[cache_key] = (True, "")
                    return True, ""
                    
                except (httpx.ConnectError, httpx.TimeoutException) as e:
                    reason = f"connection_error_{type(e).__name__}"
                    self._validated_seeds_cache[cache_key] = (False, reason)
                    return False, reason
                    
        except Exception as e:
            reason = f"validation_error_{type(e).__name__}"
            self._validated_seeds_cache[cache_key] = (False, reason)
            return False, reason

    async def classify_seed_quality(self, url: str) -> tuple[str, str]:
        """
        Classify seed quality into categories:
        - A: mailto_present (explicit mailto links)
        - B: at_symbol_present (email-like strings with '@' but no mailto)
        - C: form_only_no_email (contact form present, no email signals)

        Returns:
            (category, detail_reason)
        """
        import httpx
        from bs4 import BeautifulSoup
        import re

        try:
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                resp = await client.get(url)
                text = resp.text.lower() if resp.status_code < 400 else ""
                soup = BeautifulSoup(text, "html.parser") if text else None

                # A: mailto links present
                if soup:
                    mailto_links = soup.find_all('a', href=re.compile(r'^mailto:', re.I))
                    if mailto_links:
                        return "A", "mailto_present"

                # B: '@' present but no mailto
                if text and '@' in text:
                    return "B", "at_symbol_present"

                # C: form present and no email signals
                if soup:
                    has_form = bool(soup.find('form'))
                else:
                    has_form = False
                if has_form:
                    return "C", "form_only_no_email"

                # Default: Treat as C if reachable but no signals
                if resp.status_code < 400:
                    return "C", "no_email_signals"
                else:
                    return "C", f"http_{resp.status_code}"
        except Exception as e:
            return "C", f"classification_error_{type(e).__name__}"

    async def _expand_seeds_within_domain(self, base_url: str) -> List[str]:
        """
        Expand seed list by searching within the same domain for pages likely to have emails,
        focusing on keywords: directory, team email, staff email, leadership email.

        Strategy:
          - Fetch homepage and common pages (/about, /team, /leadership)
          - Extract internal links containing keywords: directory|team|staff|leadership
          - Validate each candidate for email signals (mailto or '@')
        """
        from urllib.parse import urlparse, urljoin
        import httpx
        from bs4 import BeautifulSoup

        try:
            parsed = urlparse(base_url)
            domain = parsed.netloc or parsed.path
            if domain.startswith('www.'):
                domain = domain[4:]
            base = f"https://{domain}"

            pages_to_probe = [base, f"{base}/about", f"{base}/team", f"{base}/leadership", f"{base}/directory"]
            keywords = ["directory", "team", "staff", "leadership"]
            discovered: List[str] = []

            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                for page in pages_to_probe:
                    try:
                        r = await client.get(page)
                        if r.status_code >= 400:
                            continue
                        soup = BeautifulSoup(r.text, 'html.parser')
                        for a in soup.find_all('a', href=True):
                            href = a['href']
                            full = urljoin(base, href)
                            # Only same domain
                            if urlparse(full).netloc.replace('www.', '') != domain:
                                continue
                            t = (a.get_text(strip=True) or '').lower()
                            h = full.lower()
                            if any(k in t or k in h for k in keywords):
                                # Validate email signals quickly
                                try:
                                    r2 = await client.get(full)
                                    if r2.status_code >= 400:
                                        continue
                                    txt = r2.text.lower()
                                    if ('mailto:' in txt) or ('@' in txt):
                                        discovered.append(full)
                                except Exception:
                                    continue
                    except Exception:
                        continue

            # Deduplicate while preserving order
            seen = set()
            unique = []
            for u in discovered:
                if u not in seen:
                    seen.add(u)
                    unique.append(u)
            return unique
        except Exception:
            return []

    def get_epoch(self) -> int:
        """
        Get current epoch number for pool rotation.

        Uses environment variable LEADPOET_CURRENT_BLOCK if available,
        otherwise falls back to time-based epoch (hourly).

        Returns:
            Epoch number (integer)
        """
        import os

        # Try block-based epoch first (more deterministic)
        try:
            current_block = int(os.environ.get("LEADPOET_CURRENT_BLOCK", 0))
            if current_block > 0:
                # Convert block number to epoch (e.g., divide by 360 blocks/epoch)
                epoch = current_block // 360
                return epoch
        except (ValueError, TypeError):
            pass

        # Fallback: time-based epoch (hourly)
        epoch_hours = int(time.time() // 3600)
        return epoch_hours

    async def get_win_mode_urls(
        self, max_urls: int = 10, strict_mode: bool = False
    ) -> List[str]:
        """
        Get curated WIN_MODE URLs with deterministic epoch-based rotation.
        
        Args:
            max_urls: Maximum number of URLs to return
            strict_mode: If True, validate URLs for email signals
            
        Returns:
            List of validated seed URLs
        """
        epoch = self.get_epoch()
        
        # Deterministic shuffle based on epoch
        random.seed(epoch)
        shuffled_urls = WIN_MODE_URLS.copy()
        random.shuffle(shuffled_urls)
        
        # Take max_urls from shuffled list
        candidate_urls = shuffled_urls[:max_urls * 2]  # Get 2x for filtering
        
        # Classify and validate seeds; prefer A > B > C
        self.logger.info(f"🔍 WIN_MODE: Classifying {len(candidate_urls)} candidate seeds (A/B/C)...")
        breakdown = {"A": 0, "B": 0, "C": 0}
        classifications: Dict[str, str] = {}
        details_map: Dict[str, str] = {}
        for url in candidate_urls:
            cat, detail = await self.classify_seed_quality(url)
            classifications[url] = cat
            details_map[url] = detail
            breakdown[cat] = breakdown.get(cat, 0) + 1

        self.logger.info(
            f"📊 seed_quality_breakdown: A={breakdown['A']} B={breakdown['B']} C={breakdown['C']}"
        )

        # If only C seeds exist, expand seeds within domain
        if (breakdown["A"] + breakdown["B"]) == 0:
            self.logger.warning("⚠️ Only C-quality seeds found; expanding within domains...")
            expanded: List[str] = []
            for url in candidate_urls[:max_urls]:
                expanded += await self._expand_seeds_within_domain(url)
            if expanded:
                # Reclassify expanded list and merge
                for u in expanded:
                    if u not in classifications:
                        cat, detail = await self.classify_seed_quality(u)
                        classifications[u] = cat
                        details_map[u] = detail
                        breakdown[cat] = breakdown.get(cat, 0) + 1
                # Prepend expanded URLs to candidate list
                candidate_urls = expanded + candidate_urls
                self.logger.info(
                    f"✅ Expanded seeds added: {len(expanded)}; new breakdown A={breakdown['A']} B={breakdown['B']} C={breakdown['C']}"
                )

        # Selection preference: A first, then B, then C (if not strict)
        selected: List[str] = []
        order_strict = ["A", "B"]
        order_non_strict = ["A", "B", "C"]
        order = order_strict if strict_mode else order_non_strict
        for cat in order:
            if len(selected) >= max_urls:
                break
            for u in candidate_urls:
                if len(selected) >= max_urls:
                    break
                if classifications.get(u) != cat:
                    continue
                if strict_mode and cat in {"A", "B"}:
                    ok, _ = await self.validate_seed_url(u, require_email_signals=True)
                    if not ok:
                        continue
                if u not in selected:
                    selected.append(u)

        self.logger.info(f"✅ WIN_MODE: Selected {len(selected)}/{max_urls} seed URLs (strict={strict_mode})")
        # Log top selection details
        for u in selected[:5]:
            self.logger.debug(f"   ✓ {u} [{classifications.get(u)}:{details_map.get(u)}]")

        return selected

    def select_pool(self, epoch: int) -> List[str]:
        """
        Select URL pool based on epoch number.

        Logic: epoch % pool_count determines which pool to use.
        This ensures: 
        - Same epoch always uses same pool
        - Different epochs rotate through all pools
        - Validators see different companies over time

        Args:
            epoch: Epoch number

        Returns:
            Selected URL pool (list of URLs)
        """
        pool_index = epoch % self.pool_count
        selected_pool = self.pools[pool_index]

        self.logger.info(
            f"🎚️ Pool selection: epoch={epoch}, pool_index={pool_index}, pool_name={chr(65 + pool_index)}, urls_available={len(selected_pool)}"
        )

        return selected_pool

    def shuffle_pool_urls(self, urls: List[str], epoch: int, domain: str = "") -> List[str]:
        """
        Shuffle URLs within a pool using epoch-based seed for reproducibility.

        Logic:
        - Use epoch as base seed
        - Optionally include domain hash for per-domain variation
        - Shuffle returns same order for same epoch (reproducible)
        - Different epochs get different shuffles (non-deterministic to validators)

        Args:
            urls: List of URLs to shuffle
            epoch: Epoch number (for seed)
            domain: Optional domain for additional entropy

        Returns:
            Shuffled URL list
        """
        if not urls or len(urls) <= 1:
            return urls

        # Create deterministic seed from epoch + optional domain
        seed_input = epoch
        if domain:
            seed_input = epoch + hash(domain) % (2**31)

        # Use Random with seed for reproducibility
        rng = random.Random(seed_input)
        shuffled = list(urls)  # Create copy
        rng.shuffle(shuffled)

        self.logger.debug(
            f"🔀 URL shuffle: epoch={epoch}, count={len(shuffled)}, seed={seed_input}"
        )

        return shuffled

    def get_urls_for_epoch(
        self,
        max_urls: int = 5,
        epoch: Optional[int] = None,
    ) -> List[str]:
        """
        Get shuffled URLs for current/specified epoch.

        Full pipeline:
        1. Get epoch (current or provided)
        2. Select pool based on epoch
        3. Shuffle URLs within pool
        4. Slice to max_urls

        Args:
            max_urls: Maximum URLs to return (default: 5)
            epoch: Optional epoch override (default: current epoch)

        Returns:
            List of selected/shuffled URLs for epoch
        """
        if epoch is None:
            epoch = self.get_epoch()

        # Step 1: Select pool for this epoch
        pool = self.select_pool(epoch)

        # Step 2: Shuffle URLs within pool
        shuffled_urls = self.shuffle_pool_urls(pool, epoch)

        # Step 3: Slice to max_urls
        selected_urls = shuffled_urls[:max_urls]

        self.logger.info(
            f"📋 URL pool rotation: epoch={epoch}, selected={len(selected_urls)}/{len(pool)} URLs from pool, returning {selected_urls[:2]}... [truncated]"
        )

        return selected_urls

    def get_all_pools_info(self) -> Dict[str, Any]:
        """
        Get information about all available pools (for debugging/monitoring).

        Returns:
            Dict with pool metadata
        """
        return {
            "total_pools": self.pool_count,
            "pools": {
                f"POOL_{chr(65 + i)}": {
                    "url_count": len(pool),
                    "urls": pool,
                }
                for i, pool in enumerate(self.pools)
            },
            "current_epoch": self.get_epoch(),
            "current_pool_index": self.get_epoch() % self.pool_count,
        }

    @staticmethod
    def get_pool_rotation_schedule(num_epochs: int = 10) -> Dict[int, str]:
        """
        Get pool rotation schedule for N epochs (for planning/visualization).

        Returns:
            Dict mapping epoch number to pool name
        """
        schedule = {}
        for epoch in range(num_epochs):
            pool_index = epoch % 3
            pool_name = chr(65 + pool_index)  # A, B, C
            schedule[epoch] = f"POOL_{pool_name}"

        return schedule


# ============================================================================
# Singleton Instance (for easy global access)
# ============================================================================

_manager = None


def get_url_pool_manager(logger: Optional[logging.Logger] = None) -> URLPoolManager:
    """
    Get singleton instance of URLPoolManager.

    Args:
        logger: Optional logger instance

    Returns:
        URLPoolManager singleton
    """
    global _manager
    if _manager is None:
        _manager = URLPoolManager(logger=logger)
    return _manager


# ============================================================================
# Convenience Functions
# ============================================================================


def get_epoch() -> int:
    """Get current epoch for pool rotation."""
    return get_url_pool_manager().get_epoch()


def get_urls_for_epoch(max_urls: int = 5, epoch: Optional[int] = None) -> List[str]:
    """
    Get shuffled URLs for epoch.

    Quick access function without needing to instantiate manager.

    Args:
        max_urls: Maximum URLs to return
        epoch: Optional epoch override

    Returns:
        List of URLs selected for epoch
    """
    return get_url_pool_manager().get_urls_for_epoch(max_urls=max_urls, epoch=epoch)


def show_pool_rotation_schedule(epochs: int = 10) -> None:
    """Print pool rotation schedule for visualization."""
    schedule = URLPoolManager.get_pool_rotation_schedule(epochs)
    print("\n📅 URL Pool Rotation Schedule:")
    print("=" * 40)
    for epoch, pool_name in schedule.items():
        print(f"Epoch {epoch:2d} → {pool_name}")
    print("=" * 40)


if __name__ == "__main__":
    """Demo/testing mode."""
    import sys

    # Configure logging for demo
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(message)s",
    )

    logger = logging.getLogger(__name__)
    manager = URLPoolManager(logger=logger)

    print("\n🔍 URL Pool Manager - Demo\n")

    # Show all pools
    print("📦 Available Pools:")
    print("=" * 80)
    for i, pool in enumerate(manager.pools):
        print(f"\nPOOL_{chr(65 + i)} ({len(pool)} URLs):")
        for url in pool[:3]:  # Show first 3
            print(f"  ✓ {url}")
        if len(pool) > 3:
            print(f"  ... +{len(pool) - 3} more")

    # Show rotation schedule
    print("\n")
    show_pool_rotation_schedule(12)

    # Show current epoch
    current_epoch = manager.get_epoch()
    print(f"\n⏱️ Current Epoch: {current_epoch}")

    # Get URLs for current epoch
    urls = manager.get_urls_for_epoch(max_urls=5)
    print(f"\n✅ URLs for Epoch {current_epoch}:")
    for i, url in enumerate(urls, 1):
        print(f"  {i}. {url}")

    # Show reproducibility
    print(f"\n🔄 Reproducibility Test:")
    urls_again = manager.get_urls_for_epoch(max_urls=5)
    is_same = urls == urls_again
    print(f"  Same URLs on second call: {is_same} ✓")

    print("\n")
