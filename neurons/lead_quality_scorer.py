"""
Advanced Lead Quality Scorer - Buyer Intent & Enterprise Focus

This module implements deterministic lead quality scoring that reflects REAL buyer intent,
prioritizing enterprise companies, decision-makers, and fresh leads while downgrading
dubious but valid leads.

Scoring Philosophy:
- Score reflects buyer intent and purchase likelihood, not just completeness
- Enterprise companies score higher than SMBs
- Decision-makers score higher than individual contributors
- Fresh leads score higher than stale ones
- Dubious leads are downgraded but not rejected (if valid)

Score Range: 0.0 - 1.0 (normalized to validator expectations)
Minimum Submission Threshold: 0.70
High Priority Threshold: 0.85
"""

import re
from typing import Dict, Any, Tuple, Optional, List
from datetime import datetime, timezone
from Leadpoet.utils.utils_lead_extraction import (
    get_email, get_full_name, get_first_name, get_last_name,
    get_website, get_company
)


# ============================================================================
# DECISION-MAKER ROLE CLASSIFICATION
# ============================================================================

# C-Level and Founders (highest buyer intent)
C_LEVEL_ROLES = {
    "ceo", "chief executive officer", "founder", "co-founder", "cofounder",
    "president", "owner", "principal", "managing director", "md",
    "cto", "chief technology officer", "cfo", "chief financial officer",
    "coo", "chief operating officer", "cmo", "chief marketing officer",
    "chro", "chief human resources officer", "cso", "chief security officer",
    "chief", "founder ceo", "founder/ceo"
}

# VP and Director Level (high buyer intent)
VP_DIRECTOR_ROLES = {
    "vp", "vice president", "director", "head of", "head",
    "senior director", "executive director", "managing director",
    "regional director", "country director", "general manager", "gm"
}

# Manager Level (medium buyer intent)
MANAGER_ROLES = {
    "manager", "senior manager", "product manager", "project manager",
    "program manager", "account manager", "sales manager", "marketing manager",
    "engineering manager", "operations manager", "business development manager"
}

# Individual Contributors (low buyer intent - usually not decision makers)
IC_ROLES = {
    "engineer", "developer", "analyst", "specialist", "coordinator",
    "assistant", "associate", "intern", "junior", "staff"
}


# ============================================================================
# COMPANY SIZE INDICATORS (Enterprise vs SMB)
# ============================================================================

# Enterprise indicators (high-value)
ENTERPRISE_KEYWORDS = {
    "enterprise", "fortune", "global", "multinational", "inc.", "corp",
    "corporation", "public company", "listed", "nyse", "nasdaq"
}

# SMB indicators (lower value)
SMB_KEYWORDS = {
    "small business", "startup", "llc", "sole proprietorship", "freelance",
    "consultant", "independent"
}

# Employee count thresholds
ENTERPRISE_EMPLOYEE_THRESHOLD = 500  # 500+ employees = enterprise
MID_MARKET_THRESHOLD = 100  # 100-499 = mid-market
SMB_THRESHOLD = 100  # <100 = SMB


# ============================================================================
# BUYER INTENT SIGNALS
# ============================================================================

# High intent signals (company is actively looking)
HIGH_INTENT_SIGNALS = {
    "hiring", "we're hiring", "join our team", "careers", "open positions",
    "growing", "expanding", "scaling", "funding", "series a", "series b",
    "series c", "raised", "investment", "acquisition", "merger",
    "new office", "new location", "expansion", "growth"
}

# Medium intent signals
MEDIUM_INTENT_SIGNALS = {
    "solutions", "services", "partnership", "partner", "integrate",
    "technology", "platform", "software", "tools"
}

# Low intent / negative signals (downgrade)
NEGATIVE_INTENT_SIGNALS = {
    "not accepting", "closed", "shutdown", "bankruptcy", "out of business",
    "no longer", "discontinued", "suspended"
}


