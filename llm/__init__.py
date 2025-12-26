"""
Centralized OpenRouter LLM Client Module

⚠️ CRITICAL: This module ensures all OpenRouter calls include strict system prompts
to maintain validator trust. Never make direct OpenRouter API calls - always use
this centralized client.

Key Functions:
- call_llm(): Convenience function for LLM calls with strict system prompt
- get_openrouter_client(): Get global OpenRouter client instance
- OpenRouterClient: Main client class with strict extraction rules
"""

from .openrouter_client import (
    OpenRouterClient,
    get_openrouter_client,
    call_llm,
    STRICT_SYSTEM_PROMPT,
    STRICT_EXTRACTION_SYSTEM_PROMPT,  # Alias for backward compatibility
    CLASSIFICATION_SYSTEM_PROMPT,
    REJECTION_CHECK_SYSTEM_PROMPT,
)

__all__ = [
    "OpenRouterClient",
    "get_openrouter_client",
    "call_llm",
    "STRICT_SYSTEM_PROMPT",
    "STRICT_EXTRACTION_SYSTEM_PROMPT",  # Alias for backward compatibility
    "CLASSIFICATION_SYSTEM_PROMPT",
    "REJECTION_CHECK_SYSTEM_PROMPT",
]

