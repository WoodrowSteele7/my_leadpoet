"""
Robust lead submission pipeline with quality scoring, cooldown control, and retry logic.

Key responsibilities:
- LeadQualityScore: Rank leads by professional quality (email, name, role, etc.)
- CooldownController: Track and enforce rate limit windows from gateway
- SubmitPipeline: Multi-stage submission with validation, signing, upload, verify
- Observability: Structured logging without exposing secrets
"""

import hashlib
import json
import time
import logging
import random
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

# Generic email patterns (often not decision makers)
GENERIC_EMAIL_PREFIXES = {
    'info', 'hello', 'contact', 'support', 'sales', 'admin', 'noreply',
    'no-reply', 'donotreply', 'accounts', 'team', 'service', 'help', 'ask'
}

# Senior/decision-maker role keywords (validators favor these)
SENIOR_KEYWORDS = {
    'ceo', 'cto', 'cfo', 'president', 'founder', 'director',
    'vp ', 'vice president', 'head of', 'chief', 'executive',
    'owner', 'partner', 'manager', 'partner'
}

# United States country synonyms for normalization
US_COUNTRY_SYNONYMS = {
    'us', 'usa', 'u.s.', 'u.s', 'united states', 'united states of america',
}

# US state abbreviation to full name
US_STATE_ABBR_TO_NAME = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California',
    'CO': 'Colorado', 'CT': 'Connecticut', 'DE': 'Delaware', 'FL': 'Florida', 'GA': 'Georgia',
    'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa',
    'KS': 'Kansas', 'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland',
    'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri',
    'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey',
    'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio',
    'OK': 'Oklahoma', 'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island', 'SC': 'South Carolina',
    'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont',
    'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming',
    'DC': 'District of Columbia'
}

# Common city to state deterministic lookup (lowercased keys)
CITY_TO_STATE = {
    'las vegas': 'Nevada',
    'new york': 'New York',
    'los angeles': 'California',
    'san francisco': 'California',
    'chicago': 'Illinois',
    'seattle': 'Washington',
    'miami': 'Florida',
    'dallas': 'Texas',
}

def normalize_country(country: Optional[str]) -> str:
    """Normalize country value; unify US naming to 'United States'."""
    if not country:
        return ""
    c = str(country).strip().lower()
    if c in US_COUNTRY_SYNONYMS:
        return "United States"
    # Title-case for other countries to be consistent
    return str(country).strip()

def normalize_state(state: Optional[str]) -> Optional[str]:
    """Normalize US state; accept abbreviations and full names; return full name."""
    if not state:
        return None
    s = str(state).strip()
    if not s:
        return None
    up = s.upper()
    if up in US_STATE_ABBR_TO_NAME:
        return US_STATE_ABBR_TO_NAME[up]
    # Try title-cased full name
    name = s.strip()
    # Validate against known names (case-insensitive)
    for abbr, full in US_STATE_ABBR_TO_NAME.items():
        if name.lower() == full.lower():
            return full
    return None

def city_to_state_lookup(city: Optional[str]) -> Optional[str]:
    """Deterministic city→state mapping for common US cities. Returns full state name or None."""
    if not city:
        return None
    c = str(city).strip().lower()
    return CITY_TO_STATE.get(c)


@dataclass
class LeadQualityResult:
    """Result of lead quality scoring."""
    score: float  # 0.0 to 1.0
    reasons: List[str] = field(default_factory=list)
    
    def __str__(self) -> str:
        return f"Score={self.score:.2f} | {', '.join(self.reasons)}"


def is_generic_email(email: str) -> bool:
    """Check if email has generic prefix (likely not decision maker)."""
    if not email:
        return True
    local_part = email.split('@')[0].lower()
    base = re.sub(r'\d+$', '', local_part)
    return base in GENERIC_EMAIL_PREFIXES

def is_plausible_name(name: str) -> bool:
    """Basic name plausibility check."""
    if not name or len(name) < 2:
        return False
    parts = name.split()
    if len(parts) < 1 or len(parts) > 4:
        return False
    for part in parts:
        if len(part) > 30 or not all(c.isalpha() or c in "-'" for c in part):
            return False
    return True
