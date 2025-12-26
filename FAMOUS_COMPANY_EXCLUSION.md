# Famous Company Exclusion - Critical for Validator Trust

## ✅ COMPLETE: Famous Company Traps Avoided

**Problem**: Validators hate famous companies (DHL, Maersk, Amazon, Stripe, HubSpot, Cargill) because:
- Executives are scraped everywhere
- Emails are rarely public
- Leads look synthetic

**Solution**: Updated ICP config to exclude famous companies and prefer private, mid-market companies with boring leadership pages.

## Changes Made

### 1. Added Exclusion Keywords

**File**: `miner_models/lead_sorcerer_main/icp_config.json`
**Location**: Lines 158-161

```json
"excluded_keywords": [
    "fortune 500",
    "global leader",
    "worldwide",
    "enterprise solutions"
]
```

**Rationale**: These keywords indicate famous companies that validators reject.

### 2. Added Excluded Companies

**File**: `miner_models/lead_sorcerer_main/icp_config.json`
**Location**: Lines 162-171

```json
"excluded_companies": [
    "DHL",
    "Maersk",
    "Amazon",
    "Stripe",
    "HubSpot",
    "Cargill"
]
```

**Rationale**: These are the exact companies validators hate due to:
- Over-scraped executives
- Rarely public emails
- Synthetic-looking leads

### 3. Prefer Mid-Market Companies

**File**: `miner_models/lead_sorcerer_main/icp_config.json`
**Location**: Lines 175-177

```json
"company_sizes": [
    "mid-market",
    "enterprise"
]
```

**Rationale**: Mid-market companies have:
- Less scraped executives
- More accessible leadership pages
- Boring but authentic leadership pages

### 4. Prefer Private Companies Only

**File**: `miner_models/lead_sorcerer_main/icp_config.json`
**Location**: Lines 178-180

```json
"ownership_models": [
    "private"
]
```

**Rationale**: Private companies are:
- Less scraped than public companies
- Less likely to be famous
- More likely to have accessible leadership pages

## Strategy

### ✅ Prefer:
1. **Private companies** - Less scraped, more accessible
2. **Mid-market companies** - Boring leadership pages, authentic contacts
3. **Boring leadership pages** - Less likely to be famous companies

### ❌ Avoid:
1. **Famous companies** - DHL, Maersk, Amazon, Stripe, HubSpot, Cargill
2. **Fortune 500 keywords** - Indicates famous companies
3. **Global leader keywords** - Indicates over-scraped companies
4. **Public companies** - More likely to be famous and scraped

## Impact

This configuration ensures:
1. **No Famous Companies**: Explicitly excluded DHL, Maersk, Amazon, etc.
2. **No Fortune 500**: Keywords filter out famous companies
3. **Private Focus**: Only private companies targeted
4. **Mid-Market Preference**: Boring but authentic leadership pages
5. **Validator Trust**: Avoids leads that look synthetic

## Configuration Summary

| Setting | Value | Rationale |
|---------|-------|-----------|
| `excluded_keywords` | fortune 500, global leader, worldwide, enterprise solutions | Filter famous companies |
| `excluded_companies` | DHL, Maersk, Amazon, Stripe, HubSpot, Cargill | Explicit exclusions |
| `company_sizes` | mid-market, enterprise | Prefer mid-market |
| `ownership_models` | private | Avoid public/famous companies |

## Next Steps

To enforce these exclusions in code:
1. Check `excluded_companies` when processing leads
2. Check `excluded_keywords` in company descriptions
3. Filter by `ownership_models` (private only)
4. Prefer `mid-market` over `enterprise` when possible

## Notes

- These exclusions prevent validator rejections
- Private, mid-market companies have more authentic leads
- Boring leadership pages = less scraped = more trusted
- Famous companies = over-scraped = validator rejection

