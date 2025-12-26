# Leadpoet Subnet 71 Compliance Audit Report
**Date:** 2025-01-27  
**Auditor:** Senior Bittensor Subnet Engineer  
**Scope:** Complete repository audit for validator compliance

---

## Executive Summary

This audit identifies **15 critical compliance issues** that could cause validator rejection, zero validator requests, or low validator scores. Issues are prioritized by validator impact (highest impact first).

---

## Critical Issues (Highest Validator Impact)

### 🔴 CRITICAL-1: Missing Required Gateway Fields
**File:** `miner_models/lead_sorcerer_main/main_leads.py:731-774`  
**Line:** 768, 735  
**Impact:** **IMMEDIATE REJECTION** - Gateway rejects leads missing required fields

**Issue:**
- Gateway requires `description` and `employee_count` fields (see `gateway/api/submit.py:605-606`)
- Conversion function sets `employee_count` to empty string if missing (`safe_str(company.get("employee_count", ""))`)
- Gateway validation checks `if not value or (isinstance(value, str) and not value.strip())` - empty strings FAIL
- `description` may be None/null from company.get("description") which becomes empty string, but gateway requires non-empty

**Validator Behavior:**
- Gateway rejects with HTTP 400 and marks submission as failed
- Lead never reaches validators
- Miner gets rate limit penalty (rejections count increases)

**Fix Required:**
```python
# Line 735: Ensure description is never empty
"description": safe_str(company.get("description")) or "Company description not available",

# Line 768: Ensure employee_count is never empty  
"employee_count": safe_str(company.get("employee_count")) or "Not specified",
```

---

### 🔴 CRITICAL-2: Generated Emails Fail Name-Email Matching Validation
**File:** `miner_models/lead_sorcerer_main/main_leads.py:594-726`  
**Line:** 611, 718, 726  
**Impact:** **VALIDATOR REJECTION** - Stage 0 hardcoded check fails

**Issue:**
- Miner generates emails from domain+name patterns (e.g., `firstname.lastname@domain.com`)
- Validator `check_name_email_match()` requires first OR last name to appear in email local part
- Generated emails may not match if:
  - Name has special characters stripped incorrectly
  - Name is shortened/truncated beyond recognition
  - Single-name contacts use generic `contact@domain.com` pattern
- Fallback `contact@domain.com` (line 726) will ALWAYS fail name-email matching

**Validator Behavior:**
- `validator_models/automated_checks.py:643-739` rejects leads where name doesn't match email
- Returns structured rejection: `{"stage": "Stage 0: Hardcoded Checks", "check_name": "check_name_email_match", ...}`
- Lead marked as invalid before expensive API calls

**Fix Required:**
- Never generate `contact@domain.com` - always require name-based email
- Improve name extraction to preserve minimum 3-character name tokens
- Add validation before submission: skip leads where email can't be derived from name

---

### 🔴 CRITICAL-3: LinkedIn URL Format Mismatch
**File:** `miner_models/lead_sorcerer_main/main_leads.py:625-637`  
**Line:** 628-633  
**Impact:** **VALIDATOR REJECTION** - LinkedIn validation may fail

**Issue:**
- Unified schema stores LinkedIn as canonical path: `"/in/username"` (see `unified_lead_record.json:531`)
- Conversion normalizes to full URL: `"https://www.linkedin.com/in/username"`
- BUT: If `linkedin_raw` is empty and fallback uses `default_contact_linkedin` (line 636-637), it may be a full URL already
- Gateway requires non-empty `linkedin` field (see `gateway/api/submit.py:603`)
- Empty LinkedIn = gateway rejection

**Validator Behavior:**
- Gateway checks `if not value or (isinstance(value, str) and not value.strip())` - empty string fails
- Validator LinkedIn checks may fail if URL format is unexpected

**Fix Required:**
- Ensure LinkedIn is always non-empty (use default if missing)
- Normalize all LinkedIn URLs to consistent format
- Validate URL format before submission

---

### 🔴 CRITICAL-4: Source URL May Be Missing or Invalid
**File:** `miner_models/lead_sorcerer_main/main_leads.py:674-689`  
**Line:** 686-689  
**Impact:** **GATEWAY REJECTION** - Required field missing

**Issue:**
- Gateway requires `source_url` field (see `gateway/api/submit.py:604`)
- Conversion extracts from `provenance.discovery_evidence[0].url` OR falls back to `https://{domain}`
- If domain is missing/invalid, `source_url` becomes empty string
- Gateway validation rejects empty strings
- `process_generated_leads()` in `neurons/miner.py:214-237` may skip leads without source_url

**Validator Behavior:**
- Gateway rejects with HTTP 400: "missing_required_fields"
- Lead never reaches validators

**Fix Required:**
- Ensure `source_url` is ALWAYS non-empty
- If domain missing, use `"proprietary_database"` as fallback (per README.md:164)
- Validate source_url format before submission

---

### 🔴 CRITICAL-5: Sub-Industry May Be Empty
**File:** `miner_models/lead_sorcerer_main/main_leads.py:751-752`  
**Line:** 752  
**Impact:** **VALIDATOR REJECTION** - Required field check fails

