"""
Lead Validation and Scoring Module

Implements comprehensive validation rules for lead quality:
- 🔴 Instant reject (score = 0): Missing fields, fake emails, personal domains, etc.
- 🟡 Partial score: Weak relevance, generic descriptions, low-confidence sources
- 🟢 High score: Business emails, matching roles, verified LinkedIn, clear sources
"""

import re
import bittensor as bt
from typing import Dict, Tuple, Optional
from urllib.parse import urlparse


# Personal email domains (instant reject)
PERSONAL_EMAIL_DOMAINS = {
    'gmail.com', 'yahoo.com', 'outlook.com', 'hotmail.com', 'aol.com',
    'icloud.com', 'protonmail.com', 'mail.com', 'yandex.com', 'zoho.com',
    'gmx.com', 'live.com', 'msn.com', 'inbox.com', 'fastmail.com'
}

# Generic/role-based email prefixes (instant reject)
GENERIC_EMAIL_PREFIXES = {
    'hello', 'info', 'contact', 'team', 'support', 'help', 'sales', 'marketing',
    'admin', 'webmaster', 'postmaster', 'noreply', 'no-reply', 'donotreply'
}

# Required fields for a valid lead
REQUIRED_FIELDS = ['business', 'email', 'full_name', 'website', 'role']

# Business email validation patterns
BUSINESS_EMAIL_PATTERN = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')

# LinkedIn URL validation
LINKEDIN_PATTERN = re.compile(r'^https?://(www\.)?linkedin\.com/(in|pub|company)/[a-zA-Z0-9_-]+/?$')


def validate_email_format(email: str) -> Tuple[bool, Optional[str]]:
    """
    Validate email format.
    
    Returns:
        (is_valid, error_message)
    """
    if not email or not isinstance(email, str):
        return False, "Email is missing or invalid type"
    
    email = email.strip().lower()
    
    # Skip empty emails
    if not email:
        return False, "Email is empty"
    
    # Check basic format
    if not BUSINESS_EMAIL_PATTERN.match(email):
        return False, "Invalid email format"
    
    # Extract domain
    try:
        domain = email.split('@')[1]
    except IndexError:
        return False, "Invalid email format (no @ symbol)"
    
    # Check for personal email domains
    if domain in PERSONAL_EMAIL_DOMAINS:
        return False, f"Personal email domain not allowed: {domain}"
    
    # Check for generic/role-based prefixes
    prefix = email.split('@')[0].lower()
    if prefix in GENERIC_EMAIL_PREFIXES:
        return False, f"Generic email prefix not allowed: {prefix}"
    
    return True, None


def validate_linkedin_url(linkedin: str) -> Tuple[bool, Optional[str]]:
    """
    Validate LinkedIn URL format.
    
    Returns:
        (is_valid, error_message)
    """
    if not linkedin:
        return True, None  # LinkedIn is optional
    
    if not isinstance(linkedin, str):
        return False, "LinkedIn URL must be a string"
    
    linkedin = linkedin.strip()
    
    # Check if it's a valid LinkedIn URL
    if not LINKEDIN_PATTERN.match(linkedin):
        return False, f"Invalid LinkedIn URL format: {linkedin}"
    
    return True, None


