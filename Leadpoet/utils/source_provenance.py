"""
Source Provenance Validation Module

Validates lead sources against regulatory requirements:
- Checks against restricted data broker denylist
- Validates domain age (≥7 days)
- Verifies URL reachability
- Categorizes source types for compliance tracking
"""

import aiohttp
import bittensor as bt
import hashlib
import os
import re
from typing import Tuple, Optional, Dict
from dataclasses import dataclass
from datetime import datetime, timezone


# Restricted sources denylist - prohibited data brokers and APIs
RESTRICTED_SOURCES = [
    "zoominfo.com",
    "apollo.io",
    "people-data-labs.com",
    "peopledatalabs.com",
    "rocketreach.co",
    "hunter.io",
    "snov.io",
    "lusha.com",
    "clearbit.com",
    "leadiq.com",
]

DENYLIST_VERSION = "v1.0"

NICKNAME_MAP = {
    "bob": "robert",
    "bobby": "robert",
    "rob": "robert",
    "robby": "robert",
    "will": "william",
    "bill": "william",
    "billy": "william",
    "liz": "elizabeth",
    "beth": "elizabeth",
    "lizzy": "elizabeth",
    "mike": "michael",
    "mickey": "michael",
    "bryan": "brian",
    "bryant": "brian",
    "ryan": "brian",
    "jen": "jennifer",
    "jenny": "jennifer",
    "kat": "katherine",
    "kate": "katherine",
    "katie": "katherine",
    "alex": "alexander",
    "sue": "susan",
    "suzie": "susan",
}

@dataclass
class ProvenanceEvidence:
    source_url: Optional[str] = None
    source_excerpt: Optional[str] = None
    source_locator: Optional[str] = None
    source_retrieved_at: Optional[str] = None
    source_section_hash: Optional[str] = None
    source_page_hash: Optional[str] = None
    email_source: Optional[str] = None  # ON_PAGE, INFERRED, ENRICHED, UNKNOWN
    email_found_in_source: Optional[bool] = None
    email_source_url: Optional[str] = None

    @staticmethod
    def from_lead(lead: dict) -> "ProvenanceEvidence":
        return ProvenanceEvidence(
            source_url=lead.get("source_url"),
            source_excerpt=lead.get("source_excerpt"),
            source_locator=lead.get("source_locator"),
            source_retrieved_at=lead.get("source_retrieved_at"),
            source_section_hash=lead.get("section_text_hash") or lead.get("source_section_hash") or lead.get("source_content_hash"),
            source_page_hash=lead.get("source_page_hash"),
            email_source=lead.get("email_source"),
            email_found_in_source=lead.get("email_found_in_source"),
            email_source_url=lead.get("email_source_url") or lead.get("source_url"),
        )

def _provenance_debug_enabled() -> bool:
    return os.environ.get("PROVENANCE_DEBUG", "").lower() in {"1", "true", "yes"}

