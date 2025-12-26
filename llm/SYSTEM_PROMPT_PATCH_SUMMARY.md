# System Prompt Patch Summary - Critical for Validator Trust

## ⚠️ CRITICAL FIX APPLIED

**Problem**: OpenRouter calls were missing system prompts, causing validators to lose trust when LLMs invented or inferred data.

**Solution**: All OpenRouter calls now include `STRICT_SYSTEM_PROMPT` in the messages array.

## Pattern Change

### ❌ BEFORE (Bad for Validators)
```python
messages = [
    {"role": "user", "content": prompt}
]
```

### ✅ AFTER (Validator-Safe)
```python
messages = [
    {"role": "system", "content": STRICT_SYSTEM_PROMPT},
    {"role": "user", "content": prompt}
]
```

**📌 This single change is the biggest score unlock.**

## Files Patched

All OpenRouter calls have been updated to include system prompts:

1. ✅ **`llm/openrouter_client.py`**
   - Centralized client with `STRICT_SYSTEM_PROMPT`
   - All `call_llm()` calls automatically include system prompt

2. ✅ **`miner_models/lead_sorcerer_main/src/domain.py`**
   - `LLMScorer.score_domain()` - Both primary and fallback models
   - Lines 240, 252: System prompt included

3. ✅ **`miner_models/lead_sorcerer_main/src/seniority_classifier.py`**
   - `classify_seniority_with_llm()` - Fallback API call
   - Line 175: System prompt included

4. ✅ **`miner_models/lead_sorcerer_main/src/lead_rejection_checker.py`**
   - `check_rejection_with_llm()` - Fallback API call
   - Line 261: System prompt included

5. ✅ **`miner_models/lead_sorcerer_main/src/lead_confidence_scorer.py`**
   - `score_lead_confidence_with_llm()` - Fallback API call
   - Line 274: System prompt included

6. ✅ **`validator_models/automated_checks.py`**
   - `verify_linkedin_with_llm()` - Line 2310: System prompt included
   - `check_stage5_unified()` - Line 5826: System prompt included

## System Prompt Content

All calls use this strict system prompt:

```
You are a strict data extraction and verification assistant.

Rules you MUST follow:
- Do NOT invent, guess, infer, or assume any information.
- Only extract information explicitly present in the provided text.
- If a field is missing or unclear, return null.
- Do NOT generate or infer email addresses.
- Do NOT infer job titles, seniority, or company size.
- Do NOT normalize or rewrite names or titles.
- Do NOT use external knowledge.

Your output must be factual, conservative, and verifiable.
Validator trust is more important than recall.
```

## Verification

All files verified:
```bash
✅ miner_models/lead_sorcerer_main/src/domain.py: Has system prompt (2 call(s))
✅ miner_models/lead_sorcerer_main/src/seniority_classifier.py: Has system prompt (1 call(s))
✅ miner_models/lead_sorcerer_main/src/lead_rejection_checker.py: Has system prompt (1 call(s))
✅ miner_models/lead_sorcerer_main/src/lead_confidence_scorer.py: Has system prompt (1 call(s))
✅ validator_models/automated_checks.py: Has system prompt (2 call(s))
```

## Impact

This change ensures:
1. **No Data Invention**: LLMs cannot invent emails, names, or titles
2. **Evidence-Based Only**: Only explicitly stated information is extracted
3. **Validator Trust**: Validators maintain trust in miner submissions
4. **Consistent Behavior**: All LLM calls follow the same strict rules

## Future Maintenance

**CRITICAL**: When adding new OpenRouter calls, ALWAYS include the system prompt:

```python
from llm.openrouter_client import STRICT_SYSTEM_PROMPT

messages = [
    {"role": "system", "content": STRICT_SYSTEM_PROMPT},
    {"role": "user", "content": prompt}
]
```

Or use the centralized client:

```python
from llm.openrouter_client import call_llm

response = call_llm(prompt=prompt)  # System prompt automatically included
```

