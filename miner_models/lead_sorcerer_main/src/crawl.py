"""
Crawl Tool for Lead Sorcerer

This tool fetches company websites, extracts company and contact information,
and validates ICP fit based on crawled data.

Purpose: Fetch site, extract company & contacts, re-validate ICP; emit one row per contact
(plus company-only if none).

Inputs: { "lead_records": [...], "icp_config": {...} }
Output: lead_records[] with company + 0..N contacts + icp.crawl_score

Authoritative specifications: docs/brd.md §273-320
"""

import asyncio
import hashlib
import re
import json
import os
import time
import glob as _glob
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .common import (
    AsyncSemaphorePool,
    ErrorCode,
    PermitManager,
    append_audit,
    append_status,
    build_error,
    canonicalize_linkedin,
    compute_content_hash,
    compute_next_revisit,
    generate_contact_id,
    get_role_priority,
    get_seniority_rank,
    load_costs_config,
    load_schema_checksum,
    normalize_domain,
    normalize_text,
    now_z,
    resolve_data_dir,
    round4,
    setup_logging,
    truncate_evidence_arrays,
    write_with_lock,
)


# ============================================================================
# Constants and Configuration
# ============================================================================

INTERNAL_VERSION = "1.0.0"
TOOL_NAME = "crawl"

# Verification mode for debugging extraction
VERIFY_MODE = os.environ.get("LEADPOET_VERIFY_MODE", "0") == "1"

# Firecrawl extraction schema - using v2 API format (COST OPTIMIZED - SINGLE SCRAPE OPERATION)
FIRECRAWL_EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "company": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Company name exactly as written (from title, logo, or header)"
                },
                "description": {
                    "type": "string",
                    "description": "Brief business description ONLY if explicitly stated (do NOT infer)"
                },
                "industry": {
                    "type": "string",
                    "description": "Industry exact wording if present (do NOT guess or infer)"
                },
                "sub_industry": {
                    "type": "string",
                    "description": "Specific sub-industry or niche ONLY if explicitly stated"
                },
                "hq_location": {
                    "type": "string",
                    "description": "Headquarters location ONLY if explicitly stated (city, state, country). Return null if not stated."
                },
                "founded_year": {
                    "type": "integer",
                    "description": "Year company was founded ONLY if explicitly mentioned. Return null if not stated."
                },
                "employee_count": {
                    "type": ["string", "integer", "null"],
                    "description": "Employee count ONLY if explicitly mentioned. Return exact number or range as written. Return null if not stated."
                },
                "ownership_type": {
                    "type": "string",
                    "description": "Private, public, nonprofit, etc. ONLY if explicitly stated"
                },
                "company_type": {
                    "type": "string",
                    "description": "LLC, Corp, Partnership, etc. ONLY if explicitly mentioned"
                },
                "specialties": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 3,
                    "description": "Company specialties or focus areas ONLY if explicitly stated"
                },
                "intent": {
                    "type": "object",
                    "properties": {
                        "business_intent_score": {
                            "type": "number",
                            "minimum": 0.0,
                            "maximum": 1.0,
                            "description": "Confidence score (0-1) that company matches ICP intent",
                        },
                        "intent_signals": {
                            "type": "array",
                            "items": {"type": "string"},
                            "maxItems": 5,
                            "description": "Specific evidence found indicating intent",
                        },
                        "intent_category": {
                            "type": "string",
                            "description": "Primary intent category: high, medium, or low",
                        },
                    },
                },
            },
        },
        "team_members": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Full name EXACTLY as written on page (do NOT normalize, capitalize, or modify)"
                    },
                    "role": {
                        "type": "string",
                        "description": "Job title/role EXACTLY as written on page (do NOT infer seniority or normalize)"
                    },
                    "email": {
                        "type": "string",
                        "description": "Email address ONLY if explicitly written with @ symbol visible, otherwise null"
                    },
                    "linkedin": {
                        "type": "string",
                        "description": "LinkedIn URL ONLY if complete URL explicitly written, otherwise null"
                    },
                    "decision_maker": {
                        "type": "boolean",
                        "description": "Whether this person is a decision maker (only if explicitly stated)",
                    },
                    "source_text_snippet": {
                        "type": "string",
                        "description": "Exact text snippet from page showing where name and title appear"
                    },
                    "source_excerpt": {
                        "type": "string",
                        "description": "Full person section text containing name, role, and any contact info found"
                    },
                    "source_url": {
                        "type": "string",
                        "description": "URL where this person was found"
                    },
                },
                "required": ["name", "role"],
            },
            "maxItems": 5,
            "description": "Key executive staff members and their contact information (ONLY if explicitly listed)",
        },
        "no_team_content": {
            "type": "boolean",
            "description": "Set to true if this page does NOT contain team/leadership/executive content. Otherwise false or null."
        },
    },
}

# Firecrawl extraction prompt - STRICT ICP ENFORCEMENT for logistics/supply chain leadership
FIRECRAWL_EXTRACT_PROMPT = (
    "Extract essential business information from this LEADERSHIP/EXECUTIVE/TEAM page ONLY.\n"
    "This page must be a leadership team page, executive page, or management team page.\n\n"
    "CRITICAL EXTRACTION RULES:\n"
    "- Extract ONLY information that is EXPLICITLY stated on the page\n"
    "- Use null/empty for any information not found\n"
    "- Do NOT invent, guess, or infer any data\n"
    "- Do NOT extract from contact pages, sales pages, or generic pages\n"
    "- ONLY extract from leadership/executive/team pages\n\n"
    "COMPANY INFORMATION (STRICT EXTRACTION):\n"
    "From the provided content, extract company information.\n\n"
    "Rules:\n"
    "- Use only information EXPLICITLY stated in the text\n"
    "- If employee count or location is not stated, return null\n"
    "- Do NOT guess company size or industry\n"
    "- Do NOT infer or assume any information\n\n"
    "Extract:\n"
    "- company_name: Company name exactly as written (from title, logo, or header)\n"
    "- industry: Exact wording if present (do NOT infer or guess)\n"
    "- headquarters_location: Only if explicitly stated (city, state, country)\n"
    "- employee_count: Only if explicitly mentioned (return exact number or range as written)\n"
    "- sub_industry: Specific niche if explicitly stated (e.g., 'third-party logistics', 'freight forwarding')\n"
    "- year_founded: Only if explicitly mentioned\n"
    "- company_structure: Only if explicitly mentioned (LLC, Corp, etc.)\n"
    "- description: Brief description of what they do (only if explicitly stated)\n"
    "- specialties: Top 1-3 specialties or services (only if explicitly stated)\n\n"
    "CRITICAL: Do NOT:\n"
    "- Guess company size based on description\n"
    "- Infer industry from company name or description\n"
    "- Assume location from domain or other clues\n"
    "- Use external knowledge to fill gaps\n"
    "- Return estimated or inferred values\n\n"
    "EXECUTIVE CONTACT EXTRACTION:\n"
    "Extract executive contacts from the following page content.\n\n"
    "Rules:\n"
    "- Only include individuals explicitly listed on the page.\n"
    "- Only include senior leadership (CEO, COO, President, VP Operations, Director).\n"
    "- Use exact text as written.\n"
    "- Email must be explicitly present or null.\n"
    "- LinkedIn must be explicitly present or null.\n"
    "- If no valid executives exist, return an empty list.\n\n"
    "❌ No guessing\n"
    "❌ No \"sales@company.com\"\n"
    "❌ No inferred CEO emails\n\n"
    "IMPORTANT: Extract only what you can clearly see on the LEADERSHIP/EXECUTIVE page. "
    "If information is not available, leave it as null. NEVER invent data."
)


# ============================================================================
# Main Tool Class
# ============================================================================


