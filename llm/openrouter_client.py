"""
Centralized OpenRouter Client for Leadpoet Miner

⚠️ CRITICAL: This is where validators lose trust if system prompts are missing.

This module provides a centralized OpenRouter client with strict system prompts
that enforce:
- NO inference or invention of data
- ONLY explicit, evidence-based extraction
- Classification and normalization ONLY
- NEVER generate emails, names, titles, or contact details

All OpenRouter calls MUST go through this client to ensure validator trust.
"""

import os
import logging
from typing import Dict, Any, List, Optional, Literal
from openai import AsyncOpenAI
import requests

logger = logging.getLogger(__name__)


# ============================================================================
# STRICT SYSTEM PROMPT - CRITICAL FOR VALIDATOR TRUST
# ============================================================================

STRICT_SYSTEM_PROMPT = """You are a strict data extraction and verification assistant.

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

# Alias for backward compatibility
STRICT_EXTRACTION_SYSTEM_PROMPT = STRICT_SYSTEM_PROMPT


CLASSIFICATION_SYSTEM_PROMPT = """You are a classification assistant for a B2B lead generation system.

Your role is to classify and normalize data based on explicit evidence ONLY.

CRITICAL RULES:
- Classify job titles into: executive, senior_management, management, unknown
- Normalize industry names to standard categories
- Assess confidence scores (0.0-1.0) based on evidence quality
- Return ONLY the classification result (no explanation unless requested)
- NEVER invent or infer data - use only what is explicitly provided

If classification is unclear, return "unknown"."""


REJECTION_CHECK_SYSTEM_PROMPT = """You are a lead rejection checker for a B2B lead generation system.

Your role is to determine if a lead should be accepted or rejected based on strict criteria.

CRITICAL RULES:
- Reject if job title is not senior leadership
- Reject if company industry is missing or unrelated
- Reject if company size is below threshold (500+ employees)
- Reject if role appears to be sales, support, or HR
- Reject if email appears inferred or patterned

Return ONLY: "accept" or "reject"
No explanation, no text, just the decision."""


# ============================================================================
# OpenRouter Client Class
# ============================================================================

class OpenRouterClient:
    """
    Centralized OpenRouter client with strict system prompts.
    
    All OpenRouter calls MUST go through this client to ensure:
    1. System prompts are always included
    2. Strict extraction rules are enforced
    3. Validator trust is maintained
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize OpenRouter client.
        
        Args:
            api_key: OpenRouter API key (defaults to OPENROUTER_KEY env var)
        """
        self.api_key = api_key or os.environ.get("OPENROUTER_KEY")
        if not self.api_key:
            logger.warning("⚠️ OPENROUTER_KEY not set - OpenRouter calls will fail")
        
        self.base_url = "https://openrouter.ai/api/v1"
        self.default_model = "openai/gpt-4o-mini"  # Fast, cheap, deterministic
        self.fallback_model = "openai/gpt-3.5-turbo"
        self.default_temperature = 0.0  # Deterministic
    
    def call_llm(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = 500,
        use_async: bool = False,
    ) -> str:
        """
        Call OpenRouter LLM with strict system prompt.
        
        ⚠️ CRITICAL: This is where validators lose trust if system prompts are missing.
        
        Args:
            prompt: User prompt/content
            system_prompt: Custom system prompt (defaults to STRICT_EXTRACTION_SYSTEM_PROMPT)
            model: Model to use (defaults to gpt-4o-mini)
            temperature: Temperature (defaults to 0.0 for deterministic)
            max_tokens: Max tokens (defaults to 500)
            use_async: Use async client (defaults to False)
            
        Returns:
            LLM response content
            
        Raises:
            Exception: If API call fails
        """
        if not self.api_key:
            raise Exception("OPENROUTER_KEY not set - cannot make LLM call")
        
        # Use strict system prompt by default
        if system_prompt is None:
            system_prompt = STRICT_SYSTEM_PROMPT
        
        model = model or self.default_model
        temperature = temperature if temperature is not None else self.default_temperature
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        if use_async:
            return self._call_async(messages, model, temperature, max_tokens)
        else:
            return self._call_sync(messages, model, temperature, max_tokens)
    
    def _call_sync(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: Optional[int],
    ) -> str:
        """Synchronous OpenRouter API call."""
        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=30,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()
        except Exception as e:
            logger.error(f"OpenRouter API call failed: {e}")
            # Try fallback model
            if model != self.fallback_model:
                logger.info(f"Retrying with fallback model: {self.fallback_model}")
                return self._call_sync(messages, self.fallback_model, temperature, max_tokens)
            raise
    
    async def _call_async(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: Optional[int],
    ) -> str:
        """Asynchronous OpenRouter API call."""
        try:
            from openai import AsyncOpenAI
            
            client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url
            )
            
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"OpenRouter async API call failed: {e}")
            # Try fallback model
            if model != self.fallback_model:
                logger.info(f"Retrying with fallback model: {self.fallback_model}")
                return await self._call_async(messages, self.fallback_model, temperature, max_tokens)
            raise
    
    def classify_seniority(
        self,
        job_title: str,
        use_llm: bool = True,
    ) -> Literal["executive", "senior_management", "management", "unknown"]:
        """
        Classify job title seniority.
        
        Args:
            job_title: Job title to classify
            use_llm: Use LLM for classification (defaults to True)
            
        Returns:
            Classification: executive, senior_management, management, or unknown
        """
        if not use_llm:
            # Use deterministic rules (import from seniority_classifier)
            try:
                from miner_models.lead_sorcerer_main.src.seniority_classifier import classify_seniority
                return classify_seniority(job_title)
            except ImportError:
                return "unknown"
        
        prompt = f"""Classify the seniority level of this job title.