def is_senior_role(role: str) -> bool:
    """Check if role suggests decision-maker seniority."""
    if not role:
        return False
    lower_role = role.lower()
    return any(kw in lower_role for kw in SENIOR_KEYWORDS)

def score_lead(lead: Dict) -> LeadQualityResult:
    """
    Score a lead on a 0.0-1.0 scale using multiple quality factors:
    - Required fields present
    - Email professionalism (non-generic)
    - Email domain matches website
    - Plausible full name
    - Seniority of role
    - Valid source URL
    - Geography + industry completeness
    - Description depth
    """
    score = 0.5
    reasons: List[str] = []

    # Required fields
    required = ["email", "full_name", "business", "website", "industry", "source_url", "city"]
    missing = [f for f in required if not str(lead.get(f, "")).strip()]
    if missing:
        score -= 0.1
        reasons.append(f"Missing {', '.join(missing)}")
    else:
        score += 0.1
        reasons.append("All required fields")

    # Email quality
    email = str(lead.get("email", "")).strip().lower()
    if is_generic_email(email):
        score -= 0.15
        reasons.append("Generic email")
    else:
        score += 0.15
        reasons.append("Professional email")

    # Email domain matches website
    try:
        website = str(lead.get("website", "")).strip().lower()
        if website and email and "@" in email:
            website_domain = website.replace("http://", "").replace("https://", "").replace("www.", "").split("/")[0]
            email_domain = email.split("@", 1)[1]
            if website_domain and email_domain and website_domain in email_domain:
                score += 0.1
                reasons.append("Email domain matches website")
            else:
                score -= 0.05
    except Exception:
        pass

    # Name plausibility
    full_name = str(lead.get("full_name", "")).strip()
    if full_name:
        if is_plausible_name(full_name):
            score += 0.1
            reasons.append("Plausible name")
        else:
            score -= 0.1
            reasons.append("Implausible name")

    # Role seniority
    role = str(lead.get("role", "")).strip()
    if role:
        if is_senior_role(role):
            score += 0.15
            reasons.append("Senior/decision-maker role")
        else:
            score += 0.05

    # Valid source URL
    source_url = str(lead.get("source_url", "")).strip()
    if source_url and (source_url.startswith("http://") or source_url.startswith("https://")):
        score += 0.1
        reasons.append("Valid HTTP source")
    elif source_url:
        score -= 0.05

    # Geography + industry
    industry = str(lead.get("industry", "")).strip()
    city = str(lead.get("city", "")).strip()
    country_norm = normalize_country(lead.get("country", ""))
    state_norm = normalize_state(lead.get("state", ""))
    if industry and city:
        score += 0.1
        reasons.append("Complete geography+industry")
    elif industry or city:
        score += 0.05

    # Additional penalty: US leads should include state
    if country_norm == "United States":
        if not state_norm:
            score -= 0.1
            reasons.append("Missing state for US")

    # Description depth
    description = str(lead.get("description", "")).strip()
    if description and len(description) > 50:
        score += 0.05
        reasons.append("Detailed description")

    score = max(0.0, min(1.0, score))
    return LeadQualityResult(score=score, reasons=reasons)


def deterministic_tiebreak_key(lead: Dict, score: float) -> Tuple:
    """Deterministic ranking: higher score first, then stable hash for tie-breaking."""
    lead_hash = hashlib.sha256(
        json.dumps(lead, sort_keys=True, default=str).encode()
    ).hexdigest()[:8]
    return (-score, lead_hash)  # Negative for descending order


