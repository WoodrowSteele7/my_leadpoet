"""
Strong Duplicate Detection System

Implements hash-based deduplication with persistent storage to prevent:
- Duplicate emails
- Duplicate people across companies
- Duplicate companies across submissions
- Previously rejected leads being resubmitted

Features:
- Hash-based deduplication (email, person, company)
- Persistent cache (disk-based JSON)
- 30-day cooldown for submitted leads
- Rejected leads tracking (never resubmit unless materially changed)
- Material change detection
"""

import hashlib
import json
import os
import threading
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timezone, timedelta
from pathlib import Path
import bittensor as bt
from Leadpoet.utils.utils_lead_extraction import (
    get_email, get_full_name, get_first_name, get_last_name,
    get_company, get_website
)


# Data directory
DATA_DIR = Path("data")
DUPLICATE_CACHE_FILE = DATA_DIR / "duplicate_cache.json"
REJECTED_LEADS_FILE = DATA_DIR / "rejected_leads.json"

# Cooldown periods
SUBMISSION_COOLDOWN_DAYS = 30  # No resubmission within 30 days
REJECTION_COOLDOWN_DAYS = 365  # Rejected leads never resubmitted (unless materially changed)

# Lock for thread-safe operations
_cache_lock = threading.RLock()


def normalize_email(email: str) -> str:
    """Normalize email for hashing."""
    if not email:
        return ""
    return email.strip().lower()


def normalize_name(name: str) -> str:
    """Normalize name for hashing."""
    if not name:
        return ""
    # Remove extra whitespace, convert to lowercase
    return " ".join(name.strip().lower().split())


def normalize_company(company: str) -> str:
    """Normalize company name for hashing."""
    if not company:
        return ""
    # Remove common suffixes and normalize
    company = company.strip().lower()
    # Remove common suffixes for better matching
    suffixes = [" inc", " inc.", " llc", " llc.", " corp", " corp.", " ltd", " ltd."]
    for suffix in suffixes:
        if company.endswith(suffix):
            company = company[:-len(suffix)].strip()
    return company


def extract_domain_from_url(url: str) -> str:
    """Extract domain from URL."""
    if not url:
        return ""
    # Remove protocol
    url = url.replace("https://", "").replace("http://", "").strip()
    # Remove path
    if "/" in url:
        url = url.split("/")[0]
    # Remove www.
    url = url.replace("www.", "").strip()
    return url.lower()


def compute_email_hash(email: str) -> str:
    """Compute SHA256 hash of normalized email."""
    normalized = normalize_email(email)
    return hashlib.sha256(normalized.encode()).hexdigest()


def compute_person_hash(lead: Dict) -> str:
    """
    Compute hash for person (email + name combination).
    
    This detects duplicate people across different companies.
    """
    email = normalize_email(get_email(lead))
    full_name = normalize_name(get_full_name(lead))
    first_name = normalize_name(get_first_name(lead))
    last_name = normalize_name(get_last_name(lead))
    
    # Use email + name combination
    # If we have full_name, use that; otherwise use first+last
    if full_name:
        person_key = f"{email}:{full_name}"
    elif first_name and last_name:
        person_key = f"{email}:{first_name} {last_name}"
    elif email:
        person_key = email  # Fallback to email only
    else:
        return ""
    
    return hashlib.sha256(person_key.encode()).hexdigest()


def compute_company_hash(lead: Dict) -> str:
    """
    Compute hash for company (name + domain combination).
    
    This detects duplicate companies across different submissions.
    """
    company = normalize_company(get_company(lead))
    website = get_website(lead)
    domain = extract_domain_from_url(website) if website else ""
    
    # Use company name + domain combination
    if company and domain:
        company_key = f"{company}:{domain}"
    elif company:
        company_key = company
    elif domain:
        company_key = domain
    else:
        return ""
    
    return hashlib.sha256(company_key.encode()).hexdigest()