# ============================================================================
# DUBIOUS LEAD INDICATORS (downgrade but don't reject)
# ============================================================================

DUBIOUS_INDICATORS = {
    # Generic/placeholder data
    "example.com", "test.com", "placeholder", "lorem ipsum",
    # Suspicious patterns
    "123", "abc", "test", "demo", "sample",
    # Low-quality domains
    "free", "cheap", "discount", "deal"
}


def extract_employee_count(lead: Dict[str, Any]) -> Optional[int]:
    """
    Extract employee count from lead data.
    
    Handles various formats:
    - "500-1000" -> 750 (midpoint)
    - "500+" -> 500
    - "100" -> 100
    - "10-50" -> 30 (midpoint)
    """
    employee_count = lead.get("employee_count", "")
    if not employee_count:
        return None
    
    # Try to extract number from string
    employee_str = str(employee_count).strip().lower()
    
    # Remove common suffixes
    employee_str = re.sub(r'\s*(employees?|people|staff|workers?)\s*', '', employee_str)
    
    # Extract numbers
    numbers = re.findall(r'\d+', employee_str)
    
    if not numbers:
        return None
    
    # Handle ranges (e.g., "500-1000")
    if len(numbers) >= 2:
        try:
            min_count = int(numbers[0])
            max_count = int(numbers[1])
            return (min_count + max_count) // 2  # Midpoint
        except ValueError:
            pass
    
    # Handle single number or "500+" format
    try:
        count = int(numbers[0])
        # Check for "+" suffix (e.g., "500+")
        if "+" in employee_str or "plus" in employee_str:
            return count  # Use minimum
        return count
    except ValueError:
        return None


def classify_company_size(lead: Dict[str, Any]) -> Tuple[str, float]:
    """
    Classify company size and return score multiplier.
    
    Returns:
        (size_category, score_multiplier)
        - "enterprise": 1.0 (highest value)
        - "mid_market": 0.85
        - "smb": 0.70
        - "unknown": 0.75 (default)
    """
    company_name = get_company(lead).lower()
    employee_count = extract_employee_count(lead)
    
    # Check for enterprise keywords
    if any(keyword in company_name for keyword in ENTERPRISE_KEYWORDS):
        return "enterprise", 1.0
    
    # Check employee count
    if employee_count:
        if employee_count >= ENTERPRISE_EMPLOYEE_THRESHOLD:
            return "enterprise", 1.0
        elif employee_count >= MID_MARKET_THRESHOLD:
            return "mid_market", 0.85
        else:
            return "smb", 0.70
    
    # Check for SMB keywords
    if any(keyword in company_name for keyword in SMB_KEYWORDS):
        return "smb", 0.70
    
    # Default to mid-market if unknown
    return "unknown", 0.75


def classify_role_level(role: str) -> Tuple[str, float]:
    """
    Classify role level and return score multiplier.
    
    Returns:
        (role_level, score_multiplier)
        - "c_level": 1.0 (highest buyer intent)
        - "vp_director": 0.90
        - "manager": 0.75
        - "ic": 0.60 (low buyer intent)
        - "unknown": 0.70 (default)
    """
    if not role:
        return "unknown", 0.70
    
    role_lower = role.lower().strip()
    
    # Check C-level
    if any(c_role in role_lower for c_role in C_LEVEL_ROLES):
        return "c_level", 1.0
    
    # Check VP/Director
    if any(vp_role in role_lower for vp_role in VP_DIRECTOR_ROLES):
        return "vp_director", 0.90
    
    # Check Manager
    if any(mgr_role in role_lower for mgr_role in MANAGER_ROLES):
        return "manager", 0.75
    
    # Check IC (downgrade)
    if any(ic_role in role_lower for ic_role in IC_ROLES):
        return "ic", 0.60
    
    # Default
    return "unknown", 0.70


