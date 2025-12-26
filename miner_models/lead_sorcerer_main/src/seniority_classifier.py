"""
Strict Seniority Classifier

Classifies job title seniority level using exact title text.
No rewriting, normalization, or inference - only classification.
"""

from typing import Literal


def classify_seniority(job_title: str) -> Literal["executive", "senior_management", "management", "unknown"]:
    """
    Classify the seniority level of a job title.
    
    Rules:
    - Use the title exactly as provided
    - Do NOT rewrite or improve the title
    - If unclear, return "unknown"
    
    Args:
        job_title: Job title exactly as written
        
    Returns:
        One of: "executive", "senior_management", "management", "unknown"
    """
    if not job_title or not str(job_title).strip():
        return "unknown"
    
    title_lower = str(job_title).lower().strip()
    
    # Check in order of specificity (most specific first to avoid false matches)
    
    # 1. Check for "executive director" FIRST (before checking "executive" alone)
    if "executive director" in title_lower:
        return "senior_management"
    
    # 2. Check for "vice president" FIRST (before checking "president" alone)
    if "vice president" in title_lower or "vice-president" in title_lower:
        return "senior_management"
    
    # 3. Check for VP variations
    if any(keyword in title_lower for keyword in [
        "vp ", " svp", " evp", "senior vice president", "executive vice president"
    ]):
        return "senior_management"
    
    # 4. Check for Director (but NOT "executive director" which was already checked)
    if "director" in title_lower:
        return "senior_management"
    
    # 5. Check for "head of" or "head " (but not standalone "head" which is too generic)
    if "head of" in title_lower or " head " in title_lower:
        return "senior_management"
    
    # 6. Executive level (C-level, President without "Vice", Founder)
    # Check these AFTER checking VP and Director to avoid false matches
    if any(keyword in title_lower for keyword in [
        "ceo", "chief executive officer",
        "coo", "chief operating officer",
        "cfo", "chief financial officer",
        "cto", "chief technology officer",
        "cmo", "chief marketing officer",
        "chro", "chief human resources officer",
        "chief ", "president", "founder", "co-founder",
        "owner", "principal", "managing partner"
    ]):
        return "executive"
    
    # 7. Management (Manager, Lead, Supervisor)
    if any(keyword in title_lower for keyword in [
        "manager", "manages", "managing",
        " lead", "supervisor", "supervises",
        "coordinator", "administrator"
    ]):
        return "management"
    
    # If no match, return unknown
    return "unknown"


def create_seniority_classification_prompt(job_title: str) -> str:
    """
    Create classification prompt for LLM (optional).
    
    Args:
        job_title: Job title to classify
        
    Returns:
        Formatted prompt
    """
    prompt = """Classify the seniority level of the following job title.

Rules:
- Use the title exactly as provided.
- Do NOT rewrite or improve the title.
- If unclear, return "unknown".

Title:
{{JOB_TITLE}}

Return one of:
- executive
- senior_management
- management
- unknown"""
    
    return prompt.replace("{{JOB_TITLE}}", job_title)


def classify_seniority_with_llm(job_title: str, use_llm: bool = False) -> Literal["executive", "senior_management", "management", "unknown"]:
    """
    Classify seniority using deterministic rules (default) or LLM (optional).
    
    Args:
        job_title: Job title to classify
        use_llm: If True, use LLM for classification (requires OpenRouter)
        
    Returns:
        One of: "executive", "senior_management", "management", "unknown"
    """
    # Default: Use deterministic classification (no LLM)
    if not use_llm:
        return classify_seniority(job_title)
    
    # Optional LLM classification (if needed for complex cases)
    try:
        import os
        import requests
        
        openrouter_key = os.environ.get("OPENROUTER_KEY")
        if not openrouter_key:
            # Fallback to deterministic
            return classify_seniority(job_title)
        
        prompt = create_seniority_classification_prompt(job_title)
        
        # ⚠️ CRITICAL: Use centralized client with strict system prompt
        try:
            import sys
            import os
            # Add parent directories to path for import
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../../.."))
            from llm.openrouter_client import get_openrouter_client
            
            client = get_openrouter_client()
            result = client.classify_seniority(job_title, use_llm=True)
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
        valid_results = ["executive", "senior_management", "management", "unknown"]
        if result in valid_results:
            return result
        else:
            # Fallback to deterministic classification
            return classify_seniority(job_title)
    
    except Exception:
        # Fallback to deterministic classification on any error
        return classify_seniority(job_title)