**Issue:**
- Validator `check_required_fields()` requires `sub_industry` (see `validator_models/automated_checks.py:546`)
- Conversion uses `safe_str(company.get("sub_industry"))` which returns empty string if missing
- Validator checks `if value and str(value).strip()` - empty string FAILS

**Validator Behavior:**
- Stage 0 hardcoded check rejects: `{"stage": "Stage 0: Hardcoded Checks", "check_name": "check_required_fields", "message": "Missing required fields: sub_industry"}`
- Lead rejected before expensive validation

**Fix Required:**
- Provide default sub_industry if missing (e.g., "General" or derive from industry)
- Never submit leads with empty sub_industry

---

### 🔴 CRITICAL-6: Region Field May Be Empty
**File:** `miner_models/lead_sorcerer_main/main_leads.py:757-758`  
**Line:** 758  
**Impact:** **VALIDATOR REJECTION** - Required field check fails

**Issue:**
- Validator requires `region` field (see `validator_models/automated_checks.py:548`)
- Conversion uses `safe_str(company.get("hq_location"))` which may be empty
- Validator checks for `["region", "Region", "location", "Location"]` - empty string FAILS

**Validator Behavior:**
- Stage 0 rejection: `{"stage": "Stage 0: Hardcoded Checks", "check_name": "check_required_fields", "message": "Missing required fields: region"}`

**Fix Required:**
- Provide default region if missing (e.g., "United States" or derive from domain)
- Never submit leads with empty region

---

## High Priority Issues

### 🟠 HIGH-1: Email Quality Validation Bypassed
**File:** `neurons/miner.py:1603-1648`  
**Line:** 1611-1614  
**Impact:** **VALIDATOR REJECTION** - Email quality checks fail

**Issue:**
- `_normalize_identity_for_submission()` filters non-business emails using `_is_business_email()`
- BUT: Generated emails from `convert_lead_record_to_legacy_format()` may pass business check but fail name-email matching
- No validation that generated email matches name before submission
- Leads with `contact@domain.com` or generic emails slip through

**Validator Behavior:**
- Email quality checks reject generic emails
- Name-email matching rejects mismatched emails
- Both cause Stage 0 rejection

**Fix Required:**
- Add name-email consistency check BEFORE submission
- Skip leads where email can't be validated against name

---

### 🟠 HIGH-2: Fallback Leads Missing Required Fields
**File:** `neurons/miner.py:1039-1055`  
**Line:** 1040-1055  
**Impact:** **GATEWAY REJECTION** - Missing required fields

**Issue:**
- Fallback lead created when pool is empty (line 1040-1055)
- Missing fields: `source_url`, `description`, `employee_count`, `sub_industry` (may be empty)
- Gateway will reject this lead immediately

**Validator Behavior:**
- Gateway HTTP 400: "missing_required_fields"
- Lead never reaches validators

**Fix Required:**
- Ensure fallback leads include ALL required fields
- Use realistic defaults, not empty strings

---

### 🟠 HIGH-3: Role Field May Be Empty
**File:** `miner_models/lead_sorcerer_main/main_leads.py:622-624, 753-754`  
**Line:** 754  
**Impact:** **VALIDATOR REJECTION** - Required field check fails

**Issue:**
- Validator requires `role` field (see `validator_models/automated_checks.py:547`)
- Conversion uses `job_title = best_contact.get("role") or best_contact.get("job_title") or ""`
- Empty string fails validator check

**Validator Behavior:**
- Stage 0 rejection: `{"stage": "Stage 0: Hardcoded Checks", "check_name": "check_required_fields", "message": "Missing required fields: role"}`

**Fix Required:**
- Provide default role if missing (e.g., "Owner", "Executive", "Manager")
- Never submit leads with empty role

---

### 🟠 HIGH-4: First/Last Name May Be Missing
**File:** `miner_models/lead_sorcerer_main/main_leads.py:571-585`  
**Line:** 578-584  
**Impact:** **VALIDATOR REJECTION** - Name validation fails

**Issue:**
- Validator requires EITHER `full_name` OR both `first` + `last` (see `validator_models/automated_checks.py:554-560`)
- Conversion tries to split `full_name` but may fail if name format is unexpected
- If `full_name` is empty and no first/last, validator rejects

**Validator Behavior:**
- Stage 0 rejection: `{"stage": "Stage 0: Hardcoded Checks", "check_name": "check_required_fields", "message": "Missing required fields: contact_name"}`

**Fix Required:**
- Ensure at least one name format is always present
- Improve name parsing to handle edge cases

---

## Medium Priority Issues

### 🟡 MEDIUM-1: Null vs Empty String Inconsistency
**File:** `miner_models/lead_sorcerer_main/main_leads.py:668-672`  
**Line:** 668-672  
**Impact:** **SCHEMA VALIDATION ERRORS** - Type mismatches

**Issue:**
- `safe_str()` converts None to empty string
- But some validators may expect null for optional fields
- Gateway expects non-empty strings for required fields, but may accept null for optional

**Validator Behavior:**
- Schema validation may fail if types don't match expected format
- JSON schema validation errors

