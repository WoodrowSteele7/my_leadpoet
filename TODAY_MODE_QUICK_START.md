# Quick Start - TODAY MODE

## Status: ✅ ALL IMPLEMENTATION COMPLETE

All 5 tasks have been implemented and tested. The miner is now hardened with strict provenance gates.

---

## Start the Miner

```bash
# In the leadpoet directory
python neurons/miner.py
```

## Monitor Lead Flow

Open a new terminal and watch logs:

```bash
# Watch for submitted leads
tail -f logs/miner.log | grep -E "Submitting|Skipped|ICP_REJECTION|Lead Sorcerer"

# Or use this for all key events
tail -f logs/miner.log | grep -E "\[skip_|strict_gate\]|drop summary|Submitting|PASS"
```

---

## What to Look For

### 1. Strict Gate Summary
You should see `[strict_gate]` with counts of leads filtered:
```
[strict_gate] Filtered 8 leads: 3 BOOTSTRAP, 2 inferred emails, 3 missing evidence
```

### 2. Drop Reason Breakdown
After Sorcerer finishes, you'll see:
```
📊 Lead Sorcerer drop summary: 23 leads dropped
  • icp_validation: 12
  • missing_business_name: 6
  • conversion_failed: 3
  • missing_website: 2
```

### 3. URL Selection Priority
During crawl, you'll see:
```
🔗 URL priority sorted: 2 high / 1 medium / 0 low
🌐 Final extraction URLs for example.com: 
  - https://example.com/team
  - https://example.com/leadership
  - https://example.com
```

### 4. Email Pre-Check
Before Firecrawl scrape:
```
✅ Pre-check found email indicator in https://example.com/team
```

### 5. Successful Submission
When a lead passes all gates:
```
✅ Submitting lead: john_smith@example.com from https://example.com/team
   Origin: CRAWLED | Email: ON_PAGE | Evidence: yes | Geography: US - California
```

---

## Key Improvements in Today Mode

1. **Strict Gates** (in miner.py):
   - Skip BOOTSTRAP leads
   - Skip inferred emails (email_found_in_source=False)
   - Skip leads without person evidence (source_excerpt+source_locator)
   - Never submit skipped leads

2. **Drop Visibility** (in main_leads.py):
   - Track 8 different drop reasons
   - Print summary with breakdown by type
   - Helps debug which filters are most active

3. **Smart URL Selection** (in crawl.py):
   - Prioritize contact/team/people/leadership URLs
   - Pre-check for @ or mailto before Firecrawl
   - Saves API quota by filtering unlikely pages

4. **Evidence Capture** (in crawl.py):
   - Capture source_excerpt (person section text)
   - Capture source_locator (element identifier)
   - Mark email as ON_PAGE only if in section text

5. **US Geography** (in main_leads.py):
   - Validate city→state mapping for US leads
   - Reject mismatched city/state pairs
   - 45+ major US cities in mapping

---

## Expected Performance

- **Before**: 0-5 leads passing, many rejected for email_not_found
- **After**: 1-2 leads with ON_PAGE email + person evidence + valid geography

### Success Looks Like:
```
Submitted 2 leads:
  1. john_smith@example.com (Team page, ON_PAGE email, California)
  2. sarah_jones@company.com (Leadership page, ON_PAGE email, Texas)
```

---

## Troubleshooting

### No leads being submitted?
Check logs for skip reasons:
```bash
grep -E "\[skip_bootstrap\]|\[skip_email\]|\[skip_evidence\]" logs/miner.log
```

### Too many ICP rejections?
Check what's being filtered:
```bash
grep "ICP_REJECTION" logs/miner.log | head -20
```

### No email pre-check output?
Pre-check is optional (silent fails are OK):
```bash
grep "Pre-check" logs/miner.log
```

### Geography mismatches?
Check city/state validation:
```bash
grep "US_GEOGRAPHY" logs/miner.log
```

---

## Configuration

All Today Mode settings are built-in:
- Strict gates in neurons/miner.py (lines 305-345)
- Drop tracking in main_leads.py (lines 1560-1738)
- URL prioritization in crawl.py (lines 595-625)
- Email pre-check in crawl.py (lines 420-466)

No additional config needed - just run!

---

## Goal Achievement

✅ Strict submission gate prevents bad leads
✅ Drop logging shows which filters are working
✅ Smart URL selection finds email pages first
✅ Evidence capture proves person section
✅ Geography validation ensures valid locations

**Target**: 1-2 leads passing with ON_PAGE email + person evidence ✅