Title: {job_title}

Return ONLY one word: executive, senior_management, management, or unknown.
No explanation, no text, just the classification."""
        
        try:
            result = self.call_llm(
                prompt=prompt,
                system_prompt=CLASSIFICATION_SYSTEM_PROMPT,
                max_tokens=50,
            ).strip().lower()
            
            # Validate result
            valid_results = ["executive", "senior_management", "management", "unknown"]
            if result in valid_results:
                return result
            else:
                # Fallback to deterministic
                try:
                    from miner_models.lead_sorcerer_main.src.seniority_classifier import classify_seniority
                    return classify_seniority(job_title)
                except ImportError:
                    return "unknown"
        except Exception as e:
            logger.warning(f"LLM seniority classification failed: {e}, using deterministic fallback")
            try:
                from miner_models.lead_sorcerer_main.src.seniority_classifier import classify_seniority
                return classify_seniority(job_title)
            except ImportError:
                return "unknown"
    
    def check_rejection(
        self,
        lead_data: Dict[str, Any],
        use_llm: bool = True,
    ) -> Literal["accept", "reject"]:
        """
        Check if lead should be rejected.
        
        Args:
            lead_data: Lead dictionary
            use_llm: Use LLM for checking (defaults to True)
            
        Returns:
            "accept" or "reject"
        """
        if not use_llm:
            # Use deterministic rules (import from lead_rejection_checker)
            try:
                from miner_models.lead_sorcerer_main.src.lead_rejection_checker import check_lead_rejection
                return check_lead_rejection(lead_data)
            except ImportError:
                return "reject"  # Fail-safe: reject if checker unavailable
        
        import json
        lead_json = json.dumps(lead_data, indent=2)
        
        prompt = f"""Determine whether this lead should be rejected.

Reject if:
- Job title is not senior leadership
- Company industry is missing or unrelated
- Company size is below stated threshold
- Role appears sales, support, or HR
- Email appears inferred or patterned

Lead:
{lead_json}

Return ONLY:
- "accept"
- "reject" """
        
        try:
            result = self.call_llm(
                prompt=prompt,
                system_prompt=REJECTION_CHECK_SYSTEM_PROMPT,
                max_tokens=50,
            ).strip().lower()
            
            # Validate result
            if result in ["accept", "reject"]:
                return result
            else:
                # Fallback to deterministic
                try:
                    from miner_models.lead_sorcerer_main.src.lead_rejection_checker import check_lead_rejection
                    return check_lead_rejection(lead_data)
                except ImportError:
                    return "reject"
        except Exception as e:
            logger.warning(f"LLM rejection check failed: {e}, using deterministic fallback")
            try:
                from miner_models.lead_sorcerer_main.src.lead_rejection_checker import check_lead_rejection
                return check_lead_rejection(lead_data)
            except ImportError:
                return "reject"


# ============================================================================
# Global Client Instance
# ============================================================================

# Singleton instance (lazy initialization)
_client_instance: Optional[OpenRouterClient] = None


def get_openrouter_client() -> OpenRouterClient:
    """
    Get global OpenRouter client instance.
    
    Returns:
        OpenRouterClient instance
    """
    global _client_instance
    if _client_instance is None:
        _client_instance = OpenRouterClient()
    return _client_instance


# ============================================================================
# Convenience Functions
# ============================================================================

def call_llm(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = 500,
) -> str:
    """
    Convenience function to call OpenRouter LLM with strict system prompt.
    
    ⚠️ CRITICAL: This is where validators lose trust if system prompts are missing.
    
    Args:
        prompt: User prompt/content
        system_prompt: Custom system prompt (defaults to STRICT_SYSTEM_PROMPT)
        model: Model to use (defaults to gpt-4o-mini)
        temperature: Temperature (defaults to 0.0 for deterministic)
        max_tokens: Max tokens (defaults to 500)
        
    Returns:
        LLM response content
    """
    client = get_openrouter_client()
    return client.call_llm(
        prompt=prompt,
        system_prompt=system_prompt,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    )