@dataclass
class CooldownController:
    """
    Manages submission cooldown windows.
    
    When gateway returns 429/400 with rate limit info, this controller:
    - Parses the cooldown duration
    - Sets next_allowed_submit_time
    - Persists to disk (survives process restart)
    - Adds small random jitter to avoid thundering herd
    """
    next_allowed_submit_time: float = field(default_factory=float)
    cooldown_file: Optional[Path] = None
    
    def __post_init__(self):
        """Initialize with current time and optionally load persisted cooldown."""
        if self.next_allowed_submit_time == 0.0:
            self.next_allowed_submit_time = time.time()
        if self.cooldown_file is None:
            self.cooldown_file = Path("/tmp/leadpoet_cooldown.json")
        self.load()
    
    def load(self):
        """Load persisted cooldown from file."""
        if self.cooldown_file and self.cooldown_file.exists():
            try:
                data = json.loads(self.cooldown_file.read_text())
                ts = float(data.get("next_allowed_submit_time", time.time()))
                if ts > time.time():
                    self.next_allowed_submit_time = ts
                    logger.info(f"[cooldown_loaded] next_allowed_in={ts - time.time():.1f}s")
            except Exception as e:
                logger.warning(f"[cooldown_load_error] {e}")
    
    def save(self):
        """Persist cooldown to file."""
        if self.cooldown_file:
            try:
                self.cooldown_file.write_text(json.dumps({
                    "next_allowed_submit_time": self.next_allowed_submit_time,
                    "saved_at": datetime.now(timezone.utc).isoformat()
                }))
            except Exception as e:
                logger.warning(f"[cooldown_save_error] {e}")
    
    def is_allowed(self) -> bool:
        """Check if submission is allowed now (non-blocking)."""
        return time.time() >= self.next_allowed_submit_time
    
    def wait_if_needed(self) -> float:
        """
        Block until submission is allowed.
        Returns seconds waited.
        """
        remaining = self.next_allowed_submit_time - time.time()
        if remaining > 0:
            logger.info(f"[cooldown_wait_start] duration={remaining:.1f}s")
            time.sleep(remaining)
            logger.info(f"[cooldown_wait_done] resumed")
            return remaining
        return 0.0
    
    def set_cooldown_seconds(self, seconds: float):
        """Set cooldown duration in seconds from now (with jitter)."""
        jitter = random.uniform(0, 2)
        self.next_allowed_submit_time = time.time() + seconds + jitter
        self.save()
        logger.info(f"[cooldown_seconds] duration={seconds}s jitter={jitter:.2f}s next_submit_in={seconds + jitter:.1f}s")
    
    def set_cooldown_until(self, reset_time: datetime):
        """Set cooldown until a specific ISO8601 datetime."""
        now = datetime.now(timezone.utc)
        reset_utc = reset_time.astimezone(timezone.utc) if reset_time.tzinfo else reset_time.replace(tzinfo=timezone.utc)
        seconds = (reset_utc - now).total_seconds()
        self.set_cooldown_seconds(max(seconds, 0))


def parse_cooldown_from_response(error_msg: str) -> Optional[float]:
    """
    Parse cooldown duration from error message.
    
    Tries patterns:
    - "Please wait X seconds"
    - "Resets in Xh Ym"
    - "Resets at <ISO8601>"
    
    Returns seconds to wait, or None if not found.
    """
    if not error_msg:
        return None
    
    text = str(error_msg).lower()
    
    # Pattern 1: "wait X seconds"
    m = re.search(r'wait\s+(\d+)\s+seconds?', text, re.IGNORECASE)
    if m:
        secs = float(m.group(1))
        logger.info(f"[cooldown_parsed] pattern=wait_seconds secs={secs}")
        return secs
    
    # Pattern 2: "Resets in Xh Ym"
    m = re.search(r'resets\s+in\s+(\d+)h\s+(\d+)m', text, re.IGNORECASE)
    if m:
        hours = int(m.group(1))
        minutes = int(m.group(2))
        secs = hours * 3600 + minutes * 60
        logger.info(f"[cooldown_parsed] pattern=resets_in hours={hours} minutes={minutes} secs={secs}")
        return float(secs)
    
    # Pattern 3: "Resets at <ISO8601>"
    m = re.search(
        r'resets?\s+(?:at|until)\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[^"]*)',
        error_msg,
        re.IGNORECASE
    )
    if m:
        try:
            reset_str = m.group(1).replace('Z', '+00:00')
            reset_dt = datetime.fromisoformat(reset_str)
            now = datetime.now(timezone.utc)
            secs = (reset_dt - now).total_seconds()
            if secs > 0:
                logger.info(f"[cooldown_parsed] pattern=resets_at secs={secs:.1f}")
                return max(secs, 0)
        except Exception as e:
            logger.warning(f"[cooldown_parse_error] iso_datetime={m.group(1)} error={e}")
    
    return None


