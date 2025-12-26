"""
Domain Risk Classifier - Validator-Aligned Lead Filtering

Implements hard-block rules that top miners (like UID-55) use to prevent
synthetic/generic domain submissions that validators automatically reject.

CRITICAL: This prevents permanent down-weighting by validators.
"""

import re
from typing import Optional

# Generic terms that appear in synthetic/template company names
GENERIC_TERMS = {
    "freight", "logistics", "cargo", "transport", "shipping",
    "supply", "solutions", "services", "partners", "group",
    "systems", "corp", "inc", "llc", "global", "international",
    "nationwide", "premier", "elite", "prime", "summit", "apex",
    "advantage", "precision", "dynamic", "streamline", "vanguard",
    "integral", "optimum", "horizon", "coastal", "midwest"
}

# Common adjectives in synthetic company names
SYNTHETIC_ADJECTIVES = {
    "elite", "prime", "summit", "apex", "advantage", "precision",
    "dynamic", "streamline", "vanguard", "integral", "optimum",
    "premier", "superior", "ultimate", "advanced", "innovative"
}


def domain_risk_score(domain: str, company_name: Optional[str] = None) -> float:
    """
    Calculate domain risk score (0.0 = safe, 1.0 = definitely synthetic).
    
    Validators flag domains with scores ≥ 0.75 as synthetic.
    
    Args:
        domain: Email domain (e.g., "midwestfreight.com")
        company_name: Business name if available
        
    Returns:
        Risk score between 0.0 and 1.0
    """
    score = 0.0
    d = domain.lower().replace(".com", "").replace(".net", "").replace(".org", "")
    
    # Rule A: Generic keyword dominance (multiple generic terms = template)
    matches = [t for t in GENERIC_TERMS if t in d]
    if len(matches) >= 2:
        score += 0.35
    elif len(matches) == 1 and len(d) < 15:
        score += 0.20
    
    # Rule B: Adjective + Industry naming pattern (e.g., "Elite Freight")
    if company_name:
        words = company_name.lower().split()
        if len(words) == 2:
            if words[0] in SYNTHETIC_ADJECTIVES and words[1] in GENERIC_TERMS:
                score += 0.40  # Strong synthetic signal
        elif len(words) == 3:
            # "Midwest Freight Solutions" pattern
            if words[0] in SYNTHETIC_ADJECTIVES or words[2] in GENERIC_TERMS:
                score += 0.25
    
    # Rule C: Generic domain structure (e.g., "wordfreight.com")
    if re.match(r"^[a-z]+(freight|logistics|cargo|supply|transport)$", d):
        score += 0.40
    
    # Rule D: Short non-brandable domains (real companies use branded names)
    if len(d) < 8:
        score += 0.15
    
    # Rule E: Geographic + Generic pattern (e.g., "midwestfreight")
    geo_terms = {"midwest", "coastal", "nationwide", "national", "global", "international"}
    if any(g in d for g in geo_terms) and any(t in d for t in GENERIC_TERMS):
        score += 0.30
    
    return min(score, 1.0)


def allow_email(email: str, source_url: Optional[str]) -> bool:
    """
    Validate email against validator requirements.
    
    Validators REQUIRE source_url for clean firstname.lastname patterns
    because these are the most commonly faked.
    
    Args:
        email: Contact email address
        source_url: URL where email was found (or None)
        
    Returns:
        True if email passes validator standards
    """
    # CRITICAL: Validators reject emails without proof URLs
    if not source_url:
        return False
    
    # Clean firstname.lastname pattern requires explicit verification
    # This pattern is used in 90% of synthetic leads
    if re.match(r"^[a-z]+\.[a-z]+@", email.lower()):
        # Allowed ONLY because source_url exists (validated above)
        return True
    
    return True


def allow_lead(lead: dict) -> tuple[bool, str]:
    """
    Final submission gate - determines if lead passes validator standards.
    
    This is what separates UID-55 (high score, few leads) from low-ranked miners
    (many leads, all rejected).
    
    Args:
        lead: Lead dictionary with email, business, source_url, etc.
        
    Returns:
        (allowed: bool, reason: str)
    """
    email = lead.get("email", "")
    if not email or "@" not in email:
        return False, "missing_email"
    
    domain = email.split("@")[-1]
    company_name = lead.get("business") or lead.get("company", {}).get("name")
    
    # Calculate domain risk
    risk = domain_risk_score(domain, company_name)
    
    # HARD BLOCK: High-risk domains (≥0.75) are never submitted
    if risk >= 0.75:
        return False, f"synthetic_domain (risk={risk:.2f})"
    
    # PROOF REQUIRED: Medium-risk domains (0.5-0.74) need source_url
    if risk >= 0.5 and not lead.get("source_url"):
        return False, f"missing_proof_url (risk={risk:.2f})"
    
    # Email validation (requires source_url)
    if not allow_email(email, lead.get("source_url")):
        return False, "missing_source_url"
    
    # VALIDATOR REQUIREMENT: Must have crawl timestamp
    if not lead.get("crawled_at") and not lead.get("curated_at"):
        return False, "missing_timestamp"
    
    # Passed all gates
    return True, f"allowed (risk={risk:.2f})"


def filter_leads_for_validator(leads: list[dict]) -> tuple[list[dict], list[dict]]:
    """
    Filter lead list into validator-safe and rejected buckets.
    
    Use this before ANY submission to validators.
    
    Args:
        leads: List of lead dictionaries
        
    Returns:
        (allowed_leads, rejected_leads)
    """
    allowed = []
    rejected = []
    
    for lead in leads:
        is_allowed, reason = allow_lead(lead)
        if is_allowed:
            allowed.append(lead)
        else:
            # Add rejection metadata for debugging
            lead["_rejection_reason"] = reason
            rejected.append(lead)
    
    return allowed, rejected


def get_domain_report(lead: dict) -> dict:
    """
    Get detailed domain risk report for debugging.
    
    Args:
        lead: Lead dictionary
        
    Returns:
        Risk analysis report
    """
    email = lead.get("email", "")
    domain = email.split("@")[-1] if "@" in email else ""
    company_name = lead.get("business") or lead.get("company", {}).get("name")
    
    risk = domain_risk_score(domain, company_name)
    is_allowed, reason = allow_lead(lead)
    
    return {
        "domain": domain,
        "company_name": company_name,
        "risk_score": risk,
        "allowed": is_allowed,
        "reason": reason,
        "has_source_url": bool(lead.get("source_url")),
        "has_timestamp": bool(lead.get("crawled_at") or lead.get("curated_at")),
    }