def compute_lead_hash(lead: Dict) -> str:
    """
    Compute comprehensive hash for entire lead.
    
    Used for material change detection (rejected leads).
    """
    # Key fields that define a lead's identity
    key_fields = {
        "email": normalize_email(get_email(lead)),
        "full_name": normalize_name(get_full_name(lead)),
        "first": normalize_name(get_first_name(lead)),
        "last": normalize_name(get_last_name(lead)),
        "company": normalize_company(get_company(lead)),
        "website": extract_domain_from_url(get_website(lead)),
        "role": lead.get("role", "").strip().lower(),
        "industry": lead.get("industry", "").strip().lower(),
        "sub_industry": lead.get("sub_industry", "").strip().lower(),
    }
    
    # Create deterministic JSON string (sorted keys)
    key_string = json.dumps(key_fields, sort_keys=True)
    return hashlib.sha256(key_string.encode()).hexdigest()


def _load_cache() -> Dict:
    """Load duplicate cache from disk."""
    if not DUPLICATE_CACHE_FILE.exists():
        return {
            "submitted_leads": {},  # email_hash -> submission_timestamp
            "submitted_people": {},  # person_hash -> submission_timestamp
            "submitted_companies": {},  # company_hash -> submission_timestamp
        }
    
    try:
        with open(DUPLICATE_CACHE_FILE, "r") as f:
            cache = json.load(f)
        # Ensure all keys exist
        cache.setdefault("submitted_leads", {})
        cache.setdefault("submitted_people", {})
        cache.setdefault("submitted_companies", {})
        return cache
    except Exception as e:
        bt.logging.warning(f"Failed to load duplicate cache: {e}")
        return {
            "submitted_leads": {},
            "submitted_people": {},
            "submitted_companies": {},
        }


def _save_cache(cache: Dict):
    """Save duplicate cache to disk."""
    try:
        DATA_DIR.mkdir(exist_ok=True, parents=True)
        with open(DUPLICATE_CACHE_FILE, "w") as f:
            json.dump(cache, f, indent=2)
    except Exception as e:
        bt.logging.warning(f"Failed to save duplicate cache: {e}")


def _load_rejected_leads() -> Dict:
    """Load rejected leads cache from disk."""
    if not REJECTED_LEADS_FILE.exists():
        return {}  # lead_hash -> rejection_info
    
    try:
        with open(REJECTED_LEADS_FILE, "r") as f:
            return json.load(f)
    except Exception as e:
        bt.logging.warning(f"Failed to load rejected leads cache: {e}")
        return {}


def _save_rejected_leads(rejected: Dict):
    """Save rejected leads cache to disk."""
    try:
        DATA_DIR.mkdir(exist_ok=True, parents=True)
        with open(REJECTED_LEADS_FILE, "w") as f:
            json.dump(rejected, f, indent=2)
    except Exception as e:
        bt.logging.warning(f"Failed to save rejected leads cache: {e}")


def _cleanup_old_entries(cache: Dict, cooldown_days: int = SUBMISSION_COOLDOWN_DAYS):
    """
    Remove entries older than cooldown period.
    
    This prevents cache from growing indefinitely.
    """
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=cooldown_days)
    cutoff_iso = cutoff_date.isoformat()
    
    for key in ["submitted_leads", "submitted_people", "submitted_companies"]:
        if key in cache:
            # Remove entries older than cooldown
            cache[key] = {
                k: v for k, v in cache[key].items()
                if v >= cutoff_iso
            }


