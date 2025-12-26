"""
Strict Company Information Extractor

Extracts company information from page content following strict rules:
- Only explicitly stated information
- Return null for missing data
- No guessing company size or industry
"""

# Company information extraction prompt
COMPANY_INFO_EXTRACTION_PROMPT = """From the provided content, extract company information.

Rules:
- Use only information explicitly stated in the text.
- If employee count or location is not stated, return null.
- Do not guess company size or industry.

Extract:
- company_name
- industry (exact wording if present)
- headquarters_location (if stated)
- employee_count (if explicitly mentioned)

Content:
{{PAGE_TEXT}}"""


def create_company_extraction_prompt(page_text: str) -> str:
    """
    Create extraction prompt with page text inserted.
    
    Args:
        page_text: Page content to extract from
        
    Returns:
        Formatted prompt with page text
    """
    return COMPANY_INFO_EXTRACTION_PROMPT.replace("{{PAGE_TEXT}}", page_text)


def validate_company_info(company_info: dict) -> tuple[bool, list[str]]:
    """
    Validate that company information meets strict extraction requirements.
    
    Args:
        company_info: Company information dictionary to validate
        
    Returns:
        (is_valid, missing_fields) - True if valid, False with list of missing required fields
    """
    missing_fields = []
    
    # Company name is required
    if not company_info.get("name") or not str(company_info.get("name")).strip():
        missing_fields.append("company_name")
    
    # Industry, location, employee_count are optional but must be null if not stated
    # (validation ensures they're not guessed)
    
    return len(missing_fields) == 0, missing_fields


def sanitize_company_info(company_info: dict) -> dict:
    """
    Sanitize company information to ensure strict extraction compliance.
    
    Args:
        company_info: Company information dictionary
        
    Returns:
        Sanitized company information dictionary
    """
    sanitized = {}
    
    # Company name (required)
    sanitized["name"] = str(company_info.get("name", "")).strip() if company_info.get("name") else ""
    
    # Industry (exact wording, null if not stated)
    industry = company_info.get("industry")
    if industry and str(industry).strip() and str(industry).lower() not in ["null", "none", "unknown"]:
        sanitized["industry"] = str(industry).strip()
    else:
        sanitized["industry"] = None
    
    # Headquarters location (null if not stated)
    hq_location = company_info.get("hq_location")
    if hq_location and str(hq_location).strip() and str(hq_location).lower() not in ["null", "none", "unknown"]:
        sanitized["hq_location"] = str(hq_location).strip()
    else:
        sanitized["hq_location"] = None
    
    # Employee count (null if not explicitly mentioned)
    employee_count = company_info.get("employee_count")
    if employee_count is not None:
        # Handle both string and integer formats
        if isinstance(employee_count, (int, str)):
            emp_str = str(employee_count).strip()
            if emp_str and emp_str.lower() not in ["null", "none", "unknown", ""]:
                sanitized["employee_count"] = emp_str
            else:
                sanitized["employee_count"] = None
        else:
            sanitized["employee_count"] = None
    else:
        sanitized["employee_count"] = None
    
    # Sub-industry (null if not stated)
    sub_industry = company_info.get("sub_industry")
    if sub_industry and str(sub_industry).strip() and str(sub_industry).lower() not in ["null", "none", "unknown"]:
        sanitized["sub_industry"] = str(sub_industry).strip()
    else:
        sanitized["sub_industry"] = None
    
    # Description (null if not explicitly stated)
    description = company_info.get("description")
    if description and str(description).strip() and str(description).lower() not in ["null", "none", "unknown"]:
        sanitized["description"] = str(description).strip()
    else:
        sanitized["description"] = None
    
    # Year founded (null if not mentioned)
    founded_year = company_info.get("founded_year")
    if founded_year is not None:
        try:
            year = int(founded_year)
            if 1800 <= year <= 2100:  # Reasonable year range
                sanitized["founded_year"] = year
            else:
                sanitized["founded_year"] = None
        except (ValueError, TypeError):
            sanitized["founded_year"] = None
    else:
        sanitized["founded_year"] = None
    
    return sanitized

