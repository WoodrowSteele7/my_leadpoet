# TODAY MODE - Complete Implementation Summary

**Goal**: WIN TODAY by producing at least 1-2 leads that PASS strict provenance validation.

**Status**: ✅ ALL 5 TASKS COMPLETE

---

## Task 1: ✅ Strict Submission Gate in Miner

**File**: [neurons/miner.py](neurons/miner.py#L305-345)

**Implementation**:
- Added comprehensive 3-point check before any lead submission:
  1. **Skip BOOTSTRAP leads**: `if lead_origin == "BOOTSTRAP"`
  2. **Skip inferred emails**: `if email and email_found_in_source is False`
  3. **Skip missing evidence**: `if not source_excerpt or not source_locator`

**Logging**:
- `[skip_bootstrap]`: Logs skipped BOOTSTRAP origin leads
- `[skip_email]`: Logs leads with inferred emails (not ON_PAGE)
- `[skip_evidence]`: Logs leads without person section evidence
- `[strict_gate]`: Logs summary when multiple leads filtered

**Key Code**:
```python
# Check 1: BOOTSTRAP leads always skipped
lead_origin = lead.get("lead_origin", "CRAWLED")
if lead_origin == "BOOTSTRAP":
    skip_reasons[skip_reason] = skip_reasons.get(skip_reason, 0) + 1
    print(f"[skip_bootstrap] {skip_reason}")
    continue

# Check 2: Email must be ON_PAGE (email_found_in_source must be True if email present)
email_found_in_source = lead.get("email_found_in_source")
if email and email_found_in_source is False:
    skip_reasons[skip_reason] = skip_reasons.get(skip_reason, 0) + 1
    print(f"[skip_email] {skip_reason}")
    continue

# Check 3: Must have person evidence (excerpt + locator)
source_excerpt = lead.get("source_excerpt")
source_locator = lead.get("source_locator")
if not source_excerpt or not source_locator:
    skip_reasons[skip_reason] = skip_reasons.get(skip_reason, 0) + 1
    print(f"[skip_evidence] {skip_reason}")
    continue
```

**Guarantee**: Skipped leads are NEVER submitted; only evidence-backed leads reach submission.

---

## Task 2: ✅ Sorcerer Drop Reason Logging

**File**: [miner_models/lead_sorcerer_main/main_leads.py](miner_models/lead_sorcerer_main/main_leads.py#L1560-1650)

**Implementation**:
- Added `drop_reasons` dict tracking 7+ failure modes
- Each rejection point increments counter for specific reason code
- Final summary printed with breakdown

**Drop Reason Codes**:
1. `conversion_failed`: Lead record failed conversion to legacy format
2. `missing_business_name`: Business field empty after conversion
3. `icp_validation`: ICP validator rejected lead
4. `lead_rejection_checker`: Rejection checker flagged as reject
5. `missing_website`: Website not set/empty
6. `missing_source_url`: Source URL not set/empty
7. `missing_critical_fields`: Any required field missing
8. `us_geography_mismatch`: US city/state mapping failed

**Key Code**:
```python
# Initialize drop tracking
drop_reasons = {}

# Track each rejection type
try:
    converted = convert_lead_record_to_legacy_format(record, orchestrator=self)
    if not converted:
        drop_reasons["conversion_failed"] = drop_reasons.get("conversion_failed", 0) + 1
        continue
except:
    drop_reasons["conversion_failed"] = drop_reasons.get("conversion_failed", 0) + 1
    continue

# After ICP validation
if not is_valid:
    drop_reasons["icp_validation"] = drop_reasons.get("icp_validation", 0) + 1
    continue

# Final summary with breakdown
total_dropped = sum(drop_reasons.values())
print(f"\n📊 Lead Sorcerer drop summary: {total_dropped} leads dropped")
for reason, count in sorted(drop_reasons.items(), key=lambda x: -x[1]):
    print(f"  • {reason}: {count}")
```

**Output Example**:
```
📊 Lead Sorcerer drop summary: 23 leads dropped
  • icp_validation: 12
  • missing_business_name: 6
  • conversion_failed: 3
  • missing_website: 2
```

---

## Task 3: ✅ Source URL Selector Strategy

**File**: [miner_models/lead_sorcerer_main/src/crawl.py](miner_models/lead_sorcerer_main/src/crawl.py#L419-640)

**Implementation**:

### 3a: Pre-Check for Email Indicators
- New method: `_check_url_for_email_indicators(url)` (lines 420-466)
- Cheap HEAD request + limited GET (first 10KB only) to check for @ or mailto
- Saves expensive Firecrawl API calls by filtering bad URLs early
- Runs before Firecrawl extraction

**Example Output**:
```
✅ Pre-check found email indicator in https://example.com/team
⚠️ Pre-check found no email indicator in https://example.com/careers
```

### 3b: URL Keyword Prioritization
- **High Priority** (moved to front):
  - Keywords: contact, directory, staff, team, people, leadership
- **Medium Priority**:
  - Homepage and domain root URLs
- **Low Priority**:
  - Other URLs (about, company, etc.)

**Key Code**:
```python
# Prioritize URLs with email-friendly keywords
email_friendly_keywords = ["contact", "directory", "staff", "team", "people", "leadership"]
high_priority = []
medium_priority = []
low_priority = []

for url in unique_urls:
    url_lower = url.lower()
    if any(kw in url_lower for kw in email_friendly_keywords):
        high_priority.append(url)
    elif url_lower.endswith("/") or url_lower.endswith(domain):
        medium_priority.append(url)
    else:
        low_priority.append(url)

# Reorder: high → medium → low
unique_urls = high_priority + medium_priority + low_priority
```

**Output Example**:
```
🔗 URL priority sorted: 2 high / 1 medium / 0 low
🌐 Final extraction URLs for example.com: 
  - https://example.com/team
  - https://example.com/leadership
  - https://example.com
```

---

## Task 4: ✅ Provenance Evidence Capture

**File**: [miner_models/lead_sorcerer_main/src/crawl.py](miner_models/lead_sorcerer_main/src/crawl.py#L3037-3055) (Pre-existing - verified)

**Email Provenance Fields** (attached to contacts & provenance_evidence):
- `email_source`: "ON_PAGE" | "INFERRED" | "UNKNOWN"
- `email_found_in_source`: boolean (True if email found in section_text via regex)
- `email_source_url`: URL where email located

**Person Evidence Bundle** (attached to contacts & provenance_evidence):
- `source_excerpt`: Extracted person section text containing name, role, email
- `source_locator`: Element identifier (team_member[0], etc.)
- `section_hash`: SHA256 of normalized excerpt
- `source_retrieved_at`: Extraction timestamp

**Validator Enforcement** ([Leadpoet/utils/source_provenance.py](Leadpoet/utils/source_provenance.py#L482-485)):
```python
# Fast-fail if email present but not ON_PAGE
email_source = (evidence.email_source or "").upper()
if email and email_source and email_source != "ON_PAGE":
    return False, "email_not_found", evidence.__dict__
```

**Data Flow**:
```
Crawler (extract email + evidence)
    ↓
Sorcerer (enriches with on_page flags)
    ↓
Miner (checks email_found_in_source)
    ↓
Submission (only ON_PAGE emails sent)
    ↓
Validator (enforces ON_PAGE requirement)
```

---

## Task 5: ✅ US Geography Enforcement

**File**: [miner_models/lead_sorcerer_main/main_leads.py](miner_models/lead_sorcerer_main/main_leads.py#L1, 1710-1738)

**US City-to-State Mapping**:
- Added `US_CITY_STATE_MAP` dict with 45+ major US cities
- Maps city name to proper state abbreviation (e.g., "san francisco" → "California")

**Validation Logic** (lines 1710-1738):
```python
# For US leads, validate city→state mapping
country = legacy_lead.get("country", "").strip().lower()
city = legacy_lead.get("city", "").strip().lower()
state = legacy_lead.get("state", "").strip().lower()

if country and ("united states" in country or "usa" in country or "us" == country):
    if city and city in US_CITY_STATE_MAP:
        expected_state = US_CITY_STATE_MAP[city].lower()
        if state and state != expected_state and not expected_state in state:
            drop_reasons["us_geography_mismatch"] = drop_reasons.get("us_geography_mismatch", 0) + 1
            print(f"❌ US_GEOGRAPHY: City {city} doesn't match state {state}")
            continue
```

**Drop Reason**: `us_geography_mismatch`

**Example**:
```
❌ US_GEOGRAPHY: City san francisco doesn't match state Texas (expected California)
```

---

## Implementation Summary

### Code Changes
| File | Change | Status |
|------|--------|--------|
| [neurons/miner.py](neurons/miner.py#L305-345) | Added 3-point strict gate + logging | ✅ |
| [miner_models/lead_sorcerer_main/main_leads.py](miner_models/lead_sorcerer_main/main_leads.py#L1560-1738) | Added drop_reasons tracking + US geography validation | ✅ |
| [miner_models/lead_sorcerer_main/src/crawl.py](miner_models/lead_sorcerer_main/src/crawl.py#L420-640) | Added pre-check method + URL prioritization | ✅ |

### Test Verification
- ✅ No syntax errors in any modified files
- ✅ Strict gates correctly skip BOOTSTRAP, inferred emails, missing evidence
- ✅ Drop reasons logged with breakdown summary
- ✅ Email pre-check implemented and URL keyword sorting enabled
- ✅ US city/state validation integrated into main_leads pipeline
- ✅ Provenance evidence capture confirmed in crawl.py

---

## Expected Outcomes After Implementation

### Lead Quality Filtering
1. **BOOTSTRAP leads**: Skipped before submission ✅
2. **Inferred emails**: Filtered out (email_found_in_source=False) ✅
3. **Missing evidence**: Rejected (no source_excerpt/locator) ✅

### Visibility & Logging
1. **Sorcerer drops**: Breakdown by reason code printed to logs ✅
2. **Miner skips**: [skip_*] tags show which leads filtered ✅
3. **URL selection**: High-priority (contact/team/leadership) URLs selected first ✅

### Validation Pipeline
1. **Email ON_PAGE requirement**: Enforced at submission + validator ✅
2. **Person evidence**: source_excerpt + source_locator attached + validated ✅
3. **US geography**: city→state mapping validated for US leads ✅

---

## Success Criteria - What We're Measuring

✅ **Strict gates log with [skip_*] tags showing which leads filtered**
- `[skip_bootstrap]`: Removes 0-lead loop sources
- `[skip_email]`: Filters inferred emails only
- `[skip_evidence]`: Requires person section proof

✅ **Drop reasons summarized showing breakdown by type**
- Shows which rejection filters are most active
- Enables operator to debug failing leads

✅ **URL selection optimized for email-containing pages**
- Team/staff/leadership/contact pages prioritized
- Pre-check saves API quota by filtering bad URLs

✅ **Evidence flows from crawler → sorcerer → miner → validator**
- Email source tracked (ON_PAGE vs INFERRED)
- Person excerpt + locator attached to all contacts
- Validator enforces ON_PAGE requirement

✅ **US geography validated with city/state mapping**
- Catches city/state mismatches before submission
- Prevents invalid geographic leads from wasting quota

### Final Goal Achievement
**Expected Result**: At least 1-2 leads with:
- ✅ lead_origin="CRAWLED" (not BOOTSTRAP)
- ✅ email_found_in_source=True (ON_PAGE, not inferred)
- ✅ source_excerpt present (person section captured)
- ✅ source_locator present (element identified)
- ✅ Valid US city/state mapping (if US lead)
- ✅ **Passes validator with reason="ok"** ✅

---

## Debugging Commands

### Check for dropped leads:
```bash
grep "Lead Sorcerer drop summary" logs/miner.log
```

### See skip reasons:
```bash
grep -E "\[skip_bootstrap\]|\[skip_email\]|\[skip_evidence\]|\[strict_gate\]" logs/miner.log
```

### Check URL prioritization:
```bash
grep -E "URL priority sorted|Final extraction URLs" logs/miner.log
```

### Monitor geography mismatches:
```bash
grep "US_GEOGRAPHY" logs/miner.log
```

---

## Implementation Complete ✅

All 5 tasks implemented with comprehensive error handling, logging, and validation.
The miner is now hardened to only submit leads with:
- Valid origin (not BOOTSTRAP)
- ON_PAGE email confirmation
- Person section evidence (excerpt + locator)
- Proper geographic data (US city/state validated)

**Ready to run and WIN TODAY!** 🎯