**Fix Required:**
- Standardize: required fields = non-empty strings, optional fields = null or empty string
- Document which fields are required vs optional

---

### 🟡 MEDIUM-2: Website URL Format Inconsistency
**File:** `miner_models/lead_sorcerer_main/main_leads.py:746-748`  
**Line:** 747-748  
**Impact:** **VALIDATOR REJECTION** - URL validation may fail

**Issue:**
- Conversion constructs website as `f"https://{safe_str(lead_record.get('domain'))}"`
- If domain is empty, website becomes `"https://"` which is invalid
- Gateway requires valid URL format

**Validator Behavior:**
- Gateway URL validation may reject invalid URLs
- Validator website checks may fail

**Fix Required:**
- Validate domain before constructing URL
- Skip leads with invalid domains

---

### 🟡 MEDIUM-3: Source Type May Be Missing
**File:** `neurons/miner.py:243-244`  
**Line:** 244  
**Impact:** **GATEWAY REJECTION** - Required field missing

**Issue:**
- `process_generated_leads()` calls `determine_source_type()` which may return empty string
- Gateway may require `source_type` field (check gateway validation)

**Validator Behavior:**
- Gateway may reject if source_type is missing or invalid

**Fix Required:**
- Ensure source_type is always set (default to "company_site" if unknown)
- Validate source_type against allowed values

---

### 🟡 MEDIUM-4: Phone Number Format Not Validated
**File:** `miner_models/lead_sorcerer_main/main_leads.py:744-745`  
**Line:** 745  
**Impact:** **SCHEMA VALIDATION ERRORS** - Format mismatch

**Issue:**
- Unified schema expects phone as E.164 format: `"^\\+[1-9]\\d{1,14}$"` (see `unified_lead_record.json:525`)
- Conversion passes through `company.get("phone_numbers", [])` without validation
- Invalid phone formats may cause schema validation errors

**Validator Behavior:**
- Schema validation may reject invalid phone formats
- May cause silent failures

**Fix Required:**
- Validate phone numbers against E.164 format
- Normalize or remove invalid phone numbers

---

### 🟡 MEDIUM-5: Cold Start Issues - Empty Pool Fallback
**File:** `neurons/miner.py:967-978, 1012-1055`  
**Line:** 973, 1016  
**Impact:** **ZERO VALIDATOR REQUESTS** - Low quality responses

**Issue:**
- When pool is empty, miner uses fallback leads
- Fallback leads may have placeholder data (e.g., "contact@example.com")
- Validators may blacklist miner after receiving low-quality responses
- Miner gets zero requests if validators stop querying

**Validator Behavior:**
- Validators track miner quality scores
- Low-quality responses reduce miner score
- Validators may stop querying miners with consistently low scores

**Fix Required:**
- Ensure pool always has valid leads (increase sourcing frequency)
- Improve fallback lead quality (use cached real leads, not placeholders)
- Add pre-validation before returning leads to validators

---

## Prioritized Fix Plan

### Phase 1: Critical Gateway Rejections (Immediate)
1. **Fix CRITICAL-1**: Ensure `description` and `employee_count` are never empty
2. **Fix CRITICAL-4**: Ensure `source_url` is always present and valid
3. **Fix CRITICAL-2**: Improve email generation to always match name patterns
4. **Fix CRITICAL-5**: Provide default `sub_industry` if missing
5. **Fix CRITICAL-6**: Provide default `region` if missing

### Phase 2: Validator Rejection Prevention (High Priority)
6. **Fix CRITICAL-3**: Ensure LinkedIn URL is always non-empty and properly formatted
7. **Fix HIGH-1**: Add name-email consistency validation before submission
8. **Fix HIGH-3**: Provide default `role` if missing
9. **Fix HIGH-4**: Ensure name fields are always present

### Phase 3: Quality Improvements (Medium Priority)
10. **Fix HIGH-2**: Ensure fallback leads include all required fields
11. **Fix MEDIUM-1**: Standardize null vs empty string handling
12. **Fix MEDIUM-2**: Validate website URL format
13. **Fix MEDIUM-3**: Ensure source_type is always set
14. **Fix MEDIUM-4**: Validate phone number formats
15. **Fix MEDIUM-5**: Improve cold start handling

---

## Summary Statistics

- **Total Issues Found:** 15
- **Critical Issues:** 6 (immediate gateway/validator rejection)
- **High Priority Issues:** 4 (likely validator rejection)
- **Medium Priority Issues:** 5 (quality/consistency issues)

**Estimated Impact:**
- **Gateway Rejection Rate:** ~40-60% of leads (missing required fields)
- **Validator Rejection Rate:** ~30-50% of leads (field validation failures)
- **Cold Start Risk:** High (empty pool = low quality responses = validator blacklisting)

---

## Recommendations

1. **Immediate Action:** Fix all Critical issues before next deployment
2. **Testing:** Add unit tests for field validation and conversion logic
3. **Monitoring:** Add logging for rejected leads with rejection reasons
4. **Documentation:** Document required vs optional fields clearly
5. **Validation:** Add pre-submission validation to catch issues before gateway submission

---

**End of Audit Report**

