# Strict Data Extraction Policy

## Core Principles

**Validator trust is more important than recall.**

1. **Do NOT invent, guess, infer, or assume any information**
2. **Only extract information that is explicitly present in the provided text**
3. **If a field is missing or unclear, return null**
4. **Do NOT generate or infer email addresses**
5. **Do NOT infer job titles or seniority beyond exact text**
6. **Do NOT normalize names unless explicitly written**
7. **Do NOT use external knowledge**

## Implementation

### Email Addresses

**STRICT RULE**: Only use emails explicitly stated in Firecrawl extraction.

**FORBIDDEN**:
- ❌ Generating emails from domain + name
- ❌ Inferring email patterns (firstname.lastname@domain.com)
- ❌ Using default or fallback emails
- ❌ Creating emails from company names

**ALLOWED**:
- ✅ Using emails explicitly visible in page text (with @ symbol)
- ✅ Validating format of explicitly extracted emails
- ✅ Leaving email empty (null) if not explicitly present

**Result**: Leads without explicit emails are rejected (validator trust > recall)

### Names

**STRICT RULE**: Use names exactly as written, do NOT normalize.

**FORBIDDEN**:
- ❌ Normalizing capitalization
- ❌ Splitting full_name to infer first/last
- ❌ Combining first/last to infer full_name
- ❌ Modifying name format

**ALLOWED**:
- ✅ Using names exactly as extracted from Firecrawl
- ✅ Preserving original capitalization and format
- ✅ Leaving fields empty if not explicitly present

**Note**: Normalization is only used internally for contact ID generation (deduplication), but original values are preserved in lead data.

### Job Titles / Roles

**STRICT RULE**: Use job titles exactly as written, do NOT infer seniority.

**FORBIDDEN**:
- ❌ Inferring seniority from job title text
- ❌ Normalizing job titles
- ❌ Guessing roles based on company structure
- ❌ Using external knowledge to classify roles

**ALLOWED**:
- ✅ Using job titles exactly as extracted from Firecrawl
- ✅ Preserving original capitalization and format
- ✅ Leaving role empty if not explicitly present

### LinkedIn URLs

**STRICT RULE**: Only use complete LinkedIn URLs explicitly stated.

**FORBIDDEN**:
- ❌ Generating LinkedIn URLs from partial paths
- ❌ Inferring LinkedIn URLs from usernames
- ❌ Using default LinkedIn URLs from config
- ❌ Creating LinkedIn URLs from names

**ALLOWED**:
- ✅ Using complete LinkedIn URLs explicitly visible in page text
- ✅ Leaving LinkedIn empty if not explicitly present

### Company Information

**STRICT RULE**: Extract only explicitly stated company information.

**FORBIDDEN**:
- ❌ Inferring industry from company description
- ❌ Guessing employee count
- ❌ Assuming geography from domain
- ❌ Using external knowledge to fill gaps

**ALLOWED**:
- ✅ Using company information explicitly visible in page text
- ✅ Leaving fields empty if not explicitly present

## Firecrawl Extraction Prompt

The Firecrawl extraction prompt explicitly instructs:

```
CRITICAL EXTRACTION RULES:
- Extract ONLY information that is EXPLICITLY stated on the page
- Use null/empty for any information not found
- Do NOT invent, guess, or infer any data
- Do NOT extract from contact pages, sales pages, or generic pages
- ONLY extract from leadership/executive/team pages

For each contact, provide EXACTLY as written:
- Full name (EXACTLY as written on page - do NOT normalize, capitalize, or modify)
- Job title/role (EXACTLY as written on page - do NOT infer seniority or normalize)
- Email (ONLY if explicitly stated with @ symbol visible - otherwise null)
- LinkedIn URL (ONLY if complete URL explicitly stated - otherwise null)
- Source text snippet showing EXACT text where name and title appear

CRITICAL: Do NOT:
- Normalize names (use exactly as written)
- Infer job titles or seniority (use exact text only)
- Generate email addresses (only use if @ symbol is visible)
- Generate LinkedIn URLs (only use if complete URL is visible)
- Use external knowledge to fill gaps
- Assume or guess any information
```

## Lead Processing

### Conversion to Legacy Format

When converting Lead Sorcerer records to legacy format:

1. **Extract contact information exactly as stated**
   - No name splitting or combining
   - No normalization
   - Use original extracted values

2. **Email handling**
   - Only use emails explicitly extracted
   - Validate format if present
   - Leave empty if not explicitly present
   - **NEVER generate emails**

3. **LinkedIn handling**
   - Only use complete URLs explicitly extracted
   - Leave empty if not explicitly present
   - **NEVER generate or infer LinkedIn URLs**

4. **Fail-safe checks**
   - Reject leads with missing website
   - Reject leads with missing source_url
   - Reject leads with missing critical fields
   - **Prefer rejection over uncertainty**

## Validation Flow

```
Firecrawl Extraction
    ↓
Extract ONLY explicitly stated information
    ↓
Preserve original values (no normalization)
    ↓
Convert to Legacy Format
    ↓
Use original extracted values
    ↓
Validate Required Fields
    ↓ [Missing] → REJECT
    ↓ [Present]
ICP Validation
    ↓ [Fail] → REJECT
    ↓ [Pass]
ACCEPT LEAD
```

## Expected Behavior

- **High Rejection Rate**: Expected due to strict extraction
- **Quality over Quantity**: Fewer leads, higher quality
- **Zero Schema Violations**: All accepted leads are compliant
- **Validator Trust**: Consistent high-quality submissions
- **Long-term Scoring**: Optimized for reputation system

## Monitoring

Track:
- Rejection rate by reason
- Missing field frequency
- Email extraction rate
- LinkedIn extraction rate
- Lead quality scores

## Summary

✅ **No Data Invention**: All data must be explicitly extracted
✅ **No Inference**: No guessing or assuming
✅ **No Normalization**: Use values exactly as written
✅ **No Generation**: No email or URL generation
✅ **Validator Trust > Recall**: Prefer rejection over uncertainty

**Result**: Conservative, factual, verifiable data extraction optimized for validator trust.

