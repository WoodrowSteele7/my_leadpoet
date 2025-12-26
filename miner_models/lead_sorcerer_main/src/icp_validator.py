"""
Strict ICP Validator for Logistics and Supply Chain Leadership

This module enforces the ICP configuration as authoritative, rejecting any lead that fails:
- Industry checks (must be logistics/supply chain related)
- Geography checks (must be North America/US/Canada)
- Role checks (must be CEO, COO, VP Operations, or other priority roles)
- Evidence checks (must have source URL and text snippet)

All rejections are logged with structured reasons for auditability.
"""

import re
import json
import logging
from typing import Dict, Any, Tuple, Optional, List
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class ICPValidator:
    """Strict ICP validator for logistics and supply chain leadership."""
    
    def __init__(self, icp_config: Dict[str, Any]):
        """
        Initialize ICP validator with configuration.
        
        Args:
            icp_config: ICP configuration dictionary (loaded from icp_config.json)
        """
        self.icp_config = icp_config
        self.role_priority = icp_config.get("role_priority", {})
        self.required_industries = icp_config.get("required_industries", [])
        self.required_geographies = icp_config.get("required_geographies", [])
        self.minimum_employee_count = icp_config.get("minimum_employee_count", 500)
        self.allowed_page_types = icp_config.get("allowed_page_types", [])
        self.rejected_page_types = icp_config.get("rejected_page_types", [])
        
        # Normalize for case-insensitive matching
        self.required_industries = [ind.lower() for ind in self.required_industries]
        self.required_geographies = [geo.lower() for geo in self.required_geographies]
        self.allowed_page_types = [pt.lower() for pt in self.allowed_page_types]
        self.rejected_page_types = [pt.lower() for pt in self.rejected_page_types]
    
    def validate_lead(
        self, 
        lead: Dict[str, Any],
        source_url: Optional[str] = None,
        page_text: Optional[str] = None
    ) -> Tuple[bool, Optional[str], Dict[str, Any]]:
        """
        Validate a lead against strict ICP requirements.
        
        Args:
            lead: Lead dictionary to validate
            source_url: Source URL where lead was found (required for evidence)
            page_text: Text content from the source page (required for evidence)
            
        Returns:
            (is_valid, rejection_reason, validation_details)
            - is_valid: True if lead passes all ICP checks
            - rejection_reason: Human-readable reason if rejected, None if valid
            - validation_details: Dictionary with detailed validation results
        """
        validation_details = {
            "industry_check": None,
            "geography_check": None,
            "role_check": None,
            "evidence_check": None,
            "employee_count_check": None,
            "page_type_check": None,
            "rejection_reasons": []
        }
        
        # Check 1: Evidence (source URL and page text)
        evidence_valid, evidence_reason = self._check_evidence(source_url, page_text)
        validation_details["evidence_check"] = {
            "valid": evidence_valid,
            "reason": evidence_reason
        }
        if not evidence_valid:
            validation_details["rejection_reasons"].append(evidence_reason)
            return False, evidence_reason, validation_details
        
        # Check 2: Page type (must be leadership/executive page)
        page_type_valid, page_type_reason = self._check_page_type(source_url)
        validation_details["page_type_check"] = {
            "valid": page_type_valid,
            "reason": page_type_reason
        }
        if not page_type_valid:
            validation_details["rejection_reasons"].append(page_type_reason)
            return False, page_type_reason, validation_details
        
        # Check 3: Industry (must be logistics/supply chain related)
        industry_valid, industry_reason = self._check_industry(lead)
        validation_details["industry_check"] = {
            "valid": industry_valid,
            "reason": industry_reason
        }
        if not industry_valid:
            validation_details["rejection_reasons"].append(industry_reason)
            return False, industry_reason, validation_details
        
        # Check 4: Geography (must be North America/US/Canada)
        geography_valid, geography_reason = self._check_geography(lead)
        validation_details["geography_check"] = {
            "valid": geography_valid,
            "reason": geography_reason
        }
        if not geography_valid:
            validation_details["rejection_reasons"].append(geography_reason)
            return False, geography_reason, validation_details
        
        # Check 5: Employee count (must be 500+)
        employee_count_valid, employee_count_reason = self._check_employee_count(lead)
        validation_details["employee_count_check"] = {
            "valid": employee_count_valid,
            "reason": employee_count_reason
        }
        if not employee_count_valid:
            validation_details["rejection_reasons"].append(employee_count_reason)
            return False, employee_count_reason, validation_details
        
        # Check 6: Role (must be priority role: CEO, COO, VP Operations, etc.)
        role_valid, role_reason, role_priority = self._check_role(lead)
        validation_details["role_check"] = {
            "valid": role_valid,
            "reason": role_reason,
            "priority": role_priority
        }
        if not role_valid:
            validation_details["rejection_reasons"].append(role_reason)
            return False, role_reason, validation_details
        
        # All checks passed
        return True, None, validation_details
    
    def _check_evidence(
        self, 
        source_url: Optional[str], 
        page_text: Optional[str]
    ) -> Tuple[bool, str]:
        """
        Check that evidence exists (source URL and page text).
        
        Returns:
            (is_valid, reason)
        """
        if not source_url:
            return False, "ICP_REJECTION: Missing source URL (evidence required)"
        
        if not page_text or len(page_text.strip()) < 50:
            return False, "ICP_REJECTION: Missing or insufficient page text (evidence required, minimum 50 characters)"
        
        return True, "Evidence check passed"
    
    def _check_page_type(self, source_url: Optional[str]) -> Tuple[bool, str]:
        """
        Check that source URL is from an allowed page type (leadership/executive pages).
        
        Returns:
            (is_valid, reason)
        """
        if not source_url:
            return False, "ICP_REJECTION: Cannot check page type without source URL"
        
        url_lower = source_url.lower()
        
        # Check for rejected page types first
        for rejected_type in self.rejected_page_types:
            if rejected_type in url_lower:
                return False, f"ICP_REJECTION: Source URL is from rejected page type: {rejected_type}"
        
        # Check for allowed page types
        for allowed_type in self.allowed_page_types:
            if allowed_type in url_lower:
                return True, f"Page type check passed: {allowed_type}"
        
        # If no explicit match, check for leadership indicators in URL
        leadership_indicators = ["leadership", "executive", "team", "management", "about"]
        has_indicator = any(indicator in url_lower for indicator in leadership_indicators)
        
        if has_indicator:
            return True, "Page type check passed: Leadership indicator found in URL"
        
        return False, "ICP_REJECTION: Source URL is not from an allowed page type (must be leadership/executive/team page)"
    
    def _check_industry(self, lead: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Check that company industry matches required industries (logistics/supply chain).
        
        Returns:
            (is_valid, reason)
        """
        industry = lead.get("industry", "").lower()
        sub_industry = lead.get("sub_industry", "").lower()
        description = lead.get("description", "").lower()
        company_name = lead.get("business", lead.get("company", "")).lower()
        
        # Check all text fields for industry keywords
        all_text = f"{industry} {sub_industry} {description} {company_name}"
        
        # Check if any required industry keyword appears
        for required_ind in self.required_industries:
            if required_ind in all_text:
                return True, f"Industry check passed: Found '{required_ind}' in company data"
        
        return False, f"ICP_REJECTION: Industry mismatch - company must be in logistics/supply chain/transportation (found: {industry or 'unknown'})"
    
    def _check_geography(self, lead: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Check that company geography matches required geographies (North America/US/Canada).
        
        Returns:
            (is_valid, reason)
        """
        region = lead.get("region", "").lower()
        location = lead.get("location", "").lower()
        hq_location = lead.get("hq_location", "").lower()
        
        # Check all location fields
        all_locations = f"{region} {location} {hq_location}"
        
        # Check if any required geography appears
        for required_geo in self.required_geographies:
            if required_geo in all_locations:
                return True, f"Geography check passed: Found '{required_geo}' in location data"
        
        # If no explicit match, check for North America indicators
        # CRITICAL: Include all US state names and abbreviations for mid-market logistics
        us_states_full = [
            "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware",
            "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas",
            "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
            "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico", "new york",
            "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island",
            "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont", "virginia", "washington",
            "west virginia", "wisconsin", "wyoming", "dc", "district of columbia"
        ]
        us_states_abbrev = [
            "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in", "ia", "ks",
            "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny",
            "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy"
        ]
        
        na_indicators = ["north america", "united states", "usa", "us", "canada", "ca"]
        # Add major US cities for geography validation
        major_us_cities = [
            "new york", "los angeles", "chicago", "houston", "phoenix", "philadelphia", "san antonio", "san diego",
            "dallas", "san jose", "austin", "jacksonville", "fort worth", "columbus", "charlotte", "san francisco",
            "indianapolis", "seattle", "denver", "washington", "boston", "el paso", "nashville", "detroit", "oklahoma city",
            "portland", "las vegas", "memphis", "louisville", "baltimore", "milwaukee", "albuquerque", "tucson", "fresno",
            "sacramento", "kansas city", "atlanta", "miami", "colorado springs", "raleigh", "omaha", "long beach", "virginia beach",
            "oakland", "minneapolis", "tulsa", "arlington", "tampa", "new orleans", "wichita"
        ]
        all_us_indicators = na_indicators + us_states_full + us_states_abbrev + major_us_cities
        has_na_indicator = any(indicator in all_locations for indicator in all_us_indicators)

        if has_na_indicator:
            return True, "Geography check passed: North America/US location recognized (state/abbrev/city)"
        
        return False, f"ICP_REJECTION: Geography mismatch - company must be in North America/US/Canada (found: {region or location or 'unknown'})"
    
    def _check_employee_count(self, lead: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Check that company has minimum employee count (500+).
        
        Returns:
            (is_valid, reason)
        """
        employee_count_str = lead.get("employee_count", "")
        
        if not employee_count_str:
            # If no employee count, allow but log warning
            return True, "Employee count check passed: No employee count specified (allowing)"
        
        # Try to extract numeric value
        try:
            # Handle string formats like "500-1000", "500+", "1,000"
            employee_count_str = str(employee_count_str).replace(",", "").replace("+", "").strip()
            
            # Extract first number if range
            if "-" in employee_count_str:
                employee_count_str = employee_count_str.split("-")[0].strip()
            
            employee_count = int(employee_count_str)
            
            if employee_count >= self.minimum_employee_count:
                return True, f"Employee count check passed: {employee_count} >= {self.minimum_employee_count}"
            else:
                return False, f"ICP_REJECTION: Employee count too low: {employee_count} < {self.minimum_employee_count}"
        except (ValueError, TypeError):
            # If we can't parse, allow but log warning
            return True, f"Employee count check passed: Could not parse '{employee_count_str}' (allowing)"
    
    def _check_role(self, lead: Dict[str, Any]) -> Tuple[bool, str, Optional[int]]:
        """
        Check that contact role matches priority roles (CEO, COO, VP Operations, etc.).
        
        Returns:
            (is_valid, reason, priority)
        """
        role = lead.get("role", "").lower()
        job_title = lead.get("job_title", "").lower()
        
        # Check both role and job_title fields
        all_roles = f"{role} {job_title}"
        
        # Check against role priority list
        best_priority = None
        best_match = None
        
        for role_key, priority in self.role_priority.items():
            if role_key.lower() in all_roles:
                if best_priority is None or priority < best_priority:
                    best_priority = priority
                    best_match = role_key
        
        if best_priority is not None and best_priority <= 3:
            return True, f"Role check passed: Found priority role '{best_match}' (priority: {best_priority})", best_priority
        
        return False, f"ICP_REJECTION: Role mismatch - must be CEO, COO, VP Operations, or other priority role (found: {role or job_title or 'unknown'})", None
    
    def log_rejection(
        self,
        lead: Dict[str, Any],
        rejection_reason: str,
        validation_details: Dict[str, Any],
        source_url: Optional[str] = None
    ) -> None:
        """
        Log structured rejection information for auditability.
        
        Args:
            lead: Rejected lead dictionary
            rejection_reason: Human-readable rejection reason
            validation_details: Detailed validation results
            source_url: Source URL where lead was found
        """
        log_entry = {
            "event_type": "icp_rejection",
            "rejection_reason": rejection_reason,
            "lead": {
                "company": lead.get("business", lead.get("company", "Unknown")),
                "contact": lead.get("full_name", "Unknown"),
                "role": lead.get("role", "Unknown"),
                "industry": lead.get("industry", "Unknown"),
                "region": lead.get("region", "Unknown"),
                "employee_count": lead.get("employee_count", "Unknown")
            },
            "validation_details": validation_details,
            "source_url": source_url,
            "timestamp": None  # Will be set by logging system
        }
        
        logger.warning(
            f"ICP_REJECTION: {rejection_reason}",
            extra={"icp_rejection": log_entry}
        )


def load_icp_config(config_path: str) -> Dict[str, Any]:
    """
    Load ICP configuration from JSON file.
    
    Args:
        config_path: Path to icp_config.json file
        
    Returns:
        ICP configuration dictionary
    """
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def create_icp_validator(config_path: str) -> ICPValidator:
    """
    Create ICP validator from configuration file.
    
    Args:
        config_path: Path to icp_config.json file
        
    Returns:
        ICPValidator instance
    """
    icp_config = load_icp_config(config_path)
    return ICPValidator(icp_config)

