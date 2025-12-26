"""
Lead Pre-Scorer for LeadPoet Miner

Implements comprehensive lead quality scoring before gateway submission.
"""

import re
from typing import Dict, Any


# Final submission threshold (0.0 - 1.0)
FINAL_THRESHOLD = 0.55

# Free email domains to penalize
FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", 
    "aol.com", "icloud.com", "mail.com", "protonmail.com"
}

# High-value roles
HIGH_VALUE_ROLES = {
    "ceo", "founder", "owner", "president", "chief executive",
    "managing director", "principal", "co-founder"
}

# Medium-value roles
MEDIUM_VALUE_ROLES = {
    "vp", "vice president", "director", "head of", "lead",
    "manager", "cto", "cfo", "coo", "cmo"
}


def prescore_lead(lead: Dict[str, Any]) -> float:
    """
    Calculate comprehensive lead quality score.
    
    Scoring breakdown:
    - Company info: 0.3 max
    - Contact quality: 0.4 max
    - Role value: 0.3 max
    - Intent signals: 0.2 bonus
    
    Args:
        lead: Lead dictionary with company and contact fields
        
    Returns:
        Score between 0.0 and 1.0+ (can exceed 1.0 with bonuses)
    """
    score = 0.0
    
    # ========================================
    # Company Checks (0.3 max)
    # ========================================
    
    # Has industry (0.1)
    industry = lead.get("industry", "").strip()
    if industry and industry.lower() not in ["unknown", "n/a", ""]:
        score += 0.1
    
    # Has sub_industry (0.05)
    sub_industry = lead.get("sub_industry", "").strip()
    if sub_industry and sub_industry.lower() not in ["unknown", "n/a", ""]:
        score += 0.05
    
    # Has website (0.1)
    website = lead.get("website", "").strip()
    if website and website.startswith("http"):
        score += 0.1
    
    # Has region/location (0.05)
    region = lead.get("region", "").strip()
    if region:
        score += 0.05
    
    # ========================================
    # Contact Quality (0.4 max)
    # ========================================
    
    # Has valid email (0.15)
    email = lead.get("email", "").strip().lower()
    if email and "@" in email:
        score += 0.15
        
        # Business email bonus (0.1)
        domain = email.split("@")[1] if "@" in email else ""
        if domain and domain not in FREE_EMAIL_DOMAINS:
            score += 0.1
    
    # Has full name with first and last (0.1)
    full_name = lead.get("full_name", "").strip()
    first = lead.get("first", "").strip()
    last = lead.get("last", "").strip()
    if full_name and len(full_name.split()) >= 2:
        score += 0.05
    if first and last:
        score += 0.05
    
    # Has LinkedIn (0.05)
    linkedin = lead.get("linkedin", "").strip()
    if linkedin and "linkedin.com" in linkedin:
        score += 0.05
    
    # ========================================
    # Role Value (0.3 max)
    # ========================================
    
    role = (lead.get("role") or "").lower().strip()
    
    # High-value role (0.3)
    if any(hvr in role for hvr in HIGH_VALUE_ROLES):
        score += 0.3
    # Medium-value role (0.15)
    elif any(mvr in role for mvr in MEDIUM_VALUE_ROLES):
        score += 0.15
    # Has any role (0.05)
    elif role:
        score += 0.05
    
    # ========================================
    # Intent Signals (0.2 bonus)
    # ========================================
    
    intent_score = lead.get("intent_score", 0)
    if isinstance(intent_score, (int, float)):
        if intent_score >= 0.8:
            score += 0.2
        elif intent_score >= 0.6:
            score += 0.15
        elif intent_score >= 0.4:
            score += 0.1
    
    # Check for growth signals in description
    description = lead.get("description", "").lower()
    growth_signals = [
        "hiring", "growing", "expanding", "funding", "series a", "series b",
        "we're hiring", "join our team", "careers"
    ]
    if any(sig in description for sig in growth_signals):
        score += 0.05
    
    # ========================================
    # Penalties
    # ========================================
    
    # Generic/placeholder email penalty
    if email:
        generic_patterns = ["info@", "contact@", "sales@", "support@", "hello@"]
        if any(pattern in email for pattern in generic_patterns):
            score -= 0.1
    
    # Missing critical fields penalty
    if not email or not full_name:
        score -= 0.2
    
    # Ensure score stays in valid range
    return max(0.0, min(score, 1.0))


def filter_leads_by_prescore(
    leads: list, 
    threshold: float = FINAL_THRESHOLD
) -> tuple:
    """
    Filter leads by prescore threshold.
    
    Args:
        leads: List of lead dictionaries
        threshold: Minimum score to pass (default 0.55)
        
    Returns:
        Tuple of (passed_leads, rejected_leads) with scores attached
    """
    scored_leads = []
    
    for lead in leads:
        score = prescore_lead(lead)
        lead["prescore"] = score
        scored_leads.append((lead, score))
    
    # Sort by score descending
    scored_leads.sort(key=lambda x: x[1], reverse=True)
    
    # Split into passed and rejected
    passed = [(lead, score) for lead, score in scored_leads if score >= threshold]
    rejected = [(lead, score) for lead, score in scored_leads if score < threshold]
    
    return (
        [lead for lead, _ in passed],
        [lead for lead, _ in rejected]
    )


def get_prescore_stats(leads_with_scores: list) -> dict:
    """
    Calculate statistics from prescored leads.
    
    Args:
        leads_with_scores: List of (lead, score) tuples
        
    Returns:
        Dictionary with min, max, avg, median scores
    """
    if not leads_with_scores:
        return {
            "min": 0.0,
            "max": 0.0,
            "avg": 0.0,
            "median": 0.0,
            "count": 0
        }
    
    scores = [score for _, score in leads_with_scores]
    scores.sort()
    
    return {
        "min": scores[0],
        "max": scores[-1],
        "avg": sum(scores) / len(scores),
        "median": scores[len(scores) // 2],
        "count": len(scores)
    }
