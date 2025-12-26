# ICP Integration Summary

## Overview

The Leadpoet miner has been updated to enforce strict ICP (Ideal Customer Profile) requirements focused on **logistics and supply chain leadership**. All changes prioritize **validator trust and long-term scoring** over lead quantity.

## Key Changes

### 1. ✅ Updated ICP Configuration

**File**: `icp_config.json`

**Changes**:
- Focus: Logistics and supply chain leadership
- Target: Enterprise companies (500+ employees)
- Roles: CEO, COO, VP Operations, VP Supply Chain, Director Operations
- Geography: North America, United States, Canada
- Industries: Logistics, supply chain, transportation, freight, warehouse, 3PL
- Page Types: Leadership/executive/team pages ONLY
- Rejected Pages: Contact, sales, support, careers, blog, news

**Role Priority**:
1. CEO, COO, Chief Operating Officer
2. VP Operations, VP Supply Chain
3. Director Operations, Director Supply Chain
4. Head of Operations, Head of Supply Chain

### 2. ✅ Created Strict ICP Validator

**File**: `src/icp_validator.py`

**Features**:
- **Industry Check**: Must be logistics/supply chain related
- **Geography Check**: Must be North America/US/Canada
- **Role Check**: Must be priority role (CEO, COO, VP Operations, etc.)
- **Evidence Check**: Requires source URL and page text (minimum 50 characters)
- **Page Type Check**: Must be from leadership/executive/team pages
- **Employee Count Check**: Must be 500+ employees (enterprise)

**Validation Flow**:
1. Evidence check (source URL + page text)
2. Page type check (leadership pages only)
3. Industry check (logistics/supply chain)
4. Geography check (North America)
5. Employee count check (500+)
6. Role check (priority roles only)

**Rejection Logging**:
- Structured logging with detailed reasons
- Audit trail for all rejections
- Validation details included

### 3. ✅ Updated Firecrawl Extraction

**File**: `src/crawl.py`

**Changes**:
- **Prompt Updated**: Focuses on leadership/executive pages ONLY
- **URL Building**: Prioritizes leadership/executive/team pages
- **Page Type Filtering**: Rejects contact, sales, support pages
- **Evidence Requirements**: Requires source text snippets for each field
- **Email Policy**: Only extract emails explicitly stated on page (never invent)

**Extraction Rules**:
- Extract ONLY from leadership/executive/team pages
- Extract ONLY explicitly stated information
- Never invent, guess, or infer data
- If email not explicitly present, leave empty
- Require evidence (source text snippet) for each field

### 4. ✅ Integrated ICP Validator into Lead Processing

**File**: `main_leads.py`

**Changes**:
- ICP validator initialized before lead processing
- All leads validated against strict ICP requirements
- Rejected leads logged with structured reasons
- Summary statistics reported

**Validation Flow**:
1. Convert lead record to legacy format
2. Check required fields (email, business)
3. Validate against ICP (industry, geography, role, evidence)
4. Fail-safe checks (website, source_url, critical fields)
5. Accept or reject with detailed logging

### 5. ✅ Isolated OpenRouter Usage

**Policy**: `OPENROUTER_USAGE_POLICY.md`

**Allowed Uses**:
- ✅ Industry classification
- ✅ Role classification
- ✅ Seniority classification
- ✅ Confidence scoring

**Forbidden Uses**:
- ❌ Email generation
- ❌ Name generation
- ❌ Job title generation
- ❌ Contact detail generation
- ❌ Data inference
- ❌ Data enhancement

**Data Source Hierarchy**:
1. **Firecrawl** (Primary): Single source of truth for factual data
2. **OpenRouter** (Classification Only): Normalization and classification
3. **Rejection** (Preferred): Reject uncertain data rather than invent

### 6. ✅ Added Structured Logging

**Features**:
- ICP rejection events logged with structured format
- Detailed validation results included
- Source URL and lead data captured
- Audit trail for all rejections