def calculate_freshness_score(lead: Dict[str, Any]) -> float:
    """
    Calculate freshness score based on lead age and source recency.
    
    Returns:
        Score between 0.60 (stale) and 1.0 (fresh)
    """
    # Check submission timestamp
    submission_ts = lead.get("submission_timestamp")
    if submission_ts:
        try:
            submission_dt = datetime.fromisoformat(submission_ts.replace('Z', '+00:00'))
            now = datetime.now(timezone.utc)
            age_hours = (now - submission_dt).total_seconds() / 3600
            
            # Fresh: < 24 hours = 1.0
            # Recent: 24-72 hours = 0.90
            # Stale: > 72 hours = 0.60
            if age_hours < 24:
                return 1.0
            elif age_hours < 72:
                return 0.90
            else:
                return 0.60
        except Exception:
            pass
    
    # Check curated_at timestamp
    curated_at = lead.get("curated_at")
    if curated_at:
        try:
            curated_dt = datetime.fromisoformat(curated_at.replace('Z', '+00:00'))
            now = datetime.now(timezone.utc)
            age_hours = (now - curated_dt).total_seconds() / 3600
            
            if age_hours < 24:
                return 1.0
            elif age_hours < 72:
                return 0.90
            else:
                return 0.60
        except Exception:
            pass
    
    # Default: assume recent (0.85)
    return 0.85


def detect_buyer_intent_signals(lead: Dict[str, Any]) -> Tuple[float, List[str]]:
    """
    Detect buyer intent signals from lead data.
    
    Returns:
        (intent_score, signals_found)
        - intent_score: 0.0 (low) to 1.0 (high intent)
        - signals_found: List of detected signals
    """
    signals_found = []
    intent_score = 0.5  # Base score
    
    # Combine all text fields for analysis
    text_fields = [
        lead.get("description", ""),
        lead.get("business", ""),
        lead.get("industry", ""),
        lead.get("sub_industry", "")
    ]
    combined_text = " ".join(text_fields).lower()
    
    # Check for high intent signals
    high_intent_count = sum(1 for signal in HIGH_INTENT_SIGNALS if signal in combined_text)
    if high_intent_count > 0:
        intent_score += min(high_intent_count * 0.15, 0.40)  # Max +0.40
        signals_found.extend([s for s in HIGH_INTENT_SIGNALS if s in combined_text])
    
    # Check for medium intent signals
    medium_intent_count = sum(1 for signal in MEDIUM_INTENT_SIGNALS if signal in combined_text)
    if medium_intent_count > 0:
        intent_score += min(medium_intent_count * 0.05, 0.15)  # Max +0.15
        signals_found.extend([s for s in MEDIUM_INTENT_SIGNALS if s in combined_text])
    
    # Check for negative signals (downgrade)
    negative_count = sum(1 for signal in NEGATIVE_INTENT_SIGNALS if signal in combined_text)
    if negative_count > 0:
        intent_score -= min(negative_count * 0.20, 0.40)  # Max -0.40
        signals_found.extend([s for s in NEGATIVE_INTENT_SIGNALS if s in combined_text])
    
    # Normalize to 0.0-1.0
    return max(0.0, min(1.0, intent_score)), signals_found


def detect_dubious_indicators(lead: Dict[str, Any]) -> Tuple[float, List[str]]:
    """
    Detect dubious indicators that should downgrade score.
    
    Returns:
        (downgrade_multiplier, indicators_found)
        - downgrade_multiplier: 0.50 (very dubious) to 1.0 (clean)
        - indicators_found: List of detected indicators
    """
    indicators_found = []
    downgrade = 0.0
    
    # Check email domain
    email = get_email(lead).lower()
    if email:
        for indicator in DUBIOUS_INDICATORS:
            if indicator in email:
                downgrade += 0.15
                indicators_found.append(f"email:{indicator}")
    
    # Check website domain
    website = get_website(lead).lower()
    if website:
        for indicator in DUBIOUS_INDICATORS:
            if indicator in website:
                downgrade += 0.20
                indicators_found.append(f"website:{indicator}")
    
    # Check company name
    company = get_company(lead).lower()
    if company:
        for indicator in DUBIOUS_INDICATORS:
            if indicator in company:
                downgrade += 0.10
                indicators_found.append(f"company:{indicator}")
    
    # Calculate multiplier (more indicators = lower multiplier)
    multiplier = max(0.50, 1.0 - downgrade)
    
    return multiplier, indicators_found