class CrawlTool:
    """Crawl tool for extracting company and contact information from websites."""

    def __init__(self, data_dir: Optional[str] = None):
        self.data_dir = data_dir or "./data"
        # Setup logging (child tools inherit shared run log via env)
        self.logger = setup_logging(TOOL_NAME, data_dir=self.data_dir)
        self.schema_version = load_schema_checksum()
        self.costs_config = load_costs_config()

        # Validate required providers
        required_providers = ["firecrawl"]
        for provider in required_providers:
            if provider not in self.costs_config:
                raise KeyError(
                    f"Missing required provider in costs configuration: {provider}"
                )

        # Initialize Firecrawl client
        self.firecrawl_key = os.environ.get("FIRECRAWL_KEY")
        if not self.firecrawl_key:
            raise ValueError("FIRECRAWL_KEY environment variable is required")

        from firecrawl import Firecrawl

        self.firecrawl_client = Firecrawl(api_key=self.firecrawl_key)
        # Global permit manager for concurrency control
        self.permit_manager = PermitManager(
            max_permits=3
        )  # Default, will be overridden
        self.async_semaphore_pool = AsyncSemaphorePool(self.permit_manager)

    def generate_dynamic_intent_prompt(self, icp_config):
        """Generate intent prompt based on ICP configuration"""

        intent_config = icp_config.get("intent_config", {})

        if not intent_config:
            return ""  # No intent analysis if not configured

        purpose = intent_config.get("purpose", "business opportunity")
        target_action = intent_config.get("target_action", "take action")

        # Enhanced prompt with more specific guidance
        prompt = f"""
INTENT ANALYSIS FOR {purpose.upper().replace("_", " ")}:

Your goal is to determine if this company has INTENT to {target_action.replace("_", " ")}.

ANALYSIS METHODOLOGY:
1. SCAN ALL AVAILABLE PAGES for intent signals
2. LOOK FOR SPECIFIC LANGUAGE that indicates intent
3. IDENTIFY TIMELINE indicators (when they might act)
4. DETECT DECISION MAKER statements about future plans
5. ANALYZE OWNERSHIP and business structure changes

INTENT SIGNALS TO LOOK FOR:

HIGH INTENT (Strong evidence they want to {target_action.replace("_", " ")}):
{chr(10).join(f"- {signal}" for signal in intent_config.get("intent_signals", {}).get("high_intent", []))}

MEDIUM INTENT (Some evidence they might be open to {target_action.replace("_", " ")}):
{chr(10).join(f"- {signal}" for signal in intent_config.get("intent_signals", {}).get("medium_intent", []))}

LOW INTENT (Evidence they are NOT interested in {target_action.replace("_", " ")}):
{chr(10).join(f"- {signal}" for signal in intent_config.get("intent_signals", {}).get("low_intent", []))}

LOOK IN THESE SOURCES (PRIORITIZE IN ORDER):
{chr(10).join(f"- {signal}" for signal in intent_config.get("intent_sources", []))}

SPECIFIC ANALYSIS INSTRUCTIONS:
- READ ABOUT/LEADERSHIP pages for owner statements about future plans
- CHECK CAREERS pages for leadership changes or growth indicators
- LOOK for age-related language (e.g., "founded in 1985", "30+ years")
- IDENTIFY succession planning language (e.g., "next generation", "transition")
- DETECT growth vs. exit language (e.g., "expanding" vs. "considering options")
- ANALYZE ownership structure changes or mentions

SCORING APPROACH:
- Start with base score of {intent_config.get("scoring_rules", {}).get("base_score", 0.5)}
- Add {intent_config.get("scoring_rules", {}).get("high_intent_weight", 0.8)} for each HIGH INTENT signal found
- Add {intent_config.get("scoring_rules", {}).get("medium_intent_weight", 0.4)} for each MEDIUM INTENT signal found
- Subtract {intent_config.get("scoring_rules", {}).get("low_intent_weight", 0.3)} for each LOW INTENT signal found
- Cap final score between 0.0 and 1.0

REQUIRED OUTPUT:
- business_intent_score: Calculated score (0.0-1.0)
- intent_signals: List of specific evidence found (quotes preferred)
- intent_category: "high", "medium", or "low" based on signals
- timeline_indicator: When they might act (e.g., "within 2 years", "retirement age")
- decision_maker_intent: Specific statements from key people

IMPORTANT: If no clear intent signals are found, set business_intent_score to {intent_config.get("scoring_rules", {}).get("base_score", 0.5)} and explain why in intent_signals.
"""
        return prompt

    async def _discover_leadership_page(self, domain: str) -> Optional[str]:
        """
        Discover actual leadership page by crawling homepage and detecting content signals.
        
        STRICT FILTERING: Only returns URLs with leadership/team/executive keywords AND
        signals >= 6 AND does NOT contain load-board/careers/blog/news/dashboard/etc.
        
        This replaces hardcoded path assumptions (/about/leadership) with intelligent discovery:
        1. Crawl homepage
        2. Extract internal links
        3. Filter links with leadership/team/executive keywords (STRICT ALLOWLIST)
        4. REJECT links containing load-board/careers/blog/news/press/sustainability (DENYLIST)
        5. Test top candidates for leadership content signals (require >= 6)
        6. Return first valid leadership page URL
        
        Args:
            domain: Domain to discover leadership page for
            
        Returns:
            Valid leadership page URL or None if not found
        """
        try:
            import httpx
            from bs4 import BeautifulSoup
            from urllib.parse import urljoin, urlparse
            
            homepage_url = f"https://{domain}"
            self.logger.debug(f"🔍 Discovering leadership page for {domain}")
            
            # Step 1: Fetch homepage with timeout
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
                try:
                    response = await client.get(homepage_url)
                    if response.status_code != 200:
                        self.logger.debug(f"Homepage returned {response.status_code}, skipping discovery")
                        return None
                    
                    html = response.text
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Step 2: Extract all internal links
                    all_links = []
                    for link in soup.find_all('a', href=True):
                        href = link['href']
                        full_url = urljoin(homepage_url, href)
                        parsed = urlparse(full_url)
                        
                        # Only keep links from same domain
                        if parsed.netloc.replace('www.', '') == domain.replace('www.', ''):
                            all_links.append((full_url, link.get_text(strip=True).lower()))
                    
                    # Step 3: STRICT ALLOWLIST - leadership/team/executive keywords only
                    leadership_allowlist = [
                        'leadership', 'team', 'executive', 'management', 'about us',
                        'who we are', 'our team', 'meet the team', 'management team',
                        'executive team', 'board', 'directors', 'officers',
                        'leadership team', 'exec', 'senior team', 'company leadership'
                    ]
                    
                    # DENYLIST - explicitly reject these content types
                    denylist = [
                        'load-board', 'loads', 'posting', 'job', 'career', 'apply',
                        'hiring', 'careers', 'news', 'press', 'blog', 'article',
                        'press-release', 'sustainability', 'dashboard', 'tracking',
                        'rates', 'pricing', 'estimate', 'quote', 'shipping',
                        'testimonial', 'case-study', 'download', 'resource'
                    ]
                    
                    candidates = []
                    for url, text in all_links:
                        url_lower = url.lower()
                        
                        # Check DENYLIST first - immediately reject if any match
                        denied = False
                        for deny_keyword in denylist:
                            if deny_keyword in url_lower or deny_keyword in text:
                                denied = True
                                self.logger.debug(f"⛔ Rejected {url}: contains denylist keyword '{deny_keyword}'")
                                break
                        
                        if denied:
                            continue
                        
                        # Check ALLOWLIST - only accept if has leadership keyword
                        score = 0
                        matching_keywords = []
                        for keyword in leadership_allowlist:
                            if keyword in url_lower:
                                score += 3
                                matching_keywords.append(keyword)
                            if keyword in text:
                                score += 1
                                matching_keywords.append(keyword)
                        
                        if score > 0:
                            self.logger.debug(f"✓ Candidate {url}: score={score}, keywords={set(matching_keywords)}")
                            candidates.append((url, score, matching_keywords))
                    
                    # Sort by score, test top 3
                    candidates.sort(key=lambda x: x[1], reverse=True)
                    
                    # Step 4: Test top candidates for leadership content signals (REQUIRE >= 6)
                    leadership_content_signals = [
                        'ceo', 'president', 'chief executive', 'chief operating',
                        'vice president', 'vp', 'director', 'executive', 'founder',
                        'managing director', 'general manager', 'vice president',
                        'c-level', 'c-suite', 'executive officer', 'chief officer'
                    ]
                    
                    MIN_SIGNALS_REQUIRED = 6  # STRICT: require at least 6 signals
                    
                    for candidate_url, score, keywords in candidates[:3]:
                        try:
                            test_response = await client.get(candidate_url, timeout=8.0)
                            if test_response.status_code == 200:
                                page_text = test_response.text.lower()
                                # Check if page has leadership content signals
                                signal_count = sum(1 for signal in leadership_content_signals if signal in page_text)
                                
                                if signal_count >= MIN_SIGNALS_REQUIRED:
                                    self.logger.info(f"✅ Discovered leadership page: {candidate_url} (signals: {signal_count}, keywords: {keywords})")
                                    return candidate_url
                                else:
                                    self.logger.debug(f"⚠️ {candidate_url}: insufficient signals ({signal_count} < {MIN_SIGNALS_REQUIRED})")
                        except:
                            continue
                    
                    self.logger.debug(f"No valid leadership page found for {domain} (STRICT: signals >= {MIN_SIGNALS_REQUIRED})")
                    return None
                    
                except httpx.RequestError as e:
                    self.logger.debug(f"Failed to fetch homepage for {domain}: {e}")
                    return None
                    
        except Exception as e:
            self.logger.debug(f"Leadership page discovery failed for {domain}: {e}")
            return None

    def _people_presence_precheck(self, url: str, strict_mode: bool = True) -> tuple:
        """
        PEOPLE PRESENCE PRECHECK: Quick fetch to check if URL likely contains team member data.
        Avoids expensive Firecrawl scrapes on pages that won't yield team members.
        
        Args:
            url: URL to check
            strict_mode: If True, skip URL if team cues are absent
            
        Returns:
            (should_scrape: bool, reason: str)
        """
        try:
            import httpx
            import re
            
            # Quick fetch with short timeout
            with httpx.Client(timeout=8.0, follow_redirects=True) as client:
                resp = client.get(url)
                if resp.status_code >= 400:
                    return False, f"URL_NOT_ACCESSIBLE_{resp.status_code}"
                
                text = resp.text[:15000].lower()
                
                # Check for team cues
                team_cues = ["leadership", "executive", "management", "team", "staff", "our team", "meet", "director", "president", "ceo", "founder"]
                team_cue_count = sum(1 for cue in team_cues if cue in text)
                
                # Check for name-like patterns (FirstName LastName)
                name_pattern = r"\b[A-Z][a-z]+ [A-Z][a-z]+\b"
                name_matches = len(re.findall(name_pattern, resp.text[:15000]))
                
                # Check for email indicators
                has_email = "@" in text or "mailto:" in text
                
                # Decision logic
                team_confidence = 0
                if team_cue_count >= 3:
                    team_confidence += 40
                elif team_cue_count >= 1:
                    team_confidence += 20
                
                if name_matches >= 3:
                    team_confidence += 30
                elif name_matches >= 1:
                    team_confidence += 15
                
                if has_email:
                    team_confidence += 30
                
                # Decide to scrape
                if strict_mode:
                    should_scrape = team_confidence >= 30
                    reason = "INSUFFICIENT_TEAM_SIGNALS" if not should_scrape else "TEAM_SIGNALS_DETECTED"
                else:
                    should_scrape = team_confidence >= 10 or (name_matches > 0 or has_email)
                    reason = "TEAM_SIGNALS_DETECTED"
                
                self.logger.info(f"📋 Precheck {url}: confidence={team_confidence} (cues={team_cue_count}, names={name_matches}, email={has_email}) → {'SCRAPE' if should_scrape else 'SKIP'}")
                return should_scrape, reason
                
        except Exception as e:
            self.logger.debug(f"⚠️ Precheck failed for {url}: {e}")
            return True, "PRECHECK_FAILED_DEFAULT_SCRAPE"

    def _check_url_for_email_indicators(self, url: str) -> bool:
        """
        Cheap pre-check: Do a HEAD request to a URL and look for @ or mailto in response text.
        This saves expensive Firecrawl API calls by filtering URLs unlikely to contain emails.
        
        Args:
            url: URL to check
            
        Returns:
            True if @ or mailto likely present, False if absent
        """
        try:
            import httpx
            # Use HEAD request first (cheaper than GET)
            with httpx.Client(timeout=5.0) as client:
                resp = client.head(url, follow_redirects=True)
                if resp.status_code >= 400:
                    # URL not accessible, skip it
                    self.logger.debug(f"URL not accessible (status {resp.status_code}): {url}")
                    return False
            
            # If HEAD succeeded, do a GET with small timeout to check content
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url, follow_redirects=True)
                if resp.status_code >= 400:
                    self.logger.debug(f"URL not accessible (status {resp.status_code}): {url}")
                    return False
                
                text = resp.text[:10000]  # Only check first 10KB to save bandwidth
                # Check for email indicators (@ or mailto:)
                has_email = "@" in text or "mailto:" in text.lower()
                
                if has_email:
                    self.logger.info(f"✅ Pre-check found email indicator in {url}")
                else:
                    self.logger.info(f"⚠️ Pre-check found no email indicator in {url}")
                
                return has_email
        except Exception as e:
            # If pre-check fails, assume URL is worth trying (don't deprioritize)
            self.logger.debug(f"Pre-check failed for {url}: {e}")
            return True

    def _build_extraction_urls(
        self, domain: str, icp_config: Dict[str, Any]
    ) -> List[str]:
        """
        Build optimized list of URLs for extraction to minimize API costs.
        Enhanced to automatically discover About/Team/Contact pages when using seed URLs.

        Args:
            domain: Domain to extract from
            icp_config: ICP configuration

        Returns:
            List of URLs to extract from (prioritized for cost optimization)
        """
        urls_to_extract = []

        # Check if we have specific URLs to crawl (highest priority)
        specific_urls = icp_config.get("specific_urls", [])
        database_config = icp_config.get("database_config", {})
        site_type = icp_config.get("site_type")

        if specific_urls:
            # Mode 1: Extract from provided specific URLs + auto-discover key pages
            # Filter specific URLs to only include those matching the current domain
            domain_specific_urls = []
            for url in specific_urls:
                from urllib.parse import urlparse
                parsed_url = urlparse(url)
                url_domain = parsed_url.netloc.lower().replace("www.", "")
                domain_clean = domain.lower().replace("www.", "")
                if url_domain == domain_clean:
                    domain_specific_urls.append(url)

            if domain_specific_urls:
                urls_to_extract.extend(domain_specific_urls)
                self.logger.info(
                    f"🔗 Added {len(domain_specific_urls)} domain-specific seed URLs to extraction list for {domain}"
                )
                
                # IMPORTANT: Check if seed URLs are contact pages or have email signals
                # If so, KEEP THEM AS HIGHEST PRIORITY and do NOT replace with discovered leadership pages
                seed_urls_have_email_priority = False
                for url in domain_specific_urls:
                    url_lower = url.lower()
                    # Check for contact pages or email indicators in URL
                    if '/contact' in url_lower or '/email' in url_lower or '/support' in url_lower:
                        seed_urls_have_email_priority = True
                        self.logger.info(f"🔗 Seed URL {url} identified as CONTACT PAGE - will maintain priority")
                        break
                
                if not seed_urls_have_email_priority:
                    self.logger.info("🔗 Firecrawl-only mode: Using seed URLs + auto-discovered pages")
                    
                    # Auto-discover LEADERSHIP/EXECUTIVE pages ONLY (ICP enforcement)
                    # Only add if not already in the list
                    base_url = f"https://{domain}"
                    # Prioritize leadership/executive pages (allowed page types from ICP config)
                    allowed_page_types = icp_config.get("allowed_page_types", [
                        "leadership", "executive", "management", "team",
                        "about/team", "about/leadership", "about/executives",
                        "company/leadership", "company/team"
                    ])
                    key_pages = []
                    for page_type in allowed_page_types:
                        # Handle both simple paths and nested paths
                        if "/" in page_type:
                            key_pages.append(f"{base_url}/{page_type}")
                        else:
                            key_pages.append(f"{base_url}/{page_type}")
                    
                    # Also try common leadership page patterns
                    leadership_patterns = [
                        f"{base_url}/leadership",
                        f"{base_url}/executive-team",
                        f"{base_url}/management-team",
                        f"{base_url}/our-team",
                        f"{base_url}/about/team",
                        f"{base_url}/about/leadership",
                        f"{base_url}/company/leadership",
                        f"{base_url}/company/team"
                    ]
                    for pattern in leadership_patterns:
                        if pattern not in key_pages:
                            key_pages.append(pattern)
                    
                    for page_url in key_pages:
                        if page_url not in urls_to_extract:
                            urls_to_extract.append(page_url)
                    
                    self.logger.info(f"🔗 Auto-discovered {len(key_pages)} key pages for {domain}")
                else:
                    self.logger.info(f"🔗 SEED URL HAS EMAIL SIGNALS - not adding discovered pages, maintaining seed priority")
            else:
                # Fallback to domain-based URLs if no specific URLs match this domain
                # NOTE: Removed /contact, /sales, /careers pages as they are explicitly rejected by ICP validator
                priority_pages = [
                    f"https://{domain}",  # Homepage (most comprehensive)
                    f"https://{domain}/about",  # About page (company info)
                    f"https://{domain}/team",  # Team page (contacts)
                    f"https://{domain}/about/team",  # About/Team page
                    f"https://{domain}/company",  # Company page
                    f"https://{domain}/leadership",  # Leadership page (ICP APPROVED)
                    f"https://{domain}/management",  # Management page (ICP APPROVED)
                ]
                urls_to_extract.extend(priority_pages)
                self.logger.info(f"🔗 No specific URLs match {domain}, using domain-based URLs")

        elif (
            site_type == "information_database"
            and database_config.get("discovery_mode") == "domain_crawl"
        ):
            # Mode 2: Discover URLs from the whole domain (new functionality)
            self.logger.info(
                "🔍 Database mode: No specific URLs provided - discovering from domain"
            )

            # Get discovery configuration
            max_pages = database_config.get("max_discovery_pages", 50)
            url_patterns = database_config.get("url_patterns", [])
            exclude_patterns = database_config.get("exclude_patterns", [])

            # Discover URLs from the domain
            discovered_urls = self._discover_database_urls(
                domain, max_pages, url_patterns, exclude_patterns, icp_config
            )
            urls_to_extract.extend(discovered_urls)

            self.logger.info(
                f"🔍 Discovered {len(discovered_urls)} URLs from domain crawling"
            )

        else:
            # Mode 3: Standard single company mode
            # Prioritize most important pages for cost optimization
            # NOTE: Removed /contact page as it is explicitly rejected by ICP validator
            # VERIFY_MODE expands to 12 URLs for comprehensive debugging
            if VERIFY_MODE:
                priority_pages = [
                    f"https://{domain}",  # Homepage
                    f"https://{domain}/about",  # About page
                    f"https://{domain}/team",  # Team page
                    f"https://{domain}/leadership",  # Leadership page
                    f"https://{domain}/executive-team",  # Executive team
                    f"https://{domain}/management-team",  # Management team
                    f"https://{domain}/our-team",  # Our team
                    f"https://{domain}/people",  # People page
                    f"https://{domain}/about/leadership",  # About/Leadership
                    f"https://{domain}/company/leadership",  # Company/Leadership
                    f"https://{domain}/about-us/leadership",  # About-us/Leadership
                    f"https://{domain}/about-us/team",  # About-us/Team
                ]
            else:
                priority_pages = [
                    f"https://{domain}",  # Homepage (most comprehensive)
                    f"https://{domain}/about",  # About page (company info)
                    f"https://{domain}/team",  # Team page (contacts)
                    f"https://{domain}/leadership",  # Leadership page (ICP APPROVED)
                ]
            urls_to_extract.extend(priority_pages)
            self.logger.info("🔗 Added priority domain pages for comprehensive data")

        # Remove duplicates while preserving order (specific URLs first, then domain pages)
        seen = set()
        unique_urls = []
        for url in urls_to_extract:
            if url not in seen:
                seen.add(url)
                unique_urls.append(url)

        # IMPROVED URL SCORING: Prioritize team/leadership pages, penalize bad content types
        # Positive: leadership, team, management, executive, directory, people, staff
        # Negative: sustainability, dashboard, news, blog, careers, press, contact-us
        positive_keywords = ["leadership", "team", "management", "executive", "directory", "people", "staff", "about/team", "our-team"]
        negative_keywords = ["sustainability", "dashboard", "news", "blog", "careers", "press", "contact-us", "contact/", "sales", "job"]
        
        scored_urls = []
        for url in unique_urls:
            url_lower = url.lower()
            from urllib.parse import urlparse
            parsed = urlparse(url_lower)
            path = parsed.path.strip("/")
            fragment = parsed.fragment.strip("/") if parsed.fragment else ""
            
            score = 50
            
            # Fragment-only pages penalized
            if fragment and not path:
                score -= 30
                self.logger.debug(f"⚠️ Fragment-only URL penalized: {url}")
            
            # Positive signals: +20 each
            for keyword in positive_keywords:
                if keyword in url_lower:
                    score += 20
            
            # Negative signals: -25 each
            for keyword in negative_keywords:
                if keyword in url_lower:
                    score -= 25
                    self.logger.debug(f"❌ URL penalized for '{keyword}': {url}")
            
            # Homepage gets moderate boost
            if (url_lower.endswith("/") and path == "") or path == domain.replace("www.", ""):
                score += 10
            
            scored_urls.append((url, max(0, score)))
        
        # Sort by score (descending)
        scored_urls.sort(key=lambda x: x[1], reverse=True)
        unique_urls = [url for url, score in scored_urls]
        
        # Log top scores
        top_scores = scored_urls[:3]
        score_str = ", ".join([f"{url.split('/')[-1] or 'home'}({s})" for url, s in top_scores])
        self.logger.info(f"🎯 URL scoring: {score_str}")

        # Prioritize first 3 URLs to avoid over-scraping (12 in VERIFY_MODE)
        max_urls = 12 if VERIFY_MODE else 3
        if len(unique_urls) > max_urls:
            self.logger.info(
                f"🌐 Truncating extraction URLs for {domain} to top {max_urls} (was {len(unique_urls)}) [verify_mode={VERIFY_MODE}]"
            )
            unique_urls = unique_urls[:max_urls]
        else:
            self.logger.info(
                f"🌐 Using {len(unique_urls)} extraction URLs for {domain} [verify_mode={VERIFY_MODE}]"
            )

        self.logger.info(f"🌐 Final extraction URLs for {domain}: {unique_urls}")
        return unique_urls


    def _generate_cache_key(self, domain: str, icp_config: Dict[str, Any]) -> str:
        """
        Generate cache key based on domain and domain-specific URLs.

        Args:
            domain: Normalized domain
            icp_config: ICP configuration containing specific URLs

        Returns:
            Cache key string
        """
        # Check if we have specific URLs to crawl
        specific_urls = icp_config.get("specific_urls", [])

        if specific_urls:
            # Filter specific URLs to only include those matching the current domain
            domain_specific_urls = []
            for url in specific_urls:
                from urllib.parse import urlparse
                parsed_url = urlparse(url)
                url_domain = parsed_url.netloc.lower()
                if url_domain == domain.lower() or url_domain == f"www.{domain.lower()}":
                    domain_specific_urls.append(url)

            if domain_specific_urls:
                # This prevents different URL combinations from using the same cache
                from urllib.parse import urlparse

                # Sort URLs for consistent hashing
                sorted_urls = sorted(domain_specific_urls)

                # Create a combined string of all URL paths
                url_paths = []
                for url in sorted_urls:
                    parsed_url = urlparse(url)
                    url_path = parsed_url.path.strip("/")
                    url_paths.append(url_path)

                # Combine all paths and create hash
                combined_paths = "|".join(url_paths)
                path_hash = hashlib.md5(combined_paths.encode()).hexdigest()[:8]

                return f"{domain}_{path_hash}"
            else:
                # No specific URLs match this domain, use domain-only cache key
                return domain
        else:
            # For domain-only crawls, use just the domain
            return domain

    def _detect_site_type(self, icp_config: Dict[str, Any]) -> str:
        """
        Detect if this is an information database site where each URL contains different company data.

        Args:
            icp_config: ICP configuration

        Returns:
            Site type: 'information_database' or 'single_company'
        """
        # Explicit flag overrides everything (maintains backward compatibility)
        site_type = icp_config.get("site_type")
        if site_type == "information_database":
            self.logger.info(
                "🏢 Site type: Information Database (explicit configuration)"
            )
            return "information_database"

        # Implicit detection based on URL patterns (optional enhancement)
        specific_urls = icp_config.get("specific_urls", [])

        # If only one or no specific URLs, definitely single company
        if len(specific_urls) <= 1:
            self.logger.info("🏢 Site type: Single Company (single/no URL)")
            return "single_company"

        # Multiple URLs - check for database patterns
        if self._has_database_url_patterns(specific_urls):
            self.logger.info(
                "🏢 Site type: Information Database (auto-detected from URL patterns)"
            )
            return "information_database"

        # Default to single company mode (existing behavior)
        self.logger.info("🏢 Site type: Single Company (default)")
        return "single_company"

    def _validate_industry_match(
        self, record: Dict[str, Any], icp_config: Dict[str, Any]
    ) -> bool:
        """
        Validate if company matches ICP industry criteria.

        Args:
            record: Lead record with company data
            icp_config: ICP configuration with validation criteria

        Returns:
            bool: True if company matches industry criteria, False otherwise
        """
        validation_config = icp_config.get("validation_config", {})
        industry_keywords = validation_config.get("industry_keywords", ["logistics", "freight", "3pl", "supply chain"])
        company_name_keywords = validation_config.get("company_name_keywords", ["logistics", "transport", "warehouse"])

        # If no validation criteria specified, pass through (backward compatibility)
        if not industry_keywords and not company_name_keywords:
            return True

        company = record.get("company", {})
        industry = (company.get("industry") or "").lower()
        name = (company.get("name") or "").lower()

        # Check industry keywords
        industry_match = any(
            keyword.lower() in industry for keyword in industry_keywords
        )

        # Check company name keywords
        name_match = any(keyword.lower() in name for keyword in company_name_keywords)

        # Log validation results for debugging
        if industry_match or name_match:
            self.logger.info(
                f"✅ Industry validation passed for {name}: industry_match={industry_match}, name_match={name_match}"
            )
        else:
            self.logger.info(
                f"⚠️ Industry validation uncertain for {name}: no keyword matches found"
            )

        return industry_match or name_match

    def _find_last_good_artifact(self, domain: str, data_dir: str) -> Dict[str, Any]:
        """
        Find the most recent artifact for a domain that contains valid extracted data.

        Args:
            domain: Normalized domain to search for
            data_dir: Path to data directory containing artifacts

        Returns:
            Dict with extracted_data and age_days, or None if not found
        """
        artifact_dir = f"{data_dir}/crawl_artifacts"
        if not os.path.exists(artifact_dir):
            return None

        try:
            # Find all artifact files matching this domain
            pattern = f"{artifact_dir}/{domain}_*.json"
            artifact_files = _glob.glob(pattern)

            if not artifact_files:
                return None

            # Sort by modification time (newest first)
            artifact_files.sort(key=lambda f: os.path.getmtime(f), reverse=True)

            # Check artifacts in reverse time order
            for artifact_path in artifact_files:
                try:
                    with open(artifact_path, "r") as f:
                        artifact = json.load(f)

                    extracted_data = artifact.get("extracted_data", {})

                    # Validate that artifact has meaningful data
                    if extracted_data and (len(extracted_data.get("team_members", [])) > 0 or 
                                         extracted_data.get("company", {}).get("name")):
                        # Calculate age
                        crawled_at = artifact.get("crawled_at")
                        if crawled_at:
                            try:
                                crawled_dt = datetime.fromisoformat(
                                    crawled_at.replace("Z", "+00:00")
                                )
                                if crawled_dt.tzinfo is None:
                                    crawled_dt = crawled_dt.replace(tzinfo=timezone.utc)
                                age_days = (datetime.now(timezone.utc) - crawled_dt).days
                                self.logger.debug(
                                    f"Found last-good-artifact for {domain}: age={age_days}d, team_members={len(extracted_data.get('team_members', []))}"
                                )
                                return {
                                    "extracted_data": extracted_data,
                                    "age_days": age_days,
                                    "artifact_path": artifact_path,
                                }
                            except ValueError:
                                continue
                except (json.JSONDecodeError, Exception) as e:
                    self.logger.debug(f"Failed to read artifact {artifact_path}: {e}")
                    continue

            return None
        except Exception as e:
            self.logger.warning(f"Error searching for last-good-artifact for {domain}: {e}")
            return None

    def _extract_evidence_text(self, extracted_data: Dict[str, Any], icp_config: Dict[str, Any]) -> str:
        """
        Extract evidence text from extracted data to satisfy validator requirements (≥50 chars).

        Args:
            extracted_data: Data extracted from crawl
            icp_config: ICP configuration with evidence hints

        Returns:
            Evidence text string, or empty if none available
        """
        if not extracted_data:
            return ""

        evidence_parts = []
        min_length = icp_config.get("validation_config", {}).get("min_evidence_length", 50)
        hints = icp_config.get("validation_config", {}).get("evidence_extraction_hints", [])

        # Try company description first
        company = extracted_data.get("company", {})
        if company.get("description"):
            evidence_parts.append(company.get("description"))

        # Try team member titles and roles
        team_members = extracted_data.get("team_members", [])
        if team_members:
            for member in team_members[:3]:  # Limit to first 3
                if member.get("job_title"):
                    evidence_parts.append(f"{member.get('full_name', 'Unknown')} ({member.get('job_title')})")

        # Combine evidence
        evidence_text = "; ".join(evidence_parts)

        # Log evidence capture
        if len(evidence_text) >= min_length:
            self.logger.debug(f"✓ Evidence captured: {len(evidence_text)}chars >= {min_length}min")
        else:
            self.logger.debug(f"⚠ Insufficient evidence: {len(evidence_text)}chars < {min_length}min required")

        return evidence_text

    def _apply_field_mappings(
        self,
        company: Dict[str, Any],
        company_data: Dict[str, Any],
        icp_config: Dict[str, Any],
    ) -> None:
        """
        Apply configurable field mappings for company data.

        Args:
            company: Target company object to populate
            company_data: Source company data from extraction
            icp_config: ICP configuration with field mappings
        """
        database_config = icp_config.get("database_config", {})
        field_mappings = database_config.get("field_mappings", {})

        # Apply configured field mappings
        for source_field, target_config in field_mappings.items():
            if source_field in company_data:
                if isinstance(target_config, str):
                    # Simple field mapping: "practice_type" -> "specialties"
                    target_field = target_config
                    company[target_field] = [company_data[source_field]]
                elif isinstance(target_config, dict):
                    # Complex mapping with transformation
                    target_field = target_config.get("target_field")
                    transform_type = target_config.get("transform", "single_value")

                    if transform_type == "array":
                        company[target_field] = [company_data[source_field]]
                    elif transform_type == "direct":
                        company[target_field] = company_data[source_field]
                    else:
                        # Default to single value
                        company[target_field] = company_data[source_field]

        # Fallback for common fields (backward compatibility)
        if "specialties" not in company and "specialties" in company_data:
            company["specialties"] = company_data["specialties"]

    def _validate_icp_config(self, icp_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and enhance ICP configuration with defaults for backward compatibility.

        Args:
            icp_config: Raw ICP configuration

        Returns:
            Dict[str, Any]: Validated and enhanced configuration
        """
        validated_config = icp_config.copy()

        # Ensure validation_config exists
        if "validation_config" not in validated_config:
            validated_config["validation_config"] = {}

        # Ensure database_config exists
        if "database_config" not in validated_config:
            validated_config["database_config"] = {}

        database_config = validated_config["database_config"]

        # Set default business and listing types if not specified
        if "business_type" not in database_config:
            database_config["business_type"] = "business"

        if "listing_type" not in database_config:
            database_config["listing_type"] = "listing"

        # Ensure field_mappings exists
        if "field_mappings" not in database_config:
            database_config["field_mappings"] = {}

        # Validate that required validation configuration is provided
        validation_config = validated_config["validation_config"]
        if not validation_config.get("industry_keywords") and not validation_config.get(
            "company_name_keywords"
        ):
            self.logger.warning(
                "⚠️ No validation criteria specified. Consider adding 'industry_keywords' "
                "or 'company_name_keywords' to validation_config for better ICP filtering."
            )

        return validated_config

    def _select_listing_for_url(
        self,
        listings: List[Dict[str, Any]],
        target_url: str,
        icp_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Select the most appropriate listing for a specific URL.

        Args:
            listings: List of extracted listings
            target_url: The specific URL we're processing
            icp_config: ICP configuration for path keyword mappings

        Returns:
            Dict: The best matching listing, or None if no good match
        """
        if not target_url or not listings:
            return None

        # Strategy 1: Try to find a listing with matching source_url
        for listing in listings:
            listing_source = listing.get("source_url", "")
            if listing_source and listing_source == target_url:
                self.logger.info(f"🎯 Exact URL match found for {target_url}")
                return listing

        # Strategy 2: Try to find listing with URL path similarity
        from urllib.parse import urlparse

        target_path = urlparse(target_url).path.lower()

        best_match = None
        best_score = 0

        for listing in listings:
            # Check if the listing contains keywords from the target URL path
            listing_name = listing.get("company", {}).get("name", "").lower()
            listing_desc = listing.get("company", {}).get("description", "").lower()
            listing_location = listing.get("company", {}).get("location", "").lower()

            # Extract keywords from URL path for matching
            # Use configurable path keyword mappings if available
            path_keywords = []
            path_keyword_mappings = icp_config.get("path_keyword_mappings", {})

            # Check for exact path matches in configuration
            for path_pattern, keywords in path_keyword_mappings.items():
                if path_pattern in target_path:
                    path_keywords.extend(keywords)

            # Fallback: extract common location patterns (city-state, etc.)
            if not path_keywords:
                path_parts = target_path.split("/")
                for part in path_parts:
                    if "-" in part and any(c.isalpha() for c in part):
                        # Potential location: "roslyn-ny", "sacramento-ca"
                        path_keywords.extend(part.split("-"))

            # Calculate match score
            score = 0
            for keyword in path_keywords:
                if (
                    keyword in listing_name
                    or keyword in listing_desc
                    or keyword in listing_location
                ):
                    score += 1

            if score > best_score:
                best_score = score
                best_match = listing

        if best_match and best_score > 0:
            self.logger.info(
                f"🎯 URL pattern match found for {target_url}: score={best_score}, listing={best_match.get('listing_id')}"
            )
            return best_match

        # Strategy 3: For database sites, use round-robin based on URL position
        # This ensures different URLs get different listings even if no perfect match
        url_hash = hash(target_url) % len(listings)
        fallback_listing = listings[url_hash]

        self.logger.info(
            f"🔄 Using round-robin selection for {target_url}: index={url_hash}, listing={fallback_listing.get('listing_id')}"
        )
        return fallback_listing

    def _discover_database_urls(
        self,
        domain: str,
        max_pages: int,
        url_patterns: List[str],
        exclude_patterns: List[str],
        icp_config: Dict[str, Any],
    ) -> List[str]:
        """
        Discover database listing URLs from a domain using pattern matching.

        Args:
            domain: Domain to discover URLs from
            max_pages: Maximum number of URLs to discover
            url_patterns: URL patterns to look for (e.g., ["/listing/", "/item/"])
            exclude_patterns: URL patterns to exclude (e.g., ["/admin", "/login"])

        Returns:
            List[str]: Discovered URLs that match the patterns
        """
        # For now, return a few sample URLs that would be discovered
        # In a full implementation, this would use sitemap crawling, link discovery, etc.
        discovered_urls = []

        # Default patterns if none specified
        if not url_patterns:
            # Use configurable default patterns from ICP config, or fall back to generic ones
            default_patterns = icp_config.get("domain_discovery", {}).get(
                "default_url_patterns",
                [
                    "/listing/",
                    "/item/",
                    "/product/",
                    "/service/",
                ],
            )
            url_patterns = default_patterns

        if not exclude_patterns:
            exclude_patterns = ["/admin", "/login", "/search", "/contact", "/about"]

        # Sample implementation: Generate some realistic URLs
        # In production, this would involve actual web crawling
        # Use configurable URL templates if available, otherwise fall back to generic patterns
        url_templates = icp_config.get("domain_discovery", {}).get("url_templates", [])
        if url_templates:
            base_patterns = [
                template.format(domain=domain, n=i + 1)
                for i, template in enumerate(url_templates[:max_pages])
            ]
        else:
            # Generic fallback patterns - no industry-specific terms
            base_patterns = [
                f"https://{domain}/listings/location-{i + 1}"
                for i in range(min(5, max_pages))
            ]

        # Filter based on patterns
        for url in base_patterns[:max_pages]:
            # Check if URL matches any include patterns
            matches_pattern = any(pattern in url for pattern in url_patterns)
            # Check if URL matches any exclude patterns
            matches_exclude = any(pattern in url for pattern in exclude_patterns)

            if matches_pattern and not matches_exclude:
                discovered_urls.append(url)

        self.logger.info(
            f"🌐 Domain discovery would find {len(discovered_urls)} URLs matching patterns {url_patterns}"
        )

        # Check for demo URLs in configuration if available
        demo_urls = icp_config.get("demo_urls", {}).get(domain)
        if demo_urls:
            self.logger.info(
                f"🎆 Using configured demo URLs for {domain}: {len(demo_urls)} URLs"
            )
            return demo_urls[:max_pages]

        return discovered_urls[:max_pages]

    def _has_database_url_patterns(self, urls: List[str]) -> bool:
        """
        Analyze URLs to detect if they follow database listing patterns.
        
        CRITICAL: This only detects REAL databases where each URL lists a different company.
        Do NOT flag single-company sites with multiple pages (like /leadership, /about/team, etc.)

        Args:
            urls: List of URLs to analyze

        Returns:
            True if URLs appear to be from an information database
        """
        from urllib.parse import urlparse

        # If only seed expanded these to multiple page variants, NOT a database
        # Real databases have DIFFERENT COMPANIES in different URLs, not different PAGES of same company
        # Single company site URLs would all be of single domain with variants like:
        #   - https://domain.com/leadership
        #   - https://domain.com/about/team
        #   - https://domain.com/executives
        # This is NOT database - just multiple pages of single company

        # Anchor to the first domain to avoid mixing multiple fallback seeds (e.g., schneider + jb-hunt + forward-air)
        # Database detection should be per-company, not across a batch of unrelated domains.
        from urllib.parse import urlparse

        if not urls:
            return False

        anchor_domain = urlparse(urls[0]).netloc.lower()
        urls_same_domain = [u for u in urls if urlparse(u).netloc.lower() == anchor_domain]
        if not urls_same_domain:
            # fallback: if all domains differ, treat as non-database and let caller split later
            self.logger.info("🔍 Database pattern analysis: no urls for anchor domain; defaulting to non-database")
            return False

        location_indicators: List[str] = []
        id_patterns: List[str] = []

        for url in urls_same_domain:
            parsed = urlparse(url)
            path_parts = [part for part in parsed.path.split("/") if part]

            # Check for location patterns (city-state, zip codes) - real database indicator
            for part in path_parts:
                if "-" in part and any(c.isalpha() for c in part) and len(part) > 2:
                    # Potential location: "roslyn-ny", "sacramento-ca"
                    # This indicates different listings, not just pages
                    location_indicators.append(part)
                elif part.isdigit() and len(part) >= 5:
                    # Potential ID: "15866868" (long numeric IDs are database indicators)
                    id_patterns.append(part)

        unique_locations = len(set(location_indicators))
        unique_ids = len(set(id_patterns))

        # If we have location codes or listing IDs on the same domain, it's a database
        database_score = 0
        if unique_locations >= 2:
            database_score += 2
        if unique_ids >= 2:
            database_score += 2
        # REMOVED: path-only detection (multiple pages don't indicate database)
        # Multiple paths (/leadership, /team, /about) are normal for single company sites

        self.logger.info(
            f"🔍 Database pattern analysis: anchor_domain={anchor_domain}, locations={unique_locations}, ids={unique_ids}, score={database_score}"
        )

        # Only flag as database if we have location codes or listing IDs on the anchor domain
        # NOT just because we have multiple page paths or multiple domains in the batch
        return database_score >= 2

    async def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point for the crawl tool.

        Args:
            payload: Input payload with lead_records and icp_config

        Returns:
            Standard envelope with data, errors, and metrics
        """
        start_time = time.time()

        self.logger.info(
            f"🚀 Crawl tool starting with payload: {len(payload.get('lead_records', []))} lead records"
        )
        self.logger.info(
            f"📋 ICP config keys: {list(payload.get('icp_config', {}).keys())}"
        )
        
        # Initialize crawl cache for domain deduplication
        try:
            from miner_models.lead_sorcerer_main.crawl_cache import get_cache
            crawl_cache = get_cache()
            cache_enabled = True
            self.logger.info("✅ Crawl cache initialized")
        except Exception as e:
            self.logger.warning(f"⚠️ Crawl cache unavailable: {e}, proceeding without cache")
            crawl_cache = None
            cache_enabled = False

        try:
            # Note: We don't validate the input envelope here since it's a tool input payload
            # The validate_envelope function is for validating individual lead records, not tool inputs
            self.logger.info("🔍 Processing tool input payload...")

            # Extract and validate required fields
            lead_records = payload.get("lead_records", [])
            icp_config = payload.get("icp_config", {})

            self.logger.info(
                f"📊 Extracted {len(lead_records)} lead records from payload"
            )
            self.logger.info(f"⚙️ ICP config: {len(icp_config)} configuration items")

            if not lead_records:
                self.logger.warning("⚠️ No lead records found in payload")
                return {
                    "data": {"lead_records": []},
                    "errors": [],
                    "metrics": self._build_metrics(0, 0, 0),
                }

            # Update concurrency limits from icp_config
            max_concurrent = icp_config.get("concurrency", {}).get(
                "max_concurrent_requests", 3
            )
            self.permit_manager.max_permits = max_concurrent

            # Validate testing flags
            testing = icp_config.get("testing", {})
            process_rejected = testing.get("process_rejected", False)
            process_low_crawl = testing.get("process_low_crawl", False)

            # Filter records based on status and testing flags
            self.logger.info("🔍 Filtering records based on status...")
            records_to_process = []
            for record in lead_records:
                status = record.get("status", "")
                domain = record.get("domain", "unknown")
                self.logger.info(f"📋 Record {domain}: status='{status}'")

                if status == "scored":
                    self.logger.info(
                        f"✅ Adding {domain} to processing queue (status: scored)"
                    )
                    records_to_process.append(record)
                elif status == "crawled" and process_low_crawl:
                    self.logger.info(
                        f"🔄 Adding {domain} to processing queue (status: crawled, process_low_crawl: true)"
                    )
                    records_to_process.append(record)
                elif status == "crawl_failed" and process_rejected:
                    self.logger.info(
                        f"🔄 Adding {domain} to processing queue (status: crawl_failed, process_rejected: true)"
                    )
                    records_to_process.append(record)
                else:
                    self.logger.info(
                        f"⏭️ Skipping {domain} (status: {status}, process_low_crawl: {process_low_crawl}, process_rejected: {process_rejected})"
                    )

            self.logger.info(
                f"📊 Filtering complete: {len(records_to_process)} records to process out of {len(lead_records)} total"
            )

            if not records_to_process:
                self.logger.warning("⚠️ No records to process after filtering")
                return {
                    "data": {"lead_records": lead_records},
                    "errors": [],
                    "metrics": self._build_metrics(
                        len(lead_records), len(lead_records), 0
                    ),
                }

            # Process records
            processed_records = []
            errors = []
            cache_hits = 0
            cache_misses = 0
            total_cost = 0.0

            for record in records_to_process:
                try:
                    result = await self._process_single_record(record, icp_config)
                    if result["success"]:
                        processed_records.append(result["record"])
                        if result["cache_hit"]:
                            cache_hits += 1
                        else:
                            cache_misses += 1
                        total_cost += result["cost"]
                    else:
                        processed_records.append(result["record"])
                        if result["error"]:
                            errors.append(result["error"])
                except Exception as exc:
                    self.logger.error(
                        f"Unexpected error processing record {record.get('lead_id', 'unknown')}: {exc}"
                    )
                    error = build_error(
                        code=ErrorCode.UNKNOWN,
                        exc=exc,
                        tool=TOOL_NAME,
                        lead_id=record.get("lead_id"),
                    )
                    errors.append(error)
                    processed_records.append(record)

            # Update all records with processed data
            final_records = []
            for original_record in lead_records:
                # Find processed version
                processed_record = next(
                    (
                        r
                        for r in processed_records
                        if r.get("lead_id") == original_record.get("lead_id")
                    ),
                    original_record,
                )
                final_records.append(processed_record)

            # Calculate metrics
            duration_ms = int((time.time() - start_time) * 1000)
            cache_hit_rate = (
                cache_hits / (cache_hits + cache_misses)
                if (cache_hits + cache_misses) > 0
                else None
            )

            # Calculate pass rate: enrich_ready / crawled
            crawled_count = sum(
                1 for r in final_records if r.get("status") == "crawled"
            )
            enrich_ready_count = sum(
                1 for r in final_records if r.get("status") == "enrich_ready"
            )
            pass_rate = (
                enrich_ready_count / crawled_count if crawled_count > 0 else None
            )

            # COST OPTIMIZATION: Single scrape operation reduces costs by ~50%
            self.logger.info(
                "💰 Cost optimization: Single scrape operation used for all domains"
            )
            self.logger.info(
                "💰 Additional savings: 2-day caching + content filtering = ~70% total cost reduction"
            )
            self.logger.info(f"📊 Total cost: ${total_cost:.4f} USD")
            
            # VERIFY_MODE: Log acceptance diagnostics if contacts exist but no leads passed
            if VERIFY_MODE:
                records_with_contacts = [r for r in final_records if len(r.get("contacts", [])) > 0]
                accepted_records = [r for r in final_records if r.get("status") in ["enrich_ready", "crawled"]]
                
                if len(records_with_contacts) > 0 and len(accepted_records) == 0:
                    self.logger.warning(
                        f"⚠️ VERIFY_MODE: {len(records_with_contacts)} records have contacts but 0 accepted leads"
                    )
                    
                    for rec in records_with_contacts[:3]:  # Show first 3
                        domain = rec.get("domain", "N/A")
                        status = rec.get("status", "N/A")
                        contact_count = len(rec.get("contacts", []))
                        crawl_score = rec.get("icp", {}).get("crawl_score", "N/A")
                        crawl_reason = rec.get("icp", {}).get("crawl_reason", "N/A")
                        
                        self.logger.info(
                            f"   🔍 REJECTED: {domain} (status={status}, contacts={contact_count}, crawl_score={crawl_score})"
                        )
                        self.logger.info(f"      Reason: {crawl_reason}")
                        
                        # Show first contact as example
                        if rec.get("contacts"):
                            first_contact = rec["contacts"][0]
                            self.logger.info(
                                f"      Sample contact: {first_contact.get('full_name', 'N/A')} - {first_contact.get('role', 'N/A')}"
                            )

            return {
                "data": {"lead_records": final_records},
                "errors": errors,
                "metrics": self._build_metrics(
                    len(lead_records),
                    len(final_records),
                    duration_ms,
                    cache_hit_rate,
                    pass_rate,
                    {"crawl": total_cost},
                ),
            }

        except Exception as exc:
            self.logger.error(f"Fatal error in crawl tool: {exc}")
            error = build_error(code=ErrorCode.UNKNOWN, exc=exc, tool=TOOL_NAME)
            return {
                "data": {
                    "lead_records": lead_records if "lead_records" in locals() else []
                },
                "errors": [error],
                "metrics": self._build_metrics(
                    len(lead_records) if "lead_records" in locals() else 0,
                    0,
                    int((time.time() - start_time) * 1000),
                ),
            }

    async def _process_single_record(
        self, record: Dict[str, Any], icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Process a single lead record.

        Args:
            record: Lead record to process
            icp_config: ICP configuration

        Returns:
            Dictionary with success status, processed record, cache hit status, cost, and optional error
        """
        # Validate and enhance ICP configuration for backward compatibility
        icp_config = self._validate_icp_config(icp_config)

        lead_id = record.get("lead_id")
        domain = record.get("domain")

        if not domain:
            error = build_error(
                code=ErrorCode.SCHEMA_VALIDATION,
                exc=ValueError("Missing domain in record"),
                tool=TOOL_NAME,
                lead_id=lead_id,
            )
            return {
                "success": False,
                "record": record,
                "cache_hit": False,
                "cost": 0.0,
                "error": error,
            }

        # Normalize domain to eTLD+1
        normalized_domain = normalize_domain(domain)
        if normalized_domain != domain:
            record["domain"] = normalized_domain
        
        # Check artifact cache using URL-specific cache key
        data_dir = resolve_data_dir({"config": {"data_dir": None}})
        cache_key = self._generate_cache_key(normalized_domain, icp_config)
        artifact_path = f"{data_dir}/crawl_artifacts/{cache_key}.json"

        cache_hit = False
        extracted_data = None
        skip_due_to_global_cache = False
        force_refresh_on_missing_artifact = icp_config.get("refresh_policy", {}).get(
            "force_refresh_on_missing_artifact", True  # Default TRUE for safety
        )

        # Check global crawl cache (SQLite-based domain-level caching)
        try:
            from miner_models.lead_sorcerer_main.crawl_cache import get_cache
            crawl_cache = get_cache()
            
            if not crawl_cache.should_crawl(normalized_domain):
                self.logger.info(f"💾 {normalized_domain} found in global cache - checking for artifact")
                skip_due_to_global_cache = True
        except Exception as e:
            self.logger.warning(f"Crawl cache check failed: {e}, proceeding with crawl")

        # Check if artifact exists and is fresh
        if os.path.exists(artifact_path):
            try:
                with open(artifact_path, "r") as f:
                    artifact = json.load(f)

                # Check TTL
                crawl_ttl_days = icp_config.get("refresh_policy", {}).get(
                    "crawl_ttl_days", 14
                )
                crawled_at = artifact.get("crawled_at")

                if crawled_at:
                    try:
                        crawled_dt = datetime.fromisoformat(
                            crawled_at.replace("Z", "+00:00")
                        )
                        # Ensure crawled_dt is timezone-aware
                        if crawled_dt.tzinfo is None:
                            crawled_dt = crawled_dt.replace(tzinfo=timezone.utc)

                        if datetime.now(timezone.utc) - crawled_dt < timedelta(
                            days=crawl_ttl_days
                        ):
                            # Check content hash
                            current_hash = compute_content_hash(
                                artifact.get("extracted_data", {})
                            )
                            if current_hash == artifact.get("content_hash"):
                                cache_hit = True
                                extracted_data = artifact.get("extracted_data")
                                self.logger.info(f"Cache hit for {cache_key}")
                    except ValueError:
                        # Invalid timestamp, treat as cache miss
                        pass
            except Exception as exc:
                self.logger.warning(f"Failed to read artifact for {cache_key}: {exc}")

        # If global cache says skip AND we found cached data, return it now
        if skip_due_to_global_cache and cache_hit and extracted_data:
            self.logger.info(
                f"✅ CACHE HIT WITH ARTIFACT: {normalized_domain} - returning cached data (age: {(datetime.now(timezone.utc) - crawled_dt).days}d)"
            )
            record["status"] = "skipped_cached"
            # Continue processing with extracted_data below
        # If global cache says skip but NO cached data - decision point
        elif skip_due_to_global_cache and not cache_hit:
            if force_refresh_on_missing_artifact:
                # Try last-good-artifact reuse first
                self.logger.warning(
                    f"⚠️ CACHE HIT WITHOUT ARTIFACT: {normalized_domain} - checking for last-good-artifact"
                )
                
                enable_artifact_reuse = icp_config.get("refresh_policy", {}).get(
                    "enable_last_good_artifact_reuse", True
                )
                if enable_artifact_reuse:
                    last_good_artifact = self._find_last_good_artifact(normalized_domain, data_dir)
                    if last_good_artifact:
                        self.logger.info(
                            f"♻️ ARTIFACT REUSE: {normalized_domain} - reusing last-good-artifact (age: {last_good_artifact.get('age_days')}d)"
                        )
                        extracted_data = last_good_artifact.get("extracted_data")
                        cache_hit = True  # Treat as cache hit for cost purposes
                    else:
                        # No last-good-artifact found - force fresh scrape
                        self.logger.info(
                            f"🌐 FRESH SCRAPE: {normalized_domain} - no prior artifact available, forcing fresh scrape"
                        )
                        skip_due_to_global_cache = False  # Override cache skip decision
                else:
                    # Artifact reuse disabled - force fresh scrape
                    self.logger.info(
                        f"🌐 FRESH SCRAPE: {normalized_domain} - artifact reuse disabled, forcing fresh scrape"
                    )
                    skip_due_to_global_cache = False  # Override cache skip decision
            else:
                # LEGACY BEHAVIOR - return empty to save cost (NOT RECOMMENDED)
                self.logger.warning(
                    f"⚠️ CACHE HIT WITHOUT ARTIFACT: {normalized_domain} - returning empty (force_refresh_on_missing_artifact=False)"
                )
                record["status"] = "skipped_cached_no_artifact"
                return {
                    "success": True,
                    "record": record,
                    "cache_hit": False,
                    "cost": 0.0,
                }

        # Extract data if not cached
        if not cache_hit and not skip_due_to_global_cache:
            epoch = int(datetime.now().timestamp())
            self.logger.info(f"🌐 FRESH SCRAPE: {normalized_domain} - initiating Firecrawl extraction (epoch={epoch}s)")
            try:
                extracted_data = await self._extract_with_firecrawl(
                    normalized_domain, icp_config
                )

                # CRITICAL: Validate Firecrawl response — detect failures and empty content
                if not extracted_data:
                    self.logger.warning(f"⚠️ Firecrawl returned empty extraction for {normalized_domain}")
                    # Attempt retry with reduced URL set before falling back
                    extracted_data = await self._retry_firecrawl_with_fallback(
                        normalized_domain, icp_config
                    )
                    if not extracted_data:
                        raise Exception("All scrape attempts failed for " + normalized_domain)
                
                # Validate page_text exists (required for city resolution and enrichment)
                page_text = self._extract_evidence_text(extracted_data, icp_config)
                if not page_text or len(page_text.strip()) == 0:
                    self.logger.warning(f"❌ REJECTION: No page_text extracted for {normalized_domain} — skipping domain")
                    record["status"] = "skipped_no_content"
                    record["scrape_failed"] = True
                    return {
                        "success": True,
                        "record": record,
                        "cache_hit": False,
                        "cost": self.costs_config.get("firecrawl", 0.15),
                    }

                # Store artifact
                artifact_data = {
                    "crawled_at": now_z(),
                    "content_hash": compute_content_hash(extracted_data),
                    "extracted_data": extracted_data,
                }

                # Ensure directory exists
                os.makedirs(os.path.dirname(artifact_path), exist_ok=True)

                # Write with lock
                write_with_lock(artifact_path, artifact_data)

                evidence_text = page_text
                evidence_len = len(evidence_text) if evidence_text else 0
                team_count = len(extracted_data.get('team_members', []))
                
                # Check for preflight skip or provider load failure
                preflight_skip = extracted_data.get('preflight_skip_reason')
                provider_load_failure = extracted_data.get('provider_load_failure', False)
                
                # Log with explicit reason if 0 members
                if team_count == 0:
                    if preflight_skip:
                        # Preflight check determined domain should be skipped
                        reason = f"preflight_{preflight_skip}"
                        self.logger.warning(
                            f"⚠️ PREFLIGHT SKIP: {normalized_domain} - reason={reason}"
                        )
                        record["crawl_fail_reason"] = reason
                        record["status"] = "skipped_preflight"
                    elif provider_load_failure:
                        # Firecrawl + fallback both failed (connection errors)
                        reason = "provider_load_failure"
                        self.logger.warning(
                            f"⚠️ PROVIDER LOAD FAILURE: {normalized_domain} - Firecrawl and fallback both failed"
                        )
                        record["crawl_fail_reason"] = reason
                        record["status"] = "crawl_failed"
                    else:
                        # Page loaded but no team content
                        no_team_content = extracted_data.get('no_team_content', False)
                        reason = "no_team_content" if no_team_content else "no_members_extracted"
                        # In VERIFY_MODE, show evidence snippet
                        if VERIFY_MODE and evidence_text:
                            evidence_snippet = evidence_text[:400].replace('\n', ' ')[:400]
                            self.logger.warning(
                                f"⚠️ SCRAPE SUCCESS BUT NO MEMBERS: {normalized_domain} - reason={reason}, no_team_flag={no_team_content}, evidence={evidence_len}chars\n   Evidence snippet: {evidence_snippet}..."
                            )
                        else:
                            self.logger.warning(
                                f"⚠️ SCRAPE SUCCESS BUT NO MEMBERS: {normalized_domain} - reason={reason}, no_team_flag={no_team_content}, evidence={evidence_len}chars"
                            )
                        record["crawl_fail_reason"] = reason
                        record["status"] = "crawl_failed"
                else:
                    self.logger.info(
                        f"✅ SCRAPE SUCCESS: {normalized_domain} - extracted {team_count} team members, evidence={evidence_len}chars, cached to {cache_key}"
                    )
                
                # Mark domain as crawled in global cache
                try:
                    from miner_models.lead_sorcerer_main.crawl_cache import get_cache
                    crawl_cache = get_cache()
                    lead_count = team_count
                    crawl_cache.mark_crawled(normalized_domain, lead_count=lead_count, success=(team_count > 0))
                    self.logger.info(f"✅ Updated global cache: {normalized_domain} marked with {lead_count} leads")
                except Exception as e:
                    self.logger.warning(f"Failed to mark domain in crawl cache: {e}")

            except Exception as exc:
                self.logger.error(f"❌ SCRAPE FAILED: {normalized_domain} - Error: {str(exc)[:80]}")
                # Mark domain as scrape_failed so it won't be retried
                record["scrape_failed"] = True
                record["status"] = "skipped_scrape_failed"
                error = build_error(
                    code=ErrorCode.EXTRACT_ERROR,
                    exc=exc,
                    tool=TOOL_NAME,
                    lead_id=lead_id,
                    context={"domain": normalized_domain},
                )

                # Set status to crawl_failed with reason
                crawl_fail_reason = "scrape_exception"
                record["crawl_fail_reason"] = crawl_fail_reason
                record["status"] = "crawl_failed"
                if "status_history" not in record:
                    record["status_history"] = []
                append_status(
                    record["status_history"],
                    "crawl_failed",
                    f"Extraction failed: {exc}",
                )

                failure_revisit_days = icp_config.get("refresh_policy", {}).get(
                    "failure_revisit_days", 1
                )
                if "provenance" not in record:
                    record["provenance"] = {}
                record["provenance"]["next_revisit_at"] = compute_next_revisit(
                    record["provenance"].get("next_revisit_at"),
                    failure_revisit_days,
                    is_failure=True,
                )
                
                # Mark domain as failed in global cache (shorter TTL)
                try:
                    from miner_models.lead_sorcerer_main.crawl_cache import get_cache
                    crawl_cache = get_cache()
                    crawl_cache.mark_crawled(normalized_domain, lead_count=0, success=False)
                except Exception:
                    pass

                return {
                    "success": False,
                    "record": record,
                    "cache_hit": False,
                    "cost": 0.0,
                    "error": error,
                }

        # Process extracted data (including cache hits)
        if extracted_data or cache_hit:
            # NON-EMPTY FALLBACK: Validate extracted_data has minimal structure
            if not extracted_data or (isinstance(extracted_data, dict) and len(extracted_data) == 0):
                self.logger.warning(
                    f"⚠️ EMPTY EXTRACTION: {normalized_domain} - applying minimal schema-valid fallback"
                )
                # Create minimal valid structure to prevent empty leads
                extracted_data = {
                    "company": {
                        "name": normalized_domain.replace("www.", "").replace(".com", "").title(),
                        "description": None,
                        "industry": None,
                        "sub_industry": None,
                        "hq_location": None,
                        "founded_year": None,
                        "employee_count": None,
                    },
                    "team_members": [],  # Empty but valid
                    "extraction_note": "Minimal fallback - page content insufficient for full extraction",
                }
                self.logger.info(
                    f"💡 Applied minimal fallback for {normalized_domain} - validators will receive schema-valid structure"
                )

            try:
                self._process_extracted_data(record, extracted_data, icp_config)

                # VALIDATION: Ensure company name exists (critical field)
                if not record.get("company", {}).get("name"):
                    # Last-resort fallback: derive company name from domain
                    if "company" not in record:
                        record["company"] = {}
                    record["company"]["name"] = normalized_domain.replace("www.", "").replace(".com", "").title()
                    self.logger.warning(
                        f"⚠️ Missing company name - derived from domain: {record['company']['name']}"
                    )

                # Configurable industry validation logic
                is_industry_match = self._validate_industry_match(record, icp_config)

                if is_industry_match:
                    record["status"] = "enrich_ready"
                    append_status(
                        record.get("status_history", []),
                        "enrich_ready",
                        "Industry match identified - ready for enrichment",
                    )
                else:
                    record["status"] = "crawled"
                    if "status_history" not in record:
                        record["status_history"] = []
                    append_status(
                        record.get("status_history", []),
                        "crawled",
                        "Industry match uncertain - needs further validation",
                    )

                # Initialize provenance if not exists
                if "provenance" not in record:
                    record["provenance"] = {}
                if "evidence_paths" not in record["provenance"]:
                    record["provenance"]["evidence_paths"] = {}

                # Propagate the primary source URL from extraction for validator provenance checks
                primary_source_url = extracted_data.get("source_url") if isinstance(extracted_data, dict) else None
                if primary_source_url:
                    record["source_url"] = primary_source_url
                    record["provenance"].setdefault("discovery_evidence", [])
                    if primary_source_url not in record["provenance"]["discovery_evidence"]:
                        record["provenance"]["discovery_evidence"].insert(0, primary_source_url)

                # Update provenance
                record["provenance"]["crawled_at"] = now_z()
                record["provenance"]["evidence_paths"]["crawl"] = artifact_path

                # Set next_revisit_at
                revisit_after_days = icp_config.get("refresh_policy", {}).get(
                    "revisit_after_days", 90
                )
                record["provenance"]["next_revisit_at"] = compute_next_revisit(
                    record["provenance"].get("next_revisit_at"), revisit_after_days
                )

                # Update tool versions
                if "tool_versions" not in record["provenance"]:
                    record["provenance"]["tool_versions"] = {}
                record["provenance"]["tool_versions"]["crawl"] = {
                    "version": INTERNAL_VERSION,
                    "schema_version": self.schema_version,
                }

                # Add audit trail
                append_audit(
                    record,
                    "Crawl",
                    f"Extracted {len(record.get('contacts', []))} contacts from {normalized_domain}",
                )

                # Truncate evidence arrays
                truncate_evidence_arrays(record)

                # COST OPTIMIZED: Single scrape operation instead of scrape+extract
                cost = 0.0 if cache_hit else self.costs_config["firecrawl"]
                if "cost" not in record:
                    record["cost"] = {
                        "domain_usd": 0.0,
                        "crawl_usd": 0.0,
                        "enrich_usd": 0.0,
                        "total_usd": 0.0,
                    }
                record["cost"]["crawl_usd"] = round4(cost)
                record["cost"]["total_usd"] = round4(
                    record["cost"].get("domain_usd", 0.0)
                    + record["cost"].get("crawl_usd", 0.0)
                    + record["cost"].get("enrich_usd", 0.0)
                )

                return {
                    "success": True,
                    "record": record,
                    "cache_hit": cache_hit,
                    "cost": cost,
                    "error": None,
                }

            except Exception as exc:
                self.logger.error(
                    f"Failed to process extracted data for {normalized_domain}: {exc}"
                )
                error = build_error(
                    code=ErrorCode.EXTRACT_ERROR,
                    exc=exc,
                    tool=TOOL_NAME,
                    lead_id=lead_id,
                    context={"domain": normalized_domain},
                )

                # Set status to crawl_failed
                record["status"] = "crawl_failed"
                append_status(
                    record.get("status_history", []),
                    "crawl_failed",
                    f"Data processing failed: {exc}",
                )

                return {
                    "success": False,
                    "record": record,
                    "cache_hit": cache_hit,
                    "cost": 0.0,
                    "error": error,
                }

        return {
            "success": False,
            "record": record,
            "cache_hit": cache_hit,
            "cost": 0.0,
            "error": None,
        }

    async def _preflight_check_domain(self, url: str, require_email_signals: bool = False) -> tuple[bool, str]:
        """
        Perform lightweight preflight check before expensive Firecrawl call.
        
        Args:
            url: URL to check
            require_email_signals: If True, check for '@' or 'mailto:' in page
            
        Returns:
            (is_accessible, skip_reason) - (True, "") if accessible, (False, reason) if should skip
        """
        import httpx
        
        try:
            # Quick HEAD request first (faster)
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                try:
                    head_response = await client.head(url)
                    status_code = head_response.status_code
                    
                    # Check for blocking/error status codes
                    if status_code in [403, 429, 503]:
                        return False, f"blocked_http_{status_code}"
                    
                    # If HEAD succeeded and we don't need email signals, we're good
                    if not require_email_signals and status_code < 400:
                        return True, ""
                    
                except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError):
                    # HEAD failed, but GET might work - continue to GET
                    pass
                
                # If we need email signals or HEAD failed, do lightweight GET
                try:
                    get_response = await client.get(url, timeout=8.0)
                    status_code = get_response.status_code
                    
                    if status_code >= 400:
                        if status_code in [403, 429]:
                            return False, f"blocked_http_{status_code}"
                        elif status_code == 404:
                            return False, "not_found_404"
                        else:
                            return False, f"http_error_{status_code}"
                    
                    # Check for email signals if required
                    if require_email_signals:
                        text = get_response.text.lower()
                        has_email = '@' in text or 'mailto:' in text
                        if not has_email:
                            return False, "no_email_signals"
                    
                    return True, ""
                    
                except (httpx.ConnectError, httpx.RemoteProtocolError) as e:
                    return False, f"connection_error_{type(e).__name__}"
                except httpx.TimeoutException:
                    return False, "timeout"
                    
        except Exception as e:
            self.logger.warning(f"Preflight check failed for {url}: {e}")
            return False, f"preflight_error_{type(e).__name__}"
    
    async def _fallback_scrape_plain_http(self, url: str) -> Dict[str, Any]:
        """
        Fallback scraper using plain HTTP + BeautifulSoup when Firecrawl fails.
        
        Returns:
            Dict with team_members (list), page_text (str), and metadata
        """
        import httpx
        from bs4 import BeautifulSoup
        import re
        
        self.logger.info(f"🔄 FALLBACK: Trying plain HTTP scrape for {url}")
        
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                response = await client.get(url)
                
                if response.status_code >= 400:
                    self.logger.warning(f"Fallback HTTP failed: status {response.status_code}")
                    return {}
                
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Remove script and style tags
                for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
                    tag.decompose()
                
                # Extract visible text
                page_text = soup.get_text(separator=' ', strip=True)
                page_text = re.sub(r'\s+', ' ', page_text)
                
                # Find mailto emails
                mailto_links = soup.find_all('a', href=re.compile(r'^mailto:', re.I))
                emails_found = []
                for link in mailto_links:
                    href = link.get('href', '')
                    email_match = re.search(r'mailto:([^?&\s]+)', href, re.I)
                    if email_match:
                        emails_found.append(email_match.group(1))
                
                # Also search for emails in text
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                text_emails = re.findall(email_pattern, page_text)
                emails_found.extend(text_emails)
                
                # Deduplicate
                emails_found = list(set(emails_found))
                
                self.logger.info(f"📧 Fallback found {len(emails_found)} emails, {len(page_text)} chars text")
                
                # Try to extract simple team members (basic heuristic)
                team_members = []
                if emails_found:
                    # Very simple extraction: use first email
                    for email in emails_found[:3]:  # Max 3
                        team_members.append({
                            "email": email,
                            "name": "",  # No name extraction in fallback
                            "role": "",
                            "source_excerpt": f"Email found: {email}",
                            "source_url": url
                        })
                
                return {
                    "team_members": team_members,
                    "page_text": page_text[:10000],  # Limit to 10k chars
                    "business_name": "",
                    "industry": "",
                    "description": "",
                    "no_team_content": len(team_members) == 0,
                    "fallback_scraper": "plain_http",
                    "source_url": url
                }
                
        except Exception as e:
            self.logger.warning(f"Fallback plain HTTP scrape failed: {e}")
            return {}

    async def _extract_with_firecrawl(
        self, domain: str, icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract data from domain using Firecrawl v2 API with single scrape operation.
        Includes preflight checks and fallback scraping for robustness.

        Args:
            domain: Domain to extract from
            icp_config: ICP configuration for dynamic intent prompts and specific URLs

        Returns:
            Extracted data dictionary
        """
        self.logger.info(f"🔍 Starting Firecrawl v2 extraction for domain: {domain}")
        self.logger.info(
            f"🔑 Firecrawl API key: ***{self.firecrawl_key[-4:]}"
            if self.firecrawl_key
            else "❌ No API key"
        )

        # Detect site type to determine extraction strategy
        site_type = self._detect_site_type(icp_config)

        # Route to appropriate extraction method
        if site_type == "information_database":
            return await self._extract_database_site(domain, icp_config)
        else:
            return await self._extract_single_company(domain, icp_config)

    async def _retry_firecrawl_with_fallback(
        self, domain: str, icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Retry Firecrawl with single highest-confidence URL and +50% timeout.
        If that fails, attempt lightweight HTML fallback scraper.
        
        Returns:
            Extracted data dict if any attempt succeeds, else empty dict.
        """
        self.logger.info(f"🔄 RETRY: {domain} with single URL and extended timeout")
        
        try:
            # Step 1: Retry with single URL and +50% timeout
            urls_to_extract = self._build_extraction_urls(domain, icp_config)
            if not urls_to_extract:
                self.logger.warning(f"No URLs built for {domain} — fallback to domain-based")
                urls_to_extract = [f"https://{domain}/leadership", f"https://{domain}"]
            
            primary_url = urls_to_extract[0]
            self.logger.info(f"Retrying with single URL: {primary_url} (timeout: +50%)")
            
            try:
                scrape_params = {
                    "url": primary_url,
                    "formats": [
                        {
                            "type": "json",
                            "schema": FIRECRAWL_EXTRACT_SCHEMA,
                            "prompt": FIRECRAWL_EXTRACT_PROMPT,
                        }
                    ],
                    "wait_for": 5000,  # Increased from 3s
                    "only_main_content": True,
                    "max_age": 259200,
                    "block_ads": True,
                    "remove_base64_images": True,
                    "timeout": 22500,  # +50% from 15s
                }
                
                response = self.firecrawl_client.scrape(**scrape_params)
                
                if response and hasattr(response, "json") and response.json:
                    self.logger.info(f"✅ Retry succeeded for {domain}")
                    data = response.json
                    data["source_url"] = primary_url
                    return data
                else:
                    self.logger.warning(f"Retry failed: no valid JSON response for {domain}")
                    return {}
                    
            except asyncio.TimeoutError:
                self.logger.warning(f"Retry timed out for {domain}")
                return {}
            
        except Exception as e:
            self.logger.warning(f"Retry error: {e}")
            return {}

    async def _extract_single_company(
        self, domain: str, icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract data from single company site using existing logic.

        Args:
            domain: Domain to extract from
            icp_config: ICP configuration

        Returns:
            Extracted data dictionary
        """
        self.logger.info(f"🏢 Single company extraction for domain: {domain}")
        try:
            self.logger.info(f"📁 Using module file: {__file__}")
        except Exception:
            pass
        self.logger.info(f"📋 Using schema: {FIRECRAWL_EXTRACT_SCHEMA}")

        async with self.async_semaphore_pool:
            self.logger.info(f"🔒 Acquired semaphore for domain: {domain}")
            try:
                # Step 1: Try to discover actual leadership page via intelligent crawling
                discovered_leadership_url = await self._discover_leadership_page(domain)
                
                # Step 2: Build URLs to extract - prioritize discovered leadership page
                urls_to_extract = self._build_extraction_urls(domain, icp_config)
                
                # Step 3: If we discovered a leadership page, prioritize it
                if discovered_leadership_url:
                    # Remove any guessed leadership URLs and use the discovered one
                    urls_to_extract = [discovered_leadership_url] + [
                        url for url in urls_to_extract 
                        if url != discovered_leadership_url
                    ]
                    self.logger.info(f"🎯 Prioritizing discovered leadership page: {discovered_leadership_url}")

                # Filter out URLs that might not exist (Firecrawl will handle 404s gracefully)
                self.logger.info(f"🌐 Will try URLs: {urls_to_extract}")
                self.logger.info(
                    "📡 Attempting extraction from multiple pages for comprehensive data..."
                )

                # Track the primary URL we will scrape (used for provenance/source_url propagation)
                primary_url = urls_to_extract[0] if urls_to_extract else f"https://{domain}"

                def _attach_source_url(data: Any):
                    """Attach primary source URL and provenance evidence to extracted payload."""
                    if isinstance(data, dict) and primary_url:
                        data["source_url"] = primary_url
                        provenance = data.setdefault("provenance", {})
                        evidence = provenance.setdefault("discovery_evidence", [])
                        if primary_url not in evidence:
                            evidence.insert(0, primary_url)
                    return data

                # PREFLIGHT CHECK: Test domain accessibility before expensive Firecrawl call
                strict_mode = icp_config.get("strict_provenance_enabled", False)
                can_scrape, skip_reason = await self._preflight_check_domain(primary_url, require_email_signals=strict_mode)
                
                if not can_scrape:
                    # DO NOT skip on preflight failure - Firecrawl may still succeed
                    # Just log the preflight failure and continue
                    self.logger.warning(
                        f"⚠️ PREFLIGHT FAILED: {domain} reason={skip_reason} - continuing to Firecrawl anyway"
                    )
                    # Note: We continue to Firecrawl extraction below rather than returning early

                try:
                    self.logger.info(
                        f"🤖 Calling Firecrawl v2 API with urls={urls_to_extract} and schema+prompt..."
                    )
                    # Generate dynamic intent prompt based on ICP config
                    dynamic_intent_prompt = self.generate_dynamic_intent_prompt(
                        icp_config
                    )

                    # Combine base prompt with dynamic intent prompt
                    full_prompt = FIRECRAWL_EXTRACT_PROMPT
                    if dynamic_intent_prompt:
                        full_prompt += f"\n\n{dynamic_intent_prompt}"

                    # COST OPTIMIZED: Single scrape operation with json format for structured data
                    # This replaces the previous hybrid scrape+extract approach
                    # VERIFY_MODE: maxAge=0 for fresh scrapes
                    max_age_val = 0 if VERIFY_MODE else 259200
                    scrape_params = {
                        "url": urls_to_extract[
                            0
                        ],  # Use primary URL for cost optimization
                        "formats": [
                            {
                                "type": "json",
                                "schema": FIRECRAWL_EXTRACT_SCHEMA,
                                "prompt": full_prompt,
                            }
                        ],
                        # Performance & cost optimization (HIGH PRIORITY) - MAXIMIZED FOR CREDITS
                        "wait_for": 3000,  # Reduced to 3s for faster processing
                        "only_main_content": True,  # Only extract main content (excludes ads, sidebars)
                        "max_age": max_age_val,  # 0 in verify mode, 3 days normally
                        "block_ads": True,  # Faster loading, cleaner content
                        "remove_base64_images": True,  # Smaller response size
                        "timeout": 15000,  # 15 second timeout to avoid hanging requests
                    }

                    self.logger.info(
                        f"🚀 Executing single Firecrawl scrape operation with json format... [verify_mode={VERIFY_MODE}]"
                    )

                    # Log cost optimization benefits or verification mode details
                    if VERIFY_MODE:
                        self.logger.info(
                            f"🔍 VERIFY_MODE: Fresh scrape (maxAge=0), {len(urls_to_extract)} URLs: {urls_to_extract}"
                        )
                    else:
                        max_age_days = scrape_params["max_age"] / 86400.0
                        self.logger.info(
                            f"💰 Cost optimization: maxAge={scrape_params['max_age']}s (~{max_age_days:.1f} days), "
                            f"blockAds={scrape_params['block_ads']}, "
                            f"removeBase64Images={scrape_params['remove_base64_images']}"
                        )
                        self.logger.info(
                            "📊 Expected cost reduction: ~50% through caching, ~20% through content filtering"
                        )

                    # Execute single scrape operation with retry/backoff for JS-heavy pages
                    response = None
                    for attempt in range(2):
                        try:
                            # Increase wait and timeout on second attempt
                            if attempt == 1:
                                scrape_params = {**scrape_params, "wait_for": 6000, "timeout": 20000}
                                self.logger.info("⏳ Retry Firecrawl with extended wait_for=6000ms timeout=20000ms")
                            response = self.firecrawl_client.scrape(**scrape_params)
                            break
                        except Exception as exc:
                            if attempt == 0:
                                self.logger.warning(f"⚠️ Firecrawl scrape attempt 1 failed, retrying: {exc}")
                                await asyncio.sleep(1.5)
                                continue
                            raise
    
                    # Handle different response structures from Firecrawl v2
                    if response:
                        self.logger.info(
                            f"✅ Firecrawl v2 scrape successful for {domain}"
                        )

                        # When using formats=["json"], the response is a Document object
                        # with the JSON data in the json attribute
                        if hasattr(response, "json") and response.json:
                            json_data = response.json
                            if json_data:
                                self.logger.info(
                                    f"📊 Extracted structured data: {len(json_data)} fields"
                                )
                                return _attach_source_url(json_data)
                            else:
                                self.logger.warning(
                                    f"No json data found in response.json for {domain}"
                                )
                                return _attach_source_url({})

                        # Check if response has data attribute (alternative structure)
                        elif hasattr(response, "data") and response.data:
                            json_data = response.data.get("json", {})
                            if json_data:
                                self.logger.info(
                                    f"📊 Extracted structured data: {len(json_data)} fields"
                                )
                                return _attach_source_url(json_data)
                            else:
                                self.logger.warning(
                                    f"No json data found in response.data for {domain}"
                                )
                                return _attach_source_url({})

                        # Check if response is the data directly (fallback)
                        else:
                            self.logger.info(f"📊 Response structure: {type(response)}")
                            if hasattr(response, "__dict__"):
                                self.logger.info(
                                    f"📊 Response attributes: {list(response.__dict__.keys())}"
                                )

                            # Try to extract data from response object
                            if hasattr(response, "success") and response.success:
                                # This might be an ExtractResponse object
                                if hasattr(response, "data") and response.data:
                                    return _attach_source_url(response.data)
                                else:
                                    return _attach_source_url({})
                            else:
                                # Response exists but no clear data structure
                                self.logger.warning(
                                    f"Unclear response structure for {domain}: {response}"
                                )
                                return _attach_source_url({})
                    else:
                        self.logger.warning(
                            f"Firecrawl v2 scrape failed for {domain}: {response}"
                        )
                        raise Exception(
                            "Firecrawl v2 scrape returned unsuccessful response"
                        )

                except asyncio.TimeoutError:
                    self.logger.warning(f"⏳ Timeout extracting from {domain}")
                    # Try fallback scraping
                    self.logger.info(f"🔄 FALLBACK: Timeout - trying plain HTTP scrape for {domain}")
                    fallback_data = await self._fallback_scrape_plain_http(primary_url)
                    if fallback_data and fallback_data.get("team_members"):
                        self.logger.info(f"✅ FALLBACK SUCCESS: {domain} - extracted {len(fallback_data['team_members'])} members")
                        return _attach_source_url(fallback_data)
                    else:
                        raise Exception("Firecrawl v2 scrape timed out, fallback failed")
                except Exception as exc:
                    error_str = str(exc)
                    self.logger.warning(f"❌ Failed to extract from {domain}: {error_str}")
                    
                    # Check for connection/load failures - try fallback
                    is_connection_error = any(keyword in error_str.lower() for keyword in [
                        "err_connection_closed", "connection", "timeout", "load", "network", "refused"
                    ])
                    
                    if is_connection_error:
                        self.logger.info(f"🔄 FALLBACK: Connection error - trying plain HTTP scrape for {domain}")
                        fallback_data = await self._fallback_scrape_plain_http(primary_url)
                        if fallback_data and fallback_data.get("team_members"):
                            self.logger.info(f"✅ FALLBACK SUCCESS: {domain} - extracted {len(fallback_data['team_members'])} members")
                            return _attach_source_url(fallback_data)
                        else:
                            self.logger.warning(f"❌ FALLBACK FAILED: {domain} - no team members found")
                            # Return with provider_load_failure marker
                            return {
                                "team_members": [],
                                "business_name": "",
                                "industry": "",
                                "description": "",
                                "no_team_content": True,
                                "provider_load_failure": True,
                                "firecrawl_error": error_str[:100],
                                "source_url": primary_url
                            }
                    
                    raise

            except Exception as exc:
                raise Exception(f"Firecrawl v2 scrape failed: {exc}")

    async def _extract_database_site(
        self, domain: str, icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract data from information database site where each URL contains different company data.

        Args:
            domain: Domain to extract from
            icp_config: ICP configuration

        Returns:
            Merged extracted data from all listings
        """
        self.logger.info(f"🏢 Information Database extraction for domain: {domain}")

        # Get specific URLs for individual extraction
        specific_urls = icp_config.get("specific_urls", [])
        if not specific_urls:
            self.logger.warning("⚠️ Database mode requires specific URLs")
            # Fallback to single company mode
            return await self._extract_single_company(domain, icp_config)

        self.logger.info(f"🔍 Extracting from {len(specific_urls)} database listings")

        # Extract from each URL individually for database sites
        urls_to_extract = self._build_extraction_urls(domain, icp_config)
        all_extractions = []

        self.logger.info(f"🌐 Extracting from {len(urls_to_extract)} individual URLs")

        # Generate shared schema and prompts
        dynamic_intent_prompt = self._generate_database_intent_prompt(icp_config)
        full_prompt = self._get_database_extraction_prompt(icp_config)
        if dynamic_intent_prompt:
            full_prompt += f"\n\n{dynamic_intent_prompt}"
        database_schema = self._get_database_extraction_schema(icp_config)

        async with self.async_semaphore_pool:
            self.logger.info(f"🔒 Acquired semaphore for domain: {domain}")

            # Extract from each URL individually
            for i, url in enumerate(urls_to_extract):
                try:
                    self.logger.info(
                        f"🔍 Extracting from URL {i + 1}/{len(urls_to_extract)}: {url}"
                    )

                    # Individual URL extraction using correct Firecrawl v2 format
                    scrape_params = {
                        "url": url,
                        "formats": [
                            {
                                "type": "json",
                                "schema": database_schema,
                                "prompt": full_prompt,
                            }
                        ],
                        # Performance & cost optimization
                        "wait_for": 5000,  # 5-second wait for JavaScript content
                        "only_main_content": False,
                        "max_age": 172800,  # 2 days cache - reduces API calls by ~50%
                        "block_ads": True,  # Faster loading, cleaner content
                        "remove_base64_images": True,  # Smaller response size
                    }

                    self.logger.info(f"🚀 Executing Firecrawl scrape for URL {i + 1}")

                    # Use asyncio.wait_for to set timeout
                    timeout_seconds = 300  # 5 minutes timeout
                    response = await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda params=scrape_params: self.firecrawl_client.scrape(
                                **params
                            ),
                        ),
                        timeout=timeout_seconds,
                    )

                    # Handle Firecrawl v2 Document object response
                    if response and hasattr(response, "json") and response.json:
                        extracted_data = response.json
                        self.logger.info(
                            f"✅ Successfully extracted from URL {i + 1}: {len(extracted_data)} fields"
                        )
                        all_extractions.append(
                            {"url": url, "data": extracted_data, "success": True}
                        )
                    else:
                        # Log the actual response type for debugging
                        response_type = type(response).__name__ if response else "None"
                        self.logger.warning(
                            f"❌ Failed to extract from URL {i + 1}: response_type={response_type}, has_json={hasattr(response, 'json') if response else False}"
                        )
                        all_extractions.append(
                            {
                                "url": url,
                                "data": {},
                                "success": False,
                                "error": f"Invalid response type: {response_type}",
                            }
                        )

                except asyncio.TimeoutError:
                    self.logger.warning(
                        f"⏰ Timeout extracting from URL {i + 1}: {url}"
                    )
                    all_extractions.append(
                        {"url": url, "data": {}, "success": False, "error": "timeout"}
                    )
                except Exception as exc:
                    self.logger.warning(f"❌ Error extracting from URL {i + 1}: {exc}")
                    all_extractions.append(
                        {"url": url, "data": {}, "success": False, "error": str(exc)}
                    )

            # Merge all successful extractions
            merged_data = self._merge_database_extractions(all_extractions, icp_config)

            self.logger.info(
                f"🔄 Merged data from {len([e for e in all_extractions if e['success']])} successful extractions"
            )

            return merged_data

    def _generate_database_intent_prompt(self, icp_config: Dict[str, Any]) -> str:
        """Generate dynamic intent prompt for database extraction based on ICP config."""
        intent_config = icp_config.get("intent_config", {})
        database_config = icp_config.get("database_config", {})

        # Get configurable business and listing types
        business_type = database_config.get("business_type", "business")
        listing_type = database_config.get("listing_type", "listing")

        purpose = intent_config.get("purpose", "business_opportunity_identification")
        target_action = intent_config.get("target_action", "identify_prospects")

        prompt = f"""
ENHANCED INTENT ANALYSIS FOR DATABASE {listing_type.upper()}S:

Purpose: {purpose}
Target Action: {target_action}

For each {listing_type}/{business_type} in this database, analyze:

1. BUSINESS INTENT SIGNALS for each individual {business_type}/company:
   - Look for signals specific to EACH {listing_type}, not the database site itself
   - Focus on the actual {business_type} being listed, not the listing platform

2. INDIVIDUAL {business_type.upper()} ASSESSMENT:
   - Extract unique details for each {business_type}
   - Identify decision makers for each specific {listing_type}
   - Assess business intent for each individual {business_type}

3. {listing_type.upper()}-SPECIFIC INFORMATION:
   - {business_type.capitalize()} name and location
   - Financial details and asking prices
   - Contact information for each {listing_type}
   - Broker/agent details per {listing_type}

IMPORTANT: Extract information about the individual {business_type}s being listed, not about the listing platform itself.
"""
        return prompt

    def _merge_database_extractions(
        self, extractions: List[Dict], icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Merge multiple URL extractions into a single database extraction result.

        Args:
            extractions: List of extraction results from individual URLs
            icp_config: ICP configuration

        Returns:
            Merged extraction data
        """
        merged_data = {
            "site_type": "information_database",
            "total_urls_processed": len(extractions),
            "successful_extractions": len([e for e in extractions if e["success"]]),
            "listings": [],
            "extraction_summary": {
                "urls": [e["url"] for e in extractions],
                "success_rate": len([e for e in extractions if e["success"]])
                / len(extractions)
                if extractions
                else 0,
            },
        }

        # Process each successful extraction
        for extraction in extractions:
            if not extraction["success"]:
                continue

            data = extraction.get("data", {})
            url = extraction["url"]

            # FIXED: Each URL now returns a single listing directly
            # No need to handle nested "listings" array structure
            listing = {
                "source_url": url,
                "company": data.get("company", {}),
                "contacts": data.get("contacts", []),
                "intent": data.get("intent", {}),
            }

            # Add any custom fields from the data
            custom_fields = (
                icp_config.get("database_config", {})
                .get("extraction_fields", {})
                .get("custom_fields", [])
            )
            for field in custom_fields:
                if field in data:
                    listing[field] = data[field]

            merged_data["listings"].append(listing)

        self.logger.info(
            f"📊 Merged {len(merged_data['listings'])} listings from {merged_data['successful_extractions']} successful extractions"
        )

        return merged_data

    def _get_database_extraction_schema(
        self, icp_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Get dynamically generated schema for database site extraction based on ICP config."""
        database_config = icp_config.get("database_config", {})
        extraction_fields = database_config.get("extraction_fields", {})
        field_descriptions = database_config.get("field_descriptions", {})

        # Build dynamic company schema
        company_properties = {}
        company_fields = extraction_fields.get(
            "company",
            [
                "name",
                "description",
                "industry",
                "location",  # Fallback defaults
            ],
        )

        for field in company_fields:
            field_type = "string"  # Default type
            description = field_descriptions.get(
                field, f"{field.replace('_', ' ').title()}"
            )

            # Special handling for certain field types
            if field in ["revenue", "asking_price", "employee_count"]:
                field_type = "string"
                description = field_descriptions.get(
                    field, f"{field.replace('_', ' ').title()} information"
                )
            elif field in ["founded_year", "number_of_locations"]:
                field_type = "integer"
            elif field in ["specialties", "services", "locations"]:
                company_properties[field] = {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 5,
                    "description": description,
                }
                continue

            company_properties[field] = {"type": field_type, "description": description}

        # Build dynamic contacts schema
        contacts_properties = {}
        contact_fields = extraction_fields.get(
            "contacts",
            [
                "name",
                "role",
                "email",
                "phone",  # Fallback defaults
            ],
        )

        for field in contact_fields:
            field_type = "string"
            description = field_descriptions.get(
                field, f"Contact {field.replace('_', ' ')}"
            )

            # Special handling for boolean fields
            if field.startswith("is_") or field in ["decision_maker", "owner"]:
                field_type = "boolean"
                description = field_descriptions.get(
                    field,
                    f"Whether this person is a {field.replace('is_', '').replace('_', ' ')}",
                )

            contacts_properties[field] = {
                "type": field_type,
                "description": description,
            }

        # Build custom fields schema
        custom_fields = extraction_fields.get("custom_fields", [])
        custom_properties = {}

        for field in custom_fields:
            field_type = "string"
            description = field_descriptions.get(
                field, f"Custom field: {field.replace('_', ' ').title()}"
            )

            custom_properties[field] = {"type": field_type, "description": description}

        # Build the complete dynamic schema
        listing_properties = {
            "company": {
                "type": "object",
                "properties": company_properties,
                "description": "Information about the business/company being listed",
            },
            "contacts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": contacts_properties,
                    "description": "Contact information for this listing",
                },
                "description": "All contacts associated with this listing (owners, brokers, etc.)",
            },
        }

        # Add custom fields to listing properties
        listing_properties.update(custom_properties)

        # Add intent analysis (always included)
        listing_properties["intent"] = {
            "type": "object",
            "properties": {
                "business_intent_score": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
                "intent_signals": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 5,
                },
                "intent_category": {
                    "type": "string",
                    "enum": ["high", "medium", "low"],
                },
            },
            "description": "Business intent analysis for this specific listing",
        }

        # FIXED: Return schema for a single listing, not an array of listings
        # Each URL in database mode should return one listing directly
        return {
            "type": "object",
            "properties": listing_properties,
            "description": "Individual business listing extracted from a specific URL",
        }

    def _get_database_extraction_prompt(self, icp_config: Dict[str, Any]) -> str:
        """Get dynamically generated prompt for database extraction based on ICP config."""
        database_config = icp_config.get("database_config", {})
        extraction_fields = database_config.get("extraction_fields", {})
        extraction_focus = database_config.get("extraction_focus", "business listings")
        extraction_instructions = database_config.get(
            "extraction_instructions",
            "Extract information about individual businesses being listed, not the listing website",
        )

        # Build field-specific instructions
        company_fields = extraction_fields.get("company", [])
        contact_fields = extraction_fields.get("contacts", [])
        custom_fields = extraction_fields.get("custom_fields", [])

        company_instructions = ""
        if company_fields:
            company_field_list = ", ".join(company_fields)
            company_instructions = f"""
1. COMPANY/BUSINESS INFORMATION:
   Extract these specific fields for each business: {company_field_list}
   - Focus on the actual business being listed, not the listing platform
   - Each listing represents a different business opportunity"""

        contact_instructions = ""
        if contact_fields:
            contact_field_list = ", ".join(contact_fields)
            contact_instructions = f"""
2. CONTACT INFORMATION:
   Extract these specific contact fields: {contact_field_list}
   - Distinguish between business owners and brokers/agents
   - Include all available contact methods for each person"""

        custom_instructions = ""
        if custom_fields:
            custom_field_list = ", ".join(custom_fields)
            custom_instructions = f"""
3. CUSTOM FIELDS:
   Extract these additional fields: {custom_field_list}
   - Look for field-specific information relevant to the listing type"""

        # Build the complete dynamic prompt
        prompt = f"""
You are extracting information from {extraction_focus}. Each page contains information about DIFFERENT businesses that are listed.

CRITICAL INSTRUCTION: {extraction_instructions}

For EACH business listing on the page, extract:
{company_instructions}
{contact_instructions}
{custom_instructions}

4. BUSINESS INTENT SIGNALS:
   - Look for signals indicating why each business is being listed
   - Rate the business intent for each individual business, not the website
   - Focus on decision-making signals and timeline indicators

5. LISTING ACCURACY:
   - Each listing should be treated as a separate business opportunity
   - Ensure you're extracting data about the businesses being sold/listed
   - Do not extract information about the listing platform itself

EXTRACTION FOCUS: {extraction_focus}

Remember: Extract unique, valuable information about each individual business opportunity.
"""

        return prompt

    def _process_database_extracted_data(
        self,
        record: Dict[str, Any],
        extracted_data: Dict[str, Any],
        icp_config: Dict[str, Any],
    ) -> None:
        """
        Process database extraction data and populate record fields.

        For database sites, we need to handle multiple listings.
        This method will take the first/best listing as the primary company data.

        Args:
            record: Lead record to populate
            extracted_data: Database extraction data with listings
            icp_config: ICP configuration
        """
        listings = extracted_data.get("listings", [])

        if not listings:
            self.logger.warning("⚠️ Database extraction returned no listings")
            # Set minimal data to indicate this was a database site
            record["site_type"] = "information_database"
            record["extraction_summary"] = extracted_data.get("extraction_summary", {})
            return

        # Find the listing that matches this record's specific URL
        record_url = record.get("provenance", {}).get("specific_url")
        primary_listing = self._select_listing_for_url(listings, record_url, icp_config)

        if not primary_listing:
            # Fallback to first listing if no URL match found
            primary_listing = listings[0]
            self.logger.warning(
                f"⚠️ No listing found for URL {record_url}, using first listing as fallback"
            )
        else:
            self.logger.info(
                f"✅ Found matching listing for URL {record_url}: {primary_listing.get('listing_id', 'unknown')}"
            )

        self.logger.info(
            f"📊 Processing database extraction: {len(listings)} listings found, using listing {primary_listing.get('listing_id', 'unknown')}"
        )

        # Process company data from the primary listing
        company_data = primary_listing.get("company", {})
        if "company" not in record:
            record["company"] = {}

        company = record["company"]

        # Populate basic company fields
        company["name"] = company_data.get("name")
        company["description"] = company_data.get("description")
        company["industry"] = company_data.get("industry", "")
        company["sub_industry"] = company_data.get("sub_industry", "")
        company["hq_location"] = company_data.get("location") or company_data.get(
            "hq_location"
        )
        
        # CRITICAL: Infer sub_industry if missing (required field)
        if not company["sub_industry"] and company["industry"]:
            # Fallback: Use industry value for database extractions
            company["sub_industry"] = company["industry"]
            self.logger.info(f"💡 Database extraction: using industry as sub_industry: {company['sub_industry']}")

        # Apply configurable field mappings
        self._apply_field_mappings(company, company_data, icp_config)

        # Add database metadata
        record["site_type"] = "information_database"
        record["source_url"] = primary_listing.get("source_url")
        record["total_listings_found"] = len(listings)
        record["extraction_summary"] = extracted_data.get("extraction_summary", {})

        # Process contacts from the primary listing
        contacts_data = primary_listing.get("contacts", [])
        
        # CRITICAL: Add page_text for ICP validation (evidence requirement)
        # Build evidence from company description + contact names/titles
        evidence_parts = []
        if company_data.get("description"):
            evidence_parts.append(company_data["description"])
        if contacts_data:
            for contact in contacts_data[:3]:  # First 3 contacts for evidence
                name = contact.get("name", "")
                role = contact.get("role", "")
                if name and role:
                    evidence_parts.append(f"{name} - {role}")
        
        page_text = ". ".join(evidence_parts) if evidence_parts else ""
        
        # Add to extraction_metadata for ICP validator
        if "extraction_metadata" not in record:
            record["extraction_metadata"] = {}
        record["extraction_metadata"]["page_text"] = page_text
        
        # Log evidence capture for debugging
        if len(page_text) >= 50:
            self.logger.info(f"✅ Evidence captured for ICP validation: {len(page_text)} chars")
        else:
            self.logger.warning(f"⚠️ Insufficient evidence: {len(page_text)} chars < 50 required")
        if contacts_data:
            if "contacts" not in record:
                record["contacts"] = []

            for contact_data in contacts_data:
                # Classify seniority using exact role text (no rewriting)
                role = contact_data.get("role", "")
                try:
                    from src.seniority_classifier import classify_seniority
                    seniority_level = classify_seniority(role) if role else "unknown"
                except Exception:
                    seniority_level = "unknown"
                
                contact = {
                    "contact_id": f"db_{len(record['contacts']) + 1}",
                    "full_name": contact_data.get("name"),
                    "role": role,
                    "department": None,
                    "seniority": seniority_level,
                    "location": None,
                    "linkedin": None,
                    "decision_maker": contact_data.get("is_owner", False)
                    or contact_data.get("decision_maker", False),
                }

                # Only add email field if we have a valid email
                email = contact_data.get("email")
                if email and email != "null" and email.strip():
                    contact["email"] = email.lower()

                # Only add phone field if we have a valid phone number
                phone = contact_data.get("phone")
                if phone and phone != "null" and phone.strip():
                    contact["phone"] = phone

                record["contacts"].append(contact)

            # Set best contact (first one for now)
            if record["contacts"]:
                record["best_contact_id"] = record["contacts"][0]["contact_id"]
        # Note: If no contacts found in listing, that's expected - not all listings have contact data

        # Process intent data
        intent_data = primary_listing.get("intent", {})
        if intent_data:
            if "company" not in record:
                record["company"] = {}
            if "intent" not in record["company"]:
                record["company"]["intent"] = {}

            record["company"]["intent"].update(
                {
                    "business_intent_score": intent_data.get(
                        "business_intent_score", 0.5
                    ),
                    "intent_signals": intent_data.get("intent_signals", []),
                    "intent_category": intent_data.get("intent_category", "medium"),
                }
            )

        # Add custom fields from the listing
        custom_fields = (
            icp_config.get("database_config", {})
            .get("extraction_fields", {})
            .get("custom_fields", [])
        )
        for field in custom_fields:
            if field in primary_listing:
                record[field] = primary_listing[field]

        self.logger.info(
            f"✅ Processed database listing: {company.get('name', 'Unknown')} with {len(record.get('contacts', []))} contacts"
        )

    def _process_extracted_data(
        self,
        record: Dict[str, Any],
        extracted_data: Dict[str, Any],
        icp_config: Dict[str, Any],
    ) -> None:
        """
        Process extracted data and populate record fields.

        Args:
            record: Lead record to populate
            extracted_data: Data extracted from Firecrawl
            icp_config: ICP configuration
        """

        # Check if this is database extraction with listings
        if (
            extracted_data.get("site_type") == "information_database"
            and "listings" in extracted_data
        ):
            self._process_database_extracted_data(record, extracted_data, icp_config)
            return

            # Process single company data (existing logic)
        company_data = extracted_data.get("company", {})
        if "company" not in record:
            record["company"] = {}

        company = record["company"]

        # Populate basic company fields
        company["name"] = company_data.get("name")
        company["description"] = company_data.get("description")
        company["industry"] = company_data.get("industry")
        company["sub_industry"] = company_data.get("sub_industry")
        company["hq_location"] = company_data.get("hq_location")
        
        # CRITICAL: Infer sub_industry if missing (required field)
        if not company["sub_industry"] and company["industry"]:
            # Fallback: Use specialties or description to infer sub-industry
            specialties = company_data.get("specialties", [])
            description = company.get("description", "")
            
            if specialties and len(specialties) > 0:
                # Use first specialty as sub-industry
                company["sub_industry"] = specialties[0]
                self.logger.info(f"💡 Inferred sub_industry from specialties: {company['sub_industry']}")
            elif description:
                # Extract key terms from description as sub-industry
                # For now, use first significant phrase or just copy industry
                company["sub_industry"] = company["industry"]
                self.logger.info(f"💡 Using industry as sub_industry fallback: {company['sub_industry']}")
            else:
                # Last resort: use industry value
                company["sub_industry"] = company["industry"]
                self.logger.warning(f"⚠️ No sub_industry data - using industry as fallback")

        # New comprehensive company fields
        company["number_of_locations"] = company_data.get("number_of_locations")

        # Handle new locations_summary structure (cost optimized)
        locations_summary = company_data.get("locations_summary", {})
        if locations_summary:
            company[
                "locations"
            ] = []  # Initialize empty array for backward compatibility

            # Extract primary location if available
            primary_location = locations_summary.get("primary_location", {})
            if primary_location:
                company["locations"].append(
                    {
                        "address": f"{primary_location.get('city', '')}, {primary_location.get('state', '')}, {primary_location.get('country', '')}",
                        "city": primary_location.get("city"),
                        "state": primary_location.get("state"),
                        "country": primary_location.get("country"),
                        "is_primary": True,
                    }
                )

            # Add representative locations as simple strings
            representative_locations = locations_summary.get(
                "representative_locations", []
            )
            for city in representative_locations[:3]:  # Limit to 3 for cost control
                company["locations"].append(city)

        # Handle string "null" values from LLM extraction
        def clean_null_string(value):
            return None if value == "null" else value

        # Enhanced function to handle founded_year specifically
        def clean_founded_year(value):
            if value == "null" or value is None:
                return None
            try:
                # Try to convert to integer
                year = int(value)
                # Validate year range (1800-2030 as per schema)
                if 1800 <= year <= 2030:
                    return year
                else:
                    return None  # Out of range
            except (ValueError, TypeError):
                # If it's not a valid integer, return None
                return None

        company["founded_year"] = clean_founded_year(company_data.get("founded_year"))
        company["employee_count"] = clean_null_string(
            company_data.get("employee_count")
        )
        company["revenue_range"] = clean_null_string(company_data.get("revenue_range"))
        company["ownership_type"] = clean_null_string(
            company_data.get("ownership_type")
        )
        company["company_type"] = clean_null_string(company_data.get("company_type"))
        company["specialties"] = company_data.get("specialties", [])
        company["tech_stack"] = company_data.get("tech_stack", [])

        # Intent analysis fields
        intent_data = company_data.get("intent", {})
        if intent_data:
            # Enhanced intent processing with better defaults
            business_intent_score = intent_data.get("business_intent_score")
            intent_signals = intent_data.get("intent_signals", [])
            intent_category = intent_data.get("intent_category")
            timeline_indicator = intent_data.get("timeline_indicator")
            decision_maker_intent = intent_data.get("decision_maker_intent")

            # Set defaults if missing
            if business_intent_score is None:
                business_intent_score = (
                    icp_config.get("intent_config", {})
                    .get("scoring_rules", {})
                    .get("base_score", 0.5)
                )

        # CRITICAL FIX: Process team_members for single company sites
        # This ensures contacts are extracted from team_members even for non-database sites
        if extracted_data.get("team_members"):
            self._process_database_extracted_data(record, extracted_data, icp_config)

            if not intent_signals:
                intent_signals = ["No specific intent signals found during analysis"]

            if not intent_category:
                if business_intent_score >= 0.7:
                    intent_category = "high"
                elif business_intent_score >= 0.5:
                    intent_category = "medium"
                else:
                    intent_category = "low"

            company["intent"] = {
                "business_intent_score": business_intent_score,
                "intent_signals": intent_signals,
                "intent_category": intent_category,
                "timeline_indicator": timeline_indicator or "Timeline unclear",
                "decision_maker_intent": decision_maker_intent
                or "No specific decision maker statements found",
            }
        else:
            # Fallback intent data when Firecrawl doesn't extract intent
            base_score = (
                icp_config.get("intent_config", {})
                .get("scoring_rules", {})
                .get("base_score", 0.5)
            )
            company["intent"] = {
                "business_intent_score": base_score,
                "intent_signals": ["Intent analysis not performed - no data extracted"],
                "intent_category": "unknown",
                "timeline_indicator": "Timeline unclear",
                "decision_maker_intent": "No decision maker intent data available",
            }

        # Contact information fields
        company["emails"] = company_data.get("emails", [])
        company["phone_numbers"] = company_data.get("phone_numbers", [])

        # Initialize company structures
        if "socials" not in company:
            company["socials"] = {
                "linkedin": None,
                "github": None,
                "twitter": None,
                "telegram": None,
                "instagram": None,
                "facebook": None,
                "youtube": None,
            }

        # Handle social media links
        socials_data = company_data.get("socials", {})

        # Handle LinkedIn
        linkedin_url = socials_data.get("linkedin")
        if linkedin_url:
            link_type, slug = canonicalize_linkedin(linkedin_url)
            if link_type == "company":
                company["socials"]["linkedin"] = (
                    f"https://www.linkedin.com/company/{slug}"
                )
            elif link_type == "in":
                # This is a person, not company - skip
                pass

        # Handle other social platforms
        for platform in ["twitter", "facebook", "github", "instagram", "youtube"]:
            if socials_data.get(platform):
                company["socials"][platform] = socials_data[platform]

        company["careers_url"] = company_data.get("careers_url")
        company["blog_url"] = company_data.get("blog_url")

        # Add evidence URLs
        if "evidence_urls" not in company:
            company["evidence_urls"] = []

        # Add the crawled URL as evidence
        domain = record.get("domain", "")
        if domain:
            company["evidence_urls"].append(f"https://{domain}")

        # Calculate crawl score based on processed data
        self._validate_icp_fit(record, icp_config)

        # Process contacts from team_members (new schema) or employees (legacy)
        team_members = extracted_data.get("team_members", [])
        employees = extracted_data.get("employees", [])  # Legacy support
        all_members = team_members + employees  # Combine both sources
        contacts = []
        
        # VERIFY_MODE: Track drop reasons for diagnostics
        drop_reasons = {} if VERIFY_MODE else None

        for idx, member in enumerate(all_members):
            try:
                # Handle both new and legacy field names
                full_name = member.get("name") or member.get("full_name")
                role = member.get("role")
                department = member.get("department")
                linkedin = member.get("linkedin")
                email = member.get("email")
                phone = member.get("phone")
                decision_maker = member.get("decision_maker", False)
                location = member.get("location")

                # Skip invalid or placeholder contacts
                # In VERIFY_MODE, relax validation: only require name+role
                if VERIFY_MODE:
                    if not full_name:
                        if drop_reasons is not None:
                            drop_reasons["missing_name"] = drop_reasons.get("missing_name", 0) + 1
                            self.logger.info(f"   ❌ DROPPED member[{idx}]: missing_name")
                        continue
                    if not role:
                        if drop_reasons is not None:
                            drop_reasons["missing_role"] = drop_reasons.get("missing_role", 0) + 1
                            self.logger.info(f"   ❌ DROPPED member[{idx}]: missing_role (name={full_name})")
                        continue
                else:
                    if not full_name or not role or full_name == "not specified" or role == "not specified":
                        if drop_reasons is not None and not full_name:
                            drop_reasons["missing_name"] = drop_reasons.get("missing_name", 0) + 1
                        elif drop_reasons is not None and not role:
                            drop_reasons["missing_role"] = drop_reasons.get("missing_role", 0) + 1
                        elif drop_reasons is not None:
                            drop_reasons["placeholder_value"] = drop_reasons.get("placeholder_value", 0) + 1
                        continue

                # STRICT EXTRACTION: Preserve original extracted values
                # Normalize only for contact ID generation (deduplication), but preserve originals
                normalized_name = normalize_text(full_name)  # For deduplication only
                normalized_role = normalize_text(role)  # For deduplication only

                # Generate contact ID (normalization needed for deduplication)
                contact_id = generate_contact_id(
                    domain, normalized_name, normalized_role, linkedin or ""
                )

                # Check if contact already exists
                existing_contact = next(
                    (c for c in contacts if c.get("contact_id") == contact_id), None
                )

                if existing_contact:
                    # Update existing contact with new information (preserve originals)
                    if email and not existing_contact.get("email"):
                        existing_contact["email"] = email.lower() if email else None
                    if linkedin and not existing_contact.get("linkedin"):
                        existing_contact["linkedin"] = linkedin
                    if VERIFY_MODE and drop_reasons is not None:
                        drop_reasons["duplicate_contact"] = drop_reasons.get("duplicate_contact", 0) + 1
                        self.logger.info(f"   ⚠️  DUPLICATE member[{idx}]: {full_name} - {role}")
                    continue

                # Classify seniority using exact role text (no rewriting)
                try:
                    from src.seniority_classifier import classify_seniority
                    seniority_level = classify_seniority(role)
                except Exception:
                    seniority_level = "unknown"

                # Create new contact - use ORIGINAL extracted values, not normalized
                # Prefer person-specific profile link when available
                profile_url = (
                    member.get("profile_url")
                    or member.get("profile_link")
                    or member.get("url")
                    or member.get("href")
                    or member.get("linkedin")
                )

                contact = {
                    "contact_id": contact_id,
                    "full_name": full_name,  # Original extracted value
                    "role": role,  # Original extracted value
                    "department": department,  # Use extracted department
                    "seniority": seniority_level,  # Classified from exact role text
                    "role_priority": None,
                    "email": email.lower() if email and email != "null" else None,
                    "email_confidence": None,
                    "email_status": ["unknown"],
                    "email_source": None,
                    "linkedin": None,
                    "other_links": [],
                    "evidence_urls": [],
                    "decision_maker": decision_maker,  # New field from expanded schema
                    "location": location,  # New field from expanded schema
                }

                # Person section evidence captured at extraction time
                section_text = member.get("source_text_snippet")
                if section_text:
                    normalized_section = re.sub(r"\s+", " ", section_text.strip())
                    section_hash = hashlib.sha256(normalized_section.encode()).hexdigest()
                    # Expand source_excerpt to 200-400 chars for better evidence
                    excerpt_text = section_text.strip()
                    if len(excerpt_text) < 200 and member.get("source_excerpt"):
                        # Use longer source_excerpt if available from extraction
                        full_excerpt = member.get("source_excerpt", "").strip()
                        if len(full_excerpt) > len(excerpt_text):
                            excerpt_text = full_excerpt[:400]
                    contact["source_excerpt"] = excerpt_text
                    contact["section_text_hash"] = section_hash
                    contact["source_retrieved_at"] = datetime.now(timezone.utc).isoformat()
                    contact["source_locator"] = member.get("source_locator") or f"team_member[{idx}]"
                    contact["provenance_evidence"] = {
                        "source_url": profile_url or record.get("source_url"),
                        "source_excerpt": contact["source_excerpt"],
                        "source_locator": contact["source_locator"],
                        "source_retrieved_at": contact["source_retrieved_at"],
                        "source_section_hash": section_hash,
                    }

                if email:
                    email_in_section = bool(
                        section_text
                        and email
                        and re.search(re.escape(email), section_text, re.IGNORECASE)
                    )
                    email_source_flag = "ON_PAGE" if email_in_section else "INFERRED"
                    email_found_in_source = email_in_section
                else:
                    email_source_flag = "UNKNOWN"
                    email_found_in_source = None

                if not contact.get("source_url"):
                    contact["source_url"] = profile_url or record.get("source_url")
                contact["email_source"] = email_source_flag
                contact["email_found_in_source"] = email_found_in_source
                contact["email_source_url"] = contact.get("source_url") or record.get("source_url")
                if "provenance_evidence" in contact:
                    contact["provenance_evidence"]["email_source"] = email_source_flag
                    contact["provenance_evidence"]["email_found_in_source"] = email_found_in_source
                    contact["provenance_evidence"]["email_source_url"] = contact["email_source_url"]

                # Only add phone field if we have a valid phone number
                # Convert string "null" to actual None
                if phone == "null":
                    phone = None
                if phone and phone.strip():
                    contact["phone"] = phone

                # Handle LinkedIn
                if linkedin:
                    link_type, slug = canonicalize_linkedin(linkedin)
                    if link_type == "in":
                        contact["linkedin"] = f"/in/{slug}"
                    elif link_type == "company":
                        # This is a company page, not a person - skip
                        if VERIFY_MODE and drop_reasons is not None:
                            drop_reasons["linkedin_company_page"] = drop_reasons.get("linkedin_company_page", 0) + 1
                            self.logger.info(f"   ❌ DROPPED member[{idx}]: linkedin_company_page (name={full_name}, linkedin={linkedin})")
                        continue

                # Classify seniority using exact role text (no rewriting)
                try:
                    from src.seniority_classifier import classify_seniority
                    contact["seniority"] = classify_seniority(role)
                except Exception:
                    contact["seniority"] = "unknown"

                role_priority_config = icp_config.get("role_priority", {})
                contact["role_priority"] = get_role_priority(role, role_priority_config)

                # Add evidence URLs
                if domain:
                    contact["evidence_urls"].append(f"https://{domain}")

                contacts.append(contact)
                
                # VERIFY_MODE: Log accepted contact
                if VERIFY_MODE:
                    self.logger.info(
                        f"   ✅ ACCEPTED member[{idx}]: {full_name} - {role} (email={email or 'N/A'}, linkedin={contact.get('linkedin') or 'N/A'})"
                    )
            except Exception as e:
                self.logger.warning(f"Skipping member[{idx}] due to parse error: {str(e)[:120]}")
                if VERIFY_MODE and drop_reasons is not None:
                    drop_reasons["parse_error"] = drop_reasons.get("parse_error", 0) + 1

        # Summary log for member parsing
        try:
            self.logger.info(
                f"👥 Contacts parsed: domain={domain}, team_members_in={len(all_members)}, contacts_out={len(contacts)}"
            )
            
            # VERIFY_MODE: Log drop reason breakdown
            if VERIFY_MODE and drop_reasons and len(all_members) > 0:
                total_dropped = sum(drop_reasons.values())
                if total_dropped > 0:
                    reason_summary = ", ".join([f"{k}={v}" for k, v in sorted(drop_reasons.items())])
                    self.logger.info(
                        f"   📊 Drop breakdown: {total_dropped} dropped ({reason_summary})"
                    )
        except Exception:
            pass

        # Deterministic per-epoch shuffle of contacts to reduce ordering repetition
        try:
            current_block = int(os.environ.get("LEADPOET_CURRENT_BLOCK", 0))
            epoch = current_block // 360 if current_block > 0 else 0
        except Exception:
            epoch_minutes = int(icp_config.get("seed_rotation", {}).get("epoch_minutes", 60))
            epoch = int(time.time() // (epoch_minutes * 60))
        import random as _random
        _rng = _random.Random(epoch + hash(domain))
        _rng.shuffle(contacts)
        self.logger.info(f"🔁 Contact order shuffled: domain={domain}, epoch={epoch}, count={len(contacts)}, method=deterministic_epoch")

        # Update record with contacts
        record["contacts"] = contacts
        if contacts:
            record["best_contact_id"] = contacts[0]["contact_id"]

        # Perform ICP validation
        self._validate_icp_fit(record, icp_config)

    def _check_company_requirements(
        self, record: Dict[str, Any], required_fields: List[str]
    ) -> bool:
        """
        Check if company meets required field requirements.

        Args:
            record: Lead record
            required_fields: List of required company fields

        Returns:
            True if all required fields are satisfied
        """
        if not required_fields:
            return True

        company = record.get("company", {})

        for field in required_fields:
            value = company.get(field)
            if not value:
                return False

        return True

    def _validate_icp_fit(
        self, record: Dict[str, Any], icp_config: Dict[str, Any]
    ) -> None:
        """
        Validate ICP fit based on crawled data.

        Args:
            record: Lead record to validate
            icp_config: ICP configuration
        """
        # This is a simplified ICP validation
        # In practice, this would use more sophisticated logic based on company data

        company = record.get("company", {})
        contacts = record.get("contacts", [])

        # More permissive scoring - pass by default unless clear ICP violations
        score = 0.5  # Start with a passing score
        reasons = ["Basic company information available"]

        # Bonus points for additional data
        if company.get("name"):
            score += 0.1
            reasons.append("Company name available")

        if company.get("description"):
            score += 0.05
            reasons.append("Company description available")

        if company.get("industry"):
            score += 0.1
            reasons.append("Industry information available")

        if company.get("hq_location"):
            score += 0.1
            reasons.append("Location information available")

        # New comprehensive data fields
        if company.get("number_of_locations"):
            score += 0.1
            reasons.append("Location count available")

        if company.get("locations") and len(company["locations"]) > 0:
            score += 0.1
            reasons.append(
                f"Detailed location data available ({len(company['locations'])} locations)"
            )

        if company.get("founded_year"):
            score += 0.05
            reasons.append("Founded year available")

        if company.get("employee_count"):
            score += 0.05
            reasons.append("Employee count available")

        if company.get("ownership_type"):
            score += 0.05
            reasons.append("Ownership type available")

        if company.get("emails") and len(company["emails"]) > 0:
            score += 0.1
            reasons.append(
                f"Company emails available ({len(company['emails'])} emails)"
            )

        if company.get("phone_numbers") and len(company["phone_numbers"]) > 0:
            score += 0.05
            reasons.append(
                f"Company phone numbers available ({len(company['phone_numbers'])} numbers)"
            )

        # Intent analysis scoring (high priority for business intelligence)
        if company.get("intent", {}).get("business_intent_score"):
            intent_score = company["intent"]["business_intent_score"]
            if intent_score >= 0.7:
                score += 0.3
                reasons.append(f"High business intent score: {intent_score:.2f}")
            elif intent_score >= 0.5:
                score += 0.2
                reasons.append(f"Medium business intent score: {intent_score:.2f}")
            elif intent_score >= 0.3:
                score += 0.1
                reasons.append(f"Low business intent score: {intent_score:.2f}")

            # Add specific intent signals
            intent_signals = company.get("intent", {}).get("intent_signals", [])
            if intent_signals:
                reasons.append(f"Intent signals found: {', '.join(intent_signals[:3])}")

        if company.get("socials"):
            social_count = sum(1 for v in company["socials"].values() if v)
            if social_count > 0:
                score += 0.05
                reasons.append(
                    f"Social media profiles available ({social_count} platforms)"
                )

        if contacts:
            score += 0.2
            reasons.append(f"Found {len(contacts)} contacts")

            # High-quality contacts (with email) are more valuable
            contacts_with_email = sum(1 for c in contacts if c.get("email"))
            if contacts_with_email > 0:
                score += 0.1
                reasons.append(f"{contacts_with_email} contacts have email addresses")

            # Decision makers are especially valuable
            decision_makers = sum(1 for c in contacts if c.get("decision_maker"))
            if decision_makers > 0:
                score += 0.1
                reasons.append(f"{decision_makers} decision makers identified")

        # Cap score at 1.0
        score = min(score, 1.0)

        # Update record
        if "icp" not in record:
            record["icp"] = {}

        record["icp"]["crawl_score"] = round4(score)
        record["icp"]["crawl_reason"] = (
            "; ".join(reasons) if reasons else "No specific reasons"
        )

    def _build_metrics(
        self,
        count_in: int,
        count_out: int,
        duration_ms: int,
        cache_hit_rate: Optional[float] = None,
        pass_rate: Optional[float] = None,
        cost_usd: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """
        Build metrics structure for tool output.

        Args:
            count_in: Number of input records
            count_out: Number of output records
            duration_ms: Tool runtime in milliseconds
            cache_hit_rate: Cache hit rate (0.0 to 1.0)
            pass_rate: Pass rate (0.0 to 1.0)
            cost_usd: Cost breakdown by stage

        Returns:
            Metrics dictionary
        """
        metrics = {
            "count_in": count_in,
            "count_out": count_out,
            "duration_ms": duration_ms,
            "cache_hit_rate": round4(cache_hit_rate)
            if cache_hit_rate is not None
            else None,
            "pass_rate": round4(pass_rate) if pass_rate is not None else None,
            "cost_usd": {
                "domain": 0.0,
                "crawl": round4(cost_usd.get("crawl", 0.0)) if cost_usd else 0.0,
                "enrich": 0.0,
                "total": round4(cost_usd.get("crawl", 0.0)) if cost_usd else 0.0,
            },
        }

        return metrics


# ============================================================================
# CLI Interface
# ============================================================================


def main():
    """CLI entry point for the crawl tool."""
    import sys

    try:
        # Read JSON from stdin
        input_data = sys.stdin.read()
        payload = json.loads(input_data)

        # Create tool instance
        tool = CrawlTool()

        # Run tool
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(tool.run(payload))
        loop.close()

        # Write JSON to stdout
        json.dump(result, sys.stdout)

    except json.JSONDecodeError as exc:
        error_result = {
            "data": {"lead_records": []},
            "errors": [
                {
                    "code": "SCHEMA_VALIDATION",
                    "message": f"Invalid JSON input: {exc}",
                    "tool": TOOL_NAME,
                    "retryable": False,
                }
            ],
            "metrics": {
                "count_in": 0,
                "count_out": 0,
                "duration_ms": 0,
                "cache_hit_rate": None,
                "pass_rate": None,
                "cost_usd": {"domain": 0.0, "crawl": 0.0, "enrich": 0.0, "total": 0.0},
            },
        }
        json.dump(error_result, sys.stdout)
        sys.exit(1)
    except Exception as exc:
        error_result = {
            "data": {"lead_records": []},
            "errors": [
                {
                    "code": "UNKNOWN",
                    "message": f"Fatal error: {exc}",
                    "tool": TOOL_NAME,
                    "retryable": False,
                }
            ],
            "metrics": {
                "count_in": 0,
                "count_out": 0,
                "duration_ms": 0,
                "cache_hit_rate": None,
                "pass_rate": None,
                "cost_usd": {"domain": 0.0, "crawl": 0.0, "enrich": 0.0, "total": 0.0},
            },
        }
        json.dump(error_result, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
