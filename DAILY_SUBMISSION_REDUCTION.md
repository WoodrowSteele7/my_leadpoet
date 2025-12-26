# Daily Submission Reduction - Critical for Validator Trust

## ✅ STEP 5 COMPLETE: Daily Submissions Reduced

**Problem**: Validators penalize volume without trust. High submission volumes (50+ leads/day) reduce validator trust and score.

**Solution**: Reduced caps in `icp_config.json` and ensured strict filtering to target 5-15 leads/day.

## Changes Made

### 1. Updated Caps in `icp_config.json`

**File**: `miner_models/lead_sorcerer_main/icp_config.json`
**Location**: Lines 85-90

#### Before:
```json
"caps": {
    "run_usd_max": 0.50,
    "max_domains_per_run": 5,
    "max_crawl_per_run": 5,
    "max_enrich_per_run": 5
}
```

#### After:
```json
"caps": {
    "run_usd_max": 0.25,
    "max_domains_per_run": 3,
    "max_crawl_per_run": 3,
    "max_enrich_per_run": 3
}
```

### 2. Verified Strict Filtering

**File**: `miner_models/lead_sorcerer_main/icp_config.json`
**Location**: Line 64

```json
"filtering_strict": true
```

✅ Already set correctly - no changes needed.

### 3. Daily Submission Cap

**File**: `neurons/miner.py`
**Location**: Line 696

```python
max_daily = int(os.environ.get("LEADPOET_MAX_DAILY_SUBMISSIONS", "15"))
```

✅ Already set to 15 (within 5-15 target range).

## Impact Analysis

### Cost Reduction
- **run_usd_max**: 0.50 → 0.25 USD (-50%)
- Reduces API costs per run

### Volume Reduction
- **max_domains_per_run**: 5 → 3 (-40%)
- **max_crawl_per_run**: 5 → 3 (-40%)
- **max_enrich_per_run**: 5 → 3 (-40%)

### Expected Daily Submissions
- **Target**: 5-15 leads/day
- **Previous**: Could reach 50+ leads/day
- **Current**: Capped at 15/day (via `LEADPOET_MAX_DAILY_SUBMISSIONS`)

## Rationale

1. **Validator Trust**: Lower volume with higher quality builds trust
2. **Score Protection**: Prevents penalties from high-volume, low-quality submissions
3. **Cost Efficiency**: Reduces API costs while maintaining quality
4. **Focus**: Forces focus on best leads only

## Configuration Summary

| Setting | Value | Target | Status |
|---------|-------|--------|--------|
| `run_usd_max` | 0.25 | 0.25 | ✅ |
| `max_domains_per_run` | 3 | 3 | ✅ |
| `max_crawl_per_run` | 3 | 3 | ✅ |
| `max_enrich_per_run` | 3 | 3 | ✅ |
| `filtering_strict` | true | true | ✅ |
| Daily submission cap | 15 | 5-15 | ✅ |

## Goal Achievement

🎯 **Goal**: 5-15 leads/day (not 50+)

✅ **Achieved**:
- Caps reduced by 40-50%
- Daily submission cap: 15 leads/day
- Strict filtering enabled
- Quality over quantity focus

## Notes

- The daily submission cap (15) is enforced in `neurons/miner.py`
- Caps in `icp_config.json` control per-run limits
- Combined, these ensure 5-15 leads/day target
- Validators reward quality over quantity

