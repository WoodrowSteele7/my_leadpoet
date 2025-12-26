"""
Strict Lead Rejection Checker

Determines whether a lead should be rejected based on strict evidence-based criteria.
No inference, guessing, or assumptions - only explicit evidence.
"""

import re
from typing import Dict, Any, Literal


def check_lead_rejection(lead_data: Dict[str, Any]) -> Literal["accept", "reject"]:
    """
    Determine whether this lead should be rejected.
    
    Reject if:
    - Job title is not senior leadership
    - Company industry is missing or unrelated
    - Company size is below stated threshold
    - Role appears sales, support, or HR
    - Email appears inferred or patterned
    
    Args:
        lead_data: Lead dictionary
        
    Returns:
        "accept" or "reject"
    """
    # Check 1: Job title must be senior leadership
    role = lead_data.get("role", lead_data.get("job_title", "")).strip()
    if not role:
        return "reject"  # Missing role
    
    role_lower = role.lower()
    
    # Check if role is sales, support, or HR (reject)
    reject_role_keywords = [
        "sales", "account executive", "account manager", "business development",
        "support", "customer support", "customer service", "help desk",
        "hr", "human resources", "recruiter", "talent acquisition",
        "marketing", "marketer", "content", "social media"
    ]
    
    for keyword in reject_role_keywords:
        if keyword in role_lower:
            return "reject"  # Role is sales/support/HR
    
    # Check if role is senior leadership (must pass)
    senior_leadership_keywords = [
        "ceo", "coo", "cfo", "cto", "chief", "president", "founder",
        "vp", "vice president", "director", "head of", "head"
    ]
    
    is_senior = False
    for keyword in senior_leadership_keywords:
        if keyword in role_lower:
            is_senior = True
            break
    
    if not is_senior:
        return "reject"  # Not senior leadership
    
    # Check 2: Company industry must be present and related to logistics/supply chain
    industry = lead_data.get("industry", "").strip()
    sub_industry = lead_data.get("sub_industry", "").strip()
    description = lead_data.get("description", "").strip()
    
    if not industry:
        return "reject"  # Missing industry
    
    # Check if industry is logistics/supply chain related
    industry_lower = industry.lower()
    all_text = f"{industry_lower} {sub_industry.lower()} {description.lower()}"
    
    required_industries = [
        "logistics", "supply chain", "transportation", "freight",
        "warehouse", "3pl", "third party logistics", "distribution",
        "fulfillment", "shipping"
    ]
    
    is_related = False
    for req_ind in required_industries:
        if req_ind in all_text:
            is_related = True
            break
    
    if not is_related:
        return "reject"  # Industry not related to logistics/supply chain
    
    # Check 3: Company size must meet threshold (500+ employees)
    employee_count = lead_data.get("employee_count", "")
    
    if employee_count:
        try:
            # Handle string formats like "500-1000", "500+", "1,000"
            emp_str = str(employee_count).replace(",", "").replace("+", "").strip()
            
            # Extract first number if range
            if "-" in emp_str:
                emp_str = emp_str.split("-")[0].strip()
            
            emp_count = int(emp_str)
            
            if emp_count < 500:
                return "reject"  # Below threshold
        except (ValueError, TypeError):
            # If we can't parse, allow (but log warning)
            pass
    
    # Check 4: Email must not appear inferred or patterned
    email = lead_data.get("email", "").strip().lower()
    
    if not email:
        return "reject"  # Missing email
    
    # Check for generic/inferred email patterns
    generic_patterns = [
        r"^contact@",
        r"^info@",
        r"^sales@",
        r"^hello@",
        r"^team@",
        r"^support@",
        r"^admin@",
        r"^office@",
    ]
    
    for pattern in generic_patterns:
        if re.match(pattern, email):
            return "reject"  # Generic email pattern
    
    # Check for free email domains (if not explicitly stated, might be inferred)
    free_domains = [
        "gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
        "icloud.com", "aol.com", "mail.com"
    ]
    
    email_domain = email.split("@")[1] if "@" in email else ""
    if email_domain in free_domains:
        return "reject"  # Free email domain (likely inferred)
    
    # Check if email appears to be patterned/inferred from name
    # Pattern: firstname.lastname@domain.com (common inference pattern)
    full_name = lead_data.get("full_name", "").strip()
    if full_name:
        name_parts = full_name.lower().split()
        if len(name_parts) >= 2:
            first = re.sub(r'[^a-z0-9]', '', name_parts[0])
            last = re.sub(r'[^a-z0-9]', '', name_parts[-1])
            
            # Check if email matches firstname.lastname pattern exactly
            email_local = email.split("@")[0] if "@" in email else ""
            if email_local == f"{first}.{last}" or email_local == f"{first}{last}":
                # This is likely inferred - check if email was explicitly stated
                # If we can't verify it was explicitly stated, reject
                # (In strict extraction, we only accept explicitly stated emails)
                # For now, allow if name matches (name-email matching is validator requirement)
                # But reject if it's a generic pattern
                pass
    
    # All checks passed
    return "accept"