def calculate_lead_quality_score(lead: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    """
    Calculate comprehensive lead quality score reflecting buyer intent.
    
    Scoring Components:
    1. Base Score (0.30): Field completeness and validity
    2. Company Size Multiplier (0.0-1.0): Enterprise > Mid-market > SMB
    3. Role Level Multiplier (0.0-1.0): C-level > VP/Director > Manager > IC
    4. Buyer Intent Signals (0.0-0.25): Growth, hiring, funding signals
    5. Freshness Score (0.0-0.15): Recent leads score higher
    6. Data Quality Bonus (0.0-0.10): LinkedIn, verified email, etc.
    7. Dubious Indicator Penalty (multiplier): Downgrade suspicious leads
    
    Args:
        lead: Lead dictionary
        
    Returns:
        (score, score_breakdown)
        - score: Final score (0.0-1.0)
        - score_breakdown: Detailed breakdown for debugging
    """
    breakdown = {
        "base_score": 0.0,
        "company_size": {"category": "unknown", "multiplier": 1.0},
        "role_level": {"category": "unknown", "multiplier": 1.0},
        "buyer_intent": {"score": 0.0, "signals": []},
        "freshness": {"score": 0.0},
        "data_quality": {"bonus": 0.0},
        "dubious": {"multiplier": 1.0, "indicators": []},
        "components": {}
    }
    
    # ========================================================================
    # 1. BASE SCORE (0.30 max) - Field completeness
    # ========================================================================
    base_score = 0.0
    
    # Required fields (0.20)
    if get_email(lead):
        base_score += 0.05
    if get_company(lead):
        base_score += 0.05
    if get_full_name(lead) or (get_first_name(lead) and get_last_name(lead)):
        base_score += 0.05
    if lead.get("role"):
        base_score += 0.05
    
    # Important fields (0.10)
    if get_website(lead):
        base_score += 0.03
    if lead.get("industry"):
        base_score += 0.02
    if lead.get("sub_industry"):
        base_score += 0.02
    if lead.get("region"):
        base_score += 0.02
    if lead.get("description"):
        base_score += 0.01
    
    breakdown["base_score"] = base_score
    
    # ========================================================================
    # 2. COMPANY SIZE MULTIPLIER (Enterprise > Mid-market > SMB)
    # ========================================================================
    size_category, size_multiplier = classify_company_size(lead)
    breakdown["company_size"] = {
        "category": size_category,
        "multiplier": size_multiplier
    }
    
    # ========================================================================
    # 3. ROLE LEVEL MULTIPLIER (Decision-makers > ICs)
    # ========================================================================
    role = lead.get("role", "")
    role_level, role_multiplier = classify_role_level(role)
    breakdown["role_level"] = {
        "category": role_level,
        "multiplier": role_multiplier
    }
    
    # ========================================================================
    # 4. BUYER INTENT SIGNALS (0.0-0.25)
    # ========================================================================
    intent_score, intent_signals = detect_buyer_intent_signals(lead)
    intent_bonus = intent_score * 0.25  # Scale to 0.0-0.25
    breakdown["buyer_intent"] = {
        "score": intent_score,
        "bonus": intent_bonus,
        "signals": intent_signals
    }
    
    # ========================================================================
    # 5. FRESHNESS SCORE (0.0-0.15)
    # ========================================================================
    freshness_score = calculate_freshness_score(lead)
    freshness_bonus = freshness_score * 0.15  # Scale to 0.0-0.15
    breakdown["freshness"] = {
        "score": freshness_score,
        "bonus": freshness_bonus
    }
    
    # ========================================================================
    # 6. DATA QUALITY BONUS (0.0-0.10)
    # ========================================================================
    quality_bonus = 0.0
    
    # LinkedIn presence (0.03)
    if lead.get("linkedin") and "linkedin.com" in lead.get("linkedin", "").lower():
        quality_bonus += 0.03
    
    # Email domain matches website (0.03)
    email = get_email(lead)
    website = get_website(lead)
    if email and website:
        email_domain = email.split("@")[1] if "@" in email else ""
        website_domain = website.replace("https://", "").replace("http://", "").replace("www.", "").split("/")[0]
        if email_domain and website_domain and email_domain.lower() == website_domain.lower():
            quality_bonus += 0.03
    
    # Business email (not free domain) (0.02)
    if email:
        free_domains = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com"}
        email_domain = email.split("@")[1] if "@" in email else ""
        if email_domain and email_domain.lower() not in free_domains:
            quality_bonus += 0.02
    
    # Phone number present (0.02)
    if lead.get("phone_numbers") and len(lead.get("phone_numbers", [])) > 0:
        quality_bonus += 0.02
    
    breakdown["data_quality"] = {"bonus": quality_bonus}
    
    # ========================================================================
    # 7. DUBIOUS INDICATOR PENALTY (multiplier)
    # ========================================================================
    dubious_multiplier, dubious_indicators = detect_dubious_indicators(lead)
    breakdown["dubious"] = {
        "multiplier": dubious_multiplier,
        "indicators": dubious_indicators
    }
    
    # ========================================================================
    # CALCULATE FINAL SCORE
    # ========================================================================
    
    # Component scores
    component_score = (
        base_score +                    # 0.0-0.30
        intent_bonus +                  # 0.0-0.25
        freshness_bonus +               # 0.0-0.15
        quality_bonus                   # 0.0-0.10
    )
    # Max component score: 0.80
    
    # Apply multipliers
    final_score = (
        component_score *
        size_multiplier *               # Enterprise: 1.0, Mid-market: 0.85, SMB: 0.70
        role_multiplier *               # C-level: 1.0, VP/Director: 0.90, Manager: 0.75, IC: 0.60
        dubious_multiplier              # Clean: 1.0, Dubious: 0.50-0.99
    )
    
    # Normalize to 0.0-1.0 (should already be in range, but ensure)
    final_score = max(0.0, min(1.0, final_score))
    
    breakdown["components"] = {
        "component_score": component_score,
        "size_multiplier": size_multiplier,
        "role_multiplier": role_multiplier,
        "dubious_multiplier": dubious_multiplier,
        "final_score": final_score
    }
    
    return final_score, breakdown


def filter_leads_by_quality_score(
    leads: list,
    min_threshold: float = 0.70,
    high_priority_threshold: float = 0.85
) -> Tuple[list, list, list]:
    """
    Filter leads by quality score with prioritization.
    
    Args:
        leads: List of lead dictionaries
        min_threshold: Minimum score to submit (default 0.70)
        high_priority_threshold: High priority threshold (default 0.85)
        
    Returns:
        (high_priority_leads, standard_leads, rejected_leads)
        - high_priority_leads: Score >= 0.85 (prioritize these)
        - standard_leads: Score >= 0.70 but < 0.85
        - rejected_leads: Score < 0.70 (don't submit)
    """
    scored_leads = []
    
    for lead in leads:
        score, breakdown = calculate_lead_quality_score(lead)
        lead["quality_score"] = round(score, 3)
        lead["quality_score_breakdown"] = breakdown
        scored_leads.append((lead, score))
    
    # Sort by score descending
    scored_leads.sort(key=lambda x: x[1], reverse=True)
    
    # Categorize
    high_priority = [lead for lead, score in scored_leads if score >= high_priority_threshold]
    standard = [lead for lead, score in scored_leads if min_threshold <= score < high_priority_threshold]
    rejected = [lead for lead, score in scored_leads if score < min_threshold]
    
    return high_priority, standard, rejected