def _normalize_text_simple(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()

def _hash_normalized(text: str) -> str:
    norm = _normalize_text_simple(text)
    return hashlib.sha256(norm.encode()).hexdigest() if norm else ""

ROLE_EQUIV = {
    "coo": "chief operating officer",
    "cfo": "chief financial officer",
    "ceo": "chief executive officer",
    "cto": "chief technology officer",
    "cmo": "chief marketing officer",
    "cso": "chief sales officer",
    "cio": "chief information officer",
    "vp": "vice president",
}

def roles_match(role: Optional[str], text: str) -> bool:
    if not role or not text:
        return False
    role_norm = _normalize_text_simple(role)
    text_norm = _normalize_text_simple(text)
    if not role_norm or not text_norm:
        return False
    if role_norm in text_norm:
        return True
    if role_norm in ROLE_EQUIV:
        expanded = ROLE_EQUIV[role_norm]
        return expanded in text_norm
    # If role is expanded, also check abbreviation
    for abbr, expanded in ROLE_EQUIV.items():
        if expanded == role_norm and abbr in text_norm.split():
            return True
    return False

def _locate_section_by_locator(html: str, locator: Optional[str]) -> Optional[str]:
    if not html or not locator:
        return None
    loc = locator.strip()
    lower = html.lower()
    if loc.startswith("#"):
        target = loc[1:].lower()
        # naive search for id="target"
        m = re.search(rf'id=["\']{re.escape(target)}["\'](.*?)>', lower)
        if m:
            # grab window around id
            idx = m.start()
            return html[max(0, idx-200): idx+500]
    # class selector .class
    if loc.startswith("."):
        cls = loc[1:].lower()
        m = re.search(rf'class=["\'][^"\']*{re.escape(cls)}[^"\']*["\']', lower)
        if m:
            idx = m.start()
            return html[max(0, idx-200): idx+500]
    # generic contains
    if loc:
        idx = lower.find(loc.lower())
        if idx != -1:
            return html[max(0, idx-200): idx+500]
    return None

def normalize_person_name(name: Optional[str]) -> Tuple[Optional[str], Optional[str], str]:
    """Return (first, last, normalized_string) with nickname expansion and whitespace collapse."""
    if not name:
        return None, None, ""
    cleaned = _normalize_text_simple(name)
    parts = cleaned.split()
    if not parts:
        return None, None, ""
    first = parts[0]
    # Handle prefixes like O'Connor -> combine first two tokens if first is 1-2 letters
    if len(parts) >= 2 and len(parts[-2]) <= 2:
        last = parts[-2] + parts[-1]
    else:
        last = parts[-1] if len(parts) > 1 else None
    # Expand nickname to canonical form for matching
    canonical_first = NICKNAME_MAP.get(first, first)
    norm_str = " ".join([canonical_first] + parts[1:])
    return canonical_first, last, norm_str

def names_match_in_text(name: Optional[str], text: str) -> bool:
    """Check if normalized name matches text with exact last name and nickname-aware first name."""
    if not name or not text:
        return False
    first, last, norm = normalize_person_name(name)
    if not norm or not last:
        return False
    text_norm = _normalize_text_simple(text)
    tokens = set(text_norm.split())
    # Require last name exact
    if last not in tokens:
        return False
    # Allow nickname-equivalent first name
    original_first = _normalize_text_simple(name).split()[0] if name else ""
    return first in tokens or original_first in tokens or norm.split()[0] in tokens


def is_restricted_source(domain: str) -> bool:
    """
    Check if domain is in restricted sources denylist.
    
    Args:
        domain: Domain name to check (e.g., "example.com")
        
    Returns:
        True if domain should be blocked, False otherwise
        
    Security:
        Prevents miners from using prohibited data brokers without proper
        resale agreements. Validators will reject leads from these sources
        unless license_doc_hash is provided.
    """
    if not domain:
        return False
    
    domain_lower = domain.lower().strip()
    
    # Remove www. prefix
    if domain_lower.startswith("www."):
        domain_lower = domain_lower[4:]
    
    # Check exact match
    if domain_lower in RESTRICTED_SOURCES:
        return True
    
    # Check if any restricted domain is contained (subdomain check)
    for restricted in RESTRICTED_SOURCES:
        if restricted in domain_lower:
            return True
    
    return False


def get_denylist_info() -> dict:
    """
    Return denylist metadata for audit logs.
    
    Returns:
        Dictionary with version, count, and list of restricted sources
    """
    return {
        "version": DENYLIST_VERSION,
        "count": len(RESTRICTED_SOURCES),
        "sources": RESTRICTED_SOURCES
    }


async def validate_source_url(url: str, source_type: str) -> Tuple[bool, str]:
    """
    Validate source URL against regulatory requirements.
    
     Performs three checks:
     1. Domain not in denylist
     2. Domain age ≥ 7 days
     3. URL sanity (HTTP HEAD reachability) with production-safe relaxations:
         - 200/3xx → ACCEPT
         - 403     → ACCEPT (bot-protected but valid)
         - 404/410 → REJECT
         - SSL errors → WARN, ACCEPT
         - Other network errors/timeouts → WARN, ACCEPT (page-type is enforced elsewhere)
    
    Args:
        url: Source URL to validate (REQUIRED)
        source_type: Source type to verify against url - REQUIRED for security validation
        
    Returns:
        Tuple of (is_valid, reason)
        - is_valid: True if all checks pass, False otherwise
        - reason: Explanation of validation result
        
    Security:
        This prevents miners from submitting leads from:
        - Restricted data brokers (without license)
        - Newly created/suspicious domains
        - Unreachable/fake URLs
        - Spoofing proprietary_database to bypass validation
    """
    if not url:
        return False, "No source URL provided"
    
    if not source_type:
        return False, "No source_type provided (required for validation)"
    
    # Special case: Only proprietary databases can skip URL validation
    # SECURITY: Both source_url AND source_type must be "proprietary_database"
    # This prevents miners from bypassing validation by just setting url="proprietary_database"
    if url.lower() == "proprietary_database":
        if source_type.lower() == "proprietary_database":
            return True, "Valid source type: proprietary_database"
        else:
            return False, f"Security violation: source_url is 'proprietary_database' but source_type is '{source_type}'. Both must match."
    
    # Normalize URL: Add https:// if no protocol specified
    # This handles cases like "tether.to" → "https://tether.to"
    from urllib.parse import urlparse
    if not url.startswith(('http://', 'https://')):
        url = f"https://{url}"
    
    # Parse domain from URL
    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path
        
        # Clean up domain (remove port, etc.)
        if ':' in domain:
            domain = domain.split(':')[0]
    except Exception as e:
        return False, f"Invalid URL format: {str(e)}"
    
    if not domain:
        return False, "Could not extract domain from URL"
    
    # Check 1: Denylist validation
    if is_restricted_source(domain):
        return False, f"Domain {domain} is in restricted source denylist"
    
    # Check 2: Domain age validation (≥7 days)
    # Import domain age check from validator automated_checks
    try:
        from validator_models.automated_checks import check_domain_age
        
        # Create mock lead object for domain age check
        lead_mock = {"website": url}
        age_valid, age_reason = await check_domain_age(lead_mock)
        
        if not age_valid:
            return False, age_reason
    except ImportError:
        # If check_domain_age not available, log warning but don't fail
        bt.logging.warning("Domain age check not available - skipping")
    except Exception as e:
        bt.logging.debug(f"Domain age check failed: {e}")
        # Don't fail validation if age check has issues
        pass
    
    # Check 3: URL reachability (relaxed for production safety)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.head(url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=True) as response:
                status = int(response.status)
                # ACCEPT: OK and redirects
                if status in [200, 301, 302, 303, 307, 308]:
                    return True, "Source URL validated"
                # ACCEPT: Common bot protections
                if status == 403:
                    return True, "Source URL 403 (bot-protected) – accepted"
                # REJECT: Definitive not found/gone
                if status in [404, 410]:
                    return False, f"Source URL returned status {status} (not found/gone)"
                # OTHERWISE: WARN but accept (validators will enforce page-type)
                return True, f"Source URL returned status {status} – accepted with warning"
    except Exception as e:
        # SSL/cert issues: warn and accept per spec
        msg = str(e)
        if 'SSL' in msg or 'ssl' in msg or 'certificate' in msg:
            return True, f"SSL warning during source check: {msg} – accepted"
        # Network timeouts/unreachable: warn and accept; page-type gate runs later
        return True, f"Source URL network warning: {msg} – accepted"
    except Exception as e:
        return False, f"Error validating source URL: {str(e)}"


# ===== Strict Provenance Evidence Capture and Validation =====

def mask_name(name: Optional[str]) -> str:
    """Mask full name: 'John Doe' -> 'J*** D***'."""
    if not name:
        return "***"
    parts = str(name).strip().split()
    masked = []
    for p in parts:
        if p:
            masked.append(f"{p[0]}***")
    return " ".join(masked) if masked else "***"

def mask_email(email: Optional[str]) -> str:
    if not email or "@" not in str(email):
        return "***@***"
    local, domain = str(email).split("@", 1)
    return f"{local[:1]}***@{domain[:3]}..."

async def fetch_page_text(url: str) -> Tuple[bool, str, str]:
    """Fetch page content (GET) and return (ok, text, error)."""
    try:
        # Ensure protocol
        if not url.startswith(('http://', 'https://')):
            url = f"https://{url}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15), allow_redirects=True) as resp:
                text = await resp.text()
                return True, text, ""
    except Exception as e:
        return False, "", str(e)

def _contains_email(text: str, email: Optional[str]) -> bool:
    if not email:
        return False
    return email.lower() in text.lower()

def _find_locator(html: str, name: str) -> Optional[str]:
    """Best-effort locator: anchor containing name or id attribute near name."""
    try:
        lower = html.lower()
        name_l = name.lower()
        # Find an anchor or id around the name
        # Simple heuristics without external parser
        idx = lower.find(name_l)
        if idx == -1:
            return None
        window = lower[max(0, idx-500): idx+500]
        m_id = re.search(r'id=[\"\']([a-z0-9_\-]+)[\"\']', window)
        if m_id:
            return f"#${m_id.group(1)}"
        m_anchor = re.search(r'<a[^>]*href=\"([^\"]+)\"[^>]*>', window)
        if m_anchor:
            return m_anchor.group(1)
        return None
    except Exception:
        return None

def extract_evidence_from_html(html: str, name: Optional[str], role: Optional[str], email: Optional[str]) -> Dict[str, Optional[str]]:
    """Extract source excerpt containing the person's name + role (and email if present)."""
    if not html:
        return {
            "source_excerpt": None,
            "source_content_hash": None,
            "source_retrieved_at": None,
            "source_locator": None,
            "section_text_hash": None,
            "email_present": False,
            "name_found": False,
        }
    text = re.sub(r'\s+', ' ', html)
    name_ok = bool(name and name.strip())
    role_ok = bool(role and role.strip())
    source_excerpt = None
    name_found = names_match_in_text(name, text) if name_ok else False
    if name_ok and name_found:
        name_l = str(name).strip()
        # Find a small window around the name
        idx = text.lower().find(name_l.lower())
        if idx != -1:
            start = max(0, idx - 200)
            end = min(len(text), idx + 200)
            excerpt = text[start:end]
            # If role exists, ensure it's nearby
            if role_ok:
                if role.lower() in excerpt.lower():
                    source_excerpt = excerpt
                else:
                    # Try larger window
                    start = max(0, idx - 500)
                    end = min(len(text), idx + 500)
                    excerpt2 = text[start:end]
                    if role.lower() in excerpt2.lower():
                        source_excerpt = excerpt2
                    else:
                        # Fallback: keep excerpt even if role not found (validator will check role separately)
                        source_excerpt = excerpt2
            else:
                source_excerpt = excerpt
    # Email presence
    email_present = _contains_email(text, email)
    locator = _find_locator(html, name or "") if name_ok else None
    # Hash normalized excerpt (or whole text if excerpt missing)
    normalized = (source_excerpt or text)[:5000]
    content_hash = hashlib.sha256(normalized.encode()).hexdigest()
    retrieved_at = datetime.now(timezone.utc).isoformat()
    return {
        "source_excerpt": source_excerpt,
        "source_content_hash": content_hash,
        "section_text_hash": content_hash,
        "source_retrieved_at": retrieved_at,
        "source_locator": locator,
        "email_present": email_present,
        "name_found": name_found,
    }

def validate_provenance_with_html(lead: dict, source_url: str, source_type: str, html: str) -> Tuple[bool, str, Dict[str, Optional[str]]]:
    """Validate provenance evidence in provided HTML and return evidence fields."""
    debug = _provenance_debug_enabled()
    name = lead.get("full_name") or lead.get("name")
    role = lead.get("role") or lead.get("title")
    email = lead.get("email")
    name_found_html = names_match_in_text(name, html) if html else False
    evidence = ProvenanceEvidence.from_lead(lead)

    # Email provenance: if email provided but not sourced on-page, fail fast
    email_source = (evidence.email_source or "").upper()
    if email and email_source and email_source != "ON_PAGE":
        _dbg("email_not_found")
        return False, "email_not_found", evidence.__dict__
    def _dbg(reason: str):
        if debug:
            print(
                f"[provenance_debug] reason={reason} name={mask_name(name)} role={_normalize_text_simple(role or '')} "
                f"source_url={(source_url or '')[:80]} email={mask_email(email)} locator={evidence.source_locator}"
            )

    # If pre-attached evidence exists, validate it first without network reliance
    if evidence.source_excerpt:
        name_match = names_match_in_text(name, evidence.source_excerpt)
        role_match = roles_match(role, evidence.source_excerpt) if role else True
        email_present = _contains_email(evidence.source_excerpt, email)
        if debug:
            print(f"[provenance_debug] evidence_precheck name_match={name_match} role_match={role_match} locator={evidence.source_locator} hash_present={bool(evidence.source_section_hash)}")
        if not name_match:
            _dbg("name_mismatch")
            return False, "name_mismatch", evidence.__dict__
        if role and not role_match:
            _dbg("role_mismatch")
            return False, "role_mismatch", evidence.__dict__
        verified_exempt = source_type in {"licensed_resale", "proprietary_database"}
        if not verified_exempt and email and not email_present:
            _dbg("email_not_found")
            return False, "email_not_found", evidence.__dict__
        return True, "ok", evidence.__dict__

    fields = extract_evidence_from_html(html, name, role, email)
    is_leadership_list = "leadership" in (source_url or "").lower()

    if debug:
        print(
            f"[provenance_debug] fetched ok name_found={fields.get('name_found')} source_excerpt_present={bool(fields['source_excerpt'])} "
            f"email_present={fields['email_present']} name_norm={normalize_person_name(name)[2]} role_norm={_normalize_text_simple(role or '')}"
        )

    if is_leadership_list and not (fields.get("name_found") or name_found_html):
        _dbg("no_person_section")
        return False, "no_person_section", fields

    verified_exempt = source_type in {"licensed_resale", "proprietary_database"}
    if not verified_exempt and email and not fields["email_present"]:
        _dbg("email_not_found")
        return False, "email_not_found", fields

    if not fields["source_excerpt"]:
        return False, "excerpt_missing", fields

    # Ensure name/role match inside excerpt
    if not names_match_in_text(name, fields["source_excerpt"]):
        _dbg("name_mismatch")
        return False, "name_mismatch", fields
    if role and not roles_match(role, fields["source_excerpt"]):
        _dbg("role_mismatch")
        return False, "role_mismatch", fields

    return True, "ok", fields

async def enforce_strict_provenance(lead: dict, source_url: str, source_type: str) -> Tuple[bool, str, Dict[str, Optional[str]]]:
    """Fetch page and validate strict provenance; returns (ok, reason, evidence_fields)."""
    debug = _provenance_debug_enabled()
    evidence = ProvenanceEvidence.from_lead(lead)
    # If evidence already attached, validate without fetching first
    if evidence.source_excerpt:
        ok, reason, fields = validate_provenance_with_html(lead, source_url, source_type, html="")
        if ok:
            return ok, reason, fields
    ok, html, err = await fetch_page_text(source_url)
    if not ok:
        if debug:
            print(f"[provenance_debug] fetch_failed error={err[:120]}")
        return False, "fetch_failed", {
            "source_excerpt": evidence.source_excerpt,
            "source_section_hash": evidence.source_section_hash,
            "source_retrieved_at": evidence.source_retrieved_at,
            "source_locator": evidence.source_locator,
            "email_present": False,
        }

    # If locator exists, try to locate section and compare hash/name/role
    if evidence.source_locator:
        section_html = _locate_section_by_locator(html, evidence.source_locator)
        if not section_html:
            return False, "locator_missing", evidence.__dict__
        section_hash = _hash_normalized(section_html)
        if evidence.source_section_hash and section_hash and section_hash != evidence.source_section_hash:
            if debug:
                print(f"[provenance_debug] hash_mismatch expected={evidence.source_section_hash[:8]} actual={section_hash[:8]}")
            return False, "hash_mismatch", evidence.__dict__
        # Validate with the section HTML to ensure name/role present
        ok, reason, fields = validate_provenance_with_html(lead, source_url, source_type, section_html)
        if ok:
            fields["source_section_hash"] = section_hash or fields.get("source_section_hash")
            return True, "ok", fields
        else:
            if debug:
                print(f"[provenance_debug] locator_section_validation_failed reason={reason}")
            return False, reason, fields

    # Fallback: validate against full page
    return validate_provenance_with_html(lead, source_url, source_type, html)


def determine_source_type(url: str, lead: dict) -> str:
    """
    Determine source type based on URL and lead metadata.
    
    Source types (in priority order):
    1. licensed_resale - Has license_doc_hash (data broker with resale agreement)
    2. proprietary_database - Has proprietary_database_name
    3. first_party_form - URL contains "contact" or "form"
    4. public_registry - LinkedIn, Crunchbase, Companies House, .gov
    5. company_site - Default (direct company website)
    
    Args:
        url: Source URL
        lead: Lead data dictionary (may contain license_doc_hash, etc.)
        
    Returns:
        Source type string: "public_registry", "company_site", "first_party_form",
        "licensed_resale", or "proprietary_database"
        
    Usage:
        This categorization helps validators understand the legitimacy and
        compliance status of each lead source.
    """
    if not url:
        return "company_site"  # Default
    
    url_lower = url.lower()
    
    # Priority 1: Check for licensed resale indicators
    if lead.get("license_doc_hash"):
        return "licensed_resale"
    
    # Priority 2: Check for proprietary database indicators
    if lead.get("proprietary_database_name"):
        return "proprietary_database"
    
    # Priority 3: Check for first-party form indicators
    if "contact" in url_lower or "form" in url_lower or "/submit" in url_lower:
        return "first_party_form"
    
    # Priority 4: Check for public registry indicators
    registry_domains = [
        "linkedin.com",
        "crunchbase.com",
        "companieshouse.gov.uk",
        ".gov",
        "sec.gov",
        "data.gov",
        "opencorporates.com",
    ]
    
    for registry in registry_domains:
        if registry in url_lower:
            return "public_registry"
    
    # Priority 5: Default to company site
    return "company_site"


def extract_domain_from_url(url: str) -> str:
    """
    Extract clean domain from URL.
    
    Args:
        url: Full URL string
        
    Returns:
        Clean domain name (e.g., "example.com")
    """
    from urllib.parse import urlparse
    
    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path
        
        # Remove port
        if ':' in domain:
            domain = domain.split(':')[0]
        
        # Remove www. prefix
        if domain.startswith("www."):
            domain = domain[4:]
        
        return domain.lower()
    except Exception:
        return ""


def validate_licensed_resale(lead: dict) -> Tuple[bool, str]:
    """
    Validate licensed resale submission.
    
    For leads with source_type = "licensed_resale", this validates that:
    1. license_doc_hash is present
    2. license_doc_hash is valid SHA-256 format (64 hex characters)
    
    Args:
        lead: Lead data dictionary
        
    Returns:
        Tuple of (is_valid, reason)
        - is_valid: True if validation passes (or not applicable), False if fails
        - reason: Explanation of validation result
        
    Usage:
        Miners using restricted data brokers (ZoomInfo, Apollo, etc.) can still
        submit leads IF they have a valid resale agreement. They must provide
        the SHA-256 hash of their license document for verification.
    """
    if lead.get("source_type") != "licensed_resale":
        return True, "Not a licensed resale submission"
    
    # Require license_doc_hash for resale submissions
    license_hash = lead.get("license_doc_hash", "")
    if not license_hash:
        return False, "Licensed resale requires license_doc_hash"
    
    # Validate hash format (SHA-256 = 64 hex chars)
    if not re.match(r'^[a-fA-F0-9]{64}$', license_hash):
        return False, "Invalid license_doc_hash format (must be SHA-256: 64 hex characters)"
    
    return True, "Licensed resale validated"


def generate_license_doc_hash(file_path: str) -> str:
    """
    Generate SHA-256 hash of license document.
    
    Miners call this to get the hash for their resale agreement document.
    The hash is then included in lead submissions to prove they have
    authorization to resell data from restricted sources.
    
    Args:
        file_path: Path to the license document file (PDF, image, etc.)
        
    Returns:
        SHA-256 hash as 64-character hexadecimal string
        
    Example Usage:
        ```python
        from Leadpoet.utils.source_provenance import generate_license_doc_hash
        
        # One-time: Generate hash of your license agreement
        license_hash = generate_license_doc_hash("path/to/resale_agreement.pdf")
        print(f"Your license hash: {license_hash}")
        
        # Add to each lead from licensed source
        lead["source_type"] = "licensed_resale"
        lead["license_doc_hash"] = license_hash
        lead["license_doc_url"] = "https://yourdomain.com/license-proof.pdf"  # Optional
        ```
        
    Security:
        The hash creates a cryptographic proof that the miner has the document.
        Validators can verify the hash matches if the document is shared.
    """
    try:
        with open(file_path, 'rb') as f:
            file_content = f.read()
        
        file_hash = hashlib.sha256(file_content).hexdigest()
        
        bt.logging.info(f"✅ Generated license document hash: {file_hash[:16]}...")
        return file_hash
        
    except FileNotFoundError:
        bt.logging.error(f"❌ License document not found: {file_path}")
        raise
    except Exception as e:
        bt.logging.error(f"❌ Error generating license hash: {e}")
        raise

