"""
Strict Lead Confidence Scorer

Assesses confidence of leads based ONLY on evidence from source page.
No inference, guessing, or assumptions - only explicit evidence.
"""

import re
from typing import Dict, Any, Optional


def score_lead_confidence(lead_data: Dict[str, Any], source_evidence: str) -> float:
    """
    Assess confidence of lead based ONLY on evidence.
    
    Scoring rules:
    - 0.9-1.0: Executive listed on official leadership page with clear title
    - 0.7-0.89: Senior leader listed with partial company context
    - 0.5-0.69: Role listed but company context weak
    - Below 0.5: Insufficient evidence
    
    Args:
        lead_data: Lead dictionary with name, role, company, etc.
        source_evidence: Page text content from source URL
        
    Returns:
        Confidence score from 0.0 to 1.0
    """
    if not source_evidence or len(source_evidence.strip()) < 50:
        return 0.0  # Insufficient evidence
    
    source_evidence_lower = source_evidence.lower()
    
    # Extract key information from lead
    full_name = lead_data.get("full_name", "").strip()
    role = lead_data.get("role", lead_data.get("job_title", "")).strip()
    company_name = lead_data.get("business", lead_data.get("company", "")).strip()
    
    if not full_name or not role:
        return 0.0  # Missing required fields
    
    # Check if name appears in evidence
    name_in_evidence = False
    if full_name:
        # Try exact match first
        if full_name.lower() in source_evidence_lower:
            name_in_evidence = True
        else:
            # Try first and last name separately
            name_parts = full_name.split()
            if len(name_parts) >= 2:
                first_name = name_parts[0].lower()
                last_name = name_parts[-1].lower()
                if first_name in source_evidence_lower and last_name in source_evidence_lower:
                    # Check they appear close together (within 50 chars)
                    first_idx = source_evidence_lower.find(first_name)
                    last_idx = source_evidence_lower.find(last_name)
                    if first_idx != -1 and last_idx != -1:
                        if abs(first_idx - last_idx) < 50:
                            name_in_evidence = True
    
    if not name_in_evidence:
        return 0.0  # Name not found in evidence
    
    # Check if role appears in evidence
    role_in_evidence = False
    if role:
        role_lower = role.lower()
        if role_lower in source_evidence_lower:
            role_in_evidence = True
        else:
            # Check for role keywords
            role_keywords = [
                "ceo", "coo", "cfo", "cto", "president", "founder",
                "vp", "vice president", "director", "chief"
            ]
            for keyword in role_keywords:
                if keyword in role_lower and keyword in source_evidence_lower:
                    role_in_evidence = True
                    break
    
    if not role_in_evidence:
        return 0.3  # Name found but role not found
    
    # Check if name and role appear together (within 100 chars)
    name_role_proximity = False
    if name_in_evidence and role_in_evidence:
        name_lower = full_name.lower()
        role_lower = role.lower()
        
        # Find positions
        name_positions = [m.start() for m in re.finditer(re.escape(name_lower), source_evidence_lower)]
        role_positions = [m.start() for m in re.finditer(re.escape(role_lower), source_evidence_lower)]
        
        # If exact match not found, try role keywords
        if not role_positions:
            for keyword in ["ceo", "coo", "cfo", "cto", "president", "founder", "vp", "vice president", "director"]:
                if keyword in role_lower:
                    role_positions = [m.start() for m in re.finditer(keyword, source_evidence_lower)]
                    if role_positions:
                        break
        
        # Check proximity
        for name_pos in name_positions:
            for role_pos in role_positions:
                if abs(name_pos - role_pos) < 100:
                    name_role_proximity = True
                    break
            if name_role_proximity:
                break
    
    if not name_role_proximity:
        return 0.4  # Name and role found but not together
    
    # Check if page is official leadership/executive page
    is_leadership_page = False
    leadership_indicators = [
        "leadership", "executive", "management team", "our team",
        "about us", "company leadership", "executive team", "leadership team"
    ]
    for indicator in leadership_indicators:
        if indicator in source_evidence_lower:
            is_leadership_page = True
            break
    
    # Check URL if available
    source_url = lead_data.get("source_url", "").lower()
    if source_url:
        url_leadership_indicators = [
            "/leadership", "/executive", "/team", "/about/team",
            "/about/leadership", "/company/leadership", "/company/team"
        ]
        for indicator in url_leadership_indicators:
            if indicator in source_url:
                is_leadership_page = True
                break
    
    # Check if company name appears in evidence (for context)
    company_in_evidence = False
    if company_name:
        company_lower = company_name.lower()
        if company_lower in source_evidence_lower:
            company_in_evidence = True
    
    # Score based on evidence
    if is_leadership_page and name_role_proximity and company_in_evidence:
        # 0.9-1.0: Executive listed on official leadership page with clear title
        return 0.95
    elif is_leadership_page and name_role_proximity:
        # Executive on leadership page but company context missing
        return 0.90
    elif name_role_proximity and company_in_evidence:
        # 0.7-0.89: Senior leader listed with partial company context
        return 0.75
    elif name_role_proximity:
        # 0.5-0.69: Role listed but company context weak
        return 0.60
    else:
        # Below 0.5: Insufficient evidence
        return 0.45