def check_duplicate(lead: Dict) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Check if lead is a duplicate.
    
    Args:
        lead: Lead dictionary
        
    Returns:
        (is_duplicate, duplicate_type, reason)
        - is_duplicate: True if duplicate detected
        - duplicate_type: "email", "person", "company", or "rejected"
        - reason: Human-readable reason
    """
    with _cache_lock:
        # Load caches
        cache = _load_cache()
        rejected_leads = _load_rejected_leads()
        
        # Cleanup old entries (keep cache size manageable)
        _cleanup_old_entries(cache)
        
        email = get_email(lead)
        if not email:
            return False, None, None
        
        # Compute hashes
        email_hash = compute_email_hash(email)
        person_hash = compute_person_hash(lead)
        company_hash = compute_company_hash(lead)
        lead_hash = compute_lead_hash(lead)
        
        # Check 1: Duplicate email (within cooldown period)
        if email_hash in cache.get("submitted_leads", {}):
            submission_time = cache["submitted_leads"][email_hash]
            submission_dt = datetime.fromisoformat(submission_time.replace('Z', '+00:00'))
            age_days = (datetime.now(timezone.utc) - submission_dt).days
            
            if age_days < SUBMISSION_COOLDOWN_DAYS:
                return True, "email", f"Email already submitted {age_days} days ago"
        
        # Check 2: Duplicate person (same person, different company)
        if person_hash and person_hash in cache.get("submitted_people", {}):
            submission_time = cache["submitted_people"][person_hash]
            submission_dt = datetime.fromisoformat(submission_time.replace('Z', '+00:00'))
            age_days = (datetime.now(timezone.utc) - submission_dt).days
            
            if age_days < SUBMISSION_COOLDOWN_DAYS:
                return True, "person", f"Same person already submitted {age_days} days ago"
        
        # Check 3: Duplicate company (same company, different contact)
        if company_hash and company_hash in cache.get("submitted_companies", {}):
            submission_time = cache["submitted_companies"][company_hash]
            submission_dt = datetime.fromisoformat(submission_time.replace('Z', '+00:00'))
            age_days = (datetime.now(timezone.utc) - submission_dt).days
            
            if age_days < SUBMISSION_COOLDOWN_DAYS:
                return True, "company", f"Same company already submitted {age_days} days ago"
        
        # Check 4: Previously rejected lead (unless materially changed)
        if lead_hash in rejected_leads:
            rejection_info = rejected_leads[lead_hash]
            rejection_time = rejection_info.get("rejected_at", "")
            rejection_reason = rejection_info.get("rejection_reason", "Unknown")
            
            if rejection_time:
                try:
                    rejection_dt = datetime.fromisoformat(rejection_time.replace('Z', '+00:00'))
                    age_days = (datetime.now(timezone.utc) - rejection_dt).days
                    
                    # Rejected leads never resubmitted unless materially changed
                    # Material change = different lead_hash (checked above)
                    # If we reach here, lead_hash matches = not materially changed
                    return True, "rejected", f"Lead was rejected {age_days} days ago: {rejection_reason}"
                except Exception:
                    pass
        
        return False, None, None


def record_submission(lead: Dict):
    """
    Record lead submission in cache.
    
    Call this AFTER successful submission to gateway.
    """
    with _cache_lock:
        cache = _load_cache()
        
        email = get_email(lead)
        if not email:
            return
        
        # Compute hashes
        email_hash = compute_email_hash(email)
        person_hash = compute_person_hash(lead)
        company_hash = compute_company_hash(lead)
        
        # Record submission timestamp
        now_iso = datetime.now(timezone.utc).isoformat()
        
        if email_hash:
            cache.setdefault("submitted_leads", {})[email_hash] = now_iso
        if person_hash:
            cache.setdefault("submitted_people", {})[person_hash] = now_iso
        if company_hash:
            cache.setdefault("submitted_companies", {})[company_hash] = now_iso
        
        _save_cache(cache)


def record_rejection(lead: Dict, rejection_reason: str):
    """
    Record lead rejection in cache.
    
    Call this when a lead is rejected by validators.
    Rejected leads are never resubmitted unless materially changed.
    """
    with _cache_lock:
        rejected_leads = _load_rejected_leads()
        
        lead_hash = compute_lead_hash(lead)
        if not lead_hash:
            return
        
        # Record rejection
        rejected_leads[lead_hash] = {
            "rejected_at": datetime.now(timezone.utc).isoformat(),
            "rejection_reason": rejection_reason,
            "email": normalize_email(get_email(lead)),
            "company": normalize_company(get_company(lead)),
        }
        
        _save_rejected_leads(rejected_leads)


def check_material_change(lead: Dict, original_rejection_info: Dict) -> bool:
    """
    Check if lead has materially changed since rejection.
    
    Material change = different email, name, company, role, or industry.
    
    Args:
        lead: Current lead dictionary
        original_rejection_info: Rejection info from rejected_leads cache
        
    Returns:
        True if materially changed, False otherwise
    """
    current_hash = compute_lead_hash(lead)
    
    # Reconstruct original lead hash from rejection info
    # (We stored email and company, but need full hash)
    # If we can't reconstruct, assume no material change
    if "email" not in original_rejection_info:
        return False
    
    # Simple check: if current hash differs from stored, it's materially changed
    # But we need to check against the original lead_hash that was rejected
    # For now, we'll use a simpler approach: check if key fields changed
    
    original_email = normalize_email(original_rejection_info.get("email", ""))
    current_email = normalize_email(get_email(lead))
    
    original_company = normalize_company(original_rejection_info.get("company", ""))
    current_company = normalize_company(get_company(lead))
    
    # Material change if email or company changed
    if original_email != current_email or original_company != current_company:
        return True
    
    return False


def filter_duplicates(leads: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
    """
    Filter duplicates from a list of leads.
    
    Args:
        leads: List of lead dictionaries
        
    Returns:
        (unique_leads, duplicate_leads)
        - unique_leads: Leads that passed duplicate check
        - duplicate_leads: Leads that were duplicates (with reason)
    """
    unique_leads = []
    duplicate_leads = []
    
    for lead in leads:
        is_duplicate, dup_type, reason = check_duplicate(lead)
        
        if is_duplicate:
            duplicate_leads.append({
                "lead": lead,
                "duplicate_type": dup_type,
                "reason": reason
            })
        else:
            unique_leads.append(lead)
    
    return unique_leads, duplicate_leads


def sync_rejected_leads_from_supabase(wallet, limit: int = 100):
    """
    Sync rejected leads from Supabase rejection_feedback table.
    
    This function queries Supabase for rejection feedback and records
    rejected leads in the local duplicate cache to prevent resubmission.
    
    Args:
        wallet: Bittensor wallet (for authentication)
        limit: Maximum number of rejection records to sync (default: 100)
        
    Returns:
        int: Number of rejected leads synced
    """
    try:
        from Leadpoet.utils.cloud_db import get_rejection_feedback
        
        # Get rejection feedback from Supabase
        feedback_records = get_rejection_feedback(wallet, limit=limit)
        
        if not feedback_records:
            return 0
        
        synced_count = 0
        
        for record in feedback_records:
            lead_snapshot = record.get("lead_snapshot", {})
            if not lead_snapshot:
                continue
            
            # Extract rejection reason from summary
            rejection_summary = record.get("rejection_summary", {})
            common_failures = rejection_summary.get("common_failures", [])
            
            # Build rejection reason string
            if common_failures:
                reasons = [f.get("check_name", "") + ": " + f.get("message", "") for f in common_failures[:3]]
                rejection_reason = "; ".join(reasons)
            else:
                rejection_reason = "Rejected by validators"
            
            # Record rejection
            record_rejection(lead_snapshot, rejection_reason)
            synced_count += 1
        
        if synced_count > 0:
            bt.logging.info(f"✅ Synced {synced_count} rejected leads from Supabase")
        
        return synced_count
        
    except Exception as e:
        bt.logging.warning(f"Failed to sync rejected leads from Supabase: {e}")
        return 0


def get_cache_stats() -> Dict:
    """Get statistics about duplicate cache."""
    with _cache_lock:
        cache = _load_cache()
        rejected_leads = _load_rejected_leads()
        
        return {
            "submitted_emails": len(cache.get("submitted_leads", {})),
            "submitted_people": len(cache.get("submitted_people", {})),
            "submitted_companies": len(cache.get("submitted_companies", {})),
            "rejected_leads": len(rejected_leads),
            "cache_file": str(DUPLICATE_CACHE_FILE),
            "rejected_file": str(REJECTED_LEADS_FILE),
        }

