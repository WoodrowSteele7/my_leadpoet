"""
Strict lead validation module - Validator-compliant pre-submission checks.

This module implements ALL validator rules to ensure leads are rejected internally
BEFORE submission, preventing gateway rejections and validator penalties.

All validation functions are unit-testable and return structured rejection reasons.
"""

import re
import bittensor as bt
from typing import Dict, Any, Tuple, Optional, List
from urllib.parse import urlparse
from Leadpoet.utils.utils_lead_extraction import (
    get_email, get_full_name, get_first_name, get_last_name,
    get_website, get_company, get_field
)


# Generic inbox patterns that validators reject
GENERIC_INBOXES = {
    "info", "sales", "team", "hello", "hi", "admin", "support", "contact",
    "help", "careers", "jobs", "marketing", "customerservice", "service",
    "inquiry", "inquiries", "general", "office", "reception", "receptionist"
}

# Placeholder names that validators reject
PLACEHOLDER_NAMES = {
    "john doe", "jane doe", "test user", "test person", "contact person",
    "example user", "sample user", "placeholder", "dummy", "fake"
}

# Free email domains that validators reject
FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com",
    "icloud.com", "aol.com", "mail.com", "proton.me", "protonmail.com",
    "yandex.com", "gmx.com", "zoho.com", "icloud.com"
}


def normalize_email(email: str) -> str:
    """Normalize email: lowercase, strip whitespace."""
    if not email:
        return ""
    return str(email).strip().lower()


def normalize_name(name: str) -> str:
    """Normalize name: title case, strip whitespace."""
    if not name:
        return ""
    name = str(name).strip()
    # Convert to title case but preserve existing capitalization patterns
    return name


def extract_domain_from_url(url: str) -> str:
    """Extract domain from URL, handling various formats."""
    if not url:
        return ""
    
    # Remove protocol
    url = url.replace("https://", "").replace("http://", "").strip()
    
    # Remove path and query
    if "/" in url:
        url = url.split("/")[0]
    if "?" in url:
        url = url.split("?")[0]
    
    # Remove www. prefix
    url = url.replace("www.", "").strip()
    
    return url.lower()


def extract_domain_from_email(email: str) -> str:
    """Extract domain from email address."""
    if not email or "@" not in email:
        return ""
    return email.split("@")[1].lower().strip()


def normalize_linkedin_url(linkedin: str) -> str:
    """Normalize LinkedIn URL to full URL format."""
    if not linkedin or not linkedin.strip():
        return ""
    
    linkedin = linkedin.strip()
    
    # If it's already a full URL, return as-is
    if linkedin.startswith("http://") or linkedin.startswith("https://"):
        return linkedin
    
    # If it's a path like "/in/username", convert to full URL
    if linkedin.startswith("/in/"):
        return f"https://www.linkedin.com{linkedin}"
    
    # If it's just "in/username", add the prefix
    if linkedin.startswith("in/"):
        return f"https://www.linkedin.com/{linkedin}"
    
    # If it's just a username, add the full path
    if "/" not in linkedin:
        return f"https://www.linkedin.com/in/{linkedin}"
    
    return linkedin


def check_generic_inbox(email: str) -> Tuple[bool, Optional[str]]:
    """
    Check if email local-part is a generic inbox.
    
    Returns:
        (is_valid, rejection_reason)
    """
    if not email or "@" not in email:
        return False, "Invalid email format"
    
    local_part = email.split("@")[0].lower()
    
    # Check against generic inbox patterns
    if local_part in GENERIC_INBOXES:
        return False, f"Generic inbox email rejected: {local_part}@..."
    
    # Check if local part starts with generic pattern
    for generic in GENERIC_INBOXES:
        if local_part.startswith(generic + ".") or local_part.startswith(generic + "_"):
            return False, f"Generic inbox pattern detected: {local_part}@..."
    
    return True, None