def create_confidence_scoring_prompt(lead_json: str, page_text: str) -> str:
    """
    Create confidence scoring prompt with lead data and source evidence.
    
    Args:
        lead_json: Lead data as JSON string
        page_text: Source page text content
        
    Returns:
        Formatted prompt
    """
    prompt = """Assess the confidence of the following lead based ONLY on evidence.

Lead data:
{{LEAD_JSON}}

Source evidence:
{{PAGE_TEXT}}

Score confidence from 0.0 to 1.0 using these rules:
- 0.9–1.0: Executive listed on official leadership page with clear title
- 0.7–0.89: Senior leader listed with partial company context
- 0.5–0.69: Role listed but company context weak
- Below 0.5: Insufficient evidence

Return ONLY a single numeric score."""
    
    return prompt.replace("{{LEAD_JSON}}", lead_json).replace("{{PAGE_TEXT}}", page_text)


def score_lead_with_llm(lead_data: Dict[str, Any], source_evidence: str, use_llm: bool = False) -> float:
    """
    Score lead confidence using deterministic rules (default) or LLM (optional).
    
    Args:
        lead_data: Lead dictionary
        source_evidence: Source page text
        use_llm: If True, use LLM for scoring (requires OpenRouter)
        
    Returns:
        Confidence score from 0.0 to 1.0
    """
    # Default: Use deterministic scoring (no LLM)
    if not use_llm:
        return score_lead_confidence(lead_data, source_evidence)
    
    # Optional LLM scoring (if needed for complex cases)
    try:
        import json
        import os
        import requests
        
        openrouter_key = os.environ.get("OPENROUTER_KEY")
        if not openrouter_key:
            # Fallback to deterministic
            return score_lead_confidence(lead_data, source_evidence)
        
        lead_json = json.dumps(lead_data, indent=2)
        prompt = create_confidence_scoring_prompt(lead_json, source_evidence)
        
        # ⚠️ CRITICAL: Use centralized client with strict system prompt
        try:
            import sys
            import os
            # Add parent directories to path for import
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../../.."))
            from llm.openrouter_client import get_openrouter_client, CLASSIFICATION_SYSTEM_PROMPT
            
            client = get_openrouter_client()
            result = client.call_llm(
                prompt=prompt,
                system_prompt=CLASSIFICATION_SYSTEM_PROMPT + "\n\nYou are a confidence scorer. Return ONLY a single numeric score from 0.0 to 1.0. No explanation, no text, just the number.",
                max_tokens=50,
            ).strip()
            
            # Extract numeric score
            try:
                score = float(result)
                # Clamp to 0.0-1.0 range
                score = max(0.0, min(1.0, score))
                return score
            except ValueError:
                # Fallback to deterministic scoring
                return score_lead_confidence(lead_data, source_evidence)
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
        result = response.json()["choices"][0]["message"]["content"].strip()
        
        # Extract numeric score
        try:
            score = float(result)
            # Clamp to 0.0-1.0 range
            score = max(0.0, min(1.0, score))
            return score
        except ValueError:
            # Fallback to deterministic scoring
            return score_lead_confidence(lead_data, source_evidence)
    
    except Exception:
        # Fallback to deterministic scoring on any error
        return score_lead_confidence(lead_data, source_evidence)

