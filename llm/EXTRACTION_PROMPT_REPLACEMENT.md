# Extraction Prompt Replacement - Critical for Validator Trust

## ✅ STEP 3 COMPLETE: Extraction Prompt Replaced

**Problem**: Extraction prompts were verbose and could lead to inference or guessing.

**Solution**: Replaced with strict, concise prompt that explicitly prohibits guessing and inference.

## Prompt Replacement

### ❌ BEFORE (Verbose, Risk of Inference)
```
EXECUTIVE CONTACT EXTRACTION:
Extract executive contact information from the page content.

ONLY include individuals who:
- Are EXPLICITLY listed on the page
- Hold senior operational or executive roles:
  * C-level: CEO, COO, CFO, CTO, President, Founder
  * VP-level: VP Operations, VP Supply Chain, VP Logistics, Vice President
  * Director-level: Director Operations, Director Supply Chain, Director Logistics
- Have a CLEARLY STATED job title (do NOT infer roles)

For each valid individual, extract:
- full_name: EXACT text as written (do NOT normalize, capitalize, or modify)
- job_title: EXACT text as written (do NOT infer seniority or normalize)
- email: ONLY if explicitly written with @ symbol visible, otherwise null
- linkedin_url: ONLY if explicitly written as complete URL, otherwise null
- source_text_snippet: Exact text from page showing where name and title appear

CRITICAL: Do NOT:
- Normalize names (use exactly as written)
- Infer job titles or seniority (use exact text only)
- Generate email addresses (only use if @ symbol is visible)
- Generate LinkedIn URLs (only use if complete URL is visible)
- Use external knowledge to fill gaps
- Assume or guess any information
...
```

### ✅ AFTER (Strict, No Inference)
```
Extract executive contacts from the following page content.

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
❌ No inferred CEO emails
```

## Files Updated

1. ✅ **`miner_models/lead_sorcerer_main/src/executive_contact_extractor.py`**
   - Replaced `EXECUTIVE_CONTACT_EXTRACTION_PROMPT`
   - Lines 52-67: New strict prompt

2. ✅ **`miner_models/lead_sorcerer_main/src/crawl.py`**
   - Replaced executive extraction section in `FIRECRAWL_EXTRACT_PROMPT`
   - Lines 199-210: New strict prompt section

## Key Changes

1. **Simplified Rules**: Removed verbose explanations, kept only essential rules
2. **Explicit Prohibitions**: Added clear ❌ markers for common mistakes
3. **No Inference**: Explicitly prohibits guessing, inferred emails, and sales@ patterns
4. **Clear Structure**: Simple bullet points instead of nested explanations

## Impact

This change ensures:
1. **No Guessing**: LLMs cannot guess or infer contact information
2. **No Pattern Matching**: Prohibits common patterns like "sales@company.com"
3. **No CEO Inference**: Explicitly prohibits inferring CEO emails from names
4. **Strict Extraction**: Only explicitly listed contacts are extracted
5. **Validator Trust**: Clear, concise rules prevent data invention

## Verification

All prompts verified:
```bash
✅ miner_models/lead_sorcerer_main/src/executive_contact_extractor.py: Has new strict prompt
✅ miner_models/lead_sorcerer_main/src/crawl.py: Has new strict prompt
```

## Critical Rules Enforced

- ✅ Only explicitly listed individuals
- ✅ Only senior leadership roles
- ✅ Exact text as written
- ✅ Email/LinkedIn only if explicitly present
- ❌ No guessing
- ❌ No "sales@company.com"
- ❌ No inferred CEO emails