def _check_name_email_match(email: str, full_name: str) -> Tuple[bool, Optional[str]]:
    """
    Check if first name or last name appears in email address.
    Validates against 26 common email patterns (validator requirement).
    
    Returns:
        (matches, error_message)
    """
    if not email or not full_name:
        return False, "Missing email or full_name"
    
    email_lower = email.lower().strip()
    name_parts = full_name.lower().strip().split()
    
    if len(name_parts) < 2:
        return False, "Full name must contain first and last name"
    
    first_name = name_parts[0]
    last_name = name_parts[-1]
    
    # Extract email local part (before @)
    try:
        email_local = email_lower.split('@')[0]
    except IndexError:
        return False, "Invalid email format"
    
    # 26 common patterns to check (validator requirement)
    patterns = [
        # Starting with first name
        first_name + last_name,  # johndoe
        first_name + '.' + last_name,  # john.doe
        first_name + '_' + last_name,  # john_doe
        first_name + '-' + last_name,  # john-doe
        first_name + last_name[0],  # johnd
        first_name + '.' + last_name[0],  # john.d
        first_name + '_' + last_name[0],  # john_d
        first_name + '-' + last_name[0],  # john-d
        first_name[0] + last_name,  # jdoe
        first_name[0] + '.' + last_name,  # j.doe
        first_name[0] + '_' + last_name,  # j_doe
        first_name[0] + '-' + last_name,  # j-doe
        # Starting with last name
        last_name + first_name,  # doejohn
        last_name + '.' + first_name,  # doe.john
        last_name + '_' + first_name,  # doe_john
        last_name + '-' + first_name,  # doe-john
        last_name + first_name[0],  # doej
        last_name + '.' + first_name[0],  # doe.j
        last_name + '_' + first_name[0],  # doe_j
        last_name + '-' + first_name[0],  # doe-j
        last_name[0] + first_name,  # djohn
        last_name[0] + '.' + first_name,  # d.john
        last_name[0] + '_' + first_name,  # d_john
        last_name[0] + '-' + first_name,  # d-john
        # Single tokens
        first_name,  # john
        last_name,  # doe
    ]
    
    # Check if email local part matches any pattern
    for pattern in patterns:
        if email_local == pattern:
            return True, None
    
    # Also check if email starts with pattern (for longer emails)
    for pattern in patterns:
        if email_local.startswith(pattern):
            return True, None
    
    return False, f"Email '{email}' does not match name '{full_name}' (26 patterns checked)"


def check_email_domain_match(email: str, website: str) -> bool:
    """
    Check if email domain matches website domain.
    
    Returns:
        True if email domain matches website domain
    """
    if not email or not website:
        return False
    
    try:
        email_domain = email.split('@')[1].lower()
        website_domain = urlparse(website).netloc.lower()
        
        # Remove www. prefix
        if website_domain.startswith('www.'):
            website_domain = website_domain[4:]
        
        # Check exact match or subdomain match
        return email_domain == website_domain or website_domain.endswith('.' + email_domain)
    except (IndexError, AttributeError):
        return False


def check_required_fields(lead: Dict) -> Tuple[bool, list]:
    """
    Check if all required fields are present.
    
    Returns:
        (all_present, missing_fields)
    """
    missing = []
    for field in REQUIRED_FIELDS:
        value = lead.get(field, '')
        if not value or (isinstance(value, str) and not value.strip()):
            missing.append(field)
    
    return len(missing) == 0, missing


def detect_hallucinated_info(lead: Dict) -> Tuple[bool, Optional[str]]:
    """
    Detect potential hallucinated information.
    
    Returns:
        (is_valid, error_message)
    """
    # Check for suspicious patterns
    email = lead.get('email', '').lower()
    business = lead.get('business', '').lower()
    website = lead.get('website', '').lower()
    
    # Check if email contains business name (common in hallucinations)
    if business and email:
        business_words = set(business.split())
        email_local = email.split('@')[0] if '@' in email else ''
        
        # If email local part contains multiple business words, might be hallucinated
        if len(business_words) > 2:
            matches = sum(1 for word in business_words if word in email_local)
            if matches > 2:
                return False, "Suspicious email pattern (possible hallucination)"
    
    # Check for placeholder text
    placeholder_patterns = ['example', 'test', 'sample', 'placeholder', 'lorem']
    for field in ['business', 'email', 'website']:
        value = lead.get(field, '').lower()
        if any(pattern in value for pattern in placeholder_patterns):
            return False, f"Placeholder text detected in {field}"
    
    return True, None


