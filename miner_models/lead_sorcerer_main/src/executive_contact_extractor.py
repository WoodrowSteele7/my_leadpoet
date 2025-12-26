"""
Strict Executive Contact Extractor

Extracts executive contact information from page content following strict rules:
- Only explicitly listed individuals
- Senior operational or executive roles only
- Exact text extraction (no normalization, inference, or generation)
- Email and LinkedIn only if explicitly written
"""

# Executive contact extraction schema for Firecrawl
EXECUTIVE_CONTACT_SCHEMA = {
    "type": "object",
    "properties": {
        "executive_contacts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "full_name": {
                        "type": "string",
                        "description": "Full name exactly as written on the page (do NOT normalize, capitalize, or modify)"
                    },
                    "job_title": {
                        "type": "string",
                        "description": "Job title exactly as written on the page (do NOT infer seniority or normalize)"
                    },
                    "email": {
                        "type": "string",
                        "description": "Email address ONLY if explicitly written with @ symbol visible, otherwise null"
                    },
                    "linkedin_url": {
                        "type": "string",
                        "description": "LinkedIn URL ONLY if complete URL explicitly written, otherwise null"
                    },
                    "source_text_snippet": {
                        "type": "string",
                        "description": "Exact text snippet from page showing where name and title appear"
                    }
                },
                "required": ["full_name", "job_title"],
                "additionalProperties": False
            },
            "description": "List of executive contacts explicitly listed on the page"
        }
    },
    "required": ["executive_contacts"],
    "additionalProperties": False
}

# Executive contact extraction prompt - STRICT VERSION
EXECUTIVE_CONTACT_EXTRACTION_PROMPT = """Extract executive contacts from the following page content.

Rules:
- Only include individuals explicitly listed on the page.
- Only include senior leadership (CEO, COO, President, VP Operations, Director).
- Use exact text as written.
- Email must be explicitly present or null.
- LinkedIn must be explicitly present or null.
- If no valid executives exist, return an empty list.

Page content:
{{PAGE_TEXT}}

❌ No guessing
❌ No "sales@company.com"
❌ No inferred CEO emails"""


def create_executive_extraction_prompt(page_text: str) -> str:
    """
    Create extraction prompt with page text inserted.
    
    Args:
        page_text: Page content to extract from
        
    Returns:
        Formatted prompt with page text
    """
    return EXECUTIVE_CONTACT_EXTRACTION_PROMPT.replace("{{PAGE_TEXT}}", page_text)


def validate_executive_contact(contact: dict) -> tuple[bool, str]:
    """
    Validate that a contact meets strict extraction requirements.
    
    Args:
        contact: Contact dictionary to validate
        
    Returns:
        (is_valid, reason) - True if valid, False with reason if invalid
    """
    # Check required fields
    if not contact.get("full_name"):
        return False, "Missing full_name"
    
    if not contact.get("job_title"):
        return False, "Missing job_title"
    
    # Check job title is senior operational/executive role
    job_title_lower = contact.get("job_title", "").lower()
    
    # C-level roles
    c_level_keywords = ["ceo", "coo", "cfo", "cto", "president", "founder", "chief"]
    # VP-level roles
    vp_keywords = ["vp", "vice president", "vice-president"]
    # Director-level roles
    director_keywords = ["director"]
    # Operations/Supply Chain focus
    operational_keywords = ["operations", "supply chain", "logistics", "transportation", "warehouse"]
    
    is_senior = False
    is_operational = False
    
    # Check if senior role
    if any(keyword in job_title_lower for keyword in c_level_keywords):
        is_senior = True
    elif any(keyword in job_title_lower for keyword in vp_keywords):
        is_senior = True
    elif any(keyword in job_title_lower for keyword in director_keywords):
        is_senior = True
    
    # Check if operational focus
    if any(keyword in job_title_lower for keyword in operational_keywords):
        is_operational = True
    
    if not is_senior:
        return False, f"Job title '{contact.get('job_title')}' is not a senior operational/executive role"
    
    # Validate email if present
    email = contact.get("email")
    if email:
        if email == "null" or email == "":
            # Empty/null is valid (explicitly not present)
            pass
        elif "@" not in email:
            return False, f"Email '{email}' is invalid (missing @ symbol)"
    
    # Validate LinkedIn URL if present
    linkedin_url = contact.get("linkedin_url")
    if linkedin_url:
        if linkedin_url == "null" or linkedin_url == "":
            # Empty/null is valid (explicitly not present)
            pass
        elif not (linkedin_url.startswith("http://") or linkedin_url.startswith("https://")):
            return False, f"LinkedIn URL '{linkedin_url}' is not a complete URL"
    
    return True, "Valid"


def extract_executive_contacts(extracted_data: dict) -> list[dict]:
    """
    Extract and validate executive contacts from Firecrawl extraction data.
    
    Args:
        extracted_data: Data extracted by Firecrawl using EXECUTIVE_CONTACT_SCHEMA
        
    Returns:
        List of validated executive contacts
    """
    contacts = extracted_data.get("executive_contacts", [])
    
    if not contacts:
        return []
    
    validated_contacts = []
    for contact in contacts:
        is_valid, reason = validate_executive_contact(contact)
        if is_valid:
            validated_contacts.append(contact)
        else:
            # Log rejection but don't fail
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f"Rejected contact: {reason} - {contact.get('full_name', 'Unknown')}")
    
    return validated_contacts