def validate_lead_schema(lead: Dict) -> Tuple[bool, Optional[str]]:
    """
    Validate lead against gateway required schema.
    Returns (is_valid, error_reason).
    """
    required = ["email", "full_name", "business", "website", "industry", "source_url", "city"]
    
    for field_name in required:
        val = lead.get(field_name)
        if not val or not str(val).strip():
            return False, f"Missing required field: {field_name}"
    
    # Basic email format
    email = str(lead.get("email", "")).strip()
    if "@" not in email or len(email) < 5:
        return False, "Invalid email format"
    
    # Source URL format (must be http/https)
    source_url = str(lead.get("source_url", "")).strip()
    if not (source_url.startswith("http://") or source_url.startswith("https://")):
        return False, "Invalid source_url format (must be http/https)"
    
    return True, None


def validate_and_enrich_region(lead: Dict) -> Tuple[bool, Optional[str]]:
    """
    Strict region validation and enrichment for US leads.

    - Normalize country; if US, require city and state.
    - If state missing for US, attempt city→state deterministic lookup.
    - Normalize state to full name where possible.
    - Non-US: keep existing schema validation behavior; allow missing state.

    Returns (is_valid, reason_if_invalid). Mutates lead with normalized fields when possible.
    """
    # Normalize country
    country = normalize_country(lead.get("country"))
    if country:
        lead["country"] = country

    # Only enforce strict rule for United States
    if country == "United States":
        city = str(lead.get("city", "")).strip()
        state_raw = lead.get("state")
        state_norm = normalize_state(state_raw)

        # If state known, store normalized
        if state_norm:
            lead["state"] = state_norm
        else:
            # Attempt city→state lookup for common cities
            inferred = city_to_state_lookup(city)
            if inferred:
                lead["state"] = inferred
                state_norm = inferred
            else:
                # Unknown/ambiguous city or no mapping → skip lead (do not submit)
                return False, "missing_state_unknown_city"

        # Ensure city is present
        if not city:
            return False, "missing_city_for_us"

    # Non-US: no additional strict requirements
    return True, None


def canonicalize_lead_json(lead: Dict) -> str:
    """
    Canonicalize lead to stable JSON.
    
    Ensures consistent hashing:
    - Lowercase email
    - Trim whitespace
    - Sort keys
    - Consistent JSON formatting
    """
    canonical = {}
    for key, value in lead.items():
        if key == "email":
            canonical[key] = str(value).strip().lower()
        elif isinstance(value, str):
            canonical[key] = value.strip()
        else:
            canonical[key] = value
    
    return json.dumps(canonical, sort_keys=True, separators=(',', ':'), default=str)


def compute_lead_hashes(lead_blob: str, email: str) -> Tuple[str, str]:
    """
    Compute SHA256 hashes of canonicalized lead blob and email.
    Returns (lead_blob_hash, email_hash).
    """
    lead_blob_hash = hashlib.sha256(lead_blob.encode()).hexdigest()
    email_hash = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    return lead_blob_hash, email_hash