def check_pii_violations(lead: Dict) -> Tuple[bool, Optional[str]]:
    """
    Check for PII scraping violations.
    
    Returns:
        (is_valid, error_message)
    """
    # Check for phone numbers in wrong format (should be in phone_numbers array)
    phone_pattern = re.compile(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b')
    
    # Check description and other text fields for phone numbers
    for field in ['description', 'business', 'role']:
        value = str(lead.get(field, ''))
        if phone_pattern.search(value):
            return False, f"Phone number found in {field} (PII violation)"
    
    # Check for SSN patterns
    ssn_pattern = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')
    for field in ['description', 'business']:
        value = str(lead.get(field, ''))
        if ssn_pattern.search(value):
            return False, f"SSN pattern found in {field} (PII violation)"
    
    return True, None


def check_role_relevance(lead: Dict) -> Tuple[bool, float]:
    """
    Check if role is relevant to the business.
    
    Returns:
        (is_relevant, relevance_score)
    """
    role = lead.get('role', '').lower()
    business = lead.get('business', '').lower()
    industry = lead.get('industry', '').lower()
    
    if not role:
        return False, 0.0
    
    # High-relevance roles
    high_relevance = ['ceo', 'founder', 'owner', 'president', 'director', 'manager', 'head']
    # Medium-relevance roles
    medium_relevance = ['advisor', 'consultant', 'partner', 'executive', 'lead']
    # Low-relevance roles
    low_relevance = ['intern', 'assistant', 'coordinator', 'representative']
    
    role_lower = role.lower()
    
    # Check for high relevance
    if any(keyword in role_lower for keyword in high_relevance):
        return True, 1.0
    
    # Check for medium relevance
    if any(keyword in role_lower for keyword in medium_relevance):
        return True, 0.6
    
    # Check for low relevance
    if any(keyword in role_lower for keyword in low_relevance):
        return True, 0.3
    
    # Default: assume relevant but unknown strength
    return True, 0.5


def check_source_confidence(lead: Dict) -> float:
    """
    Check source URL confidence.
    
    Returns:
        Confidence score (0.0 to 1.0)
    """
    source_url = lead.get('source_url', '')
    source_type = lead.get('source_type', '')
    website = lead.get('website', '')
    
    if not source_url:
        return 0.0
    
    # High confidence: company_site, public_registry
    if source_type in ['company_site', 'public_registry']:
        # Check if source URL matches website
        if website and source_url:
            try:
                source_domain = urlparse(source_url).netloc.lower()
                website_domain = urlparse(website).netloc.lower()
                if source_domain == website_domain or website_domain.endswith('.' + source_domain):
                    return 1.0
                return 0.8
            except:
                return 0.8
        return 0.8
    
    # Medium confidence: article, news
    if source_type in ['article', 'news']:
        return 0.6
    
    # Low confidence: unknown, proprietary_database
    if source_type in ['unknown', 'proprietary_database']:
        return 0.3
    
    return 0.5


def check_generic_description(lead: Dict) -> bool:
    """
    Check if description is too generic.
    
    Returns:
        True if description is generic
    """
    description = lead.get('description', '').lower()
    business = lead.get('business', '').lower()
    
    if not description:
        return True  # Missing description is considered generic
    
    generic_phrases = [
        'leading company', 'established business', 'professional services',
        'quality service', 'customer satisfaction', 'excellence', 'innovation'
    ]
    
    # If description is very short or contains only generic phrases
    if len(description) < 20:
        return True
    
    # Count generic phrases
    generic_count = sum(1 for phrase in generic_phrases if phrase in description)
    if generic_count >= 3:
        return True
    
    return False


def validate_and_score_lead(lead: Dict, check_duplicate_func=None) -> Tuple[bool, float, Optional[str], Dict]:
    """
    Comprehensive lead validation and scoring.
    
    Args:
        lead: Lead dictionary to validate
        check_duplicate_func: Optional function to check for duplicates (email -> bool)
    
    Returns:
        (is_valid, score, rejection_reason, validation_details)
        - is_valid: True if lead passes all instant-reject checks
        - score: Lead quality score (0.0 to 1.0)
        - rejection_reason: None if valid, error message if rejected
        - validation_details: Detailed validation results
    """
    validation_details = {
        'instant_reject': False,
        'rejection_reason': None,
        'email_validation': {},
        'linkedin_validation': {},
        'field_validation': {},
        'quality_checks': {},
        'final_score': 0.0
    }
    
    # ========================================================================
    # 🔴 INSTANT REJECT CHECKS (score = 0)
    # ========================================================================
    
    # 1. Check required fields
    has_all_fields, missing_fields = check_required_fields(lead)
    validation_details['field_validation'] = {
        'has_all_required': has_all_fields,
        'missing_fields': missing_fields
    }
    if not has_all_fields:
        validation_details['instant_reject'] = True
        validation_details['rejection_reason'] = f"Missing required fields: {', '.join(missing_fields)}"
        return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # 2. Validate email format
    email_valid, email_error = validate_email_format(lead.get('email', ''))
    validation_details['email_validation'] = {
        'is_valid': email_valid,
        'error': email_error
    }
    if not email_valid:
        validation_details['instant_reject'] = True
        validation_details['rejection_reason'] = f"Invalid email: {email_error}"
        return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # 2b. Check name-email matching (CRITICAL validator requirement - 26 patterns)
    email = lead.get('email', '')
    full_name = lead.get('full_name', '')
    if email and full_name:
        name_email_match, name_email_error = _check_name_email_match(email, full_name)
        validation_details['email_validation']['name_email_match'] = {
            'matches': name_email_match,
            'error': name_email_error
        }
        if not name_email_match:
            validation_details['instant_reject'] = True
            validation_details['rejection_reason'] = f"Name-email mismatch: {name_email_error}"
            return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # 3. Validate LinkedIn URL
    linkedin_valid, linkedin_error = validate_linkedin_url(lead.get('linkedin', ''))
    validation_details['linkedin_validation'] = {
        'is_valid': linkedin_valid,
        'error': linkedin_error
    }
    if not linkedin_valid:
        validation_details['instant_reject'] = True
        validation_details['rejection_reason'] = f"Invalid LinkedIn URL: {linkedin_error}"
        return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # 4. Check for duplicates
    if check_duplicate_func:
        email = lead.get('email', '')
        if check_duplicate_func(email):
            validation_details['instant_reject'] = True
            validation_details['rejection_reason'] = "Duplicate email already submitted"
            return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # 5. Check for hallucinated info
    hallucination_valid, hallucination_error = detect_hallucinated_info(lead)
    validation_details['quality_checks']['hallucination_check'] = {
        'is_valid': hallucination_valid,
        'error': hallucination_error
    }
    if not hallucination_valid:
        validation_details['instant_reject'] = True
        validation_details['rejection_reason'] = f"Hallucinated info detected: {hallucination_error}"
        return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # 6. Check for PII violations
    pii_valid, pii_error = check_pii_violations(lead)
    validation_details['quality_checks']['pii_check'] = {
        'is_valid': pii_valid,
        'error': pii_error
    }
    if not pii_valid:
        validation_details['instant_reject'] = True
        validation_details['rejection_reason'] = f"PII violation: {pii_error}"
        return False, 0.0, validation_details['rejection_reason'], validation_details
    
    # ========================================================================
    # 🟡 PARTIAL SCORE CHECKS
    # ========================================================================
    
    score = 0.5  # Base score for passing instant reject checks
    
    # 1. Role relevance (0.0 to 1.0, weighted 0.2)
    role_relevant, role_score = check_role_relevance(lead)
    validation_details['quality_checks']['role_relevance'] = {
        'is_relevant': role_relevant,
        'score': role_score
    }
    if role_relevant:
        score += role_score * 0.2
    else:
        score -= 0.1  # Penalty for irrelevant role
    
    # 2. Generic description check (penalty)
    is_generic = check_generic_description(lead)
    validation_details['quality_checks']['generic_description'] = {
        'is_generic': is_generic
    }
    if is_generic:
        score -= 0.1
    
    # 3. Source confidence (0.0 to 1.0, weighted 0.15)
    source_confidence = check_source_confidence(lead)
    validation_details['quality_checks']['source_confidence'] = {
        'score': source_confidence
    }
    score += source_confidence * 0.15
    
    # ========================================================================
    # 🟢 HIGH SCORE BONUSES
    # ========================================================================
    
    # 1. Business email matches domain (+0.15)
    email_matches_domain = check_email_domain_match(lead.get('email', ''), lead.get('website', ''))
    validation_details['quality_checks']['email_domain_match'] = {
        'matches': email_matches_domain
    }
    if email_matches_domain:
        score += 0.15
    
    # 2. LinkedIn exists and is valid (+0.1)
    if lead.get('linkedin') and linkedin_valid:
        validation_details['quality_checks']['linkedin_exists'] = True
        score += 0.1
    
    # 3. Source URL is clear and matches website (+0.1)
    source_url = lead.get('source_url', '')
    website = lead.get('website', '')
    if source_url and website:
        try:
            source_domain = urlparse(source_url).netloc.lower()
            website_domain = urlparse(website).netloc.lower()
            if source_domain == website_domain:
                validation_details['quality_checks']['source_matches_website'] = True
                score += 0.1
        except:
            pass
    
    # 4. No PII violations (already checked, but add bonus if clean)
    if pii_valid:
        score += 0.05
    
    # ========================================================================
    # FINAL SCORE NORMALIZATION
    # ========================================================================
    
    # Clamp score between 0.0 and 1.0
    score = max(0.0, min(1.0, score))
    validation_details['final_score'] = score
    
    return True, score, None, validation_details

