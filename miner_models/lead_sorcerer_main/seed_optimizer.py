"""
Seed URL Optimizer for LeadPoet Miner

Implements validator-aware seed selection with epoch-based rotation.
"""

import json
from typing import List, Dict, Any
from pathlib import Path


# Validator archetype profiles based on historical scoring patterns
VALIDATOR_PROFILES = {
    "growth": {
        "smb": 1.0,
        "hiring_signals": 0.8,
        "funding_signals": 0.7,
        "enterprise": 0.2,
    },
    "vertical": {
        "health": 1.0,
        "legal": 1.0,
        "real_estate": 0.9,
        "finance": 0.8,
        "smb": 0.6,
    },
    "enterprise": {
        "enterprise": 1.0,
        "smb": 0.3,
    },
}

# Default validator profile (growth-focused = most common)
DEFAULT_PROFILE = "growth"


def select_seeds_for_epoch(
    seeds: List[str], 
    epoch: int, 
    per_epoch: int = 5
) -> List[str]:
    """
    Select seeds deterministically based on epoch number.
    
    Args:
        seeds: Full list of seed URLs
        epoch: Current epoch number (block // 360)
        per_epoch: Number of seeds to select per epoch
        
    Returns:
        List of selected seed URLs for this epoch
    """
    if not seeds:
        return []
    
    total = len(seeds)
    if total <= per_epoch:
        return seeds
    
    # Deterministic rotation based on epoch
    start = (epoch * per_epoch) % total
    end = start + per_epoch
    
    # Handle wrap-around
    if end <= total:
        return seeds[start:end]
    else:
        return seeds[start:] + seeds[:end - total]


def score_seed(
    seed_url: str, 
    seed_metadata: Dict[str, Any], 
    validator_profile: str = DEFAULT_PROFILE
) -> float:
    """
    Score a seed URL based on validator profile preferences.
    
    Args:
        seed_url: The seed URL
        seed_metadata: Metadata dict with 'size', 'industry', 'intent_bias' keys
        validator_profile: Validator archetype ('growth', 'vertical', 'enterprise')
        
    Returns:
        Score between 0.0 and 2.0 (higher is better)
    """
    score = 0.5  # Base score
    
    profile = VALIDATOR_PROFILES.get(validator_profile, {})
    
    # Add size bonus
    size = seed_metadata.get("size", "").lower()
    score += profile.get(size, 0)
    
    # Add industry bonus
    industry = seed_metadata.get("industry", "").lower()
    score += profile.get(industry, 0)
    
    # Add intent bias bonus
    intent_bias = seed_metadata.get("intent_bias", "").lower()
    score += profile.get(intent_bias, 0) * 0.5
    
    return min(score, 2.0)


def weighted_seed_selection(
    seeds_with_metadata: List[Dict[str, Any]],
    validator_profile: str = DEFAULT_PROFILE,
    top_n: int = 5
) -> List[str]:
    """
    Select top N seeds weighted by validator profile.
    
    Args:
        seeds_with_metadata: List of dicts with 'url' and metadata keys
        validator_profile: Validator archetype
        top_n: Number of seeds to select
        
    Returns:
        List of top-scored seed URLs
    """
    if not seeds_with_metadata:
        return []
    
    # Score each seed
    scored = [
        (seed["url"], score_seed(seed["url"], seed, validator_profile))
        for seed in seeds_with_metadata
    ]
    
    # Sort by score descending
    scored.sort(key=lambda x: x[1], reverse=True)
    
    # Return top N URLs
    return [url for url, _ in scored[:top_n]]


def enrich_seeds_with_metadata(seed_urls: List[str]) -> List[Dict[str, Any]]:
    """
    Enrich seed URLs with metadata for scoring.
    
    This is a heuristic-based enrichment. In production, you might load
    this from a JSON file or database.
    
    Args:
        seed_urls: List of seed URLs
        
    Returns:
        List of dicts with url, size, industry, intent_bias
    """
    enriched = []
    
    for url in seed_urls:
        # Extract domain
        domain = url.replace("https://", "").replace("http://", "").split("/")[0]
        
        # Heuristic classification (can be refined with actual data)
        metadata = {
            "url": url,
            "size": "smb",  # Default assumption for our 100-URL list
            "industry": "saas",  # Default
            "intent_bias": "growth",  # Default
        }
        
        # Industry heuristics
        domain_lower = domain.lower()
        if any(x in domain_lower for x in ["legal", "law", "clio", "lawmatics", "filevine"]):
            metadata["industry"] = "legal"
        elif any(x in domain_lower for x in ["health", "care", "medical", "clinical"]):
            metadata["industry"] = "health"
        elif any(x in domain_lower for x in ["finance", "pay", "charge", "money", "pilot", "mercury"]):
            metadata["industry"] = "finance"
        elif any(x in domain_lower for x in ["real", "estate", "property", "jobber", "toast"]):
            metadata["industry"] = "real_estate"
        elif any(x in domain_lower for x in ["hr", "hire", "breezy", "workable", "greenhouse"]):
            metadata["industry"] = "hr"
        elif any(x in domain_lower for x in ["sales", "crm", "close", "pipedrive"]):
            metadata["industry"] = "sales"
        elif any(x in domain_lower for x in ["market", "campaign", "customer.io"]):
            metadata["industry"] = "marketing"
        
        # Intent bias heuristics (hiring pages, growth indicators)
        if any(x in domain_lower for x in ["hire", "career", "breezy", "workable", "greenhouse"]):
            metadata["intent_bias"] = "hiring_signals"
        
        enriched.append(metadata)
    
    return enriched
