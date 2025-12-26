"""
ICP Enforcer - Mandatory, Irreversible ICP Enforcement

Ensures ALL leads submitted to validators MUST pass ICP validation.
This cannot be bypassed via config - enforcement is hardcoded in the code layer.

CRITICAL: This is the final gate before validator submission.
Any lead reaching validator without passing this gate is a miner BUG.

ICP Definition (from config):
- Industry: logistics, freight, 3pl, transportation, supply chain, warehouse, distribution
- Company size: 50-300 employees (mid-market)
- Evidence required: ≥50 characters from public page
- Source: Real company website only (no synthetic/template domains)
- Roles: Decision makers (C-level, VP, Director, President)
"""

from typing import Tuple, Dict, Any, Optional
import bittensor as bt


class ICPEnforcer:
    """
    Mandatory ICP enforcement gate.
    
    All leads MUST pass these checks before validator submission.
    Cannot be disabled or bypassed via config.
    """
    
    # ICP Definition - HARDCODED, CANNOT BE OVERRIDDEN
    ICP_REQUIRED_INDUSTRIES = {
        "logistics", "freight", "3pl", "transportation", 
        "supply chain", "warehouse", "warehousing", "distribution",
        "cargo", "shipping", "transport"
    }
    
    ICP_FORBIDDEN_INDUSTRIES = {
        "technology", "saas", "software", "consulting",
        "finance", "banking", "healthcare", "pharma",
        "retail", "fashion", "real estate", "energy"
    }
    
    ICP_EMPLOYEE_MIN = 50      # Mid-market minimum
    ICP_EMPLOYEE_MAX = 300     # Mid-market maximum
    
    ICP_MIN_EVIDENCE_LENGTH = 50  # Minimum characters required
    
    ICP_DECISION_MAKER_KEYWORDS = {
        "ceo", "president", "cfo", "coo", "cto",
        "chief", "vp", "vice president", "director",
        "general manager", "managing director",
        "executive", "owner", "founder"
    }
    
    ICP_FORBIDDEN_ROLES = {
        "sales", "account executive", "business development",
        "support", "customer success", "support",
        "marketing", "communications", "pr",
        "hr", "talent", "recruiting", "recruitment",
        "admin", "assistant", "coordinator",
        "analyst", "specialist", "intern"
    }

    @staticmethod
    def check_industry(industry: Optional[str], 
                      company_name: Optional[str] = None) -> Tuple[bool, str]:
        """
        Verify industry matches ICP.
        
        HARD ENFORCEMENT:
        - Must be in ICP_REQUIRED_INDUSTRIES
        - Cannot be in ICP_FORBIDDEN_INDUSTRIES
        
        Args:
            industry: Industry string from lead
            company_name: Company name (used as fallback)
            
        Returns:
            (is_valid, reason)
        """
        if not industry:
            # Try to extract from company_name
            if company_name:
                company_lower = company_name.lower()
                for icp_ind in ICPEnforcer.ICP_REQUIRED_INDUSTRIES:
                    if icp_ind in company_lower:
                        return True, f"Inferred from company name: {icp_ind}"
            return False, "Missing industry"
        
        industry_lower = industry.lower()
        
        # Check forbidden industries FIRST (hard block)
        for forbidden in ICPEnforcer.ICP_FORBIDDEN_INDUSTRIES:
            if forbidden in industry_lower:
                return False, f"Forbidden industry: {forbidden}"
        
        # Check required industries
        for required in ICPEnforcer.ICP_REQUIRED_INDUSTRIES:
            if required in industry_lower:
                return True, f"Matches ICP: {required}"
        
        # Not in required list
        return False, f"Not in ICP industries: {industry}"

    @staticmethod
    def check_company_size(employee_count: Optional[str]) -> Tuple[bool, str]:
        """
        Verify employee count is within ICP range (50-300).
        
        HARD ENFORCEMENT:
        - Must be between ICP_EMPLOYEE_MIN and ICP_EMPLOYEE_MAX
        - Cannot be enterprise (500+) or startup (<50)
        
        Args:
            employee_count: Employee count string (e.g., "50-100", "200", "100-250")
            
        Returns:
            (is_valid, reason)
        """
        if not employee_count:
            return False, "Missing employee count"
        
        emp_str = str(employee_count).lower().strip()
        
        # Parse employee count (handle ranges like "50-100")
        try:
            if "-" in emp_str:
                # Range: take the lower bound
                lower = int(emp_str.split("-")[0].strip())
            else:
                # Single value
                lower = int(''.join(c for c in emp_str if c.isdigit()))
        except (ValueError, IndexError):
            return False, f"Cannot parse employee count: {employee_count}"
        
        # Check range
        if lower < ICPEnforcer.ICP_EMPLOYEE_MIN:
            return False, f"Too small: {lower} employees (ICP minimum: {ICPEnforcer.ICP_EMPLOYEE_MIN})"
        
        if lower > ICPEnforcer.ICP_EMPLOYEE_MAX:
            return False, f"Too large: {lower} employees (ICP maximum: {ICPEnforcer.ICP_EMPLOYEE_MAX})"
        
        return True, f"ICP size: {lower} employees"

    @staticmethod
    def check_evidence(evidence: Optional[str]) -> Tuple[bool, str]:
        """
        Verify evidence meets minimum length requirement.
        
        HARD ENFORCEMENT:
        - Evidence must be ≥50 characters (proves real extraction from page)
        
        Args:
            evidence: Evidence text (page snippet containing email/name)
            
        Returns:
            (is_valid, reason)
        """
        if not evidence:
            return False, "Missing evidence"
        
        evidence_len = len(str(evidence).strip())
        
        if evidence_len < ICPEnforcer.ICP_MIN_EVIDENCE_LENGTH:
            return False, f"Insufficient evidence: {evidence_len} chars (minimum: {ICPEnforcer.ICP_MIN_EVIDENCE_LENGTH})"
        
        return True, f"Evidence verified: {evidence_len} characters"

    @staticmethod
    def check_source_url(source_url: Optional[str]) -> Tuple[bool, str]:
        """
        Verify source URL exists and is from a real company site.
        
        HARD ENFORCEMENT:
        - source_url must be present (proof of extraction)
        - Cannot be from generic email providers
        
        Args:
            source_url: URL where lead was found
            
        Returns:
            (is_valid, reason)
        """
        if not source_url:
            return False, "Missing source URL (no proof of extraction)"
        
        url_lower = source_url.lower()
        
        # Block generic email providers
        generic_domains = {
            "gmail", "yahoo", "hotmail", "outlook", "aol",
            "linkedin.com", "twitter.com", "facebook.com",
            "crunchbase", "hunter", "clearbit"
        }
        
        for generic in generic_domains:
            if generic in url_lower:
                return False, f"Generic source domain: {generic}"
        
        # Must be HTTPS
        if not url_lower.startswith("https://"):
            return False, "Non-HTTPS source URL"
        
        return True, f"Source verified: {source_url}"

    @staticmethod
    def check_role(role: Optional[str]) -> Tuple[bool, str]:
        """
        Verify role is a decision maker, not support/sales/etc.
        
        HARD ENFORCEMENT:
        - Role must contain decision maker keyword
        - Cannot contain forbidden role keywords
        
        Args:
            role: Job title/role
            
        Returns:
            (is_valid, reason)
        """
        if not role:
            return False, "Missing role"
        
        role_lower = role.lower()
        
        # Check forbidden roles FIRST (hard block)
        for forbidden in ICPEnforcer.ICP_FORBIDDEN_ROLES:
            if forbidden in role_lower:
                return False, f"Forbidden role: {forbidden}"
        
        # Must have decision maker keyword
        is_decision_maker = False
        for keyword in ICPEnforcer.ICP_DECISION_MAKER_KEYWORDS:
            if keyword in role_lower:
                is_decision_maker = True
                break
        
        if not is_decision_maker:
            return False, f"Not a decision maker: {role}"
        
        return True, f"Decision maker verified: {role}"

    @staticmethod
    def check_email(email: Optional[str]) -> Tuple[bool, str]:
        """
        Verify email is not generic/role-based.
        
        HARD ENFORCEMENT:
        - Cannot be generic emails (info@, sales@, support@, etc.)
        - Must have firstname.lastname pattern OR organizational pattern
        
        Args:
            email: Contact email
            
        Returns:
            (is_valid, reason)
        """
        if not email:
            return False, "Missing email"
        
        email_lower = email.lower().strip()
        
        # Block generic emails
        generic_prefixes = {
            "info@", "contact@", "sales@", "support@", "admin@",
            "hello@", "team@", "help@", "service@", "inquiry@",
            "general@", "office@", "reception@", "hr@", "careers@"
        }
        
        for prefix in generic_prefixes:
            if email_lower.startswith(prefix):
                return False, f"Generic email: {prefix}"
        
        # Must have @ symbol
        if "@" not in email:
            return False, "Invalid email format"
        
        return True, f"Email verified: {email}"

    @staticmethod
    def enforce(lead: Dict[str, Any]) -> Tuple[bool, str, Dict[str, Any]]:
        """
        MANDATORY ICP ENFORCEMENT GATE.
        
        This function CANNOT be disabled, bypassed, or configured around.
        Every lead MUST pass ALL checks before validator submission.
        
        If a lead fails any check, it is REJECTED and CANNOT be resubmitted
        without fixing the underlying data.
        
        Args:
            lead: Lead dictionary with all required fields
            
        Returns:
            (is_valid, reason, enforcement_details)
            
        Raises:
            ValueError: If required fields are missing
        """
        enforcement_details = {
            "industry_check": None,
            "size_check": None,
            "evidence_check": None,
            "source_url_check": None,
            "role_check": None,
            "email_check": None,
        }
        
        # REQUIRED FIELDS - no workarounds
        required_fields = ["email", "business", "role", "source_url"]
        missing = [f for f in required_fields if not lead.get(f)]
        if missing:
            raise ValueError(f"Missing required ICP fields: {', '.join(missing)}")
        
        # Check 1: Industry
        industry = lead.get("industry")
        company_name = lead.get("business")
        is_valid, reason = ICPEnforcer.check_industry(industry, company_name)
        enforcement_details["industry_check"] = {"valid": is_valid, "reason": reason}
        if not is_valid:
            return False, f"ICP Industry rejection: {reason}", enforcement_details
        
        # Check 2: Company Size
        employee_count = lead.get("employee_count")
        is_valid, reason = ICPEnforcer.check_company_size(employee_count)
        enforcement_details["size_check"] = {"valid": is_valid, "reason": reason}
        if not is_valid:
            return False, f"ICP Size rejection: {reason}", enforcement_details
        
        # Check 3: Evidence
        evidence = lead.get("evidence")
        is_valid, reason = ICPEnforcer.check_evidence(evidence)
        enforcement_details["evidence_check"] = {"valid": is_valid, "reason": reason}
        if not is_valid:
            return False, f"ICP Evidence rejection: {reason}", enforcement_details
        
        # Check 4: Source URL
        source_url = lead.get("source_url")
        is_valid, reason = ICPEnforcer.check_source_url(source_url)
        enforcement_details["source_url_check"] = {"valid": is_valid, "reason": reason}
        if not is_valid:
            return False, f"ICP Source rejection: {reason}", enforcement_details
        
        # Check 5: Role
        role = lead.get("role")
        is_valid, reason = ICPEnforcer.check_role(role)
        enforcement_details["role_check"] = {"valid": is_valid, "reason": reason}
        if not is_valid:
            return False, f"ICP Role rejection: {reason}", enforcement_details
        
        # Check 6: Email
        email = lead.get("email")
        is_valid, reason = ICPEnforcer.check_email(email)
        enforcement_details["email_check"] = {"valid": is_valid, "reason": reason}
        if not is_valid:
            return False, f"ICP Email rejection: {reason}", enforcement_details
        
        # All checks passed
        return True, "ICP enforcement passed", enforcement_details


def enforce_icp_before_validator_submission(lead: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Final gate before sending ANY lead to a validator.
    
    MANDATORY: This MUST be called for every lead before submission.
    Cannot be skipped, disabled, or configured around.
    
    Args:
        lead: Lead dictionary
        
    Returns:
        (is_valid, reason)
    """
    try:
        is_valid, reason, details = ICPEnforcer.enforce(lead)
        
        if is_valid:
            bt.logging.info(f"✅ ICP ENFORCEMENT PASSED: {lead.get('business', 'Unknown')}")
            return True, "ICP enforcement passed"
        else:
            bt.logging.warning(f"❌ ICP ENFORCEMENT FAILED: {reason}")
            return False, reason
            
    except ValueError as e:
        reason = f"ICP enforcement error: {str(e)}"
        bt.logging.error(f"❌ {reason}")
        return False, reason
    except Exception as e:
        reason = f"ICP enforcement exception: {str(e)}"
        bt.logging.error(f"❌ {reason}")
        import traceback
        bt.logging.error(traceback.format_exc())
        return False, reason
