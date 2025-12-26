# System Prompt Implementation - Critical for Validator Trust

## ⚠️ CRITICAL ISSUE FIXED

**Problem**: OpenRouter calls were missing system prompts, causing validators to lose trust when LLMs invented or inferred data.

**Solution**: Centralized OpenRouter client at `llm/openrouter_client.py` with strict system prompts that enforce:
- NO inference or invention of data
- ONLY explicit, evidence-based extraction
- Classification and normalization ONLY
- NEVER generate emails, names, titles, or contact details

## File Location

**Primary File**: `leadpoet/llm/openrouter_client.py`

This is the EXACT file where system prompts must go. All OpenRouter calls MUST use this centralized client.

## System Prompts

### 1. STRICT_EXTRACTION_SYSTEM_PROMPT (Default)

Enforces strict extraction rules:
- NEVER invent, guess, or infer data
- Use ONLY explicitly stated information
- Require clear evidence for every extracted field
- Return null/empty/unknown if evidence is missing

### 2. CLASSIFICATION_SYSTEM_PROMPT

For classification tasks:
- Classify job titles into categories
- Normalize industry names
- Assess confidence scores based on evidence
- Return ONLY classification result

### 3. REJECTION_CHECK_SYSTEM_PROMPT

For lead rejection checking:
- Reject if job title is not senior leadership
- Reject if industry is missing or unrelated
- Reject if company size is below threshold
- Reject if role is sales/support/HR
- Reject if email appears inferred or patterned

## Usage

### Basic Usage

```python
from llm.openrouter_client import call_llm

response = call_llm(
    prompt="Classify this job title: CEO",
    max_tokens=50
)
```

### Advanced Usage

```python
from llm.openrouter_client import get_openrouter_client, CLASSIFICATION_SYSTEM_PROMPT

client = get_openrouter_client()
response = client.call_llm(
    prompt="Classify this job title: CEO",
    system_prompt=CLASSIFICATION_SYSTEM_PROMPT,
    model="openai/gpt-4o-mini",
    temperature=0.0,
    max_tokens=50
)
```

### Convenience Methods

```python
from llm.openrouter_client import get_openrouter_client

client = get_openrouter_client()

# Classify seniority
seniority = client.classify_seniority("CEO", use_llm=True)

# Check rejection
decision = client.check_rejection(lead_data, use_llm=True)
```

## Updated Files

All OpenRouter calls have been updated to use the centralized client:

1. **`miner_models/lead_sorcerer_main/src/domain.py`**
   - Updated `LLMScorer.score_domain()` to use system prompt

2. **`miner_models/lead_sorcerer_main/src/seniority_classifier.py`**
   - Updated `classify_seniority_with_llm()` to use centralized client

3. **`miner_models/lead_sorcerer_main/src/lead_rejection_checker.py`**
   - Updated `check_rejection_with_llm()` to use centralized client

4. **`miner_models/lead_sorcerer_main/src/lead_confidence_scorer.py`**
   - Updated `score_lead_confidence_with_llm()` to use centralized client

## Key Features

1. **Automatic System Prompt**: All calls include strict system prompt by default
2. **Fallback Support**: Falls back to deterministic rules if LLM fails
3. **Error Handling**: Graceful error handling with fallback models
4. **Singleton Pattern**: Global client instance for efficiency
5. **Type Safety**: Full type hints for better code quality

## Validator Trust

This implementation ensures validators maintain trust by:

1. **Preventing Data Invention**: System prompt explicitly prohibits inference
2. **Enforcing Evidence**: Requires explicit evidence for all extracted data
3. **Strict Classification**: Only allows classification/normalization, not generation
4. **Deterministic Fallbacks**: Falls back to deterministic rules if LLM fails

## Testing

```bash
# Test import
python3 -c "from llm.openrouter_client import get_openrouter_client; print('✅ Import successful')"

# Test initialization
python3 -c "from llm.openrouter_client import get_openrouter_client; client = get_openrouter_client(); print(f'✅ Client: {type(client).__name__}')"
```

## Migration Guide

### Before (❌ Missing System Prompt)

```python
response = requests.post(
    "https://openrouter.ai/api/v1/chat/completions",
    json={
        "model": "openai/gpt-4o-mini",
        "messages": [
            {"role": "user", "content": prompt}  # ❌ No system prompt!
        ],
    },
)
```

### After (✅ With System Prompt)

```python
from llm.openrouter_client import call_llm

response = call_llm(prompt=prompt)  # ✅ Automatic system prompt included
```

## Critical Rules Enforced

1. **NO INFERENCE**: Never invent, guess, or infer data
2. **EVIDENCE-BASED**: Use ONLY explicitly stated information
3. **CLASSIFICATION ONLY**: Normalize and classify, don't generate
4. **NEVER GENERATE**: Never generate emails, names, titles, or contact details
5. **STRICT EXTRACTION**: Extract names/titles EXACTLY as written
6. **CONFIDENCE SCORING**: Score based ONLY on evidence quality
7. **REJECTION CRITERIA**: Strict rejection rules enforced

## Notes

- All system prompts are defined at the top of `openrouter_client.py`
- System prompts can be customized per call if needed
- Default system prompt is `STRICT_EXTRACTION_SYSTEM_PROMPT`
- Temperature is always 0.0 for deterministic results
- Default model is `gpt-4o-mini` (fast, cheap, deterministic)

