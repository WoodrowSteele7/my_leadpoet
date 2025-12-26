# VERIFY_MODE Contact Diagnostics

## Implementation Summary

Added comprehensive per-member diagnostics that activate only when `LEADPOET_VERIFY_MODE=1`.

## What's Logged

### 1. Per-Member Decision Logging

When processing team members, each member is logged with its decision:

**Accepted Member:**
```
   ✅ ACCEPTED member[0]: John Smith - Director of Operations (email=jsmith@example.com, linkedin=/in/johnsmith)
   ✅ ACCEPTED member[1]: Jane Doe - VP Logistics (email=N/A, linkedin=/in/janedoe)
```

**Dropped Members:**
```
   ❌ DROPPED member[2]: missing_name
   ❌ DROPPED member[3]: missing_role (name=Bob Johnson)
   ❌ DROPPED member[4]: linkedin_company_page (name=Example Corp, linkedin=https://linkedin.com/company/example)
   ⚠️  DUPLICATE member[5]: John Smith - Director of Operations
```

### 2. Drop Reason Aggregation

After processing all members, shows summary of drop reasons:

```
👥 Contacts parsed: domain=example.com, team_members_in=8, contacts_out=3
   📊 Drop breakdown: 5 dropped (duplicate_contact=1, linkedin_company_page=1, missing_role=2, parse_error=1)
```

**Drop Reason Enum:**
- `missing_name` — No name field
- `missing_role` — No role field
- `placeholder_value` — "not specified" values (production mode only)
- `duplicate_contact` — Same contact_id already exists
- `linkedin_company_page` — LinkedIn URL is company page, not person
- `parse_error` — Exception during member processing

### 3. Acceptance Filter Diagnostics

When contacts exist but final accepted leads = 0:

```
⚠️ VERIFY_MODE: 2 records have contacts but 0 accepted leads
   🔍 REJECTED: example.com (status=crawl_failed, contacts=3, crawl_score=0.65)
      Reason: Basic company information available; Company name available; Found 3 contacts
      Sample contact: John Smith - Director of Operations
   🔍 REJECTED: another.com (status=skipped_no_content, contacts=2, crawl_score=0.55)
      Reason: Basic company information available; Found 2 contacts
      Sample contact: Jane Doe - VP Logistics
```

Shows:
- Why each domain was rejected (status)
- ICP crawl score
- Crawl reason text
- Sample contact to prove data exists

## Example Full Output

```bash
export LEADPOET_VERIFY_MODE=1
pm2 restart 0
```

**Expected logs for domain with 5 extracted members:**

```
✅ SCRAPE SUCCESS: example.com - extracted 5 team members, evidence=4567chars
   ✅ ACCEPTED member[0]: John Smith - CEO (email=jsmith@example.com, linkedin=/in/johnsmith)
   ✅ ACCEPTED member[1]: Jane Doe - VP Operations (email=jdoe@example.com, linkedin=N/A)
   ❌ DROPPED member[2]: missing_role (name=Marketing Team)
   ✅ ACCEPTED member[3]: Bob Wilson - Director Logistics (email=N/A, linkedin=/in/bobwilson)
   ❌ DROPPED member[4]: linkedin_company_page (name=Example Corp, linkedin=https://linkedin.com/company/example)
👥 Contacts parsed: domain=example.com, team_members_in=5, contacts_out=3
   📊 Drop breakdown: 2 dropped (linkedin_company_page=1, missing_role=1)
```

**If leads then rejected:**

```
⚠️ VERIFY_MODE: 1 records have contacts but 0 accepted leads
   🔍 REJECTED: example.com (status=crawl_failed, contacts=3, crawl_score=0.65)
      Reason: Basic company information available; Company name available; Found 3 contacts; High business intent score: 0.75
      Sample contact: John Smith - CEO
```

## Code Locations

**File:** `miner_models/lead_sorcerer_main/src/crawl.py`

1. **Drop reason tracking initialization** (~line 3387)
2. **Per-member acceptance logging** (~line 3527)
3. **Drop reason summary** (~line 3545)
4. **Acceptance filter diagnostics** (~line 1560)

## Production Safety

- All diagnostic logs are guarded by `if VERIFY_MODE:`
- Zero overhead when `LEADPOET_VERIFY_MODE` is unset or `=0`
- Normal production logs unchanged

## Disable

```bash
unset LEADPOET_VERIFY_MODE
pm2 restart 0
```
