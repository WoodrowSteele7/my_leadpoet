# Top-5 Miner Refactoring Summary

## Overview

This document summarizes the refactoring changes made to optimize the miner for top-5 Leadpoet performance. All changes prioritize **quality over quantity** and **enterprise-only leads**.

## Key Changes

### 1. Enterprise-Only Filtering (500+ employees)

**Location**: `sourcing_loop()` → Early filtering after source provenance validation

**Change**: Added enterprise filter that checks:
- Employee count >= 500 (most reliable indicator)
- Enterprise keywords in company name ("enterprise", "corporation", "corp", "inc.", "fortune", "global", "multinational")
- Enterprise indicators in description ("fortune 500", "public company", "nyse", "nasdaq")

**Rationale**: 
- Top validators prioritize enterprise leads (higher value, better conversion rates)
- SMB leads are filtered out early to avoid wasting computation
- Enterprise threshold of 500+ employees aligns with industry standards

**Impact**: Reduces lead volume but increases average quality score

### 2. Enterprise-Only Industries

**Location**: `sourcing_loop()` → Industry selection

**Change**: Removed SMB-heavy industries, focus on enterprise-heavy industries:
- **Kept**: technology, finance, healthcare, manufacturing, energy & utilities
- **Removed**: marketing, education, real estate, transportation & logistics, media & entertainment

**Rationale**:
- Enterprise-heavy industries have higher density of 500+ employee companies
- Reduces wasted API calls on SMB-heavy industries
- Focuses sourcing on industries where enterprise leads are more common

**Impact**: Higher percentage of enterprise leads per batch

### 3. Smaller Batch Size (4 vs 7)

**Location**: `sourcing_loop()` → `get_leads()` call

**Change**: Reduced batch size from 7 to 4 leads per cycle

**Rationale**:
- Top miners submit 3-5 enterprise leads vs 7-10 mixed leads
- Smaller batches allow for better quality filtering
- Reduces validator noise and improves acceptance rates

**Impact**: Lower submission volume but higher quality per lead

### 4. Higher Quality Threshold (0.80 vs 0.70)

**Location**: 
- `sourcing_loop()` → Quality scoring filter
- Gateway submission → Final quality check

**Change**: Increased minimum quality score from 0.70 to 0.80

**Rationale**:
- Enterprise-only focus requires higher quality threshold
- Ensures only top-tier enterprise decision-makers are submitted
- Reduces validator rejections and improves trust scores

**Impact**: Fewer leads submitted but higher acceptance rate

### 5. Lower Daily Submission Cap (15 vs 25)

**Location**: `sourcing_loop()` → Gateway submission loop

**Change**: Reduced daily submission cap from 25 to 15

**Rationale**:
- Top miners prioritize quality over volume
- Lower cap ensures only the best enterprise leads are submitted
- Reduces validator noise and improves trust scores

**Impact**: Lower daily volume but higher quality per submission

### 6. Longer Sourcing Interval (90s vs 60s)

**Location**: `__init__()` → `self._bg_interval`

**Change**: Increased sourcing interval from 60s to 90s

**Rationale**:
- Longer interval allows for better lead quality filtering
- Reduces API rate limit issues
- Quality enterprise leads are worth the wait

**Impact**: Slower sourcing but higher quality per batch

### 7. Less Frequent Cache Refresh (60s vs 30s)

**Location**: `__init__()` → `self._cache_refresh_interval`

**Change**: Increased cache refresh interval from 30s to 60s

**Rationale**:
- Enterprise leads are higher quality and change less frequently
- Less frequent refresh reduces I/O overhead
- Maintains cache quality while reducing system load

**Impact**: Lower I/O overhead, maintained cache quality

### 8. No Fallback Placeholder Leads

**Location**: 
- `_forward_async()` → Fallback cache logic
- `handle_lead_request()` → Fallback cache logic

**Change**: Removed fallback placeholder leads, replaced with enterprise-only pool filtering

**Rationale**:
- Top miners prioritize quality over quantity
- Validators prefer fewer high-quality leads over placeholder leads
- Placeholder leads would fail validation and hurt trust scores

**Impact**: May return fewer leads but all are enterprise-grade

### 9. Ultra-Low Latency Optimizations

**Location**: `_forward_async()` → Validator response handler

**Change**: 
- Pre-scored enterprise leads from cache (instant)
- No blocking I/O operations
- Enterprise-only filtering in pool fallback

**Rationale**:
- Top miners respond in <150ms
- Pre-scored leads ready for immediate return
- No fallback placeholder leads reduces latency

**Impact**: Faster validator responses (<150ms target)

## Trade-Offs

### Accepted Trade-Offs

1. **Lower Submission Volume**
   - **Before**: ~25 leads/day, mixed quality
   - **After**: ~15 leads/day, enterprise-only
   - **Rationale**: Quality over quantity improves validator trust

2. **Excludes SMB Market**
   - **Before**: All company sizes accepted
   - **After**: Enterprise-only (500+ employees)
   - **Rationale**: Top validators prioritize enterprise leads

3. **Stricter Filtering**
   - **Before**: Quality threshold 0.70
   - **After**: Quality threshold 0.80
   - **Rationale**: Ensures only top-tier leads are submitted

4. **Slower Sourcing**
   - **Before**: 60s interval
   - **After**: 90s interval
   - **Rationale**: Better quality filtering worth the wait

### Benefits

1. **Higher Validator Trust**
   - Enterprise-only leads score higher with validators
   - Zero schema violations (strict pre-validation)
   - Predictable, explainable scoring

2. **Better Acceptance Rates**
   - Higher quality threshold reduces rejections
   - Enterprise focus aligns with validator preferences
   - No placeholder leads that would fail validation

3. **Ultra-Low Latency**
   - Pre-scored leads ready for instant return
   - No blocking I/O in validator handlers
   - <150ms response time target

4. **Predictable Scoring**
   - Deterministic scoring algorithm
   - Clear score breakdowns for debugging
   - Enterprise + Decision-maker = High score

## Performance Metrics

### Expected Improvements

- **Acceptance Rate**: +15-20% (enterprise-only focus)
- **Average Quality Score**: +0.10-0.15 (higher threshold)
- **Validator Trust Score**: +10-15% (zero schema violations)
- **Response Latency**: <150ms (ultra-low latency optimizations)
- **Daily Submissions**: -40% (quality over quantity)

### Monitoring

Monitor these metrics to validate refactoring success:
- Acceptance rate (should increase)
- Average quality score (should increase)
- Validator trust score (should increase)
- Response latency (should decrease)
- Rejection rate (should decrease)

## Code Comments

All major changes include comprehensive comments explaining:
- **What** changed
- **Why** it changed (rationale)
- **Impact** of the change

Search for "TOP-5 OPTIMIZATION" or "RATIONALE" comments in code to find all refactored sections.

## Future Enhancements

Potential further optimizations:
1. **ML-based enterprise detection**: Improve enterprise classification accuracy
2. **Dynamic quality threshold**: Adjust threshold based on validator feedback
3. **Industry-specific thresholds**: Different thresholds for different industries
4. **Real-time validator feedback**: Use rejection feedback to improve filtering