class SubmitPipeline:
    """
    Multi-stage lead submission pipeline.
    
    Flow:
    1. validate_lead_schema() - Check required fields
    2. canonicalize + compute hashes - Deterministic representation
    3. Request presigned URLs - Gateway logs SUBMISSION_REQUEST
    4. Upload to S3 - Broadcast to mirrors
    5. Wait for propagation - Allow time for replication
    6. Submit/Verify - Gateway finalizes
    
    Error handling:
    - Detect cooldown from response body
    - Retry with exponential backoff + jitter
    - Never retry during cooldown window
    """
    
    def __init__(self, wallet, gateway_client, s3_client=None):
        self.wallet = wallet
        self.gateway_client = gateway_client
        self.s3_client = s3_client
        self.cooldown = CooldownController()
        self.logger = logging.getLogger(f"{__name__}.SubmitPipeline")
    
    def validate(self, lead: Dict) -> Tuple[bool, Optional[str]]:
        """Validate lead schema. Returns (is_valid, error_reason)."""
        return validate_lead_schema(lead)
    
    def prepare(self, lead: Dict) -> Tuple[str, str, str]:
        """
        Prepare lead for submission.
        Returns (lead_blob_canonical, lead_blob_hash, email_hash).
        """
        lead_blob = canonicalize_lead_json(lead)
        email = str(lead.get("email", "")).strip()
        lead_blob_hash, email_hash = compute_lead_hashes(lead_blob, email)
        return lead_blob, lead_blob_hash, email_hash
    
    @staticmethod
    def mask_email(email: str) -> str:
        """Mask email for logging: first_char***@domain_partial..."""
        if "@" not in email:
            return "***@***"
        local, domain = email.split("@", 1)
        return f"{local[0] if local else '?'}***@{domain[:3]}..."
    
    def submit(self, lead: Dict, local_id: Optional[str] = None) -> Tuple[bool, Optional[Dict], Optional[str]]:
        """
        Full submission pipeline: validate → prepare → presign → upload → verify.
        
        Returns (success, response_dict, error_reason).
        
        On any HTTP error, parses cooldown and respects it.
        """
        try:
            # Step 1: Validate schema
            is_valid, err = self.validate(lead)
            if not is_valid:
                self.logger.error(f"[submit_validation_error] local_id={local_id} reason={err}")
                return False, None, err
            
            # Step 2: Region validation and enrichment (normalize country/state, infer from city)
            valid_region, region_reason = validate_and_enrich_region(lead)
            if not valid_region:
                masked_email = self.mask_email(lead.get("email", ""))
                self.logger.info(
                    f"[region_invalid_skip] local_id={local_id} business={lead.get('business','')} "
                    f"email={masked_email} country={lead.get('country','')} state={lead.get('state','')} city={lead.get('city','')} "
                    f"reason={region_reason}"
                )
                return False, None, "skipped_invalid_region"

            # Step 3: Prepare (canonicalize + hash) AFTER normalization to ensure deterministic representation
            lead_blob, lead_blob_hash, email_hash = self.prepare(lead)
            masked_email = self.mask_email(lead.get("email", ""))
            self.logger.info(
                f"[submit_prepared] local_id={local_id} email={masked_email} "
                f"lead_blob_hash={lead_blob_hash[:16]}... email_hash={email_hash[:16]}..."
            )
            
            # Step 4: Check cooldown before presign
            if not self.cooldown.is_allowed():
                remaining = self.cooldown.wait_if_needed()
                self.logger.info(f"[submit_after_cooldown] local_id={local_id} waited={remaining:.1f}s")
            
            # Step 5: Request presigned URLs
            self.logger.info(f"[submit_presign_start] local_id={local_id} email={masked_email}")
            presign_result = self.gateway_client.gateway_get_presigned_url(self.wallet, lead)
            
            if not presign_result or (isinstance(presign_result, dict) and presign_result.get("error")):
                error = presign_result.get("error") if isinstance(presign_result, dict) else str(presign_result)
                self.logger.error(f"[submit_presign_error] local_id={local_id} error_msg={error[:500]}")
                cooldown_secs = parse_cooldown_from_response(error)
                if cooldown_secs is not None:
                    self.logger.warning(f"[cooldown_detected] Presign error triggered cooldown: {cooldown_secs}s")
                    self.cooldown.set_cooldown_seconds(cooldown_secs)
                return False, None, error

            # Extract gateway-issued lead_id and log both IDs
            gateway_lead_id = None
            if isinstance(presign_result, dict):
                gateway_lead_id = presign_result.get("lead_id")
            self.logger.info(
                f"[submit_presign_received] local_id={local_id} gateway_lead_id={str(gateway_lead_id)[:8]}..."
            )
            if not gateway_lead_id:
                self.logger.error(f"[submit_presign_error] local_id={local_id} missing_gateway_lead_id")
                return False, None, "Missing gateway lead_id in presign response"
            
            # Step 6: Upload to S3
            self.logger.info(f"[submit_upload_start] gateway_lead_id={gateway_lead_id}")
            s3_result = self.gateway_client.gateway_upload_lead(presign_result['s3_url'], lead)
            if not s3_result:
                self.logger.error(f"[submit_upload_error] gateway_lead_id={gateway_lead_id}")
                return False, None, "S3 upload failed"
            
            # Step 7: Wait for S3→MinIO propagation
            propagation_delay = 5 + random.uniform(0, 5)
            self.logger.info(f"[submit_propagation] gateway_lead_id={gateway_lead_id} delay={propagation_delay:.1f}s")
            time.sleep(propagation_delay)
            
            # Step 8: Verify/Submit
            self.logger.info(f"[submit_verify_start] gateway_lead_id={gateway_lead_id} email={masked_email}")
            submission_retries = 0
            max_submission_retries = 1
            while True:
                try:
                    verify_result = self.gateway_client.gateway_verify_submission(self.wallet, gateway_lead_id)
                except Exception as e:
                    err_text = str(e)
                    try:
                        if hasattr(e, 'response') and e.response is not None:
                            body = e.response.text or ''
                            if body:
                                err_text = body
                    except Exception:
                        pass
                    low = err_text.lower()
                    if ("please wait" in low and "seconds" in low) or ("rate limit exceeded" in low):
                        secs = parse_cooldown_from_response(err_text) or 30.0
                        self.logger.warning(f"[cooldown_detected] Verify HTTPError cooldown={secs}s")
                        self.cooldown.set_cooldown_seconds(secs)
                        remaining = self.cooldown.wait_if_needed()
                        self.logger.info(f"[submit_after_cooldown] local_id={local_id} waited={remaining:.1f}s")
                        continue
                    if "submission_request not found" in low:
                        if submission_retries < max_submission_retries:
                            extra_delay = 8 + random.uniform(0, 4)
                            self.logger.warning(
                                f"[verify_retry_propagation] gateway_lead_id={gateway_lead_id} delay={extra_delay:.1f}s"
                            )
                            time.sleep(extra_delay)
                            submission_retries += 1
                            continue
                        err_msg = (
                            f"SUBMISSION_REQUEST not found after propagation retry; "
                            f"gateway_lead_id={gateway_lead_id} local_id={local_id}"
                        )
                        self.logger.error(f"[submit_verify_error] {err_msg}")
                        return False, None, err_msg
                    raise
                break
            
            if isinstance(verify_result, dict) and verify_result.get("error"):
                error = verify_result.get("error")
                self.logger.error(f"[submit_verify_error] gateway_lead_id={gateway_lead_id} error_msg={error[:500]}")
                cooldown_secs = parse_cooldown_from_response(error)
                if cooldown_secs is not None:
                    self.logger.warning(f"[cooldown_detected] Verify error triggered cooldown: {cooldown_secs}s")
                    self.cooldown.set_cooldown_seconds(cooldown_secs)
                return False, None, error
            
            if verify_result:
                self.logger.info(
                    f"[submit_success] gateway_lead_id={gateway_lead_id} backends={verify_result.get('storage_backends', [])} "
                    f"email={masked_email}"
                )
                return True, verify_result, None
            
            self.logger.warning(f"[submit_verify_inconclusive] gateway_lead_id={gateway_lead_id}")
            return False, None, "Verification inconclusive"
        
        except Exception as e:
            self.logger.exception(f"[submit_exception] local_id={local_id} {e}")
            return False, None, str(e)
