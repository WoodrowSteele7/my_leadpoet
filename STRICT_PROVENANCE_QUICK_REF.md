# Strict Provenance Bootstrap Fix - Quick Reference

## TL;DR
Fixed miner stuck in BOOTSTRAP loop. Now `get_leads()` respects `strict_provenance_enabled=True` and returns `[]` instead of BOOTSTRAP fallback.

---

## What Changed

| Component | Before | After |
|-----------|--------|-------|
| **get_leads() signature** | `get_leads(num, industry, region)` | `get_leads(num, industry, region, strict_provenance_enabled=False)` |
| **Env vars missing** | Always returns BOOTSTRAP | strict=True: returns `[]` / strict=False: returns BOOTSTRAP |
| **Sorcerer unavailable** | Always returns BOOTSTRAP | strict=True: returns `[]` / strict=False: returns BOOTSTRAP |
| **Orchestrator returns 0** | Always returns BOOTSTRAP | strict=True: returns `[]` / strict=False: returns BOOTSTRAP |
| **BOOTSTRAP in results** | All passed through | strict=True: filtered out / strict=False: passed through |
| **Origin logging** | None | `[lead_origin_count] BOOTSTRAP=X CRAWLED=Y ENRICHED=Z` |
| **Drop reasons** | None | Histogram with percentages for each rejection type |

---

## Key Log Patterns

### Strict Mode Active
```
[get_leads_start] strict_provenance=True
```

### No Real Leads Available (Strict Mode)
```
[no_real_leads] strict_provenance=True, lead_sorcerer_unavailable, returning []
[no_real_leads] strict_provenance=True, env_vars_missing=['GSE_API_KEY'], returning []
[no_real_leads] strict_provenance=True, orchestrator_returned_zero_leads, returning []
```

### Origin Counts
```
📊 [lead_origin_count] BOOTSTRAP=0 CRAWLED=3 ENRICHED=0
```

### Drop Histogram
```
📊 Lead Sorcerer drop histogram (5 leads dropped):
  • strict_skip_bootstrap: 3 (60.0%)
  • icp_validation: 1 (20.0%)
  • low_confidence_score: 1 (20.0%)
```

### Individual Drop Reasons (Debug Level)
```
[drop_reason] strict_skip_bootstrap: Example Co
[drop_reason] icp_validation: Not logistics industry
[drop_reason] us_geography_mismatch: Seattle != Texas
[drop_reason] low_confidence_score: 0.42
[drop_reason] missing_business_name: CRAWLED
[drop_reason] missing_critical_fields: ['email', 'role']
```

---

## Quick Commands

### Check Strict Mode Status
```bash
pm2 logs 0 | grep "get_leads_start" | tail -1
# Expected: [get_leads_start] strict_provenance=True
```

### Check Origin Counts
```bash
pm2 logs 0 | grep "lead_origin_count" | tail -5
# Expected: BOOTSTRAP=0 or low, CRAWLED > 0
```

### Check Drop Histogram
```bash
pm2 logs 0 | grep -A 10 "drop histogram" | tail -15
# Shows why leads were rejected
```

### Check for BOOTSTRAP Leads Being Returned
```bash
pm2 logs 0 | grep "BOOTSTRAP FALLBACK" | tail -5
# Should be EMPTY in strict mode (or show 0 leads)
```

### Check for No Real Leads Warnings
```bash
pm2 logs 0 | grep "no_real_leads" | tail -5
# Shows when strict mode prevented bootstrap fallback
```

---

## Files Modified

1. **miner_models/lead_sorcerer_main/main_leads.py**
   - Added `strict_provenance_enabled` parameter
   - Added 3 strict mode checks before bootstrap fallback
   - Added origin tracking and logging
   - Added drop reason tracking and histogram
   - Added BOOTSTRAP filtering in validation loop

2. **neurons/miner.py**
   - Updated get_leads() call: `strict_provenance_enabled=True`

3. **tests/test_strict_provenance_bootstrap.py** (NEW)
   - 9 unit tests covering strict/non-strict scenarios
   - Tests all bootstrap fallback points
   - Tests origin tracking and drop reasons

---

## Testing

### Run Unit Tests
```bash
cd /root/leadpoet
python3 -m pytest tests/test_strict_provenance_bootstrap.py -v
```

### Expected Results
```
✅ test_strict_mode_never_returns_bootstrap_when_sorcerer_unavailable PASSED
✅ test_non_strict_mode_returns_bootstrap_when_sorcerer_unavailable PASSED
✅ test_strict_mode_returns_empty_when_env_vars_missing PASSED
✅ test_non_strict_mode_returns_bootstrap_when_env_vars_missing PASSED
✅ test_strict_mode_returns_empty_when_orchestrator_returns_zero PASSED
✅ test_non_strict_mode_returns_bootstrap_when_orchestrator_returns_zero PASSED
✅ test_strict_mode_filters_out_bootstrap_leads_in_results PASSED
✅ test_bootstrap_seed_leads_structure PASSED
✅ test_drop_reasons_logged_correctly PASSED
```

---

## Troubleshooting

### Problem: Still seeing BOOTSTRAP leads returned
**Check**:
```bash
pm2 logs 0 | grep "get_leads_start"
```
**Expected**: `[get_leads_start] strict_provenance=True`  
**If not**: Check that miner.py was updated to pass `strict_provenance_enabled=True`

### Problem: Miner not submitting any leads
**Check**:
```bash
pm2 logs 0 | grep "lead_origin_count"
```
**Expected**: `CRAWLED > 0` or `ENRICHED > 0`  
**If all 0**: Check drop histogram to see why leads are being rejected

### Problem: All leads dropped
**Check**:
```bash
pm2 logs 0 | grep -A 10 "drop histogram"
```
**Action**: Look at the top rejection reason and fix the underlying issue:
- `strict_skip_bootstrap` → Orchestrator returning BOOTSTRAP instead of CRAWLED
- `icp_validation` → ICP config too strict or leads don't match
- `missing_critical_fields` → Leads missing required data
- `low_confidence_score` → Leads lack strong evidence

### Problem: No origin counts in logs
**Check**: 
```bash
pm2 logs 0 | grep "Lead Sorcerer produced"
```
**If present**: Origin counts should appear just above this line  
**If not**: Check that main_leads.py was updated correctly

---

## Rollback

If issues arise:
```bash
git checkout HEAD -- miner_models/lead_sorcerer_main/main_leads.py neurons/miner.py
pm2 restart 0
```

---

## Success Indicators

✅ No more infinite BOOTSTRAP loop  
✅ `[no_real_leads]` logs show why bootstrap was prevented  
✅ Origin counts show BOOTSTRAP=0 in strict mode  
✅ Drop histogram shows specific rejection reasons  
✅ Real CRAWLED leads flow through to submission  
✅ Unit tests all pass  

---

## Contact

For issues or questions:
- Check full documentation: [STRICT_PROVENANCE_BOOTSTRAP_FIX.md](STRICT_PROVENANCE_BOOTSTRAP_FIX.md)
- Review test cases: [tests/test_strict_provenance_bootstrap.py](tests/test_strict_provenance_bootstrap.py)
