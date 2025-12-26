# Verification Mode Implementation Summary

## Changes Made

### 1. Added VERIFY_MODE Flag
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (line ~60)
```python
# Verification mode for debugging extraction
VERIFY_MODE = os.environ.get("LEADPOET_VERIFY_MODE", "0") == "1"
```

### 2. Expanded URL Candidates (Normal: 4 → Verify: 12)
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (~line 715)
```python
if VERIFY_MODE:
    priority_pages = [
        f"https://{domain}",  # Homepage
        f"https://{domain}/about",
        f"https://{domain}/team",
        f"https://{domain}/leadership",
        f"https://{domain}/executive-team",
        f"https://{domain}/management-team",
        f"https://{domain}/our-team",
        f"https://{domain}/people",
        f"https://{domain}/about/leadership",
        f"https://{domain}/company/leadership",
        f"https://{domain}/about-us/leadership",
        f"https://{domain}/about-us/team",
    ]
else:
    priority_pages = [
        # Normal 4 URLs
    ]
```

### 3. Adjusted URL Truncation Limit
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (~line 781)
```python
max_urls = 12 if VERIFY_MODE else 3
if len(unique_urls) > max_urls:
    self.logger.info(
        f"🌐 Truncating extraction URLs for {domain} to top {max_urls} (was {len(unique_urls)}) [verify_mode={VERIFY_MODE}]"
    )
    unique_urls = unique_urls[:max_urls]
else:
    self.logger.info(
        f"🌐 Using {len(unique_urls)} extraction URLs for {domain} [verify_mode={VERIFY_MODE}]"
    )
```

### 4. Disabled Cache in VERIFY_MODE
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (~line 2378)
```python
max_age_val = 0 if VERIFY_MODE else 259200
scrape_params = {
    ...
    "max_age": max_age_val,  # 0 in verify mode, 3 days normally
    ...
}
```

### 5. Added URL Logging in VERIFY_MODE
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (~line 2398)
```python
if VERIFY_MODE:
    self.logger.info(
        f"🔍 VERIFY_MODE: Fresh scrape (maxAge=0), {len(urls_to_extract)} URLs: {urls_to_extract}"
    )
else:
    # Normal cost optimization logs
```

### 6. Evidence Snippet Logging
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (~line 1817)
```python
if VERIFY_MODE and evidence_text:
    evidence_snippet = evidence_text[:400].replace('\n', ' ')[:400]
    self.logger.warning(
        f"⚠️ SCRAPE SUCCESS BUT NO MEMBERS: {normalized_domain} - reason={reason}, no_team_flag={no_team_content}, evidence={evidence_len}chars\n   Evidence snippet: {evidence_snippet}..."
    )
else:
    # Normal log without snippet
```

### 7. Relaxed Contact Validation
**File**: `miner_models/lead_sorcerer_main/src/crawl.py` (~line 3401)
```python
# In VERIFY_MODE, relax validation: only require name+role
if VERIFY_MODE:
    if not full_name or not role:
        continue
else:
    if not full_name or not role or full_name == "not specified" or role == "not specified":
        continue
```

## Testing

### Enable Verify Mode
```bash
export LEADPOET_VERIFY_MODE=1
pm2 restart 0
```

### Use Verification Script
```bash
./verify_crawl.sh forwardair.com
```

### Expected Log Output
```
🌐 Using 12 extraction URLs for forwardair.com [verify_mode=True]
🚀 Executing single Firecrawl scrape operation with json format... [verify_mode=True]
🔍 VERIFY_MODE: Fresh scrape (maxAge=0), 12 URLs: ['https://forwardair.com', 'https://forwardair.com/about', 'https://forwardair.com/team', 'https://forwardair.com/leadership', 'https://forwardair.com/executive-team', 'https://forwardair.com/management-team', 'https://forwardair.com/our-team', 'https://forwardair.com/people', 'https://forwardair.com/about/leadership', 'https://forwardair.com/company/leadership', 'https://forwardair.com/about-us/leadership', 'https://forwardair.com/about-us/team']
⚠️ SCRAPE SUCCESS BUT NO MEMBERS: forwardair.com - reason=no_members_extracted, no_team_flag=False, evidence=1234chars
   Evidence snippet: Forward Air is a leading provider of time-critical surface transportation and logistics solutions. We offer comprehensive services including expedited ground freight, pool distribution, and integrated logistics solutions...
👥 Contacts parsed: domain=forwardair.com, team_members_in=0, contacts_out=0
```

If team members ARE extracted:
```
✅ SCRAPE SUCCESS: forwardair.com - extracted 5 team members, evidence=4567chars
👥 Contacts parsed: domain=forwardair.com, team_members_in=5, contacts_out=5
```

## Disable After Testing
```bash
unset LEADPOET_VERIFY_MODE
pm2 restart 0
```

## Files Created
- `verify_crawl.sh` — Standalone verification test script
- `VERIFY_MODE_GUIDE.md` — User documentation
- This summary document

## Production Safety
- VERIFY_MODE defaults to OFF (requires explicit `LEADPOET_VERIFY_MODE=1`)
- No changes to normal production behavior when disabled
- All modifications are guarded by `if VERIFY_MODE:` checks
- Cache and cost optimization remain active in production