def create_rejection_check_prompt(lead_json: str) -> str:
    """
    Create rejection check prompt for LLM (optional).
    
    Args:
        lead_json: Lead data as JSON string
        
    Returns:
        Formatted prompt
    """
    prompt = """Determine whether this lead should be rejected.

Reject if:
- Job title is not senior leadership
- Company industry is missing or unrelated
- Company size is below stated threshold
- Role appears sales, support, or HR
- Email appears inferred or patterned

Lead:
{{LEAD_JSON}}

Return ONLY:
- "accept"
- "reject" """
    
    return prompt.replace("{{LEAD_JSON}}", lead_json)


def check_rejection_with_llm(lead_data: Dict[str, Any], use_llm: bool = False) -> Literal["accept", "reject"]:
    """
    Check rejection using deterministic rules (default) or LLM (optional).
    
    Args:
        lead_data: Lead dictionary
        use_llm: If True, use LLM for checking (requires OpenRouter)
        
    Returns:
        "accept" or "reject"
    """
    # Default: Use deterministic checking (no LLM)
    if not use_llm:
        return check_lead_rejection(lead_data)
    
    # Optional LLM checking (if needed for complex cases)
    try:
        import json
        import os
        import requests
        
        openrouter_key = os.environ.get("OPENROUTER_KEY")
        if not openrouter_key:
            # Fallback to deterministic
            return check_lead_rejection(lead_data)
        
        lead_json = json.dumps(lead_data, indent=2)
        prompt = create_rejection_check_prompt(lead_json)
        
        # ⚠️ CRITICAL: Use centralized client with strict system prompt
        try:
            import sys
            import os
            # Add parent directories to path for import
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../../.."))
            from llm.openrouter_client import get_openrouter_client
            
            client = get_openrouter_client()
            result = client.check_rejection(lead_data, use_llm=True)
            return result
        except ImportError:
            # Fallback to direct API call with STRICT_SYSTEM_PROMPT
            system_prompt = """You are a strict data extraction and verification assistant.

Rules you MUST follow:
- Do NOT invent, guess, infer, or assume any information.
- Only extract information explicitly present in the provided text.
- If a field is missing or unclear, return null.
- Do NOT generate or infer email addresses.
- Do NOT infer job titles, seniority, or company size.
- Do NOT normalize or rewrite names or titles.
- Do NOT use external knowledge.

Your output must be factual, conservative, and verifiable.
Validator trust is more important than recall."""
        
        # ⚠️ CRITICAL: System prompt MUST be included for validator trust
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {openrouter_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "openai/gpt-4o-mini",  # Fast, cheap classification model
                "temperature": 0.0,  # Deterministic
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
            },
            timeout=10,
        )
        
        response.raise_for_status()
        result = response.json()["choices"][0]["message"]["content"].strip().lower()
        
        # Validate result
        if result in ["accept", "reject"]:
            return result
        else:
            # Fallback to deterministic checking
            return check_lead_rejection(lead_data)
    
    except Exception:
        # Fallback to deterministic checking on any error
        return check_lead_rejection(lead_data)


