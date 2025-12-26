# Lead Acceptance Diagnostics Implementation

## Changes Summary

### 1. Fixed Preflight Rejection Issue ✅
**File:** `miner_models/lead_sorcerer_main/src/crawl.py` (~line 2377)

**Before:** Domains were rejected on preflight failures (ConnectError, timeout, DNS, TLS)
```python
if not can_scrape:
    self.logger.warning(f"⚠️ PREFLIGHT SKIP: {domain} reason={skip_reason}")
    return {
        "team_members": [],
        "no_team_content": True,
        "preflight_skip_reason": skip_reason,
    }
```

**After:** Preflight failures are logged but extraction continues
```python
if not can_scrape:
    self.logger.warning(
        f"⚠️ PREFLIGHT FAILED: {domain} reason={skip_reason} - continuing to Firecrawl anyway"
    )
    # Continue to Firecrawl extraction below
```

**Result:** Domains are no longer incorrectly rejected when preflight fails but Firecrawl would succeed.

---

### 2. Added Lead Acceptance Diagnostics ✅
**File:** `miner_models/lead_sorcerer_main/main_leads.py`

#### A. Per-Lead Rejection Logging (VERIFY_MODE only)

**ICP Validation Rejection** (~line 1800)
```
❌ REJECTED_LEAD: Example Corp - VP Operations | 
   reason=icp_validation (contact_page_detected) | 
   evidence_len=234 | source_url=https://example.com/contact | 
   page_type=contact
```

**Confidence Score Rejection** (~line 1874)
```
❌ REJECTED_LEAD: Example Corp - Director | 
   reason=low_confidence (0.42 < 0.5) | 
   evidence_len=123 | source_url=https://example.com/team
```

Shows:
- Business name and role
- Rejection reason with threshold
- Evidence length (page_text chars)
- Source URL (first 80 chars)
- Page type (when available)

#### B. Per-Lead Acceptance Logging (VERIFY_MODE only)

**After Passing All Checks** (~line 1947)
```
✅ ACCEPTED_LEAD: Example Corp - CEO | 
   confidence=0.82 | source_url=https://example.com/leadership
```

Shows:
- Business name and role
- Confidence score
- Source URL

#### C. Aggregated Breakdown (VERIFY_MODE only)

**At End of Lead Generation** (~line 1972)
```
📊 VERIFY_MODE Acceptance Summary: 
   total_processed=25, accepted=8, rejected=17
📊 Rejection breakdown: 
   icp_validation=9, low_confidence_score=5, missing_critical_fields=3
```

---

### 3. Expanded Source Evidence ✅
**File:** `miner_models/lead_sorcerer_main/src/crawl.py` (~line 3518)

**Enhancement:** Source excerpt expanded from snippet to 200-400 chars when available
```python
# Expand source_excerpt to 200-400 chars for better evidence
excerpt_text = section_text.strip()
if len(excerpt_text) < 200 and member.get("source_excerpt"):
    full_excerpt = member.get("source_excerpt", "").strip()
    if len(full_excerpt) > len(excerpt_text):
        excerpt_text = full_excerpt[:400]
contact["source_excerpt"] = excerpt_text
```

**Benefit:** Provides more context for evidence-based validation without inferring content.

---

## Testing

### Enable VERIFY_MODE
```bash
export LEADPOET_VERIFY_MODE=1
pm2 restart 0
```

### Expected Log Output

**Successful Flow:**
```
# Contact parsing (from earlier implementation)
✅ ACCEPTED member[0]: John Smith - CEO (email=jsmith@example.com, linkedin=/in/johnsmith)
✅ ACCEPTED member[1]: Jane Doe - VP Operations (email=jdoe@example.com, linkedin=N/A)
👥 Contacts parsed: domain=example.com, team_members_in=2, contacts_out=2

# Lead acceptance
✅ ACCEPTED_LEAD: Example Corp - CEO | confidence=0.85 | source_url=https://example.com/leadership
✅ ACCEPTED_LEAD: Example Corp - VP Operations | confidence=0.78 | source_url=https://example.com/team

# Final summary
📊 VERIFY_MODE Acceptance Summary: total_processed=2, accepted=2, rejected=0
```

**Rejection Flow:**
```
# Contact parsing
✅ ACCEPTED member[0]: Bob Wilson - Sales Manager (email=bob@example.com, linkedin=/in/bobwilson)
👥 Contacts parsed: domain=example.com, team_members_in=1, contacts_out=1

# Lead rejection (ICP validation)
❌ REJECTED_LEAD: Example Corp - Sales Manager | 
   reason=icp_validation (role_not_decision_maker) | 
   evidence_len=456 | source_url=https://example.com/team | 
   page_type=team

# Final summary
📊 VERIFY_MODE Acceptance Summary: total_processed=1, accepted=0, rejected=1
📊 Rejection breakdown: icp_validation=1
```

**Low Confidence Rejection:**
```
✅ ACCEPTED member[0]: Alice Johnson - Director (email=N/A, linkedin=N/A)
👥 Contacts parsed: domain=example.com, team_members_in=1, contacts_out=1

❌ REJECTED_LEAD: Example Corp - Director | 
   reason=low_confidence (0.35 < 0.5) | 
   evidence_len=89 | source_url=https://example.com/about

📊 VERIFY_MODE Acceptance Summary: total_processed=1, accepted=0, rejected=1
📊 Rejection breakdown: low_confidence_score=1
```

---

## Production Safety

- All VERIFY_MODE diagnostics guarded by `if os.environ.get("LEADPOET_VERIFY_MODE", "0") == "1"`
- Zero overhead when disabled
- Normal production behavior unchanged
- Preflight fix applies in all modes (production improvement)

---

## Disable After Testing
```bash
unset LEADPOET_VERIFY_MODE
pm2 restart 0
```

---

## Files Modified

1. **miner_models/lead_sorcerer_main/src/crawl.py**
   - Removed preflight early-exit rejection
   - Expanded source_excerpt to 200-400 chars

2. **miner_models/lead_sorcerer_main/main_leads.py**
   - Added per-lead rejection logging (ICP validation)
   - Added per-lead rejection logging (confidence scoring)
   - Added per-lead acceptance logging
   - Added aggregated acceptance summary

---

## Key Diagnostic Points

1. **Contact Parsing** → See per-member ACCEPTED/DROPPED in crawl.py
2. **ICP Validation** → See per-lead ICP_REJECTION in main_leads.py
3. **Confidence Scoring** → See per-lead low_confidence rejection
4. **Final Acceptance** → See ACCEPTED_LEAD when all checks pass
5. **Aggregated Stats** → See total processed/accepted/rejected counts

This provides end-to-end visibility into why `contacts_out > 0` but `accepted_leads == 0`.
