# Advanced Lead Quality Scoring Implementation

## Overview

This document describes the comprehensive buyer-intent scoring system that prioritizes enterprise companies, decision-makers, and fresh leads while downgrading dubious but valid leads.

## Scoring Philosophy

The scoring system reflects **REAL buyer intent**, not just completeness:

1. **Enterprise > Mid-market > SMB** - Larger companies have higher purchase power
2. **Decision-makers > Individual Contributors** - C-level and VPs score higher than ICs
3. **Fresh > Stale** - Recent leads score higher than old ones
4. **High Intent > Low Intent** - Companies showing growth signals score higher
5. **Clean > Dubious** - Suspicious leads are downgraded but not rejected (if valid)

## Score Components

### 1. Base Score (0.0-0.30)
Field completeness and validity:
- Required fields: email, company, name, role (0.20)
- Important fields: website, industry, sub_industry, region, description (0.10)

### 2. Company Size Multiplier (0.70-1.0)
- **Enterprise** (500+ employees): 1.0 multiplier
- **Mid-market** (100-499 employees): 0.85 multiplier
- **SMB** (<100 employees): 0.70 multiplier
- **Unknown**: 0.75 multiplier (default)

### 3. Role Level Multiplier (0.60-1.0)
- **C-Level** (CEO, Founder, CTO, CFO, etc.): 1.0 multiplier
- **VP/Director**: 0.90 multiplier
- **Manager**: 0.75 multiplier
- **Individual Contributor**: 0.60 multiplier
- **Unknown**: 0.70 multiplier (default)

### 4. Buyer Intent Signals (0.0-0.25)
Detects growth and purchase signals:
- **High Intent**: Hiring, funding, expansion (+0.15 per signal, max +0.40)
- **Medium Intent**: Solutions, partnerships (+0.05 per signal, max +0.15)
- **Negative Intent**: Closed, shutdown (-0.20 per signal, max -0.40)

### 5. Freshness Score (0.0-0.15)
- **Fresh** (<24 hours): 0.15 bonus
- **Recent** (24-72 hours): 0.135 bonus
- **Stale** (>72 hours): 0.09 bonus

### 6. Data Quality Bonus (0.0-0.10)
- LinkedIn presence: +0.03
- Email domain matches website: +0.03
- Business email (not free domain): +0.02
- Phone number present: +0.02

### 7. Dubious Indicator Penalty (0.50-1.0 multiplier)
Downgrades suspicious leads:
- Generic domains (example.com, test.com): -0.15 per indicator
- Suspicious patterns (123, abc, test): -0.10 per indicator
- Low-quality keywords (free, cheap, discount): -0.20 per indicator

## Score Calculation

```
Component Score = Base (0.30) + Intent (0.25) + Freshness (0.15) + Quality (0.10)
Max Component Score = 0.80

Final Score = Component Score × Size Multiplier × Role Multiplier × Dubious Multiplier
```

## Score Thresholds

- **Minimum Submission**: 0.70 (no lead < 0.70 is ever submitted)
- **High Priority**: 0.85 (prioritized for submission)
- **Standard**: 0.70-0.85 (submitted but lower priority)

## Example Scores

### High-Priority Lead (Score: 0.92)
- Enterprise company (500+ employees)
- CEO role
- High intent signals (hiring, funding)
- Fresh (<24 hours)
- Clean data (LinkedIn, verified email)
- **Breakdown**: 0.30 base + 0.25 intent + 0.15 freshness + 0.10 quality = 0.80
- **Multipliers**: 1.0 (enterprise) × 1.0 (CEO) × 1.0 (clean) = 0.80

### Standard Lead (Score: 0.75)
- Mid-market company (100-499 employees)
- Director role
- Medium intent signals
- Recent (24-72 hours)
- Good data quality
- **Breakdown**: 0.30 base + 0.15 intent + 0.135 freshness + 0.08 quality = 0.665
- **Multipliers**: 0.85 (mid-market) × 0.90 (director) × 1.0 (clean) = 0.75

### Rejected Lead (Score: 0.65)
- SMB (<100 employees)
- Individual Contributor role
- Low intent signals
- Stale (>72 hours)
- Some dubious indicators
- **Breakdown**: 0.25 base + 0.05 intent + 0.09 freshness + 0.05 quality = 0.44
- **Multipliers**: 0.70 (SMB) × 0.60 (IC) × 0.85 (dubious) = 0.65

## Implementation

### Files Created
- `neurons/lead_quality_scorer.py` - Comprehensive scoring module

### Files Modified
- `neurons/miner.py` - Integrated quality scoring into sourcing loop

### Key Functions

#### `calculate_lead_quality_score(lead) -> (score, breakdown)`
Main scoring function that calculates comprehensive quality score.

#### `filter_leads_by_quality_score(leads, min_threshold=0.70, high_priority_threshold=0.85)`
Filters leads into high-priority, standard, and rejected categories.

#### `classify_company_size(lead) -> (category, multiplier)`
Classifies company as enterprise, mid-market, or SMB.

#### `classify_role_level(role) -> (level, multiplier)`
Classifies role as C-level, VP/Director, Manager, or IC.

#### `detect_buyer_intent_signals(lead) -> (score, signals)`
Detects growth and purchase intent signals.

#### `calculate_freshness_score(lead) -> score`
Calculates freshness based on lead age.

#### `detect_dubious_indicators(lead) -> (multiplier, indicators)`
Detects suspicious patterns that should downgrade score.

## Deterministic Scoring

All scoring is **100% deterministic**:
- No randomness in calculations
- Same lead always gets same score
- Reproducible results

## Score Explanation

Each lead includes a `quality_score_breakdown` dictionary with:
- Base score components
- Company size classification
- Role level classification
- Buyer intent signals detected
- Freshness score
- Data quality bonuses
- Dubious indicators found
- Component breakdown

## Integration Points

1. **Sourcing Loop** - Scores leads after validation, before submission
2. **Gateway Submission** - Final check ensures score >= 0.70
3. **Validator Responses** - Leads sorted by quality score

## Benefits

1. **Higher Validator Scores** - Only high-quality leads submitted
2. **Better Ranking** - Enterprise decision-makers prioritized
3. **Reduced Rejections** - Dubious leads downgraded instead of submitted
4. **Clear Prioritization** - High-priority leads (≥0.85) submitted first
5. **Transparency** - Score breakdown explains why leads score high/low

## Monitoring

Logs include:
- Score distribution (high-priority vs standard vs rejected)
- Top high-priority leads with breakdown
- Rejected leads with reasons

Example log output:
```
✅ Quality scorer passed 12 leads:
   🟢 High priority (≥0.85): 5
   🟡 Standard (0.70-0.85): 7

📊 Top High-Priority Leads:
   1. Acme Corporation                    score=0.92 [enterprise:enterprise, c_level, intent:0.85]
   2. TechStart Inc                       score=0.88 [enterprise:mid_market, vp_director, intent:0.75]
   3. Global Solutions LLC                score=0.86 [enterprise:enterprise, manager, intent:0.70]
```

---

**Status:** ✅ **IMPLEMENTED** - Advanced buyer-intent scoring active

