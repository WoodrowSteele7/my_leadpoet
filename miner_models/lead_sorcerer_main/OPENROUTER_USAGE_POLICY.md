# OpenRouter Usage Policy

## Overview

OpenRouter is used **ONLY** for normalization and classification tasks. It is **NEVER** used to invent, infer, or generate factual data.

## Allowed Uses

### 1. Industry Classification
**Function**: `classify_industry(description: str) -> Optional[str]`
- **Purpose**: Map free-form text to one of 5 umbrella industries
- **Input**: Company description text
- **Output**: Standardized industry name (e.g., "technology", "finance")
- **Allowed**: ✅ Classification only, no data invention

### 2. Role Classification
**Function**: `classify_roles(description: str) -> list[str]`
- **Purpose**: Extract explicitly requested roles from buyer text
- **Input**: Buyer description text
- **Output**: List of canonical role names
- **Allowed**: ✅ Classification only, extracts from explicit mentions

### 3. Seniority Classification
**Function**: (Implicit in role classification)
- **Purpose**: Determine if role is C-level, VP, Director, etc.
- **Input**: Job title text
- **Output**: Seniority level classification
- **Allowed**: ✅ Classification only, no data invention

### 4. Confidence Scoring
**Function**: `_score_one(lead: dict, description: str) -> float`
- **Purpose**: Score lead quality (0-1) based on ICP match
- **Input**: Lead data + buyer description
- **Output**: Confidence score (0.0-1.0)
- **Allowed**: ✅ Scoring only, no data invention

## Forbidden Uses

### ❌ Data Invention
- **NEVER** use OpenRouter to generate:
  - Email addresses
  - Names
  - Job titles
  - Contact details
  - Company information
  - Phone numbers
  - LinkedIn URLs

### ❌ Data Inference
- **NEVER** use OpenRouter to infer:
  - Missing fields
  - Partial data
  - Guessed values
  - Assumed information

### ❌ Data Enhancement
- **NEVER** use OpenRouter to:
  - Fill in missing fields
  - Complete partial data
  - Generate placeholder values
  - Create synthetic data

## Data Source Hierarchy

1. **Firecrawl** (Primary Source)
   - Single source of truth for factual data
   - Names, titles, emails, company info
   - Only extract what is explicitly stated

2. **OpenRouter** (Classification Only)
   - Industry classification
   - Role classification
   - Seniority classification
   - Confidence scoring

3. **Rejection** (Preferred over Uncertainty)
   - If data is missing or uncertain, reject the lead
   - Never invent or infer data
   - Prefer quality over quantity

## Enforcement

- All OpenRouter calls are isolated to classification functions
- No OpenRouter calls in data extraction or lead generation
- All factual data must come from Firecrawl
- Missing data results in lead rejection (not invention)

## Examples

### ✅ Allowed: Industry Classification
```python
industry = classify_industry("We provide logistics and supply chain solutions")
# Returns: "logistics" or "transportation"
```

### ✅ Allowed: Role Classification
```python
roles = classify_roles("Looking for CEO or COO contacts")
# Returns: ["CEO", "COO"]
```

### ❌ Forbidden: Email Generation
```python
# NEVER do this:
email = openrouter.generate_email(name="John Doe", company="Acme Corp")
# Reject lead if email not found in Firecrawl
```

### ❌ Forbidden: Data Inference
```python
# NEVER do this:
if not employee_count:
    employee_count = openrouter.infer_employee_count(company_description)
# Reject lead if employee count not found
```