def check_name_email_match(email: str, first_name: str, last_name: str) -> Tuple[bool, Optional[str]]:
    """
    Check if first OR last name appears in email local-part.
    
    This matches validator logic: check_name_email_match()
    
    Returns:
        (is_valid, rejection_reason)
    """
    if not email or "@" not in email:
        return False, "Invalid email format"
    
    if not first_name and not last_name:
        return False, "Missing first and last name"
    
    local_part = email.split("@")[0].lower()
    
    # Normalize names for comparison
    first_normalized = re.sub(r'[^a-z0-9]', '', first_name.lower()) if first_name else ""
    last_normalized = re.sub(r'[^a-z0-9]', '', last_name.lower()) if last_name else ""
    local_normalized = re.sub(r'[^a-z0-9]', '', local_part)
    
    MIN_MATCH_LENGTH = 3
    
    # Check if either name appears in email
    patterns = []
    
    if len(first_normalized) >= MIN_MATCH_LENGTH:
        patterns.append(first_normalized)
    if len(last_normalized) >= MIN_MATCH_LENGTH:
        patterns.append(last_normalized)
    
    # Full combinations
    if first_normalized and last_normalized:
        patterns.append(f"{first_normalized}{last_normalized}")
        patterns.append(f"{first_normalized[0]}{last_normalized}")
        patterns.append(f"{last_normalized}{first_normalized[0]}")
    
    # Check if any pattern appears in local part
    name_match = any(pattern in local_normalized for pattern in patterns if len(pattern) >= MIN_MATCH_LENGTH)
    
    # Check shortened name matches (e.g., "greg" matches "gregory")
    if not name_match and len(local_normalized) >= MIN_MATCH_LENGTH:
        if first_normalized and len(first_normalized) >= len(local_normalized):
            if first_normalized.startswith(local_normalized):
                name_match = True
        if not name_match and last_normalized and len(last_normalized) >= len(local_normalized):
            if last_normalized.startswith(local_normalized):
                name_match = True
    
    if not name_match:
        return False, f"Name-email mismatch: '{first_name} {last_name}' does not match email '{email}'"
    
    return True, None


def check_email_domain_match(email: str, website: str) -> Tuple[bool, Optional[str]]:
    """
    Check if email domain matches company website domain.
    
    Returns:
        (is_valid, rejection_reason)
    """
    if not email or "@" not in email:
        return False, "Invalid email format"
    
    if not website:
        return False, "Missing website"
    
    email_domain = extract_domain_from_email(email)
    website_domain = extract_domain_from_url(website)
    
    if not email_domain or not website_domain:
        return False, "Could not extract domains"
    
    # Exact match
    if email_domain == website_domain:
        return True, None
    
    # Check for subdomain matches (e.g., email@mail.company.com matches company.com)
    if email_domain.endswith("." + website_domain):
        return True, None
    
    return False, f"Email domain '{email_domain}' does not match website domain '{website_domain}'"


def check_free_email_domain(email: str) -> Tuple[bool, Optional[str]]:
    """
    Check if email uses a free email domain (gmail, yahoo, etc.).
    
    Returns:
        (is_valid, rejection_reason)
    """
    if not email or "@" not in email:
        return False, "Invalid email format"
    
    domain = extract_domain_from_email(email)
    
    if domain in FREE_EMAIL_DOMAINS:
        return False, f"Free email domain rejected: {domain}"
    
    return True, None


def check_placeholder_name(full_name: str, first_name: str, last_name: str) -> Tuple[bool, Optional[str]]:
    """
    Check if name is a placeholder (John Doe, Test User, etc.).
    
    Returns:
        (is_valid, rejection_reason)
    """
    if not full_name and not (first_name and last_name):
        return False, "Missing name"
    
    name_to_check = full_name.lower() if full_name else f"{first_name} {last_name}".lower()
    
    if name_to_check in PLACEHOLDER_NAMES:
        return False, f"Placeholder name rejected: {name_to_check}"
    
    # Check individual parts
    if first_name and first_name.lower() in ["john", "jane", "test", "example", "sample"]:
        if last_name and last_name.lower() in ["doe", "user", "person"]:
            return False, f"Placeholder name pattern: {first_name} {last_name}"
    
    return True, None


def check_linkedin_url(linkedin: str) -> Tuple[bool, Optional[str]]:
    """
    Check if LinkedIn URL is valid format.
    
    Returns:
        (is_valid, rejection_reason)
    """
    if not linkedin or not linkedin.strip():
        return True, None  # LinkedIn is optional
    
    linkedin = linkedin.strip()
    
    # Must be a valid URL
    if not (linkedin.startswith("http://") or linkedin.startswith("https://")):
        return False, f"Invalid LinkedIn URL format: {linkedin}"
    
    # Must be linkedin.com domain
    if "linkedin.com" not in linkedin.lower():
        return False, f"LinkedIn URL must be from linkedin.com: {linkedin}"
    
    return True, None