**Log Format**:
```json
{
  "event_type": "icp_rejection",
  "rejection_reason": "ICP_REJECTION: Industry mismatch",
  "lead": {
    "company": "...",
    "contact": "...",
    "role": "...",
    "industry": "...",
    "region": "...",
    "employee_count": "..."
  },
  "validation_details": {
    "industry_check": {...},
    "geography_check": {...},
    "role_check": {...},
    ...
  },
  "source_url": "...",
  "timestamp": "..."
}
```

### 7. ✅ Fail-Safe Behavior

**Implementation**:
- Reject leads with missing website
- Reject leads with missing source_url
- Reject leads with missing critical fields (industry, role, region)
- Reject partial leads (never submit incomplete data)
- Prefer rejection over uncertainty

**Fail-Safe Checks**:
1. Website must be present
2. Source URL must be present
3. Critical fields must be present (industry, role, region)
4. All ICP checks must pass
5. Evidence must be available

## Validation Flow

```
Lead Record
    ↓
Convert to Legacy Format
    ↓
Check Required Fields (email, business)
    ↓ [Missing] → REJECT
    ↓ [Present]
ICP Validation
    ↓
Evidence Check (source URL + page text)
    ↓ [Fail] → REJECT
    ↓ [Pass]
Page Type Check (leadership pages only)
    ↓ [Fail] → REJECT
    ↓ [Pass]
Industry Check (logistics/supply chain)
    ↓ [Fail] → REJECT
    ↓ [Pass]
Geography Check (North America)
    ↓ [Fail] → REJECT
    ↓ [Pass]
Employee Count Check (500+)
    ↓ [Fail] → REJECT
    ↓ [Pass]
Role Check (priority roles)
    ↓ [Fail] → REJECT
    ↓ [Pass]
Fail-Safe Checks (website, source_url, critical fields)
    ↓ [Fail] → REJECT
    ↓ [Pass]
ACCEPT LEAD
```

## Configuration

### ICP Config Location
`miner_models/lead_sorcerer_main/icp_config.json`

### Key Settings
- `role_priority`: Role priority mapping (1 = highest, 99 = default)
- `allowed_page_types`: Allowed page types for extraction
- `rejected_page_types`: Rejected page types
- `required_industries`: Required industry keywords
- `required_geographies`: Required geography keywords
- `minimum_employee_count`: Minimum employee count (500)

## Testing

### Manual Testing
1. **Industry Check**: Test with non-logistics companies → Should reject
2. **Geography Check**: Test with non-North America companies → Should reject
3. **Role Check**: Test with non-priority roles → Should reject
4. **Page Type Check**: Test with contact pages → Should reject
5. **Evidence Check**: Test without source URL → Should reject

### Expected Behavior
- **High Rejection Rate**: Expected due to strict ICP enforcement
- **Quality over Quantity**: Fewer leads, higher quality
- **Validator Trust**: Zero schema violations, all leads compliant
- **Long-term Scoring**: Consistent high-quality submissions

## Monitoring

### Metrics to Track
- ICP rejection rate by reason
- Acceptance rate by validation check
- Lead quality scores
- Validator trust scores
- Response latency

### Logs to Review
- ICP rejection events
- Validation details
- Source URLs
- Rejection reasons

## Next Steps

1. **Monitor Performance**: Track rejection rates and acceptance rates
2. **Adjust Thresholds**: Fine-tune ICP requirements based on validator feedback
3. **Optimize Sources**: Focus on highest-quality lead sources
4. **Enhance Logging**: Add more detailed metrics and analytics

## Summary

✅ **ICP Configuration**: Updated for logistics/supply chain leadership
✅ **Strict Validator**: Enforces industry, geography, role, evidence checks
✅ **Firecrawl Integration**: Leadership pages only, evidence required
✅ **OpenRouter Isolation**: Classification only, no data invention
✅ **Structured Logging**: Detailed rejection reasons and audit trail
✅ **Fail-Safe Behavior**: Reject on uncertainty, no partial leads
✅ **Role Priority**: CEO, COO, VP Operations strictly enforced

**Result**: Miner optimized for validator trust and long-term scoring, prioritizing quality over quantity.