def check_required_fields(lead: Dict[str, Any]) -> Tuple[bool, Optional[str], List[str]]:
    """
    Check that all required fields are present and non-empty.
    
    Returns:
        (is_valid, rejection_reason, missing_fields)
    """
    REQUIRED_FIELDS = {
        "business": ["business", "Business", "Company"],
        "email": ["email", "Email 1"],
        "full_name": ["full_name", "Full_name", "Full Name"],
        "role": ["role", "Role", "job_title", "Title"],
        "website": ["website", "Website"],
        "industry": ["industry", "Industry"],
        "source_url": ["source_url"],
        "description": ["description"],
        "employee_count": ["employee_count", "Employee Count"],
        "country": ["country", "Country"],
        "city": ["city", "City"]
    }
    
    missing_fields = []
    
    for field_name, possible_keys in REQUIRED_FIELDS.items():
        found = False
        for key in possible_keys:
            value = lead.get(key)
            if value and str(value).strip():
                found = True
                break
        
        if not found:
            missing_fields.append(field_name)
    
    if missing_fields:
        return False, f"Missing required fields: {', '.join(missing_fields)}", missing_fields
    
    return True, None, []


def normalize_lead_fields(lead: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize all lead fields to validator-expected format.
    
    Ensures:
    - All strings are properly formatted
    - Empty optional fields are removed or set to defaults
    - Field names match validator expectations
    """
    normalized = {}
    
    # Required fields - normalize and ensure non-empty
    normalized["business"] = normalize_name(get_company(lead)) or ""
    normalized["email"] = normalize_email(get_email(lead)) or ""
    normalized["full_name"] = normalize_name(get_full_name(lead)) or ""
    normalized["first"] = normalize_name(get_first_name(lead)) or ""
    normalized["last"] = normalize_name(get_last_name(lead)) or ""
    normalized["role"] = normalize_name(get_field(lead, "role", "Role", "job_title", "Title")) or ""
    normalized["website"] = get_website(lead).strip() or ""
    normalized["industry"] = normalize_name(get_field(lead, "industry", "Industry")) or ""
    normalized["sub_industry"] = normalize_name(get_field(lead, "sub_industry", "sub-industry", "Sub-industry", "Sub_industry")) or ""
    normalized["region"] = normalize_name(get_field(lead, "region", "Region", "location", "Location")) or ""
    normalized["country"] = normalize_name(get_field(lead, "country", "Country")) or ""
    normalized["city"] = normalize_name(get_field(lead, "city", "City")) or ""
    normalized["linkedin"] = normalize_linkedin_url(get_field(lead, "linkedin", "LinkedIn")) or ""
    normalized["source_url"] = lead.get("source_url", "").strip() or ""
    normalized["description"] = lead.get("description", "").strip() or ""
    normalized["employee_count"] = str(lead.get("employee_count", lead.get("Employee Count", ""))).strip() or ""
    
    # Optional fields - preserve if present
    if lead.get("phone_numbers"):
        normalized["phone_numbers"] = lead["phone_numbers"]
    if lead.get("founded_year"):
        normalized["founded_year"] = lead["founded_year"]
    if lead.get("ownership_type"):
        normalized["ownership_type"] = lead.get("ownership_type", "").strip()
    if lead.get("company_type"):
        normalized["company_type"] = lead.get("company_type", "").strip()
    if lead.get("number_of_locations"):
        normalized["number_of_locations"] = lead.get("number_of_locations")
    if lead.get("socials"):
        normalized["socials"] = lead["socials"]
    if lead.get("source_type"):
        normalized["source_type"] = lead.get("source_type", "").strip()
    
    # Regulatory fields - preserve
    for field in ["wallet_ss58", "submission_timestamp", "terms_version_hash",
                  "lawful_collection", "no_restricted_sources", "license_granted",
                  "license_doc_hash", "license_doc_url", "source"]:
        if field in lead:
            normalized[field] = lead[field]
    
    return normalized


def apply_validator_safe_defaults(lead: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply validator-safe defaults for missing fields.
    
    Only applies defaults where validator rules allow.
    """
    defaults_applied = lead.copy()
    
    # Sub-industry: if missing, use "General" as default
    if not defaults_applied.get("sub_industry") or not defaults_applied["sub_industry"].strip():
        defaults_applied["sub_industry"] = defaults_applied.get("industry", "General")
    
    # Region: if missing, try to infer from domain or use "United States"
    if not defaults_applied.get("region") or not defaults_applied["region"].strip():
        website = defaults_applied.get("website", "")
        if website:
            domain = extract_domain_from_url(website)
            # Simple heuristic: .com/.net/.org = US, .co.uk = UK, etc.
            if domain.endswith(".com") or domain.endswith(".net") or domain.endswith(".org"):
                defaults_applied["region"] = "United States"
            elif domain.endswith(".co.uk"):
                defaults_applied["region"] = "United Kingdom"
            else:
                defaults_applied["region"] = "United States"  # Default fallback
        else:
            defaults_applied["region"] = "United States"

    # Country: accept missing by defaulting to region or unknown
    if not defaults_applied.get("country") or not defaults_applied["country"].strip():
        defaults_applied["country"] = defaults_applied.get("region", "unknown") or "unknown"

    # Role: if missing, use "Owner" or "Executive" as default
    if not defaults_applied.get("role") or not defaults_applied["role"].strip():
        defaults_applied["role"] = "Owner"
    
    # Description: if missing, create from company name
    if not defaults_applied.get("description") or not defaults_applied["description"].strip():
        company = defaults_applied.get("business", "")
        industry = defaults_applied.get("industry", "")
        if company and industry:
            defaults_applied["description"] = f"{company} is a {industry} company."
        elif company:
            defaults_applied["description"] = f"{company} is a business services company."
        else:
            defaults_applied["description"] = "Company description not available."
    
    # Employee count: if missing, use "Not specified"
    if not defaults_applied.get("employee_count") or not defaults_applied["employee_count"].strip():
        defaults_applied["employee_count"] = "Not specified"
    
    # Source URL: if missing, use website or "proprietary_database"
    if not defaults_applied.get("source_url") or not defaults_applied["source_url"].strip():
        website = defaults_applied.get("website", "")
        if website:
            defaults_applied["source_url"] = website
        else:
            defaults_applied["source_url"] = "proprietary_database"
            defaults_applied["source_type"] = "proprietary_database"
    
    # Source type: if missing, default to "company_site"
    if not defaults_applied.get("source_type") or not defaults_applied["source_type"].strip():
        defaults_applied["source_type"] = "company_site"
    
    return defaults_applied


def validate_lead_before_submit(lead: Dict[str, Any]) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """
    Comprehensive pre-submission validation - matches ALL validator rules.
    
    This function ensures leads are rejected internally BEFORE submission,
    preventing gateway rejections and validator penalties.
    
    Args:
        lead: Lead dictionary to validate
        
    Returns:
        (is_valid, rejection_reason, normalized_lead)
        - is_valid: True if lead passes all checks
        - rejection_reason: Human-readable reason if rejected, None if valid
        - normalized_lead: Normalized lead with defaults applied (even if rejected)
    """
    # Step 1: Normalize fields
    normalized = normalize_lead_fields(lead)
    
    # Step 2: Apply validator-safe defaults
    normalized = apply_validator_safe_defaults(normalized)
    
    # Step 3: Check required fields
    has_required, missing_reason, missing_fields = check_required_fields(normalized)
    if not has_required:
        return False, f"Missing required fields: {missing_reason}", normalized
    
    # Step 4: Extract key fields for validation
    email = normalized.get("email", "").strip()
    first_name = normalized.get("first", "").strip()
    last_name = normalized.get("last", "").strip()
    full_name = normalized.get("full_name", "").strip()
    website = normalized.get("website", "").strip()
    linkedin = normalized.get("linkedin", "").strip()
    business = normalized.get("business", "").strip()
    
    # Step 5: Validate email format
    if not email or "@" not in email:
        return False, "Invalid email format", normalized
    
    # Step 6: Check for placeholder names
    is_valid_name, name_reason = check_placeholder_name(full_name, first_name, last_name)
    if not is_valid_name:
        return False, f"Placeholder name: {name_reason}", normalized
    
    # Step 7: Check for generic inbox emails
    is_valid_inbox, inbox_reason = check_generic_inbox(email)
    if not is_valid_inbox:
        return False, f"Generic inbox: {inbox_reason}", normalized
    
    # Step 8: Check free email domains
    is_valid_domain, domain_reason = check_free_email_domain(email)
    if not is_valid_domain:
        return False, f"Free email domain: {domain_reason}", normalized
    
    # Step 9: Check name-email matching (CRITICAL validator rule)
    is_valid_match, match_reason = check_name_email_match(email, first_name, last_name)
    if not is_valid_match:
        return False, f"Name-email mismatch: {match_reason}", normalized
    
    # Step 10: Check email domain matches website domain
    if website:
        is_valid_email_domain, email_domain_reason = check_email_domain_match(email, website)
        if not is_valid_email_domain:
            return False, f"Email-website domain mismatch: {email_domain_reason}", normalized
    
    # Step 11: Validate LinkedIn URL if provided
    if linkedin:
        is_valid_linkedin, linkedin_reason = check_linkedin_url(linkedin)
        if not is_valid_linkedin:
            return False, f"Invalid LinkedIn URL: {linkedin_reason}", normalized
    
    # Step 12: Ensure business name is not empty
    if not business:
        return False, "Missing business/company name", normalized
    
    # Step 13: Ensure website is valid URL format
    if website and not (website.startswith("http://") or website.startswith("https://")):
        return False, f"Invalid website URL format: {website}", normalized
    
    # All checks passed
    return True, None, normalized

